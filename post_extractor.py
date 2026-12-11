import os
import re
from typing import Dict, Optional, List
from urllib.parse import quote, unquote, urlparse, parse_qs
import requests
from dotenv import load_dotenv

load_dotenv()

LI_AT_COOKIE = os.getenv("LINKEDIN_LI_AT_COOKIE", "")

EMAIL_REGEX = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
URL_REGEX = r'https?://[^\s<>"]+|www\.[^\s<>"]+'

IGNORED_URL_PATTERNS = [
    "linkedin.com/jobs",
    "linkedin.com/feed",
    "linkedin.com/mynetwork",
    "linkedin.com/messaging",
    "linkedin.com/notifications",
    "licdn.com"
]

MANAGER_POST_QUERIES = [
    'hiring SDE 2 Java Bangalore',
    'hiring Backend Engineer Java Bangalore',
    '"my team is hiring" SDE Java',
    'hiring "distributed systems" Java Bangalore',
    '"we are hiring" backend engineer Bengaluru',
    '"we\'re hiring" software engineer Bangalore Java',
    'hiring "software engineer 2" Bengaluru',
    '"join my team" backend engineer Bangalore',
    'hiring "SDE-2" OR "SDE II" Bangalore backend',
    '"referral" hiring backend Java Bengaluru "send your resume"',
]

def extract_post_id(url: str) -> str:
    """Stable id from the activity / share / ugcPost number. The old code took the last '-' chunk of the URL,
    which for /posts/<name>_<slug>-<id>-<4 char suffix> is the random suffix, so different posts collided."""
    m = re.search(r"(?:activity[:-]|share[:-]|ugcPost[:-])(\d{10,})", url)
    if m:
        return m.group(1)
    import hashlib
    return "u" + hashlib.sha1(url.split("?")[0].encode()).hexdigest()[:16]


def session_is_valid(page) -> bool:
    """One cheap check before crawling: an expired li_at cookie bounces to the authwall."""
    try:
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(2000)
        return not any(w in page.url for w in ("login", "checkpoint", "authwall", "signup"))
    except Exception as exc:
        print(f"[PostCrawler] Session check failed: {exc}")
        return False


def unwrap_safety_url(raw_url: str) -> str:
    """Decodes LinkedIn redirect wrappers to reveal original links."""
    if "safety/go" in raw_url:
        parsed = urlparse(raw_url)
        params = parse_qs(parsed.query)
        if "url" in params:
            return unquote(params["url"][0])
    return raw_url

def resolve_shortlink(url: str) -> str:
    """Resolves lnkd.in redirects via lightweight HTTP HEAD to prevent Playwright loops."""
    if "lnkd.in" in url:
        try:
            resp = requests.head(url, allow_redirects=True, timeout=5, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
            })
            return resp.url.split("?")[0]
        except Exception:
            return url
    return url

