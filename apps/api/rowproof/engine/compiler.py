"""Reviewed SQL templates over one isolated in-memory table.

Identifiers come only from a validated manifest. Every value is a bound parameter.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from fractions import Fraction

import duckdb

from ..registry import IDENTIFIER, Dataset
from ..schemas import Plan

TABLE = "snapshot"  # chosen by the server, never by a user


@dataclass(frozen=True)
class Totals:
    events: int
    eligible: int | None  # None for an additive count
    row_ids: tuple[str, ...]

    @property
    def value(self) -> Fraction | None:
        """The rate, or the count itself. None when the denominator is zero."""
        if self.eligible is None:
            return Fraction(self.events)
        return Fraction(self.events, self.eligible) if self.eligible > 0 else None


@dataclass(frozen=True)
class QueryRecord:
    query_id: str
    sql: str
    params: tuple[str, ...]


def _quote(name: str) -> str:
    if not IDENTIFIER.match(name):
        raise ValueError("unsafe identifier")
    return f'"{name}"'


class SnapshotQueries:
    """One connection, one table, one analysis. Nothing is shared between sessions."""

    def __init__(self, dataset: Dataset) -> None:
        self._m = m = dataset.manifest
        self._lock = threading.Lock()
        self.log: dict[str, QueryRecord] = {}
        self._con = duckdb.connect(
            ":memory:",
            config={
                "enable_external_access": "false",
                "autoinstall_known_extensions": "false",
                "autoload_known_extensions": "false",
                "threads": "1",
                "memory_limit": "64MB",
            },
        )
        columns = list(m.columns)
        declared = [f"{_quote(c)} VARCHAR NOT NULL" for c in (m.row_id_column, m.group.column, m.stratum.column)]
        declared += [f"{_quote(c)} BIGINT" for c in columns]
        self._con.execute(f"CREATE TABLE {TABLE} ({', '.join(declared)})")
        marks = ", ".join("?" * len(declared))
        self._con.executemany(
            f"INSERT INTO {TABLE} VALUES ({marks})",
            [[r.row_id, r.group, r.stratum, *(r.counts[c] for c in columns)] for r in dataset.rows],
        )
        self._con.execute("SET lock_configuration = true")

    def close(self) -> None:
        with self._lock:
            self._con.close()

    def _where(self, plan: Plan, omit: str | None = None) -> tuple[str, list[str]]:
        metric = self._m.metrics[plan.metric]
        used = sorted({*metric.events, *metric.eligible})
        clauses = [f"{_quote(self._m.group.column)} IN (?, ?)"]
        params = [plan.group_a, plan.group_b]
        for item in plan.filters:
            clauses.append(f"{_quote(item.column)} IN ({', '.join('?' * len(item.values))})")
            params.extend(item.values)
        if omit is not None:
            clauses.append(f"{_quote(self._m.stratum.column)} <> ?")
            params.append(omit)
        clauses += [f"{_quote(c)} IS NOT NULL" for c in used]
        return "\n    AND ".join(clauses), params

    def _run(self, query_id: str, sql: str, params: list[str]) -> list[tuple]:
        with self._lock:
            rows = self._con.execute(sql, params).fetchall()
            self.log[query_id] = QueryRecord(query_id, sql, tuple(params))
        return rows

    def _aggregate(self, query_id: str, plan: Plan, *, by_stratum: bool, omit: str | None = None) -> list[tuple]:
        metric = self._m.metrics[plan.metric]
        where, params = self._where(plan, omit)
        keys = [_quote(self._m.group.column)] + ([_quote(self._m.stratum.column)] if by_stratum else [])
        events = " + ".join(_quote(c) for c in metric.events)
        eligible = f"SUM({' + '.join(_quote(c) for c in metric.eligible)})" if metric.eligible else "NULL"
        row_id = _quote(self._m.row_id_column)
        sql = (
            f"WITH eligible AS (\n  SELECT * FROM {TABLE}\n  WHERE {where}\n)\n"
            f"SELECT {', '.join(keys)},\n"
            f"       SUM({events}) AS events,\n"
            f"       {eligible} AS eligible_count,\n"
            f"       LIST({row_id} ORDER BY {row_id}) AS source_ids\n"
            f"FROM eligible\nGROUP BY {', '.join(keys)}\nORDER BY {', '.join(keys)}"
        )
        return self._run(query_id, sql, params)

    @staticmethod
    def _totals(row: tuple) -> Totals:
        events, eligible, ids = row[-3:]
        return Totals(int(events), None if eligible is None else int(eligible), tuple(ids))

    def baseline(self, plan: Plan) -> dict[str, Totals]:
        return {r[0]: self._totals(r) for r in self._aggregate("baseline_v1", plan, by_stratum=False)}

    def strata(self, plan: Plan) -> dict[tuple[str, str], Totals]:
        return {(r[0], r[1]): self._totals(r) for r in self._aggregate("strata_v1", plan, by_stratum=True)}

    def omission(self, plan: Plan, stratum: str, key: str) -> dict[str, Totals]:
        rows = self._aggregate(f"omission_v1.{key}", plan, by_stratum=False, omit=stratum)
        return {r[0]: self._totals(r) for r in rows}
