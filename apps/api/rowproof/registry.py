"""Datasets: the manifest contract, strict table loading and plan validation.

A table lives in memory as parsed integers. Its digest covers the exact CSV bytes it came from.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .canonical import digest, sha256_hex
from .errors import unsupported
from .schemas import SHARED_SCOPES, Change, Filter, Plan, Rational

log = logging.getLogger(__name__)

REGISTRY_REVISION = "2026-12-19.2"
IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
Ident = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Category(_M):
    value: str
    key: Annotated[str, Field(pattern=r"^[A-Za-z0-9_]{1,40}$")]
    label: str
    aliases: list[str] = []


class Dimension(_M):
    column: Ident
    noun: str
    noun_plural: str
    preposition: str = "in"
    categories: Annotated[list[Category], Field(min_length=1)]

    @model_validator(mode="after")
    def _unique(self) -> Dimension:
        for attr in ("value", "key"):
            seen = [getattr(c, attr) for c in self.categories]
            if len(set(seen)) != len(seen):
                raise ValueError(f"duplicate category {attr}")
        return self

    def by_value(self, value: str) -> Category:
        for category in self.categories:
            if category.value == value:
                return category
        raise KeyError(value)

    def has(self, value: str) -> bool:
        return any(c.value == value for c in self.categories)


class Column(_M):
    type: Literal["count"]
    unit: str
    description: str


class Metric(_M):
    kind: Literal["rate", "count"]
    label: str
    events: Annotated[list[Ident], Field(min_length=1)]
    eligible: list[Ident]
    desirable: Literal["lower", "higher"] | None
    numerator: str
    denominator: str | None


class Concept(_M):
    """Words that name a measure, and the metrics they could mean."""

    terms: list[str]
    rate: str | None
    count: str | None


class Source(_M):
    label: str
    url: str | None = None


class Example(_M):
    claim: str
    label: str


class Manifest(_M):
    schema_version: Literal[1]
    dataset_id: Ident
    version: str
    origin: Literal["bundled", "synthetic", "user_supplied"]
    title: str
    publisher: str
    sources: list[Source]
    source_period: str
    retrieved: str | None
    redistribution_basis: str
    grain: str
    row_id_column: Ident
    represented_unit: str
    group: Dimension
    stratum: Dimension
    columns: dict[Ident, Column]
    metrics: dict[Ident, Metric]
    concepts: list[Concept]
    period_tokens: list[str]
    null_rules: str
    caveats: list[str]
    examples: list[Example]
    suggested_objection: str | None
    csv_header: list[Ident]
    csv_sha256: str
    row_count: int
    represented_count: int
    # Where each imported record came from. Absent for bundled and typed tables, so their fingerprints do not change.
    imported: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _references(self) -> Manifest:
        expected = {self.row_id_column, self.group.column, self.stratum.column, *self.columns}
        if set(self.csv_header) != expected or len(self.csv_header) != len(expected):
            raise ValueError("csv_header does not match the declared columns")
        for name, metric in self.metrics.items():
            if not set(metric.events) <= set(self.columns) or not set(metric.eligible) <= set(self.columns):
                raise ValueError(f"metric {name} uses an unknown column")
            if (metric.kind == "rate") != bool(metric.eligible):
                raise ValueError(f"metric {name}: a rate needs a denominator and a count must not have one")
        for concept in self.concepts:
            for ref in (concept.rate, concept.count):
                if ref is not None and ref not in self.metrics:
                    raise ValueError(f"concept refers to unknown metric {ref}")
        return self

    def dump(self) -> dict:
        out = self.model_dump(mode="json")
        if self.imported is None:
            del out["imported"]
        return out


@dataclass(frozen=True)
class Row:
    row_id: str
    group: str
    stratum: str
    counts: dict[str, int | None]


@dataclass(frozen=True)
class Dataset:
    manifest: Manifest
    rows: tuple[Row, ...]
    csv_bytes: bytes
    # Canonical row id -> line in the text the user pasted. Empty for bundled data.
    line_map: dict[str, int] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.manifest.dataset_id

    @cached_property
    def manifest_digest(self) -> str:
        return digest(self.manifest.dump())

    @property
    def csv_digest(self) -> str:
        return self.manifest.csv_sha256

    def metric(self, plan: Plan) -> Metric:
        return self.manifest.metrics[plan.metric]


class DatasetError(Exception):
    pass


_COUNT = re.compile(r"^(0|[1-9][0-9]{0,9})$")


def parse_rows(csv_bytes: bytes, manifest: Manifest) -> tuple[Row, ...]:
    """Parse canonical CSV bytes. Any surprise is an error; nothing is repaired or imputed."""
    try:
        records = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"), newline=""), strict=True))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise DatasetError(f"unreadable CSV: {exc}") from exc
    if not records or records[0] != manifest.csv_header:
        raise DatasetError("unexpected CSV header")
    rows: list[Row] = []
    for number, record in enumerate(records[1:], start=2):
        if len(record) != len(manifest.csv_header):
            raise DatasetError(f"line {number}: wrong number of fields")
        cells = dict(zip(manifest.csv_header, record, strict=True))
        group, stratum = cells[manifest.group.column], cells[manifest.stratum.column]
        if not manifest.group.has(group) or not manifest.stratum.has(stratum):
            raise DatasetError(f"line {number}: unknown category")
        counts: dict[str, int | None] = {}
        for column in manifest.columns:
            if not _COUNT.match(cells[column]):
                raise DatasetError(f"line {number}: {column} is not a nonnegative integer")
            counts[column] = int(cells[column])
        rows.append(Row(cells[manifest.row_id_column], group, stratum, counts))
    if len({r.row_id for r in rows}) != len(rows):
        raise DatasetError("duplicate row id")
    if len({(r.group, r.stratum) for r in rows}) != len(rows):
        raise DatasetError("duplicate group and stratum pair")
    return tuple(rows)


def represented_total(manifest: Manifest, rows: Iterable[Row]) -> int:
    rate = next(m for m in manifest.metrics.values() if m.kind == "rate")
    return sum(sum(r.counts[c] or 0 for c in rate.eligible) for r in rows)


def build_dataset(manifest: Manifest, csv_bytes: bytes, line_map: dict[str, int] | None = None) -> Dataset:
    if sha256_hex(csv_bytes) != manifest.csv_sha256:
        raise DatasetError("CSV digest does not match the manifest")
    rows = parse_rows(csv_bytes, manifest)
    if len(rows) != manifest.row_count or represented_total(manifest, rows) != manifest.represented_count:
        raise DatasetError("totals do not match the manifest")
    return Dataset(manifest, rows, csv_bytes, line_map or {})


def load_directory(path: Path) -> Dataset:
    raw = json.loads((path / "manifest.json").read_text("utf-8"))
    try:
        manifest = Manifest.model_validate(raw)
    except ValidationError as exc:
        raise DatasetError(f"invalid manifest: {exc.error_count()} problem(s)") from exc
    recorded = (path / "manifest.sha256").read_text("utf-8").split()[0]
    if digest(manifest.dump()) != recorded:
        raise DatasetError("manifest digest does not match")
    if manifest.dataset_id != path.name:
        raise DatasetError("dataset id does not match its directory")
    return build_dataset(manifest, (path / "data.csv").read_bytes())


class Catalog:
    """Bundled datasets. One bad dataset is marked unavailable; the rest keep working."""

    EXPECTED = ("airlines", "admissions", "carriers", "campaign")

    def __init__(self, datasets: dict[str, Dataset], unavailable: dict[str, str]) -> None:
        self.datasets = datasets
        self.unavailable = unavailable

    @classmethod
    def load(cls, root: Path) -> Catalog:
        datasets: dict[str, Dataset] = {}
        unavailable: dict[str, str] = {}
        for name in cls.EXPECTED:
            try:
                datasets[name] = load_directory(root / name)
            except (DatasetError, OSError, ValueError, KeyError, IndexError) as exc:
                log.error("dataset %s is unavailable: %s", name, exc)
                unavailable[name] = "Failed its integrity check at startup"
        return cls(datasets, unavailable)


# --- plan validation -------------------------------------------------------------------------


def validate_plan(plan: Plan, dataset: Dataset) -> Plan:
    """Check a well-formed plan against the registry and return it in canonical order."""
    m = dataset.manifest
    if plan.dataset_id != m.dataset_id:
        raise unsupported("That plan belongs to a different dataset.", "dataset_mismatch")
    if plan.dimension != m.group.column or plan.stratify_by != m.stratum.column:
        raise unsupported(
            f"This dataset compares {m.group.noun_plural} across {m.stratum.noun_plural}.", "unknown_column"
        )
    for group in (plan.group_a, plan.group_b):
        if not m.group.has(group):
            raise unsupported(
                "That group is not in this dataset.", "unknown_group", choices=[c.value for c in m.group.categories]
            )
    metric = m.metrics.get(plan.metric)
    if metric is None:
        raise unsupported("That measure is not in this dataset.", "unknown_metric", choices=list(m.metrics))
    if metric.kind == "count":
        if plan.scope in SHARED_SCOPES:
            raise unsupported("Shared mixes apply to rates. A count stays a count.", "counts_not_weighted")
        if plan.magnitude:
            raise unsupported("A magnitude can only be checked on a rate.", "counts_no_magnitude")
    filters = []
    for item in plan.filters:
        if item.column != m.stratum.column:
            raise unsupported(f"Only {m.stratum.noun} can be filtered.", "unknown_filter")
        unknown = [v for v in item.values if not m.stratum.has(v)]
        if unknown:
            raise unsupported(
                f"Unknown {m.stratum.noun}.", "unknown_category", choices=[c.value for c in m.stratum.categories]
            )
        order = [c.value for c in m.stratum.categories]
        values = sorted(item.values, key=order.index)
        if item.exclusion and len(values) != len(order) - 1:
            raise unsupported("An omission must leave out exactly one level.", "invalid_omission")
        if len(values) == len(order):
            continue  # selecting every level is no filter at all
        op = "eq" if len(values) == 1 else "in"
        filters.append(Filter(column=item.column, op=op, values=values, exclusion=item.exclusion))
    plan = plan.replace(filters=filters)
    if plan.minimum_share is not None:
        check_floor(plan.minimum_share.fraction(), dataset, plan)
    return plan


def strata_in_scope(dataset: Dataset, plan: Plan) -> list[Category]:
    categories = dataset.manifest.stratum.categories
    if plan.filters:
        categories = [c for c in categories if c.value in plan.filters[0].values]
    return list(categories)


def check_floor(floor: Fraction, dataset: Dataset, plan: Plan) -> None:
    k = len(strata_in_scope(dataset, plan))
    noun = dataset.manifest.stratum
    if k < 2:
        raise unsupported(f"A shared mix needs at least two {noun.noun_plural}.", "single_stratum")
    if not 0 <= floor <= Fraction(1, k):
        raise unsupported(
            f"With {k} {noun.noun_plural}, each minimum share must be between 0 and 1/{k}.",
            "infeasible_floor",
            details={"levels": k, "maximum": {"numerator": "1", "denominator": str(k)}},
        )


def omission_filter(dataset: Dataset, plan: Plan, stratum: str) -> Filter:
    """One omitted level, expressed as the complementary set so it is an ordinary filter."""
    noun = dataset.manifest.stratum.noun
    if plan.filters:
        raise unsupported(
            f"A {noun} filter is already active. Reset it before leaving one out.", "combined_omission"
        )
    values = [c.value for c in dataset.manifest.stratum.categories]
    if stratum not in values:
        raise unsupported(f"Unknown {noun}.", "unknown_category", choices=values)
    values.remove(stratum)
    return Filter(
        column=dataset.manifest.stratum.column,
        op="eq" if len(values) == 1 else "in",
        values=values,
        exclusion="single_omission",
    )


def apply_change(dataset: Dataset, plan: Plan, change: Change) -> Plan:
    """Resolve a challenge against the approved plan. Nothing is dropped without saying so."""
    if change.kind == "omit_one":
        if plan.scope in SHARED_SCOPES:
            raise unsupported("Reset the shared mix before leaving one out.", "combined_change")
        return validate_plan(
            plan.replace(filters=[omission_filter(dataset, plan, change.omit_stratum or "")]), dataset
        )
    if change.kind == "change_floor":
        if plan.scope not in SHARED_SCOPES:
            raise unsupported("A minimum share needs a shared-mix question first.", "floor_without_mix")
        return validate_plan(plan.replace(minimum_share=change.minimum_share), dataset)

    updates: dict[str, Any] = {"scope": change.scope, "operator": change.operator or plan.operator}
    if plan.filters and plan.filters[0].exclusion and change.scope in SHARED_SCOPES:
        raise unsupported("Reset the omission before asking about a shared mix.", "combined_change")
    if change.scope != "overall" and plan.magnitude is not None:
        if not change.drop_magnitude:
            raise unsupported(
                "The claim states a size. Confirm that the size can be dropped for this question.",
                "magnitude_would_be_dropped",
            )
        updates["magnitude"] = None
    elif change.drop_magnitude:
        updates["magnitude"] = None
    if change.scope in SHARED_SCOPES:
        if updates["operator"] == "compare":
            raise unsupported("Say which group should come out lower or higher.", "direction_required")
        updates["minimum_share"] = change.minimum_share or plan.minimum_share or Rational.of(Fraction(0))
    else:
        updates["minimum_share"] = None
    return validate_plan(plan.replace(**updates), dataset)


def plan_diff(before: Plan, after: Plan) -> list[dict]:
    old, new = before.canonical(), after.canonical()
    return [{"field": k, "from": old[k], "to": new[k]} for k in old if old[k] != new[k]]
