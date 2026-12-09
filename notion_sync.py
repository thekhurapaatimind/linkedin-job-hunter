from datetime import datetime, timezone
from notion_client import Client
from config import NOTION_API_KEY, NOTION_DATABASE_ID

notion = Client(auth=NOTION_API_KEY) if NOTION_API_KEY else None

def add_job_to_notion(job: dict, eval_result: dict):
    """Creates an actionable card in your Notion Kanban board."""
    if not notion or not NOTION_DATABASE_ID:
        print("[Notion] Credentials not found in environment. Skipping sync.")
        return

    score = eval_result.get("score", 0)
    verdict = eval_result.get("verdict", "MODERATE_MATCH")
    highlights = "\n".join(f"• {h}" for h in (eval_result.get("matching_highlights") or []))
    bullets = "\n".join(f"• {b}" for b in (eval_result.get("tailored_pitch_bullets") or []))
    score = int(score)
    if verdict not in ("STRONG_MATCH", "MODERATE_MATCH", "POOR_MATCH"):
        verdict = "MODERATE_MATCH"

    title_text = f"{job['title']} @ {job['company']}"

    properties = {
        "Name": {
            "title": [{"text": {"content": title_text[:100]}}]
        },
        "Company": {
            "rich_text": [{"text": {"content": job.get("company", "")[:100]}}]
        },
        "Location": {
            "rich_text": [{"text": {"content": job.get("location", "")[:100]}}]
        },
        "Match Score": {
            "number": score
        },
        "Verdict": {
            "select": {"name": verdict}
        },
        "Status": {
            "status": {"name": "New Match"}
        },
        "Apply URL": {
            "url": job.get("apply_url") or None
        },
        "Job ID": {
            "rich_text": [{"text": {"content": str(job.get("job_id", ""))}}]
        },
        "Date Discovered": {
            "date": {"start": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
        },
        "Matching Highlights": {
            "rich_text": [{"text": {"content": highlights[:2000]}}]
        },
        "Tailored Bullets": {
            "rich_text": [{"text": {"content": bullets[:2000]}}]
        }
    }

    try:
        notion.pages.create(
            parent={"database_id": NOTION_DATABASE_ID},
            properties=properties
        )
        print(f"[Notion] Synced card: {title_text}")
    except Exception as e:
        print(f"[Notion] Error creating page: {e}")