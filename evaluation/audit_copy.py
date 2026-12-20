"""Supplemental offline checks of structured copy and citations. Does not change the frozen three-arm score."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import tempfile
import time
from fractions import Fraction
from pathlib import Path

import httpx
from rowproof.config import Settings
from rowproof.engine import ENGINE_VERSION
from rowproof.main import create_app
from run import load_cases, submit
from starlette.testclient import TestClient


def rational(value: dict | None) -> Fraction:
    return Fraction(int(value["numerator"]), int(value["denominator"])) if value else Fraction(0)


def plan_matches(case: dict, plan: dict, rows: list[dict]) -> bool:
    """Read the generator's fixed wording independently of the production claim parser."""
    claim = case["claim"]
    a, b = sorted({r["group"] for r in rows}, key=claim.index)
    scope = "overall"
    if "every shared" in claim:
        scope = "every_shared"
    elif "at least one shared" in claim:
        scope = "exists_shared"
    elif "in every" in claim:
        scope = "every_stratum"
    magnitude = None
    if scope == "overall" and (m := re.search(r"(at least )?(\d+(?:\.\d+)?)(%| percentage points)", claim)):
        magnitude = {"comparator": "at_least" if m[1] else "rounded", "value": m[2], "reference": "group_b",
                     "kind": "relative_percent" if m[3] == "%" else "percentage_points"}
    floor = Fraction(case["expected"].get("floor", "0"))
    if key := case["expected"].get("plan"):
        floor = Fraction(key["floor"])
        if not all(key[field] == plan[field] for field in ("group_a", "group_b", "operator", "scope", "metric")):
            return False
    return (plan["group_a"] == a and plan["group_b"] == b and plan["metric"] == "event_rate" and not plan["filters"]
            and plan["operator"] == ("lt" if "lower" in claim else "gt") and plan["scope"] == scope
            and plan["magnitude"] == magnitude and rational(plan["minimum_share"]) == floor)


def audit(case: dict, client: TestClient) -> dict:
    run, state = submit(case, client, live=False)
    expected = case["expected"]
    result = {"state": state["state"]}
    if expected["verdict"] == "abstain" or state["state"] != "complete":
        invalid = case["category"] in {"invalid_table", "missing", "zero", "duplicate"}
        correct = state["state"] == ("invalid_table" if invalid else "awaiting_choice")
        return {**result, "copy_withheld": correct and expected["verdict"] == "abstain"}
    rows = list(csv.DictReader(io.StringIO(case["table"])))
    result["plan"] = plan_matches(case, state["plan"], rows)
    facts = state["result"]["facts"]
    result["exact_gap"] = 100 * rational(facts["observed.gap"]) == Fraction(expected["gap_pp"])
    if "limits_pp" in expected:
        limits = [rational(facts[f"bounds.{side}.gap"]) * 100 for side in ("lower", "upper")]
        result["exact_bounds"] = limits == list(map(Fraction, expected["limits_pp"]))
    elif key := expected.get("plan"):
        # Two-zone dispatch cases. Check both allowed endpoints directly against the CSV.
        rates = {(r["group"], r["stratum"]): Fraction(int(r["events"]), int(r["total"])) for r in rows}
        x, y = [rates[key["group_a"], zone] - rates[key["group_b"], zone] for zone in sorted({r["stratum"] for r in rows})]
        floor = Fraction(key["floor"])
        endpoints = sorted(w * x + (1 - w) * y for w in (floor, 1 - floor))
        result["exact_bounds"] = endpoints == [rational(facts[f"bounds.{side}.gap"]) for side in ("lower", "upper")]
    detail = client.get(f"{run}/facts/observed.gap").raise_for_status().json()
    cited = detail["rows"]["included"]
    result["original_rows"] = (
        not detail["snapshot"]["verified_source"] and len(cited) == len(rows)
        and {c["original_line"] for c in cited} == set(range(2, len(rows) + 2))
        and all(str(c[k]) == v for c in cited for k, v in rows[c["original_line"] - 2].items()))
    body = {"expected_revision": state["revision"]}
    repairs = client.post(f"{run}/repairs", json=body).raise_for_status().json()
    if not repairs["suggested_id"]:
        return {**result, "checked": False}
    body["candidate_id"] = repairs["suggested_id"]
    claim = client.post(f"{run}/recheck", json=body).raise_for_status().json()
    result["checked"] = bool(claim["checked"] and claim["clauses"])
    result["source_note"] = f"Source: {case['metadata']['source_note']}." in (claim["sourced_text"] or "")
    if expected["warning"] in ("mixed", "complete_reversal"):
        qualifier = "qualifier.breakdown" if expected["warning"] == "mixed" else "qualifier.every_stratum"
        result["qualification"] = any(c["template_id"] == qualifier for c in claim["clauses"])
    replay = client.post(f"{run}/replay").raise_for_status().json()
    result["replay"] = replay["matched"] and replay["independent"]["matched"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--challenge", action="store_true", help="Audit the 18 dispatch cases instead of the 100 regressions")
    opt = parser.parse_args()
    if opt.challenge:
        from challenge import challenge

        cases, _, manifest = challenge()
        sealed = manifest["sha256"]["evaluation/challenge/cases.jsonl"]
    else:
        cases, sealed = load_cases()
    rows = {}
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(state_dir=Path(tmp), requests_per_minute_ip=100000, live_enabled=False)
        with TestClient(create_app(settings), base_url="https://localhost") as client:
            for case in cases:
                client.cookies.clear()
                try:
                    rows[case["id"]] = audit(case, client)
                except httpx.HTTPError as exc:
                    rows[case["id"]] = {"state": type(exc).__name__, "api": False}
    checks = sorted({k for row in rows.values() for k in row} - {"state"})
    summary = {k: {"passed": sum(row.get(k, False) for row in rows.values()), "tested": sum(k in row for row in rows.values())} for k in checks}
    missed = [i for i, row in rows.items() if False in row.values()]
    report = {"cases_sha256": sealed, "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cases": len(cases),
              "live": False, "engine_version": ENGINE_VERSION, "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "summary": summary, "failed_cases": missed}
    if opt.out:
        opt.out.write_text(json.dumps({**report, "outcomes": rows}, indent=1) + "\n")
    print(json.dumps(report, indent=2))
    return int(bool(missed))


if __name__ == "__main__":
    raise SystemExit(main())
