import requests
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

def send_job_alert(job: dict, eval_result: dict):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[Notifier] Telegram tokens missing. Skipping push alert.")
        return

    bullets = "\n".join([f"• {b}" for b in eval_result.get("tailored_pitch_bullets", [])])
    highlights = ", ".join(eval_result.get("matching_highlights", []))

    message = (
        f"🎯 *New High-Fit Role Found!* ({eval_result['score']}/100)\n\n"
        f"🏢 *Company:* {job['company']}\n"
        f"💼 *Role:* {job['title']}\n"
        f"📍 *Location:* {job['location']}\n\n"
        f"✨ *Key Alignment:* {highlights}\n\n"
        f"📝 *Tailored Bullets for Resume/Intro:*\n{bullets}\n\n"
        f"🔗 [Apply on LinkedIn]({job['apply_url']})"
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