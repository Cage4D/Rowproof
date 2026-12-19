"""Measure the API over real local HTTP, without a provider. Prints JSON. These are not browser or deployment numbers."""

from __future__ import annotations

import json
import platform
import socket
import statistics
import tempfile
import threading
import time
import uuid
from dataclasses import replace
from pathlib import Path

import httpx
import uvicorn
from rowproof.config import Settings
from rowproof.main import create_app

N = 100


def summary(samples: list[float]) -> dict:
    ordered = sorted(samples)
    return {"n": len(ordered), "median_ms": round(statistics.median(ordered), 1), "p95_ms": round(ordered[int(len(ordered) * 0.95) - 1], 1),
            "min_ms": round(ordered[0], 1), "max_ms": round(ordered[-1], 1)}


def main() -> None:
    with tempfile.TemporaryDirectory() as state, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        settings = replace(Settings(), state_dir=Path(state), cookie_secure=False, requests_per_minute_ip=10**9)
        server = uvicorn.Server(uvicorn.Config(create_app(settings), log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        timings: dict[str, list[float]] = {"submit_to_baseline": [], "submit_to_last_check": [], "evidence": [], "replay": [], "bundle": []}
        with httpx.Client(base_url=f"http://127.0.0.1:{sock.getsockname()[1]}/api/v1", timeout=30) as client:
            while not server.started:
                time.sleep(0.01)
            plan = None
            for i in range(N + 5):
                body: dict = {"dataset_id": "airlines", "client_request_id": str(uuid.uuid4()), "mode": "structured"}
                body |= {"plan": plan} if plan else {"claim": "America West had a lower delay rate than Alaska overall."}
                start = time.perf_counter()
                run = client.post("/runs", json=body).raise_for_status().json()["run_id"]
                marks = {}
                with client.stream("GET", f"/runs/{run}/events") as reply:
                    for line in reply.iter_lines():
                        if line.startswith("event: "):
                            marks.setdefault(line[7:], (time.perf_counter() - start) * 1000)
                plan = client.get(f"/runs/{run}").json()["plan"]
                step = {"submit_to_baseline": marks["baseline.ready"], "submit_to_last_check": marks["narrative.ready"]}
                for name, method, path in (("evidence", "GET", "facts/observed.gap"), ("replay", "POST", "replay"), ("bundle", "GET", "bundle")):
                    start = time.perf_counter()
                    client.request(method, f"/runs/{run}/{path}").raise_for_status()
                    step[name] = (time.perf_counter() - start) * 1000
                if i >= 5:  # leave out warm-up
                    for name, value in step.items():
                        timings[name].append(value)
        server.should_exit = True
        thread.join()
    print(json.dumps({"what": "local loopback, structured mode, one client, warm", "python": platform.python_version(),
                      "machine": platform.machine(), "results": {k: summary(v) for k, v in timings.items()}}, indent=2))


if __name__ == "__main__":
    main()
