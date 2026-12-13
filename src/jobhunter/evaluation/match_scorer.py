"""Career-tracker fit score (0-100, minimum years, one-line reason) for a career-page role."""
from __future__ import annotations

from typing import Optional

from jobhunter.config.candidates import CandidateProfile
from jobhunter.core.errors import LLMError
from jobhunter.core.models import Job, MatchScore
from jobhunter.evaluation.coerce import clamp_score
from jobhunter.evaluation.prompts import MATCH_SCORE
from jobhunter.llm.base import LLMClient


class MatchScorer:
    def __init__(self, llm: Optional[LLMClient], candidate: CandidateProfile):
        self.llm = llm
        self.candidate = candidate

    @property
    def enabled(self) -> bool:
        return self.llm is not None

    def score(self, company: str, job: Job, description: str) -> Optional[MatchScore]:
        """None when scoring is off, there is no description, or the call fails (row stays unscored)."""
        if not self.llm or not description:
            return None
        prompt = MATCH_SCORE.format(profile=self.candidate.details, company=company, title=job.title,
                                    location=job.location, jd=description[:9000])
        try:
            data = self.llm.complete_json(prompt)
            years = data.get("min_years")
            return MatchScore(score=clamp_score(data.get("score")),
                              min_years=int(years) if isinstance(years, (int, float)) else None,
                              reason=str(data.get("reason", ""))[:160])
        except (LLMError, ValueError, TypeError) as exc:
            print(f"[Score] {company} / {job.title}: {exc}")
            return None
