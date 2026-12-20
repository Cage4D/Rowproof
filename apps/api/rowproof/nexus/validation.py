"""Nothing a model returns is used until it passes these checks."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from ..errors import RowproofError
from ..language import (
    UNNAMED,
    ChallengeReading,
    Issue,
    Reading,
    challenge_conflicts,
    conflicts,
    interpret,
    needs_rewrite,
)
from ..registry import Dataset, apply_change, omission_filter, validate_plan
from ..schemas import Change, Filter, Magnitude, Plan, Rational, Strict


class Rejected(Exception):
    """The reply is unusable. The code is a short label safe to store; reasons are safe to send back for one retry."""

    def __init__(self, code: str, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.code = code
        self.reasons = reasons


def parse_json(text: str) -> dict:
    """One JSON object, allowing a reasoning preamble or a code fence around it."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    start = text.find("{")
    if start < 0:
        raise Rejected("no_json", ["the reply contained no JSON object"])
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:])
    except (ValueError, RecursionError) as exc:
        raise Rejected("invalid_json", ["the reply was not valid JSON"]) from exc
    if not isinstance(value, dict):
        raise Rejected("not_object", ["the reply was not a JSON object"])
    return value


class _ModelMapping(Strict):
    kind: Literal["mapping"]
    group: str | None
    stratum: str | None
    events: str | None
    total: str | None


def check_columns(raw: dict, known: set[str], counts: set[str]) -> dict[str, str | None]:
    """A suggested mapping can only name columns that exist, once each, with counts where counts belong."""
    try:
        found = _ModelMapping.model_validate(raw).model_dump(exclude={"kind"})
    except ValidationError as exc:
        raise Rejected("invalid_mapping", [_explain(exc)]) from exc
    chosen = [v for v in found.values() if v is not None]
    if set(chosen) - known:
        raise Rejected("unknown_columns", ["use only the column letters that were listed"])
    if len(set(chosen)) != len(chosen):
        raise Rejected("duplicate_columns", ["each column can be used once"])
    if {found["events"], found["total"]} - {None} - counts:
        raise Rejected("non_count_columns", ["events and total must be columns of whole numbers"])
    return found


class _ModelPlan(Strict):
    group_a: str
    group_b: str
    metric: str
    operator: Literal["lt", "gt", "compare"]
    scope: Literal["overall", "every_stratum", "exists_shared", "every_shared"]
    include: list[str] | None = None
    exclude: str | None = None
    magnitude: Magnitude | None = None
    minimum_share: Rational | None = None


def _build_plan(raw: object, dataset: Dataset) -> Plan:
    """Only listed values survive. The server fills in the dataset and column names itself."""
    p, m = _ModelPlan.model_validate(raw), dataset.manifest
    if p.include and p.exclude:
        raise ValueError("include and exclude cannot be combined")
    filters = [Filter(column=m.stratum.column, op="eq" if len(p.include) == 1 else "in", values=p.include)] if p.include else []
    plan = Plan(dataset_id=m.dataset_id, dimension=m.group.column, stratify_by=m.stratum.column, group_a=p.group_a, group_b=p.group_b,
                metric=p.metric, operator=p.operator, scope=p.scope, filters=filters, magnitude=p.magnitude, minimum_share=p.minimum_share)
    if p.exclude:
        plan = plan.replace(filters=[omission_filter(dataset, plan, p.exclude)])
    return validate_plan(plan, dataset)


