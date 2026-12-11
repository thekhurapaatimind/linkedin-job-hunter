import json
import os
from datetime import datetime

from config import GOOGLE_SHEET_ID, GOOGLE_CREDS_JSON

CREDS_FILE = "google_creds.json"
POSTS_TAB = "Hiring Manager Posts"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]

# Opening the spreadsheet is the slow part (auth + metadata calls), so do it once per run,
# not once per matched job as the old code did.
_cache = {"book": None, "tried": False, "urls": {}}


def _client():
    import gspread
    if GOOGLE_CREDS_JSON:
        if os.path.exists(GOOGLE_CREDS_JSON):
            return gspread.service_account(filename=GOOGLE_CREDS_JSON, scopes=SCOPES)
        return gspread.service_account_from_dict(json.loads(GOOGLE_CREDS_JSON), scopes=SCOPES)
    if os.path.exists(CREDS_FILE):
        return gspread.service_account(filename=CREDS_FILE, scopes=SCOPES)
    return None


def get_book():
    if not GOOGLE_SHEET_ID:
        return None
    if _cache["tried"]:
        return _cache["book"]
    _cache["tried"] = True
    try:
        client = _client()
        _cache["book"] = client.open_by_key(GOOGLE_SHEET_ID) if client else None
    except Exception as exc:
        print(f"[Sheets] Could not open spreadsheet: {exc}")
    return _cache["book"]


def get_sheet():
    book = get_book()
    return book.sheet1 if book else None


def _worksheet(name: str):
    book = get_book()
    if not book:
        return None
    try:
        return book.worksheet(name)
    except Exception:
        try:
            return book.add_worksheet(title=name, rows=1000, cols=12)
        except Exception as exc:
            print(f"[Sheets] Could not open or create tab '{name}': {exc}")
            return None


def _known(sheet, col: int) -> set:
    key = (sheet.id, col)
    if key not in _cache["urls"]:
        try:
            _cache["urls"][key] = set(sheet.col_values(col))
        except Exception as exc:
            print(f"[Sheets] Could not read existing values ({exc}); duplicates are possible this run.")
            _cache["urls"][key] = set()
    return _cache["urls"][key]


def _bullets(items) -> str:
    if isinstance(items, str):
        return items
    return "\n".join(f"• {str(b).lstrip('• ')}" for b in (items or []) if b)


def sync_job_to_sheet(job: dict, eval_result: dict):
    """Appends one high-fit job (Sheet1 columns: Date, Company, Title, Score, Verdict, Status,
    Location, Apply URL, Bullets, Notes, Rejection reason)."""
    sheet = get_sheet()
    if not sheet:
        print("[Sheets] Credentials or GOOGLE_SHEET_ID missing. Skipping Google Sheets sync.")
        return

    url = job.get("apply_url", "")
    seen = _known(sheet, 8)
    if url and url in seen:
        print(f"[Sheets] Already in sheet: {job.get('title')}")
        return

    row = [
        datetime.now().strftime("%Y-%m-%d"), job.get("company", ""), job.get("title", ""),
        eval_result.get("score", 0), eval_result.get("verdict", ""), "New Match",
        job.get("location", ""), url,
        _bullets(eval_result.get("tailored_pitch_bullets") or eval_result.get("tailored_bullets")),
        "", eval_result.get("rejection_reason", ""),
    ]
    try:
        sheet.append_row(row, value_input_option="USER_ENTERED")
        seen.add(url)
        print(f"[Sheets] Appended: {job.get('title')} @ {job.get('company')}")
    except Exception as exc:
        print(f"[Sheets] Failed to append row: {exc}")


POST_HEADERS = ["Date Discovered", "Author Name", "Company", "Target Role", "Match Score", "Verdict",
                "Status", "Post URL", "Highlights / Excerpt", "Contact", "Comment draft", "DM draft"]
POST_URL_COL = 8
POST_EXTRA_HEADERS = ["Contact / Notes", "Comment draft", "DM draft"]


def sync_post_to_sheet(post: dict, eval_result: dict):
    """Appends a hiring-manager post lead to the 'Hiring Manager Posts' tab (existing 9-column layout + 3 extras)."""
    sheet = _worksheet(POSTS_TAB)
    if not sheet:
        return
    try:
        if not sheet.acell("A1").value:
            sheet.append_row(POST_HEADERS)
        elif not sheet.acell("K1").value:
            # J1 may already hold the legacy "Notes / Action" label, so key off K1 and relabel J1:L1
            sheet.update(range_name="J1:L1", values=[POST_EXTRA_HEADERS])
    except Exception as exc:
        print(f"[Sheets] Could not check posts header: {exc}")
    url = post.get("post_url", "")
    seen = _known(sheet, POST_URL_COL)
    if url and url in seen:
        return
    highlights = eval_result.get("matching_highlights") or []
    if isinstance(highlights, list):
        highlights = "\n".join(f"\u2022 {h}" for h in highlights)
    row = [
        datetime.now().strftime("%Y-%m-%d"), post.get("author", ""),
        eval_result.get("company_or_team", ""), eval_result.get("detected_role", ""),
        eval_result.get("score", 0), eval_result.get("verdict", ""), "New Lead", url, highlights,
        post.get("extracted_contact", ""), eval_result.get("public_comment_draft", ""),
        eval_result.get("private_dm_draft", ""),
    ]
    try:
        sheet.append_row(row, value_input_option="USER_ENTERED")
        seen.add(url)
    except Exception as exc:
        print(f"[Sheets] Failed to append post row: {exc}")
