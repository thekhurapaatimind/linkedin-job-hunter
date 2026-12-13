"""Column layout and formatting of the tracker spreadsheet (one tab per company plus an applications log)."""
from typing import Dict, List

HEADERS = ["Job ID", "Job Title", "Location", "Bangalore", "Min Exp (yrs)", "Match Score", "Status", "Applied On",
           "Resume Used", "Job URL", "First Seen", "Last Update", "Notes"]
COL: Dict[str, int] = {h: i for i, h in enumerate(HEADERS)}
STATUSES = ["New", "Shortlisted", "Applied", "Interview", "Offer", "Rejected", "Closed", "Skipped"]

LOG_TAB = "Applications Log"
LOG_HEADERS = ["Applied On", "Company", "Role", "Ref / Job ID", "Status", "Status Date", "Source", "Resume Used",
               "Next Action", "Notes"]


def letter(column: str) -> str:
    """Spreadsheet column letter of a header, e.g. letter("Job URL") == "J"."""
    return chr(ord("A") + COL[column])


def _rgb(r: float, g: float, b: float) -> dict:
    return {"red": r, "green": g, "blue": b}


def _header_style(sheet_id: int) -> List[dict]:
    return [
        {"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
                                   "fields": "gridProperties.frozenRowCount"}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True, "foregroundColor": _rgb(1, 1, 1)},
                                                       "backgroundColor": _rgb(0.13, 0.27, 0.45)}},
                        "fields": "userEnteredFormat(textFormat,backgroundColor)"}},
    ]


def _rule(sheet_id: int, rows: int, cols: int, index: int, formula: str, fmt: dict) -> dict:
    rng = {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": rows, "startColumnIndex": 0, "endColumnIndex": cols}
    return {"addConditionalFormatRule": {"index": index, "rule": {"ranges": [rng], "booleanRule": {
        "condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": formula}]}, "format": fmt}}}}


def _dropdown(sheet_id: int, rows: int, col: int, values: List[str]) -> dict:
    return {"setDataValidation": {
        "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": rows, "startColumnIndex": col,
                  "endColumnIndex": col + 1},
        "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": v} for v in values]},
                 "showCustomUi": True, "strict": False}}}


STRUCK = {"textFormat": {"strikethrough": True, "foregroundColor": _rgb(0.55, 0.55, 0.55)}}


def company_tab_format(sheet_id: int) -> List[dict]:
    """Rejected/Closed rows struck through, Applied/Interview/Offer rows green, Status as a dropdown."""
    n = len(HEADERS)
    return _header_style(sheet_id) + [
        _rule(sheet_id, 2000, n, 0, '=OR($G2="Rejected",$G2="Closed")', STRUCK),
        _rule(sheet_id, 2000, n, 1, '=OR($G2="Applied",$G2="Interview",$G2="Offer")',
              {"backgroundColor": _rgb(0.85, 0.94, 0.85)}),
        _dropdown(sheet_id, 2000, COL["Status"], STATUSES),
    ]


def log_tab_format(sheet_id: int) -> List[dict]:
    return _header_style(sheet_id) + [
        _rule(sheet_id, 3000, len(LOG_HEADERS), 0, '=$E2="Rejected"', STRUCK),
        _dropdown(sheet_id, 3000, LOG_HEADERS.index("Status"), STATUSES + ["Draft"]),
    ]
