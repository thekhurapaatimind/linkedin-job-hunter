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

    # Priority 1: Check environment variable (used by GitHub Actions)
    if GOOGLE_CREDS_JSON:
        try:
            creds_dict = json.loads(GOOGLE_CREDS_JSON)
            creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
            client = gspread.authorize(creds)
            return client.open_by_key(SPREADSHEET_ID).sheet1
        except Exception as e:
            print(f"[Sheets] Error loading credentials from env: {e}")

    # Priority 2: Check local file (used locally)
    if os.path.exists(CREDS_FILE):
        creds = ServiceAccountCredentials.from_json_keyfile_name(CREDS_FILE, scope)
        client = gspread.authorize(creds)
        return client.open_by_key(SPREADSHEET_ID).sheet1

    return None