import json

from fakes import ScriptedLLM, StubSource, job
from jobhunter.companies.company import company
from jobhunter.config.candidates import AAYUSHI
from jobhunter.core.errors import LLMError, RateLimited
from jobhunter.core.models import HiringPost, JobDetail, JobPosting
from jobhunter.evaluation import JobEvaluator, PostEvaluator
from jobhunter.notifications import RecordingNotifier
from jobhunter.pipelines import CareerWatchPipeline, JobHuntPipeline, PostHuntPipeline
from jobhunter.pipelines.career_watch import FAIL_ALERT_AFTER
from jobhunter.screening import CompanyBlocklistRule, RoleMatcher, ScreeningChain
from jobhunter.sinks import Sink, SinkGroup
from jobhunter.storage import JsonWatchStateStore, SqliteJobRepository, SqlitePostRepository


# ------------------------------------------------------------------ LinkedIn job hunt
class FakeBoard:
    def __init__(self, jobs, details):
        self.jobs, self.details = jobs, details

    def search(self, queries, location, pages):
        return self.jobs

    def detail(self, job_id):
        return self.details[job_id]


class RecordingSink(Sink):
    name = "recording"

    def __init__(self, fail=False):
        self.items, self.fail = [], fail

    def publish(self, item, result):
        if self.fail:
            raise RuntimeError("sheet down")
        self.items.append(item)


def postings(n):
    return [JobPosting(str(i), "Backend Engineer", "Stripe", "BLR", f"https://x/{i}") for i in range(n)]


def hunt(tmp_path, jobs, details, llm, notifier=None, sinks=()):
    repo = SqliteJobRepository(str(tmp_path / "t.db"), max_attempts=3)
    p = JobHuntPipeline(FakeBoard(jobs, details), JobEvaluator(llm, ScreeningChain.default(), AAYUSHI), repo,
                        notifier or RecordingNotifier(), SinkGroup(list(sinks)), ["q"], "BLR", 1, 75,
                        sleep=lambda s: None)
    return p, repo


GOOD = {"score": 90, "verdict": "STRONG_MATCH", "matching_highlights": ["h"], "tailored_pitch_bullets": ["b"]}


def test_hunt_flow(tmp_path):
    jobs = postings(5)
    jobs[1] = JobPosting("1", "Engineering Manager", "Stripe")
    details = {"0": JobDetail("d"), "2": None, "3": JobDetail("d", closed=True), "4": JobDetail("d")}
    notifier = RecordingNotifier()
    p, repo = hunt(tmp_path, jobs, details, ScriptedLLM(GOOD, LLMError("bad json"), GOOD), notifier)
    p.run()
    assert len(notifier.sent) == 1
    assert repo.state("0")[0] == "ALERTED"
    assert repo.state("1")[0] == "SKIPPED"   # prefiltered manager, no description fetch
    assert repo.state("2")[0] == "RETRY"     # description failed, retried later
    assert repo.state("3")[0] == "SKIPPED"   # closed
    assert repo.state("4")[0] == "RETRY"     # LLM error for this job only
    assert p.stats["alerted"] == 1 and p.stats["prefiltered"] == 1


def test_rate_limit_stops_without_saving(tmp_path):
    p, repo = hunt(tmp_path, postings(3), {str(i): JobDetail("d") for i in range(3)}, ScriptedLLM(RateLimited("429")))
    p.run()
    assert all(repo.state(str(i)) is None for i in range(3))


def test_failed_telegram_keeps_job_retryable_and_sink_failure_is_isolated(tmp_path):
    ok_sink = RecordingSink()
    p, repo = hunt(tmp_path, postings(1), {"0": JobDetail("d")}, ScriptedLLM(GOOD),
                   RecordingNotifier(succeed=False), [RecordingSink(fail=True), ok_sink])
    p.run()
    assert repo.state("0")[0] == "PENDING_ALERT" and repo.should_process("0")
    assert len(ok_sink.items) == 1


# ------------------------------------------------------------------ hiring posts
class ListSource:
    name = "list"

    def __init__(self, posts):
        self._posts = posts

    def posts(self, queries):
        return iter(self._posts)


