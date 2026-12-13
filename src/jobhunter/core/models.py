"""Domain objects passed between layers. Plain, immutable where possible, no I/O."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import List, Optional


@dataclass(frozen=True)
class Job:
    """A role found on a company career page (career watcher)."""
    id: str
    title: str
    location: str = ""
    url: str = ""

    def normalized(self) -> "Job":
        return replace(self, title=" ".join(self.title.split()), location=" ".join(self.location.split()))


@dataclass(frozen=True)
class JobPosting:
    """A LinkedIn job listing (job hunt)."""
    job_id: str
    title: str
    company: str
    location: str = ""
    apply_url: str = ""
    posted_at: str = ""


@dataclass(frozen=True)
class JobDetail:
    description: str
    closed: bool = False


@dataclass(frozen=True)
class HiringPost:
    post_id: str
    author: str
    post_url: str
    post_text: str
    extracted_contact: str = ""


class Verdict(str, Enum):
    STRONG = "STRONG_MATCH"
    MODERATE = "MODERATE_MATCH"
    POOR = "POOR_MATCH"


@dataclass
class Evaluation:
    """Result of scoring a LinkedIn job against the candidate."""
    score: int
    verdict: Verdict = Verdict.MODERATE
    target_category: str = ""
    rejection_reason: str = "N/A"
    experience_fit: str = ""
    tech_stack_fit: str = ""
    highlights: List[str] = field(default_factory=list)
    pitch_bullets: List[str] = field(default_factory=list)

    @classmethod
    def rejected(cls, reason: str, score: int) -> "Evaluation":
        return cls(score=score, verdict=Verdict.POOR, target_category="REJECT", rejection_reason=reason,
                   experience_fit="FAIL", tech_stack_fit="N/A")


@dataclass
class PostEvaluation:
    score: int
    verdict: Verdict = Verdict.POOR
    detected_role: str = ""
    company_or_team: str = ""
    highlights: List[str] = field(default_factory=list)
    rejection_reason: str = "N/A"
    comment_draft: str = ""
    dm_draft: str = ""


@dataclass(frozen=True)
class MatchScore:
    """Career-tracker fit score for one role."""
    score: int
    min_years: Optional[int]
    reason: str
