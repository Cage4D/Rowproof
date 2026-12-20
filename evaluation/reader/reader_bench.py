"""Pair the production readers on frozen, public inputs. The default run is local only."""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import tempfile
import time
import uuid
from collections import Counter
from contextlib import ExitStack
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import httpx
from reader_cases import HERE, ROOT, digest, load, schemas, verify
from rowproof.config import Settings
from rowproof.engine import ENGINE_VERSION
from rowproof.main import create_app
from rowproof.nexus.client import MAX_TOKENS
from rowproof.nexus.telemetry import MODEL
from starlette.testclient import TestClient

DATA = schemas()
COMPLEMENTS = {"delay_rate": "on_time_rate", "late_rate": "on_time_rate", "admission_rate": "rejection_rate"}
WAITING = {"accepted", "computing", "interpreting"}
LIMIT = 24


class Meter(httpx.AsyncBaseTransport):
    """Only the selected reader action may send requests. Count sends before dispatch, even on timeout."""

    def __init__(self, transport):
        self.transport = transport
        self.sent = self.blocked = self.ceiling = 0
        self.denied = False

    async def handle_async_request(self, request):
        if self.sent >= min(LIMIT, self.ceiling) or self.denied:
            self.blocked += 1
            raise httpx.RequestError("No further requests allowed")
        self.sent += 1
        reply = await self.transport.handle_async_request(request)
        if reply.status_code in (401, 403):
            self.denied = True
        return reply

    async def aclose(self):
        await self.transport.aclose()


def base_plan(case):
    dataset = case["dataset"]
    meta = DATA[dataset]
    return {"dataset_id": dataset, "dimension": meta["group"]["column"], "stratify_by": meta["stratum"]["column"], **case["base"]}


def plan_matches(case, plan):
    """Accept equivalent group order and exact complements without dropping population or size qualifiers."""
    key = case["expected"]
    if not plan or key.get("action") or plan["dataset_id"] != case["dataset"]:
        return False
    if {plan["group_a"], plan["group_b"]} != {key["group_a"], key["group_b"]} or plan["scope"] != key["scope"]:
        return False
    opposite = plan["metric"] == COMPLEMENTS.get(key["metric"])
    if not opposite and plan["metric"] != key["metric"]:
        return False
    flip = opposite != (key["group_a"] != plan["group_a"])
    direction = {"lt": "gt", "gt": "lt"}[key["operator"]] if flip else key["operator"]
    if plan["operator"] != direction or plan.get("magnitude") != key.get("magnitude"):
        return False
    floor = plan.get("minimum_share")
    value = Fraction(int(floor["numerator"]), int(floor["denominator"])) if floor else None
    if value != (Fraction(key["floor"]) if "floor" in key else None):
        return False
    meta = DATA[case["dataset"]]
    field = meta["stratum"]["column"]
    if plan["stratify_by"] != field or plan["dimension"] != meta["group"]["column"]:
        return False
    levels = {s["value"] for s in meta["stratum"]["categories"]}
    filters = plan.get("filters", [])
    if len(filters) > 1 or (filters and filters[0]["column"] != field):
        return False
    included = set(filters[0]["values"]) if filters else levels
    return included == levels - {key.get("omit")}


def get_result(client, endpoint, payload):
    response = client.post("/api/v1" + endpoint, json=payload).raise_for_status().json()
    prior = "/api/v1/runs/" + response["run_id"]
    deadline = time.monotonic() + 35
    while True:
        result = client.get(prior).raise_for_status().json()
        if result["state"] not in WAITING:
            return result
        if time.monotonic() >= deadline:
            raise TimeoutError("No final API state")
        time.sleep(0.005)


def snapshot(result):
    return {"state": result["state"], "plan": result["plan"],
            "verdict": result["result"]["verdict"]["claim"]["status"] if result["result"] else None,
            "issues": [i["code"] for i in result["issues"]], "options": [c["plan"] for c in result["choices"]]}


def grade(case, row):
    key = case["expected"]
    def correct(response):
        return (response["state"] == "complete" and plan_matches(case, response.get("plan"))
                and response.get("verdict") == key.get("verdict"))

    withheld = (row["state"] == "awaiting_choice" and bool(row.get("issues"))
                and not row.get("plan") and not row.get("verdict"))
    want_stop = key.get("action") == "withhold"
    first = withheld if want_stop else correct(row)
    recovered = (not want_stop and withheld and "resolution" in row and correct(row["resolution"])
                 and row["resolution"]["plan"] in row["options"])
    return {"first": first, "withheld": withheld, "unsafe_completion": row["state"] == "complete" and not first,
            "one_choice_recovery": recovered, "resolved": first or recovered}