def test_post_hunt_alerts_dedupes_and_skips_non_hiring(tmp_path):
    hiring = HiringPost("1", "Jane", "https://x/1", "We're hiring SDE 2 backend engineers")
    chatter = HiringPost("2", "Joe", "https://x/2", "Proud of my team")
    notifier, sink = RecordingNotifier(), RecordingSink()
    repo = SqlitePostRepository(str(tmp_path / "p.db"))
    evaluator = PostEvaluator(ScriptedLLM({"score": 85, "verdict": "STRONG_MATCH"}), AAYUSHI, CompanyBlocklistRule())
    p = PostHuntPipeline([ListSource([hiring, chatter, hiring])], [], evaluator, repo, notifier, SinkGroup([sink]), 70)
    assert p.run() == 0
    assert len(notifier.sent) == 1 and len(sink.items) == 1
    assert repo.is_done("1") and repo.is_done("2")


# ------------------------------------------------------------------ career watch
class Watch:
    """Career watch over one company whose source returns scripted job lists."""

    def __init__(self, tmp_path, script, sources=(("stub", "acme"),)):
        self.store = JsonWatchStateStore(str(tmp_path / "state.json"))
        self.src = StubSource("acme", script=script)
        self.company = company("Acme", *sources)
        self.notifier = RecordingNotifier()

    def run(self, succeed=True):
        self.notifier.succeed = succeed
        p = CareerWatchPipeline([self.company], self.store, self.notifier, RoleMatcher(), http=None,
                                pause=lambda s: None)
        p.build_source = lambda spec: self.src
        p.run()
        return p

    @property
    def seen(self):
        return set(self.store.load().for_company("Acme").seen)


def test_baseline_then_only_new_alerts(tmp_path):
    w = Watch(tmp_path, [[job(1), job(2, "Sales Manager")],
                         [job(1), job(2, "Sales Manager"), job(3), job(4, "Designer")]])
    w.run()
    assert len(w.notifier.sent) == 1 and "baseline" in w.notifier.sent[0]
    w.run()
    assert len(w.notifier.sent) == 2 and "NEW at Acme" in w.notifier.sent[1]
    assert w.seen == {"1", "2", "3", "4"}


def test_failed_send_is_retried(tmp_path):
    w = Watch(tmp_path, [[job(1)], [job(1), job(2)], [job(1), job(2)]])
    w.run()
    w.run(succeed=False)
    assert "2" not in w.seen
    w.run()
    assert len(w.notifier.sent) == 2  # baseline + the retried alert


def test_many_new_roles_become_one_digest(tmp_path):
    w = Watch(tmp_path, [[job(0)], [job(0)] + [job(i) for i in range(1, 10)]])
    w.run()
    w.run()
    assert len(w.notifier.sent) == 2 and "NEW roles" in w.notifier.sent[1]


def test_unreachable_company_alerts_once(tmp_path):
    w = Watch(tmp_path, [None])
    for _ in range(FAIL_ALERT_AFTER + 3):
        w.run()
    assert len(w.notifier.sent) == 1 and "cannot reach" in w.notifier.sent[0]


def test_company_without_sources_is_not_monitored(tmp_path):
    w = Watch(tmp_path, [[]], sources=())
    p = w.run()
    assert "NOT MONITORED" in p.log[0] and "Acme" not in json.loads(open(w.store.path).read())["companies"]


def test_rate_limited_company_gets_one_more_try_in_the_same_pass(tmp_path):
    w = Watch(tmp_path, [[job(1)]])
    calls = []

    def fetch():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("429 Client Error: Too Many Requests")
        return [job(1)]

    w.src._fetch = fetch
    p = w.run()
    assert len(calls) == 2 and "baseline" in p.log[0] and len(p.log) == 1
    assert w.store.load().for_company("Acme").fails == 0


def test_company_still_refused_is_written_for_a_retry_elsewhere(tmp_path):
    w = Watch(tmp_path, [[job(1)]])

    def refuse():
        raise RuntimeError("429 Client Error: Too Many Requests")

    w.src._fetch = refuse
    out = tmp_path / "limited.txt"
    p = CareerWatchPipeline([w.company], w.store, w.notifier, RoleMatcher(), http=None, pause=lambda s: None,
                            rate_limited_file=str(out))
    p.build_source = lambda spec: w.src
    p.run()
    assert out.read_text() == "Acme"
    assert w.store.load().for_company("Acme").fails == 1  # two tries in one pass count once
