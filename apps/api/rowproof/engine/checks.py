"""The registered checks. They run one at a time so the baseline can stream before slower work."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction

from ..canonical import digest
from ..errors import unsupported
from ..registry import REGISTRY_REVISION, Category, Dataset, omission_filter, strata_in_scope
from ..schemas import OBSERVED, SHARED_SCOPES, Plan, Rational, ScenarioSpec
from . import ENGINE_VERSION, verdicts
from .bounds import Bounds, common_mix_bounds, mix_value
from .compiler import SnapshotQueries, Totals
from .provenance import Facts, display, pair_decimals
from .verdicts import direction
from .wording import assertion_text, group_label, percent_text

log = logging.getLogger(__name__)

SMALL_SAMPLE = 30  # a disclosed product heuristic with no inferential meaning
SIDES = ("a", "b")
# Checks that do not compare the two groups again, so they never count toward "held in every comparison".
NOT_COMPARISONS = ("data_quality", "mix_custom", "path")


@dataclass
class CheckResult:
    check_id: str
    title: str
    status: str  # completed, skipped or failed
    summary: str
    outcome: str | None = None
    reason_code: str | None = None
    fact_ids: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    compares: bool = True  # False for checks that profile data and do not compare groups

    def core(self) -> dict:
        return {"check_id": self.check_id, "status": self.status, "outcome": self.outcome, "reason_code": self.reason_code}

    def dump(self) -> dict:
        return {**self.core(), "title": self.title, "summary": self.summary,
                "fact_ids": self.fact_ids, "notices": self.notices}


class Skip(Exception):
    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code


def rational(value: Fraction) -> dict:
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


class Analysis:
    """All checks for one plan at one share floor, over one immutable dataset."""

    def __init__(self, dataset: Dataset, plan: Plan, floor: Fraction | None = None, spec: ScenarioSpec = OBSERVED) -> None:
        self.dataset, self.plan, self.manifest = dataset, plan, dataset.manifest
        self.metric = dataset.metric(plan)
        share = plan.minimum_share.fraction() if plan.minimum_share else None
        if floor is not None and share is not None and floor != share:
            raise ValueError("the plan already fixes a different minimum share")
        self.floor = share if share is not None else floor or Fraction(0)
        self.scope_strata: list[Category] = strata_in_scope(dataset, plan)
        self.by = f"by_{self.manifest.stratum.column}"
        self.facts = Facts(plan.metric)
        self.queries = SnapshotQueries(dataset)
        self.results: dict[str, CheckResult] = {}
        self.value_a: Fraction | None = None
        self.value_b: Fraction | None = None
        self.baseline_gap: Fraction | None = None
        self.strata: dict[str, tuple[Totals | None, Totals | None]] | None = None
        self.mixes: dict[str, tuple[Fraction, Fraction]] = {}
        self.bounds: Bounds | None = None
        self.omissions: dict[str, Fraction | None] = {}
        self.custom = {k: w.fraction() for k, w in spec.weights.items()} if spec.weights else None
        self.path: dict | None = None
        noun = self.manifest.stratum.noun
        self.steps: list[tuple[str, str, Callable[[], CheckResult]]] = [
            ("baseline", "Overall comparison", self._baseline),
            ("data_quality", "Data quality", self._data_quality),
            (self.by, f"Comparison by {noun}", self._by_stratum),
            ("mix_pooled", f"Same pooled {noun} mix", lambda: self._fixed_mix("pooled")),
            ("mix_equal", f"Same equal {noun} mix", lambda: self._fixed_mix("equal")),
            ("mix_bounds", f"Every shared {noun} mix", self._mix_bounds),
            ("omit_one", f"Leave one {noun} out", self._omit_one),
        ]
        if spec.kind == "weights":
            self.steps.append(("mix_custom", f"Your own {noun} mix", lambda: self._fixed_mix("custom")))
        if spec.kind == "path":
            self.steps.append(("path", "How much would have to change", lambda: self._path(spec)))

    # -- running ------------------------------------------------------------------------------

    def run_step(self, index: int) -> CheckResult:
        check_id, title, step = self.steps[index]
        try:
            result = step()
            result.title = title
        except Skip as skip:
            result = CheckResult(check_id, title, "skipped", str(skip), reason_code=skip.code)
        except Exception:  # one broken check must not take down the others
            log.exception("check %s failed", check_id)
            result = CheckResult(check_id, title, "failed", "This check failed. Other results are unaffected.",
                                 reason_code="internal_error")
        result.compares = check_id not in NOT_COMPARISONS
        self.results[check_id] = result
        return result

    def run(self, only: tuple[str, ...] | None = None) -> Analysis:
        try:
            for index, (check_id, _, _) in enumerate(self.steps):
                if only is None or check_id in only:
                    self.run_step(index)
        finally:
            self.queries.close()
        return self

    # -- helpers ------------------------------------------------------------------------------

    @property
    def unit(self) -> str:
        return "percent" if self.metric.kind == "rate" else "count"

    @property
    def leaf(self) -> str:
        """Last part of the fact id that holds a group's value."""
        return "rate" if self.metric.kind == "rate" else "events"

    @property
    def observed_ids(self) -> tuple[str, ...]:
        return (f"observed.a.{self.leaf}", f"observed.b.{self.leaf}", "observed.gap")

    @property
    def gap_unit(self) -> str:
        return "percentage_points" if self.metric.kind == "rate" else "count"

    def covered(self) -> list[Category]:
        if self.strata is None:
            return []
        return [c for c in self.scope_strata if all(t is not None and t.value is not None for t in self.strata[c.value])]

    def uncovered(self) -> list[Category]:
        covered = {c.value for c in self.covered()}
        return [c for c in self.scope_strata if c.value not in covered]

    def rates(self) -> dict[str, tuple[Fraction, Fraction]]:
        """Stratum key -> (A, B), for strata where both groups have a defined value."""
        return {c.key: tuple(t.value for t in self.strata[c.value]) for c in self.covered()}  # type: ignore

    def stratum_gap(self, value: str) -> Fraction:
        a, b = self.strata[value]  # type: ignore[index]
        return a.value - b.value  # type: ignore[union-attr, operator]

    def directions(self) -> dict[str, str]:
        return {c.value: direction(self.stratum_gap(c.value)) for c in self.covered()}

    def is_complete_reversal(self) -> bool:
        """Rates only, full coverage, at least two strata, and every one strictly opposite."""
        base = direction(self.baseline_gap)
        signs = self.directions()
        return (
            self.metric.kind == "rate" and base in verdicts.OPPOSITE and len(signs) >= 2
            and not self.uncovered() and all(d == verdicts.OPPOSITE[base] for d in signs.values())
        )

    def _add_pair(self, prefix: str, scope: str, totals: tuple[Totals, Totals], query_id: str) -> Fraction | None:
        """Counts, values and gap for two groups. Returns the gap, or None if undefined."""
        values = [t.value for t in totals]
        decimals = pair_decimals(*values) if self.metric.kind == "rate" else None
        ids = []
        for side, t in zip(SIDES, totals, strict=True):
            self.facts.add(f"{prefix}.{side}.events", "sum", t.events, "count", subject=side, scope=scope,
                           rows=t.row_ids, query_id=query_id, transform="sum_events")
            if t.eligible is None:
                ids.append(f"{prefix}.{side}.events")  # for an additive count, the sum is the value
                continue
            self.facts.add(f"{prefix}.{side}.eligible", "sum", t.eligible, "count", subject=side, scope=scope,
                           rows=t.row_ids, query_id=query_id, transform="sum_eligible")
            if t.value is not None:
                ids.append(self.facts.add(
                    f"{prefix}.{side}.rate", "ratio", t.value, "percent", subject=side, scope=scope, decimals=decimals,
                    inputs=[f"{prefix}.{side}.events", f"{prefix}.{side}.eligible"], transform="events / eligible"))
        if values[0] is None or values[1] is None:
            return None
        gap = values[0] - values[1]
        self.facts.add(f"{prefix}.gap", "difference", gap, self.gap_unit, subject="pair", scope=scope,
                       inputs=ids, transform="a - b", signed=True)
        return gap

    def _require_rate(self) -> None:
        if self.metric.kind != "rate":
            raise Skip("count_metric", "Shared weights apply to rates. This comparison is a raw count.")

    def _require_full_strata(self) -> None:
        noun = self.manifest.stratum
        if self.strata is None:
            raise Skip("dependency_failed", f"The {noun.noun} counts are unavailable.")
        if len(self.scope_strata) < 2:
            raise Skip("single_stratum", f"Only one {noun.noun} is in scope.")
        if self.uncovered():
            names = ", ".join(c.label for c in self.uncovered())
            raise Skip("incomplete_coverage", f"Both groups need data for every {noun.noun}. Missing: {names}.")

    # -- checks -------------------------------------------------------------------------------

    def _baseline(self) -> CheckResult:
        found = self.queries.baseline(self.plan)
        empty = Totals(0, 0 if self.metric.kind == "rate" else None, ())
        a, b = found.get(self.plan.group_a), found.get(self.plan.group_b)
        gap = self._add_pair("observed", "overall", (a or empty, b or empty), "baseline_v1")
        if a is None or b is None or gap is None:
            return CheckResult("baseline", "", "completed", "At least one group has no eligible records in this selection.",
                               outcome="undefined")
        self.value_a, self.value_b, self.baseline_gap = a.value, b.value, gap
        ids = list(self.observed_ids)
        if self.metric.kind == "rate" and b.value:
            ids.append(self.facts.add("observed.relative", "relative_change", gap / b.value, "relative_percent", subject="pair",
                                      scope="overall", inputs=["observed.gap", "observed.b.rate"], transform="(a - b) / b"))
        names = [group_label(self.manifest, g) for g in (self.plan.group_a, self.plan.group_b)]
        shown = [self.facts[f"observed.{s}.{self.leaf}"].display for s in SIDES]
        return CheckResult("baseline", "", "completed", f"{names[0]} {shown[0]}, {names[1]} {shown[1]}.",
                           outcome=direction(gap), fact_ids=ids)

    def _data_quality(self) -> CheckResult:
        used = {*self.metric.events, *self.metric.eligible}
        groups = {self.plan.group_a, self.plan.group_b}
        values = {c.value for c in self.scope_strata}
        rows = [r for r in self.dataset.rows if r.group in groups and r.stratum in values]
        missing = [r for r in rows if any(r.counts[c] is None for c in used)]
        notices = [f"{r.row_id} has a missing count and is excluded." for r in missing]
        empty: set[tuple[str, str]] = set()
        if self.metric.kind == "rate":
            for r in rows:
                if r in missing:
                    continue
                total = sum(r.counts[c] or 0 for c in self.metric.eligible)
                if total == 0:
                    empty.add((r.group, r.stratum))
                    notices.append(f"{group_label(self.manifest, r.group)}, {self.manifest.stratum.by_value(r.stratum).label}: "
                                   f"the total is zero, so no rate exists.")
                elif total < SMALL_SAMPLE:
                    notices.append(
                        f"{group_label(self.manifest, r.group)}, {self.manifest.stratum.by_value(r.stratum).label}: "
                        f"only {total} {self.manifest.represented_unit}. Treat this as a small descriptive sample."
                    )
        pairs = {(r.group, r.stratum) for r in rows if r not in missing} - empty
        gaps = [f"{group_label(self.manifest, g)} has no usable record for {c.label}."
                for g in (self.plan.group_a, self.plan.group_b) for c in self.scope_strata if (g, c.value) not in pairs]
        notices += gaps
        outcome = "incomplete" if gaps else "small_samples" if notices else "clean"
        summary = f"{len(rows) - len(missing) - len(empty)} of {len(rows)} selected records are usable."
        return CheckResult("data_quality", "", "completed", summary, outcome=outcome, notices=notices)

    def _by_stratum(self) -> CheckResult:
        found = self.queries.strata(self.plan)
        m, plan = self.manifest, self.plan
        self.strata = {c.value: (found.get((plan.group_a, c.value)), found.get((plan.group_b, c.value)))
                       for c in self.scope_strata}
        if len(self.scope_strata) < 2:
            raise Skip("single_stratum", f"Only one {m.stratum.noun} is in scope, so there is nothing to break down.")
        gap_ids = []
        for c in self.covered():
            a, b = self.strata[c.value]
            self._add_pair(f"{self.by}.{c.key}", f"{m.stratum.column}:{c.key}", (a, b), "strata_v1")  # type: ignore[arg-type]
            gap_ids.append(f"{self.by}.{c.key}.gap")
            if self.metric.kind == "rate" and self.baseline_gap is not None:
                for side, t in zip(SIDES, (a, b), strict=True):
                    whole = self.facts[f"observed.{side}.eligible"].value
                    self.facts.add(f"{self.by}.{c.key}.{side}.share", "weight", Fraction(t.eligible or 0) / whole, "share",  # type: ignore[union-attr]
                                   subject=side, scope=f"{m.stratum.column}:{c.key}", transform="stratum eligible / group eligible",
                                   inputs=[f"{self.by}.{c.key}.{side}.eligible", f"observed.{side}.eligible"])
        signs, base = self.directions(), direction(self.baseline_gap)
        tally = {
            "comparable": len(signs),
            "same": sum(d == base for d in signs.values() if base in verdicts.OPPOSITE),
            "opposite": sum(d == verdicts.OPPOSITE.get(base) for d in signs.values()),
            "tied": sum(d == "tied" for d in signs.values()),
        }
        ids = [self.facts.add(f"{self.by}.{name}", "tally", n, "count", subject="pair", scope=f"by {m.stratum.noun}",
                              inputs=gap_ids, transform=f"number of strata: {name}") for name, n in tally.items()]
        if not signs:
            outcome = "undefined"
        elif self.is_complete_reversal():
            outcome = "complete_reversal"
        elif len(set(signs.values())) == 1 and base in signs.values():
            outcome = "same_direction"
        elif {"lower", "higher"} <= set(signs.values()):
            outcome = "mixed"
        else:
            outcome = "partly_tied" if "tied" in signs.values() else "opposite_direction"
        notices = [f"{c.label} cannot be compared and is left out of these counts." for c in self.uncovered()]
        summary = (f"{tally['opposite']} of {tally['comparable']} {m.stratum.noun_plural} run opposite to the overall result, "
                   f"{tally['same']} agree and {tally['tied']} tie.")
        return CheckResult(self.by, "", "completed", summary, outcome=outcome, fact_ids=ids + gap_ids, notices=notices)

    def _fixed_mix(self, name: str) -> CheckResult:
        self._require_rate()
        self._require_full_strata()
        rates, keys = self.rates(), [c.key for c in self.scope_strata]
        scope, prefix = f"mix:{name}", f"mix.{name}"
        weights = self._add_weights(prefix, scope, name, keys)
        a, b = self._add_mix(prefix, scope, weights, rates, contributions=True)
        self.mixes[name] = (a, b)
        ids = [f"{prefix}.a.rate", f"{prefix}.b.rate", f"{prefix}.gap"]
        return CheckResult(f"mix_{name}", "", "completed", self._flip_summary(a - b, f"{prefix}.gap"),
                           outcome=self._versus_baseline(a - b), fact_ids=ids)

    def _add_weights(self, prefix: str, scope: str, name: str, keys: list[str]) -> dict[str, Fraction]:
        eligible = {c.key: sum(t.eligible or 0 for t in self.strata[c.value]) for c in self.scope_strata}  # type: ignore
        grand = sum(eligible.values())
        weights = {"pooled": lambda k: Fraction(eligible[k], grand), "equal": lambda k: Fraction(1, len(keys)),
                   "custom": lambda k: self.custom[k]}[name]  # type: ignore[index]
        how = {"pooled": "combined stratum eligible / combined eligible", "equal": "1 / number of strata", "custom": "chosen share"}[name]
        for k in keys:
            # Every row in the denominator shapes a pooled weight, so every row is part of its lineage.
            inputs = [f"{self.by}.{j}.{s}.eligible" for j in keys for s in SIDES] if name == "pooled" else []
            self.facts.add(f"{prefix}.weight.{k}", "weight", weights(k), "share", subject="pair", scope=scope, inputs=inputs, transform=how)
        return {k: weights(k) for k in keys}

    def _path(self, spec: ScenarioSpec) -> CheckResult:
        """Move each group's own mix toward one target with its stratum rates held fixed.

        The gap is then a straight line from the observed gap D0 to the target gap D1, so it can
        cross zero once, at t = D0 / (D0 - D1).
        """
        self._require_rate()
        self._require_full_strata()
        rates, keys, add = self.rates(), [c.key for c in self.scope_strata], self.facts.add
        target = self._add_weights("path.target", "path", spec.target or "", keys)
        a, b = self._add_mix("path.target", "path", target, rates, contributions=False)
        start, end, t = self.baseline_gap, a - b, spec.position.fraction()  # type: ignore[union-attr]
        if start is None:
            raise Skip("baseline_undefined", "There is no overall gap to start from.")
        status = ("always_tied" if start == end == 0 else "starts_tied" if start == 0 else "ties_at_target" if end == 0
                  else "reverses" if start * end < 0 else "no_crossing")
        tipping = None
        if start != end and status != "no_crossing":
            tipping = start / (start - end)
            add("path.tipping", "threshold", tipping, "share", subject="pair", scope="path", inputs=["observed.gap", "path.target.gap"],
                transform="observed gap / (observed gap - target gap)")
        add("path.position", "parameter", t, "share", subject="pair", scope="path", transform="chosen position")
        values = []
        for index, side in enumerate(SIDES):
            inputs = []
            for k in keys:
                own = self.facts[f"{self.by}.{k}.{side}.share"].value
                add(f"path.at.{side}.weight.{k}", "weight", own + t * (target[k] - own), "share", subject=side, scope="path",
                    inputs=[f"{self.by}.{k}.{side}.share", f"path.target.weight.{k}", "path.position"],
                    transform="own share + position * (target share - own share)")
                inputs += [f"path.at.{side}.weight.{k}", f"{self.by}.{k}.{side}.rate"]
            values.append((sum(self.facts[f"path.at.{side}.weight.{k}"].value * rates[k][index] for k in keys), inputs))
        digits = pair_decimals(values[0][0], values[1][0])
        for side, (value, inputs) in zip(SIDES, values, strict=True):
            add(f"path.at.{side}.rate", "weighted_rate", value, "percent", subject=side, scope="path", inputs=inputs, decimals=digits,
                transform="sum of weight * stratum rate")
        gap = values[0][0] - values[1][0]
        if gap != start + t * (end - start):
            raise ArithmeticError("the path is not a straight line")
        add("path.at.gap", "difference", gap, "percentage_points", subject="pair", scope="path",
            inputs=["path.at.a.rate", "path.at.b.rate"], transform="a - b")
        self.path = {"target": spec.target, "status": status, "tipping": tipping}
        ids = ["observed.gap", "path.target.gap", *(["path.tipping"] if tipping is not None else []), "path.at.gap"]
        return CheckResult("path", "", "completed", self._path_summary(status, tipping, spec.target or ""), outcome=status, fact_ids=ids)

    def _path_summary(self, status: str, tipping: Fraction | None, target: str) -> str:
        goal = {"equal": "an equal", "pooled": "the pooled", "custom": "your own"}[target] + f" {self.manifest.stratum.noun} mix"
        if status == "reverses":
            return (f"Moving both groups toward {goal}, the first tie comes {percent_text(tipping)} of the way. "  # type: ignore[arg-type]
                    "Any further and the ranking reverses. This is the earliest tie on this path, not the smallest change of any kind.")
        return {
            "no_crossing": f"Moving both groups all the way to {goal} never ties or reverses the result.",
            "ties_at_target": f"The groups tie only on reaching {goal}. The ranking does not reverse.",
            "starts_tied": f"The groups start tied, and any move toward {goal} breaks the tie.",
            "always_tied": f"The groups stay tied all the way to {goal}.",
        }[status]

    def _add_mix(self, prefix: str, scope: str, weights: dict[str, Fraction], rates: dict, *, contributions: bool) -> tuple:
        values = [mix_value(weights, rates, side) for side in (0, 1)]
        decimals = pair_decimals(*values)
        for index, side in enumerate(SIDES):
            inputs = []
            for k in weights:
                parts = [f"{prefix}.weight.{k}", f"{self.by}.{k}.{side}.rate"]
                if contributions:
                    parts = [self.facts.add(f"{prefix}.{side}.contribution.{k}", "contribution", weights[k] * rates[k][index], "percent",
                                            subject=side, scope=scope, inputs=parts, transform="weight * stratum rate")]
                inputs += parts
            self.facts.add(f"{prefix}.{side}.rate", "weighted_rate", values[index], "percent", subject=side, scope=scope,
                           inputs=inputs, decimals=decimals, transform="sum of weight * stratum rate")
        self.facts.add(f"{prefix}.gap", "difference", values[0] - values[1], "percentage_points", subject="pair", scope=scope,
                       inputs=[f"{prefix}.a.rate", f"{prefix}.b.rate"], transform="a - b")
        return values[0], values[1]

    def _mix_bounds(self) -> CheckResult:
        self._require_rate()
        self._require_full_strata()
        rates = self.rates()
        if self.floor > Fraction(1, len(rates)):
            raise Skip("infeasible_floor", "The minimum share is too large for this many levels.")
        bounds = common_mix_bounds(rates, self.floor)
        add = self.facts.add
        add("bounds.floor", "parameter", bounds.floor, "share", subject="pair", scope="bounds", transform="chosen minimum share")
        add("bounds.free", "weight", bounds.free, "share", subject="pair", scope="bounds", inputs=["bounds.floor"],
            transform="1 - k * floor")
        gaps = [f"{self.by}.{k}.gap" for k in bounds.keys]
        for name, end in (("lower", bounds.lower), ("upper", bounds.upper)):
            for k in bounds.keys:
                add(f"bounds.{name}.weight.{k}", "weight", end.weights[k], "share", subject="pair", scope=f"bounds:{name}",
                    inputs=["bounds.floor", "bounds.free", *gaps], transform="floor, plus the free mass on the extreme stratum")
            self._add_mix(f"bounds.{name}", f"bounds:{name}", end.weights, rates, contributions=False)
        if bounds.tie:
            for k in bounds.keys:
                add(f"bounds.tie.weight.{k}", "weight", bounds.tie[k], "share", subject="pair", scope="bounds:tie",
                    inputs=[f"bounds.lower.weight.{k}", f"bounds.upper.weight.{k}", "bounds.lower.gap", "bounds.upper.gap"],
                    transform="blend of both endpoint mixes that gives a gap of zero")
        for name, value in (("lower", bounds.critical_lower), ("upper", bounds.critical_upper)):
            if value is not None:
                add(f"bounds.critical_floor.{name}", "threshold", value, "share", subject="pair", scope="bounds", inputs=gaps,
                    transform=f"minimum share at which the {name} bound is exactly zero")
        self.bounds = bounds
        lo, hi = bounds.lower.gap, bounds.upper.gap
        outcome = "always_lower" if hi < 0 else "always_higher" if lo > 0 else "always_tied" if bounds.every_mix_ties else "either_side"
        ids = [f"bounds.{n}.{x}" for n in ("lower", "upper") for x in ("gap", "a.rate", "b.rate")] + ["bounds.floor"]
        summary = f"Any shared mix gives a gap from {display(lo, 'percentage_points')} to {display(hi, 'percentage_points')}."
        return CheckResult("mix_bounds", "", "completed", summary, outcome=outcome, fact_ids=ids)

    def _omit_one(self) -> CheckResult:
        noun = self.manifest.stratum
        if self.plan.filters and self.plan.filters[0].exclusion:
            raise Skip("omission_active", f"One {noun.noun} is already left out. Removing more than one is out of scope.")
        self._require_full_strata()
        if self.baseline_gap is None:
            raise Skip("baseline_undefined", "There is no overall direction to compare with.")
        ids, flips, base = [], [], direction(self.baseline_gap)
        for c in self.scope_strata:
            found = self.queries.omission(self.plan, c.value, c.key)
            pair = (found[self.plan.group_a], found[self.plan.group_b])
            gap = self._add_pair(f"omit.{c.key}", f"omission:{c.key}", pair, f"omission_v1.{c.key}")
            self.omissions[c.value] = gap
            if gap is not None:
                ids.append(f"omit.{c.key}.gap")
                if direction(gap) == verdicts.OPPOSITE.get(base):
                    flips.append(c)
        tested = self.facts.add("omit.tested", "tally", len(ids), "count", subject="pair", scope="omission", inputs=ids,
                                transform="number of single omissions tested")
        flipped = self.facts.add("omit.flips", "tally", len(flips), "count", subject="pair", scope="omission", inputs=ids,
                                 transform="number of single omissions that reverse a non-tied result")
        if base == "tied":
            summary = "The overall result is tied, so an omission cannot reverse it."
        elif flips:
            summary = f"{len(flips)} of {len(ids)} {noun.noun} exclusions {'changes' if len(flips) == 1 else 'change'} the ranking."
        else:
            summary = "No single omission reversed this comparison."
        return CheckResult("omit_one", "", "completed", summary, outcome="flips" if flips else "no_flip", fact_ids=[tested, flipped, *ids])

    def _versus_baseline(self, gap: Fraction) -> str:
        new, base = direction(gap), direction(self.baseline_gap)
        if new == base:
            return "same_direction"
        return "flips" if verdicts.OPPOSITE.get(base) == new else "changes_tie"

    def _flip_summary(self, gap: Fraction, fact_id: str) -> str:
        verb = {"same_direction": "keeps", "flips": "reverses", "changes_tie": "changes"}[self._versus_baseline(gap)]
        return f"This mix {verb} the overall direction. The gap becomes {self.facts[fact_id].display}."

    # -- results ------------------------------------------------------------------------------

    def coverage(self) -> dict:
        tally = {s: sum(r.status == s for r in self.results.values()) for s in ("completed", "skipped", "failed")}
        if self.baseline_gap is None:
            status = "blocked"
        elif tally["failed"] or self.strata is None or self.uncovered():
            status = "partial"
        else:
            status = "complete"
        return {"status": status, "eligible": tally["completed"] + tally["failed"], **tally,
                "uncovered": [c.key for c in self.uncovered()] if self.strata is not None else []}

    def bounds_dump(self) -> dict | None:
        b = self.bounds
        if b is None or self.strata is None:
            return None

        def end(e) -> dict:
            return {"gap": rational(e.gap), "a": rational(e.a), "b": rational(e.b), "extreme": e.extreme,
                    "equivalent": list(e.equivalent), "weights": {k: rational(w) for k, w in e.weights.items()}}

        question = None
        if self.plan.scope in SHARED_SCOPES:
            holds, endpoint = b.answer(self.plan.scope, self.plan.operator)
            question = {"quantifier": self.plan.scope, "operator": self.plan.operator, "holds": holds, "decided_by": endpoint}
        return {
            "k": len(b.keys),
            "floor": rational(b.floor),
            "free": rational(b.free),
            "strata": [{"key": c.key, "gap": rational(b.gaps[c.key]),
                        **{s: {"events": str(t.events), "eligible": str(t.eligible), "row_ids": list(t.row_ids)}  # type: ignore[union-attr]
                           for s, t in zip(SIDES, self.strata[c.value], strict=True)}} for c in self.scope_strata],
            "lower": end(b.lower),
            "upper": end(b.upper),
            "tie": {k: rational(w) for k, w in b.tie.items()} if b.tie else None,
            "every_mix_ties": b.every_mix_ties,
            "critical_floor": {"lower": rational(b.critical_lower) if b.critical_lower is not None else None,
                               "upper": rational(b.critical_upper) if b.critical_upper is not None else None},
            "capabilities": b.capabilities,
            "question": question,
        }

    @property
    def failed(self) -> list[str]:
        return [r.check_id for r in self.results.values() if r.status == "failed"]

    def verdict(self) -> dict:
        claim, found = verdicts.judge(self), verdicts.findings(self)
        return {
            "observed": direction(self.baseline_gap),
            "claim": claim.dump(),
            "findings": [f.dump() for f in found],
            "coverage": self.coverage(),
            "headline": verdicts.headline(self, claim),
            "qualification": next((f.title for f in found if f.kind != "direction_preserved"), None),
            "normalized_claim": f"{assertion_text(self.manifest, self.plan)}{'?' if self.plan.operator == 'compare' else '.'}",
        }

    def core(self) -> dict:
        """Everything the analysis digest covers. No wording, timing, ids of runs or display strings."""
        claim = verdicts.judge(self)
        return {
            "facts": [f.core() for f in self.facts],
            "bounds": self.bounds_dump(),
            "checks": [r.core() for r in self.results.values()],
            "verdict": {"observed": direction(self.baseline_gap), "claim": claim.core(),
                        "findings": [f.id for f in verdicts.findings(self)], "coverage": self.coverage()},
        }

    def analysis_digest(self) -> str:
        return digest(self.core())


