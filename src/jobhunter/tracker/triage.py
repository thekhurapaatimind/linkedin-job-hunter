"""Status triage for tracker rows: decides Shortlisted / Skipped from score, experience and location.

Pure rules with no I/O, so the sheet code only has to apply the returned decisions. Rows are only ever
touched while their Status is ``New`` and they already have a Match Score (unscored rows wait for the scorer).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Set, Tuple

from jobhunter.tracker.layout import COL

_ELIGIBLE_LOCATION = re.compile(
    r"\b(bengaluru|bangalore|hyderabad|pune|gurugram|gurgaon)\b|remote.{0,20}india|india.{0,20}remote", re.I)
# Aayushi works from Bengaluru: Hyderabad and Pune are open to her, Gurugram is not.
_ELIGIBLE_LOCATION_BLR_HYD_PUNE = re.compile(
    r"\b(bengaluru|bangalore|hyderabad|pune)\b|remote.{0,20}india|india.{0,20}remote", re.I)
FINISHED = {"applied", "interview", "offer", "rejected", "closed"}
QUEUED_NOTE = "Queued to apply - awaiting Abhinav's go"


@dataclass(frozen=True)
class TriagePolicy:
    min_score: int = 60
    max_years: int = 3
    queued_note: str = QUEUED_NOTE
    eligible_location: "re.Pattern" = _ELIGIBLE_LOCATION

    def decide(self, row: list, applied: Set[Tuple[str, str]], company: str) -> Optional[Tuple[str, str]]:
        """Returns (new status, note) or None to leave the row alone."""
        if (row[COL["Status"]] or "New").strip() != "New":
            return None
        score = _number(row[COL["Match Score"]])
        if score is None:
            return None
        if (company.lower(), row[COL["Job Title"]].strip().lower()) in applied:
            return None
        if score < self.min_score:
            return "Skipped", f"Skipped - low match score ({score:g})"
        years = _number(row[COL["Min Exp (yrs)"]])
        if years is not None and years > self.max_years:
            return "Skipped", f"Skipped - asks {years:g}+ years"
        location = row[COL["Location"]]
        if row[COL["Bangalore"]] != "Yes" and not self.eligible_location.search(location):
            return "Skipped", "Skipped - location outside target cities"
        return "Shortlisted", self.queued_note


def _number(value) -> Optional[float]:
    try:
        return float(str(value).strip())
    except ValueError:
        return None


POLICIES = {
    "abhinav": TriagePolicy(),
    # SDE-2 band at about 2.3 YOE: a "3+ years" ask is fine, 4+ is a stretch that is still worth a look
    "aayushi": TriagePolicy(min_score=65, max_years=4, queued_note="Queued to apply - awaiting Aayushi's go",
                            eligible_location=_ELIGIBLE_LOCATION_BLR_HYD_PUNE),
}


def policy_for(candidate: str) -> TriagePolicy:
    return POLICIES.get(candidate.strip().lower(), TriagePolicy())
