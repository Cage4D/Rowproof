"""Check that the publicly rendered figures still agree with both archived runs."""

from report import OUTPUT, export, read


def test_public_report_recomputes_all_task_results():
    data = export()
    assert read(OUTPUT) == data
    assert [trial["calls"] for trial in data] == [60, 30]
    for trial in data:
        assert len(trial["cases"]) == trial["n"]
        assert len(trial["rows"]) == 4
        for i, row in enumerate(trial["rows"]):
            assert row["completed"] == sum(case["parts"][i]["success"] for case in trial["cases"])
            assert row["completed"] == row["clear"] + row["stops"]


def test_structured_diagnostics_count_completed_actions_separately_from_stops():
    from frontier_core import HERE
    from outcomes import browser_checks, follow_through

    assert browser_checks()["priced"] == 2
    for folder in [HERE, HERE / "reserve"]:
        result = follow_through(folder)
        for arm in result["arms"].values():
            assert len(arm["clear_times"]) + len(arm["strict_stop_ids"]) == arm["strict_score"]
            assert set(arm["clear_times"]).isdisjoint(arm["wrong_after_click"])
            assert arm["common_ms"]["n"] == len(result["common"])


def test_regressions_reproduced_without_contacting_a_provider():
    from frontier_core import HERE
    from recheck import exercise

    for name, folder in [("first", HERE), ("reserve", HERE / "reserve")]:
        before = read(HERE / "regression" / f"{name}.json")
        before.pop("revision")
        assert exercise(folder) == before
