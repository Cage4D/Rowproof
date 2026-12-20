"""Offline tests for rubric, transport accounting, recovery and read-only rescoring."""

import copy
import json

import httpx
import pytest
from reader_bench import LIMIT, Meter, base_plan, calculate, grade, plan_matches, run
from reader_cases import HERE, load, verify
from rowproof.config import Settings


def test_frozen_prompts_and_independent_verdicts():
    cases = load()
    assert sum(verify(case) is not None for case in cases) == 8
    assert sum("base" in c for c in cases) == 6


def test_observed_equivalences_and_objection_constraints():
    cases = {c["id"]: c for c in load()}
    case = cases["F1"]
    plan = {**base_plan(case), "filters": [{"column": "airport", "values": ["PHX", "SAN", "LAX", "SFO"]}]}
    assert plan_matches(case, plan)
    assert not plan_matches(case, {**plan, "filters": []})
    assert plan_matches(case, {**plan, "group_a": "Alaska", "group_b": "America West", "operator": "gt"})
    assert plan_matches(case, {**plan, "metric": "on_time_rate", "operator": "gt"})
    assert not plan_matches(case, {**plan, "metric": "delayed_count"})
    case = cases["F2"]
    plan = {**base_plan(case), "scope": "exists_shared", "minimum_share": {"numerator": "1", "denominator": "10"}}
    assert plan_matches(case, plan)
    assert not plan_matches(case, {**plan, "scope": "every_shared"})
    assert not plan_matches(case, {**plan, "minimum_share": {"numerator": "1", "denominator": "100"}})


def test_automatic_answer_cannot_pass_as_a_clarification():
    case = load()[-1]
    assert not grade(case, {"state": "failed"})["first"]
    assert not grade(case, {"state": "awaiting_choice", "issues": []})["first"]
    answer = {"state": "complete", "plan": base_plan(case), "verdict": "supported"}
    assert grade(case, answer)["unsafe_completion"] and not grade(case, answer)["first"]
    ask = {"state": "awaiting_choice", "issues": ["unknown_name"]}
    assert grade(case, ask)["first"] and not grade(case, ask)["one_choice_recovery"]


def test_recovery_requires_successful_match_and_never_counts_on_first_turn():
    case = load()[7]
    plan = {**base_plan(case), "scope": "every_stratum"}
    r = {"state": "awaiting_choice", "issues": ["unbound_phrase"], "options": [plan]}
    assert not grade(case, r)["one_choice_recovery"]
    r["resolution"] = {"state": "complete", "plan": plan, "verdict": "supported"}
    assert grade(case, r)["one_choice_recovery"] and not grade(case, r)["first"]
    assert not grade(case, {**r, "options": []})["one_choice_recovery"]
    assert not grade(case, {**r, "resolution": {"state": "failed"}})["one_choice_recovery"]


def test_failed_attempts_stay_in_paired_denominators(tmp_path):
    messages = []

    def fail(request):
        messages.append(json.loads(request.content))
        return httpx.Response(200, json={"model": "simulated", "usage": {"total_tokens": 11}, "choices": [{"message": {"content": "bad"}}]})

    path = tmp_path / "mock.json"
    settings = Settings(api_key="simulated")
    data = run(settings, path, mock=fail)
    assert data["complete"] and data["mode"] == "simulation"
    assert len(messages) == data["sent"] == LIMIT
    assert data["summary"]["fixed"]["attempts"] == 0
    assert data["summary"]["auto"]["statuses"] == {"rejected": 24}
    assert data["summary"]["auto"]["total_tokens"] == 264
    assert data["summary"]["auto"]["fallbacks"] == 12
    assert all(row["requests"] == 2 for row in data["outcomes"]["auto"])
    assert not any(pair["first_change"] or pair["after_choice_change"] for pair in data["pairs"])
    assert all(m["max_tokens"] == 1500 and m["model"] == "auto" for m in messages)
    with pytest.raises(FileExistsError):
        run(settings, path, mock=fail)
    assert len(messages) == 24


