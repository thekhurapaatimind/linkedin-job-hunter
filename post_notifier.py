import requests
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

def send_post_lead_alert(post: dict, eval_result: dict):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return

    contact = post.get("extracted_contact") or "Check post link"

    message = (
        f"📣 *Direct Hiring Manager Lead!* ({eval_result['score']}/100)\n\n"
        f"👤 *Author:* {post['author']}\n"
        f"💼 *Role:* {eval_result.get('detected_role', 'Backend Role')}\n"
        f"🔗 [View LinkedIn Post]({post['post_url']})\n"
        f"📬 *Direct Contact/Apply:* `{contact}`\n\n"
        f"💬 *Tap to Copy Comment:*\n"
        f"```\n{eval_result.get('public_comment_draft')}\n```\n\n"
        f"✉️ *Tap to Copy DM:*\n"
        f"```\n{eval_result.get('private_dm_draft')}\n```"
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
        print(f"[PostNotifier] Telegram dispatch error: {e}")