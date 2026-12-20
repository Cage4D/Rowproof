"""Disposable study sessions only. Never create or mutate a real participant's observations."""

import json
import sqlite3
from pathlib import Path

import pytest
from app_helpers import Stub, serve
from rowproof import study, study_reports
from rowproof.study import database

ENROLL = {"consent": True, "role": "undisclosed", "usual": "calculator"}
GRADED = {
    "A": dict(first=5887, second=4944, leaders=["b", "b", "b"], decision="revise", source="table"),
    "B": dict(first=6987, second=6000, leaders=["b", "a", "b"], decision="revise", source="table"),
}
STUDY = Path(__file__).resolve().parents[2] / "docs" / "study"


def saved(tmp_path):
    with sqlite3.connect(database(tmp_path / "state")) as db:
        return [json.loads(row[0]) for row in db.execute("SELECT record FROM study")]


def test_permissions_and_order(tmp_path):
    with serve(tmp_path) as api:
        assert api.get("/study").json() == {"stage": "consent"}
        assert api.post("/study/enroll", {**ENROLL, "consent": False}).status_code == 422
        assert api.post("/study/enroll", ENROLL, headers={"origin": "https://other.invalid"}).status_code == 403
        assert api.post("/study/start", {"order": 1}).status_code == 409
        assert saved(tmp_path) == []
        starts = []
        for _ in range(4):
            other = api.other_session()
            ready = other.post("/study/enroll", ENROLL).raise_for_status().json()
            assert "task" not in ready
            assert other.post("/study/start", {"order": 2}).status_code == 409
            task = other.post("/study/start", {"order": 1}).raise_for_status().json()
            starts.append((task["tool"], task["task"]["title"]))
            assert other.post("/study/start", {"order": 1}).status_code == 409
            assert other.post("/study/enroll", ENROLL).json()["stage"] == "task"
            assert api.get("/study").json() == {"stage": "consent"}
        assert len(set(starts)) == 4
        report = api.get("/study/results").json()
        assert report["participants"] == 4 and report["usual"] == report["rowproof"] == {"attempts": 2}


@pytest.mark.parametrize("slot", [0, 2])
def test_real_engine_and_private_grades(tmp_path, monkeypatch, slot):
    monkeypatch.setattr(study, "_slot", lambda _: slot)
    nexus = Stub()
    with serve(tmp_path, nexus) as api:
        original = api.snapshot()
        assert api.post("/study/enroll", ENROLL).json()["stage"] == "ready"
        for step in (1, 2):
            body = {"order": step}
            current = api.post("/study/start", body).json()
            assert current["stage"] == "task"
            assert 0 < api.get("/study").json()["remaining_ms"] <= current["remaining_ms"] <= 300000
            task = current["task"]
            filename = task["source"].split()[1]
            assert task["csv"] == (STUDY / filename).read_text()
            code = filename[-5].upper()
            answer = {**body, **GRADED[code]}
            assert api.post("/study/submit", {**answer, "seconds": 1}).status_code == 422
            assert api.post("/study/submit", {**answer, "first": 10001}).status_code == 422
            if step == 1:
                assert api.post("/study/assist", body).status_code == 403
                assert api.post("/study/submit", {**answer, "source": "draft"}).json()["stage"] == "reflect"
            else:
                assert api.post("/study/submit", answer).status_code == 409
                checked = api.post("/study/assist", body).raise_for_status().json()
                assert task["source"] in checked["wording"]
                assert all(f"{answer[k] / 100:.2f}%" in checked["wording"] for k in ("first", "second"))
                assert api.post("/study/submit", answer).json()["stage"] == "reflect"
            # Resending cannot change the original grade.
            assert api.post("/study/submit", {**answer, "first": 1}).json()["stage"] == "reflect"
            api.post("/study/reflect", {**body, "confidence": 4, "assisted": False}).raise_for_status()
        feedback = {"difficulty": "time", "explanation": "weights"}
        assert api.post("/study/finish", {**feedback, "use_again": "free text"}).status_code == 422
        assert api.post("/study/finish", {**feedback, "use_again": "unsure"}).json()["stage"] == "done"
        assert api.post("/study/start", {"order": 1}).status_code == 409
        assert not nexus.requests
        assert api.get("/snapshots/" + original["snapshot_id"]).json()["active"]
        person, = saved(tmp_path)
        first, second = person["trials"]
        assert first["error_code"] == "source_error" and second["correct"]
        assert person["comprehension"]
        assert person["use_again"] == "unsure"
        assert api.get("/study/results").json()["use_again"] == {}
        assert not set(first).intersection({"first", "second", "leaders", "started", "ip", "source"})
        assert "trials" not in api.get("/study/results").text
        api.other_session().post("/study/withdraw", {}).raise_for_status()
        assert saved(tmp_path)
        assert api.post("/study/withdraw", {}).json() == {"stage": "consent"}
        assert saved(tmp_path) == []


