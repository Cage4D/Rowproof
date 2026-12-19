"""The bound engine against an independent oracle and brute force enumeration."""

import random
from fractions import Fraction as F

import pytest
from reference_bounds import common_bounds
from rowproof.engine.bounds import common_mix_bounds


def grid(k, minimum, remaining):
    if k == 1:
        if remaining >= minimum:
            yield (remaining,)
        return
    for share in range(minimum, remaining - (k - 1) * minimum + 1):
        for rest in grid(k - 1, minimum, remaining - share):
            yield (share, *rest)


def table(rng, k, top=10_000):
    rows = {}
    for i in range(k):
        total = rng.randint(1, top)
        rows[f"s{i}"] = (rng.randint(0, total), total)
    return rows


def rates(a, b):
    return {s: (F(*a[s]), F(*b[s])) for s in a}


def test_matches_oracle_and_exhaustive_grid():
    rng = random.Random(12182026)
    checked = 0
    for _ in range(1000):
        k = rng.randint(2, 5)
        a, b = table(rng, k), table(rng, k)
        minimum = rng.randint(0, 10 // k)
        floor = F(minimum, 10)
        got = common_mix_bounds(rates(a, b), floor)
        (lo, lo_w), (hi, hi_w) = common_bounds(a, b, floor)
        assert (got.lower.gap, got.upper.gap, got.lower.weights, got.upper.weights) == (lo, hi, lo_w, hi_w)
        gaps = [got.gaps[s] for s in got.keys]
        values = [sum(c * g for c, g in zip(mix, gaps)) / 10 for mix in grid(k, minimum, 10)]
        checked += len(values)
        assert (min(values), max(values)) == (got.lower.gap, got.upper.gap)
        swapped = common_mix_bounds(rates(b, a), floor)
        assert (swapped.lower.gap, swapped.upper.gap) == (-got.upper.gap, -got.lower.gap)
        wide = common_mix_bounds(rates(a, b), F(0))
        assert wide.lower.gap <= got.lower.gap <= got.upper.gap <= wide.upper.gap
        for critical, end in ((wide.critical_lower, "lower"), (wide.critical_upper, "upper")):
            if critical is not None:
                assert getattr(common_mix_bounds(rates(a, b), critical), end).gap == 0
    assert checked > 100_000


def gap_table(*gaps):
    return {f"s{i}": (F(1, 2) + g, F(1, 2)) for i, g in enumerate(gaps)}


@pytest.mark.parametrize(
    ("gaps", "expected"),
    [
        ((F(0), F(0)), {"can_tie"}),
        ((F(0), F(1, 4)), {"can_tie", "can_be_higher"}),
        ((F(-1, 4), F(0)), {"can_tie", "can_be_lower"}),
        ((F(1, 4), F(1, 4)), {"can_be_higher", "must_be_higher"}),
        ((F(-1, 4), F(1, 4)), {"can_tie", "can_be_lower", "can_be_higher"}),
    ],
)
def test_g29_strict_existential_and_tie_predicates(gaps, expected):
    b = common_mix_bounds(gap_table(*gaps), F(0))
    assert {k for k, v in b.capabilities.items() if v} == expected
    assert (b.tie is not None) == ("can_tie" in expected)
    assert b.every_mix_ties == (not any(gaps))


def test_equivalent_extremes_are_all_listed():
    b = common_mix_bounds(gap_table(F(1, 4), F(1, 10), F(1, 10)), F(0))
    assert b.lower.extreme == "s1" and b.lower.equivalent == ("s1", "s2")


@pytest.mark.parametrize("floor", [F(-1, 10), F(1, 3), 0.1])
def test_infeasible_or_inexact_floor(floor):
    with pytest.raises(ValueError):
        common_mix_bounds(gap_table(F(0), F(1, 4), F(1, 5), F(1, 6)), floor)
