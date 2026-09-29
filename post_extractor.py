import os
import re
from typing import Dict, Optional, List
from urllib.parse import quote, unquote, urlparse, parse_qs
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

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

# Targeted searches for high-paying product / SDE-2 bands
MANAGER_POST_QUERIES = [
    'hiring SDE 2 Java Bangalore',
    'hiring Backend Engineer Java Bangalore',
    '"my team is hiring" SDE Java',
    'hiring "distributed systems" Java Bangalore'
]

def unwrap_safety_url(raw_url: str) -> str:
    """Decodes LinkedIn redirect wrappers to reveal original links."""
    if "safety/go" in raw_url:
        parsed = urlparse(raw_url)
        params = parse_qs(parsed.query)
        if "url" in params:
            return unquote(params["url"][0])
    return raw_url

def search_hiring_posts(query: str, max_posts: int = 6) -> List[str]:
    """
    Searches LinkedIn posts, clicks the 3-dots menu on each card,
    and grabs the exact 'Copy link to post' share URL.
    """
    post_urls = []
    encoded_query = quote(query)
    search_url = (
        f"https://www.linkedin.com/search/results/content/"
        f"?keywords={encoded_query}&sortBy=%22date_posted%22"
    )

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            locale="en-US",
            permissions=["clipboard-read", "clipboard-write"]
        )

        if LI_AT_COOKIE:
            ctx.add_cookies([{
                "name": "li_at",
                "value": LI_AT_COOKIE,
                "domain": ".www.linkedin.com",
                "path": "/"
            }])

        page = ctx.new_page()

        try:
            print(f"\n[PostCrawler] Searching: {query}")
            page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)

            # Scroll to load initial cards
            page.evaluate("window.scrollBy(0, 1000)")
            page.wait_for_timeout(2000)

            # Target the three-dots button on each post card
            three_dots_buttons = page.query_selector_all("button[aria-label*='control menu'], button[aria-label*='More actions'], button:has-text('...')")

            # If standard aria labels aren't found, query SVG icons with the 3 dots
            if not three_dots_buttons:
                three_dots_buttons = page.query_selector_all("button:has(svg[data-test-icon*='overflow']), button:has(svg[data-test-icon*='more'])")

            print(f"[PostCrawler] Found {len(three_dots_buttons)} post action menus.")

            for btn in three_dots_buttons:
                if len(post_urls) >= max_posts:
                    break
                try:
                    btn.scroll_into_view_if_needed()
                    btn.click()
                    page.wait_for_timeout(600)

                    # Look for the 'Copy link to post' menu item
                    copy_opt = page.query_selector("div[role='menuitem']:has-text('Copy link to post'), p:has-text('Copy link to post')")
                    if copy_opt:
                        copy_opt.click()
                        page.wait_for_timeout(700)

                        # 1. Check the toast popup link ('View post.')
                        toast_a = page.query_selector("a:has-text('View post'), div[role='alert'] a")
                        found_url = ""
                        if toast_a:
                            href = toast_a.get_attribute("href") or ""
                            found_url = unwrap_safety_url(href).split("?")[0]

                        # 2. Or read directly from clipboard
                        if not found_url:
                            clip_text = page.evaluate("navigator.clipboard.readText()").strip()
                            if "linkedin.com" in clip_text or "lnkd.in" in clip_text:
                                found_url = clip_text.split("?")[0]

                        if found_url and found_url not in post_urls:
                            post_urls.append(found_url)
                            print(f"  -> Extracted post permalink: {found_url}")
                except Exception:
                    continue

            # Fallback: scan for any direct /feed/update/urn:li:activity: links
            if not post_urls:
                anchors = page.query_selector_all("a[href*='/feed/update/urn:li:activity:']")
                for a in anchors:
                    href = a.get_attribute("href") or ""
                    clean = href.split("?")[0]
                    if clean not in post_urls:
                        post_urls.append(clean)
                        if len(post_urls) >= max_posts:
                            break

            print(f"[PostCrawler] Discovered {len(post_urls)} candidate post URLs.")
        except Exception as e:
            print(f"[PostCrawler] Search error: {e}")
        finally:
            browser.close()

    return post_urls

def fetch_single_post(url: str) -> Optional[Dict]:
    """
    Spins up headless Chromium, navigates to the single post URL,
    and parses author, text body, and contact channels.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            locale="en-US"
        )
        if LI_AT_COOKIE:
            ctx.add_cookies([{
                "name": "li_at",
                "value": LI_AT_COOKIE,
                "domain": ".www.linkedin.com",
                "path": "/"
            }])

        page = ctx.new_page()

        try:
            print(f"\n[Scraper] Navigating to: {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3500)

            final_url = page.url.split("?")[0]

            # 1. Author Resolution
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

            # 2. Post Content Extraction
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

            # 3. Contact Details & Apply Links
            emails = re.findall(EMAIL_REGEX, post_text)
            urls = re.findall(URL_REGEX, post_text)
            valid_body_urls = [u for u in urls if not any(ign in u.lower() for ign in IGNORED_URL_PATTERNS)]

            contact = emails[0] if emails else (valid_body_urls[0] if valid_body_urls else final_url)

            # Canonical post identifier
            post_id = final_url.rstrip("/").split("-")[-2] if "share-" in final_url else final_url.rstrip("/").split("-")[-1]

            browser.close()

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
            browser.close()
            return None