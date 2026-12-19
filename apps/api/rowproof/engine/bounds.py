"""Exact extremes of the gap A - B when both groups share one mix of strata.

Give every stratum the floor f. The remaining mass, 1 - k*f, is free. Putting all of it on the
smallest per-stratum gap gives the minimum, and on the largest gives the maximum. Every value
in between is reachable by blending those two mixes, so the interval is complete.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

Pair = tuple[Fraction, Fraction]


@dataclass(frozen=True)
class Endpoint:
    weights: dict[str, Fraction]
    a: Fraction
    b: Fraction
    extreme: str
    equivalent: tuple[str, ...]

    @property
    def gap(self) -> Fraction:
        return self.a - self.b


@dataclass(frozen=True)
class Bounds:
    keys: tuple[str, ...]
    gaps: dict[str, Fraction]
    floor: Fraction
    free: Fraction
    lower: Endpoint
    upper: Endpoint
    tie: dict[str, Fraction] | None
    every_mix_ties: bool
    critical_lower: Fraction | None
    critical_upper: Fraction | None

    @property
    def capabilities(self) -> dict[str, bool]:
        lo, hi = self.lower.gap, self.upper.gap
        return {
            "can_be_lower": lo < 0,
            "must_be_lower": hi < 0,
            "can_be_higher": hi > 0,
            "must_be_higher": lo > 0,
            "can_tie": lo <= 0 <= hi,
        }

    def answer(self, scope: str, operator: str) -> tuple[bool, str]:
        """(holds, deciding endpoint). The endpoint is the witness, counterexample or blocking bound."""
        favourable, adverse = ("lower", "upper") if operator == "lt" else ("upper", "lower")
        endpoint = favourable if scope == "exists_shared" else adverse
        gap = getattr(self, endpoint).gap
        return (gap < 0 if operator == "lt" else gap > 0), endpoint


def mix_value(weights: Mapping[str, Fraction], rates: Mapping[str, Pair], side: int) -> Fraction:
    return sum((weights[k] * rates[k][side] for k in weights), Fraction(0))


def _critical(extreme: Fraction, total: Fraction, k: int) -> Fraction | None:
    """The floor at which this endpoint ties, when it lies inside (0, 1/k]."""
    slope = k * extreme - total
    if slope == 0:
        return None
    floor = extreme / slope
    return floor if 0 < floor <= Fraction(1, k) else None


def common_mix_bounds(rates: Mapping[str, Pair], floor: Fraction) -> Bounds:
    keys, k = tuple(rates), len(rates)
    if k < 2:
        raise ValueError("a shared mix needs at least two strata")
    if not isinstance(floor, Fraction) or not 0 <= floor <= Fraction(1, k):
        raise ValueError("infeasible minimum share")
    gaps = {s: a - b for s, (a, b) in rates.items()}
    total, free = sum(gaps.values(), Fraction(0)), 1 - k * floor

    def endpoint(target: Fraction) -> Endpoint:
        tied = tuple(s for s in keys if gaps[s] == target)
        weights = {s: floor + (free if s == tied[0] else 0) for s in keys}
        result = Endpoint(weights, mix_value(weights, rates, 0), mix_value(weights, rates, 1), tied[0], tied)
        # Reconstruct before anyone can display it.
        if sum(weights.values()) != 1 or min(weights.values()) < floor:
            raise ArithmeticError("infeasible endpoint")
        if result.gap != floor * total + free * target:
            raise ArithmeticError("endpoint does not reproduce its bound")
        return result

    lower, upper = endpoint(min(gaps.values())), endpoint(max(gaps.values()))
    lo, hi = lower.gap, upper.gap
    tie = None
    if lo <= 0 <= hi:
        share = hi / (hi - lo) if lo < hi else Fraction(1)
        tie = {s: share * lower.weights[s] + (1 - share) * upper.weights[s] for s in keys}
        if sum(tie[s] * gaps[s] for s in keys) != 0:
            raise ArithmeticError("tie mix does not tie")
    return Bounds(
        keys, gaps, floor, free, lower, upper, tie, lo == hi == 0,
        _critical(min(gaps.values()), total, k), _critical(max(gaps.values()), total, k),
    )
