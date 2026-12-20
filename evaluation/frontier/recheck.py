"""Run current rules with and without recorded proposals. An offline regression, never live evidence."""

import argparse
import json
import subprocess
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from frontier_core import HERE, ROOT, digest, grade, inputs, mapping_case, require
from frontier_runtime import Allowance, Budget, Meter, mapping_action, observe
from report import build, read
from rowproof.config import Settings
from rowproof.main import create_app
from starlette.testclient import TestClient


def exercise(folder):
    build(folder)  # validate the source ledger before using any recorded text
    cases, keys = inputs(folder)
    captured = {r["id"]: r["wire"] for r in read(folder / "live.json")["records"] if r["arm"] == "auto"}
    require(len(captured) == len(cases), "Missing recorded replies")
    report = {"mode": "offline regression with archived model output", "provider_calls": 0,
              "input_sha256": digest(folder / "live.json"), "cases": {}}

    def archived(request):
        wire = captured[current]
        require(wire["status"] == "response", "Archived response unavailable")
        return httpx.Response(200, json={"model": wire["returned"], "choices": [
            {"message": {"content": wire["content"]}, "finish_reason": wire["finish"]}]})

    for arm in ("fixed", "archived"):
        assisted = arm == "archived"
        meter = Meter(Budget(len(cases)), httpx.MockTransport(archived))
        with TemporaryDirectory() as tmp, patch("rowproof.runs.Allowance", partial(Allowance, retries=0)):
            config = Settings(api_key="offline", live_enabled=assisted, state_dir=Path(tmp),
                              requests_per_minute_ip=10000, live_runs_per_minute_ip=1000)
            with TestClient(create_app(config, transport=meter), base_url="https://localhost") as client:
                for case in cases:
                    current = case["id"]
                    meter.begin()
                    action = mapping_action if mapping_case(case) else observe
                    row = action(client, case, meter if assisted else None)
                    score = grade(case, keys[current], row)
                    require(not meter.budget.blocked, "Unexpected retry")
                    require(assisted or not meter.wire["sent"], "Rules requested a response")
                    # A simulated response is neither a provider trace nor a timing observation.
                    outcome = {k: v for k, v in row.items() if k not in ("provider", "trace", "first_ms", "selection_ms")}
                    outcome.update(used_recording=meter.wire["sent"], grade=score)
                    report["cases"].setdefault(current, {})[arm] = outcome
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    require(not subprocess.check_output(["git", "status", "--porcelain", "apps/api", "data"], cwd=ROOT), "Commit product changes first")
    args.out.mkdir(parents=True, exist_ok=False)
    for name, folder in (("first", HERE), ("reserve", HERE / "reserve")):
        result = exercise(folder)
        result["revision"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        with (args.out / f"{name}.json").open("x") as stream:
            json.dump(result, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        for label in ("fixed", "archived"):
            grades = {k: v[label]["grade"] for k, v in result["cases"].items()}
            print(name, label, "first", sum(v["first"] for v in grades.values()), "after choice",
                  sum(v["completion"] for v in grades.values()), "misses", [k for k, v in grades.items() if not v["completion"]])
