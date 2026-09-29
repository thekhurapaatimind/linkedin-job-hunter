import json
from config import CANDIDATE_PROFILE
from post_extractor import fetch_single_post
from post_evaluator import evaluate_manager_post
from post_notifier import send_post_lead_alert
from db import init_post_db, save_manager_post

# Your exact sample post
SAMPLE_POST_URL = "https://lnkd.in/p/dB2RAZFj"

def test_single_real_post():
    print(f"--- [Testing Post Scraper on: {SAMPLE_POST_URL}] ---")
    post = fetch_single_post(SAMPLE_POST_URL)

    if not post or not post["post_text"]:
        print("Failed to scrape post. Checking if URL is accessible.")
        return

    print("\n--- Scraped Post Metadata ---")
    print(f"Author: {post['author']}")
    print(f"Final URL: {post['post_url']}")
    print(f"Extracted Contact: {post['extracted_contact']}")
    print(f"Post Snippet: {post['post_text'][:250]}...")

    print("\n--- Evaluating Fit with Groq LLM ---")
    eval_result = evaluate_manager_post(
        candidate_profile=CANDIDATE_PROFILE,
        author=post["author"],
        post_text=post["post_text"]
    )
    print(json.dumps(eval_result, indent=2))

    print("\n--- Dispatching Alert to Telegram ---")
    send_post_lead_alert(post, eval_result)
    print("Sent to Telegram! Check for the copyable comment & DM blocks.")

    # Save to SQLite table
    init_post_db()
    record = {
        "post_id": post["post_id"],
        "author": post["author"],
        "post_url": post["post_url"],
        "detected_role": eval_result.get("detected_role", "Backend Role"),
        "score": eval_result.get("score", 0),
        "verdict": eval_result.get("verdict", ""),
        "extracted_contact": post["extracted_contact"],
        "comment_draft": eval_result.get("public_comment_draft", ""),
        "dm_draft": eval_result.get("private_dm_draft", ""),
        "status": "ALERTED"
    }
    save_manager_post(record)
    print("Saved to manager_posts table in jobs.db.")

if __name__ == "__main__":
    test_single_real_post()