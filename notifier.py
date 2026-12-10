import html
import time

import requests

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

TELEGRAM_LIMIT = 4096


def _bullets(items, max_chars: int = 900) -> str:
    """Each section is capped on its own, so the Apply link at the end can never be truncated away."""
    if isinstance(items, str):
        items = [items]
    text = "\n".join(f"• {str(i).lstrip('•- ').strip()}" for i in (items or []) if i)
    if len(text) > max_chars:
        text = text[: max_chars - 1] + "…"
    return html.escape(text)


def build_message(job: dict, eval_result: dict) -> str:
    """HTML parse mode: job titles, company names and LLM text routinely contain `_`, `*` or `[`,
    which made the old Markdown messages fail with HTTP 400 and silently drop the alert."""
    e = html.escape
    highlights = eval_result.get("matching_highlights") or eval_result.get("match_highlights") or []
    bullets = eval_result.get("tailored_pitch_bullets") or eval_result.get("tailored_bullets") or []
    url = job.get("apply_url", "")
    msg = (
        f"🎯 <b>New High-Fit Role</b> ({e(str(eval_result.get('score', 0)))}/100)\n\n"
        f"🏢 <b>Company:</b> {e(str(job.get('company', 'N/A')))}\n"
        f"💼 <b>Role:</b> {e(str(job.get('title', 'N/A')))}\n"
        f"📍 <b>Location:</b> {e(str(job.get('location', 'N/A')))}\n\n"
        f"✨ <b>Key alignment</b>\n{_bullets(highlights)}\n\n"
        f"📝 <b>Pitch bullets</b>\n{_bullets(bullets)}\n\n"
        f'🔗 <a href="{e(url, quote=True)}">Apply on LinkedIn</a>'
    )
    return msg


def send_text(text: str, retries: int = 2) -> bool:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[Notifier] Telegram tokens missing. Skipping push alert.")
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML",
               "disable_web_page_preview": True}
    for attempt in range(retries + 1):
        try:
            resp = requests.post(url, json=payload, timeout=15)
            if resp.status_code == 429 and attempt < retries:
                wait = resp.json().get("parameters", {}).get("retry_after", 3)
                time.sleep(min(int(wait), 30))
                continue
            resp.raise_for_status()
            return True
        except Exception as exc:  # network error, 4xx, bad JSON
            print(f"[Notifier] Telegram send failed (attempt {attempt + 1}): {exc}")
            if attempt < retries:
                time.sleep(2)
    return False


def send_job_alert(job: dict, eval_result: dict) -> bool:
    """Returns True only when the message was actually delivered, so callers can retry later."""
    return send_text(build_message(job, eval_result))
