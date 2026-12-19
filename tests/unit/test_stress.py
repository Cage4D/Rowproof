"""The six questions, in plain words, for claims whose answers are known from the counts."""

from fractions import Fraction

import pytest
from helpers import airline_plan, berkeley_plan, custom_plan, make_dataset
from rowproof.engine.checks import analyze, resolve_scenario
from rowproof.present import result, stress_test
from rowproof.schemas import OBSERVED

CAMPAIGN = [("A", "Returning", 90, 100), ("A", "New", 2, 20), ("B", "Returning", 19, 20), ("B", "New", 15, 100)]


def statuses(ds, plan):
    return {r["id"]: r["status"] for r in stress_test(analyze(ds, plan))}


def test_airline_headline(airlines):
    assert statuses(airlines, airline_plan()) == {
        "numerical_accuracy": "Supported overall", "subgroup_consistency": "Reverses", "equal_mix": "Reverses", "mix_sensitivity": "Reverses",
        "data_quality": "No problems found", "evidence_replay": "Not yet verified"}


def test_admissions(admissions):
    got = statuses(admissions, berkeley_plan())
    assert got["numerical_accuracy"] == "Supported overall" and got["subgroup_consistency"] == "Mixed" and got["mix_sensitivity"] == "Mixed"


@pytest.mark.parametrize(("rows", "consistency", "mix"), [
    ([("A", "x", 8, 10), ("A", "y", 7, 10), ("B", "x", 5, 10), ("B", "y", 4, 10)], "Stable", "Stable"),
    (CAMPAIGN, "Reverses", "Reverses"),
    ([("A", "x", 8, 10), ("A", "y", 5, 10), ("B", "x", 5, 10), ("B", "y", 5, 10)], "Mixed", None),
])
def test_synthetic(rows, consistency, mix):
    got = statuses(make_dataset(rows), custom_plan("A", "B"))
    assert got["subgroup_consistency"] == consistency and (mix is None or got["mix_sensitivity"] == mix)


def test_counts_and_missing_levels_are_unavailable(airlines):
    got = statuses(airlines, airline_plan(metric="delayed_count"))
    assert got["equal_mix"] == got["mix_sensitivity"] == "Unavailable"
    gap = statuses(make_dataset([("A", "x", 5, 10), ("A", "y", 5, 10), ("B", "x", 2, 10)]), custom_plan("A", "B"))
    assert gap["equal_mix"] == gap["mix_sensitivity"] == "Unavailable" and gap["data_quality"] == "Incomplete"


def test_every_row_shows_its_working_and_there_is_no_score(airlines):
    an = analyze(airlines, airline_plan())
    out = result(airlines, an, resolve_scenario(airlines, airline_plan(), OBSERVED))
    assert all(r["formula"] and r["assumption"] and r["detail"] and set(r["fact_ids"]) <= set(out["facts"]) for r in out["stress_test"])
    assert not any("score" in k or "confidence" in k for r in out["stress_test"] for k in r)


def test_real_carriers_hold_at_every_airport(catalog):
    """A real result with no reversal. Rowproof must say Stable and not look for drama."""
    ds = catalog.datasets["carriers"]
    plan = airline_plan(dataset_id="carriers", group_a="DL", group_b="WN", metric="late_rate")
    assert set(list(statuses(ds, plan).values())[1:4]) == {"Stable"}
    an = analyze(ds, plan)
    assert an.facts["observed.a.rate"].value == Fraction(3394, 27792) and an.facts["observed.b.rate"].value == Fraction(14574, 46322)


def test_a_count_claim_says_the_totals_differ(catalog):
    ds = catalog.datasets["carriers"]
    row = stress_test(analyze(ds, airline_plan(dataset_id="carriers", group_a="DL", group_b="WN", metric="late_count")))[0]
    assert "Delta has 27,792 flights and Southwest has 46,322. Check the late-arrival rate too." in row["assumption"]
    one = airline_plan(dataset_id="carriers", group_a="DL", group_b="WN", metric="late_count", filters=[{"column": "airport", "op": "eq", "values": ["ATL"]}])
    assert "Delta has 21,217 flights and Southwest has 1,376" in stress_test(analyze(ds, one))[0]["assumption"]


def test_two_levels_read_as_both(catalog):
    ds = catalog.datasets["campaign"]
    plan = airline_plan(dataset_id="campaign", dimension="campaign", stratify_by="audience", group_a="A", group_b="B", metric="conversion_rate", operator="gt")
    assert analyze(ds, plan).verdict()["qualification"] == "Campaign B had the higher conversion rate in both audiences."