def search_hiring_posts(query: str, page, max_posts: int = 5) -> List[str]:
    """
    Searches LinkedIn posts using an active authenticated browser page,
    extracts the exact share permalink via 3-dots 'Copy link to post' or card anchors.
    """
    post_urls = []
    encoded_query = quote(query)
    search_url = (
        f"https://www.linkedin.com/search/results/content/"
        f"?keywords={encoded_query}&sortBy=%22date_posted%22"
    )

    try:
        print(f"\n[PostCrawler] Searching: {query}")
        page.goto(search_url, wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(3500)

        current_url = page.url
        if any(w in current_url for w in ["login", "checkpoint", "authwall"]):
            print(f"[PostCrawler] Warning: Hit authwall ({current_url}). Session invalid.")
            return []

        # Smooth hydration scroll
        for _ in range(3):
            page.evaluate("window.scrollBy(0, 800)")
            page.wait_for_timeout(1000)

        selectors = [
            "button[aria-label*='control menu']",
            "button[aria-label*='Open control menu']",
            "button[aria-label*='More actions']",
            "button[aria-label*='More options']",
            "button.feed-shared-control-menu__trigger",
            "button:has(svg[data-test-icon*='overflow'])",
            "button:has(svg[data-test-icon*='more'])"
        ]

        three_dots_buttons = []
        for sel in selectors:
            found = page.query_selector_all(sel)
            if found:
                three_dots_buttons = found
                break

        print(f"[PostCrawler] Found {len(three_dots_buttons)} post action menus.")

        for btn in three_dots_buttons:
            if len(post_urls) >= max_posts:
                break
            try:
                btn.scroll_into_view_if_needed()
                btn.click()
                page.wait_for_timeout(500)

                copy_opt = page.query_selector(
                    "div[role='menuitem']:has-text('Copy link to post'), "
                    "span:has-text('Copy link to post'), "
                    "p:has-text('Copy link to post')"
                )
                if copy_opt:
                    copy_opt.click()
                    page.wait_for_timeout(600)

                    found_url = ""
                    toast_a = page.query_selector("a:has-text('View post'), div[role='alert'] a")
                    if toast_a:
                        href = toast_a.get_attribute("href") or ""
                        found_url = unwrap_safety_url(href).split("?")[0]

                    if not found_url:
                        clip_text = page.evaluate("navigator.clipboard.readText()").strip()
                        if "linkedin.com" in clip_text or "lnkd.in" in clip_text:
                            found_url = clip_text.split("?")[0]

                    if found_url:
                        resolved = resolve_shortlink(found_url)
                        if resolved not in post_urls:
                            post_urls.append(resolved)
                            print(f"  -> Extracted post permalink: {resolved}")
            except Exception:
                continue

        # Fallback anchor scan
        if not post_urls:
            raw_links = page.evaluate("""() => {
                const links = [];
                const anchors = Array.from(document.querySelectorAll("a[href*='/feed/update/urn:li:activity:'], a[href*='/posts/']"));
                for (const a of anchors) {
                    const href = a.href.split('?')[0];
                    if (!links.includes(href) && !href.includes('/in/')) {
                        links.push(href);
                    }
                }
                return links;
            }""")
            for url in raw_links:
                if url not in post_urls:
                    post_urls.append(url)
                if len(post_urls) >= max_posts:
                    break

        print(f"[PostCrawler] Discovered {len(post_urls)} candidate post URLs.")

    except Exception as e:
        print(f"[PostCrawler] Search error: {e}")

    return post_urls

def fetch_single_post(url: str, page) -> Optional[Dict]:
    """
    Reuses the active page to parse the post text, author, and contacts.
    """
    try:
        resolved_url = resolve_shortlink(url)
        print(f"\n[Scraper] Navigating to: {resolved_url}")
        page.goto(resolved_url, wait_until="domcontentloaded", timeout=35000)
        page.wait_for_timeout(3000)

        final_url = page.url.split("?")[0]

        # Author Resolution
        author = ""
        og_title = page.query_selector("meta[property='og:title']")
        if og_title:
            t = og_title.get_attribute("content") or ""
            if " on LinkedIn" in t:
                cand = t.split(" on LinkedIn")[0].strip()
                if cand and "notification" not in cand.lower() and "sign" not in cand.lower():
                    author = cand

        if not author:
            for sel in [".update-components-actor__title", ".feed-shared-actor__name", "h1"]:
                el = page.query_selector(sel)
                if el:
                    txt = el.inner_text().strip().split("\n")[0].strip()
                    if txt and not any(ign in txt.lower() for ign in ["notification", "linkedin", "feed"]):
                        author = txt
                        break

        if not author:
            slug_match = re.search(r'/posts/([a-zA-Z0-9\-]+)_', final_url)
            if slug_match:
                author = slug_match.group(1).replace("-", " ").title()

        author = author or "Hiring Lead"

        # Content Extraction
        post_text = ""
        og_desc = page.query_selector("meta[property='og:description']")
        if og_desc:
            desc_val = og_desc.get_attribute("content") or ""
            if len(desc_val) > 40 and "500 million+" not in desc_val:
                post_text = desc_val

        if not post_text:
            for sel in [
                ".feed-shared-update-v2__description",
                ".attributed-text-segment-list__content",
                ".update-components-text",
                "article",
                "main"
            ]:
                el = page.query_selector(sel)
                if el:
                    txt = el.inner_text().strip()
                    if len(txt) > 40:
                        lines = [line.strip() for line in txt.splitlines() if len(line.strip()) > 15]
                        clean_lines = [
                            l for l in lines
                            if not any(w in l.lower() for w in ["like", "comment", "repost", "send", "connect", "notifications"])
                        ]
                        if clean_lines:
                            post_text = "\n".join(clean_lines)
                            break

        emails = re.findall(EMAIL_REGEX, post_text)
        urls = re.findall(URL_REGEX, post_text)
        valid_body_urls = [u for u in urls if not any(ign in u.lower() for ign in IGNORED_URL_PATTERNS)]

        contact = emails[0] if emails else (valid_body_urls[0] if valid_body_urls else final_url)

        post_id = extract_post_id(final_url)

        if not post_text:
            return None

        return {
            "post_id": post_id,
            "author": author,
            "post_url": final_url,
            "post_text": post_text,
            "extracted_contact": contact
        }
    except Exception as e:
        print(f"[Scraper] Error: {e}")
        return None