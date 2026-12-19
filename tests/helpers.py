from pathlib import Path

from rowproof.schemas import Plan

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def airline_plan(**changes) -> Plan:
    base = Plan(
        dataset_id="airlines", dimension="airline", group_a="America West", group_b="Alaska",
        metric="delay_rate", operator="lt", stratify_by="airport",
    )
    return base.replace(**changes) if changes else base


def berkeley_plan(**changes) -> Plan:
    base = Plan(
        dataset_id="admissions", dimension="group", group_a="Male", group_b="Female",
        metric="admission_rate", operator="gt", stratify_by="department",
    )
    return base.replace(**changes) if changes else base


def make_dataset(rows: list[tuple], *, higher_is_better: bool | None = True):
    """An in-memory table from (group, stratum, events, total). Allows gaps and nulls for engine tests."""
    from rowproof.canonical import sha256_hex
    from rowproof.registry import Dataset, Manifest, Row

    groups = sorted({r[0] for r in rows})
    strata = sorted({r[1] for r in rows})
    body = "row_id,group,stratum,events,total\n" + "".join(
        f"r{i:02d},{g},{s},{'' if e is None else e},{'' if n is None else n}\n" for i, (g, s, e, n) in enumerate(rows, 1)
    )
    data = body.encode()
    manifest = Manifest.model_validate({
        "schema_version": 1, "dataset_id": "custom", "version": "test", "origin": "user_supplied", "title": "Test",
        "publisher": "Test", "sources": [], "source_period": "Test", "retrieved": None, "redistribution_basis": "Test",
        "grain": "Test", "row_id_column": "row_id", "represented_unit": "records",
        "group": {"column": "group", "noun": "group", "noun_plural": "groups",
                  "categories": [{"value": g, "key": f"g{i}", "label": g} for i, g in enumerate(groups, 1)]},
        "stratum": {"column": "stratum", "noun": "period", "noun_plural": "periods", "preposition": "in",
                    "categories": [{"value": s, "key": f"s{i:02d}", "label": s} for i, s in enumerate(strata, 1)]},
        "columns": {c: {"type": "count", "unit": "records", "description": c} for c in ("events", "total")},
        "metrics": {
            "event_rate": {"kind": "rate", "label": "event rate", "events": ["events"], "eligible": ["total"],
                           "desirable": None if higher_is_better is None else "higher" if higher_is_better else "lower",
                           "numerator": "events", "denominator": "total"},
            "event_count": {"kind": "count", "label": "events", "events": ["events"], "eligible": [], "desirable": None,
                            "numerator": "events", "denominator": None},
        },
        "concepts": [], "period_tokens": [], "null_rules": "", "caveats": [], "examples": [], "suggested_objection": None,
        "csv_header": ["row_id", "group", "stratum", "events", "total"], "csv_sha256": sha256_hex(data),
        "row_count": len(rows), "represented_count": sum(r[3] or 0 for r in rows),
    })
    parsed = tuple(Row(f"r{i:02d}", g, s, {"events": e, "total": n}) for i, (g, s, e, n) in enumerate(rows, 1))
    return Dataset(manifest, parsed, data)


def custom_plan(a: str, b: str, **changes) -> Plan:
    base = Plan(dataset_id="custom", dimension="group", group_a=a, group_b=b, metric="event_rate",
                operator="gt", stratify_by="stratum")
    return base.replace(**changes) if changes else base


SHUTTLE = [("North", "Peak", 6, 10), ("North", "Offpeak", 81, 90), ("South", "Peak", 63, 90), ("South", "Offpeak", 10, 10)]
SHUTTLE_EDITED = [*SHUTTLE[:3], ("South", "Offpeak", 8, 10)]
