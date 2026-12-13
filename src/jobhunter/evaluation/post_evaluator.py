"""Scores a hiring-manager post and drafts a comment and a DM."""
from __future__ import annotations

import re

from jobhunter.config.candidates import CandidateProfile
from jobhunter.core.models import HiringPost, PostEvaluation, Verdict
from jobhunter.evaluation.coerce import clamp_score, to_str_list
from jobhunter.evaluation.prompts import POST_EVALUATION
from jobhunter.llm.base import LLMClient
from jobhunter.screening.rules import CompanyBlocklistRule, Role

HIRING_INTENT = re.compile(
    r"\b(we(?:'re| are)? hiring|is hiring|are hiring|hiring for|hiring:|open (?:role|position)s?|"
    r"join (?:my|our) team|looking for (?:a |an )?(?:\w+ ){0,3}(?:engineer|developer|sde)|"
    r"job opening|vacanc(?:y|ies)|send (?:your )?(?:cv|resume)|apply (?:now|here))\b", re.I)


def looks_like_hiring_post(text: str) -> bool:
    return bool(HIRING_INTENT.search(text or ""))


class PostEvaluator:
    def __init__(self, llm: LLMClient, candidate: CandidateProfile, blocklist: CompanyBlocklistRule):
        self.llm = llm
        self.candidate = candidate
        self.blocklist = blocklist

    def evaluate(self, post: HiringPost) -> PostEvaluation:
        """Raises RateLimited / LLMError. Non-hiring posts are rejected without an LLM call."""
        if not looks_like_hiring_post(post.post_text):
            return PostEvaluation(score=0, rejection_reason="not a hiring post")
        c = self.candidate
        first = post.author.split()[0] if post.author and post.author != "Hiring Lead" else "there"
        data = self.llm.complete_json(POST_EVALUATION.format(
            candidate=c.first_name, headline=c.headline, target=c.target, notice=c.notice_period,
            profile=c.details, author=post.author, first_name=first, post_text=post.post_text[:3500]))
        try:
            verdict = Verdict(str(data.get("verdict", "")).upper())
        except ValueError:
            verdict = Verdict.POOR
        result = PostEvaluation(
            score=clamp_score(data.get("score")), verdict=verdict,
            detected_role=str(data.get("detected_role") or ""), company_or_team=str(data.get("company_or_team") or ""),
            highlights=to_str_list(data.get("matching_highlights")),
            rejection_reason=str(data.get("rejection_reason") or "N/A"),
            comment_draft=str(data.get("public_comment_draft") or ""), dm_draft=str(data.get("private_dm_draft") or ""))
        blocked = self.blocklist.reason(Role(title="", company=post.post_text[:300]))
        if blocked:
            result.score = min(result.score, 40)
            result.rejection_reason = blocked
        return result
