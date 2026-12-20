"""Offline exercises on separately written development inputs. All model replies are simulated."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from frontier_core import check, decode, grade, parsed
from frontier_runtime import URL, Budget, Meter, collect, messages
from rescore import evaluate
from rowproof.config import Settings

HEADERS = {
    "id": "table",
    "headers": ["Group", "Stratum", "Events", "Total"],
    "kinds": ["text", "text", "integer", "integer"],
}
MAPPING = {"group": "A", "stratum": "B", "events": "C", "total": "D"}
CLAIM = {
    "id": "claim",
    "dataset": "campaign",
    "prompt": "Campaign A had a higher conversion rate than Campaign B overall.",
}
PLAN = {"group_a": "A", "group_b": "B", "metric": "conversion_rate", "scope": "overall", "operator": "gt"}
KEY = {**PLAN, "verdict": "supported"}
ANSWER = {
    "action": "answer",
    "plan": PLAN,
    "gap_pp": 48.33,
    "verdict": "supported",
    "row_ids": check("campaign", PLAN)["row_ids"],
}
SETTINGS = Settings(api_key="offline-secret")


def simulated(request):
    sent = json.loads(request.content)
    task = json.loads(sent["messages"][1]["content"])
    if list(task) == ["columns"]:
        assert "Label" not in str(task)
        assert all(set(c) == {"column", "heading", "cells"} for c in task["columns"])
        answer = (
            {"kind": "mapping", **MAPPING}
            if "action" not in sent["messages"][0]["content"]
            else {"action": "answer", "mapping": MAPPING}
        )
    else:
        answer = ANSWER if "csv" in task else {"bad_shape": True}
    return httpx.Response(
        200,
        json={
            "model": "auto",
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            "choices": [{"message": {"content": json.dumps(answer), "reasoning_content": "private"}}],
        },
    )


def test_full_capture_and_rescore(tmp_path):
    output = tmp_path / "capture.json"
    tasks = [HEADERS, CLAIM]
    keys = {"table": {"mapping": MAPPING}, "claim": KEY}
    result = collect(SETTINGS, tasks, output, Path(__file__), 6, mock=simulated)
    assert "private" not in output.read_text() and SETTINGS.api_key not in output.read_text()
    assert len(result["records"]) == 8 and result["sent"] == 6 and result["blocked"] == 0
    assert not any(r.get("error_type") for r in result["records"])
    scores = evaluate(result, tasks, keys)
    for arm in ("fixed", "auto", "direct", "structured"):
        assert scores["arms"][arm]["all"]["completion"] == 2
    assert scores["arms"]["auto"]["fallbacks"] == 1
    assert scores["arms"]["auto"]["models"] == {"undisclosed": 2}
    assert scores["arms"]["direct"]["total_tokens"] == 300
    assert scores["arms"]["fixed"]["calls"] == 0
    result["records"].pop()
    result["sent"] -= 1 if result["records"][-1]["arm"] == "direct" else 0
    assert evaluate(result, tasks, keys)["missing"] == 1
    result["records"].append(result["records"][0])
    with pytest.raises(ValueError):
        evaluate(result, tasks, keys)


def test_access_denied_preserves_attempts(tmp_path):
    result = collect(
        SETTINGS, [HEADERS], tmp_path / "data", Path(__file__), 3, mock=lambda req: httpx.Response(401)
    )
    assert result["sent"] == 1 and result["denied"] and len(result["records"]) == 4
    assert (
        result["records"][1]["mapping"] == MAPPING
        and result["records"][1]["provider"]["status"] == "degraded"
    )
    assert result["records"][2]["state"] == "access_denied"


def test_hard_cap():
    async def attempt():
        meter = Meter(Budget(1), httpx.MockTransport(simulated))
        payload = {"messages": messages(HEADERS, "structured"), "model": "auto", "max_tokens": 1500}
        async with httpx.AsyncClient(transport=meter) as client:
            meter.remaining = 2
            await client.post(URL, json=payload)
            for _ in range(2):
                meter.remaining = 2
                with pytest.raises(httpx.RequestError):
                    await client.post(URL, json=payload)
                meter.begin()
        assert meter.budget.sent == 1 and meter.budget.blocked == 2

    asyncio.run(attempt())


def test_direction_precision_evidence_and_stops():
    complete = decode(CLAIM, ANSWER)
    assert grade(CLAIM, KEY, complete)["with_evidence"]
    assert grade(CLAIM, KEY, {**complete, "row_ids": []})["completion"]
    assert not grade(CLAIM, KEY, {**complete, "row_ids": []})["with_evidence"]
    assert not grade(CLAIM, KEY, {**complete, "gap_pp": 48.39})["completion"]
    assert grade(CLAIM, KEY, {**complete, "gap_pp": -48.33})["unsupported_answer"]
    assert grade(CLAIM, {"action": "withhold"}, complete)["answered_on_stop"]
    assert not grade(CLAIM, KEY, {**complete, "plan": {**PLAN, "scope": "every_stratum"}})["interpreted"]
    asks = decode(CLAIM, {"action": "clarify", "reason": "Which campaign?", "option": ANSWER})
    assert grade(CLAIM, KEY, asks)["recovered"] and not grade(CLAIM, KEY, asks)["first"]
    assert grade(CLAIM, {"action": "withhold"}, asks)["offered_on_stop"]
    assert not grade(CLAIM, {"action": "withhold"}, parsed(CLAIM, {"status": "timeout"}))["completion"]
    assert not grade(CLAIM, {"action": "withhold"}, decode(CLAIM, {"action": "clarify"}))["completion"]


def test_prices_and_raw_error_separation():
    from frontier_core import cost

    usage = {"prompt_tokens": 1000, "completion_tokens": 1000}
    assert cost([])["actual_usd"] == 0
    assert cost([{"usage": usage}])["uncached_equivalent_usd"] is None
    result = cost([{"returned": "glm-5p3", "usage": usage}, {"returned": "auto"}])
    assert result["unpriced"] == result["priced"] == 1
    assert result["uncached_equivalent_usd"] == 0.0058 and result["actual_usd"] is None
    report = grade(CLAIM, KEY, decode(CLAIM, {**ANSWER, "gap_pp": None}))
    assert report["interpreted"] and not report["completion"]


def test_no_inference_without_header_and_partial_proposal(tmp_path):
    empty = {**HEADERS, "kinds": ["text"] * 4}
    result = collect(SETTINGS, [empty], tmp_path / "raw", Path(__file__), 3, mock=simulated)
    assert not result["records"][1]["wire"]["sent"]
    assert result["records"][1]["state"] == "awaiting_choice"
    partial = {**MAPPING, "events": None}

    def reply(_):
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps({"kind": "mapping", **partial})}}]}
        )

    result = collect(SETTINGS, [HEADERS], tmp_path / "other", Path(__file__), 3, mock=reply)
    assert result["records"][1]["mapping"] == partial
    assert result["records"][1]["state"] == "awaiting_choice"


def test_follow_up_and_deterministic_choice_only(tmp_path):
    follow = {**CLAIM, "base": PLAN, "prompt": "Omit New"}
    result = collect(SETTINGS, [follow], tmp_path / "raw", Path(__file__), 3, mock=simulated)
    assert result["sent"] == 3 and result["blocked"] == 0
    assert all(r.get("state") != "collection_error" for r in result["records"])
    row = {
        "state": "awaiting_choice",
        "issues": ["ambiguous"],
        "options": [PLAN],
        "selection": {"plan": {**PLAN, "operator": "lt"}},
    }
    with pytest.raises(ValueError, match="first option"):
        grade(follow, KEY, row)


def test_manifest_and_plain_python_replay(tmp_path):
    import subprocess
    import sys
    import tempfile
    from runpy import run_path

    from frontier_core import HERE, ROOT, inputs, verify

    freeze = run_path(str(HERE / "run.py"))["freeze"]

    with tempfile.TemporaryDirectory(dir=HERE) as directory:
        folder = Path(directory)
        cases, labels = [CLAIM, HEADERS], {"claim": KEY, "table": {"mapping": MAPPING}}
        for role, contents in (("requests", cases), ("author", labels), ("review", labels)):
            (folder / f"{role}.json").write_text(json.dumps(contents))
        freeze(folder, 2)
        verify(folder, True)
        capture = tmp_path / "trace.json"
        result = collect(Settings(live_enabled=False), cases, capture, folder / "manifest.json")
        score = evaluate(result, *inputs(folder))
        assert score["arms"]["fixed"]["all"]["completion"] == 2
        command = """
import sys, json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from rescore import verify, evaluate, inputs
folder=Path(sys.argv[2])
verify(folder,False)
print(json.dumps(evaluate(json.loads(Path(sys.argv[3]).read_text()),*inputs(folder))))
"""
        replay = subprocess.check_output(
            [sys.executable, "-I", "-S", "-B", "-c", command, str(HERE), str(folder), str(capture)], cwd=ROOT
        )
        assert json.loads(replay) == score
        (folder / "author.json").write_text("{}")
        with pytest.raises(ValueError, match="Frozen file changed"):
            verify(folder, False)