def test_timeout_and_preview_isolation(tmp_path, monkeypatch):
    with serve(tmp_path) as api:
        api.post("/study/enroll?preview=true", ENROLL).raise_for_status()
        api.post("/study/start?preview=true", {"order": 1}).raise_for_status()
        assert not database(tmp_path / "state").exists()
        assert api.get("/study").json()["stage"] == "consent"
        assert api.get("/study/results").json()["participants"] == 0
        api.post("/study/enroll", ENROLL).raise_for_status()
        api.post("/study/start", {"order": 1}).raise_for_status()
        instant = study.time.time()
        monkeypatch.setattr(study.time, "time", lambda: instant + 301)
        state = api.post("/study/submit", {"order": 1, **GRADED["A"]}).json()
        assert state["stage"] == "reflect" and state["timeout"]
        trial = saved(tmp_path)[0]["trials"][0]
        assert trial["seconds"] == 300 and trial["error_code"] == "timeout"
        assert api.get("/study?preview=true").json()["timeout"]


def test_submitted_grade_survives_restart_before_optional_feedback(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "_slot", lambda _: 0)
    with serve(tmp_path, live_enabled=False) as api:
        api.post("/study/enroll", ENROLL).raise_for_status()
        api.post("/study/start", {"order": 1}).raise_for_status()
        api.post("/study/submit", {"order": 1, **GRADED["A"]}).raise_for_status()
        cookies = api.client.cookies
    with serve(tmp_path, live_enabled=False) as api:
        api.client.cookies.update(cookies)
        assert api.get("/study").json()["stage"] == "reflect"
        person, = saved(tmp_path)
        trial, = person["trials"]
        assert trial["completed"] and trial["correct"] and trial["seconds"] >= 0
        assert not {"first", "second", "leaders", "source"}.intersection(trial)
        report = api.other_session().get("/study/results").json()
        assert report["participants"] == 1 and report["attempted_both"] == 0
        assert report["usual"] == {"attempts": 1} and report["rowproof"] == {"attempts": 0}
        api.post("/study/withdraw", {}).raise_for_status()
        assert saved(tmp_path) == []


def test_report_only_paired_correct_times_and_disclosure_floor():
    def pair(seconds, correct):
        return {"stage": "done", "trials": [
            dict(tool="usual", seconds=seconds, correct=correct, completed=True),
            dict(tool="rowproof", seconds=60, correct=True, completed=True),
        ]}

    observations = [pair(30, False), pair(50, True), pair(55, True), pair(80, True), pair(60, True)]
    report = study_reports.public_report(observations, "test", 0)
    assert report["usual"]["correct"] == 4 and report["correct_both"] == 4
    assert report["paired_usual_minus_rowproof_seconds"] is None
    assert report["usual"]["median_correct_seconds"] is None
    observations += [pair(40, True), {"stage": "task", "trials": [dict(tool="usual", started=0)]}]
    report = study_reports.public_report(observations, "test", 301)
    assert report["paired_usual_minus_rowproof_seconds"] == -5
    assert report["usual"]["attempts"] == 7 and report["usual"]["timeouts"] == 1
    assert report["correct_both"] == 5


def test_local_export_excludes_owners_and_handles_declined_answers(tmp_path):
    from runpy import run_path

    export = run_path(str(STUDY / "export.py"))["export"]
    read = run_path(str(STUDY / "report.py"))["read_attempts"]
    folder, output = tmp_path / "state", tmp_path / "test.csv"
    with serve(tmp_path) as api:
        build = api.get("/study/results").json()["build"]
        with pytest.raises(ValueError, match="no unexpired"):
            export(folder, build, output)
        api.post("/study/enroll", ENROLL).raise_for_status()
        api.post("/study/start", {"order": 1}).raise_for_status()
        with pytest.raises(ValueError, match="still open"):
            export(folder, build, output)
        api.post("/study/submit", {"order": 1, "reason": "tool_failure"}).raise_for_status()
        assert export(folder, build, output) == 1
        data = read(output)
        trial, = data[1].values()
        assert trial["confidence"] == trial["assisted"] == ""
        assert trial["error_code"] == "tool_failure" and trial["correct"] == "no"
        with pytest.raises(FileExistsError):
            export(folder, build, output)


