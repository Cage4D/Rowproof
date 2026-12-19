import io
import json
import sqlite3
import subprocess
import sys
import time
import uuid
import zipfile
from fractions import Fraction

import pytest
from app_helpers import BASE, HEADLINE, META, MIX, TABLE, code, serve
from helpers import airline_plan, custom_plan
from rowproof.main import create_app
from starlette.testclient import TestClient


@pytest.fixture
def api(tmp_path):
    with serve(tmp_path) as client:
        yield client


def display(run, fact):
    return run["result"]["facts"][fact]["display"]


def test_datasets_and_health(api):
    body = api.get("/datasets").json()
    assert {d["id"] for d in body["datasets"]} == {"airlines", "admissions", "carriers", "campaign"} and body["live_available"] is False
    health = api.get("/healthz").json()
    assert health["status"] == "ok" and health["live"] == "unavailable" and "key" not in json.dumps(health).lower()


def test_g01_headline_without_a_key(api):
    run = api.run(claim=HEADLINE)
    assert run["state"] == "complete" and run["provider"] == {"status": "degraded", "reason": "missing_key"} and run["trace"] == []
    assert (display(run, "observed.a.rate"), display(run, "observed.b.rate")) == ("10.89%", "13.27%")
    verdict = run["result"]["verdict"]
    assert verdict["headline"] == "Supported overall." and verdict["qualification"] == "Alaska had the lower delay rate at all five airports."
    assert all(HEADLINE[b["start"] : b["end"]] == b["text"] for b in run["bindings"]) and run["bindings"]


def test_the_opening_example_of_the_product_brief(api):
    run = api.run(claim="America West had fewer delays per flight overall.")
    assert run["state"] == "complete" and run["plan"]["metric"] == "delay_rate" and run["result"]["verdict"]["claim"]["status"] == "supported"
    child = api.challenge(run, objection="Can you make it win if both airlines fly the same mix of airports?")
    assert child["result"]["verdict"]["claim"]["possibility"] == "impossible"


def test_g05_ambiguous_wording_asks_before_calculating(api):
    run = api.run(claim="America West had fewer delays")
    assert run["state"] == "awaiting_choice" and run["result"] is None and run["plan"] is None
    assert {c["unit"] for c in run["choices"]} == {"percent", "count"}
    pick = next(c for c in run["choices"] if c["unit"] == "count")
    assert api.post(f"/runs/{run['run_id']}/resolve", {"choice_id": pick["id"]}).status_code == 202
    done = api.settle(run["run_id"])
    assert done["state"] == "complete" and done["result"]["verdict"]["claim"]["status"] == "contradicted"
    assert code(api.post(f"/runs/{run['run_id']}/resolve", {"choice_id": pick["id"]})) == (409, "not_awaiting_choice")


def test_resolve_accepts_only_an_offered_choice(api):
    run = api.run(claim="America West had fewer delays")
    assert code(api.post(f"/runs/{run['run_id']}/resolve", {"choice_id": "choice_99"})) == (422, "unknown_choice")


def test_event_order_and_resume(api):
    run = api.run(plan=airline_plan().canonical())
    events = api.events(run["run_id"])
    names = [e["event"] for e in events]
    assert names[:3] == ["run.accepted", "plan.ready", "baseline.ready"] and names[-2:] == ["narrative.ready", "run.finished"]
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    resumed = api.events(run["run_id"], headers={"last-event-id": "4"})
    assert resumed == events[4:]
    assert run["last_seq"] == len(events)


def test_challenge_floor_and_lineage(api):
    first = api.run(dataset_id="admissions", claim="Was the overall admission rate higher for men?")
    five = api.challenge(first, objection="Could men still lead if every department got at least 5%?")
    assert five["parent_id"] == first["run_id"] and five["revision"] == 2
    assert five["result"]["verdict"]["claim"]["possibility"] == "possible"
    weights = {w["key"]: w["weight"]["display"] for w in five["result"]["bounds"]["upper"]["weights"]}
    assert weights["E"] == "75.00%" and weights["A"] == "5.00%"
    ten = api.challenge(five, objection="Now make it ten percent.")
    assert ten["result"]["verdict"]["claim"]["possibility"] == "impossible" and ten["result"]["verdict"]["claim"]["witness"] is None
    assert five["plan"]["scope"] == ten["plan"]["scope"] and ten["plan"]["minimum_share"] == {"numerator": "1", "denominator": "10"}
    alone = api.challenge(first, objection="Now make it ten percent.")  # without a floor to change, it asks
    assert alone["state"] == "awaiting_choice" and "floor_without_mix" in [i["code"] for i in alone["issues"]]
    assert alone["choices"][0]["changes"]


