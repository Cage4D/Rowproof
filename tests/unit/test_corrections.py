import pytest
from helpers import SHUTTLE, airline_plan, berkeley_plan, custom_plan, make_dataset
from rowproof.engine.checks import analyze
from rowproof.engine.corrections import candidates, recheck
from rowproof.schemas import Rational


def fixes(dataset, plan):
    return candidates(dataset, analyze(dataset, plan))


def test_g32_scope_correction_matches_the_editorial_copy(airlines):
    found = fixes(airlines, airline_plan(scope="every_stratum"))
    assert [c.edit for c in found] == ["reverse_direction", "narrow_scope"]
    keep, narrow = found
    assert not keep.scope_change and narrow.scope_change
    assert keep.text == "America West had a higher delay rate than Alaska at every airport in this sample."
    assert narrow.text == (
        "America West had a lower delay rate overall in this sample. Alaska had the lower rate at each of the five airports."
    )
    assert [f["field"] for f in narrow.changed_fields] == ["scope"]
    assert all(clause.fact_ids and clause.facts for c in found for clause in c.clauses)


def test_supported_headline_still_gets_its_qualification(airlines):
    first = fixes(airlines, airline_plan())[0]
    assert first.edit == "as_written" and first.changed_fields == () and len(first.clauses) == 2


def test_false_magnitude_is_replaced_at_the_same_precision(airlines):
    plan = airline_plan(magnitude={"kind": "relative_percent", "value": "20"})
    by_edit = {c.edit: c for c in fixes(airlines, plan)}
    assert by_edit["replace_magnitude"].clauses[0].plan.magnitude.value == "18"
    assert "an 18% lower delay rate than Alaska" in by_edit["replace_magnitude"].text
    assert by_edit["remove_magnitude"].clauses[0].plan.magnitude is None
    assert "as_written" not in by_edit


def test_wrong_direction_with_a_size(airlines):
    plan = airline_plan(operator="gt", magnitude={"kind": "percentage_points", "value": "2.38"})
    best = fixes(airlines, plan)[0]
    assert best.clauses[0].plan.operator == "lt" and best.clauses[0].plan.magnitude.value == "2.38"


def test_mixed_departments_are_named(admissions):
    text = fixes(admissions, berkeley_plan())[0].text
    assert "Department C and Department E" in text and "every department" not in text


def test_impossible_mix_becomes_a_supported_statement(airlines):
    plan = airline_plan(scope="exists_shared", minimum_share=Rational(numerator="1", denominator="20"))
    by_edit = {c.edit: c for c in fixes(airlines, plan)}
    assert "would have a higher delay rate than Alaska under every shared airport mix with at least 5%" in by_edit["state_impossible"].text


def test_exact_tie_offers_no_direction():
    ds = make_dataset([("A", "x", 1, 2), ("A", "y", 1, 2), ("B", "x", 2, 4), ("B", "y", 2, 4)])
    assert fixes(ds, custom_plan("A", "B")) == []


def test_every_candidate_survives_a_fresh_recheck(airlines, admissions):
    for ds, plan in ((airlines, airline_plan(scope="every_stratum")), (admissions, berkeley_plan(scope="every_stratum"))):
        for candidate in fixes(ds, plan):
            clauses, reason = recheck(ds, [c.binding() for c in candidate.clauses])
            assert reason is None and " ".join(c.text for c in clauses) == candidate.text


@pytest.mark.parametrize("field, value", [("operator", "gt"), ("scope", "every_stratum"), ("group_b", "Nowhere")])
def test_tampered_binding_fails_recheck(airlines, field, value):
    binding = fixes(airlines, airline_plan())[0].clauses[0].binding()
    binding["plan"] = {**binding["plan"], field: value}
    clauses, reason = recheck(airlines, [binding])
    assert clauses == [] and reason


def test_changed_data_fails_recheck():
    plan = custom_plan("North", "South")
    bindings = [c.binding() for c in fixes(make_dataset(SHUTTLE), plan)[0].clauses]
    edited = make_dataset([("North", "Peak", 6, 10), ("North", "Offpeak", 8, 90), *SHUTTLE[2:]])
    assert recheck(edited, bindings)[1]
