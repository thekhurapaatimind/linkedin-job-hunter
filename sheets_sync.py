import os
from datetime import datetime
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from config import CANDIDATE_PROFILE

CREDS_FILE = "google_creds.json"
SPREADSHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")

def get_sheet():
    if not os.path.exists(CREDS_FILE) or not SPREADSHEET_ID:
        return None
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = ServiceAccountCredentials.from_json_keyfile_name(CREDS_FILE, scope)
    client = gspread.authorize(creds)
    return client.open_by_key(SPREADSHEET_ID).sheet1

def sync_job_to_sheet(job: dict, eval_result: dict):
    sheet = get_sheet()
    if not sheet:
        print("[Sheets] Google credentials or Sheet ID missing. Skipping sheet sync.")
        return

    score = eval_result.get("score", 0)
    verdict = eval_result.get("verdict", "")
    bullets = "\n".join([f"• {b}" for b in eval_result.get("tailored_pitch_bullets", [])])
    today = datetime.now().strftime("%Y-%m-%d")

    # Check for existing job_id or URL in Column H to avoid duplicate rows
    existing_urls = sheet.col_values(8)
    if job.get("apply_url") in existing_urls:
        print(f"[Sheets] Listing already exists in sheet: {job['title']}")
        return

    row = [
        today,
        job.get("company", ""),
        job.get("title", ""),
        score,
        verdict,
        "New Match",               # Default status
        job.get("location", ""),
        job.get("apply_url", ""),
        bullets,
        "",                        # Recruiter contact (manual or extracted)
        ""                         # Follow-up notes
    ]

    try:
        sheet.append_row(row, value_input_option="USER_ENTERED")
        print(f"[Sheets] Appended row for: {job['title']} @ {job['company']}")
    except Exception as e:
        print(f"[Sheets] Failed to append row: {e}")