"""Career tracker: one tab per target company in the job-hunt spreadsheet.

Ownership of columns: the watcher fills Job ID, Title, Location, Bangalore, Min Exp, Match Score, Job URL,
First Seen and Notes; people (or the Gmail sync task) own Status, Applied On and Resume Used. Existing rows are
only ever filled where blank, so manual edits survive every run.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from jobhunter.companies.company import Company
from jobhunter.core.models import Job, MatchScore
from jobhunter.core.text import min_years_mentioned
from jobhunter.evaluation.match_scorer import MatchScorer
from jobhunter.sinks.google_sheets import SheetsGateway
from jobhunter.sources.base import JobSource
from jobhunter.tracker.layout import (COL, HEADERS, LOG_HEADERS, LOG_TAB, company_tab_format, letter,
                                      log_tab_format)
from jobhunter.tracker.triage import FINISHED, SENIOR_NOTE, TriagePolicy

_BLR = re.compile(r"\b(bengaluru|bangalore)\b", re.I)
_COUNT_ONLY = re.compile(r"^\d+ locations?$", re.I)
DEAD = {"Skipped", "Closed", "Rejected"}
_SEED_PLACEHOLDER = "Seeded from Gmail; role no longer"


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _pad(row: List[str]) -> List[str]:
    return list(row) + [""] * (len(HEADERS) - len(row))


@dataclass
class _Staged:
    source: JobSource
    jobs: List[Job]


class CareerTracker:
    def __init__(self, gateway: SheetsGateway, scorer: MatchScorer, score_budget: int = 20,
                 policy: Optional[TriagePolicy] = None):
        self.gateway = gateway
        self.policy = policy or TriagePolicy()
        self.scorer = scorer
        self.score_budget = score_budget
        self._staged: Dict[str, _Staged] = {}
        self._tabs: Optional[Dict[str, object]] = None
        self._checked: set = set()

    # ------------------------------------------------------------------ tabs
    def _tab(self, name: str, headers: List[str], fmt) -> object:
        """Returns the worksheet, creating it (headers and formatting) when missing or left half-built."""
        book = self.gateway.book()
        if self._tabs is None:
            self._tabs = {w.title: w for w in self.gateway.call(book.worksheets)}
        ws = self._tabs.get(name)
        if ws is not None:
            if name in self._checked:
                return ws
            self._checked.add(name)
            first = self.gateway.call(ws.get, "A1") or [[]]
            if first and first[0] and first[0][0]:
                return ws
        else:
            ws = self.gateway.call(book.add_worksheet, title=name, rows=400, cols=len(headers))
            self._tabs[name] = ws
            self._checked.add(name)
        self.gateway.call(ws.update, range_name="A1", values=[headers])
        self.gateway.call(book.batch_update, {"requests": fmt(ws.id)})
        return ws

    def company_tab(self, company: str):
        return self._tab(company, HEADERS, company_tab_format)

    def log_tab(self):
        return self._tab(LOG_TAB, LOG_HEADERS, log_tab_format)

    def setup(self, companies: Iterable[Company]) -> None:
        for c in companies:
            self.company_tab(c.name)
        self.log_tab()

    # ------------------------------------------------------------------ watcher sync
    def stage(self, company: str, source: JobSource, jobs: List[Job]) -> None:
        """Collect matches during the watch; written in one pass by ``flush`` so the sheet never blocks alerts."""
        self._staged[company] = _Staged(source, list(jobs))

    def flush(self) -> List[str]:
        if not self._staged:
            return []
        if not self.gateway.book():
            return ["tracker: no Google credentials / GOOGLE_SHEET_ID, skipped"]
        log, budget = [], self.score_budget
        for company, item in self._staged.items():
            try:
                added, scored = self.sync_company(company, item.source, item.jobs, budget)
                budget -= scored
                log.append(f"tracker {company}: {added} new rows, {scored} scored")
            except Exception as exc:  # noqa: BLE001 - one company must not stop the rest
                log.append(f"tracker {company}: FAILED ({exc})")
        names = list(self._staged)
        self._staged.clear()
        log += self.triage(names)
        return log

    def triage(self, companies: Iterable[str]) -> List[str]:
        """Shortlists or skips scored ``New`` rows (see ``TriagePolicy``); one read and one write per tab."""
        applied = {(r[1].strip().lower(), r[2].strip().lower())
                   for r in self.gateway.call(self.log_tab().get_all_values)[1:]
                   if len(r) > 4 and r[4].strip().lower() in FINISHED}
        log = []
        for company in companies:
            try:
                ws = self.company_tab(company)
                updates, queued, skipped = [], 0, 0
                for i, row in enumerate(self.gateway.call(ws.get_all_values)[1:], start=2):
                    row = _pad(row)
                    decision = self.policy.decide(row, applied, company)
                    if decision is None:
                        continue
                    status, note = decision
                    queued += status == "Shortlisted"
                    skipped += status == "Skipped"
                    old = row[COL["Notes"]]
                    updates += [{"range": f"{letter('Status')}{i}", "values": [[status]]},
                                {"range": f"{letter('Last Update')}{i}", "values": [[_today()]]},
                                {"range": f"{letter('Notes')}{i}", "values": [[f"{note}. {old}" if old else note]]}]
                if updates:
                    self.gateway.call(ws.batch_update, updates, value_input_option="USER_ENTERED")
                    log.append(f"triage {company}: {queued} shortlisted, {skipped} skipped")
            except Exception as exc:  # noqa: BLE001 - one tab must not stop the rest
                log.append(f"triage {company}: FAILED ({exc})")
        return log

    def _score(self, company: str, source: JobSource, job: Job) -> Tuple[Optional[MatchScore], Optional[int]]:
        jd = source.description(job)
        res = self.scorer.score(company, job, jd)
        years = res.min_years if res and res.min_years is not None else min_years_mentioned(jd)
        return res, years

    def sync_company(self, company: str, source: JobSource, jobs: List[Job], budget: int) -> Tuple[int, int]:
        """Adds new matching jobs and fills blanks on existing rows. Returns (rows added, jobs scored)."""
        ws = self.company_tab(company)
        values = self.gateway.call(ws.get_all_values)
        row_of: Dict[str, int] = {}
        for i, row in enumerate(values[1:], start=2):
            row = _pad(row)
            row_of[row[COL["Job ID"]]] = i
            row_of[row[COL["Job URL"]]] = i

        new_rows, updates, scored = [], [], 0
        for job in jobs:
            r = row_of.get(job.id) or row_of.get(job.url)
            existing = _pad(values[r - 1]) if r else None
            res, years = None, None
            status = "New" if existing is None else (existing[COL["Status"]].strip() or "New")
            unscored = existing is None or not existing[COL["Match Score"]]
            too_senior = unscored and not source.open_descriptions and self.policy.skips_title(job.title)
            # rows already skipped, closed or rejected are not worth a request or a scoring call
            if unscored and not too_senior and status not in DEAD and scored < budget:
                res, years = self._score(company, source, job)
                scored += bool(res)
                job = replace(job, location=source.location(job))
            if existing is None:
                row = self._new_row(job, res, years)
                if too_senior:
                    row[COL["Status"]], row[COL["Notes"]] = "Skipped", SENIOR_NOTE
                new_rows.append(row)
            elif too_senior and status == "New":
                updates += [{"range": f"{letter('Status')}{r}", "values": [["Skipped"]]},
                            {"range": f"{letter('Last Update')}{r}", "values": [[_today()]]},
                            {"range": f"{letter('Notes')}{r}", "values": [[SENIOR_NOTE]]}]
            else:
                updates += self._fill_blanks(r, existing, job, res, years)
        if new_rows:
            self.gateway.call(ws.append_rows, new_rows, value_input_option="USER_ENTERED")
        if updates:
            self.gateway.call(ws.batch_update, updates, value_input_option="USER_ENTERED")
        return len(new_rows), scored

    @staticmethod
    def _new_row(job: Job, res: Optional[MatchScore], years: Optional[int]) -> List:
        row: List = [""] * len(HEADERS)
        row[COL["Job ID"]] = job.id
        row[COL["Job Title"]] = job.title
        row[COL["Location"]] = job.location
        row[COL["Bangalore"]] = "Yes" if _BLR.search(job.location) else "No"
        row[COL["Min Exp (yrs)"]] = "" if years is None else years
        row[COL["Match Score"]] = res.score if res else ""
        row[COL["Status"]] = "New"
        row[COL["Job URL"]] = job.url
        row[COL["First Seen"]] = row[COL["Last Update"]] = _today()
        row[COL["Notes"]] = res.reason if res else ""
        return row

    @staticmethod
    def _fill_blanks(r: int, existing: List[str], job: Job, res: Optional[MatchScore],
                     years: Optional[int]) -> List[dict]:
        def cell(col: str, value) -> dict:
            return {"range": f"{letter(col)}{r}", "values": [[value]]}

        out = []
        if job.url and not existing[COL["Job URL"]]:
            out.append(cell("Job URL", job.url))
        old_location = existing[COL["Location"]]
        if job.location and (not old_location or _COUNT_ONLY.match(old_location)) and job.location != old_location:
            out.append(cell("Location", job.location))
            if _BLR.search(job.location):
                out.append(cell("Bangalore", "Yes"))
        if existing[COL["Notes"]].startswith(_SEED_PLACEHOLDER):
            out.append(cell("Notes", "Seeded from Gmail receipt"))
        if res and not existing[COL["Match Score"]]:
            out.append(cell("Match Score", res.score))
            if not existing[COL["Notes"]]:
                out.append(cell("Notes", res.reason))
        if years is not None and not existing[COL["Min Exp (yrs)"]]:
            out.append(cell("Min Exp (yrs)", years))
        return out

    # ------------------------------------------------------------------ seed from Gmail history
    def seed(self, path: str, companies: Iterable[Company]) -> int:
        """Loads past applications (``data/tracker_seed.json``) into the log and the matching company tabs."""
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)["applications"]
        log = self.log_tab()
        existing = {(r[1], r[3], r[0]) for r in self.gateway.call(log.get_all_values)[1:] if len(r) > 3}
        rows = [[e["applied_on"], e["company"], e["role"], e.get("ref", ""), e["status"], e.get("status_date", ""),
                 e.get("source", ""), e.get("resume", ""), e.get("next_action", ""), e.get("notes", "")]
                for e in entries if (e["company"], e.get("ref", ""), e["applied_on"]) not in existing]
        if rows:
            self.gateway.call(log.append_rows, rows, value_input_option="USER_ENTERED")
        names = {c.name for c in companies}
        for e in entries:
            if e["company"] in names:
                self._mirror_application(e)
        return len(rows)

    def _mirror_application(self, e: dict) -> None:
        ws = self.company_tab(e["company"])
        ref = e.get("match") or e.get("ref") or ""
        for i, row in enumerate(self.gateway.call(ws.get_all_values)[1:], start=2):
            row = _pad(row)
            if ref and (ref in row[COL["Job URL"]] or ref == row[COL["Job ID"]]):
                self.gateway.call(ws.batch_update, [{"range": f"G{i}:I{i}",
                                                     "values": [[e["status"], e["applied_on"], e.get("resume", "")]]}])
                return
        job = Job(e.get("ref", ""), e["role"], e.get("location", ""), e.get("url", ""))
        row = self._new_row(job, None, None)
        row[COL["Status"]] = e["status"]
        row[COL["Applied On"]] = row[COL["First Seen"]] = e["applied_on"]
        row[COL["Resume Used"]] = e.get("resume", "")
        row[COL["Notes"]] = "Seeded from Gmail receipt"
        self.gateway.call(ws.append_rows, [row], value_input_option="USER_ENTERED")
