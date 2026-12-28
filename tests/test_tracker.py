import json

from fakes import ScriptedLLM, StubSource
from jobhunter.config.candidates import ABHINAV
from jobhunter.core.models import Job
from jobhunter.evaluation import MatchScorer
from jobhunter.tracker import CareerTracker
from jobhunter.tracker.layout import COL


class FakeWS:
    def __init__(self, title):
        self.title, self.id, self.rows = title, 1, []

    def get(self, rng):
        return self.rows[:1]

    def update(self, range_name, values):
        self.rows[0:1] = values

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def append_rows(self, rows, value_input_option=None):
        self.rows.extend(list(r) for r in rows)

    def batch_update(self, updates, value_input_option=None):
        for u in updates:
            col, row = ord(u["range"][0]) - 65, int(u["range"][1:].split(":")[0]) - 1
            self.rows[row] += [""] * (col + 1 - len(self.rows[row]))
            self.rows[row][col] = u["values"][0][0]


class FakeBook:
    def __init__(self):
        self.tabs = {}

    def worksheets(self):
        return list(self.tabs.values())

    def add_worksheet(self, title, rows, cols):
        self.tabs[title] = FakeWS(title)
        return self.tabs[title]

    def batch_update(self, body):
        pass


class FakeGateway:
    def __init__(self):
        self._book = FakeBook()

    def book(self):
        return self._book

    def call(self, fn, *a, **k):
        return fn(*a, **k)


class DescribedSource(StubSource):
    def description(self, job):
        return "3+ years of experience with Spark"


def test_sync_adds_rows_once_scores_and_keeps_manual_status():
    gw = FakeGateway()
    tracker = CareerTracker(gw, MatchScorer(ScriptedLLM({"score": 82, "min_years": 3, "reason": "Spark"}), ABHINAV))
    jobs = [Job("1", "Software Engineer", "Bengaluru", "https://x/1")]
    src = DescribedSource(script=[jobs])
    assert tracker.sync_company("Acme", src, jobs, budget=5) == (1, 1)
    ws = gw.book().tabs["Acme"]
    assert ws.rows[1][COL["Match Score"]] == 82 and ws.rows[1][COL["Bangalore"]] == "Yes"
    ws.rows[1][COL["Status"]] = "Applied"
    assert tracker.sync_company("Acme", src, jobs, budget=5) == (0, 0)
    assert len(ws.rows) == 2 and ws.rows[1][COL["Status"]] == "Applied"


def test_without_scorer_min_years_comes_from_description():
    gw = FakeGateway()
    tracker = CareerTracker(gw, MatchScorer(None, ABHINAV))
    jobs = [Job("1", "Data Engineer", "Pune", "u")]
    tracker.stage("Acme", DescribedSource(script=[jobs]), jobs)
    assert tracker.flush() == ["tracker Acme: 1 new rows, 0 scored"]
    row = gw.book().tabs["Acme"].rows[1]
    assert row[COL["Min Exp (yrs)"]] == 3 and row[COL["Match Score"]] == ""


def test_seed_file_is_well_formed():
    data = json.load(open("data/tracker_seed.json", encoding="utf-8"))
    for e in data["applications"]:
        assert {"applied_on", "company", "role", "status"} <= set(e)
    assert sum(1 for e in data["applications"] if e["status"] == "Rejected") == 7


def _row(**kw):
    row = [""] * 13
    for name, value in kw.items():
        row[COL[name.replace("_", " ")]] = value
    return row


def test_triage_policy_shortlists_skips_and_ignores():
    from jobhunter.tracker.triage import TriagePolicy
    policy, applied = TriagePolicy(), {("acme", "backend engineer")}
    ok = _row(Status="New", Job_Title="Software Engineer", Location="Bengaluru, India", Bangalore="Yes",
              Match_Score="80", **{"Min_Exp_(yrs)": "2"})
    assert policy.decide(ok, applied, "Acme")[0] == "Shortlisted"
    low = _row(Status="New", Match_Score="45", Bangalore="Yes")
    assert policy.decide(low, applied, "Acme")[0] == "Skipped"
    senior = _row(Status="New", Match_Score="90", Bangalore="Yes", **{"Min_Exp_(yrs)": "6"})
    assert policy.decide(senior, applied, "Acme")[0] == "Skipped"
    abroad = _row(Status="New", Match_Score="90", Location="Seattle, USA", Bangalore="No")
    assert policy.decide(abroad, applied, "Acme")[0] == "Skipped"
    remote = _row(Status="New", Match_Score="70", Location="Remote - India", Bangalore="No")
    assert policy.decide(remote, applied, "Acme")[0] == "Shortlisted"
    # unscored, already applied, or not New: left alone
    assert policy.decide(_row(Status="New", Bangalore="Yes"), applied, "Acme") is None
    dup = _row(Status="New", Job_Title="Backend Engineer", Match_Score="90", Bangalore="Yes")
    assert policy.decide(dup, applied, "Acme") is None
    assert policy.decide(_row(Status="Applied", Match_Score="90", Bangalore="Yes"), applied, "Acme") is None


