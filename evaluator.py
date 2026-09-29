import json
from openai import OpenAI
from config import OPENAI_API_KEY

client = OpenAI(
    api_key=OPENAI_API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

EVAL_PROMPT = """
You are an expert technical hiring manager and resume strategist.
Assess how well the candidate profile matches the given job description.

Candidate Profile:
{profile}

Job Details:
Title: {title}
Company: {company}
Description:
{description}

Respond ONLY with valid JSON following this schema:
{{
  "score": <integer from 0 to 100>,
  "verdict": "<STRONG_MATCH | MODERATE_MATCH | POOR_MATCH>",
  "matching_highlights": ["point 1", "point 2"],
  "gaps_or_risks": ["point 1"],
  "rejection_reason": "<Concise 1-sentence explanation of why this role is not a fit, e.g. missing required tech stack, mismatched seniority, or unrelated domain. If it is a good fit, state 'N/A - Strong fit'>",
  "tailored_pitch_bullets": [
    "Draft 2 tailored accomplishment bullet points highlighting candidate fit for this role."
  ]
}}
"""

def evaluate_job(candidate_profile: str, title: str, company: str, description: str) -> dict:
    prompt = EVAL_PROMPT.format(
        profile=candidate_profile,
        title=title,
        company=company,
        description=description[:3500]
    )

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.2
    )

    return json.loads(response.choices[0].message.content)