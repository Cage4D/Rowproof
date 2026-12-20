"""Run the fixed dispatch comparison locally or against a separately authorized provider."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import statistics
import subprocess
import tempfile
import threading
import time
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import httpx
from rowproof.config import Settings
from rowproof.engine import ENGINE_VERSION
from rowproof.main import create_app
from rowproof.nexus.client import MAX_TOKENS as PRODUCT_TOKENS
from rowproof.nexus.telemetry import MODEL
from run import LIVE_ARMS, MAX_TOKENS, ask, product_answer, score, submit, summarise
from starlette.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "evaluation/challenge"
OFFLINE = "rowproof_offline"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def challenge():
    manifest = json.loads((INPUT / "manifest.json").read_text())
    for name, expected in manifest["sha256"].items():
        if sha(ROOT / name) != expected:
            raise ValueError(f"Frozen file changed: {name}")
    cases = [json.loads(row) for row in (INPUT / "cases.jsonl").read_text().splitlines()]
    if len(cases) != manifest["cases"] or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Incomplete or duplicated cases")
    prompts = json.loads((INPUT / "prompts.json").read_text())
    return cases, prompts, manifest


class Budget:
    """Reserve a first attempt per remaining case in each arm, then spend spare slots on retries."""

    def __init__(self, limit):
        self.per_arm = limit // 3
        self.lock = threading.Lock()
        self.sent = Counter()
        self.blocked = Counter()
        self.remaining = 0
        self.denied = False

    def take(self, arm):
        with self.lock:
            if self.denied or self.sent[arm] >= self.per_arm - self.remaining:
                self.blocked[arm] += 1
                raise httpx.RequestError("Provider call blocked locally")
            self.sent[arm] += 1


class Capped(httpx.AsyncBaseTransport):
    """Count attempts at the network boundary, including timeouts and bad responses."""

    def __init__(self, arm, budget, transport):
        self.arm, self.budget, self.transport = arm, budget, transport

    async def handle_async_request(self, request):
        self.budget.take(self.arm)
        response = await self.transport.handle_async_request(request)
        if response.status_code in (401, 403):
            self.budget.denied = True
        return response

    async def aclose(self):
        await self.transport.aclose()


def product(case, client, live):
    run, state = submit(case, client, live)
    got = product_answer(state, live)
    got["citations"] = []
    if state["state"] != "complete":
        return got
    plan = state["plan"]
    got["plan"] = {key: plan[key] for key in ("group_a", "group_b", "scope", "operator", "metric", "magnitude", "minimum_share")}
    # Never generate citations from the answer key. Read provenance and both totals through the product.
    try:
        source = client.get(f"{run}/facts/observed.gap").raise_for_status().json()
        rows = source["rows"]["included"]
        facts = state["result"]["facts"]
        for side in ("a", "b"):
            group = plan[f"group_{side}"]
            lines = [row["original_line"] for row in rows if row["group"] == group]
            got["citations"].append({"group": group, "events": int(facts[f"observed.{side}.events"]["numerator"]),
                                     "total": int(facts[f"observed.{side}.eligible"]["numerator"]), "lines": lines})
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        got["citation_error"] = type(exc).__name__
    return got


def match_citations(actual, expected):
    """Group and line order are immaterial. Duplicates, missing lines and wrong counts all fail."""
    def normalize(items):
        return sorted((i["group"], i["events"], i["total"], sorted(i["lines"])) for i in items)
    if not isinstance(actual, list) or len(actual) != len(expected):
        return False
    for item in actual:
        if (not isinstance(item, dict) or type(item.get("group")) is not str or type(item.get("events")) is not int
                or type(item.get("total")) is not int or not isinstance(item.get("lines"), list)
                or any(type(line) is not int for line in item["lines"])):
            return False
    return normalize(actual) == normalize(expected)


def grade(case, got):
    want = case["expected"]
    judged = score(case, got)
    eligible = want["copy_eligible"]
    correct = match_citations(got.get("citations"), want["citations"])
    judged["citations_right"] = correct if eligible else None
    if eligible:
        gap = got.get("gap_pp")
        judged["gap_right"] = bool(judged["gap_right"] and gap * float(Fraction(want["gap_pp"])) > 0)
    else:
        correct = correct and got.get("gap_pp") is None
    judged["all_right"] = bool(judged["all_right"] and correct and judged["gap_right"] is not False)
    judged["unsupported_acceptance"] = got["verdict"] == "supported" and want["verdict"] != "supported"
    return judged


def metrics(rows):
    out = summarise(rows)
    eligible = [r for r in rows if r["expected"]["copy_eligible"]]
    refused = [r for r in rows if r["got"]["verdict"] == "abstain"]
    wrong = [r for r in rows if r["expected"]["verdict"] != "supported"]
    traces = [c for r in rows for c in r["got"].get("trace", [])]
    times = [c["duration_ms"] for c in traces]
    out["citation_accuracy"] = f"{sum(r['score']['citations_right'] for r in eligible)}/{len(eligible)}"
    out["unsupported_acceptance"] = f"{sum(r['score']['unsupported_acceptance'] for r in wrong)}/{len(wrong)}"
    out["refusal_precision"] = f"{sum(r['expected']['verdict'] == 'abstain' for r in refused)}/{len(refused)}"
    out["blocked_attempts"] = sum(r["blocked"] for r in rows)
    out["provider_attempt_median_ms"] = statistics.median(times) if times else None
    out["provider_attempt_range_ms"] = [min(times), max(times)] if times else None
    out["tokens_by_type"] = {k: sum(used) if used else None for k in ("prompt_tokens", "completion_tokens") if
                             (used := [c["usage"][k] for c in traces if (c.get("usage") or {}).get(k) is not None]) or not traces}
    return out


def rescore(data, cases):
    if data["manifest_sha256"] != sha(INPUT / "manifest.json"):
        raise ValueError("Different challenge manifest")
    expected = {case["id"]: case for case in cases}
    arms = LIVE_ARMS if data["live"] else (OFFLINE,)
    if set(data["outcomes"]) != set(arms):
        raise ValueError("Unexpected evaluation arms")
    summary, coverage = {}, {}
    for arm, rows in data["outcomes"].items():
        if [r["id"] for r in rows] != list(expected)[:len(rows)]:
            raise ValueError("Unmatched case sequence")
        for row in rows:
            case = expected[row["id"]]
            if row["expected"] != case["expected"] or row["category"] != case["category"]:
                raise ValueError("Labels changed")
            row["score"] = grade(case, row["got"])
        if rows:
            summary[arm] = metrics(rows)
        coverage[arm] = {"attempted": len(rows), "unattempted": len(cases) - len(rows)}
    return {"coverage": coverage, "summary": summary}


def save(data, result_path, budget, cases):
    data.update(rescore(data, cases))
    data["attempts_sent"] = dict(budget.sent)
    data["total_calls"] = sum(budget.sent.values())
    data["auth_denied"] = budget.denied
    data["complete"] = all(len(rows) == len(cases) for rows in data["outcomes"].values())
    if result_path:
        partial = result_path.with_suffix(".partial")
        partial.write_text(json.dumps(data, indent=1) + "\n")
        partial.replace(result_path)


def run(settings, live, limit, result_path=None, *, mock=None):
    cases, prompts, _ = challenge()
    if PRODUCT_TOKENS["interpret"] != MAX_TOKENS:
        raise ValueError("Different token limits")
    if live and (limit < 3 * len(cases) or limit > settings.daily_call_limit):
        raise ValueError("Insufficient or inconsistent call limit")
    budget = Budget(limit)
    arms = LIVE_ARMS if live else (OFFLINE,)
    data = {"started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "live": live, "simulated": mock is not None,
            "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "local_edits": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)),
            "engine_version": ENGINE_VERSION, "manifest_sha256": sha(INPUT / "manifest.json"),
            "harness_sha256": sha(Path(__file__)), "reader_sha256": sha(ROOT / "apps/api/rowproof/language.py"),
            "verdicts_sha256": sha(ROOT / "apps/api/rowproof/engine/verdicts.py"),
            "max_calls": limit, "max_per_arm": budget.per_arm, "requested": MODEL if live else None, "warmups": 0,
            "retry_limit": 1 if live else 0, "max_tokens_per_call": MAX_TOKENS if live else 0,
            "timeout_per_call": settings.call_timeout if live else None,
            "outcomes": {arm: [] for arm in arms}}
    if result_path:
        result_path.touch(exist_ok=False)
    save(data, result_path, budget, cases)

    def transport(arm):
        inner = httpx.MockTransport(mock) if mock else httpx.AsyncHTTPTransport(retries=0)
        return Capped(arm, budget, inner)

    with tempfile.TemporaryDirectory() as tmp, asyncio.Runner() as runner, contextlib.ExitStack() as stack:
        settings = replace(settings, state_dir=Path(tmp), requests_per_minute_ip=100000, live_runs_per_minute_ip=1000)
        app = create_app(settings, transport=transport("rowproof_auto") if live else None)
        api = stack.enter_context(TestClient(app, base_url="https://localhost"))
        api.get("/api/v1/healthz").raise_for_status()
        clients = {}
        for arm in ("direct", "structured") if live else ():
            clients[arm] = httpx.AsyncClient(transport=transport(arm), timeout=settings.call_timeout,
                                            headers={"Authorization": f"Bearer {settings.api_key}"})
            stack.callback(runner.run, clients[arm].aclose())
        for index, case in enumerate(cases):
            api.cookies.clear()
            budget.remaining = len(cases) - index - 1
            first = index % len(arms)
            for arm in arms[first:] + arms[:first]:
                before, denied = budget.sent[arm], budget.blocked[arm]
                start = time.perf_counter()
                try:
                    if budget.denied:
                        got = {"verdict": None, "why": "provider_access_denied"}
                    elif arm in clients:
                        system = prompts[arm] + "\n" + prompts["format"]
                        got = runner.run(ask(clients[arm], settings, system, case, citations=True))
                    else:
                        got = product(case, api, live)
                except (httpx.HTTPError, ValueError, KeyError, TypeError, TimeoutError) as exc:
                    got = {"verdict": None, "why": type(exc).__name__}
                ms = round((time.perf_counter() - start) * 1000, 1)
                sent = budget.sent[arm] - before
                # Local budget refusal is never counted as a provider request.
                trace = got.get("trace", [])[:sent]
                while len(trace) < sent:
                    trace.append({"status": "missing_trace", "duration_ms": 0})
                if live:
                    got["trace"] = trace
                data["outcomes"][arm].append({"id": case["id"], "category": case["category"], "expected": case["expected"],
                                              "got": got, "ms": ms, "blocked": budget.blocked[arm] - denied})
                save(data, result_path, budget, cases)
            if live:
                print(f"{index+1}/{len(cases)} cases, {sum(budget.sent.values())}/{limit} attempts sent", flush=True)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--estimate", action="store_true")
    parser.add_argument("--confirm-spend", action="store_true")
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rescore", type=Path)
    args = parser.parse_args()
    cases, _, _ = challenge()
    if args.rescore:
        if args.live or args.estimate or args.confirm_spend or args.out:
            parser.error("Use --rescore on its own")
        stored = json.loads(args.rescore.read_text())
        print(json.dumps(rescore(stored, cases), indent=2))
        return
    limit = args.max_calls or 0
    if args.live:
        if not 3 * len(cases) <= limit <= 6 * len(cases):
            parser.error("--live needs an explicit --max-calls of 54 to 108")
        print(f"18 cases x 3 arms. Expected 51 calls before retries. Hard cap {limit // 3} per arm, {limit} total, "
              f"{limit * MAX_TOKENS} completion tokens plus inputs. No verified dollar rate.")
        if args.estimate:
            return
        if not args.confirm_spend or not args.out:
            parser.error("A paid run requires --confirm-spend and a new --out file")
        settings = Settings.from_env()
        if not settings.live_available or settings.daily_call_limit < limit:
            parser.error("Live access unavailable or configured daily call limit below requested ceiling. No calls sent.")
    else:
        if limit or args.confirm_spend:
            parser.error("Only --live accepts a call budget")
        if args.estimate:
            print("18 structured cases. Zero provider calls.")
            return
        settings = Settings(live_enabled=False)
    data = run(settings, args.live, limit, args.out)
    print(json.dumps(data["summary"], indent=2))
    for arm, rows in data["outcomes"].items():
        for row in rows:
            if not row["score"]["all_right"]:
                print("MISS", arm, row["id"], row["got"].get("why"))
    if data["auth_denied"]:
        raise SystemExit("Provider access denied. Unavailable answers retained.")


if __name__ == "__main__":
    main()