def test_preset_change_matches_the_typed_one(api):
    base = api.run(plan=airline_plan().canonical())
    typed, preset = api.challenge(base, objection=MIX), api.challenge(base, change={"scope": "exists_shared"})
    assert typed["digests"] == preset["digests"] and preset["provider"]["status"] == "not_used"
    assert typed["result"]["bounds"]["lower"]["gap"]["display"] == "+2.75 pp"


def test_challenge_guards(api):
    run = api.run(plan=airline_plan(magnitude={"kind": "relative_percent", "value": "20"}).canonical())
    path = f"/runs/{run['run_id']}/challenge"
    ids = lambda: str(uuid.uuid4())  # noqa: E731
    stale = api.post(path, {"expected_revision": 9, "change": {"scope": "exists_shared"}, "client_request_id": ids()})
    assert code(stale) == (409, "stale_revision")
    dropped = api.post(path, {"expected_revision": 1, "change": {"scope": "exists_shared"}, "client_request_id": ids()})
    assert code(dropped) == (422, "magnitude_would_be_dropped")
    mixed = api.post(path, {"expected_revision": 1, "change": {"scope": "exists_shared", "omit_stratum": "PHX"}, "client_request_id": ids()})
    assert code(mixed) == (422, "invalid_request")


def test_g03_scenarios_and_reset(api):
    run = api.run(plan=airline_plan().canonical())
    ask = lambda **s: api.post(f"/runs/{run['run_id']}/scenarios", {"expected_revision": 1, "scenario": s})  # noqa: E731
    out = ask(kind="omission", omit_stratum="PHX").json()
    assert out["result"]["facts"]["observed.a.events"]["display"] == "372" and out["result"]["view"]["gap"]["approx"] > 0
    assert ask(kind="observed").json()["digests"] == run["digests"] and out["digests"] != run["digests"]
    pooled = ask(kind="pooled").json()["result"]["view"]
    assert pooled["a"]["display"] == "14.48%" and pooled["weights"][1]["a_weight"] == pooled["weights"][1]["b_weight"]
    best = ask(kind="endpoint", endpoint="lower", minimum_share={"numerator": "1", "denominator": "20"}).json()
    assert best["result"]["view"]["gap"]["display"] == "+3.71 pp"
    assert code(ask(kind="floor", minimum_share={"numerator": "1", "denominator": "4"})) == (422, "infeasible_floor")
    assert code(ask(kind="omission", omit_stratum="JFK; DROP TABLE snapshot")) == (422, "unknown_category")  # G23
    assert code(ask(kind="path", t="0.31")) == (422, "invalid_request")
    detail = api.get(f"/runs/{run['run_id']}/facts/observed.a.rate", params={"scenario_id": out["scenario_id"]}).json()
    reasons = {r["row_id"]: r["reason"] for r in detail["rows"]["excluded"]}
    assert "AW-PHX" in reasons and "left out" in reasons["AW-PHX"]


def test_shared_scenarios_need_a_rate(api):
    run = api.run(plan=airline_plan(metric="delayed_count").canonical())
    reply = api.post(f"/runs/{run['run_id']}/scenarios", {"expected_revision": 1, "scenario": {"kind": "pooled"}})
    assert code(reply) == (422, "counts_not_weighted")


