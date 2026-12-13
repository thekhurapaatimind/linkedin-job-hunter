"""Cheap, deterministic screening that runs BEFORE any description fetch or LLM call.

Each ``ScreeningRule`` checks one thing and either passes or returns a rejection. ``ScreeningChain`` asks the
rules in order and stops at the first rejection (chain of responsibility), so a new rule is one new class.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence


@dataclass(frozen=True)
class Role:
    """What the rules can see about a role. Description is optional (title/company rules run without it)."""
    title: str
    company: str
    description: str = ""


@dataclass(frozen=True)
class Rejection:
    reason: str
    score: int


class ScreeningRule(ABC):
    score_on_reject: int = 20

    @abstractmethod
    def reason(self, role: Role) -> Optional[str]:
        """A human-readable rejection reason, or None when the role passes."""

    def check(self, role: Role) -> Optional[Rejection]:
        why = self.reason(role)
        return Rejection(why, self.score_on_reject) if why else None


class TitleRule(ScreeningRule):
    """Rejects leadership grades, non-backend functions and titles below SDE-2."""

    LEADERSHIP = [r"\bstaff\b", r"\bprincipal\b", r"\blead\b", r"\barchitect\b", r"\bdirector\b",
                  r"\bmanager\b", r"\bhead\b", r"\bvp\b", r"\bfellow\b"]
    OFF_FUNCTION = [r"\bconsultant\b", r"\bforward deployed\b", r"\bfde\b", r"\bsolutions engineer\b",
                    r"\bsales engineer\b", r"\bfrontend\b", r"\bfront end\b", r"\bui engineer\b", r"\bsdet\b",
                    r"\bqa\b", r"\btest engineer\b", r"\bsupport engineer\b"]
    JUNIOR = re.compile(r"\b(?:intern|trainee|fresher|junior|jr\.?|associate software engineer"
                        r"|sde[- ]?(?:i|1)|software (?:engineer|developer)[- ]?(?:i|1))\b")
    LEVEL_2_PLUS = re.compile(r"\b(?:ii|iii|2|3)\b")

    def reason(self, role: Role) -> Optional[str]:
        t = (role.title or "").lower()
        if any(re.search(p, t) for p in self.LEADERSHIP):
            return f"Title Filter: '{role.title}' indicates Staff/Principal/Lead/Manager grade."
        if any(re.search(p, t) for p in self.OFF_FUNCTION):
            return f"Function Filter: '{role.title}' is frontend / pre-sales / QA / support."
        if self.JUNIOR.search(t) and not self.LEVEL_2_PLUS.search(t):
            return f"Level Filter: '{role.title}' is below SDE-2."
        return None


class CompanyBlocklistRule(ScreeningRule):
    """Services / staffing firms, captive centres and the candidate's own employer."""

    score_on_reject = 25
    DEFAULT_PATTERNS = [
        # services & outsourcing
        r"\btcs\b", r"\btata consultancy", r"\binfosys\b", r"\bwipro\b", r"\bhcl", r"\btech mahindra\b",
        r"\bcognizant\b", r"\baccenture\b", r"\bcapgemini\b", r"\bltimindtree\b", r"\bltm\b", r"\bmphasis\b",
        r"\bust\b", r"\bcgi\b", r"\bdeloitte\b", r"\bkpmg\b", r"\bpwc\b", r"\bernst\b", r"\bey\b",
        r"\bntt data\b", r"\bpersistent systems\b", r"\bhexaware\b", r"\bbirlasoft\b", r"\bcoforge\b",
        r"\bzensar\b", r"\bvirtusa\b", r"\bsonata\b", r"\bcyient\b", r"\bhappiest minds\b", r"\bnagarro\b",
        r"\bepam\b", r"\bglobant\b", r"\bthoughtworks\b", r"\bsapient\b", r"\bxoriant\b", r"\bsopra\b",
        r"\bdxc\b", r"\batos\b", r"\bgenpact\b", r"\bsynechron\b", r"\baltimetrik\b", r"\bgeekyants\b",
        r"\bacl digital\b", r"\blitmus7\b",
        # retail / bank / industrial captive centres
        r"\btarget\b", r"\blowe'?s\b", r"\btesco\b", r"\bwalmart\b", r"\bfidelity\b", r"\bbnp\b", r"\baon\b",
        r"\bibm\b", r"\bwells fargo\b", r"\bhsbc\b", r"\bdeutsche\b", r"\bbarclays\b", r"\bstandard chartered\b",
        r"soci[eé]t[eé] g[eé]n", r"\bnatwest\b", r"\blloyds\b", r"\banz\b", r"\bstate street\b",
        r"\bnorthern trust\b", r"\bfiserv\b", r"\bdelta technology\b", r"\btns\b", r"\bitron\b",
        r"\bsiemens\b", r"\bbosch\b", r"\bhoneywell\b", r"\bphilips\b", r"\bhewlett\b", r"\bhpe\b",
        r"\bkirana club\b", r"\bnetsfere\b",
        # own employer
        r"^oracle\b",
        # staffing / job-board style posters
        r"\bscoutit\b", r"\bflexiple\b", r"\brecro\b", r"\bhunting ?cube\b", r"\btalentrabbit\b",
        r"\bmiamin\b", r"\bascendion\b", r"\btaglynk\b", r"\bhyrezy\b", r"\bjobgether\b", r"\bturing\b",
        r"\btoptal\b", r"\bcrossover\b", r"\brandstad\b", r"\bmanpower\b", r"\bteamlease\b", r"\bquess\b",
        r"\badecco\b", r"\bstaffing\b", r"\brecruit", r"\bconsulting\b", r"\bconsultancy\b",
    ]

    def __init__(self, extra_names: Iterable[str] = ()):
        self.patterns = self.DEFAULT_PATTERNS + [rf"\b{re.escape(n.lower())}\b" for n in extra_names if n]

    def reason(self, role: Role) -> Optional[str]:
        name = (role.company or "").lower().strip()
        if name and any(re.search(p, name) for p in self.patterns):
            return f"Company Filter: '{role.company}' is on the services/staffing/Tier-C/own-employer list."
        return None


