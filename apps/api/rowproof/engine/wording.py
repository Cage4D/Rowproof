"""Every sentence that carries a result. Text is rendered from typed fields, never parsed back."""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from ..canonical import number_word
from ..registry import Manifest, strata_in_scope
from ..schemas import Plan


def join(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def percent_text(share: Fraction) -> str:
    """Exact when it terminates within four decimals, otherwise the fraction with an approximation."""
    scaled = share * 100
    for places in range(5):
        if (scaled * 10**places).denominator == 1:
            digits = str((scaled * 10**places).numerator).rjust(places + 1, "0")
            return (f"{digits[:-places]}.{digits[-places:]}" if places else digits) + "%"
    approx = (scaled * 100 + Fraction(1, 2)).__floor__()
    return f"{share.numerator}/{share.denominator} (about {approx // 100}.{approx % 100:02d}%)"


def filter_text(m: Manifest, plan: Plan) -> str:
    if not plan.filters:
        return ""
    chosen = plan.filters[0]
    if chosen.exclusion:
        omitted = [c.label for c in m.stratum.categories if c.value not in chosen.values]
        return f" (excluding {join(omitted)})"
    return f" ({join([m.stratum.by_value(v).label for v in chosen.values])} only)"


def every_text(m: Manifest) -> str:
    return f"{m.stratum.preposition} every {m.stratum.noun}"


def direction_word(operator: str) -> str:
    return "lower" if operator == "lt" else "higher"


def group_label(m: Manifest, value: str) -> str:
    return m.group.by_value(value).label


def _article(phrase: str) -> str:
    number = phrase.split(".")[0].split("%")[0].split(" ")[0]
    vowel = phrase[:1] in "aeiou" or number in ("11", "18") or number.startswith("8")
    return f"{'an' if vowel else 'a'} {phrase}"


def _rounding(places: int) -> str:
    if places == 0:
        return "rounded to the nearest whole number"
    return f"rounded to {number_word(places)} decimal place{'s' if places > 1 else ''}"


def assertion_text(m: Manifest, plan: Plan) -> str:
    """The normalized claim, without a closing full stop."""
    metric = m.metrics[plan.metric]
    a, b = group_label(m, plan.group_a), group_label(m, plan.group_b)
    where = "overall" if plan.scope == "overall" else every_text(m)
    suffix = filter_text(m, plan)
    if plan.operator == "compare":
        noun = metric.label if metric.kind == "rate" else f"number of {metric.label}"
        return f"How {a} and {b} compare on {noun} {where}{suffix}"
    word = direction_word(plan.operator)
    if metric.kind == "count":
        return f"{a} had {'fewer' if plan.operator == 'lt' else 'more'} {metric.label} than {b} {where}{suffix}"
    if plan.minimum_share is not None:
        verb, mix = ("could have", "at least one") if plan.scope == "exists_shared" else ("would have", "every")
        floor = plan.minimum_share.fraction()
        least = f" with at least {percent_text(floor)} for each {m.stratum.noun}" if floor else ""
        return f"{a} {verb} a {word} {metric.label} than {b} under {mix} shared {m.stratum.noun} mix{least}{suffix}"
    if plan.magnitude is None:
        return f"{a} had a {word} {metric.label} than {b} {where}{suffix}"
    g = plan.magnitude
    lead = {"rounded": "", "exact": "exactly ", "at_least": "at least ", "at_most": "at most "}[g.comparator]
    note = f", {_rounding(g.decimals)}" if g.comparator == "rounded" else ""
    if g.kind == "relative_percent":
        body = f"{a} had {_article(f'{lead}{g.value}% {word}')} {metric.label} than {b}"
    else:
        body = f"{a} had a {metric.label} {lead}{g.value} percentage points {word} than {b}"
    return f"{body} {where}{suffix}{note}"


def breakdown_text(m: Manifest, plan: Plan, directions: dict[str, str]) -> str:
    """Which group led in which stratum. `directions` maps stratum value to lower/higher/tied for A."""
    metric = m.metrics[plan.metric]
    unit = "rate" if metric.kind == "rate" else "count"
    parts = []
    for group, wanted in ((plan.group_a, "higher"), (plan.group_b, "lower")):
        led = [m.stratum.by_value(s).label for s, d in directions.items() if d == wanted]
        if led:
            parts.append(f"{group_label(m, group)} had the higher {unit} {m.stratum.preposition} {join(led)}")
    tied = [m.stratum.by_value(s).label for s, d in directions.items() if d == "tied"]
    if tied:
        parts.append(f"the {unit}s tied {m.stratum.preposition} {join(tied)}")
    return f"By {m.stratum.noun}, {'; '.join(parts)}."


def clause_text(m: Manifest, plan: Plan, template_id: str, directions: dict[str, str] | None, k: int) -> str:
    metric = m.metrics[plan.metric]
    if template_id == "assertion.standard":
        return f"{assertion_text(m, plan)} in this sample."
    a, suffix = group_label(m, plan.group_a), filter_text(m, plan)
    if template_id == "assertion.overall_short":
        if metric.kind == "rate":
            return f"{a} had a {direction_word(plan.operator)} {metric.label} overall in this sample{suffix}."
        return f"{a} had {'fewer' if plan.operator == 'lt' else 'more'} {metric.label} overall in this sample{suffix}."
    if template_id == "qualifier.every_stratum":
        unit = "rate" if metric.kind == "rate" else "count"
        return (
            f"{a} had the {direction_word(plan.operator)} {unit} {m.stratum.preposition} each of the "
            f"{number_word(k)} {m.stratum.noun_plural}."
        )
    if template_id == "qualifier.breakdown" and directions is not None:
        return breakdown_text(m, plan, directions)
    raise ValueError(f"unknown template {template_id}")


def scope_size(dataset, plan: Plan) -> int:
    return len(strata_in_scope(dataset, plan))
