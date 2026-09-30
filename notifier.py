import requests
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

def send_job_alert(job: dict, eval_result: dict):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[Notifier] Telegram tokens missing. Skipping push alert.")
        return

    raw_bullets = eval_result.get("tailored_pitch_bullets") or eval_result.get("tailored_bullets") or []
    if isinstance(raw_bullets, list):
        bullets = "\n".join([f"• {b.lstrip('• ')}" for b in raw_bullets if b])
    else:
        bullets = str(raw_bullets)

    raw_highlights = eval_result.get("matching_highlights") or eval_result.get("match_highlights") or []
    if isinstance(raw_highlights, list):
        highlights = "\n".join([f"• {h.lstrip('• ')}" for h in raw_highlights if h])
    else:
        highlights = str(raw_highlights)

    message = (
        f"🎯 *New High-Fit Role Found!* ({eval_result.get('score', 0)}/100)\n\n"
        f"🏢 *Company:* {job.get('company', 'N/A')}\n"
        f"💼 *Role:* {job.get('title', 'N/A')}\n"
        f"📍 *Location:* {job.get('location', 'N/A')}\n\n"
        f"✨ *Key Alignment:*\n{highlights}\n\n"
        f"📝 *Tailored Bullets for Resume/Intro:*\n{bullets}\n\n"
        f"🔗 [Apply on LinkedIn]({job.get('apply_url', '')})"
    )

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown",
        "disable_web_page_preview": False
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
    except Exception as e:
        print(f"[Notifier] Failed to dispatch Telegram message: {e}")