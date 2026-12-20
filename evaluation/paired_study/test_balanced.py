"""Regression checks on the recorded 60 pairs, including missing and failed trials."""

import json
from pathlib import Path

import pytest
from paired_report import audit, summarize

HERE = Path(__file__).resolve().parent


def saved():
    return json.loads((HERE / "results.json").read_text())


def test_balanced_outcomes():
    data = saved()
    result = summarize(audit(data))
    assert result["correct_pairs"] == 60 and result["workflow_failures"] == 0
    for arm in ("rowproof", "usual"):
        s = result[arm]
        assert s["publishable"] == s["misleading"] == 30
        assert s["correct_decisions"] == s["correct_and_sourced"] == 60
        assert s["wrong_approvals"] == s["unnecessary_revisions"] == 0
    assert result["rowproof"]["median_sentence_ms"] == 388.5
    assert result["usual"]["median_sentence_ms"] == 130.5
    assert result["usual_minus_rowproof_median_ms"] == -254.5
    assert (result["rowproof_faster"], result["usual_faster"], result["tied"]) == (2, 58, 0)


@pytest.mark.parametrize("change", ["participant", "duplicate", "unbalanced", "source", "order", "time"])
def test_audit_rejects_corrupt_comparisons(change):
    data = saved()
    batch = data["batches"][0]
    row = batch["rows"][0]
    step = row["steps"][0]
    if change == "participant":
        batch["participant_rows"] = 1
    elif change == "duplicate":
        batch["rows"][-1] = row
    elif change == "unbalanced":
        step["expected"] = "publish"
    elif change == "source":
        step["body"] = {}
    elif change == "order":
        row["steps"].reverse()
    elif change == "time":
        step["sentence_ms"] = step["end_ms"] + 1
    with pytest.raises(ValueError):
        audit(data)


def test_errors_count_against_correctness_and_exclude_paired_timing():
    data = saved()
    steps = data["batches"][0]["rows"][0]["steps"]
    steps[0].update(decision="publish", correct=False, error="false_reassurance")
    steps[1].update(decision="revise", correct=False, error="needless_revision")
    result = summarize(audit(data))
    assert result["sessions"] == 60 and result["correct_pairs"] == 59
    assert result["usual"]["wrong_approvals"] == result["rowproof"]["unnecessary_revisions"] == 1


def test_website_uses_just_the_balanced_sessions_and_omits_answers():
    from publish_paired import PUBLIC, project

    report = project(saved())
    assert report == json.loads(PUBLIC.read_text())
    assert report["automated"] and len(report["runs"]) == 60
    assert all(set(r[tool]) == {"correct", "sentence_ms", "end_ms"}
               for r in report["runs"] for tool in ("usual", "rowproof"))
    assert all(set(r) == {"run", "engine", "version", "width", "height", "path", "usual", "rowproof"}
               for r in report["runs"])
