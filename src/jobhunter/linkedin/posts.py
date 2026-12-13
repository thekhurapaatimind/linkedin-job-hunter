"""Hiring-manager posts on LinkedIn.

Two interchangeable ``PostSource`` implementations:

* ``WebSearchPostSource`` - finds public post URLs through Brave or Serper and reads them over plain HTTP.
  No login, so nothing expires.
* ``BrowserPostSource``   - Playwright with the user's ``li_at`` cookie (needed while no search API key is set).
"""
from __future__ import annotations

import hashlib
import html as htmllib
import re
import time
from abc import ABC, abstractmethod
from typing import Iterator, List, Optional, Sequence
from urllib.parse import parse_qs, quote, unquote, urlparse

import requests
from bs4 import BeautifulSoup

from jobhunter.core.http import USER_AGENT
from jobhunter.core.models import HiringPost

EMAIL = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
URL = re.compile(r'https?://[^\s<>"]+|www\.[^\s<>"]+')
IGNORED_URLS = ("linkedin.com/jobs", "linkedin.com/feed", "linkedin.com/mynetwork", "linkedin.com/messaging",
                "linkedin.com/notifications", "licdn.com")
POST_URL = re.compile(r"https?://[a-z]{2,3}\.linkedin\.com/(?:posts/|feed/update/urn:li:(?:activity|share|ugcPost):)"
                      r"[^\s\"'<>]+")

DEFAULT_QUERIES = (
    "hiring SDE 2 Java Bangalore",
    "hiring Backend Engineer Java Bangalore",
    '"my team is hiring" SDE Java',
    'hiring "distributed systems" Java Bangalore',
    '"we are hiring" backend engineer Bengaluru',
    '"we\'re hiring" software engineer Bangalore Java',
    'hiring "software engineer 2" Bengaluru',
    '"join my team" backend engineer Bangalore',
    'hiring "SDE-2" OR "SDE II" Bangalore backend',
    '"referral" hiring backend Java Bengaluru "send your resume"',
)


def extract_post_id(url: str) -> str:
    """Stable id from the activity / share / ugcPost number, else a hash of the URL without query string."""
    m = re.search(r"(?:activity[:-]|share[:-]|ugcPost[:-])(\d{10,})", url)
    if m:
        return m.group(1)
    return "u" + hashlib.sha1(url.split("?")[0].encode()).hexdigest()[:16]


def best_contact(text: str, fallback: str) -> str:
    emails = EMAIL.findall(text)
    links = [u for u in URL.findall(text) if not any(i in u.lower() for i in IGNORED_URLS)]
    return emails[0] if emails else (links[0] if links else fallback)


class PostSource(ABC):
    name = "posts"

    @abstractmethod
    def posts(self, queries: Sequence[str]) -> Iterator[HiringPost]:
        ...


class WebSearchPostSource(PostSource):
    name = "web"

    def __init__(self, brave_api_key: str = "", serper_api_key: str = "", sleep=time.sleep):
        self.brave_api_key = brave_api_key
        self.serper_api_key = serper_api_key
        self._sleep = sleep
        self.queries = 0
        self.errors = 0

    @property
    def enabled(self) -> bool:
        return bool(self.brave_api_key or self.serper_api_key)

    @property
    def all_failed(self) -> bool:
        return self.queries > 0 and self.errors == self.queries

    def search_post_urls(self, query: str, limit: int = 10) -> List[str]:
        self.queries += 1
        q = f"site:linkedin.com/posts {query}"
        urls: List[str] = []
        try:
            if self.brave_api_key:
                r = requests.get("https://api.search.brave.com/res/v1/web/search",
                                 params={"q": q, "count": min(limit, 20), "freshness": "pw"},
                                 headers={"X-Subscription-Token": self.brave_api_key, "Accept": "application/json"},
                                 timeout=20)
                r.raise_for_status()
                urls = [x.get("url", "") for x in r.json().get("web", {}).get("results", [])]
            elif self.serper_api_key:
                r = requests.post("https://google.serper.dev/search",
                                  json={"q": q, "num": limit, "tbs": "qdr:w", "gl": "in"},
                                  headers={"X-API-KEY": self.serper_api_key}, timeout=20)
                r.raise_for_status()
                urls = [x.get("link", "") for x in r.json().get("organic", [])]
        except Exception as exc:  # noqa: BLE001
            self.errors += 1
            print(f"[WebSearch] '{query}' failed: {exc}")
        out: List[str] = []
        for u in urls:
            m = POST_URL.match(u or "")
            if m and m.group(0).split("?")[0] not in out:
                out.append(m.group(0).split("?")[0])
        return out[:limit]

    @staticmethod
    def parse_post_html(url: str, page_html: str) -> Optional[HiringPost]:
        soup = BeautifulSoup(page_html, "html.parser")

        def meta(prop: str) -> str:
            tag = soup.find("meta", attrs={"property": prop})
            return htmllib.unescape(tag.get("content", "")).strip() if tag else ""

        title, text = meta("og:title"), meta("og:description")
        if len(text) < 40 or "sign in" in title.lower():
            return None
        author = title.split(" on LinkedIn")[0].strip() if " on LinkedIn" in title else ""
        return HiringPost(extract_post_id(url), author or "Hiring Lead", url, text, best_contact(text, url))

    def fetch_post(self, url: str) -> Optional[HiringPost]:
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}, timeout=20)
            if r.status_code != 200:
                print(f"[WebSearch] {r.status_code} for {url}")
                return None
            return self.parse_post_html(url, r.text)
        except Exception as exc:  # noqa: BLE001
            print(f"[WebSearch] fetch failed for {url}: {exc}")
            return None

    def posts(self, queries: Sequence[str]) -> Iterator[HiringPost]:
        for query in queries:
            for url in self.search_post_urls(query):
                post = self.fetch_post(url)
                if post:
                    yield post
                self._sleep(1.5)


