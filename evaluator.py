import json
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

JOB_EVAL_PROMPT = """
You are a senior tech recruiter and career strategist for Tier-1 Product Companies and High-Paying Startups (targeting 30LPA+ fixed compensation).

Candidate Profile:
{profile}

Job Opportunity Details:
Title: {title}
Company: {company}
Description:
{description}

Evaluation Rules:
1. Experience & Tier Calibration:
   - Candidate has ~2.3 YOE as Member Technical Staff at Oracle Cloud Infrastructure (Distributed Systems / High-Scale Control Plane) with an IIT Indore B.Tech degree.
   - Roles titled SDE-2, SDE II, Software Engineer 2, or MTS asking for 2-5 years are a STRONG MATCH (75-95).
   - Reject or score low (<50) any roles requiring 6-10+ years (Principal, Staff, Architect, Engineering Director).
   - Reject service IT mass-consultancies (TCS, Infosys, Cognizant, Wipro) or sub-20LPA positions.
   - High-bar product teams, unicorns, and infra/distributed systems organizations (Amazon, Uber, Swiggy, Zepto, PhonePe, InMobi, Cisco, Rubrik, Stripe, etc.) matching Java, microservices, and concurrency should be SCORED HIGH (75-95).
2. Matching Highlights:
   - Provide 2-3 short, bullet points explaining candidate's direct technical alignment with the role.
3. Tailored Pitch Bullets:
   - Exactly 2 concise bullet points mapping candidate's OCI distributed systems / Java 17 / concurrency achievements directly to the role requirements.

Respond strictly with valid JSON:
{{
  "score": <integer 0-100>,
  "verdict": "<STRONG_MATCH | MODERATE_MATCH | POOR_MATCH>",
  "detected_role": "{title}",
  "rejection_reason": "<1-sentence reason if score < 72, else 'N/A - Good fit'>",
  "matching_highlights": [
    "Highlight 1: IIT Indore + OCI backend distributed control plane alignment",
    "Highlight 2: Production Java 17 and microservices stack match"
  ],
  "tailored_pitch_bullets": [
    "Engineered zero-downtime Java 17 REST APIs and state-machine asynchronous workflows for large-scale compute decommissioning at OCI.",
    "Mitigated NUMA-aware instance placement race conditions, eliminating stale-capacity failures and retry storms during massive parallel provisioning."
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

    prompt = JOB_EVAL_PROMPT.format(
        profile=profile,
        title=title,
        company=company,
        description=description[:2400]
    )

    for model in [PRIMARY_MODEL, FALLBACK_MODEL]:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1
            )
            data = json.loads(response.choices[0].message.content)

            # Defensive fallback mapping to ensure downstream consumers never receive empty lists
            if "match_highlights" in data and "matching_highlights" not in data:
                data["matching_highlights"] = data["match_highlights"]
            if "outreach_pitch" in data and "tailored_pitch_bullets" not in data:
                data["tailored_pitch_bullets"] = [data["outreach_pitch"]]

            return data

        except Exception as e:
            err_msg = str(e).lower()
            if "429" in err_msg or "rate_limit" in err_msg:
                print(f"[JobEvaluator] 429 on {model}. Trying fallback...")
                time.sleep(1.5)
                continue
            print(f"[JobEvaluator] {model} error: {e}")
            break

    # Return None so main.py does not persist a false 0-score
    return None