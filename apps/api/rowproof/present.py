"""Shape an analysis for the client. Every number carries the fact id it came from."""

from __future__ import annotations

from .engine import verdicts
from .engine.checks import Analysis, Resolved, rational
from .engine.provenance import SCALE, Fact
from .engine.wording import percent_text
from .registry import Dataset
from .schemas import Plan

SIDES = ("a", "b")


def approx(fact: Fact) -> float:
    """For plotting only. The exact value is always numerator / denominator."""
    return float(fact.value * SCALE[fact.unit])


def cell(an: Analysis, fact_id: str) -> dict | None:
    if fact_id not in an.facts:
        return None
    fact = an.facts[fact_id]
    return {"fact_id": fact_id, "display": fact.display, "approx": approx(fact)}


def dataset_summary(dataset: Dataset) -> dict:
    m = dataset.manifest
    return {
        "id": m.dataset_id, "version": m.version, "origin": m.origin, "title": m.title, "publisher": m.publisher,
        "sources": [s.model_dump() for s in m.sources], "source_period": m.source_period, "retrieved": m.retrieved,
        "redistribution_basis": m.redistribution_basis, "grain": m.grain, "row_count": m.row_count,
        "represented_count": m.represented_count, "represented_unit": m.represented_unit,
        "group": _dimension(m.group), "stratum": _dimension(m.stratum),
        "metrics": [{"id": k, **v.model_dump(include={"kind", "label", "desirable", "numerator", "denominator"})} for k, v in m.metrics.items()],
        "caveats": m.caveats, "examples": [e.model_dump() for e in m.examples], "suggested_objection": m.suggested_objection,
        "data_sha256": m.csv_sha256, "manifest_digest": dataset.manifest_digest,
    }


def _dimension(d) -> dict:
    return {"column": d.column, "noun": d.noun, "noun_plural": d.noun_plural,
            "categories": [{"key": c.key, "value": c.value, "label": c.label} for c in d.categories]}


def _view(an: Analysis, resolved: Resolved) -> dict:
    """The one set of figures to show now, with both groups' weights side by side."""
    prefix, is_rate = resolved.view, an.metric.kind == "rate"
    shared = prefix != "observed"
    strata = []
    for c in an.scope_strata:
        weights = [f"path.at.{s}.weight.{c.key}" for s in SIDES] if prefix == "path.at" else [f"{prefix}.weight.{c.key}"] * 2 if shared else [f"{an.by}.{c.key}.{s}.share" for s in SIDES]
        strata.append({"key": c.key, "label": c.label, "a_weight": cell(an, weights[0]), "b_weight": cell(an, weights[1])})
    leaf = "rate" if is_rate else "events"
    gap_id = f"{prefix}.gap"
    out = {"kind": prefix, "direction": verdicts.direction(an.facts[gap_id].value if gap_id in an.facts else None), "a": cell(an, f"{prefix}.a.{leaf}"), "b": cell(an, f"{prefix}.b.{leaf}"), "gap": cell(an, f"{prefix}.gap"),
           "weights": strata if is_rate and prefix != "bounds" else []}
    if prefix == "bounds":
        out["range"] = {"lower": cell(an, "bounds.lower.gap"), "upper": cell(an, "bounds.upper.gap")}
    return out


def _bounds(an: Analysis) -> dict | None:
    b = an.bounds
    if b is None:
        return None
    k = len(b.keys)
    labels = {c.key: c.label for c in an.scope_strata}

    def end(name: str) -> dict:
        e = getattr(b, name)
        return {"gap": cell(an, f"bounds.{name}.gap"), "a": cell(an, f"bounds.{name}.a.rate"), "b": cell(an, f"bounds.{name}.b.rate"),
                "extreme": {"key": e.extreme, "label": labels[e.extreme]}, "equivalent": list(e.equivalent),
                "weights": [{"key": x, "label": labels[x], "weight": cell(an, f"bounds.{name}.weight.{x}")} for x in b.keys]}

    return {
        "floor": cell(an, "bounds.floor"), "floor_text": percent_text(b.floor),
        "maximum_floor": {"numerator": "1", "denominator": str(k)}, "levels": k, "lower": end("lower"), "upper": end("upper"),
        "tie": [{"key": x, "label": labels[x], "weight": cell(an, f"bounds.tie.weight.{x}")} for x in b.keys] if b.tie else None,
        "critical_floor": {n: cell(an, f"bounds.critical_floor.{n}") for n in ("lower", "upper")},
        "constant": b.lower.gap == b.upper.gap, "capabilities": b.capabilities,
        "explanation": "Give every level its minimum share. The remaining weight does most on the single most extreme level, "
                       "so putting all of it there gives the limit. Every result in between comes from blending the two extremes.",
    }


