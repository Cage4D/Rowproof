"""Measure structured investigations over loopback HTTP. Prints JSON without starting a browser or calling a provider."""

from __future__ import annotations

import json
import math
import platform
import socket
import statistics
import tempfile
import threading
import time
import uuid
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import httpx
import uvicorn
from rowproof.config import Settings
from rowproof.main import create_app

N, WARMUP = 100, 5


def summary(samples: list[float]) -> dict:
    ordered = sorted(samples)
    return {"n": len(ordered), "median_ms": round(statistics.median(ordered), 1), "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 1),
            "min_ms": round(ordered[0], 1), "max_ms": round(ordered[-1], 1)}


def investigate(client: httpx.Client, plan: dict | None) -> tuple[dict, dict]:
    body = {"dataset_id": "airlines", "client_request_id": str(uuid.uuid4()), "mode": "structured"}
    body |= {"plan": plan} if plan else {"claim": "America West had a lower delay rate than Alaska overall."}
    start = time.perf_counter()
    run = client.post("/runs", json=body).raise_for_status().json()["run_id"]
    marks = {}
    with client.stream("GET", f"/runs/{run}/events") as reply:
        reply.raise_for_status()
        event = None
        for line in reply.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
                elapsed = (time.perf_counter() - start) * 1000
                marks["last_check" if event.startswith("check.") else event] = elapsed
            elif event == "baseline.ready" and line.startswith("data: "):
                marks["engine_baseline"] = json.loads(line[6:])["payload"]["duration_ms"]
    state = client.get(f"/runs/{run}").raise_for_status().json()
    if state["state"] != "complete" or state["trace"] or state["result"]["verdict"]["claim"]["status"] != "supported":
        raise RuntimeError("Expected a complete, supported result with no model calls")
    step = {"submit_to_baseline": marks["baseline.ready"], "submit_to_last_check": marks["last_check"],
            "submit_to_narrative": marks["narrative.ready"], "engine_baseline": marks["engine_baseline"]}
    scenario = {"expected_revision": state["revision"], "scenario": {"kind": "equal"}}
    for name, path, method, payload in (("equal_mix", "scenarios", "POST", scenario), ("evidence", "facts/observed.gap", "GET", None),
                                        ("replay", "replay", "POST", None), ("bundle", "bundle", "GET", None)):
        start = time.perf_counter()
        response = client.request(method, f"/runs/{run}/{path}", json=payload).raise_for_status()
        step[name] = (time.perf_counter() - start) * 1000
        if name == "replay" and not (response.json()["matched"] and response.json()["independent"]["matched"]):
            raise RuntimeError("Evidence replay did not match")
    return state["plan"], step


def main() -> None:
    timings: dict[str, list[float]] = defaultdict(list)
    with tempfile.TemporaryDirectory() as state, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        settings = replace(Settings(), state_dir=Path(state), cookie_secure=False, requests_per_minute_ip=10**9)
        server = uvicorn.Server(uvicorn.Config(create_app(settings), log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{sock.getsockname()[1]}/api/v1", timeout=30, trust_env=False) as client:
                deadline = time.monotonic() + 30
                while not server.started:
                    if not thread.is_alive() or time.monotonic() > deadline:
                        raise RuntimeError("Benchmark server did not start")
                    time.sleep(0.01)
                plan = None
                for i in range(N + WARMUP):
                    plan, step = investigate(client, plan)
                    if i >= WARMUP:
                        for name, value in step.items():
                            timings[name].append(value)
        finally:
            server.should_exit = True
            thread.join()
    print(json.dumps({"what": "local loopback HTTP, airline plan, structured mode, one client, warm cache",
                      "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "warmup_excluded": WARMUP, "p95_method": "nearest rank",
                      "python": platform.python_version(), "machine": platform.machine(),
                      "results": {k: summary(v) for k, v in timings.items()}}, indent=2))


if __name__ == "__main__":
    main()
