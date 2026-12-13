import html
import re
from typing import Optional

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
