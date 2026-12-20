"""No provider key or network. Check scoring, matching and error accounting independently of app tests."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from rowproof.config import Settings
from run import DIRECT, STRUCTURED, ask, load_cases, report, rescore, score

HERE = Path(__file__).parent


def history(name="live-20"):
    return json.loads((HERE / "results" / f"{name}.json").read_text())


@pytest.mark.parametrize("name", ["offline-first-run", "offline-after-fixes", "live-20", "live-20-rowproof-1500"])
def test_rescore_history_from_answers(name):
    data = history(name)
    for rows in data["outcomes"].values():
        for row in rows:
            row.pop("score")
    found = rescore(data, *load_cases())
    for arm, old in data["summary"].items():
        assert old.items() <= found["summary"][arm].items()


def test_rescore_rejects_changed_key_and_unmatched_cases():
    data = history()
    data["outcomes"]["direct"][0]["expected"]["warning"] = "changed"
    with pytest.raises(ValueError, match="Changed label"):
        rescore(data, *load_cases())
    data = history()
    data["outcomes"]["structured"].pop()
    with pytest.raises(ValueError, match="Mismatched"):
        rescore(data, *load_cases())


def test_absent_calls_and_fallback_are_distinct():
    found = rescore(history(), *load_cases())
    assert found["coverage"]["direct"] == {"attempted": 20, "unattempted": 80}
    assert found["coverage"]["rowproof_offline"]["attempted"] == 0
    summary = found["summary"]["rowproof_auto"]
    assert summary["cases_without_calls"] == 2
    assert summary["degraded_cases"] == summary["cases_with_only_failed_calls"] == 1
    assert summary["cases_with_validated_reply"] == 17
    assert summary["failed_calls"] == 5
    assert summary["timeout_calls"] == 0


def via_mock(handler, prompt=DIRECT):
    case = load_cases()[0][0]

    async def once():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ask(client, Settings(), prompt, case)

    return case, asyncio.run(once())


@pytest.mark.parametrize("prompt", [DIRECT, STRUCTURED])
def test_retry_retains_token_usage_and_sends_only_public_case(prompt):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        text = '["cut off' if len(seen) == 1 else '{"verdict":"supported","warning":"none","gap_pp":37.29}'
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}], "usage": {"total_tokens": 12}, "model": "auto"})

    case, got = via_mock(handler, prompt)
    assert len(seen) == 2 and seen[0] == seen[1]
    assert json.loads(seen[0]["messages"][1]["content"]) == {k: case[k] for k in ("table", "metadata", "claim")}
    assert [c["attempt"] for c in got["trace"]] == [1, 2]
    assert [c["status"] for c in got["trace"]] == ["ValueError", "ok"]
    assert all(c["returned"] is None and c["usage"]["total_tokens"] == 12 for c in got["trace"])
    assert score(case, got)["all_right"]


@pytest.mark.parametrize("body", [[], {"choices": [{"message": {"content": {}}}]},
                                  {"choices": [{"message": {"content": '{"verdict":"supported","warning":"none","gap_pp":NaN}'}}]}])
def test_malformed_replies_cannot_pass(body):
    case, got = via_mock(lambda _: httpx.Response(200, json=body))
    assert len(got["trace"]) == 2
    assert not score(case, got)["answered"]


def test_timeout_stays_in_denominator():
    def timeout(request):
        raise httpx.ReadTimeout("test", request=request)

    case, got = via_mock(timeout)
    row = {**case, "got": got, "ms": 123, "score": score(case, got)}
    summary = report({"direct": [row]}, 100)["summary"]["direct"]
    assert summary["timeout_calls"] == summary["failed_calls"] == 2
    assert summary["no_answer"] == "1/1"
    assert summary["everything_right"] == "0/1"
    assert summary["calls_with_token_usage"] == 0 and summary["tokens"] is None
