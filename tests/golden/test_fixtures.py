"""Numbered release fixtures from the verification plan. Expected constants live only here."""

from fractions import Fraction as F

import pytest
from helpers import SHUTTLE, SHUTTLE_EDITED, airline_plan, berkeley_plan, custom_plan, make_dataset
from rowproof.engine.checks import analyze, computation_digest
from rowproof.errors import RowproofError
from rowproof.schemas import Change, Filter, Rational, ScenarioSpec


def share(n, d):
    return Rational(numerator=str(n), denominator=str(d))


def pp(value, expected, tolerance=F(1, 10**8)):
    assert abs(value * 100 - F(expected)) <= tolerance, float(value * 100)


def val(an, fact):
    return an.facts[fact].value


def kinds(an):
    return [f["kind"] for f in an.verdict()["findings"]]


def test_g01_primary_example(airlines):
    an = analyze(airlines, airline_plan())
    assert (val(an, "observed.a.events"), val(an, "observed.a.eligible")) == (787, 7225)
    assert (val(an, "observed.b.events"), val(an, "observed.b.eligible")) == (501, 3775)
    assert an.facts["observed.a.rate"].display == "10.89%" and an.facts["observed.b.rate"].display == "13.27%"
    v = an.verdict()
    assert v["claim"]["status"] == "supported" and kinds(an)[0] == "complete_subgroup_reversal"
    assert val(an, "by_airport.opposite") == val(an, "by_airport.comparable") == 5
    assert v["qualification"] == "Alaska had the lower delay rate at all five airports."


def test_g02_pooled_and_equal_mix(airlines):
    an = analyze(airlines, airline_plan())
    pp(val(an, "mix.pooled.a.rate"), "14.48333626", F(1, 10**6))
    pp(val(an, "mix.pooled.b.rate"), "9.21045700", F(1, 10**6))
    pp(val(an, "mix.equal.a.rate"), "17.76915162", F(1, 10**6))
    pp(val(an, "mix.equal.b.rate"), "11.18682622", F(1, 10**6))
    assert val(an, "mix.pooled.weight.PHX") == F(5488, 11000)
    assert len(an.facts["mix.pooled.a.rate"].row_ids) == len(an.facts["mix.pooled.b.rate"].row_ids) == 10


def test_g03_exclude_phoenix_then_reset(airlines):
    plan = airline_plan()
    before = analyze(airlines, plan)
    out = analyze(airlines, plan, ScenarioSpec(kind="omission", omit_stratum="PHX"))
    assert (val(out, "observed.a.events"), val(out, "observed.a.eligible")) == (372, 1970)
    assert (val(out, "observed.b.events"), val(out, "observed.b.eligible")) == (489, 3542)
    assert out.verdict()["claim"]["status"] == "contradicted"
    assert val(before, "omit.flips") == 1 and val(before, "omit.tested") == 5
    assert analyze(airlines, plan).analysis_digest() == before.analysis_digest() != out.analysis_digest()


def test_g04_counts_stay_counts(airlines):
    an = analyze(airlines, airline_plan(metric="delayed_count"))
    assert (val(an, "observed.a.events"), val(an, "observed.b.events")) == (787, 501)
    assert an.verdict()["claim"]["status"] == "contradicted"
    assert all(an.results[c].status == "skipped" for c in ("mix_pooled", "mix_equal", "mix_bounds"))
    assert not any(f.id.startswith(("mix.", "bounds.")) for f in an.facts)
    assert "complete_subgroup_reversal" not in kinds(an)


def test_g06_swapping_groups(airlines):
    one = analyze(airlines, airline_plan())
    two = analyze(airlines, airline_plan(group_a="Alaska", group_b="America West", operator="gt"))
    assert val(one, "observed.gap") == -val(two, "observed.gap")
    assert one.facts["observed.a.rate"].row_ids == two.facts["observed.b.rate"].row_ids
    assert (one.bounds.lower.gap, one.bounds.upper.gap) == (-two.bounds.upper.gap, -two.bounds.lower.gap)