def _explain(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors(include_input=False, include_url=False)[0]
        return f"{'.'.join(map(str, first['loc']))}: {first['msg']}"
    return str(exc)


@dataclass(frozen=True)
class Resolution:
    """What interpretation settled on: one plan, or a question with plans to pick from."""

    plan: Plan | None
    issues: list[Issue]
    options: list[Plan]
    bindings: list[dict]


def _bindings(raw: object, claim: str) -> list[dict]:
    """Keep only phrases that are literally in the claim."""
    out = []
    for item in raw[:20] if isinstance(raw, list) else []:
        if isinstance(item, dict) and isinstance(item.get("text"), str) and isinstance(item.get("field"), str) and item["text"].strip():
            at = claim.lower().find(item["text"].lower())
            if at >= 0 and len(item["field"]) <= 40:
                out.append({"field": item["field"], "start": at, "end": at + len(item["text"]), "text": claim[at : at + len(item["text"])]})
    return out


def _invents_direction(plan: Plan, issues: list[Issue]) -> bool:
    """When a named group is unknown, nobody claimed anything about the ones that do exist."""
    return plan.operator != "compare" and any(i.code in UNNAMED for i in issues)


def _anchored_scope(raw: dict, claim: str, reading: Reading, plan: Plan, extra: list[Issue]) -> bool:
    """Permit a new reading of an idiom as a choice, never as an automatic verdict.

    The only permissible conflict is with the implicit pooled default. A literal
    phrase must support the proposed scope. No numbers, filters or units can move.
    """
    if reading.scopes or not reading.subject or not reading.reference or reading.magnitude is not None:
        return False
    if {i.code for i in extra} != {"scope_mismatch"} or plan.scope == "overall":
        return False
    if not reading.issues or any(i.code not in {"unbound_phrase", "modal_wording", "missing_direction"}
                                 for i in reading.issues):
        return False
    if re.search(r"\b(overall|pooled|combined|aggregate|altogether|in total)\b", claim, re.I):
        return False
    return any(b["field"] == "scope" and len(b["text"].strip()) >= 4 for b in _bindings(raw.get("bindings"), claim))


def check_interpretation(raw: dict, claim: str, dataset: Dataset, reading: Reading) -> Resolution:
    local = interpret(reading, dataset)
    if needs_rewrite(local.issues):
        raise Rejected("unsupported_request", ["the requested measure or interval cannot be checked"])
    if raw.get("kind") == "plan":
        try:
            plan = _build_plan(raw.get("plan"), dataset)
        except (ValueError, RowproofError) as exc:
            raise Rejected("invalid_plan", [_explain(exc)]) from exc
        found = conflicts(reading, plan, dataset)
        if not found and not local.issues:
            return Resolution(plan, [], [], _bindings(raw.get("bindings"), claim))
        if local.issues:
            # The words themselves are unclear. The model's reading becomes an option, never the answer.
            extra = [i for i in found if i not in reading.issues]
            if _invents_direction(plan, local.issues) or (extra and not _anchored_scope(raw, claim, reading, plan, extra)):
                return Resolution(None, local.issues, local.options, [])
            options = [plan] + [p for p in local.options if p != plan]
            return Resolution(None, local.issues, options[:6], _bindings(raw.get("bindings"), claim))
        raise Rejected("plan_conflict", [i.message for i in found])
    if raw.get("kind") == "clarify":
        options = []
        for item in raw.get("candidates") or [] if isinstance(raw.get("candidates") or [], list) else []:
            try:
                options.append(_build_plan(item, dataset))
            except (ValueError, RowproofError):
                continue
        options = [p for p in options if not _invents_direction(p, local.issues)
                   and not [i for i in conflicts(reading, p, dataset) if i not in reading.issues]]
        options += [p for p in ([local.plan] if local.plan else local.options) if p not in options]
        issues = local.issues or [Issue("needs_confirmation", "Confirm the comparison you mean.")]
        return Resolution(None, issues, options[:6], [])
    raise Rejected("invalid_kind", ["kind must be plan or clarify"])


def check_challenge(raw: dict, dataset: Dataset, base: Plan, revision: int, reading: Reading, local: ChallengeReading) -> ChallengeReading:
    if needs_rewrite(local.issues):
        return local
    if raw.get("kind") == "clarify":
        issues = local.issues or [Issue("needs_confirmation", "Confirm the change you mean.")]
        return ChallengeReading(None, issues, local.options or ([local.change] if local.change else []))
    if raw.get("kind") != "challenge" or set(raw) - {"kind", "base_revision", "change"}:
        raise Rejected("invalid_kind", ["kind must be challenge or clarify, with no extra fields"])
    if raw.get("base_revision") != revision:
        raise Rejected("stale_revision", [f"base_revision must be {revision}"])
    try:
        change = Change.model_validate(raw.get("change"))
        if change.drop_magnitude:
            raise ValueError("a stated size can only be dropped by the reader")
        after = apply_change(dataset, base, change)
    except (ValueError, RowproofError) as exc:
        if isinstance(exc, RowproofError) and exc.code == "magnitude_would_be_dropped" and local.issues:
            return local
        raise Rejected("invalid_change", [_explain(exc)]) from exc
    # A model may fill an unresolved slot. It must not replace a known
    # constraint with a different question just because another phrase was unclear.
    blockers = {"changes_metric", "causal", "multiple_omissions", "unsupported_precision", "challenge_magnitude",
                "unknown_period", "wrong_level_count", "combined_change", "multiple_assertions", "negative_number"}
    if any(issue.code in blockers for issue in local.issues):
        return local
    if local.issues:
        if reading.omit is not None and change.omit_stratum != reading.omit:
            return local
        if change.omit_stratum is not None and reading.omit is None:
            named = [binding for binding in reading.bindings if binding["field"] == "filter"]
            level = dataset.manifest.stratum.by_value(change.omit_stratum)
            aliases = {text.casefold() for text in (level.label, level.value, *level.aliases)}
            if not named or any(binding["text"].casefold() not in aliases for binding in named):
                return local
        if reading.scopes and after.scope not in reading.scopes:
            return local
        if reading.floor is not None and (after.minimum_share is None or after.minimum_share.fraction() != reading.floor):
            return local
        if reading.floor is None and after.minimum_share is not None and after.minimum_share.fraction() and after.minimum_share != base.minimum_share:
            return local
        # Keep a genuine either/or ambiguity open. A request referring to the
        # other side may change direction only when the words allow it.
        if reading.operator:
            operator = reading.operator
            if reading.subject == base.group_b:
                operator = {"lt": "gt", "gt": "lt"}.get(operator, operator)
            if after.operator != operator:
                return local
        if after == base or any(i.code in {"ambiguous_any", "unknown_name", "changed_direction"} for i in local.issues):
            return local
        remaining = [o for o in local.options if apply_change(dataset, base, o) != after]
        return ChallengeReading(None, local.issues, [change, *remaining][:6])
    problems = challenge_conflicts(local, reading, change, dataset, base)
    if problems:
        raise Rejected("change_conflict", [i.message for i in problems])
    return ChallengeReading(change, [], [])


def check_repair(raw: dict, candidates: list[dict]) -> str:
    """Return the chosen id, if every binding the model echoed matches that candidate."""
    if raw.get("kind") != "repair" or set(raw) - {"kind", "candidate_id", "template_ids", "changed_fields", "scope_change", "slots"}:
        raise Rejected("invalid_kind", ["kind must be repair, with no extra fields"])
    chosen = next((c for c in candidates if c["id"] == raw.get("candidate_id")), None)
    if chosen is None:
        raise Rejected("unknown_candidate", ["candidate_id is not in the list"])
    expected = {
        "template_ids": [c["template_id"] for c in chosen["clauses"]],
        "changed_fields": sorted({f["field"] for f in chosen["changed_fields"]}),
        "scope_change": chosen["scope_change"],
    }
    given = {**raw, "changed_fields": sorted(x for x in raw.get("changed_fields") or [] if isinstance(x, str))}
    wrong = [k for k, v in expected.items() if given.get(k) != v]
    slots = raw.get("slots")
    known = [set(c["fact_ids"]) for c in chosen["clauses"]]
    ok = isinstance(slots, list) and len(slots) == len(known) and all(
        isinstance(s, dict) and s.get("clause") == i and isinstance(s.get("fact_ids"), list) and s["fact_ids"]
        and all(isinstance(f, str) and f in known[i] for f in s["fact_ids"]) for i, s in enumerate(slots))
    if not ok:
        wrong.append("slots")
    if wrong:
        raise Rejected("candidate_mismatch", [f"{', '.join(wrong)} did not match the chosen candidate"])
    return chosen["id"]
