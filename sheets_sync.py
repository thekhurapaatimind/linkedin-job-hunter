import os
import json
from datetime import datetime
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from config import GOOGLE_SHEET_ID, GOOGLE_CREDS_JSON

CREDS_FILE = "google_creds.json"

def get_sheet():
    if not GOOGLE_SHEET_ID:
        return None

    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive"
    ]

    # Priority 1: Check environment variable (GitHub Actions / .env string)
    if GOOGLE_CREDS_JSON:
        try:
            # Check if GOOGLE_CREDS_JSON is an existing file path first
            if os.path.exists(GOOGLE_CREDS_JSON):
                creds = ServiceAccountCredentials.from_json_keyfile_name(GOOGLE_CREDS_JSON, scope)
            else:
                creds_dict = json.loads(GOOGLE_CREDS_JSON)
                creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
            client = gspread.authorize(creds)
            return client.open_by_key(GOOGLE_SHEET_ID).sheet1
        except Exception as e:
            print(f"[Sheets] Error loading credentials from env: {e}")

    # Priority 2: Check local file (Local runs)
    if os.path.exists(CREDS_FILE):
        try:
            creds = ServiceAccountCredentials.from_json_keyfile_name(CREDS_FILE, scope)
            client = gspread.authorize(creds)
            return client.open_by_key(GOOGLE_SHEET_ID).sheet1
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

    raw_bullets = eval_result.get("tailored_pitch_bullets") or eval_result.get("tailored_bullets") or []
    if isinstance(raw_bullets, list):
        bullets = "\n".join([f"• {b.lstrip('• ')}" for b in raw_bullets if b])
    else:
        bullets = str(raw_bullets)

    today = datetime.now().strftime("%Y-%m-%d")

    # Column H contains the apply_url; check for duplicates
    try:
        existing_urls = sheet.col_values(8)
        if job.get("apply_url") in existing_urls:
            print(f"[Sheets] Listing already exists in sheet: {job.get('title')}")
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
        print(f"[Sheets] Appended row for: {job.get('title')} @ {job.get('company')}")
    except Exception as e:
        print(f"[Sheets] Failed to append row: {e}")