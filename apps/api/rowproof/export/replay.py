#!/usr/bin/env python3
"""Verify a Rowproof evidence bundle offline, using only the Python standard library.

    python3 replay.py --verify

It rebuilds every number, bound, verdict and checked sentence from data.csv with its own arithmetic
and compares them with the files in this directory. It runs no SQL and no code from the bundle.

Exit codes: 0 everything matches, 1 something differs, 2 unsupported or malformed input.
"""

import csv
import hashlib
import io
import json
import re
import sys
from fractions import Fraction as F
from pathlib import Path
from statistics import fmean

BUNDLE_VERSION = 3
ENGINE_VERSIONS = {"1.2.0", "1.2.1"}
REQUIRED = (
    "manifest.json", "data.csv", "plan.json", "scenario.json", "facts.json", "checks.json", "bounds.json",
    "clauses.json", "queries.sql", "parameters.json", "trace.json", "report.md", "README.txt", "replay.py",
)
PLAN_FIELDS = {
    "schema_version", "dataset_id", "dimension", "group_a", "group_b", "metric", "operator", "scope", "filters",
    "stratify_by", "magnitude", "minimum_share",
}
SHARED = ("exists_shared", "every_shared")
FLIP = {"lower": "higher", "higher": "lower"}
WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()


class Malformed(Exception):
    """The bundle cannot be interpreted (exit 2)."""


class Mismatch(Exception):
    """The bundle is readable but something in it is not true (exit 1)."""


