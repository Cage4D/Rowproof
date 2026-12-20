"""Use only a local transport and a separate development spreadsheet."""

import json
import sys
from pathlib import Path

import httpx
import pytest
from rowproof.config import Settings

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from evaluation.sheets import collect_sheets as runner
    from evaluation.sheets.score_sheets import check_ledger, groups
finally:
    sys.path.pop(0)

TASK = {"id": "dev", "question": "How often did these couriers get packages back after dispatch, by district?",
        "csv": "Company,Region,Items sent,Items delivered,Returns\nLark,X,100,85,5\nLark,Y,100,98,3\nRobin,X,100,90,10\nRobin,Y,100,97,4"}


def test_spend_requires_flags(tmp_path):
    with pytest.raises(ValueError):
        runner.collect([TASK], Settings(api_key="dummy"), tmp_path / "unused", 4)
    with pytest.raises(ValueError):
        runner.collect([TASK], Settings(api_key="dummy", base_url="https://example.org"), tmp_path / "unused", 3)
    with pytest.raises(ValueError):
        check_ledger({"mode": "simulation"}, [TASK])


@pytest.mark.parametrize(("question", "assisted"), [
    (TASK["question"], "clarify"),  # A dispatch date does not specify the population.
    ("Compare couriers on parcels coming back out of all items sent, by district.", "answer"),
])
def test_isolation(tmp_path, monkeypatch, question, assisted):
    calls = []

    def mock(req):
        calls.append(json.loads(req.content))
        reply = {"kind": "mapping", "group": "A", "stratum": "B", "events": "E", "total": "C"}
        return httpx.Response(200, json={"model": "mock", "choices": [{"message": {"content": json.dumps(reply)}}]})

    monkeypatch.setattr(runner, "digest", lambda _: "mock")
    output = tmp_path / "simulated.json"
    result = runner.collect([{**TASK, "question": question}], Settings(api_key="mock-secret"), output, 3, mock)
    assert result["mode"] == "simulation" and len(calls) == result["budget"]["sent"] == 3
    assert len({req["messages"][1]["content"] for req in calls}) == 1
    assert "Robin" not in str(calls) and "mock-secret" not in output.read_text()
    assert [r["answer"]["action"] for r in result["records"]] == ["clarify", assisted, "answer", "answer"]
    if assisted == "clarify":
        assert result["records"][1]["answer"]["reason"] == "total"
    with pytest.raises(FileExistsError):
        runner.collect([TASK], Settings(api_key="mock-secret"), output, 3, mock)


def test_labels_agree():
    assert len(groups()[2]) == 6
