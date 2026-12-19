"""One real investigation, challenge and correction through Nexus Auto. Spends provider credit."""

from __future__ import annotations

import json
import sys
import tempfile
import uuid
from dataclasses import replace
from pathlib import Path

from rowproof.config import Settings
from rowproof.main import create_app
from starlette.testclient import TestClient

CLAIM = "America West had a lower delay rate than Alaska overall."
OBJECTION = "Could America West still win if both airlines had the same mix of airports?"


def main() -> int:
    settings = Settings.from_env()
    if not settings.live_available:
        print("Skipped: set FIREWORKS_API_KEY to run this. Nothing was called.")
        return 2
    runs, fix = [], None
    with tempfile.TemporaryDirectory() as state:
        app = create_app(replace(settings, state_dir=Path(state)))
        with TestClient(app, base_url="https://localhost") as client:

            def settle(reply) -> dict:
                url = f"/api/v1/runs/{reply.raise_for_status().json()['run_id']}"
                client.get(f"{url}/events")  # returns when the run finishes
                return client.get(url).json()

            first = settle(client.post("/api/v1/runs", json={
                "dataset_id": "airlines", "claim": CLAIM, "mode": "live", "client_request_id": str(uuid.uuid4())}))
            runs.append(first)
            if first["state"] == "complete":
                runs.append(settle(client.post(f"/api/v1/runs/{first['run_id']}/challenge", json={
                    "expected_revision": first["revision"], "objection": OBJECTION, "client_request_id": str(uuid.uuid4())})))
                fix = client.post(f"/api/v1/runs/{first['run_id']}/repairs", json={
                    "expected_revision": first["revision"]}).raise_for_status().json()["selection"]
    print(json.dumps({"runs": [{"state": r["state"], "provider": r["provider"], "trace": r["trace"]} for r in runs], "correction": fix}, indent=2))
    passed = len(runs) == 2 and fix is not None and fix["status"] == "validated" and all(r["provider"]["status"] == "live" and r["state"] == "complete" for r in runs)
    print("PASS: all three stages used a validated live reply." if passed else "FAIL: at least one stage did not get a validated live reply.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