def need(condition, message, kind=Malformed):
    if not condition:
        raise kind(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rat(x):
    return {"numerator": str(x.numerator), "denominator": str(x.denominator)}


def unrat(d):
    need(isinstance(d, dict) and set(d) == {"numerator", "denominator"}, "bad fraction")
    need(all(isinstance(v, str) and re.fullmatch(r"-?\d{1,600}", v) for v in d.values()), "bad fraction")
    need(int(d["denominator"]) > 0, "bad fraction")
    return F(int(d["numerator"]), int(d["denominator"]))


def sign(x):
    return "lower" if x < 0 else "higher" if x > 0 else "tied"


# --- number display --------------------------------------------------------------------------


def places(x, n):
    """Round half up, away from zero."""
    q = int(abs(x) * 10**n + F(1, 2))
    body = str(q // 10**n) + ("." + str(q % 10**n).zfill(n) if n else "")
    return "-" + body if x < 0 and q else body


def enough(values):
    values = {F(0), *values}
    n = 2
    while len({places(v, n) for v in values}) != len(values):
        n += 1
    return n


def show(x, unit, n=None, signed=False, legacy=False):
    plus = "+" if x > 0 and (signed or unit in ("percentage_points", "relative_percent")) else ""
    if unit == "count":
        return plus + format(int(x), ",")
    tail = " pp" if unit == "percentage_points" else "%"
    digits = enough([x * 100]) if n is None else n
    # Archived 1.2.0 reports capped precision at twelve decimal places.
    return plus + places(x * 100, min(digits, 12) if legacy else digits) + tail


# --- independent analysis --------------------------------------------------------------------


class Study:
    def __init__(self, manifest, rows, plan, floor, spec=None, *, legacy=False):
        self.legacy = legacy
        self.m, self.plan, self.floor = manifest, plan, floor
        self.spec = spec or {"kind": "observed"}
        self.metric = manifest["metrics"][plan["metric"]]
        self.rate = self.metric["kind"] == "rate"
        self.by = "by_" + manifest["stratum"]["column"]
        chosen = plan["filters"][0]["values"] if plan["filters"] else None
        self.cats = [c for c in manifest["stratum"]["categories"] if chosen is None or c["value"] in chosen]
        self.keys = [c["key"] for c in self.cats]
        gcol, scol, rid = manifest["group"]["column"], manifest["stratum"]["column"], manifest["row_id_column"]
        self.cell = {}
        for row in rows:
            for side in "ab":
                if row[gcol] == plan["group_" + side]:
                    e = sum(row[c] for c in self.metric["events"])
                    n = sum(row[c] for c in self.metric["eligible"]) if self.rate else 1
                    self.cell[side, row[scol]] = (e, n, row[rid])
        for c in self.cats:
            for side in "ab":
                need((side, c["value"]) in self.cell, "a group has no record for " + c["value"], Mismatch)
                need(self.cell[side, c["value"]][1] > 0, "a denominator is zero", Mismatch)
        self.facts, self.checks = {}, []
        self.gaps = {}
        self.bounds = None
        self.mix = {}
        self.omitted = {}
        self.build()

    def put(self, name, kind, unit, value, rows, n=None, signed=False):
        self.facts[name] = {
            "id": name, "kind": kind, "unit": unit, **rat(F(value)), "row_ids": sorted(set(rows)),
            "scale": "1" if unit == "count" else "100",
            "display": show(F(value), unit, n, signed, self.legacy),
        }

    def pair(self, prefix, cats):
        """Totals over some strata for both groups, and their gap."""
        value, ids = {}, {}
        for side in "ab":
            cells = [self.cell[side, c["value"]] for c in cats]
            ids[side] = [x[2] for x in cells]
            e, n = sum(x[0] for x in cells), sum(x[1] for x in cells)
            self.put(f"{prefix}.{side}.events", "sum", "count", e, ids[side])
            if self.rate:
                self.put(f"{prefix}.{side}.eligible", "sum", "count", n, ids[side])
            value[side] = F(e, n) if self.rate else F(e)
        if self.rate:
            digits = enough([100 * v for v in value.values()])
            for side in "ab":
                self.put(f"{prefix}.{side}.rate", "ratio", "percent", value[side], ids[side], digits)
        gap = value["a"] - value["b"]
        self.put(prefix + ".gap", "difference", "percentage_points" if self.rate else "count", gap, ids["a"] + ids["b"], signed=True)
        return value["a"], value["b"], gap

    def check(self, name, outcome=None, skipped=None):
        self.checks.append({"check_id": name, "status": "skipped" if skipped else "completed", "outcome": outcome, "reason_code": skipped})

    def build(self):
        cats, keys, k = self.cats, self.keys, len(self.cats)
        everyone = [self.cell[s, c["value"]][2] for c in cats for s in "ab"]
        rows_of = {s: [self.cell[s, c["value"]][2] for c in cats] for s in "ab"}
        self.a, self.b, self.gap = self.pair("observed", cats)
        base = sign(self.gap)
        if self.rate and self.b:
            self.put("observed.relative", "relative_change", "relative_percent", self.gap / self.b, everyone)
        self.check("baseline", base)
        small = self.rate and any(self.cell[s, c["value"]][1] < 30 for c in cats for s in "ab")
        self.check("data_quality", "small_samples" if small else "clean")

        if k < 2:
            need(self.spec["kind"] not in ("weights", "path"), "a mix needs at least two levels")
            for name in (self.by, "mix_pooled", "mix_equal", "mix_bounds"):
                self.check(name, skipped="single_stratum" if self.rate or name == self.by else "count_metric")
            self.check("omit_one", skipped="omission_active" if self.omission() else "single_stratum")
            return

        rates = {}
        for c in cats:
            a, b, gap = self.pair(f"{self.by}.{c['key']}", [c])
            rates[c["key"]], self.gaps[c["key"]] = (a, b), gap
            if self.rate:
                for s in "ab":
                    whole = sum(self.cell[s, x["value"]][1] for x in cats)
                    self.put(f"{self.by}.{c['key']}.{s}.share", "weight", "share", F(self.cell[s, c["value"]][1], whole), rows_of[s])
        signs = [sign(g) for g in self.gaps.values()]
        tally = {"comparable": k, "same": signs.count(base) if base != "tied" else 0,
                 "opposite": signs.count(FLIP.get(base)), "tied": signs.count("tied")}
        for name, n in tally.items():
            self.put(f"{self.by}.{name}", "tally", "count", n, everyone)
        self.reversal = self.rate and base in FLIP and tally["opposite"] == k
        if self.reversal:
            outcome = "complete_reversal"
        elif len(set(signs)) == 1 and signs[0] == base:
            outcome = "same_direction"
        elif "lower" in signs and "higher" in signs:
            outcome = "mixed"
        else:
            outcome = "partly_tied" if "tied" in signs else "opposite_direction"
        self.check(self.by, outcome)

        if self.rate:
            both = {c["key"]: self.cell["a", c["value"]][1] + self.cell["b", c["value"]][1] for c in cats}
            for name in ("pooled", "equal"):
                w = {x: F(both[x], sum(both.values())) if name == "pooled" else F(1, k) for x in keys}
                self.weighted(f"mix.{name}", w, rates, everyone, rows_of if name == "equal" else None)
                new = self.mix[f"mix.{name}"]
                now = sign(new)
                self.check(f"mix_{name}", "same_direction" if now == base else "flips" if FLIP.get(base) == now else "changes_tie")
            self.extremes(rates, everyone)
        else:
            for name in ("mix_pooled", "mix_equal", "mix_bounds"):
                self.check(name, skipped="count_metric")

        if self.omission():
            self.check("omit_one", skipped="omission_active")
        else:
            for c in cats:
                self.omitted[c["key"]] = self.pair(f"omit.{c['key']}", [x for x in cats if x is not c])[2]
            flips = sum(sign(g) == FLIP.get(base) for g in self.omitted.values())
            self.put("omit.tested", "tally", "count", k, everyone)
            self.put("omit.flips", "tally", "count", flips, everyone)
            self.check("omit_one", "flips" if flips else "no_flip")
        if self.spec["kind"] in ("weights", "path"):
            need(self.rate, "weights need a rate")
            self.chosen(rates, everyone, rows_of, both)

    def chosen(self, rates, everyone, rows_of, both):
        """The reader's own mix, or a path from each group's observed mix to a shared target."""
        path, keys = self.spec["kind"] == "path", self.keys
        goal = self.spec["target"] if path else "custom"
        if goal == "custom":
            given = self.spec["weights"]
            need(isinstance(given, dict) and set(given) == set(keys), "the chosen shares do not fit the levels")
            w = {x: unrat(given[x]) for x in keys}
            need(sum(w.values()) == 1 and min(w.values()) >= 0, "the chosen shares do not total 100%")
        else:
            w = {x: F(both[x], sum(both.values())) if goal == "pooled" else F(1, len(keys)) for x in keys}
        name = "path.target" if path else "mix.custom"
        self.weighted(name, w, rates, everyone, rows_of if goal != "pooled" else None)
        end, start, base = self.mix[name], self.gap, sign(self.gap)
        if not path:
            now = sign(end)
            self.check("mix_custom", "same_direction" if now == base else "flips" if FLIP.get(base) == now else "changes_tie")
            return
        t = unrat(self.spec["position"])
        need(0 <= t <= 1, "the position is off the path")
        if start == 0:
            status = "always_tied" if end == 0 else "starts_tied"
        elif end == 0:
            status = "ties_at_target"
        else:
            status = "no_crossing" if sign(start) == sign(end) else "reverses"
        if status not in ("always_tied", "no_crossing"):
            at = abs(start) / (abs(start) + abs(end))  # the two gaps never share a sign here
            need(start + at * (end - start) == 0, "the tipping point does not tie", Mismatch)
            self.put("path.tipping", "threshold", "share", at, everyone)
        self.put("path.position", "parameter", "share", t, [])
        value = {}
        for i, s in enumerate("ab"):
            whole = sum(self.cell[s, c["value"]][1] for c in self.cats)
            rows = everyone if goal == "pooled" else rows_of[s]
            for c in self.cats:
                self.put(f"path.at.{s}.weight.{c['key']}", "weight", "share", (1 - t) * F(self.cell[s, c["value"]][1], whole) + t * w[c["key"]], rows)
            value[s] = (1 - t) * (self.a, self.b)[i] + t * sum(w[x] * rates[x][i] for x in keys)
        digits = enough([100 * v for v in value.values()])
        for s in "ab":
            self.put(f"path.at.{s}.rate", "weighted_rate", "percent", value[s], everyone if goal == "pooled" else rows_of[s], digits)
        self.put("path.at.gap", "difference", "percentage_points", value["a"] - value["b"], everyone)
        self.check("path", status)

    def omission(self):
        return bool(self.plan["filters"] and self.plan["filters"][0]["exclusion"])

    def weighted(self, prefix, w, rates, everyone, own_rows):
        """Both groups under one mix. own_rows is set when the weights do not depend on the data."""
        contributions = prefix.startswith("mix.")
        for x in w:
            self.put(f"{prefix}.weight.{x}", "weight", "share", w[x], [] if own_rows else everyone)
        value = [sum(w[x] * rates[x][i] for x in w) for i in (0, 1)]
        digits = enough([100 * v for v in value])
        for i, s in enumerate("ab"):
            if contributions:
                for c in self.cats:
                    x = c["key"]
                    rows = [self.cell[s, c["value"]][2]] if own_rows else everyone
                    self.put(f"{prefix}.{s}.contribution.{x}", "contribution", "percent", w[x] * rates[x][i], rows)
            self.put(f"{prefix}.{s}.rate", "weighted_rate", "percent", value[i], own_rows[s] if own_rows else everyone, digits)
        self.put(prefix + ".gap", "difference", "percentage_points", value[0] - value[1], everyone)
        self.mix[prefix] = value[0] - value[1]

    def extremes(self, rates, everyone):
        k, f, d = len(self.keys), self.floor, self.gaps
        need(0 <= f <= F(1, k), "the minimum share is infeasible")
        total, free = sum(d.values()), 1 - k * f
        self.put("bounds.floor", "parameter", "share", f, [])
        self.put("bounds.free", "weight", "share", free, [])
        ends = {}
        for name, target in (("lower", min(d.values())), ("upper", max(d.values()))):
            ties = [x for x in self.keys if d[x] == target]
            w = {x: f + (free if x == ties[0] else 0) for x in self.keys}
            self.weighted("bounds." + name, w, rates, everyone, None)
            gap = f * total + free * target
            need(gap == self.mix["bounds." + name], "internal arithmetic disagreement", Mismatch)
            ends[name] = {"gap": rat(gap), "a": rat(sum(w[x] * rates[x][0] for x in w)), "b": rat(sum(w[x] * rates[x][1] for x in w)),
                          "extreme": ties[0], "equivalent": ties, "weights": {x: rat(v) for x, v in w.items()}, "_w": w, "_g": gap}
        lo, hi = ends["lower"].pop("_g"), ends["upper"].pop("_g")
        wl, wu = ends["lower"].pop("_w"), ends["upper"].pop("_w")
        self.lo, self.hi = lo, hi
        tie = None
        if lo <= 0 <= hi:
            part = hi / (hi - lo) if lo < hi else F(1)
            tie = {x: part * wl[x] + (1 - part) * wu[x] for x in self.keys}
            for x, v in tie.items():
                self.put("bounds.tie.weight." + x, "weight", "share", v, everyone)
        critical = {}
        for name, target in (("lower", min(d.values())), ("upper", max(d.values()))):
            at = target / (k * target - total) if k * target != total else None
            critical[name] = rat(at) if at is not None and 0 < at <= F(1, k) else None
            if critical[name]:
                self.put("bounds.critical_floor." + name, "threshold", "share", at, everyone)
        question = None
        if self.plan["scope"] in SHARED:
            holds, end = self.shared_answer()
            question = {"quantifier": self.plan["scope"], "operator": self.plan["operator"], "holds": holds, "decided_by": end}
        self.bounds = {
            "k": k, "floor": rat(f), "free": rat(free),
            "strata": [{"key": c["key"], "gap": rat(d[c["key"]]), **{
                s: {"events": str(self.cell[s, c["value"]][0]), "eligible": str(self.cell[s, c["value"]][1]),
                    "row_ids": [self.cell[s, c["value"]][2]]} for s in "ab"}} for c in self.cats],
            "lower": ends["lower"], "upper": ends["upper"],
            "tie": {x: rat(v) for x, v in tie.items()} if tie else None,
            "every_mix_ties": lo == hi == 0, "critical_floor": critical,
            "capabilities": {"can_be_lower": lo < 0, "must_be_lower": hi < 0, "can_be_higher": hi > 0,
                             "must_be_higher": lo > 0, "can_tie": lo <= 0 <= hi},
            "question": question,
        }
        self.check("mix_bounds", "always_lower" if hi < 0 else "always_higher" if lo > 0 else "always_tied" if lo == hi else "either_side")

    def shared_answer(self):
        less, some = self.plan["operator"] == "lt", self.plan["scope"] == "exists_shared"
        end = "lower" if less == some else "upper"
        gap = self.lo if end == "lower" else self.hi
        return (gap < 0 if less else gap > 0), end

    # -- verdict ------------------------------------------------------------------------------

    def claim(self):
        out = {"status": None, "reason_code": None, "possibility": None, "counterexample": None, "witness": None, "magnitude": None}

        def done(status, code, **more):
            return {**out, "status": status, "reason_code": code, **more}

        op, scope = self.plan["operator"], self.plan["scope"]
        if op == "compare":
            return done("descriptive_only", "neutral_question")
        want = "lower" if op == "lt" else "higher"
        if scope in SHARED:
            if self.bounds is None:
                return done("insufficient_data", "incomplete_coverage", possibility="unresolved" if scope == "exists_shared" else None)
            holds, end = self.shared_answer()
            if scope == "every_shared":
                return done("supported", "bound_proves_all", witness=end) if holds else done("contradicted", "counterexample_mix", counterexample=end)
            if holds:
                return done("supported", "witness_found", possibility="possible", witness=end)
            return done("contradicted", "blocked_by_bound", possibility="impossible", counterexample=end)
        if scope == "every_stratum":
            signs = {x: sign(g) for x, g in self.gaps.items()} or {self.keys[0]: sign(self.gap)}
            bad = [x for x, s in signs.items() if s != want]
            if bad:
                return done("contradicted", "counterexample", counterexample=bad[0])
            return done("supported", "all_strata_agree") if len(signs) > 1 else done("insufficient_data", "incomplete_coverage")
        size = self.plan["magnitude"]
        if size is None:
            now = sign(self.gap)
            return done("supported", "direction_holds") if now == want else done("contradicted", "tied" if now == "tied" else "wrong_direction")
        if size["kind"] == "relative_percent" and self.b == 0:
            return done("insufficient_data", "zero_reference")
        toward = -self.gap if op == "lt" else self.gap
        actual = 100 * (toward / self.b if size["kind"] == "relative_percent" else toward)
        stated, digits = F(size["value"]), len(size["value"].partition(".")[2])
        ok = {"rounded": F(places(actual, digits)) == stated, "exact": actual == stated,
              "at_least": actual >= stated, "at_most": actual <= stated}[size["comparator"]]
        magnitude = {"direction_holds": toward > 0, "size_holds": ok, "actual": rat(actual)}
        if toward <= 0:
            return done("contradicted", "wrong_direction", magnitude=magnitude)
        return done("supported", "magnitude_holds", magnitude=magnitude) if ok else done("contradicted", "wrong_magnitude", magnitude=magnitude)

    def findings(self):
        base = sign(self.gap)
        if base == "tied":
            return []
        flip, found = FLIP[base], []  # (family, -change, id)
        signs = [sign(g) for g in self.gaps.values()]
        if signs and self.reversal:
            found.append((0, -max(abs(g - self.gap) for g in self.gaps.values()), "finding.reversal"))
        elif len({s for s in signs if s != "tied"}) == 2:
            first = self.plan["scope"] == "every_stratum" or (not self.legacy and self.plan["scope"] == "overall")
            found.append((0 if first else 2, F(0), "finding.mixed"))
        for name in ("pooled", "equal"):
            new = self.mix.get("mix." + name)
            if new is not None and sign(new) == flip:
                found.append((1, -abs(new - self.gap), "finding.mix_" + name))
        if self.bounds and ((flip == "higher" and self.lo > 0) or (flip == "lower" and self.hi < 0)):
            found.append((1, -max(abs(self.lo - self.gap), abs(self.hi - self.gap)), "finding.mix_bounds"))
        for x, g in self.omitted.items():
            if sign(g) == flip:
                found.append((3, -abs(g - self.gap), "finding.omit." + x))
        if not found and not any(s in ("tied", flip) for s in signs):
            found.append((4, F(0), "finding.preserved"))
        return [x[2] for x in sorted(found)]

    def core(self):
        done = sum(c["status"] == "completed" for c in self.checks)
        coverage = {"status": "complete", "eligible": done, "completed": done, "skipped": len(self.checks) - done, "failed": 0, "uncovered": []}
        facts = [{f: self.facts[i][f] for f in ("id", "kind", "unit", "numerator", "denominator", "row_ids")} for i in sorted(self.facts)]
        return {"facts": facts, "bounds": self.bounds, "checks": self.checks,
                "verdict": {"observed": sign(self.gap), "claim": self.claim(), "findings": self.findings(), "coverage": coverage}}

    def evidence(self, template):
        """The facts a checked sentence must cite: all of them, in this order."""
        scope = self.plan["scope"]
        if template == "qualifier.breakdown" or scope == "every_stratum":
            return [f"{self.by}.{x}.gap" for x in self.gaps]
        if scope in SHARED:
            end = self.shared_answer()[1]
            return [f"bounds.{end}.{x}" for x in ("gap", "a.rate", "b.rate")] + ["bounds.floor"]
        leaf, size = "rate" if self.rate else "events", self.plan["magnitude"]
        relative = ["observed.relative"] if size and size["kind"] == "relative_percent" else []
        return [f"observed.a.{leaf}", f"observed.b.{leaf}", "observed.gap", *relative]

    # -- sentences ----------------------------------------------------------------------------

    def label(self, dimension, value):
        return next(c["label"] for c in self.m[dimension]["categories"] if c["value"] == value)

    def sentence(self, template):
        p, st, name = self.plan, self.m["stratum"], self.metric["label"]
        a, b = self.label("group", p["group_a"]), self.label("group", p["group_b"])
        less = p["operator"] == "lt"
        word, unit = ("lower" if less else "higher"), ("rate" if self.rate else "count")
        only = ""
        if p["filters"]:
            kept = p["filters"][0]["values"]
            if self.omission():
                only = " (excluding " + listing([c["label"] for c in st["categories"] if c["value"] not in kept]) + ")"
            else:
                only = " (" + listing([self.label("stratum", v) for v in kept]) + " only)"
        if template == "qualifier.breakdown":
            parts = []
            for who, want in ((a, "higher"), (b, "lower")):
                led = [c["label"] for c in self.cats if sign(self.gaps[c["key"]]) == want]
                if led:
                    parts.append(f"{who} had the higher {unit} {st['preposition']} {listing(led)}")
            tied = [c["label"] for c in self.cats if self.gaps[c["key"]] == 0]
            if tied:
                parts.append(f"the {unit}s tied {st['preposition']} {listing(tied)}")
            return f"By {st['noun']}, {'; '.join(parts)}."
        if template == "qualifier.every_stratum":
            k = len(self.cats)
            return f"{a} had the {word} {unit} {st['preposition']} each of the {WORDS[k] if k < 13 else k} {st['noun_plural']}."
        what = f"a {word} {name}" if self.rate else f"{'fewer' if less else 'more'} {name}"
        if template == "assertion.overall_short":
            return f"{a} had {what} overall in this sample{only}."
        need(template == "assertion.standard", "unknown template")
        if p["scope"] in SHARED:
            verb, which = ("could have", "at least one") if p["scope"] == "exists_shared" else ("would have", "every")
            least = f" with at least {share_words(self.floor)} for each {st['noun']}" if self.floor else ""
            return f"{a} {verb} {what} than {b} under {which} shared {st['noun']} mix{least}{only} in this sample."
        where = "overall" if p["scope"] == "overall" else f"{st['preposition']} every {st['noun']}"
        size, note = p["magnitude"], ""
        body = f"{a} had {what} than {b}"
        if size:
            lead = {"rounded": "", "exact": "exactly ", "at_least": "at least ", "at_most": "at most "}[size["comparator"]]
            if size["comparator"] == "rounded":
                n = len(size["value"].partition(".")[2])
                note = ", rounded to " + (f"{WORDS[n]} decimal place{'s' if n > 1 else ''}" if n else "the nearest whole number")
            if size["kind"] == "relative_percent":
                first = size["value"].split(".")[0]
                an = lead[:1] in ("e", "a") or (not lead and (first in ("11", "18") or first[0] == "8"))
                body = f"{a} had {'an' if an else 'a'} {lead}{size['value']}% {word} {name} than {b}"
            else:
                body = f"{a} had a {name} {lead}{size['value']} percentage points {word} than {b}"
        return f"{body} {where}{only}{note} in this sample."


def listing(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def share_words(x):
    for n in range(5):
        if (x * 100 * 10**n).denominator == 1:
            return places(x * 100, n) + "%"
    return f"{x.numerator}/{x.denominator} (about {places(x * 100, 2)}%)"


# --- reading and checking the bundle ---------------------------------------------------------


def read_rows(data, manifest):
    records = list(csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True))
    need(records and records[0] == manifest["csv_header"], "unexpected data.csv header")
    rows = []
    for record in records[1:]:
        need(len(record) == len(records[0]), "a data row has the wrong number of fields")
        row = dict(zip(records[0], record, strict=True))
        for column in manifest["columns"]:
            need(re.fullmatch(r"0|[1-9][0-9]{0,9}", row[column]), "a count is not a whole number")
            row[column] = int(row[column])
        rows.append(row)
    ids = [r[manifest["row_id_column"]] for r in rows]
    pairs = [(r[manifest["group"]["column"]], r[manifest["stratum"]["column"]]) for r in rows]
    need(len(set(ids)) == len(ids) and len(set(pairs)) == len(pairs), "duplicate records")
    return rows


def read_plan(plan, manifest):
    need(isinstance(plan, dict) and set(plan) == PLAN_FIELDS and plan["schema_version"] == 2, "unsupported plan")
    groups = [c["value"] for c in manifest["group"]["categories"]]
    strata = [c["value"] for c in manifest["stratum"]["categories"]]
    need(plan["group_a"] in groups and plan["group_b"] in groups and plan["group_a"] != plan["group_b"], "unknown groups")
    need(plan["metric"] in manifest["metrics"] and plan["operator"] in ("lt", "gt", "compare"), "unknown measure or operator")
    need(plan["dimension"] == manifest["group"]["column"] and plan["stratify_by"] == manifest["stratum"]["column"], "unknown columns")
    need(plan["scope"] in ("overall", "every_stratum", *SHARED), "unknown scope")
    need((plan["scope"] in SHARED) == (plan["minimum_share"] is not None), "minimum share does not fit the scope")
    need(plan["scope"] not in SHARED or (plan["operator"] != "compare" and manifest["metrics"][plan["metric"]]["kind"] == "rate"), "unsupported question")
    need(len(plan["filters"]) <= 1, "unsupported filter")
    for f in plan["filters"]:
        need(set(f) == {"column", "op", "values", "exclusion"} and f["column"] == manifest["stratum"]["column"], "unsupported filter")
        need(f["values"] and f["values"] == [s for s in strata if s in f["values"]], "unsupported filter")
        need(f["exclusion"] in (None, "single_omission") and (not f["exclusion"] or len(f["values"]) == len(strata) - 1), "unsupported filter")
    size = plan["magnitude"]
    if size:
        need(plan["scope"] == "overall" and plan["operator"] != "compare" and manifest["metrics"][plan["metric"]]["kind"] == "rate", "unsupported size")
        need(set(size) == {"kind", "value", "comparator", "reference"} and size["reference"] == "group_b", "unsupported size")
        need(size["kind"] in ("relative_percent", "percentage_points") and size["comparator"] in ("rounded", "exact", "at_least", "at_most"), "unsupported size")
        need(re.fullmatch(r"(0|[1-9]\d{0,8})(\.\d{1,4})?", size["value"]), "unsupported size")
    return plan


def apply_scenario(plan, spec, manifest):
    """The plan and share floor a scenario stands for, derived without trusting the bundle."""
    kind = spec["kind"]
    need(kind in ("observed", "pooled", "equal", "floor", "endpoint", "omission", "weights", "path"), "unsupported scenario")
    floor = unrat(plan["minimum_share"]) if plan["minimum_share"] else F(0)
    if kind in ("floor", "endpoint"):
        floor = unrat(spec["minimum_share"])
        if plan["scope"] in SHARED:
            plan = {**plan, "minimum_share": rat(floor)}
        return plan, floor
    if kind == "omission":
        strata = [c["value"] for c in manifest["stratum"]["categories"]]
        need(spec["omit_stratum"] in strata and not plan["filters"], "unsupported omission")
        kept = [s for s in strata if s != spec["omit_stratum"]]
        if plan["scope"] in SHARED:
            plan = {**plan, "scope": "overall", "minimum_share": None}
        chosen = {"column": manifest["stratum"]["column"], "op": "eq" if len(kept) == 1 else "in", "values": kept, "exclusion": "single_omission"}
        return {**plan, "filters": [chosen]}, F(0)
    return plan, floor


def first_difference(ours, theirs, path=""):
    if isinstance(ours, dict) and isinstance(theirs, dict):
        for key in sorted({*ours, *theirs}):
            if key not in ours or key not in theirs:
                return f"{path}.{key}".strip(".")
            hit = first_difference(ours[key], theirs[key], f"{path}.{key}")
            if hit:
                return hit
        return None
    if isinstance(ours, list) and isinstance(theirs, list) and len(ours) == len(theirs):
        for i, (x, y) in enumerate(zip(ours, theirs, strict=True)):
            hit = first_difference(x, y, f"{path}[{x['id'] if isinstance(x, dict) and 'id' in x else i}]")
            if hit:
                return hit
        return None
    return None if ours == theirs and type(ours) is type(theirs) else path.strip(".") or "value"


def verify(files):
    """Check a bundle given as {name: bytes}. Returns (summary, problems)."""
    for name in REQUIRED:
        need(name in files, "missing file: " + name)
    need("checksums.sha256" in files, "missing file: checksums.sha256")
    problems = []
    listed = {}
    for line in files["checksums.sha256"].decode("utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9._-]+)", line)
        need(match, "malformed checksum list")
        need(match[2] not in listed, "duplicate checksum entry")
        listed[match[2]] = match[1]
    need(set(listed) == set(REQUIRED), "the checksum list does not cover every file")
    for name in REQUIRED:
        if sha(files[name]) != listed[name]:
            problems.append("checksum differs: " + name)

    doc = {n: json.loads(files[n].decode("utf-8")) for n in REQUIRED if n.endswith(".json")}
    top = doc["manifest.json"]
    need(top.get("bundle_version") == BUNDLE_VERSION and top.get("engine_version") in ENGINE_VERSIONS, "unsupported bundle or engine version")
    manifest = top["dataset"]
    if sha(files["data.csv"]) != manifest["csv_sha256"]:
        problems.append("data.csv does not match the dataset fingerprint")
    if sha(canonical(manifest)) != top["manifest_digest"]:
        problems.append("the dataset manifest does not match its fingerprint")
    rows = read_rows(files["data.csv"], manifest)
    if len(rows) != manifest["row_count"]:
        problems.append("the number of records differs")

    plan, scenario = read_plan(doc["plan.json"], manifest), doc["scenario.json"]
    effective, floor = apply_scenario(plan, scenario["spec"], manifest)
    spec = scenario["spec"]
    view = {"pooled": "mix.pooled", "equal": "mix.equal", "floor": "bounds", "endpoint": f"bounds.{spec['endpoint']}",
            "weights": "mix.custom", "path": "path.at"}.get(spec["kind"], "observed")
    if first_difference({"spec": spec, "effective_plan": effective, "floor": rat(floor), "view": view}, scenario):
        problems.append("the scenario does not follow from the plan")
    legacy = top["engine_version"] == "1.2.0"
    study = Study(manifest, rows, read_plan(effective, manifest), floor, spec, legacy=legacy)
    core = study.core()

    stored = {f["id"]: f for f in doc["facts.json"]}
    if len(stored) != len(doc["facts.json"]):
        problems.append("duplicate fact ID in facts.json")
    for name in sorted({*stored, *study.facts}):
        mine, theirs = study.facts.get(name), stored.get(name)
        if mine is None or theirs is None:
            problems.append("fact present on one side only: " + name)
            break
        different = [f for f in mine if mine[f] != theirs.get(f)]
        if different:
            problems.append(f"first differing fact: {name} ({different[0]}: recomputed {mine[different[0]]}, bundle says {theirs.get(different[0])})")
            break
    saved = doc["checks.json"]
    for what, ours, theirs in (
        ("bounds.json", {"applicable": core["bounds"] is not None, "bounds": core["bounds"]}, doc["bounds.json"]),
        ("checks.json", {"checks": core["checks"], "verdict": core["verdict"]}, saved),
    ):
        where = first_difference(ours, theirs)
        if where:
            problems.append(f"{what} differs at {where}")
    if sha(canonical(core)) != top["analysis_digest"]:
        problems.append("the analysis digest differs")
    inputs = {"plan": plan, "scenario": scenario["spec"], "data": sha(files["data.csv"]), "manifest": sha(canonical(manifest)),
              "registry": top["registry_revision"], "engine": top["engine_version"]}
    if sha(canonical(inputs)) != top["computation_digest"]:
        problems.append("the computation digest differs")

    clauses = doc["clauses.json"]
    if clauses["revision"] != top["revision"]:
        problems.append("the checked sentence belongs to a stale revision")
    for i, clause in enumerate(clauses["clauses"], start=1):
        cp = read_plan(clause["plan"], manifest)
        sub = Study(manifest, rows, cp, unrat(cp["minimum_share"]) if cp["minimum_share"] else F(0), legacy=legacy)
        if clause["template_id"] != "qualifier.breakdown" and sub.claim()["status"] != "supported":
            problems.append(f"clause {i} is not supported by the data")
        elif clause["text"] != sub.sentence(clause["template_id"]):
            problems.append(f"clause {i}: the sentence does not match its typed meaning")
        if (clause["kind"] == "breakdown") != (clause["template_id"] == "qualifier.breakdown"):
            problems.append(f"clause {i}: its kind does not match its template")
        needed = sub.evidence(clause["template_id"])
        if clause["fact_ids"] != needed or [f["id"] for f in clause["facts"]] != needed:
            problems.append(f"clause {i}: it does not cite the facts that support it")
        for fact in clause["facts"]:
            mine = sub.facts.get(fact["id"])
            if mine is None or any(mine[f] != fact.get(f) for f in mine):
                problems.append(f"clause {i}: supporting fact {fact['id']} differs")
                break
    bindings = [{"kind": c["kind"], "template_id": c["template_id"], "plan": c["plan"]} for c in clauses["clauses"]]
    if sha(canonical({"revision": clauses["revision"], "clauses": bindings})) != top["editorial_digest"]:
        problems.append("the editorial digest differs")

    # A last plain-arithmetic sanity check, deliberately approximate and unrelated to the code above.
    if study.rate and study.mix:
        rough = fmean(float(g) for g in study.gaps.values())
        need(abs(rough - float(study.mix["mix.equal"])) < 1e-9, "floating point cross-check failed", Mismatch)
    skipped = [c["check_id"] for c in core["checks"] if c["status"] == "skipped"]
    summary = {"facts": len(study.facts), "clauses": len(clauses["clauses"]), "not_applicable": skipped, "analysis_digest": sha(canonical(core))}
    return summary, problems


def main(argv):
    if argv != ["--verify"]:
        print(__doc__)
        return 2
    here = Path(__file__).resolve().parent
    try:
        files = {n: (here / n).read_bytes() for n in (*REQUIRED, "checksums.sha256")}
        summary, problems = verify(files)
    except Mismatch as exc:
        print("MISMATCH:", exc)
        return 1
    except (Malformed, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, csv.Error) as exc:
        print("CANNOT VERIFY:", exc or type(exc).__name__)
        return 2
    if problems:
        print("MISMATCH")
        for problem in problems:
            print(" -", problem)
        return 1
    print(f"VERIFIED: {summary['facts']} facts and {summary['clauses']} checked clause(s) rebuilt from data.csv")
    if summary["not_applicable"]:
        print("Not applicable to this comparison:", ", ".join(summary["not_applicable"]))
    print("Analysis digest:", summary["analysis_digest"])
    print("This shows the numbers follow from the included data. It cannot show who supplied the data.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
