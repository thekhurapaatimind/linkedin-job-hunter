import os
import sys
import time

from config import CANDIDATE_PROFILE, MIN_MATCH_SCORE, LINKEDIN_LI_AT_COOKIE
from db import init_post_db, post_exists, save_manager_post
from llm import LLMError, RateLimited
from post_evaluator import evaluate_manager_post, looks_like_hiring_post
from post_extractor import MANAGER_POST_QUERIES
from post_notifier import send_post_lead_alert
import post_search_web as web

# auto: search API if a key is set, else the browser; web / browser / both force one.
POST_SOURCE = os.getenv("POST_SOURCE", "auto").lower()


def _candidates_from_web():
    for query in MANAGER_POST_QUERIES:
        for url in web.search_post_urls(query, limit=10):
            post = web.fetch_post(url)
            if post:
                yield post
            time.sleep(1.5)


def _candidates_from_browser():
    from playwright.sync_api import sync_playwright
    from post_extractor import search_hiring_posts, fetch_single_post, session_is_valid
    if not LINKEDIN_LI_AT_COOKIE:
        print("[Posts] LINKEDIN_LI_AT_COOKIE is not set, so the browser source is skipped.")
        return
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            locale="en-US", viewport={"width": 1280, "height": 900},
            permissions=["clipboard-read", "clipboard-write"])
        value = LINKEDIN_LI_AT_COOKIE.strip().strip('"').strip("'")
        ctx.add_cookies([{"name": "li_at", "value": value, "domain": domain, "path": "/", "secure": True}
                         for domain in (".linkedin.com", ".www.linkedin.com")])
        page = ctx.new_page()
        if not session_is_valid(page):
            browser.close()
            # Fail loudly: previously this printed a warning per query and still exited green.
            raise SystemExit("[Posts] li_at cookie is expired or rejected. Refresh LINKEDIN_LI_AT_COOKIE "
                             "or set BRAVE_API_KEY / SERPER_API_KEY to use the login-free source.")
        try:
            for query in MANAGER_POST_QUERIES:
                for url in search_hiring_posts(query, page, max_posts=4):
                    post = fetch_single_post(url, page)
                    if post:
                        yield post
                    time.sleep(1.5)
                time.sleep(3)
        finally:
            browser.close()


def _sources():
    use_web = POST_SOURCE in ("web", "both") or (POST_SOURCE == "auto" and web.enabled())
    use_browser = POST_SOURCE in ("browser", "both") or (POST_SOURCE == "auto" and not web.enabled())
    if use_web:
        if web.enabled():
            yield _candidates_from_web()
        else:
            print("[Posts] POST_SOURCE needs BRAVE_API_KEY or SERPER_API_KEY for the web source.")
    if use_browser:
        yield _candidates_from_browser()


def run_post_pipeline():
    init_post_db()
    print(f"=== Hiring Manager Post Hunter (source={POST_SOURCE}) ===")
    scanned = alerted = 0
    seen_ids = set()
    throttled = False

    for source in _sources():
        for post in source:
            pid = post["post_id"]
            if pid in seen_ids or post_exists(pid):
                continue
            seen_ids.add(pid)
            if not looks_like_hiring_post(post["post_text"]):
                save_manager_post(_record(post, {"score": 0, "verdict": "POOR_MATCH"}, "SKIPPED"))
                continue
            scanned += 1
            try:
                result = evaluate_manager_post(CANDIDATE_PROFILE, post["author"], post["post_text"])
            except RateLimited:
                print("[Posts] LLM rate limit. Stopping; unsaved posts are retried next run.")
                throttled = True
                break
            except LLMError as exc:
                print(f"[Posts] LLM failure for {pid}, continuing: {exc}")
                continue
            except Exception as exc:  # one bad post must not kill the run
                print(f"[Posts] Unexpected error for {pid}: {exc}")
                continue

            score = int(result.get("score", 0))
            if score >= MIN_MATCH_SCORE:
                delivered = send_post_lead_alert(post, result)
                try:
                    from sheets_sync import sync_post_to_sheet
                    sync_post_to_sheet(post, result)
                except Exception as exc:
                    print(f"[Posts] Sheet sync failed: {exc}")
                alerted += int(delivered)
                save_manager_post(_record(post, result, "ALERTED" if delivered else "RETRY_ALERT"))
                print(f"-> Lead {score}/100 from {post['author']}")
            else:
                save_manager_post(_record(post, result, "SKIPPED"))
        if throttled:
            break

    print(f"=== Done. Evaluated {scanned} posts, alerted {alerted}. ===")
    if web.STATS["queries"] and web.STATS["errors"] == web.STATS["queries"]:
        print(f"[Posts] ERROR: all {web.STATS['queries']} web searches failed (check SERPER_API_KEY / BRAVE_API_KEY and quota).")
        return 1


def _record(post, result, status):
    return {"post_id": post["post_id"], "author": post["author"], "post_url": post["post_url"],
            "detected_role": result.get("detected_role", ""), "score": int(result.get("score", 0)),
            "verdict": result.get("verdict", ""), "extracted_contact": post.get("extracted_contact", ""),
            "comment_draft": result.get("public_comment_draft", ""), "dm_draft": result.get("private_dm_draft", ""),
            "status": status}


if __name__ == "__main__":
    sys.exit(run_post_pipeline())
