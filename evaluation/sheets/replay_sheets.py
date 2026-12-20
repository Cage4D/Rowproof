"""Feed the recorded final replies back through the product without contacting Nexus."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from rowproof.config import Settings

if __package__:
    from .collect_sheets import collect, fingerprint
    from .score_sheets import HERE, read, require, verify
else:
    from collect_sheets import collect, fingerprint
    from score_sheets import HERE, read, require, verify


def replay(raw):
    verify(raw)
    require(raw["mode"] == "live", "Need a live ledger to replay")
    replies = [r["wire"] for r in raw["records"] if r["wire"]["sent"]]
    used = 0

    def playback(_request):
        nonlocal used
        wire = replies[used]
        used += 1
        if wire["status"] == "timeout":
            raise httpx.ReadTimeout("Recorded timeout")
        if wire.get("http") != 200:
            if "http" not in wire:
                raise httpx.ConnectError("Recorded connection failure")
            return httpx.Response(wire["http"])
        return httpx.Response(200, json={
            "model": wire.get("returned"), "usage": wire.get("usage"),
            "choices": [{"message": {"content": wire.get("content")}, "finish_reason": wire.get("finish")}],
        })

    tasks = read(HERE / "tasks.json")
    require(fingerprint() == read(HERE / "manifest.json")["files"], "Replay needs the recorded backend revision")
    with TemporaryDirectory() as tmp:
        local = collect(tasks, Settings(api_key="in-memory-only"), Path(tmp) / "mock.json", 72, playback)
    require(used == len(replies) and not local["budget"]["blocked"], "Different inference path")
    for a, b in zip(raw["records"], local["records"], strict=True):
        for field in ("id", "arm", "status", "answer", "choice"):
            require(a.get(field) == b.get(field), f"{a['id']}/{a['arm']} changed {field}")
    return {"replayed": len(local["records"]), "recorded_replies": used, "live_calls": 0}


if __name__ == "__main__":
    print(json.dumps(replay(read(HERE / "observations.json")), indent=2))