def test_flush_triages_scored_rows_in_the_sheet():
    gw = FakeGateway()
    tracker = CareerTracker(gw, MatchScorer(ScriptedLLM({"score": 82, "min_years": 2, "reason": "fit"}), ABHINAV))
    jobs = [Job("1", "Software Engineer", "Bengaluru", "https://x/1")]
    tracker.stage("Acme", DescribedSource(script=[jobs]), jobs)
    log = tracker.flush()
    row = gw.book().tabs["Acme"].rows[1]
    assert row[COL["Status"]] == "Shortlisted" and row[COL["Notes"]].startswith("Queued to apply")
    assert any("1 shortlisted" in line for line in log)


def test_aayushi_policy_allows_hyderabad_and_pune_but_not_gurugram():
    from jobhunter.tracker.triage import policy_for
    policy = policy_for("aayushi")
    for city in ("Hyderabad, India", "Pune", "Bengaluru"):
        row = _row(Status="New", Match_Score="80", Location=city, Bangalore="No")
        assert policy.decide(row, set(), "Acme")[0] == "Shortlisted", city
    gurugram = _row(Status="New", Match_Score="80", Location="Gurugram", Bangalore="No")
    assert policy.decide(gurugram, set(), "Acme")[0] == "Skipped"


class PageSource(StubSource):
    """A site that rations requests: descriptions are read one page at a time."""

    def __init__(self, jobs):
        super().__init__(script=[jobs])
        self.read = []

    def _description(self, job):
        self.read.append(job.id)
        return "2+ years of experience with Java"

    def location(self, job):
        return "India, Pune; India, Bengaluru" if job.id in self.read else job.location


def _aayushi_tracker(gw, score=80):
    from jobhunter.tracker.triage import policy_for
    scorer = MatchScorer(ScriptedLLM({"score": score, "min_years": 2, "reason": "Java"}), ABHINAV)
    return CareerTracker(gw, scorer, policy=policy_for("aayushi"))


def test_senior_titles_are_skipped_without_reading_them_and_the_rest_are_scored():
    gw = FakeGateway()
    jobs = [Job("1", "Senior Software Engineer", "2 Locations", "u1"), Job("2", "Software Engineer", "2 Locations", "u2")]
    src = PageSource(jobs)
    tracker = _aayushi_tracker(gw)
    tracker.stage("Acme", src, jobs)
    tracker.flush()
    rows = gw.book().tabs["Acme"].rows
    assert src.read == ["2"]
    assert rows[1][COL["Status"]] == "Skipped" and "senior" in rows[1][COL["Notes"]]
    assert rows[2][COL["Match Score"]] == 80 and rows[2][COL["Bangalore"]] == "Yes"
    assert rows[2][COL["Status"]] == "Shortlisted"  # "2 Locations" was resolved to Bengaluru before triage
    tracker.stage("Acme", src, jobs)
    tracker.flush()
    assert src.read == ["2"]  # a skipped row is never read later


def test_senior_titles_still_scored_on_open_boards_and_for_abhinav():
    from jobhunter.tracker.triage import policy_for
    jobs = [Job("1", "Senior Software Engineer", "Bengaluru", "u1")]
    open_board = PageSource(jobs)
    open_board.open_descriptions = True
    assert _aayushi_tracker(FakeGateway()).sync_company("Acme", open_board, jobs, budget=5) == (1, 1)
    abhinav = CareerTracker(FakeGateway(), MatchScorer(ScriptedLLM({"score": 80}), ABHINAV), policy=policy_for("abhinav"))
    assert abhinav.sync_company("Acme", PageSource(jobs), jobs, budget=5) == (1, 1)


def test_senior_member_is_not_senior_and_any_india_is_eligible():
    from jobhunter.tracker.triage import policy_for
    p = policy_for("aayushi")
    assert not p.skips_title("Senior Member Technical") and p.skips_title("Sr. Software Engineer")
    for loc in ("India", "India, Multiple Locations, Multiple Locations"):
        assert p.decide(_row(Status="New", Match_Score="80", Location=loc), set(), "Acme")[0] == "Shortlisted"
    assert p.decide(_row(Status="New", Match_Score="80", Location="India, Mumbai"), set(), "Acme")[0] == "Skipped"
