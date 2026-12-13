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
