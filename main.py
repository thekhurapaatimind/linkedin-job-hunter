import time

from config import (
    CANDIDATE_PROFILE, SEARCH_QUERIES, SEARCH_LOCATION, MIN_MATCH_SCORE,
    PAGES_PER_QUERY, MAX_ATTEMPTS,
)
from db import init_db, save_job, should_process, record_failure
from evaluator import evaluate_job, RateLimited, LLMError
from extractor import fetch_all_job_listings, fetch_job_detail
from filters import fast_reject
from notifier import send_job_alert
from notion_sync import add_job_to_notion
from sheets_sync import sync_job_to_sheet

DETAIL_DELAY_SECONDS = 1.5


def _join(items, sep):
    return sep.join(items) if isinstance(items, list) else str(items or "")


def _record(job: dict, result: dict, status: str) -> dict:
    return {
        "job_id": job["job_id"],
        "title": job["title"],
        "company": job["company"],
        "location": job.get("location", ""),
        "apply_url": job.get("apply_url", ""),
        "posted_at": job.get("posted_at", ""),
        "score": int(result.get("score", 0)),
        "verdict": result.get("verdict", ""),
        "summary": _join(result.get("matching_highlights", []), "; "),
        "rejection_reason": result.get("rejection_reason", "N/A"),
        "tailored_bullets": _join(result.get("tailored_pitch_bullets", []), "\n"),
        "status": status,
    }


def _deliver(job: dict, result: dict) -> bool:
    """Telegram is the delivery that matters; Notion and Sheets are best effort."""
    delivered = send_job_alert(job, result)
    for sink in (add_job_to_notion, sync_job_to_sheet):
        try:
            sink(job, result)
        except Exception as exc:
            print(f"-> [{sink.__name__}] failed: {exc}")
    return delivered


def run():
    init_db()
    stats = {"found": 0, "known": 0, "prefiltered": 0, "closed": 0, "evaluated": 0,
             "alerted": 0, "failed": 0}

    seen = set()
    listings = []
    for query in SEARCH_QUERIES:
        print(f"Searching '{query}' in '{SEARCH_LOCATION}' ({PAGES_PER_QUERY} pages)...")
        listings += fetch_all_job_listings(query, SEARCH_LOCATION, PAGES_PER_QUERY, seen_ids=seen)
    stats["found"] = len(listings)
    print(f"Unique listings across {len(SEARCH_QUERIES)} queries: {stats['found']}")

    for job in listings:
        if not should_process(job["job_id"], MAX_ATTEMPTS):
            stats["known"] += 1
            continue

        # Free checks first: no description fetch and no LLM call for obvious rejects.
        early = fast_reject(job["title"], job["company"])
        if early:
            save_job(_record(job, early, "SKIPPED"))
            stats["prefiltered"] += 1
            print(f"[Prefilter] {job['title']} @ {job['company']}: {early['rejection_reason']}")
            continue

        print(f"\nProcessing: {job['title']} at {job['company']}")
        time.sleep(DETAIL_DELAY_SECONDS)
        detail = fetch_job_detail(job["job_id"])
        if not detail or not detail.get("description"):
            record_failure(job, "description unavailable", max_attempts=MAX_ATTEMPTS)
            stats["failed"] += 1
            continue
        if detail.get("closed"):
            save_job(_record(job, {"score": 0, "rejection_reason": "closed"}, "SKIPPED"))
            stats["closed"] += 1
            print("-> Closed, no longer accepting applications.")
            continue

        try:
            result = evaluate_job(CANDIDATE_PROFILE, job["title"], job["company"], detail["description"])
        except RateLimited:
            # Nothing was saved, so these jobs are picked up next run. Stop burning calls now.
            print("-> [Throttled] LLM rate limit. Stopping; unprocessed jobs are retried next run.")
            break
        except LLMError as exc:
            record_failure(job, f"llm: {exc}", max_attempts=MAX_ATTEMPTS)
            stats["failed"] += 1
            print(f"-> LLM failure for this job only, continuing: {exc}")
            continue

        stats["evaluated"] += 1
        score = int(result.get("score", 0))
        if score >= MIN_MATCH_SCORE:
            print(f"-> Match {score}/100. Dispatching alerts.")
            delivered = _deliver(job, result)
            # PENDING_ALERT means: scored, but Telegram failed, so the next run tries again.
            save_job(_record(job, result, "ALERTED" if delivered else "PENDING_ALERT"))
            stats["alerted"] += int(delivered)
        else:
            save_job(_record(job, result, "SKIPPED"))
            print(f"-> Score {score} below {MIN_MATCH_SCORE}. {result.get('rejection_reason', '')}")

    print("\n" + "=" * 50)
    print("=== Execution Summary ===")
    for k, v in stats.items():
        print(f"{k:>12}: {v}")
    print("=" * 50)


if __name__ == "__main__":
    run()