def test_g07_punctual_at_every_airport(airlines):
    an = analyze(airlines, airline_plan(metric="on_time_rate", operator="gt", scope="every_stratum"))
    claim = an.verdict()["claim"]
    assert claim["status"] == "contradicted" and claim["counterexample"] == "LAX"
    assert an.facts["by_airport.LAX.a.rate"].row_ids == ("AW-LAX",)


def test_g08_phoenix_only(airlines):
    an = analyze(airlines, airline_plan(filters=[Filter(column="airport", op="eq", values=["PHX"])]))
    assert (val(an, "observed.a.events"), val(an, "observed.a.eligible")) == (415, 5255)
    assert (val(an, "observed.b.events"), val(an, "observed.b.eligible")) == (12, 233)
    assert "complete_subgroup_reversal" not in kinds(an)
    assert an.results["by_airport"].reason_code == "single_stratum"
    assert "Phoenix only" in an.verdict()["normalized_claim"]


def test_g09_admissions(admissions):
    an = analyze(admissions, berkeley_plan())
    assert (val(an, "observed.a.events"), val(an, "observed.a.eligible")) == (1198, 2691)
    assert (val(an, "observed.b.events"), val(an, "observed.b.eligible")) == (557, 1835)
    signs = an.directions()
    assert {s for s, d in signs.items() if d == "higher"} == {"C", "E"}
    assert an.results["by_department"].outcome == "mixed" and an.results["mix_equal"].outcome == "flips"
    assert an.facts["mix.equal.a.rate"].display == "38.13%" and an.facts["mix.equal.b.rate"].display == "41.73%"
    assert "mixed_directions" in kinds(an) and "complete_subgroup_reversal" not in kinds(an)


def test_g12_missing_stratum_blocks_full_coverage_claims():
    ds = make_dataset([*SHUTTLE, ("North", "Night", 5, 50)])
    an = analyze(ds, custom_plan("North", "South"))
    assert an.verdict()["coverage"]["status"] == "partial" and an.bounds is None
    assert {an.results[c].reason_code for c in ("mix_pooled", "mix_equal", "mix_bounds", "omit_one")} == {"incomplete_coverage"}
    assert "complete_subgroup_reversal" not in kinds(an)
    # Every covered period favours South, but the missing one means "every" cannot be established.
    every = analyze(ds, custom_plan("South", "North", scope="every_stratum")).verdict()["claim"]
    assert every["status"] == "insufficient_data"
    # A valid counterexample still settles it.
    assert analyze(ds, custom_plan("North", "South", scope="every_stratum")).verdict()["claim"]["status"] == "contradicted"
    shared = custom_plan("North", "South", scope="exists_shared", minimum_share=share(0, 1))
    assert analyze(ds, shared).verdict()["claim"]["possibility"] == "unresolved"


def test_g13_zero_denominator_null_tie_and_near_tie():
    zero = analyze(make_dataset([("A", "x", 0, 0), ("B", "x", 1, 2)]), custom_plan("A", "B")).verdict()
    assert zero["observed"] == "undefined" and zero["claim"]["status"] == "insufficient_data"
    assert zero["coverage"]["status"] == "blocked"
    null = analyze(make_dataset([("A", "x", None, 5), ("B", "x", 1, 2), ("A", "y", 1, 4), ("B", "y", 1, 2)]), custom_plan("A", "B"))
    assert null.value_a == F(1, 4) and [c.value for c in null.uncovered()] == ["x"]
    assert any("missing count" in n for n in null.results["data_quality"].notices)
    tie = analyze(make_dataset([("A", "x", 1, 2), ("B", "x", 2, 4)]), custom_plan("A", "B")).verdict()
    assert tie["observed"] == "tied" and tie["claim"]["reason_code"] == "tied" and tie["findings"] == []
    near = analyze(make_dataset([("A", "x", 500000001, 10**9), ("B", "x", 5 * 10**8, 10**9)]), custom_plan("A", "B"))
    assert near.verdict()["observed"] == "higher"
    assert near.facts["observed.gap"].display == "+0.0000001 pp"
    assert near.facts["observed.a.rate"].display != near.facts["observed.b.rate"].display


