"""Sanitized records of real provider calls. Cached, structured and replayed work never appears here."""

from __future__ import annotations

MODEL = "auto"


def served_model(requested: str, returned: object) -> tuple[str | None, str | None]:
    """(concrete model or None, anomaly). An echoed route name does not tell us what served the call."""
    if not isinstance(returned, str) or not returned.strip():
        return None, "missing"
    name = returned.strip()[:120]
    return (None, "echoed") if name.lower() == requested.lower() else (name, None)


def usage(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    kept = {k: raw[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens") if type(raw.get(k)) is int}
    return kept or None


def record(stage: str, attempt: int, duration_ms: int, status: str, *, returned: object = None, raw_usage: object = None,
           reasons: list[str] | None = None, reason_code: str | None = None) -> dict:
    model, anomaly = served_model(MODEL, returned)
    return {
        "stage": stage, "attempt": attempt, "duration_ms": duration_ms, "requested": MODEL, "returned": model, "status": status,
        "usage": usage(raw_usage),
        "detail": {"label": f"Auto \u00b7 {model or 'model undisclosed'}", "model_anomaly": anomaly, "reasons": reasons or [],
                   "reason_code": reason_code},
    }
