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
You are an elite technical recruiter and hiring strategist for Tier-1 Product Companies, MAANG, and High-Growth Tech Unicorns (targeting 35LPA-40LPA+ CTC).

Candidate Profile:
{profile}

Job Opportunity Details:
Title: {title}
Company: {company}
Description:
{description}

Strict Evaluation Rules:

1. HARD KNOCKOUT FILTERS (Immediate Score = 0-30, Verdict = "POOR_MATCH"):
   - Years of Experience Mismatch: Reject immediately if the JD explicitly mandates >= 4, 5, 7, 8, or 10+ years of experience (e.g., Senior, Staff, Principal, Architect, Director). Target sweet spot is 1-4 years (SDE-2 / SWE II / L4).
   - Service-Based / Staffing Consultancies: Reject IT outsourcing and services firms (e.g., TCS, Infosys, Wipro, Cognizant, Capgemini, Accenture, LTIMindtree, HCL, Tech Mahindra, Hexaware, Persistent, etc.) or contract agencies.
   - Frontend / Full-Stack Gate: Reject if the role mandates >= 2 years of frontend UI development (React, Angular, Vue, WebGL) as a core gate. The candidate is strictly a core Backend & Distributed Systems engineer.
   - Low Compensation / Non-Core: Reject QA/SDET, IT support, DevOps-only without development, or roles with fixed base under 25 LPA.

2. POSITIVE SCORING BANDS (75 - 100):
   - TOP TARGETS (Score 88-98, Verdict = "STRONG_MATCH"):
     * Tier-1 Product MNCs (Google, LinkedIn, Uber, Microsoft, Amazon, Stripe, Atlassian, Rubrik, Databricks).
     * High-Concurrency Streaming / FinTech / Tier-1 Unicorns (JioHotstar, Swiggy, Zepto, PhonePe, Razorpay, Flipkart, InMobi).
     * Core fit: Java 17, Spring Boot, Dropwizard, Distributed Systems, High Concurrency, Multithreading, Asynchronous Workflows, Cloud Control Planes, Microservices.
   - INTERVIEW PRACTICE TARGETS (Score 75-85, Verdict = "MODERATE_MATCH"):
     * Mid-tier product firms or profitable scale-ups (e.g., ixigo, Bajaj Broking, CarePredict) that test heavy DSA, concurrency, and LLD system design, even if total compensation is below 35 LPA.

3. REQUIRED JSON OUTPUT:
   - "verdict": Must be strictly one of "STRONG_MATCH", "MODERATE_MATCH", or "POOR_MATCH".
   - "target_category": Must be one of "TIER_1_APPLY", "INTERVIEW_PRACTICE", or "REJECT".
   - "matching_highlights": 2-3 specific technical matches between the JD and candidate's OCI / IIT background.
   - "tailored_pitch_bullets": Exactly 2 high-impact, quantifiable bullet points mapping candidate's concurrency, Java, or control plane achievements to this specific role.

Respond strictly with valid JSON:
{{
  "score": ,
  "verdict": "",
  "target_category": "",
  "detected_role": "{title}",
  "rejection_reason": "",
  "experience_fit": "",
  "tech_stack_fit": "",
  "matching_highlights": [
    "Highlight 1: Alignment with distributed systems, concurrency, or cloud infrastructure",
    "Highlight 2: Match with Java 17, Spring Boot, microservices, or database requirements"
  ],
  "tailored_pitch_bullets": [
    "Bullet 1: Relevant quantified impact from OCI control plane / asynchronous workflows.",
    "Bullet 2: Relevant quantified impact from concurrency / race condition / reliability work."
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