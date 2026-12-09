"""Cheap, deterministic pre-filters that run BEFORE any LLM call or description fetch.

Everything here is data you can edit. The company lists mirror what the tracker showed:
out of 739 rows, ~32% were staffing agencies, services firms, retail/bank captive centres
or the candidate's own employer, all of which were later marked "Too Low/Service" by hand.
Extra names can be added without code via the BLOCKED_COMPANIES env var (comma separated).
"""
import os
import re
from typing import List, Optional

MAX_MIN_YEARS = int(os.getenv("MAX_MIN_YEARS", "5"))  # reject when every stated minimum is >= this

LEADERSHIP_TITLE_TRIGGERS = [
    r"\bstaff\b", r"\bprincipal\b", r"\blead\b", r"\barchitect\b",
    r"\bdirector\b", r"\bmanager\b", r"\bhead\b", r"\bvp\b", r"\bfellow\b",
]

FUNCTION_TITLE_TRIGGERS = [
    r"\bconsultant\b", r"\bforward deployed\b", r"\bfde\b", r"\bsolutions engineer\b",
    r"\bsales engineer\b", r"\bfrontend\b", r"\bfront end\b", r"\bui engineer\b",
    r"\bsdet\b", r"\bqa\b", r"\btest engineer\b", r"\bsupport engineer\b",
]

JUNIOR_TITLE = re.compile(
    r"\b(?:intern|trainee|fresher|junior|jr\.?|associate software engineer"
    r"|sde[- ]?(?:i|1)|software (?:engineer|developer)[- ]?(?:i|1))\b"
)
LEVEL_2_PLUS = re.compile(r"\b(?:ii|iii|2|3)\b")

# Services / outsourcing, retail & bank captive centres, hardware/industrial, own employer, staffing.
BLOCKED_COMPANY_PATTERNS = [
    # services & outsourcing
    r"\btcs\b", r"\btata consultancy", r"\binfosys\b", r"\bwipro\b", r"\bhcl", r"\btech mahindra\b",
    r"\bcognizant\b", r"\baccenture\b", r"\bcapgemini\b", r"\bltimindtree\b", r"\bltm\b", r"\bmphasis\b",
    r"\bust\b", r"\bcgi\b", r"\bdeloitte\b", r"\bkpmg\b", r"\bpwc\b", r"\bernst\b", r"\bey\b",
    r"\bntt data\b", r"\bpersistent systems\b", r"\bhexaware\b", r"\bbirlasoft\b", r"\bcoforge\b",
    r"\bzensar\b", r"\bvirtusa\b", r"\bsonata\b", r"\bcyient\b", r"\bhappiest minds\b", r"\bnagarro\b",
    r"\bepam\b", r"\bglobant\b", r"\bthoughtworks\b", r"\bsapient\b", r"\bxoriant\b", r"\bsopra\b",
    r"\bdxc\b", r"\batos\b", r"\bgenpact\b", r"\bsynechron\b", r"\baltimetrik\b", r"\bgeekyants\b",
    r"\bacl digital\b", r"\blitmus7\b",
    # retail / banks / industrial captive centres (playbook Tier C)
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


def _extra_patterns() -> List[str]:
    raw = os.getenv("BLOCKED_COMPANIES", "")
    return [rf"\b{re.escape(x.strip().lower())}\b" for x in raw.split(",") if x.strip()]


def blocked_company_reason(company: str) -> Optional[str]:
    name = (company or "").lower().strip()
    if not name:
        return None
    for pattern in BLOCKED_COMPANY_PATTERNS + _extra_patterns():
        if re.search(pattern, name):
            return f"Company Filter: '{company}' is on the services/staffing/Tier-C/own-employer list."
    return None


def title_reject_reason(title: str) -> Optional[str]:
    t = (title or "").lower()
    for trigger in LEADERSHIP_TITLE_TRIGGERS:
        if re.search(trigger, t):
            return f"Title Filter: '{title}' indicates Staff/Principal/Lead/Manager grade."
    for trigger in FUNCTION_TITLE_TRIGGERS:
        if re.search(trigger, t):
            return f"Function Filter: '{title}' is frontend / pre-sales / QA / support."
    if JUNIOR_TITLE.search(t) and not LEVEL_2_PLUS.search(t):
        return f"Level Filter: '{title}' is below SDE-2."
    return None


# --- experience -----------------------------------------------------------------------------
_YEARS = re.compile(
    r"(?P<lo>\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*(?P<hi>\d{1,2})\s*)?\+?\s*(?:years?|yrs?)\b",
    re.I,
)
# lines about the employer, not the requirement ("founded 12 years ago", "10+ years in business")
_BLURB = re.compile(
    r"(founded|established|since \d{4}|in business|our company|we have been|we've been|"
    r"over \d+ years|more than \d+ years|for \d+ years|years ago|history of|leaders? with|"
    r"clients? for|trusted by)",
    re.I,
)


def stated_minimum_years(description: str) -> List[int]:
    """Lower bound of every 'N years' / 'N-M years' / 'N+ years' mention on experience lines."""
    bounds: List[int] = []
    for line in re.split(r"[\n\r]+|(?<=[.;])\s+", description or ""):
        low = line.lower()
        if "experience" not in low and "exp" not in low and "years" not in low:
            continue
        if _BLURB.search(line):
            continue
        for m in _YEARS.finditer(line):
            lo = int(m.group("lo"))
            if 0 < lo <= 40:
                bounds.append(lo)
    return bounds


def experience_reject_reason(description: str) -> Optional[str]:
    bounds = stated_minimum_years(description)
    if bounds and min(bounds) >= MAX_MIN_YEARS:
        return f"Experience Filter: every stated requirement is {min(bounds)}+ years (limit {MAX_MIN_YEARS})."
    return None


# --- result shape used by evaluator.py -------------------------------------------------------
def rejection(title: str, reason: str, score: int = 20) -> dict:
    return {
        "score": score,
        "verdict": "POOR_MATCH",
        "target_category": "REJECT",
        "detected_role": title,
        "rejection_reason": reason,
        "experience_fit": "FAIL",
        "tech_stack_fit": "N/A",
        "matching_highlights": [],
        "tailored_pitch_bullets": [],
    }


def fast_reject(title: str, company: str, description: str = "") -> Optional[dict]:
    """Return a ready-made rejection dict, or None if the job should go on to the LLM."""
    for reason, score in (
        (title_reject_reason(title), 20),
        (blocked_company_reason(company), 25),
        (experience_reject_reason(description), 30),
    ):
        if reason:
            return rejection(title, reason, score)
    return None
