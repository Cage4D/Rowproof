"""Start the real server in its own process and use it the way a browser would."""

import json
import os
import socket
import subprocess
import sys
import time
import uuid

import httpx
import pytest


@pytest.fixture
def server(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k != "FIREWORKS_API_KEY"}
    env |= {"COOKIE_SECURE": "false", "STATE_DIR": str(tmp_path)}
    log = (tmp_path / "server.log").open("w+")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "rowproof.main:create_app", "--factory", "--port", str(port)], env=env, stdout=log, stderr=log)
    with httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1", timeout=15) as client:
        deadline = time.monotonic() + 20
        while True:
            try:
                client.get("/healthz").raise_for_status()
                break
            except httpx.TransportError:
                assert process.poll() is None and time.monotonic() < deadline, (tmp_path / "server.log").read_text()
                time.sleep(0.05)
        yield client, tmp_path / "server.log"
        process.terminate()
        assert process.wait(15) is not None
    log.close()


def stream(client, run_id):
    events = []
    with client.stream("GET", f"/runs/{run_id}/events") as reply:
        assert reply.headers["content-type"].startswith("text/event-stream") and reply.headers["x-accel-buffering"] == "no"
        for line in reply.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
                yield events[-1]


def test_claim_to_bundle_over_http(server):
    client, log = server
    body = {"dataset_id": "airlines", "claim": "America West had fewer delays", "client_request_id": str(uuid.uuid4())}
    run_id = client.post("/runs", json=body).raise_for_status().json()["run_id"]
    seen = []
    for event in stream(client, run_id):  # the stream stays open across the question, then carries the answer
        seen.append(event["event"])
        if event["event"] == "choice.required":
            run = client.get(f"/runs/{run_id}").json()
            choice = next(c for c in run["choices"] if c["unit"] == "percent")
            client.post(f"/runs/{run_id}/resolve", json={"choice_id": choice["id"]}).raise_for_status()
    assert seen[0] == "run.accepted" and "baseline.ready" in seen and seen[-1] == "run.finished"
    run = client.get(f"/runs/{run_id}").json()
    assert run["result"]["facts"]["observed.a.rate"]["display"] == "10.89%"
    assert client.post(f"/runs/{run_id}/replay").json()["matched"]
    assert client.get(f"/runs/{run_id}/bundle").content[:2] == b"PK"
    assert "fewer delays" not in log.read_text()
