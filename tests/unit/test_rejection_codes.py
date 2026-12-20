"""Short rejection codes are fixed labels, never the raw reply or the claim."""

import asyncio
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from app_helpers import META, TABLE, Stub, serve
from rowproof.nexus.client import _content
from rowproof.nexus.validation import Rejected, check_columns, parse_json


@pytest.mark.parametrize(("raw", "expected"), [
    ("no object here", "no_json"),
    ("{broken", "invalid_json"),
])
def test_parse_json_codes(raw, expected):
    with pytest.raises(Rejected) as caught:
        parse_json(raw)
    assert caught.value.code == expected


@pytest.mark.parametrize(("raw", "known", "counts", "expected"), [
    ({"kind": "mapping", "group": "A", "stratum": "B", "events": "C", "total": "D", "extra": 1}, {"A", "B", "C", "D"}, {"C"}, "invalid_mapping"),
    ({"kind": "mapping", "group": "A", "stratum": "B", "events": "C", "total": "Z"}, {"A", "B", "C"}, {"C"}, "unknown_columns"),
    ({"kind": "mapping", "group": "A", "stratum": "A", "events": "C", "total": None}, {"A", "C"}, {"C"}, "duplicate_columns"),
    ({"kind": "mapping", "group": "A", "stratum": "B", "events": "C", "total": "D"}, {"A", "B", "C", "D"}, {"C"}, "non_count_columns"),
])
def test_mapping_rejection_codes(raw, known, counts, expected):
    with pytest.raises(Rejected) as caught:
        check_columns(raw, known, counts)
    assert caught.value.code == expected


def test_missing_message_and_text_have_codes():
    with pytest.raises(Rejected) as missing:
        _content({"choices": []})
    with pytest.raises(Rejected) as not_text:
        _content({"choices": [{"message": {"content": None}}]})
    assert (missing.value.code, not_text.value.code) == ("no_message", "no_text")


def _evaluation_module():
    path = Path(__file__).resolve().parents[2] / "evaluation" / "run.py"
    spec = importlib.util.spec_from_file_location("rowproof_evaluation_run", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_evaluation_ask_records_reason_code_and_not_raw_reply():
    module = _evaluation_module()
    raw, claim = "RAW_REPLY_MARKER_771 not json", "CLAIM_MARKER_992"
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(200, json={"model": "m", "choices": [{"message": {"content": raw}}], "usage": {}})
        answer = {"verdict": "abstain", "warning": "none", "gap_pp": None}
        return httpx.Response(200, json={"model": "m", "choices": [{"message": {"content": json.dumps(answer)}}], "usage": {}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await module.ask(client, SimpleNamespace(base_url="https://example.invalid", api_key="x", call_timeout=5), "sys",
                                    {"claim": claim, "table": "t", "metadata": {}})

    got = asyncio.run(run())
    assert got["trace"][0]["status"] == "ValueError" and got["trace"][0]["detail"]["reason_code"] == "no_json"
    assert got["trace"][1]["status"] == "ok" and got["trace"][1]["detail"]["reason_code"] is None
    stored = json.dumps(got)
    assert raw not in stored and "RAW_REPLY_MARKER_771" not in stored and claim not in stored


def test_evaluation_rowproof_results_carry_reason_code_without_raw_reply(tmp_path):
    module = _evaluation_module()
    raw, claim = "RAW_REPLY_MARKER_553 not json", "North had a higher rate of on-time services than South overall."
    shape = {"kind": "plan", "bindings": [], "plan": {
        "group_a": "North", "group_b": "South", "metric": "event_rate", "operator": "gt", "scope": "overall",
        "include": None, "exclude": None, "magnitude": None, "minimum_share": None}}
    case = {"id": "case-01", "category": "true_claim", "claim": claim, "table": TABLE, "metadata": META,
            "expected": {"verdict": "supported", "warning": "none", "gap_pp": "0"}}
    with serve(tmp_path, Stub(raw, shape)) as api:
        got = module.rowproof(case, api.client, live=True)
    assert got["trace"][0]["detail"]["reason_code"] == "no_json"
    stored = json.dumps(got)
    assert raw not in stored and "RAW_REPLY_MARKER_553" not in stored and claim not in stored
    assert module.summarise([{"id": "case-01", "category": "true_claim", "expected": case["expected"], "got": got, "ms": 1,
                              "score": module.score(case, got)}])["rejection_reasons"] == {"no_json": 1}


def test_a_provider_outage_is_not_counted_as_a_rejected_reply():
    module = _evaluation_module()
    case = {"id": "case-01", "category": "true_claim", "claim": "c", "table": "t", "metadata": {},
            "expected": {"verdict": "supported", "warning": "none", "gap_pp": "0"}}

    def handler(request):
        raise httpx.ReadTimeout("slow")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await module.ask(client, SimpleNamespace(base_url="https://example.invalid", api_key="x", call_timeout=5), "sys", case)

    got = asyncio.run(run())
    assert [t["status"] for t in got["trace"]] == ["timeout", "timeout"]
    summary = module.summarise([{**case, "got": got, "ms": 1, "score": module.score(case, got)}])
    assert "rejection_reasons" not in summary and summary["timeout_calls"] == 2


def test_every_rejection_names_a_fixed_code():
    source = Path(__file__).resolve().parents[2] / "apps" / "api" / "rowproof"
    calls = [(path.name, call) for path in source.rglob("*.py")
             for call in re.findall(r"raise Rejected\((.{0,30})", path.read_text(encoding="utf-8"))]
    assert calls and all(re.match(r'"[a-z_]+", \[', call) for _, call in calls), calls
