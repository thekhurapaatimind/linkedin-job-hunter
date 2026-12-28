import html
import json
import re
from typing import Optional

from bs4 import BeautifulSoup

_TAGS = re.compile(r"<[^>]+>")
_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|–|to)?\s*(\d{1,2})?\s*\+?\s*(?:years|yrs)", re.I)


def html_to_text(text: str) -> str:
    """Strip tags from (possibly double-escaped) HTML and collapse whitespace."""
    return re.sub(r"\s+", " ", _TAGS.sub(" ", html.unescape(html.unescape(text or "")))).strip()


def min_years_mentioned(text: str) -> Optional[int]:
    """Smallest 'N years' figure that sits near the word 'experience', or None."""
    vals = []
    for m in _YEARS.finditer(text or ""):
        ctx = text[max(0, m.start() - 80): m.end() + 80].lower()
        if "experience" in ctx or " exp" in ctx:
            n = int(m.group(1))
            if n <= 20:
                vals.append(n)
    return min(vals) if vals else None


def page_description(page: str) -> str:
    """Job description from a public job page: the schema.org JobPosting block, else the visible text.

    Returns '' when the page does not read like a job description (for example an empty JavaScript shell), so a
    role is never scored on menu text.
    """
    soup = BeautifulSoup(page or "", "html.parser")
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "", strict=False)
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph") or [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                text = html_to_text(item.get("description") or "")
                if len(text) >= 300:  # Palo Alto Networks publishes the placeholder "Test" here
                    return text
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", (soup.find("main") or soup).get_text(" ", strip=True))
    return text if len(text) >= 600 and re.search(r"experience|qualification", text, re.I) else ""