def test_g24_evidence_for_any_number(api):
    run = api.run(plan=airline_plan().canonical())
    get = lambda f, **p: api.get(f"/runs/{run['run_id']}/facts/{f}", params=p)  # noqa: E731
    gap = get("observed.gap").json()
    assert [i["id"] for i in gap["inputs"]] == ["observed.a.rate", "observed.b.rate"] and len(gap["rows"]["included"]) == 10
    tally = get("by_airport.opposite").json()
    assert tally["fact"]["display"] == "5" and len(tally["inputs"]) == 5 and len(tally["tree"]["inputs"]) == 5
    assert gap["queries"][0]["query_id"] == "baseline_v1" and "?" in gap["queries"][0]["sql"] and gap["queries"][0]["parameters"]
    one = get("by_airport.PHX.a.rate").json()
    assert [r["row_id"] for r in one["rows"]["included"]] == ["AW-PHX"] and one["rows"]["excluded"][0]["reason"]
    sheet = get("by_airport.PHX.a.rate", format="csv")
    assert sheet.text.splitlines()[1] == "AW-PHX,America West,PHX,4840,415" and "attachment" in sheet.headers["content-disposition"]
    assert code(get("observed.z")) == (404, "not_found")
    # Every number on screen must open.
    cells = []

    def walk(node):
        if isinstance(node, dict):
            if set(node) == {"fact_id", "display", "approx"}:
                cells.append(node["fact_id"])
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk({k: v for k, v in run["result"].items() if k != "facts"})
    assert len(cells) > 60 and set(cells) <= set(run["result"]["facts"])
    for c in run["result"]["checks"]:
        assert set(c["fact_ids"]) <= set(run["result"]["facts"])


def test_g32_edit_repair_recheck_and_staleness(api):
    first = api.run(claim=HEADLINE)
    edited = api.run(claim="America West had a lower delay rate than Alaska at every airport.", parent_run_id=first["run_id"])
    assert edited["result"]["verdict"]["claim"]["status"] == "contradicted"
    assert api.get(f"/runs/{first['run_id']}").json()["superseded_by"] == edited["run_id"]
    old = {"expected_revision": first["revision"]}
    assert code(api.post(f"/runs/{first['run_id']}/repairs", old)) == (409, "superseded")
    path, body = f"/runs/{edited['run_id']}", {"expected_revision": edited["revision"]}
    offered = api.post(f"{path}/repairs", body).json()
    narrow = next(c for c in offered["candidates"] if c["scope_change"])
    assert [f["field"] for f in narrow["changed_fields"]] == ["scope"] and narrow["changed_fields"][0]["from"] == "every_stratum"
    done = api.post(f"{path}/recheck", {**body, "candidate_id": narrow["id"]}).json()
    assert done["checked"] and done["text"] == (
        "America West had a lower delay rate overall in this sample. Alaska had the lower rate at each of the five airports.")
    assert code(api.post(f"{path}/recheck", {**body, "candidate_id": "cand_made_up"})) == (409, "stale_candidate")
    files = bundle_files(api, edited["run_id"])
    assert len(json.loads(files["clauses.json"])["clauses"]) == 2
    api.run(claim=HEADLINE, parent_run_id=edited["run_id"])  # editing again withdraws the checked copy
    assert json.loads(bundle_files(api, edited["run_id"])["clauses.json"])["clauses"] == []


def bundle_files(api, run_id, **params):
    reply = api.get(f"/runs/{run_id}/bundle", params=params)
    assert reply.status_code == 200 and reply.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(reply.content))
    return {n.split("/")[-1]: archive.read(n) for n in archive.namelist()}


