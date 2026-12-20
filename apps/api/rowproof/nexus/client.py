"""Fireworks Nexus Auto over HTTP: one call per action, one shared retry, hard time and spend limits."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

import httpx

from ..config import Settings
from ..storage import Store
from .telemetry import MODEL, record
from .validation import Rejected, parse_json

log = logging.getLogger(__name__)
T = TypeVar("T")

# Some routed models think before they answer, and that counts. A cut-off reply is paid for and thrown away.
MAX_TOKENS = {"interpret": 1500, "challenge": 1500, "repair": 1500, "mapping": 1500}
SEQUENCE_ACTIONS = 3
SEQUENCE_SECONDS = 20.0
MAX_REPLY_BYTES = 256 * 1024


class Degraded(Exception):
    """Live help is unavailable for this action. Deterministic work continues."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _Failed(Exception):
    def __init__(self, status: str, *, retry: bool, wait: float = 0.0) -> None:
        super().__init__(status)
        self.status, self.retry, self.wait = status, retry, wait


@dataclass
class Allowance:
    """Shared by an investigation and its follow-ups: one retry and 20 seconds per three actions."""

    actions: int = 0
    retries: int = 1
    seconds: float = SEQUENCE_SECONDS
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def begin(self) -> None:
        if self.actions >= SEQUENCE_ACTIONS:
            self.actions, self.retries, self.seconds = 0, 1, SEQUENCE_SECONDS
        self.actions += 1


class NexusClient:
    def __init__(self, settings: Settings, store: Store, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._settings, self._store = settings, store
        self._gate = asyncio.Semaphore(settings.concurrent_calls)
        self._http = httpx.AsyncClient(transport=transport, timeout=settings.call_timeout, follow_redirects=False)

    @property
    def available(self) -> bool:
        return self._settings.live_available

    def unavailable_reason(self) -> str:
        return "live_disabled" if not self._settings.live_enabled else "missing_key"

    async def close(self) -> None:
        await self._http.aclose()

    async def ask(self, stage: str, system: str, payload: dict, check: Callable[[dict], T], allowance: Allowance,
                  trace: Callable[[dict], None]) -> T:
        """Return the validated reply, or raise Degraded. Every real attempt is traced."""
        if not self.available:
            raise Degraded(self.unavailable_reason())
        async with allowance.lock:
            allowance.begin()
            messages = [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]
            attempt = 0
            while True:
                attempt += 1
                if allowance.seconds <= 0.5:
                    raise Degraded("time_budget_spent")
                wait = 0.0
                try:
                    return await self._attempt(stage, attempt, messages, check, allowance, trace)
                except Rejected as exc:
                    reason = "reply_rejected"
                    messages = [*messages[:2], {"role": "user", "content": json.dumps({
                        "previous_reply_rejected": exc.reasons[:3], "instruction": "Answer again with one corrected JSON object."})}]
                except _Failed as exc:
                    reason, wait = exc.status, exc.wait
                    if not exc.retry:
                        raise Degraded(reason) from exc
                if allowance.retries < 1 or wait >= allowance.seconds:
                    raise Degraded(reason)
                allowance.retries -= 1
                allowance.seconds -= wait
                await asyncio.sleep(wait)

    async def _attempt(self, stage: str, attempt: int, messages: list[dict], check: Callable[[dict], T], allowance: Allowance,
                       trace: Callable[[dict], None]) -> T:
        async with self._gate:
            if not self._store.take_call(self._settings.daily_call_limit):
                raise _Failed("daily_budget_spent", retry=False)
            started = time.monotonic()
            body: dict = {}
            status, reasons, reason_code = "failed", [], None
            try:
                body = await self._send(messages, MAX_TOKENS[stage], min(self._settings.call_timeout, allowance.seconds))
                result = check(parse_json(_content(body)))
                status = "validated"
                return result
            except Rejected as exc:
                status, reasons, reason_code = "rejected", ["reply did not pass validation"], exc.code
                if _cut_off(body):
                    reasons, reason_code = ["reply was cut off at the token limit"], "cut_off"
                    exc.reasons.insert(0, "the reply was cut off, so answer with the JSON object only")
                log.info("nexus %s reply rejected: %s (%d reason(s))", stage, reason_code, len(exc.reasons))
                raise
            except _Failed as exc:
                status = exc.status
                raise
            finally:
                spent = time.monotonic() - started
                allowance.seconds -= spent
                trace(record(stage, attempt, round(spent * 1000), status, returned=body.get("model"), raw_usage=body.get("usage"),
                            reasons=reasons, reason_code=reason_code))

    async def _send(self, messages: list[dict], max_tokens: int, timeout: float) -> dict:
        request = {"model": MODEL, "messages": messages, "max_tokens": max_tokens, "temperature": 0}
        try:
            async with asyncio.timeout(timeout):
                response = await self._http.post(f"{self._settings.base_url}/chat/completions", json=request,
                                                 headers={"Authorization": f"Bearer {self._settings.api_key}"})
        except TimeoutError as exc:
            raise _Failed("timeout", retry=True) from exc
        except httpx.HTTPError as exc:
            raise _Failed("timeout" if isinstance(exc, httpx.TimeoutException) else "unreachable", retry=True) from exc
        if response.status_code == 401:
            raise _Failed("credentials_rejected", retry=False)
        if response.status_code == 403:
            # A valid Platform key may lack Nexus Auto access. Never echo the provider body.
            raise _Failed("provider_access_denied", retry=False)
        if response.status_code == 429:
            raise _Failed("provider_rate_limited", retry=True, wait=_retry_after(response))
        if response.status_code >= 500:
            raise _Failed("provider_error", retry=True, wait=_retry_after(response, default=0.5))
        if response.status_code != 200:
            raise _Failed("provider_refused_request", retry=False)
        if len(response.content) > MAX_REPLY_BYTES:
            raise Rejected("reply_too_long", ["the reply was too long"])
        try:
            body = response.json()
        except ValueError as exc:
            raise _Failed("provider_error", retry=True) from exc
        return body if isinstance(body, dict) else {}


def _retry_after(response: httpx.Response, default: float = 1.0) -> float:
    try:
        return max(0.0, float(response.headers.get("retry-after", default)))
    except ValueError:
        return default


def _cut_off(body: dict) -> bool:
    try:
        return body["choices"][0]["finish_reason"] == "length"
    except (KeyError, IndexError, TypeError):
        return False


def _content(body: dict) -> str:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise Rejected("no_message", ["the reply had no message"]) from exc
    if not isinstance(content, str):
        raise Rejected("no_text", ["the reply had no text"])
    return content
