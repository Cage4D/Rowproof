"""One real investigation, challenge and correction through Nexus Auto. Spends provider credit."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import uuid
from dataclasses import replace
from pathlib import Path

from rowproof.config import Settings
from rowproof.main import create_app
from starlette.testclient import TestClient

CLAIM = "America West had a lower delay rate than Alaska overall."
OBJECTION = "Could America West still win if both airlines had the same mix of airports?"


def summary(run: dict) -> dict:
    result = run["result"]
    return {
        "state": run["state"], "provider": run["provider"], "trace": run["trace"],
        "scope": run["plan"]["scope"] if run["plan"] else None,
        "claim_status": result["verdict"]["claim"]["status"] if result else None,
        "possibility": result["verdict"]["claim"]["possibility"] if result else None,
    }


def main() -> int:
    settings = Settings.from_env()
    if not settings.live_available:
        print("Skipped: set FIREWORKS_API_KEY to run this. Nothing was called.")
        return 2
    runs, fix, proof = [], None, None
    with tempfile.TemporaryDirectory() as state:
        # The smoke run may spend at most three calls, including any retry.
        app = create_app(replace(settings, state_dir=Path(state), daily_call_limit=min(settings.daily_call_limit, 3)))
        with TestClient(app, base_url="https://localhost") as client:

            def settle(reply) -> dict:
                url = f"/api/v1/runs/{reply.raise_for_status().json()['run_id']}"
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    result = client.get(url).raise_for_status().json()
                    if result["state"] not in {"accepted", "interpreting", "computing"}:
                        return result
                    time.sleep(0.05)
                raise TimeoutError("The investigation did not finish in 30 seconds.")

            first = settle(client.post("/api/v1/runs", json={
                "dataset_id": "airlines", "claim": CLAIM, "mode": "live", "client_request_id": str(uuid.uuid4())}))
            runs.append(summary(first))
            url = f"/api/v1/runs/{first['run_id']}"
            revision = {"expected_revision": first["revision"]}
            if first["state"] == "complete" and first["provider"]["status"] == "live":
                child = settle(client.post(f"{url}/challenge", json={
                    **revision, "objection": OBJECTION, "client_request_id": str(uuid.uuid4())}))
                runs.append(summary(child))
                if child["state"] == "complete" and child["provider"]["status"] == "live":
                    repairs = client.post(f"{url}/repairs", json=revision).raise_for_status().json()
                    fix = repairs["selection"]
                    if repairs["suggested_id"]:
                        # Recompute the suggested clauses and check the exported evidence without inference.
                        check = client.post(f"{url}/recheck", json={
                            **revision, "candidate_id": repairs["suggested_id"]}).raise_for_status().json()
                        replay = client.post(f"{url}/replay").raise_for_status().json()
                        proof = {"checked": check["checked"], "clauses": len(check["clauses"]),
                                 "sourced": bool(check["sourced_text"]), "facts_checked": replay["facts_checked"],
                                 "matched": replay["matched"], "independent": replay["independent"]["matched"]}
    print(json.dumps({"runs": runs, "correction": fix, "proof": proof}, indent=2))
    passed = (
        len(runs) == 2 and runs[0]["scope"] == "overall" and runs[0]["claim_status"] == "supported"
        and runs[1]["scope"] == "exists_shared" and runs[1]["possibility"] == "impossible"
        and fix is not None and fix["source"] == "nexus" and fix["status"] == "validated"
        and proof is not None and all(proof.values())
    )
    print("PASS: three live stages, checked wording and independent replay." if passed else "FAIL: incomplete live workflow or incorrect result.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