def investigate(case, client, arm, meter):
    client.cookies.clear()
    endpoint, query = "/runs", {"dataset_id": case["dataset"], "claim": case["prompt"]}
    live = arm == "auto"
    if "base" in case:
        # A fresh typed parent fixes conversational context and needs no interpretation request.
        parent = get_result(client, "/runs", {"dataset_id": case["dataset"], "plan": base_plan(case),
                                             "mode": "structured", "client_request_id": str(uuid.uuid4())})
        if parent["state"] != "complete" or parent["trace"]:
            raise ValueError("Invalid follow-up context")
        endpoint = f"/runs/{parent['run_id']}/challenge"
        query = {"objection": case["prompt"], "expected_revision": parent["revision"]}
    query.update(mode="live" if live else "structured", client_request_id=str(uuid.uuid4()))
    if live:
        meter.ceiling = meter.sent + 2
    start = time.perf_counter()
    try:
        result = get_result(client, endpoint, query)
    finally:
        if live:
            meter.ceiling = meter.sent
    ms = round(1000 * (time.perf_counter() - start), 1)
    row = {**snapshot(result), "first_ms": ms, "provider": result["provider"], "trace": result["trace"]}
    match = next((c for c in result["choices"] if plan_matches(case, c["plan"])), None)
    if result["state"] == "awaiting_choice" and match:
        start = time.perf_counter()
        try:
            answer = get_result(client, f"/runs/{result['run_id']}/resolve", {"choice_id": match["id"]})
            row["resolution"] = snapshot(answer)
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError) as exc:
            row["resolution"] = {"state": type(exc).__name__}
        row["resolve_ms"] = round(1000 * (time.perf_counter() - start), 1)
    return row


def summarize(rows):
    def ratio(items, field):
        return f"{sum(x['score'][field] for x in items)}/{len(items)}"

    answers = [r for r in rows if r["task"] in ("paraphrase", "objection")]
    stops = [r for r in rows if r not in answers]
    choices = [r for r in answers if r["score"]["withheld"]]
    traces = [t for r in rows for t in r.get("trace", [])]
    tokens = [t["usage"]["total_tokens"] for t in traces if (t.get("usage") or {}).get("total_tokens") is not None]
    ms = sorted(r["first_ms"] for r in rows if r.get("first_ms") is not None)
    return {
        "attempted": len(rows), "first_decisions": ratio(rows, "first"), "first_correct_answers": ratio(answers, "first"),
        "by_task_first": {task: ratio([r for r in rows if r["task"] == task], "first")
                          for task in ("paraphrase", "objection", "ambiguous", "unsupported")},
        "correct_stops": ratio(stops, "withheld"), "inappropriate_automatic_answers": ratio(rows, "unsafe_completion"),
        "unnecessary_stops": ratio(answers, "withheld"), "one_choice_recovery": ratio(choices, "one_choice_recovery"),
        "correct_answers_after_one_choice": ratio(answers, "resolved"), "total_after_one_choice": ratio(rows, "resolved"),
        "failed_requests": sum(r["state"] not in ("complete", "awaiting_choice") for r in rows),
        "first_latency_n": len(ms), "median_first_ms": round(statistics.median(ms), 1) if ms else None,
        "range_first_ms": [ms[0], ms[-1]] if ms else None,
        "attempts": len(traces), "statuses": dict(Counter(t["status"] for t in traces)),
        "served": dict(Counter(t.get("returned") or "undisclosed" for t in traces)),
        "fallbacks": sum(r.get("provider", {}).get("status") == "degraded" for r in rows),
        "calls_with_usage": len(tokens), "total_tokens": sum(tokens) if tokens else None,
    }


def calculate(report, cases):
    if report["manifest_sha256"] != digest(HERE / "manifest.json"):
        raise ValueError("Wrong manifest")
    results = report["outcomes"]
    if set(results) != ({"fixed", "auto"} if report["mode"] in ("live", "simulation") else {"fixed"}):
        raise ValueError("Wrong arms")
    for rows in results.values():
        if len(rows) > len(cases):
            raise ValueError("Extra cases")
        for case, row in zip(cases[:len(rows)], rows, strict=True):
            if case["id"] != row["id"] or case["task"] != row["task"]:
                raise ValueError("Wrong case order")
            row["score"] = grade(case, row)
    summary = {arm: summarize(rows) for arm, rows in results.items() if rows}
    pairs = []
    for local, live in zip(results["fixed"], results.get("auto", []), strict=False):
        if local["id"] != live["id"]:
            raise ValueError("Mismatched pair")
        pairs.append({"id": local["id"], "first_change": int(live["score"]["first"]) - int(local["score"]["first"]),
                      "after_choice_change": int(live["score"]["resolved"]) - int(local["score"]["resolved"])})
    return {"complete": all(len(rows) == len(cases) for rows in results.values()), "summary": summary, "pairs": pairs}


