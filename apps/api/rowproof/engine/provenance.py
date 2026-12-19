"""Facts: exact values with stable ids that resolve to rows, queries and other facts."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fractions import Fraction

from ..canonical import decimals_for, fixed, grouped

# How an exact value becomes the displayed one. The stored fraction is never pre-scaled.
SCALE = {"count": 1, "percent": 100, "share": 100, "percentage_points": 100, "relative_percent": 100}
SUFFIX = {"percent": "%", "share": "%", "percentage_points": " pp", "relative_percent": "%"}
SIGNED = {"percentage_points", "relative_percent"}


def display(value: Fraction, unit: str, decimals: int | None = None, *, signed: bool = False) -> str:
    scaled = value * SCALE[unit]
    sign = "+" if (signed or unit in SIGNED) and scaled > 0 else ""
    if unit == "count":
        return sign + grouped(int(scaled))
    if decimals is None:
        decimals = decimals_for([scaled], keep_nonzero=True)
    return f"{sign}{fixed(scaled, decimals)}{SUFFIX[unit]}"


def pair_decimals(*values: Fraction | None) -> int:
    """Shared precision for rates shown side by side, so unequal rates never look equal."""
    return decimals_for([v * 100 for v in values if v is not None], keep_nonzero=True)


@dataclass(frozen=True)
class Fact:
    id: str
    kind: str
    metric: str
    subject: str  # a, b or pair
    scope: str
    unit: str
    value: Fraction
    display: str
    row_ids: tuple[str, ...]
    transform: str
    query_id: str | None = None
    inputs: tuple[str, ...] = ()

    def core(self) -> dict:
        """The analytical part. This is what the analysis digest covers."""
        return {
            "id": self.id,
            "kind": self.kind,
            "unit": self.unit,
            "numerator": str(self.value.numerator),
            "denominator": str(self.value.denominator),
            "row_ids": list(self.row_ids),
        }

    def dump(self) -> dict:
        return {
            **self.core(),
            "metric": self.metric,
            "subject": self.subject,
            "scope": self.scope,
            "display": self.display,
            "scale": str(SCALE[self.unit]),
            "query_id": self.query_id,
            "transform": self.transform,
            "inputs": list(self.inputs),
        }


class Facts:
    def __init__(self, metric: str) -> None:
        self._metric = metric
        self._facts: dict[str, Fact] = {}

    def add(
        self,
        fact_id: str,
        kind: str,
        value: Fraction | int,
        unit: str,
        *,
        subject: str,
        scope: str,
        transform: str,
        rows: Iterable[str] = (),
        query_id: str | None = None,
        inputs: Iterable[str] = (),
        decimals: int | None = None,
        signed: bool = False,
    ) -> str:
        inputs = tuple(inputs)
        missing = [i for i in inputs if i not in self._facts]
        if missing:
            raise KeyError(f"{fact_id} depends on unknown facts {missing}")
        if fact_id in self._facts:
            raise ValueError(f"duplicate fact {fact_id}")
        row_ids = set(rows)
        for parent in inputs:
            row_ids.update(self._facts[parent].row_ids)
        exact = Fraction(value)
        self._facts[fact_id] = Fact(
            id=fact_id, kind=kind, metric=self._metric, subject=subject, scope=scope, unit=unit,
            value=exact, display=display(exact, unit, decimals, signed=signed),
            row_ids=tuple(sorted(row_ids)), query_id=query_id, transform=transform, inputs=inputs,
        )
        return fact_id

    def __getitem__(self, fact_id: str) -> Fact:
        return self._facts[fact_id]

    def __contains__(self, fact_id: str) -> bool:
        return fact_id in self._facts

    def __iter__(self) -> Iterator[Fact]:
        return iter(sorted(self._facts.values(), key=lambda f: f.id))

    def __len__(self) -> int:
        return len(self._facts)

    def tree(self, fact_id: str) -> dict:
        fact = self._facts[fact_id]
        return {"id": fact.id, "display": fact.display, "transform": fact.transform,
                "inputs": [self.tree(i) for i in fact.inputs]}
