import time
from config import CANDIDATE_PROFILE, MIN_MATCH_SCORE
from post_extractor import search_hiring_posts, MANAGER_POST_QUERIES
from post_evaluator import evaluate_manager_post
from post_notifier import send_post_lead_alert
from sheets_sync import sync_post_to_sheet
from db import init_post_db, post_exists, save_manager_post

def run_post_pipeline():
    init_post_db()
    print("=== Starting Hiring Manager Post Lead Hunter ===")

    seen_runtime_ids = set()
    evaluated_count = 0
    alerted_count = 0
    skipped_count = 0

    for query in MANAGER_POST_QUERIES:
        print(f"\n[PostCrawler] Running query: {query}")
        posts = search_hiring_posts(query, max_posts=5)

        for post in posts:
            post_id = post.get("post_id") or post.get("id")
            if not post_id or post_id in seen_runtime_ids:
                continue

            seen_runtime_ids.add(post_id)

            # SQLite persistent deduplication
            if post_exists(post_id):
                skipped_count += 1
                continue

            raw_author = post.get("author") or post.get("author_name") or "Engineering Hiring Lead"
            post_text = post.get("post_text") or post.get("text") or ""
            post_url = post.get("post_url") or post.get("url") or ""

            print(f"\nEvaluating post lead: {post_url}")
            eval_result = evaluate_manager_post(CANDIDATE_PROFILE, raw_author, post_text)

            # If throttled (429), skip DB persistence so it retries on the next cycle
            if not eval_result:
                print(f"-> Throttled: Skipping DB save for {post_id} to retry next run.")
                continue

            evaluated_count += 1
            score = eval_result.get("score", 0)
            verdict = eval_result.get("verdict", "")

            # Resolve actual poster name & company detected by LLM
            resolved_author = eval_result.get("author_name") or raw_author
            resolved_company = eval_result.get("company") or post.get("company", "Tech Company")
            detected_role = eval_result.get("detected_role") or post.get("role", "Backend Role")

            # Update in-memory dict so downstreams (Telegram & Sheets) use the real names
            post["author"] = resolved_author
            post["author_name"] = resolved_author
            post["company"] = resolved_company
            post["role"] = detected_role

            # Persist to SQLite jobs.db -> manager_posts
            record = {
                "post_id": post_id,
                "author": resolved_author,
                "post_url": post_url,
                "detected_role": detected_role,
                "score": score,
                "verdict": verdict,
                "extracted_contact": post.get("extracted_contact", post_url),
                "comment_draft": eval_result.get("public_comment_draft", ""),
                "dm_draft": eval_result.get("private_dm_draft", ""),
                "status": "ALERTED" if score >= MIN_MATCH_SCORE else "SKIPPED"
            }
            save_manager_post(record)

            if score >= MIN_MATCH_SCORE:
                print(f"-> Alert match found ({score}/100) for {resolved_author} ({resolved_company})! Dispatching to Telegram & Sheets.")
                send_post_lead_alert(post, eval_result)
                sync_post_to_sheet(post, eval_result)
                alerted_count += 1
            else:
                reason = eval_result.get("rejection_reason", "Low fit score")
                print(f"-> Score {score} below threshold {MIN_MATCH_SCORE}. Reason: {reason}")

            time.sleep(1.0)  # Gentle rate limit between LLM evaluations

    print(f"\n=== Completed. Evaluated {evaluated_count} new posts, skipped {skipped_count} existing, alerted & synced {alerted_count} leads. ===")

if __name__ == "__main__":
    run_post_pipeline()