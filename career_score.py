"""Job description fetch + Claude match scoring for the career tracker.

Needs ANTHROPIC_API_KEY (repo secret). Without it, scoring is skipped and only a regex guess of the
minimum years of experience is filled in. Model is configurable with CAREER_SCORE_MODEL.
"""
import html
import json
import os
import re

import requests

from career_profile import PROFILE

MODEL = os.getenv("CAREER_SCORE_MODEL", "claude-sonnet-5-5")
API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|–|to)?\s*(\d{1,2})?\s*\+?\s*(?:years|yrs)", re.I)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(text or "")))).strip()


def regex_min_years(text: str):
    vals = []
    for m in _YEARS.finditer(text or ""):
        ctx = text[max(0, m.start() - 80): m.end() + 80].lower()
        if "experience" in ctx or " exp" in ctx:
            n = int(m.group(1))
            if n <= 20:
                vals.append(n)
    return min(vals) if vals else None


def fetch_description(kind: str, arg, job: dict, cache: dict) -> str:
    """Best-effort job description text. Returns '' when the source does not expose one."""
    try:
        if kind == "greenhouse":
            r = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{arg}/jobs/{job['id']}", headers=HEADERS, timeout=25)
            return clean(r.json().get("content", "")) if r.ok else ""
        if kind == "ashby":
            if arg not in cache:
                data = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{arg}", headers=HEADERS, timeout=25).json()
                cache[arg] = {str(j["id"]): j.get("descriptionPlain") or clean(j.get("descriptionHtml", "")) for j in data.get("jobs", [])}
            return cache[arg].get(str(job["id"]), "")
        if kind == "lever":
            r = requests.get(f"https://api.lever.co/v0/postings/{arg}/{job['id']}", headers=HEADERS, timeout=25)
            return clean(r.json().get("descriptionPlain") or r.json().get("description", "")) if r.ok else ""
    except Exception:
        return ""
    return ""


PROMPT = """You score how well one job fits a candidate. Reply with ONE JSON object only, no prose.

CANDIDATE
{profile}

JOB
Company: {company}
Title: {title}
Location: {location}
Description:
{jd}

Return {{"min_years": <integer minimum years of experience the posting asks for, or null>,
"score": <0-100 fit>, "reason": "<max 20 words: strongest match and biggest gap>"}}
Scoring: 80+ means apply now. Judge only on verified skills; missing core stack lowers the score.
If minimum years is 5 or more, score at most 65."""


def score(company: str, job: dict, jd: str):
    """Returns {"min_years", "score", "reason"} or None when no key is set or the call fails."""
    if not API_KEY or not jd:
        return None
    body = {"model": MODEL, "max_tokens": 300,
            "messages": [{"role": "user", "content": PROMPT.format(
                profile=PROFILE, company=company, title=job.get("title", ""),
                location=job.get("location", ""), jd=jd[:9000])}]}
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=60,
                          headers={"x-api-key": API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        r.raise_for_status()
        text = "".join(b.get("text", "") for b in r.json().get("content", []))
        data = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        return {"min_years": data.get("min_years"), "score": int(data.get("score")), "reason": str(data.get("reason", ""))[:160]}
    except Exception as exc:
        print(f"[Score] {company} / {job.get('title')}: {exc}")
        return None
