"""Execute a proposed mapping locally. No question, answer key or interpretation call is needed."""

from __future__ import annotations

import re
import time
import uuid

_API = "/api/v1"
_METADATA = {
    "event_label": "events",
    "stratum_label": "category",
    "total_label": "records",
    "source_note": "Unverified synthetic comparison",
    "period": "Sample period",
}
_PATTERN = {"same_direction": "stable", "mixed": "mixed", "complete_reversal": "reversal"}


class _Failure(Exception):
    """Only non-sensitive codes are allowed into the ledger."""


def _body(response) -> dict:
    if response.is_success:
        return response.json()
    try:
        code = response.json()["error"]["code"]
    except (KeyError, TypeError, ValueError):
        code = None
    if not isinstance(code, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,60}", code):
        code = f"http_{response.status_code}"
    raise _Failure(code)


def _run(client, snapshot):
    data = snapshot["dataset"]
    group_a, group_b = (c["value"] for c in data["group"]["categories"])
    plan = {
        "dataset_id": data["id"],
        "dimension": data["group"]["column"],
        "group_a": group_a,
        "group_b": group_b,
        "metric": "event_rate",
        "operator": "compare",
        "scope": "overall",
        "stratify_by": data["stratum"]["column"],
    }
    payload = {
        "snapshot_id": snapshot["snapshot_id"],
        "mode": "structured",
        "interpret_with_nexus": False,
        "client_request_id": str(uuid.uuid4()),
        "plan": plan,
    }
    run_id = _body(client.post(f"{_API}/runs", json=payload))["run_id"]
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        run = _body(client.get(f"{_API}/runs/{run_id}"))
        if run["state"] in {"accepted", "computing", "interpreting"}:
            time.sleep(0.005)
            continue
        if run["state"] != "complete":
            raise _Failure("incomplete_run")
        if (
            run["snapshot_id"] != snapshot["snapshot_id"]
            or run["data_sha256"] != data["data_sha256"]
            or run["mode"] != "structured"
            or run["trace"]
            or any(run["plan"].get(k) != v for k, v in plan.items())
        ):
            raise _Failure("unexpected_run")
        return run["result"]
    raise _Failure("run_timeout")


def _warning(result):
    checks = {c["check_id"]: c for c in result["checks"]}
    if any(checks[k]["status"] != "completed" for k in ("baseline", "by_stratum")):
        raise _Failure("incomplete_check")
    directions = {result["view"]["direction"], *(s["direction"] for s in result["comparison"]["strata"])}
    if result["view"]["kind"] != "observed" or not directions <= {"lower", "higher", "tied"}:
        raise _Failure("missing_direction")
    # A tied pool or any tied subgroup takes precedence in the sheet protocol.
    if "tied" in directions:
        return "tie"
    return _PATTERN[checks["by_stratum"]["outcome"]]


def _rate(result, side, line_map):
    group = result["comparison"][side]
    hits, eligible = (result["facts"][group[role]["fact_id"]] for role in ("events", "eligible"))
    if any(f["unit"] != "count" or f["denominator"] != "1" or f["subject"] != side for f in (hits, eligible)):
        raise _Failure("invalid_count_fact")
    ids = hits["row_ids"]
    if not ids or sorted(ids) != sorted(eligible["row_ids"]):
        raise _Failure("source_mismatch")
    return {
        "group": group["group"],
        "events": int(hits["numerator"]),
        "total": int(eligible["numerator"]),
        "lines": sorted(line_map[row_id] for row_id in ids),
    }


def check(client, import_id, mapping) -> dict:
    """Confirm the first proposal in the same session, then read the API's exact facts and source links."""
    try:
        body = {"header_row": 1, "columns": mapping, "metadata": _METADATA, "confirmed": True}
        snapshot = _body(client.post(f"{_API}/imports/{import_id}/snapshot", json=body))
        confirmed = {k: c["letter"] for k, c in snapshot["imported"]["columns"].items()}
        if confirmed != mapping or not snapshot["snapshot_id"]:
            raise _Failure("mapping_mismatch")
        result = _run(client, snapshot)
        rates = [_rate(result, side, snapshot["line_map"]) for side in ("a", "b")]
        return {"action": "answer", "mapping": confirmed, "rates": rates, "warning": _warning(result)}
    except _Failure as exc:
        return {"action": "failed", "reason": str(exc)}
    except Exception as exc:
        # TestClient can also raise directly. Do not leak a table or a response body to the ledger.
        return {"action": "failed", "reason": f"product_{type(exc).__name__}"}
