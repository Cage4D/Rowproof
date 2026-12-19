"""Closed, typed contracts shared by the engine, the API and model-output validation."""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Operator = Literal["lt", "gt", "compare"]
Scope = Literal["overall", "every_stratum", "exists_shared", "every_shared"]
SHARED_SCOPES = ("exists_shared", "every_shared")
PLAN_SCHEMA_VERSION = 2


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_max_length=2000)


class Rational(Strict):
    """An exact nonnegative fraction. Always serialized in lowest terms."""

    numerator: Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,239})$")]
    denominator: Annotated[str, Field(pattern=r"^[1-9][0-9]{0,239}$")]

    @model_validator(mode="before")
    @classmethod
    def _reduce(cls, data: object) -> object:
        if isinstance(data, dict) and set(data) == {"numerator", "denominator"}:
            n, d = data["numerator"], data["denominator"]
            if (
                isinstance(n, str)
                and isinstance(d, str)
                and re.fullmatch(r"(0|[1-9][0-9]{0,239})", n)
                and re.fullmatch(r"[1-9][0-9]{0,239}", d)
            ):
                reduced = Fraction(int(n), int(d))
                return {"numerator": str(reduced.numerator), "denominator": str(reduced.denominator)}
        return data

    def fraction(self) -> Fraction:
        return Fraction(int(self.numerator), int(self.denominator))

    @classmethod
    def of(cls, value: Fraction) -> Rational:
        return cls(numerator=str(value.numerator), denominator=str(value.denominator))


class Magnitude(Strict):
    kind: Literal["relative_percent", "percentage_points"]
    value: Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,8})(\.[0-9]{1,4})?$")]
    comparator: Literal["rounded", "exact", "at_least", "at_most"] = "rounded"
    reference: Literal["group_b"] = "group_b"

    @property
    def decimals(self) -> int:
        return len(self.value.partition(".")[2])

    def fraction(self) -> Fraction:
        return Fraction(self.value)


class Filter(Strict):
    column: Annotated[str, Field(max_length=40)]
    op: Literal["eq", "in"]
    values: Annotated[list[Annotated[str, Field(max_length=60)]], Field(min_length=1, max_length=24)]
    # Set when the filter is the complement of one omitted stratum.
    exclusion: Literal["single_omission"] | None = None

    @model_validator(mode="after")
    def _shape(self) -> Filter:
        if len(set(self.values)) != len(self.values):
            raise ValueError("filter values must be distinct")
        if self.op == "eq" and len(self.values) != 1:
            raise ValueError("an eq filter takes exactly one value")
        return self


class Plan(Strict):
    """The complete, canonical statement of what is being compared."""

    schema_version: Literal[2] = PLAN_SCHEMA_VERSION
    dataset_id: Annotated[str, Field(max_length=40)]
    dimension: Annotated[str, Field(max_length=40)]
    group_a: Annotated[str, Field(max_length=60)]
    group_b: Annotated[str, Field(max_length=60)]
    metric: Annotated[str, Field(max_length=40)]
    operator: Operator
    scope: Scope = "overall"
    filters: Annotated[list[Filter], Field(max_length=1)] = []
    stratify_by: Annotated[str, Field(max_length=40)]
    magnitude: Magnitude | None = None
    minimum_share: Rational | None = None

    @model_validator(mode="after")
    def _combinations(self) -> Plan:
        if self.group_a == self.group_b:
            raise ValueError("the two groups must be different")
        if self.scope in SHARED_SCOPES:
            if self.operator == "compare":
                raise ValueError("a shared-mix question needs a strict direction (lt or gt)")
            if self.minimum_share is None:
                raise ValueError("a shared-mix question needs minimum_share; zero is allowed")
        elif self.minimum_share is not None:
            raise ValueError("minimum_share only applies to a shared-mix question")
        if self.magnitude and (self.scope != "overall" or self.operator == "compare"):
            raise ValueError("a magnitude needs a directional overall comparison")
        return self

    def canonical(self) -> dict:
        return self.model_dump(mode="json")

    def replace(self, **changes: object) -> Plan:
        return Plan.model_validate({**self.canonical(), **{k: _dump(v) for k, v in changes.items()}})


def _dump(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_dump(v) for v in value]
    return value


class Change(Strict):
    """One permitted delta to an approved plan: a scope, a share floor, or one omission."""

    scope: Scope | None = None
    operator: Literal["lt", "gt"] | None = None
    minimum_share: Rational | None = None
    omit_stratum: Annotated[str, Field(max_length=60)] | None = None
    drop_magnitude: bool = False

    @property
    def kind(self) -> Literal["change_scope", "change_floor", "omit_one"]:
        if self.omit_stratum is not None:
            return "omit_one"
        return "change_scope" if self.scope is not None else "change_floor"

    @model_validator(mode="after")
    def _one_family(self) -> Change:
        if self.omit_stratum is not None:
            if self.scope or self.operator or self.minimum_share or self.drop_magnitude:
                raise ValueError("an omission cannot be combined with another change")
        elif self.scope is None:
            if self.minimum_share is None:
                raise ValueError("no change was given")
            if self.operator or self.drop_magnitude:
                raise ValueError("changing only the floor keeps the direction and scope")
        elif self.scope not in SHARED_SCOPES and self.minimum_share is not None:
            raise ValueError("minimum_share only applies to a shared-mix question")
        return self


class ScenarioSpec(Strict):
    """A what-if view over the same snapshot. At most one adjustment is active.

    `weights` sets one shared mix by hand. `path` moves each group's own mix toward one shared target:
    position 0 is what was observed and 1 is the target.
    """

    kind: Literal["observed", "pooled", "equal", "floor", "endpoint", "omission", "weights", "path"]
    minimum_share: Rational | None = None
    endpoint: Literal["lower", "upper"] | None = None
    omit_stratum: Annotated[str, Field(max_length=60)] | None = None
    weights: Annotated[dict[Annotated[str, Field(max_length=40)], Rational], Field(
        max_length=24, description="One exact share per stratum key, totalling 1")] | None = None
    target: Annotated[Literal["equal", "pooled", "custom"] | None, Field(description="Where a path leads. custom uses weights")] = None
    position: Annotated[Rational | None, Field(description="How far along the path, from 0 to 1")] = None

    @model_validator(mode="after")
    def _fields(self) -> ScenarioSpec:
        if (self.kind == "path") != (self.target is not None and self.position is not None) or (
                self.kind != "path" and (self.target or self.position)):
            raise ValueError("a path needs a target and a position, and nothing else does")
        if (self.weights is not None) != (self.kind == "weights" or self.target == "custom"):
            raise ValueError("weights belong to a weights scenario or a custom path")
        needs = {
            "floor": (True, False, False),
            "endpoint": (True, True, False),
            "omission": (False, False, True),
        }.get(self.kind, (False, False, False))
        has = (self.minimum_share is not None, self.endpoint is not None, self.omit_stratum is not None)
        if needs != has:
            raise ValueError(f"wrong fields for a {self.kind} scenario")
        return self


OBSERVED = ScenarioSpec(kind="observed")
