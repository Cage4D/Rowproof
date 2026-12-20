"""A bounded set of typed edits. Each clause is a fresh assertion, recomputed from source.

A candidate only exists if every clause in it is supported. The text is rendered from the typed
clause afterwards, so wording can never carry a fact the engine did not verify.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction

from ..canonical import digest, fixed
from ..errors import RowproofError
from ..registry import Dataset, plan_diff, strata_in_scope, validate_plan
from ..schemas import SHARED_SCOPES, Plan
from .checks import Analysis, evaluate_assertion
from .verdicts import direction, judge, magnitude_result
from .wording import assertion_text, clause_text

REVERSE = {"lt": "gt", "gt": "lt"}


@dataclass(frozen=True)
class Clause:
    kind: str  # assertion or breakdown
    template_id: str
    plan: Plan
    text: str
    fact_ids: tuple[str, ...]
    facts: tuple[dict, ...]  # the exact supporting facts from this clause's own recomputation

    def binding(self) -> dict:
        """The typed meaning. This, and not the sentence, is what gets rechecked."""
        return {"kind": self.kind, "template_id": self.template_id, "plan": self.plan.canonical()}

    def dump(self) -> dict:
        return {**self.binding(), "text": self.text, "fact_ids": list(self.fact_ids), "facts": list(self.facts)}


@dataclass(frozen=True)
class Candidate:
    id: str
    edit: str
    clauses: tuple[Clause, ...]
    changed_fields: tuple[dict, ...]
    scope_change: bool

    @property
    def text(self) -> str:
        return " ".join(c.text for c in self.clauses)

    def dump(self) -> dict:
        return {
            "id": self.id,
            "edit": self.edit,
            "text": self.text,
            "clauses": [c.dump() for c in self.clauses],
            "changed_fields": list(self.changed_fields),
            "scope_change": self.scope_change,
            "adds_qualification": len(self.clauses) > 1,
        }


class ClauseFailed(Exception):
    pass


def build_clause(dataset: Dataset, kind: str, template_id: str, plan: Plan) -> Clause:
    """Recompute and render one clause. Raises ClauseFailed unless the data supports it in full."""
    plan = validate_plan(plan, dataset)
    an = evaluate_assertion(dataset, plan)
    k = len(strata_in_scope(dataset, plan))
    if kind == "breakdown":
        signs = an.directions()
        if template_id != "qualifier.breakdown" or an.uncovered() or len(signs) < 2:
            raise ClauseFailed("the breakdown is incomplete")
        ids = tuple(f"{an.by}.{dataset.manifest.stratum.by_value(s).key}.gap" for s in signs)
        text = clause_text(dataset.manifest, plan, template_id, signs, k)
    elif kind == "assertion" and template_id != "qualifier.breakdown":
        if (template_id == "qualifier.every_stratum") != (plan.scope == "every_stratum") and template_id != "assertion.standard":
            raise ClauseFailed("the template does not fit this assertion")
        if template_id == "assertion.overall_short" and (plan.scope != "overall" or plan.magnitude):
            raise ClauseFailed("the template would hide part of this assertion")
        claim = judge(an)
        if claim.status != "supported":
            raise ClauseFailed(claim.reason)
        ids, text = claim.fact_ids, clause_text(dataset.manifest, plan, template_id, None, k)
    else:
        raise ClauseFailed("unknown clause kind")
    return Clause(kind, template_id, plan, text, ids, tuple(an.facts[i].dump() for i in ids))


def rebuild(dataset: Dataset, binding: dict) -> Clause:
    return build_clause(dataset, binding["kind"], binding["template_id"], Plan.model_validate(binding["plan"]))


def _edits(an: Analysis) -> Iterator[tuple[str, Plan]]:
    """Enumerate allowed edits of one claim. Unsupported ones are filtered out later."""
    plan = an.plan
    if plan.operator == "compare":
        yield "state_direction", plan.replace(operator="lt")
        yield "state_direction", plan.replace(operator="gt")
        return
    reverse = REVERSE[plan.operator]
    yield "as_written", plan
    if plan.scope == "overall" and plan.magnitude:
        for operator in (plan.operator, reverse):
            fixed_size = _true_size(an, plan.replace(operator=operator))
            if fixed_size is not None:
                yield ("replace_magnitude" if operator == plan.operator else "reverse_direction"), fixed_size
            yield "remove_magnitude", plan.replace(operator=operator, magnitude=None)
    elif plan.scope == "overall":
        yield "reverse_direction", plan.replace(operator=reverse)
    elif plan.scope == "every_stratum":
        yield "reverse_direction", plan.replace(operator=reverse)
        yield "narrow_scope", plan.replace(scope="overall")
        yield "narrow_scope", plan.replace(scope="overall", operator=reverse)
    else:
        if plan.scope == "every_shared":
            yield "weaken_to_possible", plan.replace(scope="exists_shared")
            yield "reverse_direction", plan.replace(operator=reverse)
        else:
            yield "state_impossible", plan.replace(scope="every_shared", operator=reverse)
        yield "narrow_scope", plan.replace(scope="overall", minimum_share=None)


def _true_size(an: Analysis, plan: Plan) -> Plan | None:
    """The same kind of magnitude at the true value, at the author's precision where that says something."""
    if an.value_a is None or an.value_b is None or (plan.magnitude.kind == "relative_percent" and an.value_b == 0):  # type: ignore[union-attr]
        return None
    result = magnitude_result(plan, an.value_a, an.value_b)
    if not result["direction_holds"]:
        return None
    actual = Fraction(int(result["actual"]["numerator"]), int(result["actual"]["denominator"]))
    for places in range(plan.magnitude.decimals, 5):  # type: ignore[union-attr]
        value = fixed(actual, places)
        # A tiny reference can produce a relative change beyond the nine-digit
        # literal limit. The supported direction remains available separately.
        if 0 < Fraction(value) < 1_000_000_000:
            size = {"kind": plan.magnitude.kind, "value": value, "comparator": "rounded"}  # type: ignore[union-attr]
            return plan.replace(magnitude=size)
    return None


