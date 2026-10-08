import json
import time
from typing import Optional
from openai import OpenAI
from config import OPENAI_API_KEY, CANDIDATE_PROFILE

client = OpenAI(
    api_key=OPENAI_API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

PRIMARY_MODEL = "openai/gpt-oss-120b"
FALLBACK_MODEL = "openai/gpt-oss-20b"

POST_EVAL_PROMPT = """
You are a senior tech recruiter and executive career strategist for Tier-1 Product Companies and High-Paying Startups (targeting 30LPA+ fixed compensation).

Candidate Profile:
{profile}

Hiring Post:
Extracted Poster Hint: {author}
Content:
{post_text}

Extraction & Evaluation Rules:
1. Poster Name Resolution:
   - Identify the actual person who wrote or signed the post (e.g. "Sanjeebani Sahoo", "Vismaya Nair", "Rahul Sharma").
   - If the extracted poster hint is generic ("Hiring Lead" or "LinkedIn Engineering Lead"), look for the author's name in signatures, sign-offs (e.g. "Thanks, [Name]", "Reach out to [Name] at email"), or profile mentions. If still unknown, use "Engineering Hiring Lead".
2. Company Identification:
   - Identify the specific company hiring (e.g. "Oracle", "Cult.fit", "Swiggy", "Amazon", "Uber", "PhonePe", "Razorpay", "Zepto", "Fivetran", "Rippling").
   - NEVER return "Tech Company" if the post names the employer, domain, or product.
3. Role & Experience Calibration:
   - The candidate has ~2.3 YOE at Oracle Cloud Infrastructure (Tier-1 Distributed Systems) + IIT Indore degree.
   - SDE-2 / SDE II / MTS roles (2–5 YOE) are a STRONG MATCH (75–95).
   - Reject / score low (<50) for 6–10+ YOE Staff/Principal/Director roles or mass consultancies.
4. Personalized Pitch:
   - DM must greet by their real first name (e.g., "Hi Sanjeebani,", "Hi Vismaya,"). Highlight OCI distributed control plane, Java 17, and immediate 15-day availability.

Respond strictly with valid JSON:
{{
  "score": <integer 0-100>,
  "verdict": "<STRONG_MATCH | MODERATE_MATCH | POOR_MATCH>",
  "author_name": "<Full Name of Poster or 'Engineering Hiring Lead'>",
  "company": "<Specific Company Name>",
  "detected_role": "<Role Title>",
  "matching_highlights": [
    "Highlight 1: direct stack match and IIT Indore / OCI pedigree",
    "Highlight 2: distributed control plane and concurrency impact"
  ],
  "rejection_reason": "<1-sentence reason if score < 72, else 'N/A - Good fit'>",
  "public_comment_draft": "<Punchy comment under 16 words>",
  "private_dm_draft": "<Tailored private DM (60-85 words)>"
}}
"""

def evaluate_manager_post(candidate_profile: str, author: str, post_text: str) -> Optional[dict]:
    prompt = POST_EVAL_PROMPT.format(
        profile=candidate_profile,
        author=author,
        post_text=post_text[:2800]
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
            err = str(e).lower()
            if "429" in err or "rate_limit" in err:
                print(f"[PostEvaluator] 429 on {model}. Retrying with fallback...")
                time.sleep(1.5)
                continue
            print(f"[PostEvaluator] {model} error: {e}")
            break

    return None