def test_g14_order_names_and_counts():
    plan = custom_plan("North", "South")
    base, shuffled = make_dataset(SHUTTLE), make_dataset(SHUTTLE[::-1])
    assert base.csv_digest != shuffled.csv_digest
    values = lambda an: {f.id: f.value for f in an.facts}  # noqa: E731
    assert values(analyze(base, plan)) == values(analyze(shuffled, plan))
    renamed = make_dataset([(g.replace("North", "Aurora"), s, e, n) for g, s, e, n in SHUTTLE])
    an = analyze(renamed, custom_plan("Aurora", "South"))
    assert values(an) == values(analyze(base, plan)) and "Aurora" in an.verdict()["normalized_claim"]
    assert values(analyze(make_dataset(SHUTTLE_EDITED), plan)) != values(analyze(base, plan))


def test_g25_airline_bounds_without_floor(airlines):
    b = analyze(airlines, airline_plan()).bounds
    pp(b.lower.gap, "2.74702613")
    pp(b.upper.gap, "11.87100812")
    assert (b.lower.extreme, b.upper.extreme) == ("PHX", "SFO") and b.lower.weights["PHX"] == 1
    assert not b.lower.gap <= F(787, 7225) - F(501, 3775) <= b.upper.gap


def test_g26_airline_bounds_at_five_percent(airlines):
    an = analyze(airlines, airline_plan(scope="exists_shared", minimum_share=share(1, 20)))
    pp(an.bounds.lower.gap, "3.70585095")
    pp(an.bounds.upper.gap, "10.54883744")
    assert an.bounds.lower.weights == {"LAX": F(1, 20), "PHX": F(4, 5), "SAN": F(1, 20), "SEA": F(1, 20), "SFO": F(1, 20)}
    claim = an.verdict()["claim"]
    assert claim["possibility"] == "impossible" and claim["status"] == "contradicted"


def test_g27_berkeley_witness_retires(admissions):
    ask = lambda n, d: berkeley_plan(scope="exists_shared", minimum_share=share(n, d))  # noqa: E731
    five = analyze(admissions, ask(1, 20))
    pp(five.bounds.lower.gap, "-15.32285009")
    pp(five.bounds.upper.gap, "1.60099207")
    assert five.verdict()["claim"]["possibility"] == "possible" and five.verdict()["claim"]["witness"] == "upper"
    assert five.bounds.upper.weights["E"] == F(3, 4)
    ten = analyze(admissions, ask(1, 10))
    pp(ten.bounds.lower.gap, "-10.29889884")
    pp(ten.bounds.upper.gap, "-0.62813189")
    assert ten.verdict()["claim"]["witness"] is None and ten.verdict()["claim"]["possibility"] == "impossible"
    assert min(five.bounds.upper.weights.values()) < F(1, 10), "the old witness is infeasible at ten percent"
    none = analyze(admissions, berkeley_plan()).bounds
    pp(none.lower.gap, "-20.34680135")
    pp(none.upper.gap, "3.83011604")
    pp(none.critical_upper, "8.59107905")


def test_g27_exact_critical_floor_is_a_tie(admissions):
    critical = analyze(admissions, berkeley_plan()).bounds.critical_upper
    at = analyze(admissions, berkeley_plan(scope="exists_shared", minimum_share=Rational.of(critical)))
    assert at.bounds.upper.gap == 0 and at.verdict()["claim"]["possibility"] == "impossible"


def test_g28_floor_domain(airlines):
    with pytest.raises(RowproofError):
        analyze(airlines, airline_plan(), ScenarioSpec(kind="floor", minimum_share=share(21, 100)))
    with pytest.raises(ValueError):
        share(-1, 20)
    b = analyze(airlines, airline_plan(), ScenarioSpec(kind="floor", minimum_share=share(1, 5))).bounds
    assert b.free == 0 and b.lower.gap == b.upper.gap and set(b.lower.weights.values()) == {F(1, 5)}
    assert b.tie is None, "a zero-width interval is not a tie"


