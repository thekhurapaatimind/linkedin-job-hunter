import time
from config import CANDIDATE_PROFILE, MIN_MATCH_SCORE
from post_extractor import search_hiring_posts, fetch_single_post, MANAGER_POST_QUERIES
from post_evaluator import evaluate_manager_post
from post_notifier import send_post_lead_alert
from db import init_post_db, post_exists, save_manager_post

def run_post_pipeline():
    init_post_db()
    print("=== Starting Hiring Manager Post Lead Hunter ===")

    total_scanned = 0
    total_alerted = 0

    for query in MANAGER_POST_QUERIES:
        post_urls = search_hiring_posts(query, max_posts=5)

        for url in post_urls:
            post = fetch_single_post(url)
            if not post:
                continue

            post_id = post["post_id"]
            if post_exists(post_id):
                print(f"[Skip] Already in DB: {post['author']} ({post_id})")
                continue

            total_scanned += 1
            print(f"\nEvaluating post by: {post['author']}")
            eval_result = evaluate_manager_post(CANDIDATE_PROFILE, post["author"], post["post_text"])
            score = eval_result.get("score", 0)

            record = {
                "post_id": post["post_id"],
                "author": post["author"],
                "post_url": post["post_url"],
                "detected_role": eval_result.get("detected_role", "Backend Role"),
                "score": score,
                "verdict": eval_result.get("verdict", ""),
                "extracted_contact": post.get("extracted_contact", ""),
                "comment_draft": eval_result.get("public_comment_draft", ""),
                "dm_draft": eval_result.get("private_dm_draft", ""),
                "status": "ALERTED" if score >= MIN_MATCH_SCORE else "SKIPPED"
            }
            save_manager_post(record)

            if score >= MIN_MATCH_SCORE:
                print(f"-> Alert match found ({score}/100)! Dispatching to Telegram.")
                send_post_lead_alert(post, eval_result)
                total_alerted += 1
            else:
                print(f"-> Skipped (Score: {score}). Reason: {eval_result.get('rejection_reason', 'N/A')}")

            time.sleep(1)

    print(f"\n=== Completed. Evaluated {total_scanned} posts, alerted {total_alerted} leads. ===")

if __name__ == "__main__":
    run_post_pipeline()