import time
from config import CANDIDATE_PROFILE, SEARCH_KEYWORDS, SEARCH_LOCATION, MIN_MATCH_SCORE
from extractor import fetch_job_listings, fetch_job_description
from db import init_db, job_exists, save_job
from evaluator import evaluate_job
from notifier import send_job_alert

def run():
    init_db()
    print(f"Fetching listings for '{SEARCH_KEYWORDS}' in '{SEARCH_LOCATION}'...")
    listings = fetch_job_listings(keywords=SEARCH_KEYWORDS, location=SEARCH_LOCATION)
    print(f"Found {len(listings)} public listings.")

    for job in listings:
        job_id = job["job_id"]
        if job_exists(job_id):
            continue

        print(f"Processing: {job['title']} at {job['company']}")
        time.sleep(2)  # Polite crawl rate
        description = fetch_job_description(job_id)
        if not description:
            continue

        eval_result = evaluate_job(CANDIDATE_PROFILE, job["title"], job["company"], description)
        score = eval_result.get("score", 0)

        job_record = {
            "job_id": job_id,
            "title": job["title"],
            "company": job["company"],
            "location": job["location"],
            "apply_url": job["apply_url"],
            "score": score,
            "verdict": eval_result.get("verdict", ""),
            "summary": "; ".join(eval_result.get("matching_highlights", [])),
            "tailored_bullets": "\n".join(eval_result.get("tailored_pitch_bullets", [])),
            "status": "ALERTED" if score >= MIN_MATCH_SCORE else "SKIPPED"
        }
        save_job(job_record)

        if score >= MIN_MATCH_SCORE:
            print(f"-> Match found ({score}/100)! Dispatching notification.")
            send_job_alert(job, eval_result)
        else:
            print(f"-> Score {score} below threshold ({MIN_MATCH_SCORE}). Stored as skipped.")

if __name__ == "__main__":
    run()