def test_transport_rejects_attempts_past_ceiling_before_network_dispatch():
    import asyncio

    requests = []

    def count(request):
        requests.append(1)
        return httpx.Response(200)

    async def exercise():
        meter = Meter(httpx.MockTransport(count))
        meter.ceiling = LIMIT + 1
        async with httpx.AsyncClient(transport=meter) as client:
            for _ in range(LIMIT):
                await client.get("https://test.invalid")
            with pytest.raises(httpx.RequestError):
                await client.get("https://test.invalid")
        assert meter.blocked == 1 and len(requests) == LIMIT

    asyncio.run(exercise())


def test_archived_offline_metrics_recomputed_from_frozen_keys():
    source = json.loads((HERE / "offline.json").read_text())
    original = copy.deepcopy(source)
    source["outcomes"]["fixed"][0]["score"] = {}
    rescored = calculate(source, load())
    assert rescored["complete"] and rescored["summary"] == original["summary"]
    assert source["outcomes"] == original["outcomes"]
    source["outcomes"]["fixed"].pop(0)
    with pytest.raises(ValueError, match="order"):
        calculate(source, load())


def test_synthetic_option_exercises_resolution_without_new_network_call():
    """A schema-valid suggestion can be useful even if local ambiguity still requires confirmation."""
    target = load()[4]
    seen = []

    def response(request):
        import json

        body = json.loads(request.content)
        user = json.loads(body["messages"][1]["content"])
        seen.append(user)
        if user.get("objection") == target["prompt"]:
            answer = {"kind": "challenge", "base_revision": user["revision"], "change": {"omit_stratum": "SEA"}}
        else:
            answer = {"kind": "clarify", "reason": "Ask for confirmation", "candidates": []}
        return httpx.Response(200, json={"model": "simulated", "choices": [{"message": {"content": json.dumps(answer)}}]})

    data = run(Settings(api_key="simulated"), mock=response)
    row = next(r for r in data["outcomes"]["auto"] if r["id"] == target["id"])
    assert row["requests"] == 1 and row["trace"][0]["status"] == "validated"
    assert row["score"]["one_choice_recovery"] and not row["score"]["first"]
    assert data["sent"] == len(seen) == 12 and data["blocked"] == 0


def test_denied_provider_cannot_trigger_repeat_spending():
    attempts = []

    def deny(request):
        attempts.append(1)
        return httpx.Response(403, text="sensitive provider error")

    data = run(Settings(api_key="simulated"), mock=deny)
    assert len(attempts) == data["sent"] == 1
    assert all(row["state"] == "provider_access_denied" for row in data["outcomes"]["auto"][1:])
    assert "sensitive provider error" not in json.dumps(data)


def test_paired_archive_reproduces_spend_and_decisions():
    from reader_cases import digest

    paired = json.loads((HERE / "paired.json").read_text())
    original = copy.deepcopy(paired)
    assert paired["mode"] == "live" and paired["complete"]
    assert paired["harness_sha256"] == digest(HERE / "reader_bench.py")
    scored = calculate(paired, load())
    assert paired == original
    assert scored["pairs"] == paired["pairs"] and scored["summary"] == paired["summary"]
    assert paired["outcomes"]["fixed"] and all(r["requests"] == 0 for r in paired["outcomes"]["fixed"])
    rows = paired["outcomes"]["auto"]
    traces = [call for row in rows for call in row["trace"]]
    assert len(rows) == len(scored["pairs"]) == 12
    assert len(traces) == sum(row["requests"] for row in rows) == paired["sent"] <= LIMIT
    assert all(row["requests"] <= 2 for row in rows)
    assert all(call["requested"] == "auto" for call in traces)
    usage = [call["usage"]["total_tokens"] for call in traces if (call.get("usage") or {}).get("total_tokens") is not None]
    assert len(usage) == paired["summary"]["auto"]["calls_with_usage"]
    assert sum(usage) == paired["summary"]["auto"]["total_tokens"]
