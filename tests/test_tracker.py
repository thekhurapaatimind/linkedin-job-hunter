import json

import career_watch as cw
import tracker


class FakeWS:
    def __init__(self, headers):
        self.rows = [headers]
        self.id = 1

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def append_rows(self, rows, value_input_option=None):
        self.rows.extend(list(r) for r in rows)

    def batch_update(self, updates, value_input_option=None):
        for u in updates:
            col = ord(u["range"][0]) - 65
            row = int(u["range"][1:].split(":")[0]) - 1
            while len(self.rows[row]) <= col:
                self.rows[row].append("")
            self.rows[row][col] = u["values"][0][0]


class FakeBook:
    def __init__(self):
        self.tabs = {}
        tracker._cache.clear()

    def worksheets(self):
        return [type('W', (), {'title': k})() for k in self.tabs]

    def worksheet(self, name):
        if name not in self.tabs:
            raise KeyError(name)
        return self.tabs[name]

    def add_worksheet(self, title, rows, cols):
        ws = FakeWS([])
        ws.title = title
        ws.get = lambda rng: ws.rows[:1]
        ws.update = lambda range_name, values: ws.rows.__setitem__(slice(0, 1), values)
        self.tabs[title] = ws
        return ws

    def batch_update(self, body):
        pass


def test_alert_wanted_focuses_on_bengaluru(monkeypatch):
    monkeypatch.setattr(cw, "ALERT_ALL_CITIES", False)
    assert cw.alert_wanted({"location": "Bengaluru, India"})
    assert cw.alert_wanted({"location": "Remote - India"})
    assert cw.alert_wanted({"location": ""})
    assert not cw.alert_wanted({"location": "IN-Pune"})
    monkeypatch.setattr(cw, "ALERT_ALL_CITIES", True)
    assert cw.alert_wanted({"location": "IN-Pune"})


def test_sync_adds_rows_once_and_keeps_manual_status(monkeypatch):
    monkeypatch.setattr(tracker.career_score, "fetch_description", lambda *a, **k: "")
    book = FakeBook()
    jobs = [{"id": "1", "title": "Software Engineer", "location": "Bengaluru", "url": "https://x/1"}]
    assert tracker.sync_company(book, "Acme", ("greenhouse", "acme"), jobs, 5)[0] == 1
    ws = book.tabs["Acme"]
    ws.rows[1][tracker.COL["Status"]] = "Applied"
    assert tracker.sync_company(book, "Acme", ("greenhouse", "acme"), jobs, 5)[0] == 0
    assert len(ws.rows) == 2 and ws.rows[1][tracker.COL["Status"]] == "Applied"
    assert ws.rows[1][tracker.COL["Bangalore"]] == "Yes"


def test_seed_file_is_well_formed():
    data = json.load(open("tracker_seed.json", encoding="utf-8"))
    for e in data["applications"]:
        assert {"applied_on", "company", "role", "status"} <= set(e)
    assert sum(1 for e in data["applications"] if e["status"] == "Rejected") == 7
