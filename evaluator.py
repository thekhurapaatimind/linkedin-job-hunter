import json
import re
import time
from typing import Optional, Union, Dict
from openai import OpenAI
from config import OPENAI_API_KEY, CANDIDATE_PROFILE

client = OpenAI(
    api_key=OPENAI_API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

PRIMARY_MODEL = "openai/gpt-oss-120b"
FALLBACK_MODEL = "openai/gpt-oss-20b"

# Strictly Staff+ and Leadership roles (Senior is intentionally omitted here)
LEADERSHIP_TITLE_TRIGGERS = [
    r"\bstaff\b", r"\bprincipal\b", r"\blead\b", r"\barchitect\b",
    r"\bdirector\b", r"\bmanager\b", r"\bhead\b", r"\bvp\b", r"\bfellow\b"
]

NON_PRODUCT_OR_SERVICES_TRIGGERS = [
    r"\bconsultant\b", r"\btcs\b", r"\binfosys\b", r"\bwipro\b",
    r"\bcognizant\b", r"\bmphasis\b", r"\btech mahindra\b", r"\bhcl\b",
    r"\bforward deployed\b", r"\bfde\b", r"\bsolutions engineer\b",
    r"\bsales engineer\b", r"\bfrontend\b", r"\bui engineer\b"
]

# Hard numerical experience stops (5+ to 12+ YOE)
EXCESSIVE_YOE_PATTERNS = [
    r"\b(?:5|6|7|8|9|10|11|12)\s*\+\s*(?:years|yrs)\b",
    r"\b(?:5|6|7|8|9|10)\s*-\s*(?:8|10|12)\s*(?:years|yrs)\b",
    r"\bminimum\s+of\s+(?:5|6|7|8)\s+years\b",
    r"\bat\s+least\s+(?:5|6|7|8)\s+years\b"
]

JOB_EVAL_PROMPT = """
You are an elite technical recruiter hiring for Aayushi Choubey (~2.3 YOE, ex-OCI MTS, 2024 IIT Indore graduate). Target: SDE-2 / L2 / Senior Software Engineer (at 2-4 YOE band) with fixed base ₹35L+.

Candidate Profile:
{profile}

Job Opportunity Details:
Title: {title}
Company: {company}
Description:
{description}

STRICT EVALUATION INSTRUCTIONS:

1. LEVELING CONTEXT:
   - Many startups, unicorns, and product firms designate Level 2 as "Senior Software Engineer" (2-4 YOE).
   - ACCEPT "Senior Software Engineer" IF the JD requires 2-4 years, 2+ years, or 3+ years.
   - REJECT if the JD mandates 5+, 6+, 7+, or 8+ years of experience.

2. HARD KNOCKOUT FILTERS (Immediate Score = 10-30, Verdict = "POOR_MATCH", target_category = "REJECT"):
   - SENIORITY MISMATCH: Role explicitly mandates >= 5 years of experience, or is a Staff / Principal / Architect / Lead / Manager position.
   - IT SERVICES / CONSULTANCIES: Reject outsourcing firms (e.g., Mphasis, Comviva, Cognizant, Wipro, Infosys, Tech Mahindra).
   - NON-CORE BACKEND: Reject Frontend UI (React/Angular-heavy), Pre-Sales / Forward Deployed (FDE), QA/SDET, or pure IT Support.

3. STRONG MATCH CRITERIA (Score = 85-98, Verdict = "STRONG_MATCH", target_category = "TIER_1_APPLY"):
   - SDE-2, Software Engineer II, Backend Engineer, or Senior Software Engineer (when calibrated for 2-4 YOE).
   - Tier-1 Product MNCs, FinTech, High-Scale Unicorns, or Hyperscalers.
   - Stack: Java, Dropwizard, Spring Boot, Python, Distributed Systems, Concurrency, Control Planes.

Respond strictly with valid JSON without markdown fences:
{{
  "score": <integer 0-100>,
  "verdict": "<STRONG_MATCH | MODERATE_MATCH | POOR_MATCH>",
  "target_category": "<TIER_1_APPLY | INTERVIEW_PRACTICE | REJECT>",
  "detected_role": "{title}",
  "rejection_reason": "<Disqualification reason if rejected, else 'N/A'>",
  "experience_fit": "<PERFECT | BORDERLINE_PASS | FAIL>",
  "tech_stack_fit": "<EXCELLENT | MODERATE | POOR>",
  "matching_highlights": [
    "<Highlight 1: Alignment with distributed systems, concurrency, or control planes>",
    "<Highlight 2: Match with Java 17, Spring Boot, Dropwizard, or Python>"
  ],
  "tailored_pitch_bullets": [
    "<Bullet 1: Quantified impact from OCI control plane / asynchronous workflows>",
    "<Bullet 2: Quantified impact from concurrency / race condition / reliability work>"
  ]
}}
"""

def evaluate_job(
    profile_or_job: Union[str, Dict],
    title: Optional[str] = None,
    company: Optional[str] = None,
    description: Optional[str] = None
) -> Optional[dict]:
    if isinstance(profile_or_job, dict):
        profile = CANDIDATE_PROFILE
        title = profile_or_job.get("title", "Software Engineer")
        company = profile_or_job.get("company", "Tech Company")
        description = profile_or_job.get("description", "") or profile_or_job.get("snippet", "")
    else:
        profile = profile_or_job or CANDIDATE_PROFILE
        title = title or "Software Engineer"
        company = company or "Tech Company"
        description = description or ""

    title_clean = title.lower()

    # 1. Fast reject on Staff, Principal, Lead, Architect, Manager
    for trigger in LEADERSHIP_TITLE_TRIGGERS:
        if re.search(trigger, title_clean):
            return {
                "score": 20,
                "verdict": "POOR_MATCH",
                "target_category": "REJECT",
                "detected_role": title,
                "rejection_reason": f"Title Filter: Role title '{title}' indicates Staff/Principal/Lead/Manager grade.",
                "experience_fit": "FAIL",
                "tech_stack_fit": "N/A",
                "matching_highlights": [],
                "tailored_pitch_bullets": []
            }

    # 2. Fast reject on non-product or services firms
    for trigger in NON_PRODUCT_OR_SERVICES_TRIGGERS:
        if re.search(trigger, title_clean) or re.search(trigger, company.lower()):
            return {
                "score": 25,
                "verdict": "POOR_MATCH",
                "target_category": "REJECT",
                "detected_role": title,
                "rejection_reason": "Function Filter: IT services, pre-sales, or frontend profile.",
                "experience_fit": "FAIL",
                "tech_stack_fit": "N/A",
                "matching_highlights": [],
                "tailored_pitch_bullets": []
            }

    # 3. Fast reject on explicit 5+ to 10+ year requirements in the description
    desc_clean = description.lower() if description else ""
    for pattern in EXCESSIVE_YOE_PATTERNS:
        if re.search(pattern, desc_clean):
            return {
                "score": 30,
                "verdict": "POOR_MATCH",
                "target_category": "REJECT",
                "detected_role": title,
                "rejection_reason": "Experience Filter: Description explicitly requires 5+ years of experience.",
                "experience_fit": "FAIL",
                "tech_stack_fit": "N/A",
                "matching_highlights": [],
                "tailored_pitch_bullets": []
            }

    # 4. Parse up to 6000 characters so bottom requirement sections are preserved
    clean_description = description[:6000] if description else ""

    prompt = JOB_EVAL_PROMPT.format(
        profile=profile,
        title=title,
        company=company,
        description=clean_description
    )

    for model in [PRIMARY_MODEL, FALLBACK_MODEL]:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1
            )
            raw_content = response.choices[0].message.content.strip()
            data = json.loads(raw_content)

            # Defensive fallbacks
            if "match_highlights" in data and "matching_highlights" not in data:
                data["matching_highlights"] = data["match_highlights"]
            if "outreach_pitch" in data and "tailored_pitch_bullets" not in data:
                data["tailored_pitch_bullets"] = [data["outreach_pitch"]]
            if not isinstance(data.get("matching_highlights"), list):
                data["matching_highlights"] = []
            if not isinstance(data.get("tailored_pitch_bullets"), list):
                data["tailored_pitch_bullets"] = []

            return data

        except Exception as e:
            err_msg = str(e).lower()
            if "429" in err_msg or "rate_limit" in err_msg:
                print(f"[JobEvaluator] 429 on {model}. Retrying with fallback...")
                time.sleep(1.5)
                continue
            print(f"[JobEvaluator] {model} evaluation error: {e}")
            break

    return None