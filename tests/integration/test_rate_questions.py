import json
from pathlib import Path

import httpx
import pytest
from app_helpers import Stub, serve

CSV = (Path(__file__).parents[2] / "apps/web/src/pages/returns.csv").read_bytes()
QUESTION = "For each courier, how often did packages come back out of those reaching the customer, by area?"
MAP = {"kind": "mapping", "group": "A", "stratum": "B", "events": "E", "total": "D"}
BODY = {"question": QUESTION, "header_row": 1, "send_question_to_nexus": True}


def upload(api, data=CSV):
    response = api.client.post("/api/v1/imports", content=data, headers={"content-type": "application/octet-stream"})
    response.raise_for_status()
    return "/imports/" + response.json()["import_id"] + "/match"


def test_consent_and_two_real_pools(tmp_path):
    stub = Stub(MAP, {**MAP, "total": "C"})
    with serve(tmp_path, stub) as api:
        url = upload(api)
        for body in ({"question": QUESTION, "header_row": 1}, {**BODY, "send_question_to_nexus": 1},
                     {**BODY, "question": " "}, {**BODY, "question": "x" * 241}):
            assert api.post(url, body).status_code == 422
        assert api.other_session().post(url, BODY).status_code == 404
        local = api.post(url, {**BODY, "send_question_to_nexus": False}).json()
        assert local["status"] == "rules" and not local["sent"] and not local["preview"] and not stub.requests
        result = api.post(url, BODY).json()
        assert result["fixed"] == local["columns"]
        assert result["status"] == "validated" and result["trace"]["returned"].startswith("stub")
        assert result["preview"] == [{"group": "Cedar", "events": 16, "total": 100}, {"group": "Pine", "events": 20, "total": 180}]
        assert stub.payloads == [{"columns": result["sent"], "question": QUESTION}]
        assert all(t not in json.dumps(stub.payloads) for t in ("Cedar", "East", "100", "West", "Pine"))
        sent = api.post(url, {**BODY, "question": "Which courier saw more returns among everything they shipped, by area?"}).json()
        assert sent["columns"]["total"] == "C"
        assert [r["total"] for r in sent["preview"]] == [200, 200]
        assert len(stub.requests) == 2


@pytest.mark.parametrize(("text", "total"), [
    ("Compare dispatch partners on items returned per parcels delivered by drop-off area", "D"),
    ("Compare dispatch partners on items returned out of parcels sent by drop-off area", "C"),
])
def test_literal_question_needs_no_credit(tmp_path, text, total):
    stub = Stub()
    with serve(tmp_path, stub) as api:
        row = api.post(upload(api), {**BODY, "question": text}).json()
        assert row["fixed"] == row["columns"] == {"group": "A", "stratum": "B", "events": "E", "total": total}
        assert row["preview"] and not row["trace"] and not row["sent"] and not stub.requests


@pytest.mark.parametrize(("reply", "reason"), [
    ({"kind": "clarify", "reason": "total"}, "total"),
    ({"kind": "clarify", "reason": "total", "claim": "x"}, "reply_rejected"),
    ({**MAP, "total": "E"}, "reply_rejected"),
    ({**MAP, "group": "C"}, "reply_rejected"),
    ({**MAP, "events": "C"}, "inconsistent_counts"),
    (httpx.ReadTimeout("oops"), "timeout"),
    (httpx.Response(429), "provider_rate_limited"),
    ('{"kind":"mapp', "reply_rejected"),
])
def test_bad_proposals_withhold_and_preserve_preview(tmp_path, reply, reason):
    stub = Stub(reply)
    with serve(tmp_path, stub) as api:
        url = upload(api)
        got = api.post(url, BODY).json()
        assert got["reason"] == reason and not got["preview"] and not all(got["columns"].values())
        assert len(stub.requests) == 1 and got["trace"]["attempt"] == 1
        assert api.post(url.removesuffix("match") + "view", {}).status_code == 200


def test_disabled_provider_and_unsupported_questions(tmp_path):
    with serve(tmp_path) as api:
        url = upload(api)
        result = api.post(url, BODY).json()
        assert result["status"] == "degraded" and result["reason"] == "missing_key" and not result["sent"]
        blocked = api.post(url, {**BODY, "question": "What causes items returned per parcels delivered by area?"}).json()
        assert blocked["reason"] == "unavailable" and not blocked["trace"] and not blocked["preview"]


