"""Offline checks of the published browser measurements and their denominators."""

import json

import pytest
from audit_matrix import HERE, audit, summarize, timing


def load():
    return json.loads((HERE / "matrix.json").read_text())


def test_complete_and_replayable():
    data = load()
    rows = audit(data)
    results = summarize(rows)
    assert len(rows) == 63 and len(results["failures"]) + results["passed"] == 63
    assert all(cell["scheduled"] == 9 for cell in results["by_path"].values())
    assert results["preview_submissions"] == results["preview_passed"] * 2
    assert results["rates_checked"] == results["preview_passed"] * 8
    assert results["sourced"]["n"] == results["by_path"]["airline"]["passed"]
    assert timing([100, 30, 10, 40]) == dict(n=4, median_ms=35, p95_ms=100, min_ms=10, max_ms=100)


@pytest.mark.parametrize("bad", [
    "duplicate", "missing", "live", "storage", "human", "duration", "raw", "invalid",
    "language", "input", "build", "failed_with_body",
])
def test_reject_misleading_evidence(bad):
    record = load()
    batch = record["batches"][0]
    rows = batch["rows"]
    if bad == "duplicate":
        rows[-1] = rows[0]
    elif bad == "missing":
        rows.pop()
    elif bad == "live":
        batch["after"]["provider_calls"] = 1
    elif bad == "storage":
        batch["after"]["participant_rows"] = 1
    elif bad == "human":
        record["automated"] = False
    elif bad == "duration":
        next(r for r in rows if r["path"] == "airline")["sourced_ms"] = -1
    elif bad == "raw":
        next(r for r in rows if r["path"] == "insert")["steps"][0]["body"] = {}
    elif bad == "invalid":
        next(r for r in rows if r["path"] == "campaign")["invalid_status"] = 200
    elif bad == "language":
        next(r for r in rows if r["path"] == "decimal-comma")["environment"]["language"] = "en-GB"
    elif bad == "input":
        steps = next(r for r in rows if r["path"] == "reload")["steps"]
        next(s for s in steps if s["tool"] == "rowproof")["activation"] = "mouse"
    elif bad == "build":
        batch["build"] = "other"
    elif bad == "failed_with_body":
        row = next(r for r in rows if r["path"] == "insert")
        row.update(failure="Unsuccessful", body={})
    with pytest.raises(ValueError):
        audit(record)


def test_failure_keeps_denominator():
    record = load()
    original = summarize(audit(record))
    run = next(r for b in record["batches"] for r in b["rows"] if r["path"] == "airline" and "failure" not in r)
    run["failure"] = "Test error"
    result = summarize(audit(record))
    assert result["passed"] == original["passed"] - 1
    assert result["by_path"]["airline"]["scheduled"] == 9
    assert result["sourced"]["n"] == original["sourced"]["n"] - 1
    assert len(result["failures"]) == len(original["failures"]) + 1