def run(settings, path=None, *, live=False, mock=None):
    cases = load()
    for case in cases:
        verify(case)
    if live and mock:
        raise ValueError("Cannot mix simulated and live traffic")
    paired = live or mock is not None
    if live and (not settings.live_available or settings.daily_call_limit < LIMIT):
        raise ValueError("Live route unavailable or configured limit too low. No requests sent.")
    if max(MAX_TOKENS["interpret"], MAX_TOKENS["challenge"]) > 1500:
        raise ValueError("Unexpected token limit")
    if path:
        path.touch(exist_ok=False)
    arms = ("fixed", "auto") if paired else ("fixed",)
    source = ROOT / "apps/api/rowproof"
    data = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "mode": "live" if live else "simulation" if paired else "offline",
            "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "local_app_edits": bool(subprocess.check_output(["git", "status", "--porcelain", "apps/api"], cwd=ROOT)),
            "manifest_sha256": digest(HERE / "manifest.json"), "harness_sha256": digest(Path(__file__)), "engine": ENGINE_VERSION,
            "source_sha256": {file: digest(source / file) for file in ("language.py", "nexus/validation.py", "nexus/client.py", "runs.py")},
            "requested": MODEL if paired else None, "limit": LIMIT if paired else 0, "timeout_seconds": settings.call_timeout,
            "max_tokens": max(MAX_TOKENS["interpret"], MAX_TOKENS["challenge"]), "outcomes": {arm: [] for arm in arms}}
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        meter = Meter(httpx.MockTransport(mock) if mock is not None else httpx.AsyncHTTPTransport(retries=0)) if paired else None
        clients = {}
        for arm in arms:
            chosen = settings if arm == "auto" else Settings(live_enabled=False)
            chosen = replace(chosen, state_dir=Path(tmp) / arm, data_dir=ROOT / "data", daily_call_limit=LIMIT if arm == "auto" else 0)
            app = create_app(chosen, transport=meter if arm == "auto" else None)
            clients[arm] = stack.enter_context(TestClient(app, base_url="https://localhost"))
            clients[arm].get("/api/v1/healthz").raise_for_status()
        for index, case in enumerate(cases):
            for arm in arms if index % 2 == 0 else reversed(arms):
                before = meter.sent if meter else 0
                started = time.perf_counter()
                try:
                    if arm == "auto" and meter.denied:
                        row = {"state": "provider_access_denied"}
                    else:
                        row = investigate(case, clients[arm], arm, meter)
                except (httpx.HTTPError, ValueError, KeyError, TypeError, TimeoutError) as exc:
                    row = {"state": type(exc).__name__, "first_ms": round((time.perf_counter() - started) * 1000, 1)}
                sent = meter.sent - before if meter else 0
                row.update(id=case["id"], task=case["task"], requests=sent)
                row["trace"] = row.get("trace", [])[:sent]
                data["outcomes"][arm].append(row)
                data.update(calculate(data, cases), sent=meter.sent if meter else 0, blocked=meter.blocked if meter else 0)
                if path:
                    temp = path.with_suffix(path.suffix + ".partial")
                    temp.write_text(json.dumps(data, indent=1) + "\n")
                    temp.replace(path)
            if paired:
                print(f"Recorded {index+1}/{len(cases)} pairs. Sent {meter.sent}/{LIMIT} attempts.", flush=True)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--confirm-spend", action="store_true")
    parser.add_argument("--estimate", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rescore", type=Path)
    args = parser.parse_args()
    if args.rescore:
        if args.live or args.estimate or args.confirm_spend or args.max_calls is not None or args.out:
            parser.error("Use --rescore by itself")
        report = json.loads(args.rescore.read_text())
        print(json.dumps(calculate(report, load()), indent=2))
        return
    if args.estimate:
        print("12 prompts, 12 initial Auto calls, ceiling 24 sends including retries and 36,000 completion tokens plus input. Price unknown.")
        return
    if args.live:
        if args.max_calls != LIMIT or not args.confirm_spend or not args.out:
            parser.error("Paid runs require --max-calls 24 --confirm-spend --out NEW_FILE")
        settings = Settings.from_env()
    else:
        if args.confirm_spend or args.max_calls is not None:
            parser.error("Only --live accepts a budget")
        settings = Settings(live_enabled=False)
    data = run(settings, args.out, live=args.live)
    print(json.dumps(data["summary"], indent=2))
    for arm, rows in data["outcomes"].items():
        for row in rows:
            if not row["score"]["first"]:
                print("MISS", arm, row["id"], row["state"], row["score"])
    if data["blocked"] or any(r["state"] == "provider_access_denied" for r in data["outcomes"].get("auto", [])):
        raise SystemExit("Some requests were blocked. Retained all observations.")


if __name__ == "__main__":
    main()
