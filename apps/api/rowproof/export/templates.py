"""The human-readable half of the evidence bundle."""

from __future__ import annotations

import re

from ..engine.checks import Analysis, Resolved, evaluate_assertion
from ..engine.provenance import display
from ..engine.wording import percent_text
from ..registry import Dataset
from ..schemas import Plan, ScenarioSpec

README = """Rowproof evidence bundle

Start with report.md. To check it yourself, offline and without an account:

    1. Open replay.py and read it. Never run downloaded code you have not looked at.
    2. Run: python3 replay.py --verify      (Python 3.11 or later, no packages needed)

Exit code 0 means every fact, bound, verdict and checked sentence was rebuilt from data.csv and matched.
Exit code 1 means something differs, and the first difference is printed.
Exit code 2 means the bundle is malformed or from an unsupported version.

What this proves: the results follow from the data in this bundle.
What it does not prove: who supplied the data, or whether it was collected correctly. A checksum is not a signature.
These are covered by the checksum list only, and are not recomputed: report.md, trace.json, queries.sql, parameters.json,
and the descriptive fields of each fact (its metric, subject, scope, formula, inputs and query).
"""


def md(text: str) -> str:
    """Show a label as plain text, whatever characters a user put in it."""
    return re.sub(r"([\\`*_{}\[\]<>()#+!|~])", r"\\\1", " ".join(text.split()))


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(r) + " |" for r in rows), ""]


def scenario_text(dataset: Dataset, spec: ScenarioSpec) -> str:
    noun = dataset.manifest.stratum.noun
    share = percent_text(spec.minimum_share.fraction()) if spec.minimum_share else ""
    if spec.kind == "omission":
        return f"Leaves out {dataset.manifest.stratum.by_value(spec.omit_stratum or '').label}."
    return {
        "observed": f"Each group keeps its own observed {noun} mix.",
        "pooled": f"Both groups get the same pooled {noun} mix.",
        "equal": f"Every {noun} gets an equal share for both groups.",
        "floor": f"Both groups share one {noun} mix, with at least {share} for each {noun}.",
        "weights": f"Both groups get one {noun} mix chosen by the reader.",
        "path": f"Each group's own {noun} mix moves {percent_text(spec.position.fraction()) if spec.position else ''} of the way to "
                f"{ {'equal': 'an equal', 'pooled': 'the pooled', 'custom': 'a chosen'}.get(spec.target or '')} shared mix.",
        "endpoint": f"Shows the {spec.endpoint} extreme of every shared mix with at least {share} for each {noun}.",
    }[spec.kind]