def test_single_browser_cannot_repeat_for_extra_scores_or_overload(tmp_path):
    with serve(tmp_path) as api:
        for _ in range(60):
            api.post("/study/enroll", ENROLL).raise_for_status()
        assert api.post("/study/enroll", ENROLL).status_code == 429
        assert len(saved(tmp_path)) == 1
        assert api.other_session().get("/study/results").json()["participants"] == 0


def test_client_upgrade_preserves_cookie_timer_and_independent_reports(tmp_path, monkeypatch):
    """Restart on the same volume with an in-flight cookie from the prior client."""
    previous = "e1a84fcb050dc7e6"
    with monkeypatch.context() as old:
        old.setattr(study, "build_id", lambda _: previous)
        old.setattr(study, "_slot", lambda _: 0)
        with serve(tmp_path, live_enabled=False) as api:
            api.post("/study/enroll", ENROLL).raise_for_status()
            task = api.post("/study/start", {"order": 1}).raise_for_status().json()
            cookies = api.client.cookies
            assert api.get("/study/results").json()["participants"] == 1
    before, = saved(tmp_path)
    with serve(tmp_path, live_enabled=False) as api:
        api.client.cookies.update(cookies)
        resumed = api.get("/study").raise_for_status().json()
        assert resumed["stage"] == "task"
        assert resumed["task"] == task["task"] and resumed["remaining_ms"] <= task["remaining_ms"]
        assert saved(tmp_path) == [before]
        assert api.post("/study/enroll", ENROLL).json()["stage"] == "task"
        assert api.post("/study/start", {"order": 1}).status_code == 409
        assert api.post("/study/submit", {"order": 1, **GRADED["A"]}).json()["stage"] == "reflect"
        api.post("/study/reflect", {"order": 1, "confidence": None, "assisted": None}).raise_for_status()
        assert api.post("/study/start", {"order": 2}).json()["tool"] == "rowproof"
        api.post("/study/assist", {"order": 2}).raise_for_status()
        api.post("/study/submit", {"order": 2, **GRADED["B"]}).raise_for_status()
        api.post("/study/reflect", {"order": 2, "confidence": None, "assisted": None}).raise_for_status()
        assert api.post("/study/finish", {"difficulty": None, "explanation": None}).json()["stage"] == "done"
        report = api.get("/study/results").raise_for_status().json()
        assert report["build"] != previous and report["participants"] == 0
        archived, = report["previous_builds"]
        assert archived["build"] == previous and archived["attempted_both"] == archived["participants"] == 1
        assert archived["usual"] == archived["rowproof"] == {"attempts": 1}
        assert "trials" not in json.dumps(report) and "owner" not in json.dumps(report)
        other = api.other_session()
        assert other.get("/study").json()["stage"] == "consent"
        other.post("/study/enroll", ENROLL).raise_for_status()
        other.post("/study/start", {"order": 1}).raise_for_status()
        fresh = other.get("/study/results").json()
        assert fresh["participants"] == 1 and fresh["attempted_both"] == 0
        assert fresh["previous_builds"] == [archived]
        assert len(saved(tmp_path)) == 2
        assert api.post("/study/withdraw", {}).json()["stage"] == "consent"
        final = other.get("/study/results").json()
        assert final["participants"] == 1 and final["previous_builds"] == []