def test_g38_full_structured_path_to_an_offline_replay(api, tmp_path):
    saved = api.snapshot()
    plan = custom_plan("North", "South", scope="every_stratum").canonical()
    run = api.run(snapshot_id=saved["snapshot_id"], plan=plan)
    mix = api.challenge(run, change={"scope": "exists_shared", "minimum_share": {"numerator": "1", "denominator": "4"}})
    assert mix["result"]["verdict"]["claim"]["possibility"] == "impossible"
    body = {"expected_revision": run["revision"]}
    fix = api.post(f"/runs/{run['run_id']}/repairs", body).json()["candidates"][0]
    assert api.post(f"/runs/{run['run_id']}/recheck", {**body, "candidate_id": fix["id"]}).json()["checked"]
    replayed = api.post(f"/runs/{run['run_id']}/replay").json()
    assert replayed["matched"] and replayed["independent"]["matched"] and replayed["original_digest"] == replayed["replay_digest"]
    scenario = api.post(f"/runs/{run['run_id']}/scenarios", {**body, "scenario": {"kind": "omission", "omit_stratum": "Peak"}}).json()
    folder = tmp_path / "bundle"
    folder.mkdir()
    for name, content in bundle_files(api, run["run_id"], scenario_id=scenario["scenario_id"]).items():
        (folder / name).write_bytes(content)
    done = subprocess.run([sys.executable, "-I", "replay.py", "--verify"], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout
    report = (folder / "report.md").read_text()
    assert "not verified its source" in report and "Synthetic timetable" in report


def test_g34_changed_table_keeps_old_evidence_read_only(api):
    plan = custom_plan("North", "South").canonical()
    first = api.snapshot()
    run = api.run(snapshot_id=first["snapshot_id"], plan=plan)
    second = api.snapshot(TABLE.replace("South,Offpeak,10", "South,Offpeak,8"))
    assert first["dataset"]["data_sha256"] != second["dataset"]["data_sha256"]
    again = api.run(snapshot_id=second["snapshot_id"], plan=plan)
    assert again["digests"] != run["digests"]
    assert api.get(f"/runs/{run['run_id']}").json()["result"] == run["result"]
    body = {"expected_revision": 1, "scenario": {"kind": "pooled"}}
    assert code(api.post(f"/runs/{run['run_id']}/scenarios", body)) == (409, "snapshot_changed")
    stale = api.post("/runs", {"snapshot_id": first["snapshot_id"], "plan": plan, "client_request_id": str(uuid.uuid4())})
    assert code(stale) == (409, "snapshot_changed")
    assert api.snapshot()["dataset"]["data_sha256"] == first["dataset"]["data_sha256"]


def test_g35_preview_and_deletion(api):
    bad = api.post("/snapshots", {"table": TABLE + "North,Peak,9,3\n", "metadata": META, "validate_only": True})
    assert code(bad) == (422, "invalid_table") and bad.json()["error"]["details"][0]["line"] == 6
    preview = api.post("/snapshots", {"table": TABLE, "metadata": META, "validate_only": True})
    assert preview.status_code == 200 and preview.json()["snapshot_id"] is None and len(preview.json()["preview"]) == 4
    saved = api.snapshot()
    run = api.run(snapshot_id=saved["snapshot_id"], plan=custom_plan("North", "South").canonical())
    assert api.client.delete(f"/api/v1/snapshots/{saved['snapshot_id']}").status_code == 204
    assert code(api.get(f"/runs/{run['run_id']}")) == (404, "not_found")
    store = api.coordinator.store
    for table in ("snapshots", "runs", "events", "scenarios", "traces", "repairs"):
        assert store._rows(f"SELECT * FROM {table}") == []
    assert not any(a.dataset.id == "custom" for a in api.coordinator._cache.values())


def test_g19_another_session_sees_nothing(api):
    saved = api.snapshot()
    run = api.run(snapshot_id=saved["snapshot_id"], plan=custom_plan("North", "South").canonical())
    other = api.other_session()
    path = f"/runs/{run['run_id']}"
    rev = {"expected_revision": 1}
    attempts = [
        other.get(path), other.get(f"{path}/events"), other.get(f"{path}/facts/observed.gap"), other.get(f"{path}/bundle"),
        other.post(f"{path}/replay"), other.post(f"{path}/cancel"), other.post(f"{path}/repairs", rev),
        other.post(f"{path}/recheck", {**rev, "candidate_id": "x"}), other.post(f"{path}/resolve", {"choice_id": "choice_1"}),
        other.post(f"{path}/scenarios", {**rev, "scenario": {"kind": "pooled"}}),
        other.post(f"{path}/challenge", {**rev, "change": {"scope": "every_stratum"}, "client_request_id": str(uuid.uuid4())}),
        other.client.delete(f"/api/v1/snapshots/{saved['snapshot_id']}"),
        other.post("/runs", {"snapshot_id": saved["snapshot_id"], "claim": "x", "client_request_id": str(uuid.uuid4())}),
        other.post("/runs", {"dataset_id": "airlines", "claim": HEADLINE, "parent_run_id": run["run_id"], "client_request_id": str(uuid.uuid4())}),
    ]
    assert {code(a) for a in attempts} == {(404, "not_found")}
    assert api.get(path).status_code == 200


def test_duplicate_request_returns_the_same_run(api):
    same = str(uuid.uuid4())
    assert api.start(claim=HEADLINE, client_request_id=same) == api.start(claim=HEADLINE, client_request_id=same)


@pytest.mark.parametrize(
    "body",
    [
        {"claim": HEADLINE, "plan": airline_plan().canonical()},
        {},
        {"claim": "x" * 501},
        {"claim": "   "},
        {"claim": HEADLINE, "sql": "SELECT 1"},
        {"claim": HEADLINE, "snapshot_id": "snap_x"},
        {"plan": {**airline_plan().canonical(), "filters": [{"column": "airport", "op": "eq", "values": ["1=1"]}]}},
    ],
)
def test_bad_requests_are_refused_without_echoing_input(api, body):
    reply = api.post("/runs", {"dataset_id": "airlines", "client_request_id": str(uuid.uuid4()), **body})
    assert reply.status_code == 422 and HEADLINE not in reply.text and "Traceback" not in reply.text


def test_transport_rules(api):
    assert code(api.client.post("/api/v1/runs", content=b"{", headers={"content-type": "application/json"})) == (400, "malformed")
    big = api.client.post("/api/v1/snapshots", content=b" " * 9000, headers={"content-type": "application/json"})
    assert code(big) == (413, "too_large")
    body = {"dataset_id": "airlines", "claim": HEADLINE, "client_request_id": str(uuid.uuid4())}
    for headers in ({"origin": "https://evil.example"}, {"origin": "null"}, {"sec-fetch-site": "cross-site"},
                    {"origin": BASE.replace("https", "http")}, {"origin": BASE, "sec-fetch-site": "cross-site"}):
        assert code(api.post("/runs", body, headers=headers)) == (403, "cross_origin")
    ok = api.post("/runs", body, headers={"origin": BASE})
    cookie = ok.headers["set-cookie"].lower()
    assert ok.status_code == 202 and all(x in cookie for x in ("httponly", "secure", "samesite=strict"))
    assert ok.headers["content-security-policy"].startswith("default-src 'self'") and ok.headers["cache-control"] == "no-store"
    assert code(api.get("/nope")) == (404, "not_found")


def test_expired_runs_return_410_only_to_their_owner(api):
    run = api.run(plan=airline_plan().canonical())
    api.coordinator.store._db.execute("UPDATE runs SET expires_at = ?", (time.time() - 1,))
    assert code(api.get(f"/runs/{run['run_id']}")) == (410, "expired")
    assert code(api.other_session().get(f"/runs/{run['run_id']}")) == (404, "not_found")
    assert api.coordinator.store._rows("SELECT * FROM events") == []


def test_restart_marks_unfinished_runs_interrupted(tmp_path):
    with serve(tmp_path) as api:
        run = api.run(claim="America West had fewer delays")
        cookies = dict(api.client.cookies)
    with serve(tmp_path) as api:
        api.client.cookies.update(cookies)
        after = api.get(f"/runs/{run['run_id']}").json()
        assert (after["state"], after["reason"]) == ("failed", "interrupted")
        assert api.events(run["run_id"])[-1]["event"] == "run.finished"


def test_raw_text_is_never_stored_or_logged(tmp_path, caplog):
    caplog.set_level("DEBUG")
    secret = "America West had fewer delays zanzibar"
    with serve(tmp_path) as api:
        api.run(claim=secret)
        api.snapshot(source_note="quetzalcoatl note")
        api.post("/snapshots", {"table": "group,stratum\nxylophone", "metadata": META})
        dump = "\n".join(api.coordinator.store._db.iterdump())
        assert "zanzibar" not in json.dumps(api.coordinator.store._rows("SELECT type, payload_json FROM events"))
        assert "America West had fewer delays" not in dump and "zanzibar" not in dump
        shown = api.run(claim="America West had a lower delay rate than Alaska qwertyuiop 99887766")
        assert "qwertyuiop" in json.dumps(shown["issues"]) and shown["choices"]  # the caller still sees why
        dump = "\n".join(api.coordinator.store._db.iterdump())
        assert "qwertyuiop" not in dump and "99887766" not in dump
    logs = caplog.text
    assert "zanzibar" not in logs and "quetzalcoatl" not in logs and "xylophone" not in logs
    assert sqlite3.connect(tmp_path / "state" / "rowproof.sqlite3").execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 2


def test_failed_check_leaves_a_partial_result(api, monkeypatch):
    from rowproof.engine import checks

    monkeypatch.setattr(checks, "common_mix_bounds", lambda *_: 1 / 0)
    run = api.run(plan=airline_plan().canonical())
    assert run["state"] == "partial" and run["reason"] == "checks_failed" and display(run, "observed.a.rate") == "10.89%"
    assert "check.failed" in [e["event"] for e in api.events(run["run_id"])]


def test_a_failed_check_stays_with_its_own_run(api, monkeypatch):
    from rowproof.engine import checks

    plan = airline_plan().canonical()
    healthy = api.run(plan=plan)
    with monkeypatch.context() as broken:
        broken.setattr(checks, "common_mix_bounds", lambda *_: 1 / 0)
        api.coordinator._cache.clear()
        hurt = api.run(plan=plan)
    assert hurt["state"] == "partial"
    assert api.get(f"/runs/{healthy['run_id']}").json()["result"] == healthy["result"]
    assert api.get(f"/runs/{hurt['run_id']}").json()["result"]["verdict"]["coverage"]["status"] == "partial"
    assert api.run(plan=plan)["state"] == "complete"


@pytest.mark.parametrize("operator", ["lt", "gt"])
def test_every_airport_claim_on_one_airport_has_evidence(api, operator):
    only = [{"column": "airport", "op": "eq", "values": ["PHX"], "exclusion": None}]
    run = api.run(plan={**airline_plan(scope="every_stratum", operator=operator).canonical(), "filters": only})
    ids = run["result"]["verdict"]["claim"]["fact_ids"]
    assert ids and all(api.get(f"/runs/{run['run_id']}/facts/{i}").status_code == 200 for i in ids)


def test_resolve_waits_for_the_active_investigation(api):
    waiting = api.run(claim="America West had fewer delays")
    other = api.run(plan=airline_plan().canonical())
    db = api.coordinator.store._db
    db.execute("UPDATE runs SET state = 'computing' WHERE id = ?", (other["run_id"],))
    path = f"/runs/{waiting['run_id']}/resolve"
    assert code(api.post(path, {"choice_id": "choice_1"})) == (429, "investigation_active")
    db.execute("UPDATE runs SET state = 'complete' WHERE id = ?", (other["run_id"],))
    assert api.post(path, {"choice_id": "choice_1"}).status_code == 202


def test_an_edit_stays_on_its_dataset(api):
    first = api.run(claim=HEADLINE)
    body = {"dataset_id": "admissions", "claim": "Was the overall admission rate higher for men?", "parent_run_id": first["run_id"],
            "client_request_id": str(uuid.uuid4())}
    assert code(api.post("/runs", body)) == (422, "parent_mismatch")
    assert api.get(f"/runs/{first['run_id']}").json()["superseded_by"] is None


def test_report_separates_checked_wording_from_an_omission(api):
    run = api.run(plan=airline_plan(scope="every_stratum").canonical())
    body = {"expected_revision": 1}
    fix = next(c for c in api.post(f"/runs/{run['run_id']}/repairs", body).json()["candidates"] if c["scope_change"])
    api.post(f"/runs/{run['run_id']}/recheck", {**body, "candidate_id": fix["id"]})
    scenario = api.post(f"/runs/{run['run_id']}/scenarios", {**body, "scenario": {"kind": "omission", "omit_stratum": "PHX"}}).json()
    report = bundle_files(api, run["run_id"], scenario_id=scenario["scenario_id"])["report.md"].decode()
    assert "for the original selection, without the assumption above" in report and "`observed.a.rate` 10.89%" in report


def test_damaged_dataset_returns_503_and_the_other_still_works(tmp_path):
    import shutil

    from helpers import DATA

    shutil.copytree(DATA, tmp_path / "data")
    (tmp_path / "data" / "airlines" / "data.csv").write_text("broken")
    with serve(tmp_path, data_dir=tmp_path / "data") as api:
        assert api.get("/healthz").json()["status"] == "degraded"
        reply = api.post("/runs", {"dataset_id": "airlines", "claim": HEADLINE, "client_request_id": str(uuid.uuid4())})
        assert code(reply) == (503, "dataset_unavailable")
        assert api.run(dataset_id="admissions", claim="Was the overall admission rate higher for men?")["state"] == "complete"


def test_web_client_is_served_when_built(tmp_path):
    (tmp_path / "web" / "assets").mkdir(parents=True)
    (tmp_path / "web" / "index.html").write_text("<p>app</p>")
    (tmp_path / "web" / "assets" / "a.js").write_text("1")
    (tmp_path / "secret.txt").write_text("no")
    with serve(tmp_path) as api:
        assert api.client.get("/investigate/42").text == "<p>app</p>"
        assert "immutable" in api.client.get("/assets/a.js").headers["cache-control"]
        assert "no" != api.client.get("/..%2fsecret.txt").text
        assert code(api.client.get("/api/v1/unknown")) == (404, "not_found")


def test_contract_file_is_current():
    from helpers import ROOT
    from rowproof.main import openapi_json

    assert (ROOT / "docs" / "openapi.json").read_text() == openapi_json(), "run: make openapi"


def test_app_boots_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.delenv("FIREWORKS_API_KEY", raising=False)
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    with TestClient(create_app(), base_url=BASE) as client:
        assert client.get("/api/v1/healthz").json()["live"] == "unavailable"


def test_replay_status_changes_only_after_a_replay(api):
    run = api.run(claim=HEADLINE)
    def status():
        return api.get(f"/runs/{run['run_id']}").json()["result"]["stress_test"][-1]["status"]
    assert status() == "Not yet verified"
    assert api.post(f"/runs/{run['run_id']}/replay").json()["matched"] is True
    assert status() == "Verified"
    other = api.post(f"/runs/{run['run_id']}/scenarios", {"expected_revision": run["revision"], "scenario": {"kind": "equal"}}).json()
    assert other["result"]["stress_test"][-1]["status"] == "Not yet verified"  # this view has not been replayed


def test_exclude_phoenix_then_require_ten_percent_each(api):
    run = api.run(claim=HEADLINE)
    child = api.challenge(run, change={"omit_stratum": "PHX"})
    assert child["state"] == "complete" and child["plan"]["filters"]
    reply = api.post(f"/runs/{child['run_id']}/scenarios", {"expected_revision": child["revision"], "scenario": {
        "kind": "endpoint", "endpoint": "lower", "minimum_share": {"numerator": "1", "denominator": "10"}}})
    assert reply.status_code == 200, reply.text
    result = reply.json()["result"]
    for end in ("lower", "upper"):
        keys = [w["key"] for w in result["bounds"][end]["weights"]]
        exact = [result["facts"][f"bounds.{end}.weight.{k}"] for k in keys]
        shares = [Fraction(int(w["numerator"]), int(w["denominator"])) for w in exact]
        assert len(shares) == 4 and "PHX" not in keys and sum(shares) == 1 and min(shares) == Fraction(1, 10)


def test_sourced_sentence_has_both_findings_and_the_figures(api):
    run = api.run(claim=HEADLINE)
    found = api.post(f"/runs/{run['run_id']}/repairs", {"expected_revision": run["revision"]}).json()
    pick = next(c for c in found["candidates"] if c["adds_qualification"])
    text = api.post(f"/runs/{run['run_id']}/recheck", {"expected_revision": run["revision"], "candidate_id": pick["id"]}).json()["sourced_text"]
    assert all(x in text for x in ("10.89%", "13.27%", "each of the five airports", "Source:"))


def test_synthetic_sample_is_labelled_wherever_it_goes(api):
    listed = {d["id"]: d["origin"] for d in api.get("/datasets").json()["datasets"]}
    assert listed == {"airlines": "bundled", "admissions": "bundled", "carriers": "bundled", "campaign": "synthetic"}
    run = api.run(dataset_id="campaign", claim="Campaign A had a higher conversion rate than Campaign B overall.")
    assert api.get(f"/runs/{run['run_id']}/facts/observed.a.rate").json()["snapshot"]["verified_source"] is False
