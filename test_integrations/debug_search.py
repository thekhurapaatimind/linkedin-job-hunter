import os
import re
from urllib.parse import quote
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

cookie = os.getenv("LINKEDIN_LI_AT_COOKIE", "")
query = "hiring Java Bangalore backend"
# Note: /search/results/content/ forces the Posts-only feed
search_url = f"https://www.linkedin.com/search/results/content/?keywords={quote(query)}&sortBy=%22date_posted%22"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    # Grant clipboard permissions so Playwright can read copied post links if needed
    ctx = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        locale="en-US",
        permissions=["clipboard-read", "clipboard-write"]
    )
    if cookie:
        ctx.add_cookies([{
            "name": "li_at",
            "value": cookie,
            "domain": ".www.linkedin.com",
            "path": "/"
        }])

    page = ctx.new_page()
    print("Navigating to:", search_url)
    page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(4000)

    # Scroll down to hydrate the feed
    page.evaluate("window.scrollBy(0, 1000)")
    page.wait_for_timeout(2000)

    # Extract all text, author, and links directly from the visible feed cards
    extracted_posts = page.evaluate("""() => {
        const posts = [];
        // Each search result item is contained inside list items or article/card containers
        // Locate author links (/in/)
        const authorLinks = Array.from(document.querySelectorAll("a[href*='/in/']"));
        const seen = new Set();

        for (const a of authorLinks) {
            const authorHref = a.href.split('?')[0];
            const authorName = a.innerText.trim().split('\\n')[0];
            if (!authorName || seen.has(authorHref) || authorName.includes('LinkedIn') || authorName.includes('notification')) {
                continue;
            }

            // Find closest parent card container
            let container = a.closest("li") || a.closest("div[data-view-name]") || a.parentElement;
            let depth = 0;
            while (container && depth < 10) {
                if (container.innerText && container.innerText.length > 150) {
                    break;
                }
                container = container.parentElement;
                depth++;
            }

            if (!container) continue;
            seen.add(authorHref);

            // Extract all external and short links in this specific card
            const links = Array.from(container.querySelectorAll("a[href]"))
                .map(el => el.href)
                .filter(h => !h.includes('/in/') && !h.includes('/search') && !h.includes('messaging'));

            // Look for timestamp / post link
            let postLink = "";
            for (const l of links) {
                if (l.includes('/posts/') || l.includes('activity:') || l.includes('feed/update')) {
                    postLink = l.split('?')[0];
                    break;
                }
            }

            posts.push({
                author: authorName,
                author_url: authorHref,
                post_url: postLink || authorHref,
                text: container.innerText,
                external_links: links
            });
        }
        return posts;
    }""")

    print(f"\n--- Extracted {len(extracted_posts)} Posts From Feed ---")
    for i, post in enumerate(extracted_posts[:5], 1):
        print(f"\nPost #{i}:")
        print(f"  Author: {post['author']}")
        print(f"  Profile/Post Link: {post['post_url']}")
        print(f"  First 120 chars: {repr(post['text'][:120])}")
        print(f"  Found Links: {post['external_links'][:3]}")

    page.screenshot(path="debug_search_results.png")
    browser.close()