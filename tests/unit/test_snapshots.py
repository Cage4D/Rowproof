import pytest
from pydantic import ValidationError
from rowproof.engine.checks import analyze
from rowproof.language import interpret, read
from rowproof.schemas import Plan
from rowproof.snapshots import SnapshotMetadata, TableError, custom_dataset

SHUTTLE = "group,stratum,events,total\nNorth,Peak,6,10\nNorth,Offpeak,81,90\nSouth,Peak,63,90\nSouth,Offpeak,10,10\n"
META = SnapshotMetadata(event_label="on-time services", total_label="services", stratum_label="time period",
                        source_note="Synthetic timetable, sample week", period="Sample week", higher_is_better=True)


def codes(table):
    with pytest.raises(TableError) as caught:
        custom_dataset(table, META)
    return {(p["code"], p["line"]) for p in caught.value.problems}


def test_row_order_line_endings_and_separator_do_not_change_the_fingerprint():
    base = custom_dataset(SHUTTLE, META)
    head, *rows = SHUTTLE.strip().split("\n")
    for variant in ("\n".join([head, *rows[::-1]]), SHUTTLE.replace(",", "\t"), SHUTTLE.replace("\n", "\r\n"), "\ufeff" + SHUTTLE + "\n\n"):
        other = custom_dataset(variant, META)
        assert (other.csv_digest, other.manifest_digest) == (base.csv_digest, base.manifest_digest)
    assert custom_dataset("\n".join([head, *rows[::-1]]), META).line_map["r01"] == 4


def test_g34_edit_then_undo():
    base, edited = custom_dataset(SHUTTLE, META), custom_dataset(SHUTTLE.replace("South,Offpeak,10", "South,Offpeak,8"), META)
    assert base.csv_digest != edited.csv_digest and custom_dataset(SHUTTLE, META).csv_digest == base.csv_digest
    plan = Plan(dataset_id="custom", dimension="group", group_a="North", group_b="South", metric="event_rate", operator="gt", stratify_by="stratum")
    one, two = analyze(base, plan), analyze(edited, plan)
    assert one.facts["observed.a.rate"].display == "87.00%" and one.facts["observed.b.rate"].display == "73.00%"
    assert {one.bounds.lower.gap, one.bounds.upper.gap} != {two.bounds.lower.gap, two.bounds.upper.gap}


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        (SHUTTLE + "North,Peak,1,2\n", ("duplicate_pair", 6)),
        (SHUTTLE.replace("6,10", "11,10"), ("events_exceed_total", 2)),
        (SHUTTLE.replace("6,10", "0,0"), ("zero_total", 2)),
        (SHUTTLE.replace("6,10", "6.5,10"), ("bad_count", 2)),
        (SHUTTLE.replace("6,10", "-6,10"), ("bad_count", 2)),
        (SHUTTLE.replace("6,10", "06,10"), ("bad_count", 2)),
        (SHUTTLE.replace("6,10", "\u0666,10"), ("bad_count", 2)),
        (SHUTTLE.replace("6,10", "6,1000000001"), ("bad_count", 2)),
        (SHUTTLE.replace("6,10", "6,10,x"), ("wrong_columns", 2)),
        (SHUTTLE.replace("South,Offpeak,10,10\n", ""), ("missing_pair", None)),
        (SHUTTLE.replace("South,Peak", "south,Peak"), ("ambiguous_label", 5)),
        (SHUTTLE.replace("South", "=South"), ("bad_label", 4)),
        (SHUTTLE.replace("South", "So\u202euth"), ("bad_label", 4)),
        (SHUTTLE.replace("South", "S" * 61), ("bad_label", 4)),
        (SHUTTLE.replace("North,Peak", '"No\nrth",Peak'), ("bad_label", 2)),
        (SHUTTLE + "East,Peak,1,2\nEast,Offpeak,1,2\n", ("group_count", None)),
        (SHUTTLE.replace("group,", "Group,"), ("bad_header", 1)),
        ("", ("bad_header", 1)),
    ],
)
def test_g35_every_problem_names_its_line(table, expected):
    assert expected in codes(table)


def test_all_problems_are_reported_together():
    assert len(codes(SHUTTLE.replace("6,10", "11,10").replace("63,90", "x,90"))) == 2


def test_metadata_is_bounded_plain_text():
    good = META.model_dump()
    for bad in ({"event_label": "=cmd()"}, {"event_label": ""}, {"stratum_label": "a\nb"}, {"source_note": "x" * 301}, {"extra": 1}):
        with pytest.raises(ValidationError):
            SnapshotMetadata.model_validate({**good, **bad})


def test_pilot_claim_reads_without_a_model():
    ds = custom_dataset(SHUTTLE, META)
    plan = interpret(read("North was more punctual than South in every time period.", ds), ds).plan
    assert plan.scope == "every_stratum" and plan.operator == "gt" and plan.metric == "event_rate"
    assert analyze(ds, plan).verdict()["claim"]["status"] == "contradicted"