# --- scenarios -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Resolved:
    """A scenario turned into an ordinary plan, a floor and the facts to put on screen."""

    plan: Plan
    floor: Fraction | None
    view: str  # prefix of the facts to show: observed, mix.pooled, bounds.lower ... or bounds


VIEWS = {"observed": "observed", "pooled": "mix.pooled", "equal": "mix.equal", "weights": "mix.custom", "path": "path.at"}


def check_weights(spec: ScenarioSpec, dataset: Dataset, plan: Plan) -> None:
    """Nothing is rescaled. Weights that do not add up go back to the person who set them."""
    noun, keys = dataset.manifest.stratum, [c.key for c in strata_in_scope(dataset, plan)]
    if set(spec.weights or {}) != set(keys):
        raise unsupported(f"Give one share for each {noun.noun} in scope.", "weights_keys", choices=keys)
    total = sum(w.fraction() for w in spec.weights.values())  # type: ignore[union-attr]
    if total != 1:
        raise unsupported(f"The shares add up to {percent_text(total)}. They must total exactly 100%.", "weights_total",
                          details={"total": rational(total)})


def resolve_scenario(dataset: Dataset, plan: Plan, spec: ScenarioSpec = OBSERVED) -> Resolved:
    from ..registry import check_floor, validate_plan

    if spec.kind in VIEWS:
        if spec.weights is not None:
            check_weights(spec, dataset, plan)
        if spec.position is not None and spec.position.fraction() > 1:
            raise unsupported("The position on a path runs from 0% to 100%.", "invalid_position")
        return Resolved(plan, None, VIEWS[spec.kind])
    if spec.kind == "omission":
        # Leaving a level out defines a new population. It clears any share floor.
        reset = plan.replace(scope="overall", minimum_share=None) if plan.scope in SHARED_SCOPES else plan
        chosen = omission_filter(dataset, reset, spec.omit_stratum or "")
        return Resolved(validate_plan(reset.replace(filters=[chosen]), dataset), None, "observed")
    floor = spec.minimum_share.fraction()  # type: ignore[union-attr]
    check_floor(floor, dataset, plan)
    if plan.scope in SHARED_SCOPES:
        plan = plan.replace(minimum_share=Rational.of(floor))
    return Resolved(plan, floor, f"bounds.{spec.endpoint}" if spec.kind == "endpoint" else "bounds")


def computation_digest(dataset: Dataset, plan: Plan, spec: ScenarioSpec) -> str:
    """Identifies the inputs of a computation. Opaque snapshot ids never enter it."""
    return digest({
        "plan": plan.canonical(),
        "scenario": spec.model_dump(mode="json"),
        "data": dataset.csv_digest,
        "manifest": dataset.manifest_digest,
        "registry": REGISTRY_REVISION,
        "engine": ENGINE_VERSION,
    })


def analyze(dataset: Dataset, plan: Plan, spec: ScenarioSpec = OBSERVED) -> Analysis:
    resolved = resolve_scenario(dataset, plan, spec)
    return Analysis(dataset, resolved.plan, resolved.floor, spec).run()


def evaluate_assertion(dataset: Dataset, plan: Plan) -> Analysis:
    """Recompute one assertion from source, running only the checks its truth depends on."""
    needed = ("baseline", f"by_{dataset.manifest.stratum.column}")
    return Analysis(dataset, plan).run(needed + (("mix_bounds",) if plan.scope in SHARED_SCOPES else ()))
