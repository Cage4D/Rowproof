"""Start the real server in its own process and use it the way a browser would."""

import io
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path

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


ISOLATED = (["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"]
            if sys.platform == "darwin" else ["unshare", "-rn"])


def test_messy_spreadsheet_to_offline_proof(server, tmp_path):
    """The whole second half of the demo: open a file, confirm columns, change a number, prove it offline, reject a fake."""
    client, log = server
    data = (Path(__file__).resolve().parents[2] / "examples" / "synthetic-messy.xlsx").read_bytes()
    opened = client.post("/imports", content=data, headers={"content-type": "application/octet-stream"}).raise_for_status().json()
    view = client.post(f"/imports/{opened['import_id']}/view", json={"sheet": "Results"}).raise_for_status().json()
    assert view["header_row"] == 3
    columns = {role: r["column"] for role, r in view["suggestion"]["roles"].items()}
    assert columns == {"group": "E", "stratum": "C", "events": "D", "total": "B"}, view["suggestion"]
    body = {"sheet": "Results", "header_row": 3, "columns": columns, "confirmed": True, "metadata": {
        "event_label": "conversions", "total_label": "visitors", "group_label": "campaign", "stratum_label": "audience",
        "source_note": "Synthetic practice file", "period": "Invented", "higher_is_better": True}}
    refused = client.post(f"/imports/{opened['import_id']}/snapshot", json=body)
    assert refused.status_code == 422 and {p["cell"] for p in refused.json()["error"]["details"]} >= {"B9", "D9"}  # the formula row
    saved = client.post(f"/imports/{opened['import_id']}/snapshot", json={**body, "skip_rows": [9]}).raise_for_status().json()
    assert saved["imported"]["rows_left_out"] == [9]
    run_id = client.post("/runs", json={"snapshot_id": saved["snapshot_id"], "claim": "A had a higher conversion rate than B overall.",
                                        "client_request_id": str(uuid.uuid4())}).raise_for_status().json()["run_id"]
    list(stream(client, run_id))
    run = client.get(f"/runs/{run_id}").json()
    stress = {r["id"]: r["status"] for r in run["result"]["stress_test"]}
    assert stress["numerical_accuracy"] == "Supported overall" and stress["equal_mix"] == stress["mix_sensitivity"] == "Reverses"
    out = tmp_path / "bundle"
    with zipfile.ZipFile(io.BytesIO(client.get(f"/runs/{run_id}/bundle").content)) as z:
        z.extractall(out)
    folder = next(out.rglob("replay.py")).parent
    blocked = subprocess.run([*ISOLATED, "true"], capture_output=True).returncode == 0 if shutil.which(ISOLATED[0]) else False
    command = [*(ISOLATED if blocked else []), sys.executable, "-I", "replay.py", "--verify"]
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0 and "VERIFIED" in done.stdout, done.stdout + done.stderr
    sheet = folder / "data.csv"
    sheet.write_text(sheet.read_text().replace(",90,100", ",91,100"))
    assert subprocess.run(command, cwd=folder, capture_output=True).returncode == 1
    assert "conversion rate" not in log.read_text()
    if not blocked:
        pytest.skip("everything passed, but this machine cannot switch networking off, so the offline part is unproven")
