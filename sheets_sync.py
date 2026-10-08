import os
import json
from datetime import datetime
import gspread
from oauth2client.service_account import ServiceAccountCredentials

# Attempt import from config if present, otherwise fallback cleanly to os.environ
try:
    import config
    GOOGLE_SHEET_ID = getattr(config, "GOOGLE_SHEET_ID", None) or os.getenv("GOOGLE_SHEET_ID", "")
    GOOGLE_CREDS_JSON = getattr(config, "GOOGLE_CREDS_JSON", None) or os.getenv("GOOGLE_CREDS_JSON", "")
except ImportError:
    GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
    GOOGLE_CREDS_JSON = os.getenv("GOOGLE_CREDS_JSON", "")

CREDS_FILE = "google_creds.json"
SPREADSHEET_ID = GOOGLE_SHEET_ID
CREDS_JSON_RAW = GOOGLE_CREDS_JSON


def get_gspread_client():
    """Initializes and returns an authorized gspread client."""
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive"
    ]

    # Priority 1: Check environment variable string (GitHub Actions)
    if CREDS_JSON_RAW:
        try:
            creds_dict = json.loads(CREDS_JSON_RAW)
            creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
            return gspread.authorize(creds)
        except Exception as e:
            print(f"[Sheets] Error loading credentials from env: {e}")

    # Priority 2: Check local service account file (Local development)
    if os.path.exists(CREDS_FILE):
        try:
            creds = ServiceAccountCredentials.from_json_keyfile_name(CREDS_FILE, scope)
            return gspread.authorize(creds)
        except Exception as e:
            print(f"[Sheets] Error loading credentials from {CREDS_FILE}: {e}")

    return None


def get_job_sheet():
    """Retrieves Sheet1 for standard job postings."""
    if not SPREADSHEET_ID:
        return None
    client = get_gspread_client()
    if not client:
        return None
    try:
        return client.open_by_key(SPREADSHEET_ID).sheet1
    except Exception as e:
        print(f"[Sheets] Error accessing Sheet1: {e}")
        return None


def get_post_sheet():
    """Retrieves or creates the 'Hiring Manager Posts' worksheet tab."""
    if not SPREADSHEET_ID:
        return None
    client = get_gspread_client()
    if not client:
        return None

    try:
        spreadsheet = client.open_by_key(SPREADSHEET_ID)
        try:
            return spreadsheet.worksheet("Hiring Manager Posts")
        except gspread.exceptions.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(title="Hiring Manager Posts", rows=100, cols=10)
            headers = [
                "Date Discovered", "Author Name", "Company", "Target Role",
                "Match Score", "Verdict", "Status", "Post URL",
                "Highlights / Excerpt", "Notes / Action"
            ]
            worksheet.append_row(headers, value_input_option="USER_ENTERED")
            return worksheet
    except Exception as e:
        print(f"[Sheets] Error accessing 'Hiring Manager Posts' tab: {e}")
        return None


def sync_job_to_sheet(job: dict, eval_result: dict):
    """Appends high-fit job details to Sheet1."""
    sheet = get_job_sheet()
    if not sheet:
        print("[Sheets] Credentials or GOOGLE_SHEET_ID missing. Skipping Sheet1 sync.")
        return

    score = eval_result.get("score", 0)
    verdict = eval_result.get("verdict", "")
    bullets = "\n".join([f"• {b}" for b in eval_result.get("tailored_pitch_bullets", [])])
    today = datetime.now().strftime("%Y-%m-%d")

    try:
        existing_urls = sheet.col_values(8)
        if job.get("apply_url") in existing_urls:
            print(f"[Sheets] Job listing already exists in sheet: {job.get('title')}")
            return
    except Exception as e:
        print(f"[Sheets] Warning: Could not verify existing URLs ({e}). Continuing append.")

    row = [
        today,
        job.get("company", ""),
        job.get("title", ""),
        score,
        verdict,
        "New Match",
        job.get("location", ""),
        job.get("apply_url", ""),
        bullets,
        "",
        eval_result.get("rejection_reason", "")
    ]

    try:
        sheet.append_row(row, value_input_option="USER_ENTERED")
        print(f"[Sheets] Appended job row for: {job.get('title')} @ {job.get('company')}")
    except Exception as e:
        print(f"[Sheets] Failed to append job row: {e}")


def sync_post_to_sheet(post: dict, eval_result: dict):
    """Appends high-fit hiring manager posts to the 'Hiring Manager Posts' sheet tab."""
    sheet = get_post_sheet()
    if not sheet:
        print("[Sheets] Credentials or GOOGLE_SHEET_ID missing. Skipping post sync.")
        return

    score = eval_result.get("score", 0)
    verdict = eval_result.get("verdict", "")
    author = post.get("author") or post.get("author_name") or "LinkedIn Member"
    company = eval_result.get("company") or post.get("company", "Tech Company")
    role = eval_result.get("detected_role") or post.get("role", "SDE II / Backend Engineer")
    post_url = post.get("post_url") or post.get("url", "")

    highlights = eval_result.get("matching_highlights", [])
    highlight_text = "\n".join([f"• {h}" for h in highlights]) if highlights else (post.get("post_text") or post.get("text", ""))[:250]
    today = datetime.now().strftime("%Y-%m-%d")

    try:
        existing_urls = sheet.col_values(8)
        if post_url in existing_urls:
            print(f"[Sheets] Post lead already logged in sheet: {post_url}")
            return
    except Exception as e:
        print(f"[Sheets] Warning: Could not verify existing post URLs ({e}). Continuing append.")

    row = [
        today,
        author,
        company,
        role,
        score,
        verdict,
        "New Lead",
        post_url,
        highlight_text,
        ""
    ]

    try:
        sheet.append_row(row, value_input_option="USER_ENTERED")
        print(f"[Sheets] Appended post lead to 'Hiring Manager Posts': {author} ({company})")
    except Exception as e:
        print(f"[Sheets] Failed to append post lead: {e}")