"""Enumerate the feasible vertices independently on seeded tables in both group orders."""

from fractions import Fraction as F
from random import Random

from helpers import custom_plan, make_dataset
from rowproof.engine.checks import analyze
from rowproof.engine.corrections import candidates
from rowproof.export.bundle import build_bundle
from rowproof.export.replay import verify
from rowproof.schemas import Rational, ScenarioSpec


def test_exact_rational_extrema_crossings_and_bundle_replay():
    r = Random(280539)
    totals = {"tables": 0, "bounds": 0, "paths": 0, "ties": 0, "replays": 0, "checked_clauses": 0}
    for case in range(66):
        k = 2 + case % 11
        vals = {}
        for g in "AB":
            for i in range(k):
                n = r.choice((1, 11, r.randrange(1, 1000000001), 1000000000))
                e = r.choice((n, 0, 1, r.randrange(n + 1)))
                vals[g, i] = e, n
        data = make_dataset([(g, f"stratum-{i:02}", e, n) for (g, i), (e, n) in vals.items()])
        totals["tables"] += 1
        for groups in ["AB", "BA"]:
            plan = custom_plan(*groups)

            def pooled(g):
                return F(sum(vals[g, i][0] for i in range(k)), sum(vals[g, i][1] for i in range(k)))

            start = pooled(groups[0]) - pooled(groups[1])
            gaps = [F(*vals[groups[0], i]) - F(*vals[groups[1], i]) for i in range(k)]
            floor = r.choice([F(0), F(1, 2 * k), F(1, k)])
            spec = ScenarioSpec(kind="floor", minimum_share=Rational.of(floor))
            an = analyze(data, plan, spec)
            assert an.baseline_gap == start
            candidates_gaps = [
                sum((1 - (k - 1) * floor if i == j else floor) * q for j, q in enumerate(gaps))
                for i in range(k)
            ]
            assert (an.bounds.lower.gap, an.bounds.upper.gap) == (min(candidates_gaps), max(candidates_gaps))
            for witness in (an.bounds.lower, an.bounds.upper):
                assert min(witness.weights.values()) >= floor and sum(witness.weights.values()) == 1
                assert sum(witness.weights[f"s{j + 1:02}"] * q for j, q in enumerate(gaps)) == witness.gap
            totals["bounds"] += 1
            target = r.choice(["equal", "pooled", "custom"])
            if target == "equal":
                weights = [1] * k
            elif target == "pooled":
                weights = [vals["A", i][1] + vals["B", i][1] for i in range(k)]
            else:
                weights = [r.randrange(1, 200) for i in range(k)]
            shares = [F(w, sum(weights)) for w in weights]
            finish = sum(q * w for q, w in zip(gaps, shares))
            tie = (
                (abs(start) / (abs(start) + abs(finish)))
                if start * finish <= 0 and (start or finish)
                else None
            )
            position = tie if tie is not None else F(2, 7)
            if tie is not None:
                totals["ties"] += 1
            spec = ScenarioSpec(
                kind="path",
                position=Rational.of(position),
                target=target,
                weights={f"s{i + 1:02}": Rational.of(w) for i, w in enumerate(shares)}
                if target == "custom"
                else None,
            )
            an = analyze(data, plan, spec)
            assert an.facts["path.at.gap"].value == (1 - position) * start + position * finish
            assert an.path["tipping"] == tie
            totals["paths"] += 1
            found = candidates(data, an)
            clauses = [f.dump() for f in found[0].clauses] if found else []
            totals["checked_clauses"] += len(clauses)
            _, issues = verify(build_bundle(data, plan, spec, analysis=an, clauses=clauses).files)
            assert not issues, (case, groups, issues)
            totals["replays"] += 1
    assert totals == dict(tables=66, bounds=132, paths=132, ties=33, replays=132, checked_clauses=258)
