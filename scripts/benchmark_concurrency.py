"""Does running independent investigations at the same time save time, and does it change any answer?

    uv run python scripts/benchmark_concurrency.py                                    simulated model delays. Free
    uv run python scripts/benchmark_concurrency.py --live --pairs 3 --estimate        show the calls a live run would make
    uv run --env-file .env python scripts/benchmark_concurrency.py --live --pairs 3 --confirm-spend

One investigation is a chain: read the claim, calculate, then read an objection to that result. Each step
needs the one before, so nothing inside it runs in parallel. This measures throughput over a batch of
unrelated claims. One person checking one claim gains nothing from it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import random
import statistics
import sys
import tempfile
import time
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import httpx
from rowproof.config import Settings
from rowproof.language import interpret, read
from rowproof.main import create_app
from rowproof.nexus.client import MAX_TOKENS
from rowproof.registry import Catalog

WORKERS = 4
LOW, HIGH = 0.6, 2.4  # seconds, invented. Not a measurement of Nexus
BATCH = [  # dataset, claim, expected status
    ("airlines", "America West had a lower delay rate than Alaska overall.", "supported"),
    ("admissions", "The admission rate was higher for men than for women overall.", "supported"),
    ("carriers", "Delta had a lower late-arrival rate than Southwest at every airport.", "supported"),
    ("campaign", "Campaign A had a higher conversion rate than Campaign B overall.", "supported"),
    ("airlines", "America West had a lower delay rate than Alaska at every airport.", "contradicted"),
    ("admissions", "The admission rate was higher for men than for women in every department.", "contradicted"),
    ("carriers", "Southwest had a higher on-time rate than Delta overall.", "contradicted"),
    ("campaign", "Campaign A had a higher conversion rate than Campaign B in every audience.", "contradicted"),
]


class Simulated:
    """Stands in for the provider. Waits a seeded time, then answers with the plan the fixed rules find."""

    def __init__(self, catalog: Catalog) -> None:
        self.replies, self.delays = {}, {}
        for dataset, claim, _ in BATCH:
            ds = catalog.datasets[dataset]
            plan = interpret(read(claim, ds), ds).plan.canonical()
            keep = ("group_a", "group_b", "metric", "operator", "scope", "magnitude", "minimum_share")
            self.replies[claim] = {"kind": "plan", "plan": {k: plan[k] for k in keep}, "bindings": []}

    def schedule(self, pair: int) -> None:
        rng = random.Random(f"delays-{pair}")
        self.delays = {claim: rng.uniform(LOW, HIGH) for _, claim, _ in BATCH}

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        claim = json.loads(json.loads(request.content)["messages"][1]["content"])["claim"]
        await asyncio.sleep(self.delays[claim])
        return httpx.Response(200, json={"model": "simulated", "choices": [{"message": {"content": json.dumps(self.replies[claim])}}], "usage": {}})


@asynccontextmanager
async def person(app):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="https://bench.local/api/v1", timeout=60) as client:
        yield client


async def investigate(app, item: tuple[str, str, str]) -> dict:
    dataset, claim, want = item
    started = time.perf_counter()
    state = {}
    try:
        async with asyncio.timeout(60), person(app) as client:
            body = {"dataset_id": dataset, "claim": claim, "mode": "live", "client_request_id": str(uuid.uuid4())}
            run = (await client.post("/runs", json=body)).raise_for_status().json()["run_id"]
            while True:
                state = (await client.get(f"/runs/{run}")).raise_for_status().json()
                if state["state"] not in ("accepted", "interpreting", "computing"):
                    break
                await asyncio.sleep(0.02)
        got = state["result"]["verdict"]["claim"]["status"] if state["result"] else state["state"]
    except (TimeoutError, httpx.HTTPError) as exc:
        got = type(exc).__name__
    return {"dataset": dataset, "claim": claim, "seconds": round(time.perf_counter() - started, 3),
            "right": got == want and state.get("state") == "complete", "expected": want, "got": got,
            "state": state.get("state"), "provider": state.get("provider", {}).get("status", "unavailable"),
            "calls": state.get("trace", [])}


async def arm(app, limit: int) -> dict:
    gate, started = asyncio.Semaphore(limit), time.perf_counter()

    async def one(item):
        async with gate:
            return await investigate(app, item)

    runs = await asyncio.gather(*(one(i) for i in BATCH))
    return {"wall_seconds": round(time.perf_counter() - started, 3), "runs": runs}


def summary(results: list[dict], live: bool) -> dict:
    walls, runs = [r["wall_seconds"] for r in results], [x for r in results for x in r["runs"]]
    each, calls = sorted(x["seconds"] for x in runs), [c for x in runs for c in x["calls"]]
    used = [c["usage"]["total_tokens"] for c in calls if (c.get("usage") or {}).get("total_tokens") is not None]
    return {"batch_seconds_median": round(statistics.median(walls), 2), "batch_seconds_all": walls,
            "one_claim_n": len(each), "one_claim_range": [each[0], each[-1]],
            "one_claim_median": round(statistics.median(each), 2), "one_claim_p95": round(each[max(0, -(-95 * len(each) // 100) - 1)], 2),
            "right": f"{sum(x['right'] for x in runs)}/{len(runs)}", "not_live": sum(x["provider"] != "live" for x in runs),
            "results": dict(Counter(x["got"] for x in runs)), "provider_status": dict(Counter(x["provider"] for x in runs)),
            "calls": len(calls), "failed_calls": sum(c["status"] != "validated" for c in calls), "tokens": sum(used) if used else None,
            "calls_with_token_usage": len(used), "live_calls": len(calls) if live else 0,
            "cost": "Unknown. No price in the provider trace." if live else "No provider calls. Simulated delays.",
            "models": dict(Counter(c["returned"] or "undisclosed" for c in calls))}


async def measure(opt, settings: Settings) -> dict:
    stub = None if opt.live else Simulated(Catalog.load(settings.data_dir))
    app = create_app(settings, transport=None if opt.live else httpx.MockTransport(stub))
    found: dict[str, list[dict]] = {"sequential": [], "concurrent": []}
    async with app.router.lifespan_context(app):
        if stub:
            stub.delays = dict.fromkeys(stub.replies, 0.0)
            await arm(app, 1)  # warm up the calculation. A live run skips this, because it would cost money
        for pair in range(opt.pairs):
            if stub:
                stub.schedule(pair)
            for name in ("sequential", "concurrent") if pair % 2 == 0 else ("concurrent", "sequential"):
                found[name].append(await arm(app, 1 if name == "sequential" else WORKERS))
    ratios = [round(s["wall_seconds"] / c["wall_seconds"], 2) for s, c in zip(found["sequential"], found["concurrent"], strict=True)]
    if stub:
        # The API uses its live transport path. Do not label the mock as a real provider in the report.
        for batches in found.values():
            for batch in batches:
                for run in batch["runs"]:
                    if run["provider"] == "live":
                        run["provider"] = "simulated"
    return {"arms": {k: summary(v, opt.live) for k, v in found.items()}, "speedup_by_pair": ratios,
            "speedup_median": statistics.median(ratios), "observations": found}


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--pairs", type=int, default=6)
    args.add_argument("--live", action="store_true")
    args.add_argument("--estimate", action="store_true")
    args.add_argument("--confirm-spend", action="store_true")
    args.add_argument("--out", type=Path)
    opt = args.parse_args()
    if opt.pairs < 1:
        args.error("--pairs must be positive")
    calls = opt.pairs * 2 * len(BATCH)
    if opt.live:
        print(f"Live estimate: {calls} calls before retries, at most {2 * calls} calls and {2 * calls * MAX_TOKENS['interpret']} "
              "completion tokens, plus input tokens. Cost unknown without verified rates for each served model.")
        if opt.estimate:
            return 0
        if not opt.confirm_spend:
            print("Add --confirm-spend to run it.")
            return 2
    elif opt.estimate:
        print("No provider calls. The default benchmark uses simulated delays.")
        return 0
    if opt.live and not Settings.from_env().live_available:
        print("Set FIREWORKS_API_KEY and enable live calls first.")
        return 2
    with tempfile.TemporaryDirectory() as state:
        base = Settings.from_env() if opt.live else Settings(api_key="simulated")
        many = 10**6
        settings = replace(base, state_dir=Path(state), live_runs_per_minute=many, live_runs_per_minute_ip=many, requests_per_minute_ip=many,
                           concurrent_calls=WORKERS)
        got = asyncio.run(measure(opt, settings))
    out = {"timings": "live Nexus Auto calls" if opt.live else f"SIMULATED model delays of {LOW} to {HIGH} seconds. Says nothing about Nexus speed",
           "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "python": platform.python_version(), "pairs": opt.pairs,
           "machine": platform.machine(), "live": opt.live, "warmup_batches_excluded": 0 if opt.live else 1,
           "requested": "auto", "max_retries_per_claim": 1, "completion_limit": MAX_TOKENS["interpret"],
           "p95_method": "Nearest rank across individual claims. Use 30 or more observations to assess a target.",
           "claims_per_batch": len(BATCH), "workers": WORKERS, "order": "alternates between pairs", "cache": "calculation cache on in both arms. Replies are never cached",
           **got}
    text = json.dumps(out, indent=2)
    if opt.out:
        opt.out.write_text(text + "\n", "utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "observations"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
