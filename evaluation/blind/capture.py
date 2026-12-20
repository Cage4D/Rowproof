"""Collect answers without consulting editorial labels. No live traffic by default."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

import httpx
from rowproof.config import Settings
from rowproof.main import create_app
from rowproof.nexus.client import MAX_TOKENS
from starlette.testclient import TestClient

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "reader"))
from reader_bench import base_plan, get_result, snapshot  # noqa: E402


class Budget(httpx.AsyncBaseTransport):
    """Arm the transport only for a single language action in a fresh session."""

    def __init__(self, transport, limit):
        self.transport = transport
        self.limit = limit
        self.sent = self.remaining = self.blocked = 0
        self.denied = False

    async def handle_async_request(self, request):
        if (self.denied or self.sent >= self.limit or self.remaining <= 0 or
                str(request.url) != "https://api.fireworks.ai/inference/v1/chat/completions"):
            self.blocked += 1
            raise httpx.RequestError("Outside approved action")
        self.sent += 1
        self.remaining -= 1
        reply = await self.transport.handle_async_request(request)
        self.denied = reply.status_code in (401, 403)
        return reply

    async def aclose(self):
        await self.transport.aclose()


def record(result):
    item = snapshot(result)
    item["labels"] = [o["label"] for o in result["choices"]]
    item["normalized"] = result["normalized_claim"]
    if result["result"]:
        fact = result["result"]["facts"]["observed.gap"]
        item["gap"] = f"{fact['numerator']}/{fact['denominator']}"
        item["row_ids"] = sorted(fact["row_ids"])
    return item


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 1)


def observe(client, case, budget=None):
    client.cookies.clear()
    endpoint, body = "/runs", {"dataset_id": case["dataset"], "claim": case["prompt"]}
    if "base" in case:
        parent = get_result(client, "/runs", {"plan": base_plan(case), "dataset_id": case["dataset"],
                                              "client_request_id": str(uuid.uuid4()), "mode": "structured"})
        if parent["state"] != "complete" or parent["trace"]:
            raise ValueError("Invalid parent")
        endpoint = f"/runs/{parent['run_id']}/challenge"
        body = {"expected_revision": parent["revision"], "objection": case["prompt"]}
    body.update(mode="live" if budget else "structured", client_request_id=str(uuid.uuid4()))
    if budget:
        budget.remaining = 2
    start = time.perf_counter()
    try:
        answered = get_result(client, endpoint, body)
    finally:
        if budget:
            budget.remaining = 0
    latency = elapsed(start)
    row = {**record(answered), "first_ms": latency, "provider": answered["provider"], "trace": answered["trace"]}
    if answered["state"] == "awaiting_choice" and answered["choices"]:
        # This is a synthetic interaction in an isolated store, never a user confirmation.
        first = answered["choices"][0]
        start = time.perf_counter()
        try:
            selected = get_result(client, f"/runs/{answered['run_id']}/resolve", {"choice_id": first["id"]})
            row["selection"] = record(selected)
        except (TimeoutError, httpx.HTTPError, ValueError, KeyError) as e:
            row["selection"] = {"state": type(e).__name__}
        row["selection_ms"] = elapsed(start)
    return row


def checked_inputs():
    manifest = json.loads((HERE / "manifest.json").read_text())
    for name, expected in manifest["sha256"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError("File does not match preregistration: " + name)
    return json.loads((HERE / "requests.json").read_text())


def capture(settings, cases, path, limit=0, transport=None):
    if not 0 <= limit <= 48:
        raise ValueError("Budget must be between zero and 48")
    if limit and (not settings.live_available or settings.daily_call_limit < limit):
        raise ValueError("No eligible key or insufficient configured allowance")
    if not 0 < max(MAX_TOKENS["interpret"], MAX_TOKENS["challenge"]) <= 1500:
        raise ValueError("Unexpected completion cap")
    path.touch(exist_ok=False)
    report = {"mode": "simulation" if transport is not None else "live" if limit else "fixed",
              "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "manifest": hashlib.sha256((HERE / "manifest.json").read_bytes()).hexdigest(),
              "limit": limit, "timeout_seconds": settings.call_timeout, "records": []}
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        budget = Budget(transport or httpx.AsyncHTTPTransport(retries=0), limit) if limit else None
        clients = {}
        for arm in (["fixed", "auto"] if limit else ["fixed"]):
            config = replace(settings if arm == "auto" else Settings(live_enabled=False),
                             state_dir=Path(tmp) / arm, data_dir=ROOT / "data", daily_call_limit=limit if arm == "auto" else 0)
            app = create_app(config, transport=budget if arm == "auto" else None)
            clients[arm] = stack.enter_context(TestClient(app, base_url="https://localhost"))
            clients[arm].get("/api/v1/healthz").raise_for_status()
        for index, case in enumerate(cases):
            for arm in clients if index % 2 == 0 else reversed(clients):
                meter = budget if arm == "auto" else None
                before = meter.sent if meter else 0
                if meter and (meter.denied or meter.sent >= limit):
                    continue
                try:
                    row = observe(clients[arm], case, meter)
                except (ValueError, KeyError, TimeoutError, httpx.HTTPError) as exc:
                    row = {"state": type(exc).__name__}
                row.update(id=case["id"], arm=arm, calls=meter.sent - before if meter else 0)
                report["records"].append(row)
                report.update(sent=budget.sent if budget else 0, blocked=budget.blocked if budget else 0)
                temp = path.with_suffix(path.suffix + ".partial")
                temp.write_text(json.dumps(report, indent=1) + "\n")
                temp.replace(path)
            print(f"{index + 1}/{len(cases)} requests recorded. {report['sent']}/{limit} sends.", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-calls", type=int, default=0)
    parser.add_argument("--confirm-spend", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.live != args.confirm_spend or args.live != bool(args.max_calls):
        parser.error("Live traffic requires --live --confirm-spend --max-calls N together")
    capture(Settings.from_env() if args.live else Settings(live_enabled=False), checked_inputs(), args.out, args.max_calls)
