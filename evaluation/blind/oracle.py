"""Recount the four comparison tables with exact arithmetic and no product dependencies."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

_DATA = Path(__file__).resolve().parents[2] / "data"
_DATASETS = ("admissions", "airlines", "campaign", "carriers")
_FIELDS = {"schema_version", "dataset_id", "dimension", "stratify_by", "group_a", "group_b", "operator",
           "metric", "scope", "magnitude", "minimum_share", "filters", "floor", "omit"}
_SHARED = ("every_shared", "exists_shared")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _number(value, *, decimal=False):
    """Read unsigned integers or ordinary decimal strings, without a float conversion."""
    pattern = r"[0-9]+(?:\.[0-9]+)?" if decimal else r"[0-9]+"
    _require(type(value) in (str, int) and re.fullmatch(pattern, str(value)), "Expected an unsigned number")
    return Fraction(value)


def _floor(plan, count):
    share, shorthand = plan.get("minimum_share"), plan.get("floor")
    if plan["scope"] not in _SHARED:
        _require(share is None and shorthand is None, "A floor requires a shared-mix scope")
        return Fraction(0)
    _require(count >= 2, "A shared mix requires at least two levels")
    if share is not None:
        _require(shorthand is None and isinstance(share, dict) and set(share) == {"numerator", "denominator"},
                 "Use one minimum share with a numerator and denominator")
        denominator = _number(share["denominator"])
        _require(denominator > 0, "Zero share denominator")
        value = _number(share["numerator"]) / denominator
    elif isinstance(shorthand, str) and "/" in shorthand:
        top, _, bottom = shorthand.partition("/")
        denominator = _number(bottom)
        _require(denominator > 0, "Zero floor denominator")
        value = _number(top) / denominator
    else:
        value = _number(0 if shorthand is None else shorthand, decimal=True)
    _require(value * count <= 1, "Minimum shares exceed the available weight")
    return value


def _levels(plan, dimension):
    allowed = {item["value"] for item in dimension["categories"]}
    omitted, filters = plan.get("omit"), plan.get("filters", [])
    _require(isinstance(filters, list) and len(filters) <= 1, "Use at most one filter")
    if omitted is not None:
        _require(not filters and isinstance(omitted, str) and omitted in allowed, "Invalid omission")
        return sorted(allowed - {omitted})
    if not filters:
        return sorted(allowed)
    item = filters[0]
    _require(isinstance(item, dict) and set(item) <= {"column", "op", "values", "exclusion"}, "Invalid filter")
    _require(item.get("column") == dimension["column"] and item.get("op") in ("in", "eq"), "Unknown filter")
    values = item.get("values")
    _require(isinstance(values, list) and values and all(isinstance(x, str) and x in allowed for x in values),
             "Empty or unknown filter values")
    _require(len(set(values)) == len(values) and (item["op"] == "in" or len(values) == 1), "Invalid filter values")
    if item.get("exclusion") is not None:
        _require(item["exclusion"] == "single_omission" and len(values) == len(allowed) - 1, "Invalid exclusion")
    return sorted(values)


def _read(dataset, metric):
    folder = _DATA / dataset
    metadata = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    raw = (folder / "data.csv").read_bytes()
    _require(metadata["dataset_id"] == dataset and hashlib.sha256(raw).hexdigest() == metadata["csv_sha256"],
             "Data does not match its manifest")
    spec = metadata["metrics"].get(metric, {})
    if dataset == "campaign" and metric == "non_conversion_rate":
        spec = {"kind": "rate", "events": ["not_converted"], "eligible": ["converted", "not_converted"]}
    _require(spec.get("kind") == "rate", "Only known rate measures are supported")
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    _require(rows.fieldnames == metadata["csv_header"], "Unexpected columns")
    cells, seen = {}, set()
    for row in rows:
        index = row[metadata["group"]["column"]], row[metadata["stratum"]["column"]]
        label = row[metadata["row_id_column"]]
        _require(label and label not in seen and index not in cells, "Missing or duplicate row")
        seen.add(label)
        counts = {name: _number(row[name]) for name in spec["eligible"]}
        hits = sum(counts[name] for name in spec["events"])
        size = sum(counts.values())
        _require(0 <= hits <= size and size > 0, "Invalid counts")
        cells[index] = (hits, size, label)
    _require(len(cells) == metadata["row_count"], "Incomplete source table")
    return metadata, cells


def _points(gap):
    # Render only after deciding. Use enough significant digits to preserve small nonzero differences.
    with localcontext() as context:
        context.prec = 12
        value = Decimal(100 * gap.numerator) / Decimal(gap.denominator)
        return f"{value:+f} pp"


def check(dataset: str, plan: dict) -> dict:
    """Check a rate assertion. The exported gap always uses the selected groups' separate observed weights."""
    _require(isinstance(dataset, str) and dataset in _DATASETS, "Unknown dataset")
    required = {"group_a", "group_b", "metric", "operator", "scope"}
    _require(isinstance(plan, dict) and required <= set(plan) <= _FIELDS, "Unknown or missing plan fields")
    _require(plan.get("dataset_id", dataset) == dataset and plan.get("schema_version", 2) == 2, "Wrong dataset or plan version")
    a, b, metric = plan["group_a"], plan["group_b"], plan["metric"]
    _require(all(isinstance(x, str) for x in (a, b, metric)) and a != b, "Expected distinct named groups and a metric")
    scope, op = plan["scope"], plan["operator"]
    _require(scope in ("overall", "every_stratum", *_SHARED) and op in ("gt", "lt"), "Unknown scope or comparison")
    metadata, cells = _read(dataset, metric)
    for key, field in (("dimension", "group"), ("stratify_by", "stratum")):
        _require(plan.get(key, metadata[field]["column"]) == metadata[field]["column"], "Invalid comparison dimension")
    levels = _levels(plan, metadata["stratum"])
    _require(levels and all((group, level) in cells for group in (a, b) for level in levels), "Unknown group or missing pair")
    floor = _floor(plan, len(levels))
    magnitude = plan.get("magnitude")
    _require(magnitude is None or scope == "overall", "Sizes require observed overall rates")

    def pooled(group):
        return sum(cells[group, level][0] for level in levels) / sum(cells[group, level][1] for level in levels)

    observed = pooled(a) - pooled(b)
    gaps = {}
    for level in levels:
        x, y = cells[a, level], cells[b, level]
        gaps[level] = x[0] / x[1] - y[0] / y[1]
    sign = 1 if op == "gt" else -1
    target = "above" if sign == 1 else "below"
    if magnitude is not None:
        _require(isinstance(magnitude, dict) and set(magnitude) <= {"value", "kind", "reference", "comparator"}
                 and magnitude.get("kind") == "percentage_points" and magnitude.get("comparator") == "at_least"
                 and magnitude.get("reference", "group_b") == "group_b", "Expected an at-least percentage-point magnitude")
        minimum = _number(magnitude.get("value"), decimal=True)
        _require(minimum > 0, "Expected a positive minimum")
        holds = sign * observed * 100 >= minimum
        relation = "≥" if sign == 1 else "≤"
        detail = f"Overall gap {_points(observed)}. Required gap {relation} {_points(sign * minimum / 100)}."
    elif scope == "overall":
        holds = sign * observed > 0
        detail = f"Overall gap {_points(observed)}. It must be strictly {target} zero."
    elif scope == "every_stratum":
        matched = sum(sign * gap > 0 for gap in gaps.values())
        holds = matched == len(levels)
        worst = min(levels, key=lambda level: sign * gaps[level])
        detail = f"{matched}/{len(levels)} gaps strictly {target} zero. Least favorable level {worst} has {_points(gaps[worst])}."
    else:
        # Every feasible weighting is a convex combination of these vertices. A linear gap attains both extrema there.
        free = 1 - len(levels) * floor
        vertices = [sum(gaps[level] * (floor + (free if level == focus else 0)) for level in levels) for focus in levels]
        extreme = min if (op == "gt") == (scope == "every_shared") else max
        bound = extreme(vertices)
        holds = sign * bound > 0
        edge = "minimum" if extreme is min else "maximum"
        detail = (f"At a floor of {floor} per level, shared gaps range from {_points(min(vertices))} to {_points(max(vertices))}. "
                  f"The {edge} must be strictly {target} zero.")
    return {"verdict": "supported" if holds else "contradicted", "gap": str(observed),
            "row_ids": sorted(cells[group, level][2] for group in (a, b) for level in levels), "detail": detail}
