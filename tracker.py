"""Career tracker: one tab per target company in the Job Hunt Master Tracker spreadsheet.

Columns are owned two ways. The watcher fills: Job ID, Title, Location, Bangalore, Min Exp, Match Score,
Job URL, First Seen, Notes. People (or the Gmail sync task) own: Status, Applied On, Resume Used.
Existing rows are never overwritten except to fill blanks, so manual edits survive every run.
A row whose Status is Rejected shows struck through (conditional format on the tab).

    python tracker.py --seed         load tracker_seed.json (past applications / rejections from Gmail)
    python tracker.py --setup        create the tabs and formatting only
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone

import career_score
from career_targets import TARGETS
from sheets_sync import get_book

HEADERS = ["Job ID", "Job Title", "Location", "Bangalore", "Min Exp (yrs)", "Match Score", "Status", "Applied On",
           "Resume Used", "Job URL", "First Seen", "Last Update", "Notes"]
COL = {h: i for i, h in enumerate(HEADERS)}
STATUSES = ["New", "Shortlisted", "Applied", "Interview", "Offer", "Rejected", "Closed", "Skipped"]
LOG_TAB = "Applications Log"
LOG_HEADERS = ["Applied On", "Company", "Role", "Ref / Job ID", "Status", "Status Date", "Source", "Resume Used", "Next Action", "Notes"]
SCORE_MAX_PER_RUN = int(__import__("os").getenv("CAREER_SCORE_MAX", "20"))
_BLR = re.compile(r"\b(bengaluru|bangalore)\b", re.I)

_staged = {}  # company -> {"source": (kind, arg), "jobs": [...]}


def stage(company, source, jobs):
    _staged[company] = {"source": tuple(source), "jobs": list(jobs)}


def _today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _rgb(r, g, b):
    return {"red": r, "green": g, "blue": b}


def _format_requests(sheet_id, ncols):
    rng = {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 2000, "startColumnIndex": 0, "endColumnIndex": ncols}
    return [
        {"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}}, "fields": "gridProperties.frozenRowCount"}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True, "foregroundColor": _rgb(1, 1, 1)}, "backgroundColor": _rgb(0.13, 0.27, 0.45)}},
                        "fields": "userEnteredFormat(textFormat,backgroundColor)"}},
        {"addConditionalFormatRule": {"index": 0, "rule": {"ranges": [rng], "booleanRule": {
            "condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": '=OR($G2="Rejected",$G2="Closed")'}]},
            "format": {"textFormat": {"strikethrough": True, "foregroundColor": _rgb(0.55, 0.55, 0.55)}}}}}},
        {"addConditionalFormatRule": {"index": 1, "rule": {"ranges": [rng], "booleanRule": {
            "condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": '=OR($G2="Applied",$G2="Interview",$G2="Offer")'}]},
            "format": {"backgroundColor": _rgb(0.85, 0.94, 0.85)}}}}},
        {"setDataValidation": {"range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 2000, "startColumnIndex": 6, "endColumnIndex": 7},
                               "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": s} for s in STATUSES]}, "showCustomUi": True, "strict": False}}},
    ]


def _log_format_requests(sheet_id):
    rng = {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 3000, "startColumnIndex": 0, "endColumnIndex": len(LOG_HEADERS)}
    return [
        {"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}}, "fields": "gridProperties.frozenRowCount"}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True, "foregroundColor": _rgb(1, 1, 1)}, "backgroundColor": _rgb(0.13, 0.27, 0.45)}},
                        "fields": "userEnteredFormat(textFormat,backgroundColor)"}},
        {"addConditionalFormatRule": {"index": 0, "rule": {"ranges": [rng], "booleanRule": {
            "condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": '=$E2="Rejected"'}]},
            "format": {"textFormat": {"strikethrough": True, "foregroundColor": _rgb(0.55, 0.55, 0.55)}}}}}},
        {"setDataValidation": {"range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 3000, "startColumnIndex": 4, "endColumnIndex": 5},
                               "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": s} for s in STATUSES + ["Draft"]]}, "showCustomUi": True, "strict": False}}},
    ]


_last_write = [0.0]
_cache = {}


def _w(fn, *args, **kwargs):
    """Sheets allows about 60 reads and 60 writes a minute per user: space calls out and retry on a 429."""
    for attempt in range(5):
        wait = 1.1 - (time.time() - _last_write[0])
        if wait > 0:
            time.sleep(wait)
        _last_write[0] = time.time()
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            if "429" in str(exc) and attempt < 4:
                time.sleep(35)
                continue
            raise


def _tab(book, name, headers, fmt):
    """Returns the worksheet, creating it (headers + formatting) when missing or left half-built."""
    if "tabs" not in _cache:
        _cache["tabs"] = {w.title: w for w in _w(book.worksheets)}
    ws = _cache["tabs"].get(name)
    if ws is not None:
        if name in _cache.setdefault("checked", set()):
            return ws
        first = _w(ws.get, "A1") or [[]]
        _cache["checked"].add(name)
        if first and first[0] and first[0][0]:
            return ws
    else:
        ws = _w(book.add_worksheet, title=name, rows=400, cols=len(headers))
        _cache["tabs"][name] = ws
        _cache.setdefault("checked", set()).add(name)
    _w(ws.update, range_name="A1", values=[headers])
    _w(book.batch_update, {"requests": fmt(ws.id)})
    return ws


def company_tab(book, company):
    return _tab(book, company, HEADERS, lambda sid: _format_requests(sid, len(HEADERS)))


def log_tab(book):
    return _tab(book, LOG_TAB, LOG_HEADERS, _log_format_requests)


def setup(book):
    for t in TARGETS:
        company_tab(book, t["name"])
    log_tab(book)


def _pad(row):
    return row + [""] * (len(HEADERS) - len(row))


def sync_company(book, company, source, jobs, budget):
    """Adds new matching jobs and fills blanks on existing rows. Returns (added, scored)."""
    ws = company_tab(book, company)
    values = _w(ws.get_all_values)
    by_key = {}
    for i, row in enumerate(values[1:], start=2):
        row = _pad(row)
        by_key[row[COL["Job ID"]]] = i
        by_key[row[COL["Job URL"]]] = i
    kind, arg = source
    cache, new_rows, updates, scored = {}, [], [], 0
    for job in jobs:
        key_row = by_key.get(job["id"]) or by_key.get(job.get("url", ""))
        existing = _pad(values[key_row - 1]) if key_row else None
        need_score = existing is None or not existing[COL["Match Score"]]
        res = None
        if need_score and scored < budget:
            jd = career_score.fetch_description(kind, arg, job, cache)
            res = career_score.score(company, job, jd)
            min_y = res["min_years"] if res and res.get("min_years") is not None else career_score.regex_min_years(jd)
            if res:
                scored += 1
        else:
            min_y = None
        if existing is None:
            row = [""] * len(HEADERS)
            row[COL["Job ID"]] = job["id"]
            row[COL["Job Title"]] = job.get("title", "")
            row[COL["Location"]] = job.get("location", "")
            row[COL["Bangalore"]] = "Yes" if _BLR.search(job.get("location", "")) else "No"
            row[COL["Min Exp (yrs)"]] = "" if min_y is None else min_y
            row[COL["Match Score"]] = res["score"] if res else ""
            row[COL["Status"]] = "New"
            row[COL["Job URL"]] = job.get("url", "")
            row[COL["First Seen"]] = _today()
            row[COL["Last Update"]] = _today()
            row[COL["Notes"]] = res["reason"] if res else ""
            new_rows.append(row)
        else:
            r = key_row
            if job.get("url") and not existing[COL["Job URL"]]:
                updates.append({"range": f"J{r}", "values": [[job["url"]]]})
            if not existing[COL["Location"]] and job.get("location"):
                updates.append({"range": f"C{r}", "values": [[job["location"]]]})
            if existing[COL["Notes"]].startswith("Seeded from Gmail; role no longer"):
                updates.append({"range": f"M{r}", "values": [["Seeded from Gmail receipt"]]})
            if res and not existing[COL["Match Score"]]:
                updates.append({"range": f"F{r}", "values": [[res["score"]]]})
                if not existing[COL["Notes"]]:
                    updates.append({"range": f"M{r}", "values": [[res["reason"]]]})
            if min_y is not None and not existing[COL["Min Exp (yrs)"]]:
                updates.append({"range": f"E{r}", "values": [[min_y]]})
    if new_rows:
        _w(ws.append_rows, new_rows, value_input_option="USER_ENTERED")
    if updates:
        _w(ws.batch_update, updates, value_input_option="USER_ENTERED")
    return len(new_rows), scored


def flush():
    """Called once at the end of a watcher run. Never raises: Telegram alerts must not depend on the sheet."""
    if not _staged:
        return []
    book = get_book()
    if not book:
        return ["tracker: no Google credentials / GOOGLE_SHEET_ID, skipped"]
    log, budget = [], SCORE_MAX_PER_RUN
    for company, item in _staged.items():
        try:
            added, scored = sync_company(book, company, item["source"], item["jobs"], budget)
            budget -= scored
            log.append(f"tracker {company}: {added} new rows, {scored} scored")
        except Exception as exc:
            log.append(f"tracker {company}: FAILED ({exc})")
    _staged.clear()
    return log


# ------------------------------------------------------------------ seed from Gmail history
def seed(book, path="tracker_seed.json"):
    data = json.load(open(path, encoding="utf-8"))
    lg = log_tab(book)
    existing = {(r[1], r[3], r[0]) for r in _w(lg.get_all_values)[1:] if len(r) > 3}
    rows = []
    for e in data["applications"]:
        sig = (e["company"], e.get("ref", ""), e["applied_on"])
        if sig in existing:
            continue
        rows.append([e["applied_on"], e["company"], e["role"], e.get("ref", ""), e["status"], e.get("status_date", ""),
                     e.get("source", ""), e.get("resume", ""), e.get("next_action", ""), e.get("notes", "")])
    if rows:
        _w(lg.append_rows, rows, value_input_option="USER_ENTERED")
    # mirror applications for the 20 target companies into their own tabs
    names = {t["name"] for t in TARGETS}
    for e in data["applications"]:
        if e["company"] not in names:
            continue
        ws = company_tab(book, e["company"])
        vals = _w(ws.get_all_values)
        hit = None
        for i, row in enumerate(vals[1:], start=2):
            row = _pad(row)
            ref = e.get("match") or e.get("ref") or ""
            if ref and (ref in row[COL["Job URL"]] or ref == row[COL["Job ID"]]):
                hit = i
                break
        if hit:
            _w(ws.batch_update, [{"range": f"G{hit}:I{hit}", "values": [[e["status"], e["applied_on"], e.get("resume", "")]]}])
        else:
            row = [""] * len(HEADERS)
            row[COL["Job ID"]] = e.get("ref", "")
            row[COL["Job Title"]] = e["role"]
            row[COL["Location"]] = e.get("location", "")
            row[COL["Bangalore"]] = "Yes" if _BLR.search(e.get("location", "")) else "No"
            row[COL["Status"]] = e["status"]
            row[COL["Applied On"]] = e["applied_on"]
            row[COL["Resume Used"]] = e.get("resume", "")
            row[COL["Job URL"]] = e.get("url", "")
            row[COL["First Seen"]] = e["applied_on"]
            row[COL["Last Update"]] = _today()
            row[COL["Notes"]] = "Seeded from Gmail receipt"
            _w(ws.append_rows, [row], value_input_option="USER_ENTERED")
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--seed", action="store_true")
    args = ap.parse_args(argv)
    book = get_book()
    if not book:
        print("No Google credentials or GOOGLE_SHEET_ID; nothing to do.")
        return 1
    if args.setup or args.seed:
        setup(book)
    if args.seed:
        print(f"seeded {seed(book)} new log rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
