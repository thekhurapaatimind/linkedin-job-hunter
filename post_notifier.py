import html

from notifier import send_text, TELEGRAM_LIMIT


def build_post_message(post: dict, eval_result: dict) -> str:
    e = html.escape
    contact = post.get("extracted_contact") or "Check post link"
    msg = (
        f"📣 <b>Hiring-manager lead</b> ({e(str(eval_result.get('score', 0)))}/100)\n\n"
        f"👤 <b>Author:</b> {e(str(post.get('author', '')))}\n"
        f"💼 <b>Role:</b> {e(str(eval_result.get('detected_role') or 'Backend role'))}\n"
        f'🔗 <a href="{e(post.get("post_url", ""), quote=True)}">View post</a>\n'
        f"📬 <b>Contact:</b> <code>{e(str(contact))}</code>\n\n"
        f"💬 <b>Comment</b>\n<pre>{e(str(eval_result.get('public_comment_draft', '')))}</pre>\n\n"
        f"✉️ <b>DM</b>\n<pre>{e(str(eval_result.get('private_dm_draft', '')))}</pre>"
    )
    if len(msg) > TELEGRAM_LIMIT:  # drafts are the only long parts; cap them rather than cutting mid-tag
        cap = lambda t: t if len(t) <= 700 else t[:699] + "…"
        return build_post_message(post, {**eval_result,
                                         "public_comment_draft": cap(str(eval_result.get("public_comment_draft", ""))),
                                         "private_dm_draft": cap(str(eval_result.get("private_dm_draft", "")))})
    return msg


def send_post_lead_alert(post: dict, eval_result: dict) -> bool:
    return send_text(build_post_message(post, eval_result))