class ExperienceRule(ScreeningRule):
    """Rejects when every stated minimum experience is at or above the limit."""

    score_on_reject = 30
    _YEARS = re.compile(r"(?P<lo>\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*(?P<hi>\d{1,2})\s*)?\+?\s*(?:years?|yrs?)\b",
                        re.I)
    # sentences about the employer, not the requirement ("founded 12 years ago")
    _BLURB = re.compile(r"(founded|established|since \d{4}|in business|our company|we have been|we've been|"
                        r"over \d+ years|more than \d+ years|for \d+ years|years ago|history of|leaders? with|"
                        r"clients? for|trusted by)", re.I)

    def __init__(self, max_min_years: int = 5):
        self.max_min_years = max_min_years

    @classmethod
    def stated_minimums(cls, description: str) -> List[int]:
        bounds: List[int] = []
        for line in re.split(r"[\n\r]+|(?<=[.;])\s+", description or ""):
            low = line.lower()
            if ("experience" not in low and "exp" not in low and "years" not in low) or cls._BLURB.search(line):
                continue
            bounds += [int(m.group("lo")) for m in cls._YEARS.finditer(line) if 0 < int(m.group("lo")) <= 40]
        return bounds

    def reason(self, role: Role) -> Optional[str]:
        bounds = self.stated_minimums(role.description)
        if bounds and min(bounds) >= self.max_min_years:
            return (f"Experience Filter: every stated requirement is {min(bounds)}+ years "
                    f"(limit {self.max_min_years}).")
        return None


class ScreeningChain:
    def __init__(self, rules: Sequence[ScreeningRule]):
        self.rules = list(rules)

    def first_rejection(self, role: Role) -> Optional[Rejection]:
        for rule in self.rules:
            rejection = rule.check(role)
            if rejection:
                return rejection
        return None

    @classmethod
    def default(cls, blocked_companies: Iterable[str] = (), max_min_years: int = 5) -> "ScreeningChain":
        return cls([TitleRule(), CompanyBlocklistRule(blocked_companies), ExperienceRule(max_min_years)])
