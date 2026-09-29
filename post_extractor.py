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

# Tuned specifically for Tier-1/Product/Unicorn SDE-2 & Backend bands (30LPA+ paying tier)
MANAGER_POST_QUERIES = [
    '("SDE 2" OR "SDE-2" OR "SDE II" OR "Software Engineer 2") "Java" "Bangalore"',
    '("hiring SDE 2" OR "hiring Backend") ("distributed systems" OR "microservices") "Bangalore"',
    '("my team is hiring" OR "we are hiring") ("SDE 2" OR "Backend Engineer") "Java"',
    '("hiring" OR "join my team") ("OCI" OR "AWS" OR "distributed systems") "Java" "Bangalore"'
]

def unwrap_safety_url(raw_url: str) -> str:
    """Decodes LinkedIn redirect wrappers to reveal original links."""
    if "safety/go" in raw_url:
        parsed = urlparse(raw_url)
        params = parse_qs(parsed.query)
        if "url" in params:
            return unquote(params["url"][0])
    return raw_url

def search_hiring_posts(query: str, max_posts: int = 8) -> List[Dict]:
    """
    Crawls LinkedIn Posts search and extracts candidate post cards,
    decoding safety links and pulling clean post text.
    """
    encoded_query = quote(query)
    search_url = (
        f"https://www.linkedin.com/search/results/content/"
        f"?keywords={encoded_query}&sortBy=%22date_posted%22"
    )

    discovered_posts = []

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
            print(f"\n[PostCrawler] Searching: {query}")
            page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)

            # Scroll down to hydrate results
            page.evaluate("window.scrollBy(0, 1200)")
            page.wait_for_timeout(2500)

            raw_cards = page.evaluate("""() => {
                const results = [];
                const authorLinks = Array.from(document.querySelectorAll("a[href*='/in/']"));
                const seen = new Set();

                for (const a of authorLinks) {
                    const authorHref = a.href.split('?')[0];
                    const rawAuthor = a.innerText.trim().split('\\n')[0];
                    if (!rawAuthor || seen.has(authorHref) || rawAuthor.includes('LinkedIn') || rawAuthor.includes('notification')) {
                        continue;
                    }

                    // Find closest card container
                    let container = a.closest("li") || a.closest("div[data-view-name]") || a.parentElement;
                    let depth = 0;
                    while (container && depth < 12) {
                        if (container.innerText && container.innerText.length > 150) {
                            break;
                        }
                        container = container.parentElement;
                        depth++;
                    }

                    if (!container) continue;
                    seen.add(authorHref);

                    const links = Array.from(container.querySelectorAll("a[href]"))
                        .map(el => el.href)
                        .filter(h => !h.includes('/in/') && !h.includes('/search') && !h.includes('messaging'));

                    let postLink = "";
                    for (const l of links) {
                        if (l.includes('/posts/') || l.includes('activity:') || l.includes('feed/update')) {
                            postLink = l.split('?')[0];
                            break;
                        }
                    }

                    results.push({
                        author: rawAuthor,
                        author_url: authorHref,
                        post_url: postLink || authorHref,
                        text: container.innerText,
                        external_links: links
                    });
                }
                return results;
            }""")

            print(f"[PostCrawler] Hydrated {len(raw_cards)} candidate feed cards.")

            for card in raw_cards:
                text = card["text"]

                # Quick heuristic: ignore posts where the author is looking for a job
                lower_text = text.lower()
                if any(phrase in lower_text for phrase in ["looking for new opportunities", "open to work", "looking for role", "looking for an opportunity"]):
                    continue

                # Ensure it has hiring intent
                if not any(hiring_term in lower_text for hiring_term in ["hiring", "looking for", "requirements", "reach out", "send your resume", "share your cv", "apply"]):
                    continue

                # Clean text lines
                lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 15]
                clean_lines = [
                    l for l in lines
                    if not any(w in l.lower() for w in ["like", "comment", "repost", "send", "connect", "follow", "notifications"])
                ]
                post_text = "\n".join(clean_lines)

                # Extract emails
                emails = re.findall(EMAIL_REGEX, text)

                # Unwind links
                cleaned_links = [unwrap_safety_url(l) for l in card["external_links"]]
                apply_links = [l for l in cleaned_links if any(d in l for d in ["lnkd.in", "forms", "greenhouse", "lever", "careers", "amazon.jobs", "epam.com"])]

                contact = emails[0] if emails else (apply_links[0] if apply_links else (cleaned_links[0] if cleaned_links else card["author_url"]))

                # Unique post identifier
                post_id = re.sub(r'[^a-zA-Z0-9]', '_', card["author_url"].rstrip("/"))[-25:]

                discovered_posts.append({
                    "post_id": post_id,
                    "author": card["author"],
                    "post_url": card["post_url"],
                    "post_text": post_text,
                    "extracted_contact": contact
                })

                if len(discovered_posts) >= max_posts:
                    break

        except Exception as e:
            print(f"[PostCrawler] Extraction error: {e}")
        finally:
            browser.close()

    return discovered_posts

def fetch_single_post(url: str) -> Optional[Dict]:
    """
    Spins up headless Chromium, injects the li_at cookie,
    and extracts author, post text, and embedded application/contact links
    for a single given LinkedIn post URL.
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
            print(f"[Scraper] Navigating to: {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3500)

            final_url = page.url.split("?")[0]

            # 1. Author Extraction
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

            author = author or "Hiring Manager"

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
                            lines = [line.strip() for line in txt.splitlines() if len(line.strip()) > 20]
                            clean_lines = [
                                l for l in lines
                                if not any(w in l.lower() for w in ["like", "comment", "repost", "send", "connect", "notifications"])
                            ]
                            if clean_lines:
                                post_text = "\n".join(clean_lines)
                                break

            # 3. Contact / Link extraction
            emails = re.findall(EMAIL_REGEX, post_text)
            urls = re.findall(URL_REGEX, post_text)
            valid_body_urls = [u for u in urls if not any(ign in u.lower() for ign in ["linkedin.com/jobs", "linkedin.com/feed"])]

            contact = emails[0] if emails else (valid_body_urls[0] if valid_body_urls else final_url)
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