"""Observed subgroup disagreement precedes hypothetical weights unless the question asks about weights."""

import pytest
from helpers import custom_plan, make_dataset
from rowproof.engine.checks import analyze

MIXED = [("A", "x", 87, 100), ("B", "x", 8, 10), ("A", "y", 2, 10), ("B", "y", 46, 100)]


@pytest.mark.parametrize(("scope", "first"), [("overall", "mixed_directions"), ("every_stratum", "mixed_directions"),
                                             ("every_shared", "common_mix_flip"), ("exists_shared", "common_mix_flip")])
@pytest.mark.parametrize(("a", "b", "operator"), [("A", "B", "gt"), ("B", "A", "lt")])
def test_order_follows_question(scope, first, a, b, operator):
    floor = {"numerator": "1", "denominator": "10"} if "shared" in scope else None
    plan = custom_plan(a, b, scope=scope, operator=operator, minimum_share=floor)
    verdict = analyze(make_dataset(MIXED), plan).verdict()
    kinds = [f["kind"] for f in verdict["findings"]]
    assert {"mixed_directions", "common_mix_flip", "single_exclusion_flip"} <= set(kinds)
    assert kinds[0] == first
    assert verdict["qualification"] == verdict["findings"][0]["title"]


def test_complete_reversal_takes_precedence():
    rows = [("A", "x", 72, 100), *MIXED[1:]]
    findings = analyze(make_dataset(rows), custom_plan("A", "B")).verdict()["findings"]
    assert findings[0]["kind"] == "complete_subgroup_reversal"
    assert "common_mix_flip" in {f["kind"] for f in findings}
