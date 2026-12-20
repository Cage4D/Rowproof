"""Post-run diagnostics. Keep the frozen scores and inspect the consequences of clicking through."""

from __future__ import annotations

import csv
from fractions import Fraction

from frontier_core import ARMS, HERE, ROOT, cost, distribution, require
from report import LABELS, build, read


def follow_through(folder):
    """Include observed resolution time on correct, clear tasks. Never count wrong output as fast."""
    build(folder)
    cases = read(folder / "summary.json")["cases"]
    raw = read(folder / "live.json")["records"]
    rows = {(r["id"], r["arm"]): r for r in raw}
    clear = [k for k, c in cases.items() if "clear" in c["tags"]]
    common = [k for k in clear if all(cases[k][a]["completion"] for a in ARMS)]
    diagnostics = {}
    for arm in ARMS:
        elapsed, wrong, stops = {}, [], []
        for key, case in cases.items():
            row, grade = rows[key, arm], case[arm]
            if "stop" in case["tags"]:
                if grade["completion"] and not grade["offered_on_stop"]:
                    stops.append(key)
                continue
            if grade["completion"]:
                delay = row["selection_ms"] if grade["recovered"] else 0
                elapsed[key] = round(row["first_ms"] + delay, 1)
            elif row.get("selection", {}).get("state") in {"complete", "partial"}:
                wrong.append(key)
        prices = cost([r["wire"] for r in raw if r["arm"] == arm and r.get("wire")])
        diagnostics[arm] = {
            "clear_ms": distribution(list(elapsed.values())),
            "common_ms": distribution([elapsed[k] for k in common]),
            "clear_times": elapsed,
            "wrong_after_click": wrong,
            "strict_stop_ids": stops,
            "strict_score": len(elapsed) + len(stops),
            "priced_usd_per_clear_success": round(prices["uncached_equivalent_usd"] / len(elapsed), 7) if elapsed else None,
            "unpriced": prices["unpriced"],
        }
    return {"tasks": len(cases), "clear": len(clear), "common": common, "arms": diagnostics}


def observed(rates, label, hits, total):
    count = f"{label}\n{100 * Fraction(hits, total):.2f}%\n{hits:,} / {total:,}"
    # The UI groups thousands but does not group smaller counts.
    require(count in rates, f"Counts do not match the recorded display for {label}")


def browser_checks():
    """Audit the two public examples with the source files alone, without application imports."""
    archive = read(ROOT / "docs/checks/production-reader.json")
    mapping, follow = archive["dispatch"], archive["followup"]
    with (ROOT / "apps/web/src/pages/dispatch.csv").open() as stream:
        headers, *rows = csv.reader(stream)
    require([h["heading"] for h in mapping["headings"]] == headers, "Different dispatch headings")
    require(not any(mapping["before"].values()) and not mapping["manual"], "Different starting assignment")
    require(mapping["after"] == {"Group": "A", "Category": "B", "Events": "C", "Total": "D"}, "Different roles")
    for i, view in enumerate((mapping, mapping["edit"])):
        require(view["verified"], "Missing evidence check")
        table = {(g, s): (int(n), int(d)) for g, s, n, d in rows}
        require(len(table) == len(rows) == 4, "Incomplete dispatch log")
        if i:
            require(table["Swift", "Coastal"] == (5, 20), "Different original count")
            table["Swift", "Coastal"] = (3, 20)
        pooled = {}
        for group in ("River", "Swift"):
            events, total = map(sum, zip(*(pair for (g, _), pair in table.items() if g == group), strict=True))
            observed(view["rates"], group, events, total)
            pooled[group] = Fraction(events, total)
        require(pooled["River"] > pooled["Swift"], "Different overall direction")
        winners = {s for s in ("Central", "Coastal") if Fraction(*table["River", s]) < Fraction(*table["Swift", s])}
        require(winners == ({"Central"} if i else {"Central", "Coastal"}), "Different zone comparison")
    with (ROOT / "data/airlines/data.csv").open() as stream:
        flights = list(csv.DictReader(stream))
    require(follow["verified"] and "excluding Phoenix" in follow["selected"], "Expected confirmed exclusion")
    require(follow["comparison"]["effect"] == "added_option" and not follow["comparison"]["fixed_choices"], "Unexpected option")
    for omit in (False, True):
        rates = {}
        for group in ("America West", "Alaska"):
            part = [r for r in flights if r["airline"] == group and (not omit or r["airport"] != "PHX")]
            late = sum(int(r["delayed"]) for r in part)
            total = late + sum(int(r["on_time"]) for r in part)
            rates[group] = Fraction(late, total)
            if omit:
                observed(follow["rates"], group, late, total)
        require((rates["America West"] > rates["Alaska"]) == omit, "Expected a sign change")
    traces = [mapping["trace"], *follow["trace"]]
    require(all(t["attempt"] == 1 and t["status"] == "validated" for t in traces), "Different attempt record")
    return cost(traces)


if __name__ == "__main__":
    for path in (HERE, HERE / "reserve"):
        result = follow_through(path)
        print(f"Post-run checks on {result['tasks']} tasks. All four succeeded on {result['common']}")
        for arm, row in result["arms"].items():
            print(f"  {LABELS[arm]:<19} strict {row['strict_score']}   "
                  f"clear median {row['clear_ms']['p50']} ms   common median {row['common_ms']['p50']} ms   "
                  f"wrong after click {row['wrong_after_click']}   "
                  f"priced USD/clear success {row['priced_usd_per_clear_success']} ({row['unpriced']} unpriced)")
    print("Live demonstration recomputed. Estimated USD", browser_checks()["uncached_equivalent_usd"])
