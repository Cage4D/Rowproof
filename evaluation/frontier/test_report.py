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
