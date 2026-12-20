"""Check the study materials against the actual structured API without collecting observations."""

import re
from pathlib import Path
from runpy import run_path

import pytest
from app_helpers import serve

STUDY = Path(__file__).resolve().parents[2] / "docs" / "study"
REPORT = run_path(str(STUDY / "report.py"))


@pytest.mark.parametrize(("task", "rates", "directions"), [
    ("a", ("58.87%", "49.44%"), {"Walk-in": "lower", "Phone": "lower", "Online": "lower"}),
    ("b", ("69.87%", "60.00%"), {"Laptop": "lower", "Phone": "higher", "Tablet": "lower"}),
])
def test_handout_to_checked_source(task, rates, directions, tmp_path):
    handout = (STUDY / f"task-{task}.md").read_text(encoding="utf-8")
    draft = re.search("“(.+?)”", handout).group(1)
    fields = dict(re.findall(r"^\| (.*?) \| (.*?) \|$", handout, re.MULTILINE))
    metadata = {
        "event_label": fields["Event name"], "total_label": fields["Total name"],
        "stratum_label": fields["Category name"], "rate_label": fields["Rate name"],
        "period": fields["Period"], "source_note": fields["Source note"],
    }
    with serve(tmp_path, live_enabled=False) as api:
        opened = api.client.post(
            "/api/v1/imports", content=(STUDY / f"task-{task}.csv").read_bytes(),
            headers={"content-type": "application/octet-stream"},
        ).raise_for_status().json()
        view = opened["view"]
        columns = {name: role["column"] for name, role in view["suggestion"]["roles"].items()}
        snapshot = api.post(f"/imports/{opened['import_id']}/snapshot", {
            "header_row": view["header_row"], "sheet": view["sheet"], "columns": columns,
            "confirmed": True, "metadata": metadata,
        }).raise_for_status().json()
        run = api.run(snapshot_id=snapshot["snapshot_id"], claim=draft, mode="structured")
        assert run["state"] == "complete" and run["provider"]["status"] == "not_used"
        result = run["result"]
        assert result["verdict"]["claim"]["status"] == "contradicted"
        comparison = result["comparison"]
        assert tuple(comparison[g]["value"]["display"] for g in ("a", "b")) == rates
        assert {s["label"]: s["direction"] for s in comparison["strata"]} == directions
        path = f"/runs/{run['run_id']}"
        revision = {"expected_revision": run["revision"]}
        repairs = api.post(path + "/repairs", {**revision, "mode": "structured"}).json()
        overall = next(c for c in repairs["candidates"] if c["scope_change"] and c["adds_qualification"])
        checked = api.post(path + "/recheck", {**revision, "candidate_id": overall["id"]}).json()
        assert checked["checked"]
        assert all(value in checked["sourced_text"] for value in (*rates, fields["Source note"], fields["Period"]))
        replay = api.post(path + "/replay", {}).json()
        assert replay["matched"] and replay["independent"]["matched"]


def test_blank_sheet_reports_no_measurements(capsys):
    REPORT["report"](REPORT["read_attempts"](STUDY / "user-study.csv"))
    status = capsys.readouterr().out
    assert "attempts: 0" in status and "unmeasured" in status and "Median" not in status


def test_report_counts_failures_and_uses_only_correct_pairs(capsys):
    # Arithmetic fixtures only. No study file, answers or participant information.
    def success(seconds):
        return {"completed": "yes", "correct": "yes", "assisted": "no", "error_code": "", "seconds": seconds}

    timeout = {"completed": "no", "correct": "no", "assisted": "yes", "error_code": "timeout", "seconds": 300}
    REPORT["report"]({
        1: {"usual": success(50), "rowproof": success(45)},
        2: {"usual": success(60), "rowproof": success(75)},
        3: {"usual": timeout, "rowproof": success(100)},
        4: {"usual": success(10)},
    })
    text = capsys.readouterr().out
    assert "usual: 3/4 submitted, 3/4 correct" in text and "timeout: 1" in text
    assert "rowproof: 3/3 submitted, 3/3 correct" in text
    assert "Correct both ways: 2/4" in text
    assert "Median paired difference (usual minus Rowproof): -5 s (n=2)" in text


def test_missing_source_cannot_count_as_correct(tmp_path):
    path = tmp_path / "invalid.csv"
    path.write_text((STUDY / "user-study.csv").read_text() + "1,undisclosed,test,A,rowproof,1,1,yes,yes,no,,,no\n")
    with pytest.raises(ValueError, match="correct, sourced completion"):
        REPORT["read_attempts"](path)
