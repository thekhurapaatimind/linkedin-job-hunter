import pytest

from jobhunter.app import App
from jobhunter.companies.catalog import AAYUSHI_TARGETS, TARGETS, targets_for
from jobhunter.config.candidates import AAYUSHI, ABHINAV, profile_for
from jobhunter.config.settings import Settings
from jobhunter.notifications.base import PrefixNotifier, RecordingNotifier
from jobhunter.tracker.triage import policy_for


def test_aayushi_has_twenty_distinct_monitored_companies():
    names = [c.name for c in AAYUSHI_TARGETS]
    assert len(names) == 20 and len(set(names)) == 20
    assert all(c.monitored for c in AAYUSHI_TARGETS)


def test_lookup_by_candidate_is_case_insensitive_and_strict():
    assert targets_for("Aayushi") is AAYUSHI_TARGETS and targets_for("abhinav") is TARGETS
    assert profile_for(" AAYUSHI ") is AAYUSHI and profile_for("abhinav") is ABHINAV
    with pytest.raises(ValueError):
        targets_for("someone")
    with pytest.raises(ValueError):
        profile_for("someone")


def test_triage_policy_and_queue_note_follow_the_candidate():
    assert policy_for("abhinav").max_years == 3 and "Abhinav" in policy_for("abhinav").queued_note
    p = policy_for("aayushi")
    assert (p.min_score, p.max_years) == (65, 4) and "Aayushi" in p.queued_note


def test_prefix_notifier_tags_messages():
    inner = RecordingNotifier()
    assert PrefixNotifier(inner, "[Aayushi]").send("hello")
    assert inner.sent == ["[Aayushi] hello"]


def test_settings_default_candidate_is_abhinav():
    assert Settings().candidate == "abhinav"
    assert Settings.from_env({"CANDIDATE": " Aayushi "}).candidate == "aayushi"


def test_app_wires_the_selected_candidate():
    a = App(Settings(candidate="aayushi"))
    assert isinstance(a.notifier, PrefixNotifier)
    assert [c.name for c in a.career_watch().companies] == [c.name for c in AAYUSHI_TARGETS]
    assert a.career_watch(["rubrik"]).companies[0].name == "Rubrik"
    b = App(Settings())
    assert not isinstance(b.notifier, PrefixNotifier)
    assert [c.name for c in b.career_watch().companies] == [c.name for c in TARGETS]
