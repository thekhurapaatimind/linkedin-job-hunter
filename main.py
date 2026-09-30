import time
from config import CANDIDATE_PROFILE, SEARCH_KEYWORDS, SEARCH_LOCATION, MIN_MATCH_SCORE
from extractor import fetch_all_job_listings, fetch_job_description
from db import init_db, job_exists, save_job
from evaluator import evaluate_job
from notifier import send_job_alert
from notion_sync import add_job_to_notion
from sheets_sync import sync_job_to_sheet

NUM_PAGES_TO_SCAN = 3

def run():
    init_db()
    print(f"Searching for '{SEARCH_KEYWORDS}' in '{SEARCH_LOCATION}' across {NUM_PAGES_TO_SCAN} pages...")
    listings = fetch_all_job_listings(
        keywords=SEARCH_KEYWORDS,
        location=SEARCH_LOCATION,
        pages=NUM_PAGES_TO_SCAN
    )
    total_found = len(listings)
    print(f"Total unique listings discovered: {total_found}")

    duplicates_count = 0
    evaluated_count = 0
    alerted_count = 0

    for job in listings:
        job_id = job["job_id"]

        # Explicitly flag duplicate cached entries
        if job_exists(job_id):
            duplicates_count += 1
            print(f"[Skip - Already in DB] {job['title']} @ {job['company']} (ID: {job_id})")
            continue

        print(f"\nProcessing: {job['title']} at {job['company']}")
        time.sleep(1.5)
        description = fetch_job_description(job_id)
        if not description:
            print(f"-> Warning: Could not fetch description for {job_id}. Skipping.")
            continue

        eval_result = evaluate_job(CANDIDATE_PROFILE, job["title"], job["company"], description)

        # If rate-limited, break so we do NOT persist a false 0-score
        if eval_result is None:
            print(f"-> [Throttled] Rate limit encountered for {job['title']}. Skipping DB save to retry next run.")
            break

        evaluated_count += 1
        score = eval_result.get("score", 0)
        rejection_reason = eval_result.get("rejection_reason", "N/A")

        highlights = eval_result.get("matching_highlights") or eval_result.get("match_highlights") or []
        summary_str = "; ".join(highlights) if isinstance(highlights, list) else str(highlights)

        raw_bullets = eval_result.get("tailored_pitch_bullets") or eval_result.get("tailored_bullets") or []
        bullets_str = "\n".join(raw_bullets) if isinstance(raw_bullets, list) else str(raw_bullets)

        job_record = {
            "job_id": job_id,
            "title": job["title"],
            "company": job["company"],
            "location": job["location"],
            "apply_url": job["apply_url"],
            "score": score,
            "verdict": eval_result.get("verdict", ""),
            "summary": summary_str,
            "rejection_reason": rejection_reason,
            "tailored_bullets": bullets_str,
            "status": "ALERTED" if score >= MIN_MATCH_SCORE else "SKIPPED"
        }
        save_job(job_record)

        if score >= MIN_MATCH_SCORE:
            alerted_count += 1
            print(f"-> Match found ({score}/100)! Dispatching Telegram, Notion & Google Sheets.")
            send_job_alert(job, eval_result)
            add_job_to_notion(job, eval_result)
            sync_job_to_sheet(job, eval_result)
        else:
            print(f"-> Score {score} below threshold ({MIN_MATCH_SCORE}). Reason: {rejection_reason}")

    print("\n" + "=" * 50)
    print(f"=== Execution Summary ===")
    print(f"Total Discovered: {total_found}")
    print(f"Duplicates (Skipped): {duplicates_count}")
    print(f"Freshly Evaluated: {evaluated_count}")
    print(f"Alerted Matches: {alerted_count}")
    print("=" * 50)

if __name__ == "__main__":
    run()