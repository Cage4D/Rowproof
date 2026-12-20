"""Turn exact comparisons into four separate fields: observed, claim, findings and coverage."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from ..canonical import decimals_for, fixed, number_word
from ..schemas import Plan
from .provenance import display
from .wording import breakdown_text, direction_word, every_text, group_label, join, percent_text

if TYPE_CHECKING:
    from .checks import Analysis


def direction(gap: Fraction | None) -> str:
    if gap is None:
        return "undefined"
    return "lower" if gap < 0 else "higher" if gap > 0 else "tied"


OPPOSITE = {"lower": "higher", "higher": "lower"}


@dataclass(frozen=True)
class Claim:
    status: str  # supported, contradicted, descriptive_only, insufficient_data
    reason_code: str
    reason: str
    possibility: str | None = None
    counterexample: str | None = None  # a stratum key or a bound endpoint
    witness: str | None = None
    fact_ids: tuple[str, ...] = ()
    magnitude: dict | None = None

    def core(self) -> dict:
        return {
            "status": self.status,
            "reason_code": self.reason_code,
            "possibility": self.possibility,
            "counterexample": self.counterexample,
            "witness": self.witness,
            "magnitude": {k: self.magnitude[k] for k in ("direction_holds", "size_holds", "actual")}
            if self.magnitude
            else None,
        }

    def dump(self) -> dict:
        return {**self.core(), "reason": self.reason, "fact_ids": list(self.fact_ids), "magnitude": self.magnitude}


def magnitude_result(plan: Plan, a: Fraction, b: Fraction) -> dict:
    """Compare the stated size with the exact one. Rounding never rescues the wrong direction."""
    stated = plan.magnitude
    if stated is None:
        raise ValueError("no magnitude")
    toward = b - a if plan.operator == "lt" else a - b
    actual = 100 * toward / b if stated.kind == "relative_percent" else 100 * toward
    size = {
        "rounded": lambda: Fraction(fixed(actual, stated.decimals)) == stated.fraction(),
        "exact": lambda: actual == stated.fraction(),
        "at_least": lambda: actual >= stated.fraction(),
        "at_most": lambda: actual <= stated.fraction(),
    }[stated.comparator]()
    unit = "%" if stated.kind == "relative_percent" else " percentage points"
    # Do not display a failed exact or threshold check as equal to the stated size.
    digits = decimals_for([actual, stated.fraction()], keep_nonzero=True, start=max(4, stated.decimals))
    return {
        "direction_holds": toward > 0,
        "size_holds": size,
        "actual": {"numerator": str(actual.numerator), "denominator": str(actual.denominator)},
        "stated": stated.model_dump(mode="json"),
        "actual_display": f"{fixed(actual, digits)}{unit}",
        "rounded_to": stated.decimals if stated.comparator == "rounded" else None,
    }


def judge(an: Analysis) -> Claim:
    plan = an.plan
    if an.baseline_gap is None:
        return Claim("insufficient_data", "baseline_undefined", "An overall value could not be computed for both groups.")
    if plan.operator == "compare":
        return Claim(
            "descriptive_only", "neutral_question", "The question asks for a comparison and does not assert a direction.",
            fact_ids=an.observed_ids,
        )
    if plan.scope == "overall":
        return _overall(an)
    if plan.scope == "every_stratum":
        return _every_stratum(an)
    return _shared(an)


def _overall(an: Analysis) -> Claim:
    plan, m = an.plan, an.manifest
    facts: tuple[str, ...] = an.observed_ids
    wanted, actual = direction_word(plan.operator), direction(an.baseline_gap)
    if plan.magnitude is not None:
        if plan.magnitude.kind == "relative_percent" and an.value_b == 0:
            return Claim(
                "insufficient_data", "zero_reference",
                f"{group_label(m, plan.group_b)} has a rate of zero, so a relative percentage is undefined.", fact_ids=facts,
            )
        result = magnitude_result(plan, an.value_a, an.value_b)  # type: ignore[arg-type]
        if plan.magnitude.kind == "relative_percent":
            facts += ("observed.relative",)
        if not result["direction_holds"]:
            return Claim("contradicted", "wrong_direction", f"The observed direction is {actual}, not {wanted}.",
                         fact_ids=facts, magnitude=result)
        if not result["size_holds"]:
            return Claim("contradicted", "wrong_magnitude",
                         f"The direction holds, but the stated size does not. The actual figure is {result['actual_display']}.",
                         fact_ids=facts, magnitude=result)
        return Claim("supported", "magnitude_holds", f"The direction and size both hold. The actual figure is {result['actual_display']}.",
                     fact_ids=facts, magnitude=result)
    if actual == wanted:
        return Claim("supported", "direction_holds", "The overall values agree with the claim.", fact_ids=facts)
    if actual == "tied":
        return Claim("contradicted", "tied", f"The overall values are exactly equal, so neither is strictly {wanted}.", fact_ids=facts)
    return Claim("contradicted", "wrong_direction", f"The observed direction is {actual}, not {wanted}.", fact_ids=facts)


def _every_stratum(an: Analysis) -> Claim:
    plan, m = an.plan, an.manifest
    wanted = direction_word(plan.operator)
    if an.strata is None:
        return Claim("insufficient_data", "check_failed", "The subgroup comparison did not finish.")
    signs = an.directions()
    prefix = an.by

    def evidence(*ids: str) -> tuple[str, ...]:
        # With one level in scope there is no breakdown. The overall facts are that level's facts.
        return ids if all(i in an.facts for i in ids) else an.observed_ids

    failing = [s for s, d in signs.items() if d != wanted]
    if failing:
        # One valid counterexample settles an "every" claim, whatever else is missing.
        first = m.stratum.by_value(failing[0])
        count = number_word(len(failing)).capitalize()
        return Claim(
            "contradicted", "counterexample",
            f"{count} of {number_word(len(signs))} {m.stratum.noun_plural} contradict it, starting with {first.label}.",
            counterexample=first.key,
            fact_ids=evidence(*(f"{prefix}.{first.key}.{x}" for x in (f"a.{an.leaf}", f"b.{an.leaf}", "gap"))),
        )
    if an.uncovered() or len(signs) < 2:
        why = "only one is in scope" if not an.uncovered() else f"{join([c.label for c in an.uncovered()])} cannot be compared"
        return Claim("insufficient_data", "incomplete_coverage",
                     f"This cannot be established {every_text(m)} because {why}.", fact_ids=evidence(f"{prefix}.comparable"))
    return Claim("supported", "all_strata_agree", f"The direction holds {every_text(m)} in scope.",
                 fact_ids=evidence(*(f"{prefix}.{m.stratum.by_value(s).key}.gap" for s in signs)))


def _shared(an: Analysis) -> Claim:
    plan, m = an.plan, an.manifest
    if an.bounds is None:
        return Claim("insufficient_data", "incomplete_coverage", "The shared-mix question needs complete coverage.",
                     possibility="unresolved" if plan.scope == "exists_shared" else None)
    holds, endpoint = an.bounds.answer(plan.scope, plan.operator)
    gap = getattr(an.bounds, endpoint).gap
    shown = display(gap, "percentage_points")
    facts = (f"bounds.{endpoint}.gap", f"bounds.{endpoint}.a.rate", f"bounds.{endpoint}.b.rate", "bounds.floor")
    floor = an.bounds.floor
    family = f"every shared {m.stratum.noun} mix" + (f" with at least {percent_text(floor)} each" if floor else "")
    a, word = group_label(m, plan.group_a), direction_word(plan.operator)
    if plan.scope == "exists_shared":
        if holds:
            return Claim("supported", "witness_found", f"Yes. At least one allowed mix puts {a} {word}, with a gap of {shown}.",
                         possibility="possible", witness=endpoint, fact_ids=facts)
        return Claim("contradicted", "blocked_by_bound",
                     f"No. Across {family}, the most favorable gap for {a} is {shown}.",
                     possibility="impossible", counterexample=endpoint, fact_ids=facts)
    if holds:
        return Claim("supported", "bound_proves_all", f"Yes. Across {family}, the least favorable gap for {a} is {shown}.",
                     witness=endpoint, fact_ids=facts)
    return Claim("contradicted", "counterexample_mix", f"No. An allowed mix gives {a} a gap of {shown}.",
                 counterexample=endpoint, fact_ids=facts)


# --- sensitivity findings --------------------------------------------------------------------

def _every(count: int) -> str:
    return "both" if count == 2 else f"all {number_word(count)}"


FAMILY = {"complete_subgroup_reversal": 0, "common_mix_flip": 1, "mixed_directions": 2,
          "single_exclusion_flip": 3, "direction_preserved": 4}


@dataclass(frozen=True)
class Finding:
    id: str
    kind: str
    title: str
    change: Fraction
    fact_ids: tuple[str, ...]

    def dump(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title, "fact_ids": list(self.fact_ids)}


def findings(an: Analysis) -> list[Finding]:
    plan, m, out = an.plan, an.manifest, []
    base = direction(an.baseline_gap)
    if base in ("tied", "undefined") or an.baseline_gap is None:
        return []
    is_rate = an.metric.kind == "rate"
    gap, opposite = an.baseline_gap, OPPOSITE[base]
    other_group = plan.group_b
    noun = m.stratum
    signs = an.directions() if an.strata is not None else {}

    if an.is_complete_reversal():
        out.append(Finding(
            "finding.reversal", "complete_subgroup_reversal",
            f"{group_label(m, other_group)} had the {base} {an.metric.label} {noun.preposition} {_every(len(signs))} {noun.noun_plural}.",
            max(abs(an.stratum_gap(s) - gap) for s in signs),  # type: ignore[operator]
            (f"{an.by}.opposite", f"{an.by}.comparable"),
        ))
    elif len(signs) >= 2 and len({d for d in signs.values() if d != "tied"}) == 2:
        out.append(Finding("finding.mixed", "mixed_directions", breakdown_text(m, plan, signs), Fraction(0),
                           (f"{an.by}.same", f"{an.by}.opposite", f"{an.by}.tied")))

    if is_rate:
        for name, label in (("pooled", "pooled"), ("equal", "equal")):
            mix = an.mixes.get(name)
            if mix is not None and direction(mix[0] - mix[1]) == opposite:
                new = mix[0] - mix[1]
                out.append(Finding(f"finding.mix_{name}", "common_mix_flip",
                                   f"With the same {label} {noun.noun} weights, {group_label(m, other_group)} would have the {base} {an.metric.label}.",
                                   abs(new - gap), (f"mix.{name}.a.rate", f"mix.{name}.b.rate", f"mix.{name}.gap")))
        if an.bounds is not None:
            lo, hi = an.bounds.lower.gap, an.bounds.upper.gap
            if (opposite == "higher" and lo > 0) or (opposite == "lower" and hi < 0):
                out.append(Finding("finding.mix_bounds", "common_mix_flip",
                                   f"No allowed shared {noun.noun} mix keeps the overall ranking. "
                                   f"The gap stays between {display(lo, 'percentage_points')} and {display(hi, 'percentage_points')}.",
                                   max(abs(lo - gap), abs(hi - gap)), ("bounds.lower.gap", "bounds.upper.gap")))

    for value, new in an.omissions.items():
        if new is not None and direction(new) == opposite:
            c = noun.by_value(value)
            out.append(Finding(f"finding.omit.{c.key}", "single_exclusion_flip",
                               f"Leaving out {c.label} changes the ranking.", abs(new - gap), (f"omit.{c.key}.gap",)))

    compared = [c for c in an.results.values() if c.status == "completed" and c.compares]
    if not out and compared and not any(d in ("tied", opposite) for d in signs.values()):
        out.append(Finding("finding.preserved", "direction_preserved",
                           f"The direction held in every completed comparison ({len(compared)} of {len(compared)}).",
                           Fraction(0), ("observed.gap",)))
    # For observed populations, qualify the headline with the actual subgroup split first.
    # A question about shared weights still leads with the relevant weighting result.
    priority = {**FAMILY, "mixed_directions": 0} if plan.scope in ("overall", "every_stratum") else FAMILY
    return sorted(out, key=lambda f: (priority[f.kind], -f.change, f.id))


def headline(an: Analysis, claim: Claim) -> str:
    scope = an.plan.scope
    if claim.possibility == "possible":
        return "Yes, it can happen."
    if claim.possibility == "impossible":
        return "No allowed mix does it."
    if claim.status == "insufficient_data":
        return "Not enough data to decide."
    if scope == "every_shared":
        return "Yes, under every allowed mix." if claim.status == "supported" else "Not under every allowed mix."
    where = "overall" if scope == "overall" else every_text(an.manifest)
    if claim.status == "descriptive_only":
        a, b = group_label(an.manifest, an.plan.group_a), group_label(an.manifest, an.plan.group_b)
        base = direction(an.baseline_gap)
        return f"{a} and {b} tied overall." if base == "tied" else f"{a} was {base} overall."
    return f"{'Supported' if claim.status == 'supported' else 'Not supported'} {where}."
