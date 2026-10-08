import os
import requests
import html

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def format_post_url(post: dict) -> str:
    """
    Constructs a deterministic, direct link to the LinkedIn post.
    Prioritizes explicit post URLs, then resolves activity/urn IDs.
    """
    raw_url = post.get("url") or post.get("post_url") or ""
    urn = post.get("urn") or post.get("id") or ""

    # If already a valid canonical feed or activity URL, use it directly
    if "linkedin.com/feed/update/" in raw_url or "linkedin.com/posts/" in raw_url:
        return raw_url

    # If URN or ID is present, construct canonical URL
    if urn:
        if not urn.startswith("urn:li:"):
            urn = f"urn:li:activity:{urn}"
        return f"https://www.linkedin.com/feed/update/{urn}/"

    # Fallback if raw_url is present but not standard
    if raw_url.startswith("http"):
        return raw_url

    return "https://www.linkedin.com/feed/"

def send_post_telegram_alert(post: dict, eval_result: dict) -> bool:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[PostNotifier] Telegram credentials missing.")
        return False

    post_link = format_post_url(post)
    company = html.escape(str(post.get("company", "Unknown Company")))
    role = html.escape(str(post.get("role") or eval_result.get("detected_role", "Software Engineer")))
    score = eval_result.get("score", 0)
    verdict = eval_result.get("verdict", "MATCH")

    highlights = eval_result.get("matching_highlights", [])
    highlight_text = "\n".join([f"• {html.escape(h)}" for h in highlights[:2]]) if highlights else "• High alignment with profile"

    author = html.escape(str(post.get("author_name", "LinkedIn Poster")))
    snippet = html.escape(str(post.get("text", "")[:280]))

    message = (
        f"🚨 <b>Tier-1 Post Match ({score}/100 - {verdict})</b>\n\n"
        f"🏢 <b>Company:</b> {company}\n"
        f"💼 <b>Role:</b> {role}\n"
        f"👤 <b>Posted by:</b> {author}\n\n"
        f"<b>Highlights:</b>\n{highlight_text}\n\n"
        f"📝 <b>Post Excerpt:</b>\n<i>\"{snippet}...\"</i>\n\n"
        f"🔗 <a href=\"{post_link}\">View Original LinkedIn Post</a>"
    )

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }

    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        return True
    except Exception as e:
        print(f"[PostNotifier] Failed to send alert: {e}")
        return False

# Export alias to match post_main.py's import
send_post_lead_alert = send_post_telegram_alert