def test_upgrade_does_not_restart_expired_timers_or_extend_retention(tmp_path, monkeypatch):
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    entry = web_dir / "index.html"
    entry.write_text('<script src="assets/old.js"></script>')
    with serve(tmp_path, live_enabled=False) as api:
        api.post("/study/enroll", ENROLL).raise_for_status()
        api.post("/study/start", {"order": 1}).raise_for_status()
        cookies = api.client.cookies
        build = api.get("/study/results").json()["build"]
        instant = study.time.time()
    entry.write_text('<script src="assets/new.js"></script>')
    with serve(tmp_path, live_enabled=False) as api:
        api.client.cookies.update(cookies)
        monkeypatch.setattr(study.time, "time", lambda: instant + 302)
        response = api.get("/study").raise_for_status().json()
        assert response["stage"] == "reflect" and response["timeout"]
        report = api.get("/study/results").json()
        assert report["build"] != build and report["previous_builds"][0]["build"] == build
        monkeypatch.setattr(study.time, "time", lambda: instant + study.DAYS * 86400 + 1)
        assert api.get("/study/results").json()["previous_builds"] == []
        assert saved(tmp_path) == []


def test_use_again_is_optional_and_suppressed_by_choice_and_build(tmp_path):
    assert study.Feedback(explanation=None, difficulty=None).use_again is None
    assert study.Feedback(explanation=None, difficulty=None, use_again=None).use_again is None
    with serve(tmp_path, live_enabled=False) as api:
        current = api.get("/study/results").json()["build"]
        with sqlite3.connect(database(tmp_path / "state")) as db:
            for build, choices in [(current, ["yes"] * 5 + ["no", "unsure", None]), ("old", ["no"] * 4)]:
                for index, choice in enumerate(choices + ["legacy"]):
                    record = {"stage": "done", "trials": [{"tool": "usual", "completed": False}]}
                    if choice != "legacy":
                        record["use_again"] = choice
                    db.execute("INSERT INTO study VALUES (?, ?, ?, ?)",
                               (str(index), build, study.time.time(), json.dumps(record)))
        report = api.get("/study/results").json()
        assert report["use_again_answered"] == 7 and report["use_again"] == {"yes": 5}
        older, = report["previous_builds"]
        assert older["use_again_answered"] is None and older["use_again"] == {}


def test_balanced_pairs_and_legacy_assignments():
    from collections import Counter

    used = []
    for _ in range(8):
        used.append(study._slot(used))
    assert set(used) == set(range(4, 12))
    assert len({s % 4 for s in used[:4]}) == 4
    first = Counter()
    by_tool = Counter()
    for slot in used:
        pair = [study._assignment({"slot": slot, "order": step}) for step in (1, 2)]
        first[pair[0][1]] += 1
        assert {t for _, t in pair} == {"usual", "rowproof"}
        assert {study_reports.KEY[task][2] for task, _ in pair} == {"publish", "revise"}
        assert len({study.TASKS[task]["title"] for task, _ in pair}) == 2
        by_tool.update(pair)
    assert first == {"usual": 4, "rowproof": 4}
    assert all(by_tool[task, tool] == 2 for task in "ABCD" for tool in first)
    for slot in range(4):
        assert {study._assignment({"slot": slot, "order": i})[0] for i in (1, 2)} == {"A", "B"}


@pytest.mark.parametrize(("slot", "code"), [(5, "A"), (11, "B"), (9, "C"), (7, "D")])
def test_check_recommends_from_evidence_and_grades_disagreement(tmp_path, monkeypatch, slot, code):
    monkeypatch.setattr(study, "_slot", lambda _: slot)
    with serve(tmp_path, live_enabled=False) as api:
        api.post("/study/enroll", ENROLL).raise_for_status()
        task = api.post("/study/start", {"order": 1}).raise_for_status().json()["task"]
        assert task["csv"] == (STUDY / f"task-{code.lower()}.csv").read_text()
        assert "decision" not in task
        result = api.post("/study/assist", {"order": 1}).raise_for_status().json()
        (a, b), leaders, decision = study_reports.KEY[code]
        assert result["decision"] == decision and task["source"] in result["wording"]
        assert result["observed"] == "higher"
        assert result["comparison"]["a"]["value"]["display"] == f"{a / 100:.2f}%"
        assert result["comparison"]["b"]["value"]["display"] == f"{b / 100:.2f}%"
        reply = dict(order=1, first=a, second=b, leaders=leaders, source="table", decision=decision)
        assert study_reports.score(code, study.Answer(**reply))["correct"]
        reply["decision"] = "publish" if decision == "revise" else "revise"
        api.post("/study/submit", reply).raise_for_status()
        trial = saved(tmp_path)[0]["trials"][0]
        assert not trial["correct"] and not trial["decision"]
        assert trial["error_code"] == ("false_reassurance" if decision == "revise" else "needless_revision")