def _tipping(an: Analysis) -> dict | None:
    if an.path is None:
        return None
    t = an.path["tipping"]
    return {
        "target": an.path["target"], "status": an.path["status"], "summary": an.results["path"].summary,
        "start_gap": cell(an, "observed.gap"), "target_gap": cell(an, "path.target.gap"), "position": cell(an, "path.position"),
        "tipping": cell(an, "path.tipping"), "exact": rational(t) if t is not None else None, "text": percent_text(t) if t is not None else None,
        "formula": "t = D0 / (D0 - D1), where D0 is the observed gap and D1 is the gap at the target",
    }


def _totals_note(an: Analysis) -> str:
    """A bigger group collects more events. A count says nothing about that unless told."""
    by_rate = next((v for v in an.manifest.metrics.values() if v.kind == "rate" and v.events == an.metric.events), None)
    note = "This compares raw counts and is not adjusted for the size of each group."
    if by_rate is None:
        return note
    totals = [sum(r.counts[c] or 0 for c in by_rate.eligible for r in an.dataset.rows
                  if r.group == g and r.stratum in an.strata) for g in (an.plan.group_a, an.plan.group_b)] if an.strata else []
    if len(totals) != 2 or totals[0] == totals[1]:
        return note
    names = [an.manifest.group.by_value(g).label for g in (an.plan.group_a, an.plan.group_b)]
    return f"{note} {names[0]} has {totals[0]:,} {an.manifest.represented_unit} and {names[1]} has {totals[1]:,}. Check the {by_rate.label} too."


