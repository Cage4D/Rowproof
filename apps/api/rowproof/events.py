"""Persist first, then wake whoever is streaming."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from .storage import TERMINAL, Store


class EventBroker:
    def __init__(self, store: Store, heartbeat: float) -> None:
        self._store, self._heartbeat = store, heartbeat
        self._waiting: dict[str, set[asyncio.Event]] = {}
        self._closing = False

    def emit(self, run_id: str, kind: str, payload: dict) -> None:
        self._store.add_event(run_id, kind, payload)
        self.wake(run_id)

    def wake(self, run_id: str) -> None:
        for event in self._waiting.get(run_id, ()):
            event.set()

    def close(self) -> None:
        self._closing = True
        for run_id in list(self._waiting):
            self.wake(run_id)

    async def stream(self, run_id: str, after: int) -> AsyncIterator[str]:
        """SSE frames after a sequence number. Ends once a finished run has nothing left to send."""
        signal = asyncio.Event()
        self._waiting.setdefault(run_id, set()).add(signal)
        try:
            yield "retry: 2000\n\n"
            while not self._closing:
                signal.clear()
                run = self._store.run(run_id)  # read before events, so a final event is never missed
                for event in self._store.events(run_id, after):
                    after = event["seq"]
                    yield f"id: {after}\nevent: {event['event']}\ndata: {json.dumps(event, ensure_ascii=False, separators=(',', ':'))}\n\n"
                if run is None or run["state"] in TERMINAL:
                    if run is None or not self._store.events(run_id, after):
                        return
                    continue
                try:
                    await asyncio.wait_for(signal.wait(), self._heartbeat)
                except TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            waiting = self._waiting.get(run_id, set())
            waiting.discard(signal)
            if not waiting:
                self._waiting.pop(run_id, None)
