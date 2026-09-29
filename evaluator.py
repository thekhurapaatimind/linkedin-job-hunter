import json
import time
from openai import OpenAI
from config import OPENAI_API_KEY, CANDIDATE_PROFILE

client = OpenAI(
    api_key=OPENAI_API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

# Use llama-3.3-70b-versatile or llama-3.1-8b-instant for fast, quota-generous evaluations
PRIMARY_MODEL = "llama-3.3-70b-versatile"
FALLBACK_MODEL = "llama-3.1-8b-instant"

POST_EVAL_PROMPT = """
You are a senior tech recruiter and executive career strategist for Tier-1 Product Companies and High-Paying Startups (targeting 30LPA+ fixed compensation).

Candidate Profile:
{profile}

Hiring Post:
Author: {author}
Content:
{post_text}

Evaluation Rules:
1. Experience Matching:
   - Candidate has ~2.3 YOE at Oracle Cloud Infrastructure (Tier-1 Distributed Systems) + IIT Indore pedigree.
   - SDE-2 / SDE II / MTS roles asking for 2-5 years are a STRONG MATCH.
   - Posts requiring 7-10+ years (Architect / Director / Staff) should be SCORED LOW (<50) and rejected.
   - Service-company mass hiring (TCS, Infosys, Cognizant, Wipro) or sub-20LPA roles should be SCORED LOW (<50).
   - High-bar product companies, fast-growing unicorns, and infra/distributed systems teams (Amazon, Uber, Swiggy, Zepto, PhonePe, InMobi, Cisco, etc.) should be SCORED HIGH (75-95) if Java/Distributed Systems match.
2. Comment Rules:
   - Punchy, professional, under 16 words.
   - Mention relevant tech (Java 17, distributed systems, OCI).
   - Example: "Hi {first_name}, strong background in Java 17 and distributed systems at OCI. Sent a DM!"
3. DM Rules:
   - Greet as "Hi {first_name}," (Use their real first name, NEVER use brackets like [Name]).
   - Strictly 60-85 words.
   - Immediately highlight: IIT Indore grad, OCI backend engineer working on high-scale control plane, zero-downtime Java REST APIs, and concurrency control.
   - Mention "15-day notice period" as a key advantage for immediate joining.
   - Polite call-to-action to review resume or hop on a brief call.

Respond ONLY with valid JSON:
{{
  "score": <integer 0-100>,
  "verdict": "<STRONG_MATCH | MODERATE_MATCH | POOR_MATCH>",
  "detected_role": "<Role Title>",
  "company_or_team": "<Identified Company/Team>",
  "matching_highlights": ["point 1", "point 2"],
  "rejection_reason": "<1-sentence reason if score < 72, else 'N/A - Good fit'>",
  "public_comment_draft": "<Punchy comment>",
  "private_dm_draft": "<Tailored private DM>"
}}
"""

def evaluate_manager_post(candidate_profile: str, author: str, post_text: str) -> dict:
    first_name = author.split()[0] if author and author != "Hiring Lead" else "there"

    prompt = POST_EVAL_PROMPT.format(
        profile=candidate_profile,
        author=author,
        first_name=first_name,
        post_text=post_text[:3000]
    )

    for model in [PRIMARY_MODEL, FALLBACK_MODEL]:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            if "429" in str(e) or "rate_limit" in str(e).lower():
                print(f"[Evaluator] 429 on {model}, attempting next model/backoff...")
                time.sleep(2)
                continue
            print(f"[Evaluator] Error: {e}")
            break

    # Graceful fallback if completely exhausted
    return {
        "score": 0,
        "verdict": "ERROR",
        "detected_role": "Backend Role",
        "rejection_reason": "LLM Quota Throttled",
        "public_comment_draft": "",
        "private_dm_draft": ""
    }