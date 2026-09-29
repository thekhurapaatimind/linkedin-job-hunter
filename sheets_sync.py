import os
import json
from datetime import datetime
import gspread
from oauth2client.service_account import ServiceAccountCredentials

CREDS_FILE = "google_creds.json"
SPREADSHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
GOOGLE_CREDS_JSON = os.getenv("GOOGLE_CREDS_JSON", "")

def get_sheet():
    if not SPREADSHEET_ID:
        return None

    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive"
    ]

    # Priority 1: Check environment variable (GitHub Actions)
    if GOOGLE_CREDS_JSON:
        try:
            creds_dict = json.loads(GOOGLE_CREDS_JSON)
            creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
            client = gspread.authorize(creds)
            return client.open_by_key(SPREADSHEET_ID).sheet1
        except Exception as e:
            print(f"[Sheets] Error loading credentials from env: {e}")

    # Priority 2: Check local file (Local runs)
    if os.path.exists(CREDS_FILE):
        try:
            creds = ServiceAccountCredentials.from_json_keyfile_name(CREDS_FILE, scope)
            client = gspread.authorize(creds)
            return client.open_by_key(SPREADSHEET_ID).sheet1
        except Exception as e:
            print(f"[Sheets] Error loading credentials from file: {e}")

    return None

def sync_job_to_sheet(job: dict, eval_result: dict):
    """Appends high-fit job details to the Google Sheets tracker."""
    sheet = get_sheet()
    if not sheet:
        print("[Sheets] Credentials or SPREADSHEET_ID missing. Skipping Google Sheets sync.")
        return

    score = eval_result.get("score", 0)
    verdict = eval_result.get("verdict", "")
    bullets = "\n".join([f"• {b}" for b in eval_result.get("tailored_pitch_bullets", [])])
    today = datetime.now().strftime("%Y-%m-%d")

    # Column H contains the apply_url; check for duplicates
    try:
        existing_urls = sheet.col_values(8)
        if job.get("apply_url") in existing_urls:
            print(f"[Sheets] Listing already exists in sheet: {job['title']}")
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
        print(f"[Sheets] Appended row for: {job['title']} @ {job['company']}")
    except Exception as e:
        print(f"[Sheets] Failed to append row: {e}")