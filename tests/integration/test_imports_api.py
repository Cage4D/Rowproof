"""The file route end to end, with consent, ownership and provenance."""

import json
import subprocess
import sys
import zipfile
from io import BytesIO

import pytest
from app_helpers import META, Stub, code, serve

EASY = {"group": "A", "stratum": "B", "events": "C", "total": "D"}
FILE = b"Team,Week,Won,Games\nRed,One,90,100\nRed,Two,2,20\nBlue,One,19,20\nBlue,Two,15,100\n"
ABOUT = {"event_label": "wins", "total_label": "games", "group_label": "team", "stratum_label": "week", "source_note": "Invented for a test",
         "period": "Test", "higher_is_better": True, "rate_label": "win rate"}


def send(api, data=FILE, kind="application/octet-stream"):
    return api.client.post("/api/v1/imports", content=data, headers={"content-type": kind})


def confirm(api, import_id, **changes):
    return api.post(f"/imports/{import_id}/snapshot", {"header_row": 1, "columns": EASY, "metadata": ABOUT, "confirmed": True, **changes})


@pytest.fixture
def api(tmp_path):
    with serve(tmp_path) as client:
        yield client


def test_file_to_verified_bundle(api, tmp_path):
    opened = send(api)
    assert opened.status_code == 201, opened.text
    body = opened.json()
    assert body["view"]["preview"][1]["cells"][2] == {"cell": "C2", "text": "90", "kind": "integer"} and "15 minutes" in body["disclosure"]
    reply = confirm(api, body["import_id"])
    assert reply.status_code == 201, reply.text
    assert reply.json()["imported"]["cells"]["r01"]["events"] == "C4"
    assert code(confirm(api, body["import_id"])) == (404, "not_found")  # used once, then gone
    run = api.run(snapshot_id=reply.json()["snapshot_id"], claim="Red had a higher win rate than Blue overall.")
    assert run["state"] == "complete", run
    assert run["result"]["verdict"]["claim"]["status"] == "supported"
    fact = api.get(f"/runs/{run['run_id']}/facts/observed.a.events").json()
    assert {r["original_cells"] for r in fact["rows"]["included"]} == {"A2, B2, C2, D2", "A3, B3, C3, D3"}
    spec = {"kind": "path", "target": "equal", "position": {"numerator": "29", "denominator": "32"}}
    at = api.post(f"/runs/{run['run_id']}/scenarios", {"expected_revision": run["revision"], "scenario": spec}).json()
    tip = at["result"]["tipping_point"]
    assert (tip["text"], tip["exact"], tip["status"]) == ("90.625%", {"numerator": "29", "denominator": "32"}, "reverses")
    assert at["result"]["view"]["gap"]["display"] == "0.00 pp"
    bundle = api.get(f"/runs/{run['run_id']}/bundle", params={"scenario_id": at["scenario_id"]})
    with zipfile.ZipFile(BytesIO(bundle.content)) as z:
        z.extractall(tmp_path / "out")
    folder = next(p.parent for p in (tmp_path / "out").rglob("replay.py"))
    report = (folder / "report.md").read_text()
    assert body["file_sha256"] in report and "t = 29/32" in report and "not the smallest change" in report
    done = subprocess.run([sys.executable, "-I", "replay.py", "--verify"], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


def test_problems_name_cells_and_the_file_stays_open(api):
    import_id = send(api, FILE.replace(b"Two,2,20", b"Two,21,20")).json()["import_id"]
    reply = confirm(api, import_id)
    assert code(reply) == (422, "invalid_table") and reply.json()["error"]["details"][0]["cell"] == "C3"
    assert confirm(api, import_id, skip_rows=[3]).status_code == 422  # a missing pair is still a problem
    assert api.client.delete(f"/api/v1/imports/{import_id}").status_code == 204
    assert code(api.post(f"/imports/{import_id}/view", {})) == (404, "not_found")


def test_limits_types_consent_and_ownership(api):
    assert code(send(api, b"a" * (1024 * 1024 + 1))) == (413, "too_large")
    assert code(send(api, kind="text/plain")) == (422, "wrong_content_type")
    assert code(api.post("/runs", {"claim": "x" * 9000})) == (413, "too_large")  # the larger limit is for files only
    import_id = send(api).json()["import_id"]
    assert code(api.other_session().post(f"/imports/{import_id}/view", {})) == (404, "not_found")
    for missing in ({"confirmed": False}, {"columns": {**EASY, "total": "C"}}, {"header_row": 99}):
        assert confirm(api, import_id, **missing).status_code == 422
    assert api.post(f"/imports/{import_id}/suggest", {"header_row": 1}).status_code == 422
    quiet = api.post(f"/imports/{import_id}/suggest", {"header_row": 1, "send_headings_to_nexus": True}).json()
    assert (quiet["status"], quiet["reason"], quiet["trace"]) == ("degraded", "missing_key", None)
    for _ in range(3):
        send(api)
    assert code(api.post(f"/imports/{import_id}/view", {})) == (404, "not_found")  # the oldest of four makes way


def test_nexus_sees_headings_only_and_cannot_pick_a_bad_column(tmp_path):
    data = b"Squadra,Semana,Punti,Quota\nRossi,Uno,90,0.9\nRossi,Due,2,0.1\nBlu,Uno,19,0.95\nBlu,Due,15,0.15\n"
    mapping = {"kind": "mapping", "group": "A", "stratum": "B", "events": "C", "total": "D"}
    stub = Stub(mapping, {**mapping, "total": None})
    with serve(tmp_path, stub) as api:
        import_id = send(api, data).json()["import_id"]
        assert stub.requests == []
        got = api.post(f"/imports/{import_id}/suggest", {"header_row": 1, "send_headings_to_nexus": True}).json()
        assert got["status"] == "validated" and got["columns"] == {"group": "A", "stratum": "B", "events": "C", "total": None}
        assert len(stub.requests) == 2 and got["trace"]["stage"] == "mapping"  # a column of decimals was refused once
        sent = json.dumps(stub.requests)
        assert "Squadra" in sent and not any(x in sent for x in ("Rossi", "Uno", "0.95", "19"))
        assert api.post(f"/imports/{import_id}/view", {}).json()["suggestion"]["complete"] is False  # nothing was applied


def test_pasted_and_imported_tables_share_every_check(api):
    pasted = api.snapshot("group,stratum,events,total\nRed,One,90,100\nRed,Two,2,20\nBlue,One,19,20\nBlue,Two,15,100\n", **ABOUT)
    made = confirm(api, send(api).json()["import_id"]).json()
    assert pasted["imported"] is None and pasted["preview"] == made["preview"]
    assert META["event_label"] != ABOUT["event_label"]


def test_semantic_suggestion_cannot_reverse_denominator_or_disclose_rows(tmp_path):
    mapping = {"kind": "mapping", "group": "A", "stratum": "B", "events": "D", "total": "C"}
    stub = Stub(mapping)
    with serve(tmp_path, stub) as api:
        import_id = send(api).json()["import_id"]
        got = api.post(f"/imports/{import_id}/suggest", {"header_row": 1, "send_headings_to_nexus": True}).json()
        assert got["reason"] == "inconsistent_counts"
        assert got["columns"] == {"group": "A", "stratum": "B", "events": None, "total": None}
        assert len(stub.requests) == 1
        assert "Red" not in json.dumps(stub.requests)
        assert confirm(api, import_id).json()["preview"]


def test_parallel_count_columns_need_a_decision_even_when_either_ratio_is_possible(tmp_path):
    data = (b"Warehouse,Orders dispatched,Orders received,Zone,Orders damaged\n"
            b"East,90,80,Port,3\nEast,50,29,Rural,1\nWest,20,19,Port,2\nWest,20,18,Rural,3")
    proposal = {"kind": "mapping", "group": "A", "stratum": "D", "events": "E", "total": "B"}
    stub = Stub(proposal)
    with serve(tmp_path, stub) as api:
        upload = send(api, data).json()
        answer = api.post(f"/imports/{upload['import_id']}/suggest", {"header_row": 1, "send_headings_to_nexus": True}).json()
        assert answer["reason"] == "competing_counts"
        assert answer["columns"]["group"] == "A" and answer["columns"]["total"] is None
        assert len(stub.requests) == 1 and "Rural" not in json.dumps(stub.requests)
