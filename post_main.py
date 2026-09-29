import time
from config import CANDIDATE_PROFILE, MIN_MATCH_SCORE
from post_extractor import fetch_hiring_posts, POST_QUERIES
from post_evaluator import evaluate_manager_post
from post_notifier import send_post_lead_alert
from db import init_post_db, post_exists, save_manager_post

def run_post_pipeline():
    init_post_db()
    print("=== Starting Hiring Manager Post Lead Hunter ===")

    total_found = 0
    for query in POST_QUERIES:
        print(f"Searching posts for: {query}")
        posts = fetch_hiring_posts(query)
        total_found += len(posts)

        for post in posts:
            post_id = post["post_id"]
            if post_exists(post_id):
                continue

            print(f"Evaluating post by: {post['author']}")
            time.sleep(2)
            eval_result = evaluate_manager_post(CANDIDATE_PROFILE, post["author"], post["post_text"])
            score = eval_result.get("score", 0)

            contact = post.get("extracted_email") or post.get("extracted_apply_link") or ""

            record = {
                "post_id": post_id,
                "author": post["author"],
                "post_url": post["post_url"],
                "detected_role": eval_result.get("detected_role", "Backend Role"),
                "score": score,
                "verdict": eval_result.get("verdict", ""),
                "extracted_contact": contact,
                "comment_draft": eval_result.get("public_comment_draft", ""),
                "dm_draft": eval_result.get("private_dm_draft", ""),
                "status": "ALERTED" if score >= MIN_MATCH_SCORE else "SKIPPED"
            }
            save_manager_post(record)

            if score >= MIN_MATCH_SCORE:
                print(f"-> Strong lead found ({score}/100)! Dispatching Telegram alert.")
                post["extracted_contact"] = contact
                send_post_lead_alert(post, eval_result)
            else:
                print(f"-> Score {score} below {MIN_MATCH_SCORE}. Reason: {eval_result.get('rejection_reason', 'N/A')}")

    print(f"=== Post Hunt Complete. Discovered {total_found} posts. ===")

if __name__ == "__main__":
    run_post_pipeline()