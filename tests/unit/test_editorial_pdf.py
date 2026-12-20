import pytest
from app_helpers import HEADLINE, serve
from rowproof.export import replay


def checked(api, run):
    path = "/runs/" + run["run_id"]
    body = {"expected_revision": run["revision"]}
    suggestion = api.post(path + "/repairs", body).raise_for_status().json()["suggested_id"]
    body["candidate_id"] = suggestion
    assert api.post(path + "/recheck", body).raise_for_status().json()["checked"]
    return path, body


@pytest.mark.parametrize("spec", [None, {"kind": "equal"}, {"kind": "omission", "omit_stratum": "PHX"},
                                  {"kind": "floor", "minimum_share": {"numerator": "1", "denominator": "10"}}])
def test_checked_pdf_is_private_and_matches_selection(tmp_path, spec):
    with serve(tmp_path) as api:
        run = api.run(claim=HEADLINE, mode="structured")
        path, body = checked(api, run)
        if spec:
            view = api.post(path + "/scenarios", {"expected_revision": run["revision"], "scenario": spec})
            body["scenario_id"] = view.raise_for_status().json()["scenario_id"]
        report = path + "/report"
        result = api.post(report, body)
        assert result.status_code == 200, result.text[:180]
        assert result.headers["content-type"] == "application/pdf" and result.headers["cache-control"] == "no-store"
        assert result.content.startswith(b"%PDF") and result.content.rstrip().endswith(b"%%EOF")
        assert api.other_session().post(report, body).status_code == 404
        assert api.post(report, {**body, "expected_revision": 42}).status_code == 409
        assert api.post(report, {**body, "candidate_id": "other"}).status_code == 409
        assert api.post(report, {**body, "scenario_id": "missing"}).status_code == 404


def test_report_refuses_mismatched_replay_or_replaced_data(tmp_path, monkeypatch):
    with serve(tmp_path) as api:
        snapshot = api.snapshot(source_note="East & West <source>")
        run = api.run(snapshot_id=snapshot["snapshot_id"], claim="North had a higher on-time rate than South.")
        path, body = checked(api, run)
        assert api.post(path + "/report", body).status_code == 200
        with monkeypatch.context() as patch:
            patch.setattr(replay, "verify", lambda _: ({}, ["different evidence"]))
            assert api.post(path + "/report", body).json()["error"]["code"] == "evidence_mismatch"
        api.snapshot()
        assert api.post(path + "/report", body).json()["error"]["code"] == "snapshot_changed"


@pytest.mark.parametrize("kind", ["floor", "endpoint"])
def test_pdf_keeps_original_comparison_when_selected_floor_changes_verdict(kind, monkeypatch):
    from helpers import make_dataset
    from rowproof.engine.checks import analyze
    from rowproof.export import brief
    from rowproof.export.bundle import build_bundle
    from rowproof.schemas import Plan, ScenarioSpec

    data = make_dataset([("A", "East", 9, 10), ("A", "West", 14, 20), ("B", "East", 3, 10), ("B", "West", 15, 20)])
    plan = Plan(dataset_id="custom", dimension="group", group_a="A", group_b="B", metric="event_rate",
                stratify_by="stratum", operator="gt", scope="every_shared", minimum_share={"numerator": "0", "denominator": "1"})
    spec = ScenarioSpec(kind=kind, minimum_share={"numerator": "1", "denominator": "5"},
                        endpoint="lower" if kind == "endpoint" else None)
    selected = analyze(data, plan, spec)
    initial = analyze(data, plan).verdict()
    assert initial["claim"]["status"] == "contradicted"
    assert selected.verdict()["claim"]["status"] == "supported"
    rendered = []
    paragraph = brief._text

    def collect(text, *args, **kwargs):
        rendered.append(text)
        return paragraph(text, *args, **kwargs)
    monkeypatch.setattr(brief, "_text", collect)
    brief.render(build_bundle(data, plan, spec), selected)
    assert initial["normalized_claim"] in rendered
    assert any(line.startswith(initial["headline"]) for line in rendered)
    assert any("20%" in line for line in rendered)
