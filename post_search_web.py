"""Login-free discovery of LinkedIn hiring posts through a search API (Brave or Serper).

Why: the browser crawler needs a live li_at cookie, which expires every few weeks and cannot be refreshed
from GitHub Actions. LinkedIn post pages are public, so a search API finds them and plain HTTP reads them.

Status: EXPERIMENTAL. Written without network access to LinkedIn or the search APIs, so it has unit tests on
the parsing but has never run live. Set BRAVE_API_KEY (free tier) or SERPER_API_KEY to enable.
"""
import html as htmllib
import re
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup

from config import BRAVE_API_KEY, SERPER_API_KEY
from post_extractor import EMAIL_REGEX, URL_REGEX, IGNORED_URL_PATTERNS, extract_post_id

POST_URL = re.compile(r"https?://[a-z]{2,3}\.linkedin\.com/(?:posts/|feed/update/urn:li:(?:activity|share|ugcPost):)[^\s\"'<>]+")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}


def enabled() -> bool:
    return bool(BRAVE_API_KEY or SERPER_API_KEY)


STATS = {"queries": 0, "errors": 0}


def search_post_urls(query: str, limit: int = 10) -> List[str]:
    STATS["queries"] += 1
    q = f'site:linkedin.com/posts {query}'
    urls: List[str] = []
    try:
        if BRAVE_API_KEY:
            r = requests.get("https://api.search.brave.com/res/v1/web/search",
                             params={"q": q, "count": min(limit, 20), "freshness": "pw"},
                             headers={"X-Subscription-Token": BRAVE_API_KEY, "Accept": "application/json"}, timeout=20)
            r.raise_for_status()
            urls = [x.get("url", "") for x in r.json().get("web", {}).get("results", [])]
        elif SERPER_API_KEY:
            r = requests.post("https://google.serper.dev/search", json={"q": q, "num": limit, "tbs": "qdr:w", "gl": "in"},
                              headers={"X-API-KEY": SERPER_API_KEY}, timeout=20)
            r.raise_for_status()
            urls = [x.get("link", "") for x in r.json().get("organic", [])]
    except Exception as exc:
        STATS["errors"] += 1
        print(f"[WebSearch] '{query}' failed: {exc}")
    out = []
    for u in urls:
        m = POST_URL.match(u or "")
        if m:
            clean = m.group(0).split("?")[0]
            if clean not in out:
                out.append(clean)
    return out[:limit]


def parse_post_html(url: str, page_html: str) -> Optional[Dict]:
    soup = BeautifulSoup(page_html, "html.parser")

    def meta(prop):
        tag = soup.find("meta", attrs={"property": prop})
        return htmllib.unescape(tag.get("content", "")).strip() if tag else ""

    title, text = meta("og:title"), meta("og:description")
    if len(text) < 40 or "sign in" in title.lower():
        return None
    author = title.split(" on LinkedIn")[0].strip() if " on LinkedIn" in title else ""
    emails = re.findall(EMAIL_REGEX, text)
    links = [u for u in re.findall(URL_REGEX, text) if not any(i in u.lower() for i in IGNORED_URL_PATTERNS)]
    return {"post_id": extract_post_id(url), "author": author or "Hiring Lead", "post_url": url, "post_text": text,
            "extracted_contact": emails[0] if emails else (links[0] if links else url)}


def fetch_post(url: str) -> Optional[Dict]:
    try:
        r = requests.get(url, headers=UA, timeout=20)
        if r.status_code != 200:
            print(f"[WebSearch] {r.status_code} for {url}")
            return None
        return parse_post_html(url, r.text)
    except Exception as exc:
        print(f"[WebSearch] fetch failed for {url}: {exc}")
        return None
