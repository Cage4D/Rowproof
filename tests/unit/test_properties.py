"""Invariants over seeded random tables, and proof that every fact rebuilds from its own lineage."""

import random
from fractions import Fraction as F

import pytest
from helpers import airline_plan, berkeley_plan, custom_plan, make_dataset
from rowproof.engine.checks import analyze


def random_rows(rng, k, same_mix=False):
    rows, totals = [], [rng.randint(1, 500) for _ in range(k)]
    for g in "AB":
        for s in range(k):
            n = totals[s] * (1 if g == "A" else 3) if same_mix else rng.randint(1, 500)
            rows.append((g, f"p{s}", rng.randint(0, n), n))
    return rows


@pytest.mark.parametrize("seed", range(12))
def test_random_invariants(seed):
    rng = random.Random(seed)
    k = rng.randint(2, 6)
    rows, plan = random_rows(rng, k), custom_plan("A", "B")
    an = analyze(make_dataset(rows), plan)
    for mix in ("mix.pooled", "mix.equal", "bounds.lower", "bounds.upper"):
        assert sum(f.value for f in an.facts if f.id.startswith(f"{mix}.weight.")) == 1
        for side in (0, 1):
            column = [r[side] for r in an.rates().values()]
            assert min(column) <= an.facts[f"{mix}.{'ab'[side]}.rate"].value <= max(column)
    doubled = analyze(make_dataset([(g, s, 2 * e, 2 * n) for g, s, e, n in rows]), plan)
    assert (doubled.value_a, doubled.value_b) == (an.value_a, an.value_b)
    assert doubled.facts["observed.a.eligible"].value == 2 * an.facts["observed.a.eligible"].value
    flipped = analyze(make_dataset([(g, s, n - e, n) for g, s, e, n in rows]), plan)
    assert flipped.value_a + an.value_a == 1
    level = analyze(make_dataset(random_rows(rng, k, same_mix=True)), plan)
    assert level.mixes["pooled"] == (level.value_a, level.value_b)


@pytest.mark.parametrize("name", ["airlines", "admissions"])
def test_counts_rebuild_from_referenced_rows(catalog, name):
    ds = catalog.datasets[name]
    an = analyze(ds, airline_plan() if name == "airlines" else berkeley_plan())
    rows = {r.row_id: r for r in ds.rows}
    for fact in an.facts:
        if fact.kind == "sum":
            columns = an.metric.events if fact.id.endswith(".events") else an.metric.eligible
            assert fact.value == sum(rows[i].counts[c] for i in fact.row_ids for c in columns)
        elif fact.kind == "ratio":
            events, eligible = (an.facts[i].value for i in fact.inputs)
            assert fact.value == F(events, eligible)
        elif fact.kind == "difference":
            a, b = (an.facts[i].value for i in fact.inputs)
            assert fact.value == a - b
        an.facts.tree(fact.id)


def test_failed_check_keeps_the_baseline(airlines, monkeypatch):
    from rowproof.engine import checks

    def boom(*_):
        raise RuntimeError("forced")

    monkeypatch.setattr(checks, "common_mix_bounds", boom)
    an = analyze(airlines, airline_plan())
    assert an.results["mix_bounds"].status == "failed" and an.verdict()["coverage"]["status"] == "partial"
    assert an.verdict()["claim"]["status"] == "supported"


def test_queries_are_bound_and_locked_down(airlines):
    import duckdb
    from rowproof.engine.compiler import SnapshotQueries

    q = SnapshotQueries(airlines)
    q.baseline(airline_plan())
    assert "America West" not in q.log["baseline_v1"].sql and "America West" in q.log["baseline_v1"].params
    for attack in ("SELECT * FROM read_csv('/etc/passwd')", "SET enable_external_access=true", "INSTALL httpfs"):
        with pytest.raises(duckdb.Error):
            q._con.execute(attack)
    q.close()
