"""Job description fetch + Claude match scoring for the career tracker.

Needs CLAUDE_CODE_OAUTH_TOKEN (uses a Claude subscription via the claude CLI) or ANTHROPIC_API_KEY
(billed API credits). Without either, scoring is skipped and only a regex guess of the
minimum years of experience is filled in. Model is configurable with CAREER_SCORE_MODEL.
"""
import html
import json
import os
import re
import shutil
import subprocess

import requests

from career_profile import PROFILE

MODEL = os.getenv("CAREER_SCORE_MODEL", "claude-sonnet-5-5")
API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OAUTH_TOKEN = os.getenv("CLAUDE_CODE_OAUTH_TOKEN", "")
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


def _parse(text: str):
    data = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
    return {"min_years": data.get("min_years"), "score": int(data.get("score")), "reason": str(data.get("reason", ""))[:160]}


def _via_cli(prompt: str) -> str:
    env = {**os.environ, "CLAUDE_CODE_OAUTH_TOKEN": OAUTH_TOKEN}
    env.pop("ANTHROPIC_API_KEY", None)  # make sure the subscription token is the credential used
    out = subprocess.run(["claude", "-p", prompt, "--model", MODEL, "--output-format", "text"],
                         capture_output=True, text=True, timeout=120, env=env)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout)[:200])
    return out.stdout


def _via_api(prompt: str) -> str:
    body = {"model": MODEL, "max_tokens": 300, "messages": [{"role": "user", "content": prompt}]}
    r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=60,
                      headers={"x-api-key": API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json().get("content", []))


def score(company: str, job: dict, jd: str):
    """Returns {"min_years", "score", "reason"} or None when no credential is set or the call fails."""
    use_cli = bool(OAUTH_TOKEN) and shutil.which("claude") is not None
    if not jd or not (use_cli or API_KEY):
        return None
    prompt = PROMPT.format(profile=PROFILE, company=company, title=job.get("title", ""),
                           location=job.get("location", ""), jd=jd[:9000])
    try:
        return _parse(_via_cli(prompt) if use_cli else _via_api(prompt))
    except Exception as exc:
        print(f"[Score] {company} / {job.get('title')}: {exc}")
        return None
