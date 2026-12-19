"""Chosen weights and the path to a tie. Expected values are worked out here, not taken from the engine."""

import random
from fractions import Fraction

import pytest
from helpers import custom_plan, make_dataset
from pydantic import ValidationError
from rowproof.engine.checks import analyze, resolve_scenario
from rowproof.errors import RowproofError
from rowproof.export import replay
from rowproof.export.bundle import build_bundle
from rowproof.schemas import Plan, Rational, ScenarioSpec

CAMPAIGN = [("A", "Returning", 90, 100), ("A", "New", 2, 20), ("B", "Returning", 19, 20), ("B", "New", 15, 100)]


def rat(n, d=1):
    return Rational(numerator=str(n), denominator=str(d))


def path(t, target="equal", **kw):
    return ScenarioSpec(kind="path", target=target, position=Rational.of(Fraction(t)), **kw)


def plan(a="A", b="B", **changes):
    return custom_plan(a, b, **changes)


def verified(ds, p, spec):
    summary, problems = replay.verify(build_bundle(ds, p, spec, clauses=[]).files)
    assert problems == [], problems
    return summary


def gap_by_hand(rows, t, target):
    """Interpolate each group's own weights, then average. Uses no project code."""
    total = {g: sum(n for gg, _, _, n in rows if gg == g) for g in ("A", "B")}
    out = {}
    for g in ("A", "B"):
        out[g] = sum(((1 - t) * Fraction(n, total[g]) + t * target[s]) * Fraction(e, n) for gg, s, e, n in rows if gg == g)
    return out["A"] - out["B"]


def test_campaign_figures():
    ds = make_dataset(CAMPAIGN)
    an = analyze(ds, plan())
    show = {k: an.facts[k].display for k in ("observed.a.rate", "observed.b.rate", "mix.equal.a.rate", "mix.equal.b.rate")}
    assert show == {"observed.a.rate": "76.67%", "observed.b.rate": "28.33%", "mix.equal.a.rate": "50.00%", "mix.equal.b.rate": "55.00%"}
    assert {an.facts[f"bounds.{e}.gap"].value for e in ("lower", "upper")} == {Fraction(-5, 100)}
    changed = [("A", "New", 4, 20) if r[:2] == ("A", "New") else r for r in CAMPAIGN]
    edited = analyze(make_dataset(changed), plan())
    assert edited.facts["bounds.lower.gap"].value != edited.facts["bounds.upper.gap"].value


@pytest.mark.parametrize(("t", "sign"), [(Fraction(0), 1), (Fraction(28, 32), 1), (Fraction(29, 32), 0), (Fraction(30, 32), -1), (Fraction(1), -1)])
def test_before_at_and_after_the_tie(t, sign):
    ds, spec = make_dataset(CAMPAIGN), path(t)
    an = analyze(ds, plan(), spec)
    gap = an.facts["path.at.gap"].value
    assert (gap > 0) - (gap < 0) == sign
    assert gap == gap_by_hand(CAMPAIGN, t, {"New": Fraction(1, 2), "Returning": Fraction(1, 2)})
    assert an.path["tipping"] == Fraction(29, 32) and an.path["status"] == "reverses"
    assert "earliest tie on this path" in an.results["path"].summary and "90.625%" in an.results["path"].summary
    assert verified(ds, plan(), spec)


def test_reversed_labels_give_the_same_threshold():
    an = analyze(make_dataset(CAMPAIGN), plan("B", "A", operator="lt"), path(Fraction(29, 32)))
    assert an.path["tipping"] == Fraction(29, 32) and an.facts["path.at.gap"].value == 0 and an.baseline_gap < 0


@pytest.mark.parametrize(("rows", "status", "tipping"), [
    ([("A", "x", 8, 10), ("A", "y", 7, 10), ("B", "x", 5, 10), ("B", "y", 4, 10)], "no_crossing", None),
    ([("A", "x", 1, 2), ("A", "y", 1, 2), ("B", "x", 2, 4), ("B", "y", 2, 4)], "always_tied", None),
    ([("A", "x", 9, 10), ("A", "y", 9, 90), ("B", "x", 8, 10), ("B", "y", 2, 10)], "ties_at_target", None),
    ([("A", "x", 2, 10), ("A", "y", 8, 10), ("B", "x", 1, 2), ("B", "y", 9, 18)], "always_tied", None),
    ([("A", "x", 1, 10), ("A", "y", 9, 10), ("B", "x", 0, 10), ("B", "y", 5, 5)], "reverses", None),
])
def test_statuses(rows, status, tipping):
    ds = make_dataset(rows)
    d0 = gap_by_hand(rows, Fraction(0), {s: Fraction(1, 2) for _, s, _, _ in rows})
    d1 = gap_by_hand(rows, Fraction(1), {s: Fraction(1, 2) for _, s, _, _ in rows})
    want = ("always_tied" if d0 == d1 == 0 else "starts_tied" if d0 == 0 else "ties_at_target" if d1 == 0 else "reverses" if d0 * d1 < 0 else "no_crossing")
    an = analyze(ds, plan(), path(Fraction(1, 3)))
    assert an.path["status"] == want
    verified(ds, plan(), path(Fraction(1, 3)))
    if status != "reverses":
        assert want == status


