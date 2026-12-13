"""Telegram message builders (HTML parse mode, everything escaped).

Markdown was dropped because titles and model text routinely contain ``_``, ``*`` or ``[``, which made
Telegram reject the message with HTTP 400 and silently lose the alert.
"""
from __future__ import annotations

import html
from dataclasses import replace
from typing import Iterable, Sequence

from jobhunter.core.models import Evaluation, HiringPost, Job, JobPosting, PostEvaluation
from jobhunter.notifications.telegram import TELEGRAM_LIMIT


def _e(value) -> str:
    return html.escape(str(value or ""), quote=True)


def _bullets(items: Iterable[str], max_chars: int = 900) -> str:
    """Each section is capped on its own, so the link at the end is never cut off."""
    text = "\n".join(f"• {str(i).lstrip('•- ').strip()}" for i in items if i)
    if len(text) > max_chars:
        text = text[:max_chars - 1] + "…"
    return html.escape(text)


def _cap(text: str, limit: int = 700) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def job_alert(job: JobPosting, ev: Evaluation) -> str:
    return (f"🎯 <b>New High-Fit Role</b> ({ev.score}/100)\n\n"
            f"🏢 <b>Company:</b> {_e(job.company or 'N/A')}\n"
            f"💼 <b>Role:</b> {_e(job.title or 'N/A')}\n"
            f"📍 <b>Location:</b> {_e(job.location or 'N/A')}\n\n"
            f"✨ <b>Key alignment</b>\n{_bullets(ev.highlights)}\n\n"
            f"📝 <b>Pitch bullets</b>\n{_bullets(ev.pitch_bullets)}\n\n"
            f'🔗 <a href="{_e(job.apply_url)}">Apply on LinkedIn</a>')


def post_alert(post: HiringPost, ev: PostEvaluation) -> str:
    msg = (f"📣 <b>Hiring-manager lead</b> ({ev.score}/100)\n\n"
           f"👤 <b>Author:</b> {_e(post.author)}\n"
           f"💼 <b>Role:</b> {_e(ev.detected_role or 'Backend role')}\n"
           f'🔗 <a href="{_e(post.post_url)}">View post</a>\n'
           f"📬 <b>Contact:</b> <code>{_e(post.extracted_contact or 'Check post link')}</code>\n\n"
           f"💬 <b>Comment</b>\n<pre>{_e(ev.comment_draft)}</pre>\n\n"
           f"✉️ <b>DM</b>\n<pre>{_e(ev.dm_draft)}</pre>")
    if len(msg) > TELEGRAM_LIMIT and (len(ev.comment_draft) > 700 or len(ev.dm_draft) > 700):
        return post_alert(post, replace(ev, comment_draft=_cap(ev.comment_draft), dm_draft=_cap(ev.dm_draft)))
    return msg


def career_alert(company: str, job: Job, stretch: bool, priority_city: bool) -> str:
    warn = "\n⚠️ Senior-level: a stretch for your experience, ask for a referral first" if stretch else ""
    pin = "⭐ " if priority_city else ""
    return (f"⚡ <b>NEW at {_e(company)}</b> (just detected, apply now)\n"
            f"💼 {_e(job.title)}\n📍 {pin}{_e(job.location or 'location not listed')}{warn}\n"
            f'🔗 <a href="{_e(job.url)}">Open and apply</a>')


def career_digest(company: str, jobs: Sequence[Job], heading: str) -> str:
    lines = [f"📋 <b>{_e(company)}</b> {heading} ({len(jobs)})"]
    lines += [f'• <a href="{_e(j.url)}">{_e(j.title)}</a> - {_e(j.location or "n/a")}' for j in jobs[:15]]
    if len(jobs) > 15:
        lines.append(f"…and {len(jobs) - 15} more")
    return "\n".join(lines)[:4000]


def source_down(company: str, error: Exception) -> str:
    return f"⚠️ Career watcher cannot reach <b>{_e(company)}</b> ({_e(error)}). It is not being monitored."
