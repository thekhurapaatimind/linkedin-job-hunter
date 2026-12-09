import notifier
from notifier import build_message
from post_notifier import build_post_message


def test_html_escaping_and_limit():
    job = {"company": "A_B*C [x]", "title": "<b>SDE</b> & more", "location": "BLR", "apply_url": "https://x.com/?a=1&b=2"}
    res = {"score": 88, "matching_highlights": ["uses <Java> & Spring"], "tailored_pitch_bullets": ["x" * 6000]}
    msg = build_message(job, res)
    assert "&lt;b&gt;SDE" in msg and "&amp;b=2" in msg and len(msg) <= notifier.TELEGRAM_LIMIT


def test_returns_false_without_tokens(monkeypatch):
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", None)
    assert notifier.send_job_alert({"title": "t"}, {}) is False


def test_429_retry(monkeypatch):
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setattr(notifier, "TELEGRAM_CHAT_ID", "c")
    monkeypatch.setattr(notifier.time, "sleep", lambda s: None)
    seq = [(429, {"parameters": {"retry_after": 1}}), (200, {})]

    class R:
        def __init__(self, code, body):
            self.status_code, self._b = code, body

        def json(self):
            return self._b

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError("http")

    monkeypatch.setattr(notifier.requests, "post", lambda *a, **k: R(*seq.pop(0)))
    assert notifier.send_text("hi") is True


def test_post_message_escapes():
    m = build_post_message({"author": "A<b>", "post_url": "https://x", "extracted_contact": "a@b.c"},
                           {"score": 80, "public_comment_draft": "a < b", "private_dm_draft": "hi"})
    assert "A&lt;b&gt;" in m and "a &lt; b" in m