def test_starts_tied_and_endpoint_only_tie():
    start = [("A", "x", 5, 10), ("A", "y", 5, 10), ("B", "x", 2, 10), ("B", "y", 18, 30)]
    an = analyze(make_dataset(start), plan(), path(0))
    assert an.path == {"target": "equal", "status": "starts_tied", "tipping": 0}
    end = [("A", "x", 9, 10), ("A", "y", 9, 90), ("B", "x", 8, 10), ("B", "y", 2, 10)]
    an = analyze(make_dataset(end), plan(), path(1))
    assert an.path["status"] == "ties_at_target" and an.path["tipping"] == 1 and an.facts["path.at.gap"].value == 0


def test_random_paths_match_a_hand_calculation_and_the_verifier():
    rng = random.Random(90625)
    seen = set()
    for _ in range(60):
        rows = []
        for g in "AB":
            for s in ("p", "q", "r"):
                n = rng.randint(1, 60)
                rows.append((g, s, rng.randint(0, n), n))
        parts = [rng.randint(0, 9) for _ in range(2)] + [1]
        target = {s: Fraction(w, sum(parts)) for s, w in zip("pqr", parts, strict=True)}
        ds = make_dataset(rows)
        weights = {c.key: Rational.of(target[c.value]) for c in ds.manifest.stratum.categories}
        t = Fraction(rng.randint(0, 12), 12)
        an = analyze(ds, plan(), path(t, "custom", weights=weights))
        assert an.facts["path.at.gap"].value == gap_by_hand(rows, t, target)
        seen.add(an.path["status"])
        if an.path["status"] == "reverses":
            assert gap_by_hand(rows, an.path["tipping"], target) == 0
            step = Fraction(1, 997)
            before = gap_by_hand(rows, an.path["tipping"] * (1 - step), target)
            assert before * an.baseline_gap > 0  # no earlier tie on this path
        verified(ds, plan(), path(t, "custom", weights=weights))
        verified(ds, plan(), ScenarioSpec(kind="weights", weights=weights))
    assert {"reverses", "no_crossing"} <= seen


def test_weights_are_never_rescaled():
    ds = make_dataset(CAMPAIGN)
    for bad, code in [({"s01": rat(1, 2), "s02": rat(1, 3)}, "weights_total"), ({"s01": rat(1)}, "weights_keys"),
                      ({"s01": rat(1, 2), "s02": rat(1, 2), "s03": rat(0)}, "weights_keys")]:
        with pytest.raises(RowproofError) as err:
            resolve_scenario(ds, plan(), ScenarioSpec(kind="weights", weights=bad))
        assert err.value.code == code
    an = analyze(ds, plan(), ScenarioSpec(kind="weights", weights={"s01": rat(0), "s02": rat(1)}))
    assert an.facts["mix.custom.gap"].value == Fraction(-5, 100)


@pytest.mark.parametrize("spec", [
    {"kind": "path"}, {"kind": "path", "target": "equal"}, {"kind": "weights"}, {"kind": "equal", "position": {"numerator": "1", "denominator": "2"}},
    {"kind": "path", "target": "custom", "position": {"numerator": "1", "denominator": "2"}},
    {"kind": "path", "target": "equal", "position": {"numerator": "-1", "denominator": "2"}},
    {"kind": "path", "target": "equal", "position": {"numerator": "1", "denominator": "2"}, "weights": {"s01": {"numerator": "1", "denominator": "1"}}},
    {"kind": "weights", "weights": {"s01": 0.5, "s02": 0.5}},
])
def test_invalid_shapes(spec):
    with pytest.raises(ValidationError):
        ScenarioSpec.model_validate(spec)


def test_position_past_the_target_is_refused():
    with pytest.raises(RowproofError) as err:
        resolve_scenario(make_dataset(CAMPAIGN), plan(), path(Fraction(33, 32)))
    assert err.value.code == "invalid_position"


def test_unavailable_without_common_support_or_denominators():
    rows = [("A", "x", 5, 10), ("A", "y", 5, 10), ("B", "x", 2, 10)]
    an = analyze(make_dataset(rows), plan(), path(Fraction(1, 2)))
    assert an.path is None and an.results["path"].status != "completed"
    counts: Plan = plan(metric="event_count")
    an = analyze(make_dataset(CAMPAIGN), counts, path(Fraction(1, 2)))
    assert an.path is None and an.results["path"].status != "completed"
