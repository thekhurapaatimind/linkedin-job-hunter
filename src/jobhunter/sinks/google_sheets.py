"""Google Sheets access shared by the job log, the posts tab and the career tracker."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime
from typing import Any, Callable, Dict, Set, Tuple

from jobhunter.core.models import Evaluation, HiringPost, JobPosting, PostEvaluation
from jobhunter.sinks.base import Sink

SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]


class SheetsGateway:
    """Opens the spreadsheet once per run (auth and metadata are the slow part) and paces API calls.

    Google allows about 60 reads and 60 writes per minute per user, so ``call`` spaces calls out and retries
    on HTTP 429.
    """

    def __init__(self, sheet_id: str, creds_json: str = "", min_interval: float = 1.1,
                 sleep: Callable[[float], None] = time.sleep):
        self.sheet_id = sheet_id
        self.creds_json = creds_json
        self.min_interval = min_interval
        self._sleep = sleep
        self._book = None
        self._opened = False
        self._last_call = 0.0
        self._column_cache: Dict[Tuple[int, int], Set[str]] = {}

    def book(self):
        if self._opened:
            return self._book
        self._opened = True
        if not self.sheet_id:
            return None
        try:
            import gspread

            if self.creds_json and os.path.exists(self.creds_json):
                client = gspread.service_account(filename=self.creds_json, scopes=SCOPES)
            elif self.creds_json:
                client = gspread.service_account_from_dict(json.loads(self.creds_json), scopes=SCOPES)
            elif os.path.exists("google_creds.json"):
                client = gspread.service_account(filename="google_creds.json", scopes=SCOPES)
            else:
                return None
            self._book = client.open_by_key(self.sheet_id)
        except Exception as exc:  # noqa: BLE001
            print(f"[Sheets] Could not open spreadsheet: {exc}")
        return self._book

    def call(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        for attempt in range(5):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                self._sleep(wait)
            self._last_call = time.time()
            try:
                return fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                if "429" in str(exc) and attempt < 4:
                    self._sleep(35)
                    continue
                raise

    def worksheet(self, name: str, cols: int = 12):
        book = self.book()
        if not book:
            return None
        try:
            return book.worksheet(name)
        except Exception:  # noqa: BLE001
            return book.add_worksheet(title=name, rows=1000, cols=cols)

    def column_values(self, ws, col: int) -> Set[str]:
        """Cached set of a column's values, used for de-duplication within a run."""
        key = (ws.id, col)
        if key not in self._column_cache:
            try:
                self._column_cache[key] = set(ws.col_values(col))
            except Exception as exc:  # noqa: BLE001
                print(f"[Sheets] Could not read existing values ({exc}); duplicates are possible this run.")
                self._column_cache[key] = set()
        return self._column_cache[key]


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _bullets(items) -> str:
    return "\n".join(f"• {str(b).lstrip('• ')}" for b in items if b)


class SheetJobSink(Sink[JobPosting, Evaluation]):
    """Appends a high-fit LinkedIn job to the first tab (Date, Company, Title, Score, Verdict, Status, Location,
    Apply URL, Bullets, Notes, Rejection reason)."""

    name = "Sheets"
    URL_COLUMN = 8

    def __init__(self, gateway: SheetsGateway):
        self.gateway = gateway

    def publish(self, job: JobPosting, ev: Evaluation) -> None:
        book = self.gateway.book()
        if not book:
            print("[Sheets] Credentials or GOOGLE_SHEET_ID missing; skipped.")
            return
        sheet = book.sheet1
        seen = self.gateway.column_values(sheet, self.URL_COLUMN)
        if job.apply_url and job.apply_url in seen:
            return
        sheet.append_row([_today(), job.company, job.title, ev.score, ev.verdict.value, "New Match", job.location,
                          job.apply_url, _bullets(ev.pitch_bullets), "", ev.rejection_reason],
                         value_input_option="USER_ENTERED")
        seen.add(job.apply_url)
        print(f"[Sheets] Appended: {job.title} @ {job.company}")


class SheetPostSink(Sink[HiringPost, PostEvaluation]):
    name = "Sheets posts"
    TAB = "Hiring Manager Posts"
    HEADERS = ["Date Discovered", "Author Name", "Company", "Target Role", "Match Score", "Verdict", "Status",
               "Post URL", "Highlights / Excerpt", "Contact", "Comment draft", "DM draft"]
    URL_COLUMN = 8

    def __init__(self, gateway: SheetsGateway):
        self.gateway = gateway
        self._header_checked = False

    def publish(self, post: HiringPost, ev: PostEvaluation) -> None:
        ws = self.gateway.worksheet(self.TAB)
        if ws is None:
            return
        if not self._header_checked:
            self._header_checked = True
            if not ws.acell("A1").value:
                ws.append_row(self.HEADERS)
            elif not ws.acell("K1").value:  # older 9/10-column layout: relabel J1:L1
                ws.update(range_name="J1:L1", values=[self.HEADERS[9:]])
        seen = self.gateway.column_values(ws, self.URL_COLUMN)
        if post.post_url in seen:
            return
        ws.append_row([_today(), post.author, ev.company_or_team, ev.detected_role, ev.score, ev.verdict.value,
                       "New Lead", post.post_url, _bullets(ev.highlights), post.extracted_contact,
                       ev.comment_draft, ev.dm_draft], value_input_option="USER_ENTERED")
        seen.add(post.post_url)

