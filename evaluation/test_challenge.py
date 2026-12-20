"""Check dispatch scoring and real transport limits with in-memory failures only."""

import copy
import json

import httpx
import pytest
from challenge import challenge, grade, match_citations, rescore, run
from rowproof.config import Settings


def sample():
    case = challenge()[0][0]
    want = case["expected"]
    return case, {"verdict": want["verdict"], "warning": want["warning"], "gap_pp": 38.57,
                  "citations": copy.deepcopy(want["citations"])}


def test_matching_citations_need_both_groups_correct_lines_and_totals():
    case, got = sample()
    assert grade(case, got)["all_right"]
    got["citations"].reverse()
    got["citations"][0]["lines"].reverse()
    assert grade(case, got)["all_right"]
    for k, v in (("group", "Someone else"), ("lines", [4, 4]), ("total", 141), ("events", 57), ("events", True)):
        bad = copy.deepcopy(got)
        bad["citations"][0][k] = v
        assert not grade(case, bad)["all_right"]
    assert not match_citations(got["citations"][:1], case["expected"]["citations"])


def test_signed_extreme_gap_cannot_round_to_zero():
    case = challenge()[0][9]
    want = case["expected"]
    for value in [0.0, -0.0000001]:
        assert not grade(case, {**want, "gap_pp": value})["all_right"]
    assert grade(case, {**want, "gap_pp": 0.0000001})["all_right"]


def test_failures_never_pass_as_abstentions():
    case = challenge()[0][-1]
    assert not grade(case, {"verdict": None})["all_right"]
    assert grade(case, {"verdict": "abstain", "warning": "none", "gap_pp": None, "citations": []})["all_right"]
    assert not grade(case, {"verdict": "abstain", "warning": "none", "gap_pp": 0, "citations": []})["all_right"]


def test_aggregate_quota_reserves_first_calls_and_counts_failed_attempts(tmp_path):
    messages = []

    def malformed(request):
        messages.append(json.loads(request.content))
        return httpx.Response(200, json={"model": "simulated", "usage": {"total_tokens": 11}, "choices": [{"message": {"content": "bad"}}]})

    path = tmp_path / "dry.json"
    data = run(Settings(api_key="simulated"), True, 90, path, mock=malformed)
    assert data["simulated"] and data["complete"]
    assert len(messages) == data["total_calls"] == 87
    assert data["attempts_sent"] == {"direct": 30, "structured": 30, "rowproof_auto": 27}
    assert data["summary"]["rowproof_auto"]["degraded_cases"] == 15
    for arm, summary in data["summary"].items():
        assert summary["failed_calls"] == summary["model_calls"] == data["attempts_sent"][arm]
        assert summary["tokens"] == 11 * summary["failed_calls"]
        assert summary["cases"] == 18
    assert data["summary"]["direct"]["no_answer"] == "18/18"
    assert all(t["model"] == "auto" and t["max_tokens"] == 1500 and t["temperature"] == 0 for t in messages)
    saved = json.loads(path.read_text())
    assert rescore(saved, challenge()[0])["summary"] == data["summary"]
    saved["outcomes"]["structured"].pop(1)
    with pytest.raises(ValueError, match="sequence"):
        rescore(saved, challenge()[0])
    with pytest.raises(FileExistsError):
        run(Settings(api_key="simulated"), True, 90, path, mock=malformed)
    assert len(messages) == 87


def test_auth_denial_opens_circuit_and_records_unavailable_results():
    attempts = []

    def denied(request):
        attempts.append(1)
        return httpx.Response(403, text="sensitive reason")

    data = run(Settings(api_key="simulated"), True, 90, mock=denied)
    assert data["auth_denied"] and data["total_calls"] == len(attempts) == 1
    assert "sensitive reason" not in json.dumps(data)
    assert all(arm["no_answer"] == "18/18" for arm in data["summary"].values())


def test_archived_comparison_has_full_coverage_and_reproduces_attempt_accounting():
    from pathlib import Path

    from challenge import LIVE_ARMS, sha

    root = Path(__file__).parent
    archive = root / "results" / "challenge-live.json"
    data = json.loads(archive.read_text())
    assert data["live"] and data["complete"] and not data["simulated"] and not data["auth_denied"]
    assert data["harness_sha256"] == sha(root / "challenge.py")
    cases = challenge()[0]
    expected = [case["id"] for case in cases]
    snapshot = copy.deepcopy(data)
    recomputed = rescore(snapshot, cases)
    assert recomputed["summary"] == data["summary"] and recomputed["coverage"] == data["coverage"]
    assert data["outcomes"] == snapshot["outcomes"]
    for arm in LIVE_ARMS:
        rows = data["outcomes"][arm]
        assert [row["id"] for row in rows] == expected
        attempts = [attempt for row in rows for attempt in row["got"].get("trace", [])]
        assert all(attempt["requested"] == data["requested"] == "auto" for attempt in attempts)
        assert all(len(row["got"].get("trace", [])) <= 2 for row in rows)
        assert len(attempts) == data["attempts_sent"][arm] <= data["max_per_arm"]
        totals = [record["usage"]["total_tokens"] for record in attempts]
        assert sum(totals) == data["summary"][arm]["tokens"]
        assert all(r["usage"]["completion_tokens"] <= data["max_tokens_per_call"] for r in attempts)
    assert sum(data["attempts_sent"].values()) == data["total_calls"] <= data["max_calls"] == 90
