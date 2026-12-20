"""Retest the current application against known requests with inference off."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capture import HERE, ROOT, capture
from rowproof.config import Settings
from score import cases, digest, load, rescore

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    cases()  # validates the frozen inputs and scorer
    report = capture(Settings(live_enabled=False), load(HERE / "requests.json"), args.out)
    report["regression"] = True
    report["application_sha256"] = {k: digest(ROOT / k) for k in load(HERE / "manifest.json")["sha256"] if k.startswith("apps/")}
    args.out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(rescore(report)["fixed_all"], indent=2))
