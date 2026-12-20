"""Regression checks at the boundary between the workspace and the stored evidence."""

import io
import zipfile

import pytest
from app_helpers import HEADLINE, serve


def test_private_table_reload_and_replacement(tmp_path):
    with serve(tmp_path) as api:
        first = api.snapshot()
        path = "/snapshots/" + first["snapshot_id"]
        assert api.get(path).json() == {**first, "active": True}
        assert api.other_session().get(path).status_code == 404
        api.run(snapshot_id=first["snapshot_id"], claim="North had a higher on-time rate than South.")
        api.snapshot()
        assert api.get(path).json() == {**first, "active": False}
        assert api.client.delete("/api/v1" + path).status_code == 204
        assert api.get(path).status_code == 404


def test_rechecking_invalidates_replay_of_every_view(tmp_path):
    with serve(tmp_path) as api:
        run = api.run(claim=HEADLINE, mode="structured")
        path = "/runs/" + run["run_id"]
        body = {"expected_revision": run["revision"]}
        equal = {**body, "scenario": {"kind": "equal"}}
        scenario = api.post(path + "/scenarios", equal).json()
        for scope in ({}, {"scenario_id": scenario["scenario_id"]}):
            assert api.post(path + "/replay", scope).json()["matched"]
        suggestion = api.post(path + "/repairs", body).json()["suggested_id"]
        assert api.post(path + "/recheck", {**body, "candidate_id": suggestion}).json()["checked"]
        for reply in (api.get(path), api.post(path + "/scenarios", equal)):
            stress = reply.json()["result"]["stress_test"]
            assert next(item["status"] for item in stress if item["id"] == "evidence_replay") == "Not yet verified"


@pytest.mark.parametrize("scenario,expected", [
    ({"kind": "pooled"}, ["14.48%", "9.21%", "America West weight"]),
    ({"kind": "equal"}, ["20.00%", "+6.58 pp", "Alaska weight"]),
    ({"kind": "omission", "omit_stratum": "PHX"}, ["10.89%", "13.27%", "+5.08 pp", "Phoenix"]),
    ({"kind": "endpoint", "minimum_share": {"numerator": "1", "denominator": "10"}, "endpoint": "lower"},
     ["+4.66 pp", "60.00%", "America West weight"]),
])
def test_report_distinguishes_the_selected_view(tmp_path, scenario, expected):
    with serve(tmp_path) as api:
        run = api.run(claim=HEADLINE, mode="structured")
        path = "/runs/" + run["run_id"]
        view = api.post(path + "/scenarios", {"expected_revision": run["revision"], "scenario": scenario}).json()
        bundle = api.get(path + "/bundle", params={"scenario_id": view["scenario_id"]})
        with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
            report = archive.read(next(name for name in archive.namelist() if name.endswith("report.md"))).decode()
        for phrase in expected:
            assert phrase in report


def test_draft_preview_and_session_bound_adjustment(tmp_path):
    with serve(tmp_path) as api:
        draft = {"dataset_id": "airlines", "claim": HEADLINE}
        preview = api.post("/preview", draft).json()
        assert preview["bindings"] and preview["plan"]["group_a"] == "America West"
        assert not preview["issues"]
        ambiguous = api.post("/preview", {**draft, "claim": "Who had fewer delays?"}).json()
        assert ambiguous["plan"] is None and len(ambiguous["options"]) >= 2
        run = api.run(plan=preview["plan"])
        path = f"/runs/{run['run_id']}/scenarios"
        saved = api.post(path, {"expected_revision": run["revision"], "scenario": {"kind": "equal"}}).json()
        read = path + "/" + saved["scenario_id"]
        assert api.get(read).json() == {**saved, "cached": True}
        assert api.other_session().get(read).status_code == 404
        assert api.get(path + "/missing").status_code == 404
        table = api.snapshot()
        draft = {"snapshot_id": table["snapshot_id"], "claim": "North had a higher rate of on-time services than South."}
        assert api.post("/preview", draft).json()["plan"]["group_a"] == "North"
        assert api.other_session().post("/preview", draft).status_code == 404
