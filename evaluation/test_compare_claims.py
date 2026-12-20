"""Check the denominators in the evidence brief against the frozen observations."""

import json

import pytest
from compare_claims import RESULTS, compare, saved


def test_comparison_partitions():
    rows = saved()
    supported = [r for r in rows if r["expected"] == "supported"]
    other = [r for r in rows if r["expected"] != "supported"]
    assert (len(rows), len(supported), len(other)) == (18, 6, 12)
    for arm in ("direct", "structured", "rowproof_auto", "rowproof_offline"):
        assert all(r[arm + "_correct"] for r in supported)
        errors = [r["case"] for r in other if not r[arm + "_correct"]]
        accepted = [r["case"] for r in other if r[arm + "_wrong_acceptance"]]
        if arm in ("direct", "structured"):
            assert errors == ["dispatch-03", "dispatch-11", "dispatch-12"]
            assert accepted == (errors if arm == "direct" else ["dispatch-03", "dispatch-12"])
        else:
            assert errors == accepted == []
    assert next(r for r in rows if r["case"] == "dispatch-11")["structured"] == "no usable answer"


@pytest.mark.parametrize("problem", ["truncated", "different_rules", "wrong_source"])
def test_reject_incompatible_comparisons(problem):
    live, fixed = (json.loads((RESULTS / f"challenge-{mode}.json").read_text()) for mode in ("live", "offline"))
    if problem == "truncated":
        live["outcomes"]["structured"].pop()
    elif problem == "different_rules":
        fixed["reader_sha256"] = "changed"
    else:
        live["simulated"] = True
    with pytest.raises(ValueError):
        list(compare(live, fixed))