def stress_test(an: Analysis, replayed: str = "Not yet verified") -> list[dict]:
    """Six plain questions about one claim. There is no overall score, because the answers do not add up to one."""
    m, claim = an.manifest, verdicts.judge(an)
    noun, checks = m.stratum, an.results

    def row(key: str, question: str, status: str, detail: str, fact_ids: list[str], formula: str, assumption: str) -> dict:
        return {"id": key, "question": question, "status": status, "detail": detail, "fact_ids": [i for i in fact_ids if i in an.facts],
                "formula": formula, "assumption": assumption}

    def outcome(check_id: str, words: dict[str, str]) -> str:
        found = checks.get(check_id)
        return words.get(found.outcome or "", "Unavailable") if found and found.status == "completed" else "Unavailable"

    def why(check_id: str) -> str:
        return checks[check_id].summary if check_id in checks else "This check did not run."

    where = {"overall": "overall", "every_stratum": f"{noun.preposition} every {noun.noun}", "exists_shared": "for some shared mix",
             "every_shared": "for every shared mix"}[an.plan.scope]
    accuracy = {"supported": f"Supported {where}", "contradicted": f"Not supported {where}",
                "descriptive_only": "Not a claim to test"}.get(claim.status, "Unavailable")
    split = {"complete_reversal": "Reverses", "opposite_direction": "Reverses", "same_direction": "Stable", "mixed": "Mixed", "partly_tied": "Mixed"}
    base = verdicts.direction(an.baseline_gap)
    steady, against = f"always_{base}", f"always_{verdicts.OPPOSITE.get(base)}"
    by_ids = [f"{an.by}.{c.key}.gap" for c in an.scope_strata]
    return [
        row("numerical_accuracy", "Do the numbers support the claim?", accuracy, claim.reason, list(claim.fact_ids or an.observed_ids),
            *(("events / eligible for each group, then A - B", "Every record in scope counts once. Counts are pooled before dividing.")
              if an.metric.kind == "rate" else ("events for each group, then A - B", _totals_note(an)))),
        row("subgroup_consistency", f"Does every {noun.noun} agree?", outcome(an.by, split), why(an.by), by_ids,
            f"A rate - B rate in each {noun.noun}", f"Each {noun.noun} is compared on its own, whatever its size."),
        row("equal_mix", f"What if both had the same equal {noun.noun} mix?",
            outcome("mix_equal", {"same_direction": "Stable", "flips": "Reverses", "changes_tie": "Mixed"}), why("mix_equal"),
            ["mix.equal.a.rate", "mix.equal.b.rate", "mix.equal.gap"], "sum of rate / number of levels, then A - B",
            "Hypothetical. The rates inside each level stay as observed."),
        row("mix_sensitivity", f"Could some shared {noun.noun} mix change the answer?",
            outcome("mix_bounds", {steady: "Stable", against: "Reverses", "either_side": "Mixed", "always_tied": "Stable" if base == "tied" else "Mixed"}),
            why("mix_bounds"), ["bounds.lower.gap", "bounds.upper.gap", "bounds.floor"],
            "floor * sum of gaps + free weight * smallest or largest gap", f"Both groups share one mix, with at least {percent_text(an.floor)} for each level."),
        row("data_quality", "Is the data complete?", outcome("data_quality", {"clean": "No problems found", "small_samples": "Small samples",
                                                                              "incomplete": "Incomplete"}),
            " ".join([why("data_quality"), *(checks["data_quality"].notices if "data_quality" in checks else [])]), [],
            "records with both counts present and a total above zero", "Structure only. It cannot show whether the source is right."),
        row("evidence_replay", "Can someone else rebuild this?", replayed,
            {"Not yet verified": "Run the replay, or download the evidence and verify it offline.",
             "Verified": "A separate verifier rebuilt every fact, bound, verdict and checked sentence from the data.",
             "Does not match": "The separate verifier found a difference."}[replayed], [],
            "recompute from data.csv and compare", "Shows the numbers follow from the data, not who supplied it."),
    ]


def sourced_text(dataset: Dataset, clauses: list) -> str:
    """A sentence ready to paste: the checked wording, its figures and where they come from."""
    m, first = dataset.manifest, clauses[0]
    by_id = {f["id"]: f["display"] for f in first.facts}
    figures = ""
    if "observed.a.rate" in by_id or "observed.a.events" in by_id:
        leaf = "rate" if "observed.a.rate" in by_id else "events"
        names = [m.group.by_value(g).label for g in (first.plan.group_a, first.plan.group_b)]
        figures = f" ({names[0]} {by_id[f'observed.a.{leaf}']}, {names[1]} {by_id[f'observed.b.{leaf}']} overall.)"
    origin = {"bundled": m.title, "synthetic": f"{m.title}. Invented data",
              "user_supplied": f"{'; '.join(s.label for s in m.sources)}. Supplied by the author, not verified by Rowproof"}[m.origin]
    period = "" if m.source_period in m.title else f" {m.source_period.rstrip('.')}."
    return f"{' '.join(c.text for c in clauses)}{figures} Source: {origin}.{period}"


