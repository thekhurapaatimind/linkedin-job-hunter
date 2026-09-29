import json
from openai import OpenAI
from config import OPENAI_API_KEY

client = OpenAI(
    api_key=OPENAI_API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

POST_EVAL_PROMPT = """
You are an executive career strategist and technical recruiter.
Evaluate how well the candidate profile matches this hiring manager or tech lead post.
If score >= 70, draft a high-impact LinkedIn comment and private DM.

Candidate Profile:
{profile}

Hiring Post:
Author: {author}
Content:
{post_text}

Rules for Comment:
- Under 35 words.
- Warm, professional, mentioning 1 concrete technical skill (Java 17, Dropwizard, distributed systems, or OCI/cloud).
- Polite call-to-connect ("Sent you a DM", "Would love to connect").

Rules for Private DM:
- Under 100 words.
- Specific hook referencing their post/team.
- State 2 key achievements (e.g., zero-downtime workflows, concurrency/optimistic locking, high-throughput cloud APIs).
- Soft call-to-action (offer resume or brief 10-minute chat).

Respond ONLY with valid JSON following this schema:
{{
  "score": <integer from 0 to 100>,
  "verdict": "<STRONG_MATCH | MODERATE_MATCH | POOR_MATCH>",
  "detected_role": "<Extracted role title>",
  "matching_highlights": ["point 1", "point 2"],
  "rejection_reason": "<1-sentence reason if below 70, else 'N/A - Good fit'>",
  "public_comment_draft": "<Draft comment>",
  "private_dm_draft": "<Draft DM message>"
}}
"""

def evaluate_manager_post(candidate_profile: str, author: str, post_text: str) -> dict:
    prompt = POST_EVAL_PROMPT.format(
        profile=candidate_profile,
        author=author,
        post_text=post_text[:3500]
    )

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.2
    )

    return json.loads(response.choices[0].message.content)