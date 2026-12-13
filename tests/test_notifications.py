from jobhunter.core.models import Evaluation, HiringPost, JobPosting, PostEvaluation
from jobhunter.notifications import messages
from jobhunter.notifications.telegram import TELEGRAM_LIMIT, TelegramNotifier


def test_html_escaping_and_limit():
    job = JobPosting("1", "<b>SDE</b> & more", "A_B*C [x]", "BLR", "https://x.com/?a=1&b=2")
    ev = Evaluation(score=88, highlights=["uses <Java> & Spring"], pitch_bullets=["x" * 6000])
    msg = messages.job_alert(job, ev)
    assert "&lt;b&gt;SDE" in msg and "&amp;b=2" in msg and len(msg) <= TELEGRAM_LIMIT


def test_post_message_escapes():
    m = messages.post_alert(HiringPost("1", "A<b>", "https://x", "t", "a@b.c"),
                            PostEvaluation(score=80, comment_draft="a < b", dm_draft="hi"))
    assert "A&lt;b&gt;" in m and "a &lt; b" in m


def test_returns_false_without_tokens():
    assert TelegramNotifier("", "").send("hi") is False


def test_429_retry():
    seq = [(429, {"parameters": {"retry_after": 1}}), (200, {})]

    class R:
        def __init__(self, code, body):
            self.status_code, self._b = code, body

        def json(self):
            return self._b

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError("http")

    notifier = TelegramNotifier("t", "c", post=lambda *a, **k: R(*seq.pop(0)), sleep=lambda s: None)
    assert notifier.send("hi") is True and seq == []