def _qualification(dataset: Dataset, plan: Plan) -> tuple[str, str, Plan] | None:
    """The strongest subgroup qualification an overall sentence needs, if any."""
    an = evaluate_assertion(dataset, plan)
    signs, base = an.directions(), direction(an.baseline_gap)
    if an.uncovered() or len(signs) < 2 or set(signs.values()) == {base}:
        return None
    every = plan.replace(scope="every_stratum", magnitude=None)
    if an.is_complete_reversal():
        return "assertion", "qualifier.every_stratum", every.replace(group_a=plan.group_b, group_b=plan.group_a)
    return "breakdown", "qualifier.breakdown", every.replace(operator="compare")


def candidates(dataset: Dataset, an: Analysis) -> list[Candidate]:
    original = an.plan
    found: dict[str, tuple[tuple, Candidate]] = {}
    for edit, plan in _edits(an):
        try:
            plan = validate_plan(plan, dataset)
            extra = _qualification(dataset, plan) if plan.scope == "overall" else None
            # The short form drops "than B", so it is only used when the qualifier names B.
            short = extra is not None and extra[1] == "qualifier.every_stratum" and plan.magnitude is None
            clauses = [build_clause(dataset, "assertion", "assertion.overall_short" if short else "assertion.standard", plan)]
            if extra:
                clauses.append(build_clause(dataset, *extra))
        except (ClauseFailed, RowproofError):
            continue
        changed = plan_diff(original, plan)
        # minimum_share only exists on a shared scope, so it moves with the scope as one edit.
        fields = {"scope" if c["field"] == "minimum_share" and plan.scope not in SHARED_SCOPES else c["field"] for c in changed}
        cid = "cand_" + digest([c.binding() for c in clauses])[:16]
        scope_change = "scope" in fields
        candidate = Candidate(cid, edit, tuple(clauses), tuple(changed), scope_change)
        found.setdefault(cid, ((len(fields), scope_change, cid), candidate))
    return [c for _, c in sorted(found.values(), key=lambda pair: pair[0])]


def recheck(dataset: Dataset, bindings: list[dict]) -> tuple[list[Clause], str | None]:
    """Rebuild every clause from source. Returns the clauses, or a reason the copy is not checked."""
    try:
        return [rebuild(dataset, b) for b in bindings], None
    except (ClauseFailed, RowproofError, ValueError, KeyError) as exc:
        return [], str(exc)


def original_text(dataset: Dataset, plan: Plan) -> str:
    return f"{assertion_text(dataset.manifest, plan)}{'?' if plan.operator == 'compare' else '.'}"


__all__ = ["Candidate", "Clause", "candidates", "original_text", "rebuild", "recheck"]
