"""Build a compact static case explorer. Scoring and full records live beside this script."""

from __future__ import annotations

import json
from fractions import Fraction

from review_scores import review
from rowproof.engine.wording import assertion_text
from rowproof.registry import Catalog
from rowproof.schemas import Plan
from score import HERE, ROOT, cases, load, rescore

OUTPUT = ROOT / "apps/web/src/pages/reader-results.json"


def typed(dataset, answer):
    m = dataset.manifest
    spec = {k: answer[k] for k in ("group_a", "group_b", "metric", "operator", "scope", "magnitude") if k in answer}
    if "floor" in answer:
        floor = Fraction(answer["floor"])
        spec["minimum_share"] = dict(numerator=str(floor.numerator), denominator=str(floor.denominator))
    if "omit" in answer:
        values = [item.value for item in m.stratum.categories if item.value != answer["omit"]]
        spec["filters"] = [dict(column=m.stratum.column, op="eq" if len(values) == 1 else "in",
                                values=values, exclusion="single_omission")]
    return Plan(dataset_id=m.dataset_id, dimension=m.group.column, stratify_by=m.stratum.column, **spec)


def compact(row):
    if not row:
        return None
    return {"first": row["grade"]["first"], "success": row["grade"]["after_first_option"],
            "state": row["state"], "label": row.get("normalized") or next(iter(row.get("labels", [])), None),
            "ms": row.get("first_ms"), "selectionMs": row.get("selection_ms"),
            "provider": row.get("provider", {}).get("status"), "attempts": [
                {"model": t["returned"], "status": t["status"], "time": t["duration_ms"],
                 "tokens": (t["usage"] or {}).get("total_tokens")} for t in row.get("trace", [])]}


def build():
    catalog = Catalog.load(ROOT / "data")
    first = load(HERE / "observations.json")
    later = load(HERE / "revised-results.json")
    totals = rescore(first)
    final = rescore(later)
    paired = {(r["id"], r["arm"]): r for r in first["records"]}
    current = {(r["id"], r["arm"]): r for r in later["records"]}
    items = []
    for request in cases():
        identifier = request["id"]
        dataset = catalog.datasets[request["dataset"]]
        key = request["expected"]
        plan = typed(dataset, key) if "action" not in key else None
        parent = typed(dataset, request["base"]) if "base" in request else None
        items.append({"id": identifier, "prompt": request["prompt"], "dataset": dataset.manifest.title,
                      "parent": assertion_text(dataset.manifest, parent) if parent else None,
                      "plan": plan.model_dump(mode="json") if plan else None,
                      "claim": assertion_text(dataset.manifest, plan) if plan else None,
                      "verdict": key.get("verdict", "withhold"),
                      "explanation": load(HERE / "review.json")[identifier]["rationale"],
                      "detail": request.get("calculation", {}).get("detail"),
                      "fixed": compact(paired[identifier, "fixed"]), "auto": compact(paired.get((identifier, "auto"))),
                      "updated": compact(current[identifier, "fixed"]), "repeat": compact(current[identifier, "auto"])})
    return {"recorded": first["started_utc"], "cases": items, "totals": totals, "regression": final["fixed_all"],
            "revisedAuto": final["auto"],
            "transfer": review()["transfer-results"]["corrected"]}


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n")