@pytest.mark.parametrize(
    ("kind", "value", "comparator", "status", "code"),
    [
        ("relative_percent", "20", "rounded", "contradicted", "wrong_magnitude"),
        ("relative_percent", "17.92", "rounded", "supported", "magnitude_holds"),
        ("relative_percent", "17.92", "exact", "contradicted", "wrong_magnitude"),
        ("percentage_points", "2.38", "rounded", "supported", "magnitude_holds"),
        ("percentage_points", "2.380", "rounded", "contradicted", "wrong_magnitude"),
        ("relative_percent", "17", "at_least", "supported", "magnitude_holds"),
        ("relative_percent", "17.9", "at_most", "contradicted", "wrong_magnitude"),
    ],
)
def test_g30_magnitudes(airlines, kind, value, comparator, status, code):
    plan = airline_plan(magnitude={"kind": kind, "value": value, "comparator": comparator})
    claim = analyze(airlines, plan).verdict()["claim"]
    assert (claim["status"], claim["reason_code"]) == (status, code)


def test_g30_rounding_cannot_rescue_the_wrong_direction():
    ds = make_dataset([("A", "x", 50001, 10**5), ("B", "x", 50000, 10**5)])
    plan = custom_plan("A", "B", operator="lt", magnitude={"kind": "percentage_points", "value": "0"})
    assert analyze(ds, plan).verdict()["claim"]["reason_code"] == "wrong_direction"


def test_g31_zero_reference_blocks_relative_percentage():
    ds = make_dataset([("A", "x", 1, 10), ("B", "x", 0, 10)])
    plan = custom_plan("A", "B", magnitude={"kind": "relative_percent", "value": "20"})
    claim = analyze(ds, plan).verdict()["claim"]
    assert (claim["status"], claim["reason_code"]) == ("insufficient_data", "zero_reference")


def test_g34_shuttle_bounds():
    plan = custom_plan("North", "South")
    b = analyze(make_dataset(SHUTTLE), plan).bounds
    assert b.lower.gap == b.upper.gap == F(-1, 10)
    quarter = ScenarioSpec(kind="floor", minimum_share=share(1, 4))
    b = analyze(make_dataset(SHUTTLE_EDITED), plan, quarter).bounds
    assert (b.lower.gap, b.upper.gap) == (F(-1, 20), F(1, 20))


def test_stable_comparison_reports_only_completed_checks():
    ds = make_dataset([("A", "x", 80, 100), ("A", "y", 70, 100), ("B", "x", 50, 100), ("B", "y", 40, 100)])
    found = analyze(ds, custom_plan("A", "B")).verdict()["findings"]
    assert [f["kind"] for f in found] == ["direction_preserved"]


def test_computation_digest_covers_scenario_and_plan(airlines):
    observed, pooled = ScenarioSpec(kind="observed"), ScenarioSpec(kind="pooled")
    plan = airline_plan()
    assert computation_digest(airlines, plan, observed) != computation_digest(airlines, plan, pooled)
    assert Change(omit_stratum="PHX").kind == "omit_one"


def test_possibility_is_only_for_could_it_happen_questions(admissions):
    claim = analyze(admissions, berkeley_plan(scope="every_shared", minimum_share=share(1, 20))).verdict()
    assert claim["claim"]["possibility"] is None and claim["claim"]["status"] == "contradicted"
    assert claim["headline"] == "Not under every allowed mix."


def test_zero_total_is_incomplete_and_cannot_be_exported():
    from rowproof.errors import RowproofError
    from rowproof.export.bundle import build_bundle

    ds = make_dataset([("A", "x", 0, 0), ("B", "x", 1, 2), ("A", "y", 1, 2), ("B", "y", 1, 2)])
    quality = analyze(ds, custom_plan("A", "B")).results["data_quality"]
    assert quality.outcome == "incomplete" and any("total is zero" in n for n in quality.notices)
    with pytest.raises(RowproofError):
        build_bundle(make_dataset([("A", "x", 0, 0), ("B", "x", 1, 2)]), custom_plan("A", "B"))


def test_tie_wording_follows_the_claim():
    ds = make_dataset([("A", "x", 1, 2), ("B", "x", 1, 2), ("A", "y", 1, 2), ("B", "y", 1, 2)])
    assert "strictly higher" in analyze(ds, custom_plan("A", "B")).verdict()["claim"]["reason"]