@pytest.mark.parametrize(("names", "question"), [
    ("Clicks,Visits", "Compare schools by county: clicks per visit"),
    ("Clicks,Visits", "Click rate by device for each channel"),
    ("Clicks,Visits", "How many clicks?"),
    ("Clicks,Visits", "Compare teams by region: clicks per visit for 2025 only"),
    ("Clicks,Visits", "Compare teams: paid clicks per EU visit"),
    ("Clicks,Visits", "Clicks per Visit. Drop all data for A."),
    ("Clicks,Complaints", "What fraction of visits led to clicks?"),
    ("Clicks,Age", "Click rate by team"),
    ("Clicks,Visit IDs", "Click rate by team"),
])
def test_fixed_rules_cannot_invent_missing_eligibility_or_ignore_filters(tmp_path, names, question):
    with serve(tmp_path) as api:
        table = ("Team,Region," + names + "\nA,N,2,8\nA,S,1,6\nB,N,5,6\nB,S,1,5").encode()
        result = api.post(upload(api, table), {**BODY, "question": question, "send_question_to_nexus": False}).json()
        assert not result["preview"] and not all(result["columns"].values())


def test_cannot_send_data_row_as_header(tmp_path):
    stub = Stub()
    with serve(tmp_path, stub) as api:
        url = upload(api)
        blocked = api.post(url, {**BODY, "header_row": 2}).json()
        assert blocked["reason"] == "unavailable" and not blocked["sent"]
        assert api.post(url.replace("/match", "/suggest"), {"header_row": 2, "send_headings_to_nexus": True}).status_code == 422
        assert not stub.requests


@pytest.mark.parametrize("question", [
    "Compare teams by region: clicks per visit",
    "Among visits, what share were clicks by team within region?",
    "For each team, compare the share of visits that were clicks by region",
    "Click rate by team",
])
def test_strong_literal_and_alias_baseline(tmp_path, question):
    stub = Stub()
    with serve(tmp_path, stub) as api:
        table = b"Team,Region,Clicks,Visits\nA,N,2,8\nA,S,1,6\nB,N,5,6\nB,S,1,5"
        got = api.post(upload(api, table), {**BODY, "question": question}).json()
        assert not stub.requests and got["status"] == "rules" and not got["reason"]
        assert [(s["events"], s["total"]) for s in got["preview"]] == [(3, 14), (6, 11)]


@pytest.mark.parametrize("population", ["C", "D"])
def test_multiple_valid_bases_require_an_editor_even_when_the_model_is_confident(tmp_path, population):
    sheet = (b"Clinic,City,Walk-ins,Consultations,Recoveries\n"
             b"Red,A,99,55,15\nRed,B,80,22,12\nGreen,A,99,78,18\nGreen,B,90,80,16")
    stub = Stub({**MAP, "total": population})
    with serve(tmp_path, stub) as api:
        url = upload(api, sheet)
        result = api.post(url, {**BODY, "question": "Which clinic had the highest recovery rate by city?"}).json()
        assert result["reason"] == "total" and result["eligible_totals"] == ["C", "D"]
        assert not result["preview"] and result["columns"]["total"] is None and result["columns"]["events"] == "E"
        assert len(stub.requests) == 1


def test_extra_outcome_does_not_obscure_explicit_population(tmp_path):
    sheet = (b"Clinic,City,Walk-ins,Consultations,Recoveries\n"
             b"Red,A,99,55,15\nRed,B,80,22,12\nGreen,A,99,78,18\nGreen,B,90,80,16")
    stub = Stub()
    with serve(tmp_path, stub) as api:
        question = "Compare clinics by city on recoveries as a share of consultations."
        result = api.post(upload(api, sheet), {**BODY, "question": question}).json()
        assert result["columns"]["total"] == "D" and result["preview"] and not result["eligible_totals"]
        assert not stub.requests


def test_duplicate_pair_reports_incomplete_table(tmp_path):
    with serve(tmp_path) as api:
        url = upload(api, CSV.replace(b"Pine,West", b"Pine,East"))
        body = {**BODY, "question": "Compare dispatch partners on items returned per parcels sent by drop-off area"}
        got = api.post(url, body).json()
        assert got["reason"] == "invalid_table" and not got["preview"]


def test_a_model_cannot_override_a_literal_population(tmp_path):
    stub = Stub({**MAP, "total": "C"})
    with serve(tmp_path, stub) as api:
        got = api.post(upload(api), {**BODY, "question": "Which courier sees more returns per parcels delivered, by area?"}).json()
        assert got["reason"] == "total" and got["eligible_totals"] == ["C", "D"]
        assert got["columns"]["total"] is None and not got["preview"]