class LoginExpired(RuntimeError):
    pass


class BrowserPostSource(PostSource):
    """Searches LinkedIn content with a logged-in headless Chromium. Needs ``pip install .[posts]``."""

    name = "browser"
    MENU_SELECTORS = ("button[aria-label*='control menu']", "button[aria-label*='Open control menu']",
                      "button[aria-label*='More actions']", "button[aria-label*='More options']",
                      "button.feed-shared-control-menu__trigger", "button:has(svg[data-test-icon*='overflow'])",
                      "button:has(svg[data-test-icon*='more'])")

    def __init__(self, li_at_cookie: str, posts_per_query: int = 4):
        self.cookie = li_at_cookie.strip().strip('"').strip("'")
        self.posts_per_query = posts_per_query

    def posts(self, queries: Sequence[str]) -> Iterator[HiringPost]:
        if not self.cookie:
            print("[Posts] LINKEDIN_LI_AT_COOKIE is not set, so the browser source is skipped.")
            return
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                ctx = browser.new_context(user_agent=USER_AGENT, locale="en-US", viewport={"width": 1280, "height": 900},
                                          permissions=["clipboard-read", "clipboard-write"])
                ctx.add_cookies([{"name": "li_at", "value": self.cookie, "domain": d, "path": "/", "secure": True}
                                 for d in (".linkedin.com", ".www.linkedin.com")])
                page = ctx.new_page()
                if not self._session_valid(page):
                    raise LoginExpired("li_at cookie is expired or rejected. Refresh LINKEDIN_LI_AT_COOKIE or set "
                                       "BRAVE_API_KEY / SERPER_API_KEY to use the login-free source.")
                for query in queries:
                    for url in self._search(page, query):
                        post = self._read(page, url)
                        if post:
                            yield post
                        time.sleep(1.5)
                    time.sleep(3)
            finally:
                browser.close()

    @staticmethod
    def _session_valid(page) -> bool:
        try:
            page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2000)
            return not any(w in page.url for w in ("login", "checkpoint", "authwall", "signup"))
        except Exception as exc:  # noqa: BLE001
            print(f"[Browser] session check failed: {exc}")
            return False

    @staticmethod
    def _unwrap(url: str) -> str:
        if "safety/go" in url:
            params = parse_qs(urlparse(url).query)
            if "url" in params:
                return unquote(params["url"][0])
        return url

    @staticmethod
    def _resolve_shortlink(url: str) -> str:
        if "lnkd.in" not in url:
            return url
        try:
            return requests.head(url, allow_redirects=True, timeout=5, headers={"User-Agent": USER_AGENT}).url.split("?")[0]
        except Exception:  # noqa: BLE001
            return url

    def _search(self, page, query: str) -> List[str]:
        """Post permalinks from a content search: via each post's 'Copy link to post' menu, else anchor scan."""
        urls: List[str] = []
        try:
            page.goto(f"https://www.linkedin.com/search/results/content/?keywords={quote(query)}"
                      f"&sortBy=%22date_posted%22", wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(3500)
            if any(w in page.url for w in ("login", "checkpoint", "authwall")):
                return []
            for _ in range(3):
                page.evaluate("window.scrollBy(0, 800)")
                page.wait_for_timeout(1000)
            menus = next((found for sel in self.MENU_SELECTORS if (found := page.query_selector_all(sel))), [])
            for btn in menus:
                if len(urls) >= self.posts_per_query:
                    break
                try:
                    btn.scroll_into_view_if_needed()
                    btn.click()
                    page.wait_for_timeout(500)
                    copy = page.query_selector("div[role='menuitem']:has-text('Copy link to post'), "
                                               "span:has-text('Copy link to post'), p:has-text('Copy link to post')")
                    if not copy:
                        continue
                    copy.click()
                    page.wait_for_timeout(600)
                    toast = page.query_selector("a:has-text('View post'), div[role='alert'] a")
                    found = self._unwrap(toast.get_attribute("href") or "").split("?")[0] if toast else ""
                    if not found:
                        clip = page.evaluate("navigator.clipboard.readText()").strip()
                        found = clip.split("?")[0] if ("linkedin.com" in clip or "lnkd.in" in clip) else ""
                    if found and (resolved := self._resolve_shortlink(found)) not in urls:
                        urls.append(resolved)
                except Exception:  # noqa: BLE001 - one bad card must not stop the search
                    continue
            if not urls:
                anchors = page.evaluate("""() => Array.from(document.querySelectorAll(
                    "a[href*='/feed/update/urn:li:activity:'], a[href*='/posts/']"))
                    .map(a => a.href.split('?')[0]).filter(h => !h.includes('/in/'))""")
                for u in dict.fromkeys(anchors):
                    if len(urls) >= self.posts_per_query:
                        break
                    urls.append(u)
        except Exception as exc:  # noqa: BLE001
            print(f"[Browser] search error: {exc}")
        return urls

    def _read(self, page, url: str) -> Optional[HiringPost]:
        try:
            page.goto(self._resolve_shortlink(url), wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(3000)
            final_url = page.url.split("?")[0]
            author, text = self._author(page, final_url), self._text(page)
            if not text:
                return None
            return HiringPost(extract_post_id(final_url), author, final_url, text, best_contact(text, final_url))
        except Exception as exc:  # noqa: BLE001
            print(f"[Browser] read error: {exc}")
            return None

    @staticmethod
    def _author(page, url: str) -> str:
        og = page.query_selector("meta[property='og:title']")
        t = (og.get_attribute("content") or "") if og else ""
        if " on LinkedIn" in t:
            cand = t.split(" on LinkedIn")[0].strip()
            if cand and "notification" not in cand.lower() and "sign" not in cand.lower():
                return cand
        for sel in (".update-components-actor__title", ".feed-shared-actor__name", "h1"):
            el = page.query_selector(sel)
            if el:
                txt = el.inner_text().strip().split("\n")[0].strip()
                if txt and not any(w in txt.lower() for w in ("notification", "linkedin", "feed")):
                    return txt
        m = re.search(r"/posts/([a-zA-Z0-9\-]+)_", url)
        return m.group(1).replace("-", " ").title() if m else "Hiring Lead"

    @staticmethod
    def _text(page) -> str:
        og = page.query_selector("meta[property='og:description']")
        desc = (og.get_attribute("content") or "") if og else ""
        if len(desc) > 40 and "500 million+" not in desc:
            return desc
        for sel in (".feed-shared-update-v2__description", ".attributed-text-segment-list__content",
                    ".update-components-text", "article", "main"):
            el = page.query_selector(sel)
            if el and len(txt := el.inner_text().strip()) > 40:
                lines = [ln.strip() for ln in txt.splitlines() if len(ln.strip()) > 15]
                keep = [ln for ln in lines if not any(w in ln.lower() for w in
                                                      ("like", "comment", "repost", "send", "connect", "notifications"))]
                if keep:
                    return "\n".join(keep)
        return ""


def post_sources(mode: str, web: WebSearchPostSource, browser: BrowserPostSource) -> List[PostSource]:
    """``auto`` uses the search API when a key is set, else the browser; ``web`` / ``browser`` / ``both`` force it."""
    use_web = mode in ("web", "both") or (mode == "auto" and web.enabled)
    use_browser = mode in ("browser", "both") or (mode == "auto" and not web.enabled)
    sources: List[PostSource] = []
    if use_web:
        if web.enabled:
            sources.append(web)
        else:
            print("[Posts] POST_SOURCE needs BRAVE_API_KEY or SERPER_API_KEY for the web source.")
    if use_browser:
        sources.append(browser)
    return sources
