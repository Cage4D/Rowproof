from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def _flag(name: str, default: bool) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return default if not value else value in ("1", "true", "yes", "on")


def _int(name: str, default: int, low: int, high: int) -> int:
    raw = os.environ.get(name, "").strip()
    value = int(raw) if raw else default
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


@dataclass(frozen=True)
class Settings:
    api_key: str = field(default="", repr=False)
    live_enabled: bool = True
    base_url: str = "https://api.fireworks.ai/inference/v1"
    daily_call_limit: int = 500
    allowed_origins: tuple[str, ...] = ()
    run_ttl_hours: int = 24
    data_dir: Path = REPO / "data"
    state_dir: Path = Path(tempfile.gettempdir()) / "rowproof"
    web_dir: Path = REPO / "apps" / "web" / "dist"
    cookie_secure: bool = True
    live_runs_per_minute: int = 5
    live_runs_per_minute_ip: int = 30
    requests_per_minute_ip: int = 300
    concurrent_calls: int = 4
    call_timeout: float = 8.0
    heartbeat_seconds: float = 10.0

    @property
    def live_available(self) -> bool:
        return self.live_enabled and bool(self.api_key)

    @classmethod
    def from_env(cls) -> Settings:
        base = cls()
        return cls(
            api_key=os.environ.get("FIREWORKS_API_KEY", "").strip(),
            live_enabled=_flag("LIVE_ENABLED", True),
            base_url=os.environ.get("FIREWORKS_BASE_URL", "").strip().rstrip("/") or base.base_url,
            daily_call_limit=_int("DAILY_CALL_LIMIT", base.daily_call_limit, 0, 1_000_000),
            allowed_origins=tuple(o.strip().rstrip("/") for o in os.environ.get("ALLOWED_ORIGIN", "").split(",") if o.strip()),
            run_ttl_hours=_int("RUN_TTL_HOURS", base.run_ttl_hours, 1, 24),
            data_dir=Path(os.environ.get("DATA_DIR", "").strip() or base.data_dir),
            state_dir=Path(os.environ.get("STATE_DIR", "").strip() or base.state_dir),
            web_dir=Path(os.environ.get("WEB_DIR", "").strip() or base.web_dir),
            cookie_secure=_flag("COOKIE_SECURE", True),
        )
