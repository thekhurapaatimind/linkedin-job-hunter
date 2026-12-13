"""Scores a LinkedIn job for one candidate: screening rules first (free), then the LLM."""
from __future__ import annotations

from jobhunter.config.candidates import CandidateProfile
from jobhunter.core.models import Evaluation, JobPosting, Verdict
from jobhunter.evaluation.coerce import clamp_score, to_str_list
from jobhunter.evaluation.prompts import JOB_EVALUATION
from jobhunter.llm.base import LLMClient
from jobhunter.screening.rules import Role, ScreeningChain

MAX_DESCRIPTION_CHARS = 6000


def to_evaluation(data: dict) -> Evaluation:
    """Normalise model output and stop the headline score contradicting the model's own sub-ratings.

    Without these caps, 739 tracker rows bunched between 78 and 92 (median 85), so almost nothing was filtered.
    """
    score = clamp_score(data.get("score"))
    category = str(data.get("target_category", "")).upper()
    exp_fit = str(data.get("experience_fit", "")).upper()
    stack_fit = str(data.get("tech_stack_fit", "")).upper()
    if category == "REJECT" or exp_fit == "FAIL":
        score = min(score, 45)
    if stack_fit == "POOR":
        score = min(score, 60)
    if exp_fit == "BORDERLINE_PASS":
        score = min(score, 84)

    try:
        verdict = Verdict(str(data.get("verdict", "")).upper())
    except ValueError:
        verdict = Verdict.MODERATE
    if score < 70:
        verdict = Verdict.POOR
    elif score < 85 and verdict is Verdict.STRONG:
        verdict = Verdict.MODERATE

    return Evaluation(
        score=score, verdict=verdict, target_category=category, experience_fit=exp_fit, tech_stack_fit=stack_fit,
        rejection_reason=str(data.get("rejection_reason") or "N/A"),
        highlights=to_str_list(data.get("matching_highlights", data.get("match_highlights"))),
        pitch_bullets=to_str_list(data.get("tailored_pitch_bullets", data.get("outreach_pitch"))),
    )


class JobEvaluator:
    def __init__(self, llm: LLMClient, screening: ScreeningChain, candidate: CandidateProfile):
        self.llm = llm
        self.screening = screening
        self.candidate = candidate

    def prescreen(self, posting: JobPosting, description: str = "") -> Evaluation | None:
        rejection = self.screening.first_rejection(Role(posting.title, posting.company, description))
        return Evaluation.rejected(rejection.reason, rejection.score) if rejection else None

    def evaluate(self, posting: JobPosting, description: str) -> Evaluation:
        """Raises RateLimited (stop the run) or LLMError (skip this job)."""
        early = self.prescreen(posting, description)
        if early:
            return early
        c = self.candidate
        prompt = JOB_EVALUATION.format(
            name=c.name, headline=c.headline, target=c.target, notice=c.notice_period, profile=c.details,
            title=posting.title, company=posting.company, description=description[:MAX_DESCRIPTION_CHARS])
        return to_evaluation(self.llm.complete_json(prompt))