def result(dataset: Dataset, an: Analysis, resolved: Resolved, replayed: str = "Not yet verified") -> dict:
    m, plan = dataset.manifest, an.plan
    leaf = "rate" if an.metric.kind == "rate" else "events"
    signs = an.directions()

    def side(prefix: str, s: str) -> dict:
        return {"value": cell(an, f"{prefix}.{s}.{leaf}"), "events": cell(an, f"{prefix}.{s}.events"),
                "eligible": cell(an, f"{prefix}.{s}.eligible"), "share": cell(an, f"{prefix}.{s}.share")}

    strata = [{"key": c.key, "label": c.label, "value": c.value, "direction": signs.get(c.value, "undefined"),
               "a": side(f"{an.by}.{c.key}", "a"), "b": side(f"{an.by}.{c.key}", "b"), "gap": cell(an, f"{an.by}.{c.key}.gap"),
               "omission": {"gap": cell(an, f"omit.{c.key}.gap"), "a": cell(an, f"omit.{c.key}.a.{leaf}"), "b": cell(an, f"omit.{c.key}.b.{leaf}"),
                            "flips": any(f["id"] == f"finding.omit.{c.key}" for f in an.verdict()["findings"])}
               if f"omit.{c.key}.gap" in an.facts else None} for c in an.scope_strata]
    return {
        "verdict": an.verdict(),
        "checks": [r.dump() for r in an.results.values()],
        "comparison": {
            "metric": {"id": plan.metric, "label": an.metric.label, "kind": an.metric.kind, "desirable": an.metric.desirable,
                       "numerator": an.metric.numerator, "denominator": an.metric.denominator},
            "a": {"group": plan.group_a, "label": m.group.by_value(plan.group_a).label, **side("observed", "a")},
            "b": {"group": plan.group_b, "label": m.group.by_value(plan.group_b).label, **side("observed", "b")},
            "gap": cell(an, "observed.gap"), "strata": strata,
        },
        "view": _view(an, resolved),
        "stress_test": stress_test(an, replayed),
        "tipping_point": _tipping(an),
        "bounds": _bounds(an),
        "facts": {f.id: {**f.dump(), "approx": approx(f)} for f in an.facts},
    }


def fact_detail(dataset: Dataset, an: Analysis, fact_id: str) -> dict:
    m, fact, plan = dataset.manifest, an.facts[fact_id], an.plan
    used = {fact_id}
    stack = [fact]
    while stack:
        for parent in stack.pop().inputs:
            if parent not in used:
                used.add(parent)
                stack.append(an.facts[parent])
    queries = sorted({an.facts[i].query_id for i in used if an.facts[i].query_id})
    in_scope = {c.value for c in an.scope_strata}
    omitted = fact_id.split(".")[1] if fact_id.startswith("omit.") and fact_id.count(".") > 1 else None
    chosen = plan.filters[0] if plan.filters else None
    included, excluded = [], []
    for row in dataset.rows:
        c = m.stratum.by_value(row.stratum)
        record = {"row_id": row.row_id, m.group.column: row.group, m.stratum.column: row.stratum, **row.counts,
                  "original_line": dataset.line_map.get(row.row_id),
                  "original_cells": ", ".join(m.imported["cells"][row.row_id].values()) if m.imported else None}
        if row.row_id in fact.row_ids:
            included.append(record)
            continue
        if row.group not in (plan.group_a, plan.group_b):
            reason = f"Not one of the two {m.group.noun_plural} compared"
        elif row.stratum not in in_scope:
            reason = f"{c.label} is left out in this scenario" if chosen and chosen.exclusion else f"Outside the {m.stratum.noun} filter"
        elif c.key == omitted:
            reason = f"{c.label} is left out in this check"
        else:
            reason = "Does not feed this figure"
        excluded.append({**record, "reason": reason})
    return {
        "fact": {**fact.dump(), "approx": approx(fact)},
        "tree": an.facts.tree(fact_id),
        "inputs": [{**an.facts[i].dump(), "approx": approx(an.facts[i])} for i in fact.inputs],
        "rows": {"columns": m.csv_header, "included": included, "excluded": excluded},
        "queries": [{"query_id": q, "sql": an.queries.log[q].sql, "parameters": list(an.queries.log[q].params)} for q in queries if q],
        "snapshot": {"data_sha256": dataset.csv_digest, "manifest_digest": dataset.manifest_digest,
                     "verified_source": m.origin == "bundled", "sources": [s.model_dump() for s in m.sources]},
        "units": {name: c.unit for name, c in m.columns.items()},
    }


def choice(dataset: Dataset, plan: Plan, choice_id: str, label: str, changes: list[dict]) -> dict:
    metric = dataset.manifest.metrics[plan.metric]
    return {"id": choice_id, "label": label, "plan": plan.canonical(), "changes": changes,
            "unit": "percent" if metric.kind == "rate" else "count", "numerator": metric.numerator, "denominator": metric.denominator}
