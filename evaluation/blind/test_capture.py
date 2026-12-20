"""Guard the experiment using local sample inputs and intercepted calls only."""

from copy import deepcopy

import httpx
import pytest
from capture import HERE, capture
from rowproof.config import Settings
from score import cases, grade, load, rescore


def test_labels_and_independent_counts():
    questions = cases()
    assert len(questions) == 24
    assert sum("calculation" in q for q in questions) == 16


def test_spend_and_redaction(tmp_path):
    sent = []

    def intercept(request):
        sent.append(request.url)
        return httpx.Response(500)

    config = Settings(api_key="dummy-public-test-key", live_enabled=True, daily_call_limit=3)
    query = {"id": "fixture", "dataset": "airlines", "prompt": "America West had a lower delay rate than Alaska overall."}
    out = tmp_path / "capture.json"
    report = capture(config, [query] * 3, out, 3, httpx.MockTransport(intercept))
    assert len(sent) == report["sent"] == 3
    assert [r["calls"] for r in report["records"] if r["arm"] == "auto"] == [2, 1]
    assert all(r["provider"]["status"] == "degraded" for r in report["records"] if r["arm"] == "auto")
    assert "dummy-public-test-key" not in out.read_text() and "run_id" not in out.read_text()
    with pytest.raises(FileExistsError):
        capture(config, [query], out, 3, httpx.MockTransport(intercept))
    with pytest.raises(ValueError):
        capture(config, [query], out, 4, httpx.MockTransport(intercept))
    assert len(sent) == 3


def test_only_first_suggestion_can_earn_credit():
    case = cases()[0]
    plan = {k: v for k, v in case["expected"].items() if k != "verdict"}
    plan.update(dataset_id=case["dataset"], dimension="airline", stratify_by="airport")
    good = {"plan": plan, "state": "complete", "verdict": case["expected"]["verdict"],
            "gap": case["calculation"]["gap"], "row_ids": case["calculation"]["row_ids"]}
    assert grade(case, good)["first"]
    for edit in ({"gap": "0"}, {"row_ids": []}, {"plan": {**plan, "magnitude": None}}):
        assert grade(case, {**good, **edit})["wrong_automatic"]
    other = {**plan, "operator": "lt"}
    waiting = {"state": "awaiting_choice", "plan": None, "verdict": None, "issues": ["unbound_phrase"],
               "options": [other, plan], "selection": good}
    with pytest.raises(ValueError, match="first offer"):
        grade(case, waiting)
    assert grade(case, {**waiting, "selection": {**good, "plan": other}})["unhelpful_first"]
    assert grade(case, {**waiting, "options": [plan, other]})["after_first_option"]
    stop = next(q for q in cases() if "action" in q["expected"])
    assert not grade(stop, {"state": "failed"})["first"]
    assert grade(stop, {**waiting, "options": [plan, other]})["options_on_stop"]


def test_archived_accounting_and_completeness():
    path = HERE / "observations.json"
    if not path.exists():
        pytest.skip("Awaiting collection")
    report = load(path)
    assert rescore(report) == load(HERE / "summary.json")
    for name in ("sent", "records"):
        altered = deepcopy(report)
        if name == "sent":
            altered["sent"] += 1
        else:
            altered["records"].pop(0)
        with pytest.raises(ValueError):
            rescore(altered)


def test_singleton_filter_correction_does_not_move_comparison():
    from review_scores import normalize, review

    results = review()
    for name in ("observations", "regression"):
        assert results[name]["original"] == results[name]["corrected"]
    transfer = results["transfer-results"]
    assert transfer["edits"] == [["T02", "fixed", "first option"]]
    assert transfer["original"]["clear"]["after_first_option"] == 7
    assert transfer["corrected"]["clear"]["after_first_option"] == 8
    raw = load(HERE / "transfer-results.json")
    raw["records"][1]["selection"]["plan"]["filters"][0]["values"].append("Returning")
    with pytest.raises(ValueError, match="first offer"):
        normalize(raw)
    raw["records"][1]["options"][0] = deepcopy(raw["records"][1]["selection"]["plan"])
    assert not normalize(raw)[1]


def test_batches_match_frozen_application():
    report = load(HERE / "observations.json")
    assert report["commit"] == "b05d48c069021358872f400c09b2e700e0ccde9b"
    assert sum(batch["sent"] for batch in report["batches"]) == report["sent"] == 24
    assert sum(batch["limit"] for batch in report["batches"]) == report["limit"] <= 48
    assert [b["first"] for b in report["batches"]] == ["R01", "R11"]
    for batch in report["batches"]:
        assert sum(r["calls"] for r in report["records"] if batch["first"] <= r["id"] <= batch["last"]) == batch["sent"]
    assert rescore(report)["paired"] == 24


def test_published_plans_match_independent_rows_and_numbers(tmp_path):
    from uuid import uuid4

    from capture import ROOT, TestClient, create_app, get_result, record
    from publish import OUTPUT, build
    from score import correct

    published = build()
    assert load(OUTPUT) == published
    app = create_app(Settings(live_enabled=False, state_dir=tmp_path, data_dir=ROOT / "data"))
    with TestClient(app, base_url="https://localhost") as client:
        for item, case in zip(published["cases"], cases(), strict=True):
            assert item["id"] == case["id"]
            if item["verdict"] == "withhold":
                assert not item["plan"] and "action" in case["expected"]
                continue
            answer = get_result(client, "/runs", {"mode": "structured", "client_request_id": str(uuid4()),
                                "dataset_id": case["dataset"], "plan": item["plan"], "interpret_with_nexus": False})
            assert not answer["trace"]
            assert correct(case, record(answer)), item["id"]


def test_offline_audit_exposes_misses_by_table():
    from audit import audit

    result = audit()["recorded"]
    tables = result["by_table_clear_requests"]
    assert all(group["n"] == 4 for group in tables.values()) and len(tables) == 4
    for arm in ("fixed", "auto"):
        correct = sum(group[arm] for group in tables.values())
        assert correct == result[arm]["clear"]["after_first_option"]
        assert len(result["missed_clear_requests"][arm]) == 16 - correct
        assert result["first_response_p95_ms"][arm] >= result[arm]["median_ms"]


def test_revised_reader_single_attempt_no_retry(tmp_path):
    from revised import repeat

    sent = []

    def fail(request):
        sent.append(request.url)
        return httpx.Response(500)

    config = Settings(api_key="dummy-public-test-key", live_enabled=True, daily_call_limit=24)
    out = tmp_path / "once.json"
    report = repeat(config, out, httpx.MockTransport(fail))
    assert len(sent) == report["sent"] == 24
    assert all(r["calls"] == (r["arm"] == "auto") for r in report["records"])
    assert rescore(report)["auto"]["fallbacks"] == 24
    assert report["blocked"] == 0