def report(dataset: Dataset, plan: Plan, spec: ScenarioSpec, resolved: Resolved, an: Analysis, clauses: list[dict],
           digests: dict[str, str]) -> str:
    m, verdict = dataset.manifest, an.verdict()
    a, b = m.group.by_value(plan.group_a).label, m.group.by_value(plan.group_b).label
    out = ["# Rowproof finding", ""]
    if m.origin == "synthetic":
        out += ["**Synthetic data, invented to demonstrate a pattern. It describes no real organisation.**", ""]
    if m.origin == "user_supplied":
        out += ["**User-supplied data. Rowproof has not verified its source.**", ""]
    if m.imported:
        found, where = m.imported, ", ".join(f"{role} from column {c['letter']} ({md(c['heading']) or 'no heading'})" for role, c in m.imported["columns"].items())
        sheet = f", sheet {md(found['sheet'])}" if found["sheet"] else ""
        out += [f"Read from a file with SHA-256 `{found['file_sha256']}`{sheet}, header on row {found['header_row']}: {where}.",
                f"Rows left out by the author: {', '.join(map(str, found['rows_left_out'])) or 'none'}. "
                f"Counts rewritten without separators: {', '.join(c['cell'] for c in found['conversions']) or 'none'}.", ""]

    out += ["## 1. The comparison", "", f"> {md(verdict['normalized_claim'])}", "",
            f"Dataset: {md(m.title)}. Period: {md(m.source_period)}.", ""]

    if spec.kind == "omission":
        baseline = evaluate_assertion(dataset, plan)
        out += [f"Original comparison: {md(baseline.verdict()['normalized_claim'])}", ""]
        leaf = "rate" if an.metric.kind == "rate" else "events"
        out += [f"Before exclusion: {md(a)} {baseline.facts[f'observed.a.{leaf}'].display}, "
                f"{md(b)} {baseline.facts[f'observed.b.{leaf}'].display}, difference {baseline.facts['observed.gap'].display}.", ""]
    out += ["## 2. Observed result", "", f"**{md(verdict['headline'])}** {md(verdict['claim']['reason'])}", ""]
    rows = []
    for side, name in (("a", a), ("b", b)):
        row = [md(name), an.facts[f"observed.{side}.events"].display]
        if an.metric.kind == "rate":
            row += [an.facts[f"observed.{side}.eligible"].display, an.facts[f"observed.{side}.rate"].display]
        rows.append(row)
    head = ["Group", md(an.metric.numerator)] + ([md(an.metric.denominator or ""), md(an.metric.label)] if an.metric.kind == "rate" else [])
    out += _table(head, rows)
    out += [f"Difference ({md(a)} minus {md(b)}): {an.facts['observed.gap'].display}.", ""]
    active = resolved.plan.filters
    out += [f"Active filter: {md(m.stratum.noun)} in {md(', '.join(active[0].values))}." if active else "Active filter: none.", ""]

    out += ["## 3. The assumption tested", "", md(scenario_text(dataset, spec)), ""]
    if an.bounds is not None:
        lo, hi = (display(x.gap, "percentage_points") for x in (an.bounds.lower, an.bounds.upper))
        out += [f"Across every shared {md(m.stratum.noun)} mix with a minimum share of {percent_text(an.bounds.floor)}, the gap runs from {lo} to {hi}.",
                "Give each level its minimum, then put all remaining weight on the smallest or largest level gap. No other shared mix can go further.", ""]
        out += _table([md(m.stratum.noun.capitalize()), "Weight at lower extreme", "Weight at upper extreme"],
                      [[md(c.label), an.facts[f"bounds.lower.weight.{c.key}"].display, an.facts[f"bounds.upper.weight.{c.key}"].display]
                       for c in an.scope_strata])
    if resolved.view not in ("observed", "bounds") and f"{resolved.view}.gap" in an.facts:
        out += _table([md(m.stratum.noun.capitalize()), f"{md(a)} weight", f"{md(b)} weight"],
                      [[md(c.label), *(an.facts[f"{resolved.view}.weight.{c.key}" if resolved.view != "path.at" else f"path.at.{s}.weight.{c.key}"].display
                                       for s in ("a", "b"))] for c in an.scope_strata])
        out += [f"{md(a)} {an.facts[f'{resolved.view}.a.rate'].display}, {md(b)} {an.facts[f'{resolved.view}.b.rate'].display}, "
                f"difference {an.facts[f'{resolved.view}.gap'].display}.", ""]
    if an.path:
        out += [md(an.results["path"].summary), ""]
        if an.path["tipping"] is not None:
            out += [f"Derivation: the gap runs in a straight line from {an.facts['observed.gap'].display} to {an.facts['path.target.gap'].display}, "
                    f"so it is zero at t = {an.path['tipping']} = {percent_text(an.path['tipping'])}.", ""]
    original = "" if spec.kind == "observed" else " for the original selection, without the assumption above"
    out += [f"Checked wording{original}:", ""] if clauses else ["No wording has been rechecked for this revision.", ""]
    for clause in clauses:
        out += [f"- {md(clause['text'])} Evidence: {', '.join(f'`{f["id"]}` {f["display"]}' for f in clause['facts'])}"]
    out += [""] if clauses else []

    out += [f"## 4. By {md(m.stratum.noun)}", ""]
    rows = []
    for c in an.covered():
        prefix = f"{an.by}.{c.key}"
        if f"{prefix}.gap" not in an.facts:
            continue
        cells = [md(c.label)]
        for side in ("a", "b"):
            events = an.facts[f"{prefix}.{side}.events"].display
            cells.append(f"{an.facts[f'{prefix}.{side}.rate'].display} ({events} / {an.facts[f'{prefix}.{side}.eligible'].display})"
                         if an.metric.kind == "rate" else events)
        rows.append([*cells, an.facts[f"{prefix}.gap"].display])
    out += _table([md(m.stratum.noun.capitalize()), md(a), md(b), "Difference"], rows) if rows else ["Only one level is in scope.", ""]

    out += ["## 5. Every check", ""]
    for r in an.results.values():
        out += [f"- **{md(r.title)}** ({r.status}): {md(r.summary)}"] + [f"  - {md(n)}" for n in r.notices]
    out += ["", f"Coverage: {verdict['coverage']['status']}.", "", "Limits:", ""]
    out += [f"- {md(c)}" for c in m.caveats]
    out += ["- These are descriptive comparisons inside one dataset. They do not establish causes or statistical significance.", ""]

    out += ["## 6. Source and replay", "", f"- Publisher: {md(m.publisher)}", f"- Grain: {md(m.grain)}", f"- Basis for sharing: {md(m.redistribution_basis)}"]
    # A user's source note is shown as text and never turned into a link.
    out += [f"- Source: {md(s.label)}" + (f" <{s.url}>" if s.url and m.origin == "bundled" else "") for s in m.sources]
    out += [f"- Data SHA-256: `{dataset.csv_digest}`", f"- Analysis digest: `{digests['analysis_digest']}`", "",
            "Run `python3 replay.py --verify` in this folder to rebuild every result offline.", ""]
    return "\n".join(out)
