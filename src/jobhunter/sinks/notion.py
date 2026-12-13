"""Adds a card per high-fit job to a Notion database (Kanban board)."""
from __future__ import annotations

from datetime import datetime, timezone

from jobhunter.core.models import Evaluation, JobPosting
from jobhunter.sinks.base import Sink


def _text(value: str, limit: int = 100) -> dict:
    return {"rich_text": [{"text": {"content": (value or "")[:limit]}}]}


class NotionJobSink(Sink[JobPosting, Evaluation]):
    name = "Notion"

    def __init__(self, api_key: str, database_id: str, client=None):
        self.database_id = database_id
        if client is None:
            from notion_client import Client

            client = Client(auth=api_key)
        self.client = client

    def publish(self, job: JobPosting, ev: Evaluation) -> None:
        title = f"{job.title} @ {job.company}"
        self.client.pages.create(parent={"database_id": self.database_id}, properties={
            "Name": {"title": [{"text": {"content": title[:100]}}]},
            "Company": _text(job.company),
            "Location": _text(job.location),
            "Match Score": {"number": ev.score},
            "Verdict": {"select": {"name": ev.verdict.value}},
            "Status": {"status": {"name": "New Match"}},
            "Apply URL": {"url": job.apply_url or None},
            "Job ID": _text(job.job_id),
            "Date Discovered": {"date": {"start": datetime.now(timezone.utc).strftime("%Y-%m-%d")}},
            "Matching Highlights": _text("\n".join(f"• {h}" for h in ev.highlights), 2000),
            "Tailored Bullets": _text("\n".join(f"• {b}" for b in ev.pitch_bullets), 2000),
        })
        print(f"[Notion] Synced card: {title}")
