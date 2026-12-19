"""A client for the real app, with a labelled stub in place of the provider."""

import json
import time
import uuid
from contextlib import contextmanager
from dataclasses import replace

import httpx
from helpers import DATA
from rowproof.config import Settings
from rowproof.main import create_app
from starlette.testclient import TestClient

BASE = "https://testserver"
STUB_MODEL = "stub-model-for-tests"
META = {"event_label": "on-time services", "total_label": "services", "stratum_label": "time period",
        "source_note": "Synthetic timetable, sample week", "period": "Sample week", "higher_is_better": True}
TABLE = "group,stratum,events,total\nNorth,Peak,6,10\nNorth,Offpeak,81,90\nSouth,Peak,63,90\nSouth,Offpeak,10,10\n"
HEADLINE = "America West had a lower delay rate than Alaska overall."
MIX = "Could America West still win if both airlines had the same mix of airports?"


class Stub:
    """Scripted provider replies. Records every request so tests can audit what was sent."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        reply = self.replies.pop(0) if self.replies else httpx.Response(500)
        if callable(reply):
            reply = reply(self.requests[-1])
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, httpx.Response) else say(reply)

    @property
    def payloads(self):
        return [json.loads(r["messages"][1]["content"]) for r in self.requests]


def say(content, model=STUB_MODEL, usage=None, finish="stop"):
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"model": model, "choices": [{"message": {"content": text}, "finish_reason": finish}],
                                     "usage": usage or {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})


def settings(tmp_path, **changes):
    base = Settings(data_dir=DATA, state_dir=tmp_path / "state", web_dir=tmp_path / "web", live_runs_per_minute=1000,
                    live_runs_per_minute_ip=1000, requests_per_minute_ip=10_000, heartbeat_seconds=0.2)
    return replace(base, **changes)


@contextmanager
def serve(tmp_path, stub=None, **changes):
    if stub is not None:
        changes.setdefault("api_key", "test-key-not-real")
    app = create_app(settings(tmp_path, **changes), transport=httpx.MockTransport(stub) if stub is not None else None)
    with TestClient(app, base_url=BASE, raise_server_exceptions=False) as client:
        yield Api(client)


class Api:
    def __init__(self, client):
        self.client = client
        self.coordinator = client.app.state.coordinator

    def other_session(self):
        return Api(TestClient(self.client.app, base_url=BASE, raise_server_exceptions=False))

    def get(self, path, **kw):
        return self.client.get(f"/api/v1{path}", **kw)

    def post(self, path, body=None, **kw):
        return self.client.post(f"/api/v1{path}", json=body, **kw)

    def start(self, **body):
        body = {"client_request_id": str(uuid.uuid4()), **body}
        if "snapshot_id" not in body:
            body.setdefault("dataset_id", "airlines")
        reply = self.post("/runs", body)
        assert reply.status_code == 202, reply.text
        return reply.json()["run_id"]

    def settle(self, run_id, *, states=("complete", "partial", "cancelled", "failed", "awaiting_choice")):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            reply = self.get(f"/runs/{run_id}")
            assert reply.status_code == 200, reply.text
            if reply.json()["state"] in states:
                return reply.json()
            time.sleep(0.01)
        raise AssertionError(f"run never settled: {reply.json()['state']}")

    def run(self, **body):
        return self.settle(self.start(**body))

    def challenge(self, run, **body):
        body = {"expected_revision": run["revision"], "client_request_id": str(uuid.uuid4()), **body}
        reply = self.post(f"/runs/{run['run_id']}/challenge", body)
        assert reply.status_code == 202, reply.text
        return self.settle(reply.json()["run_id"])

    def events(self, run_id, **kw):
        text = self.get(f"/runs/{run_id}/events", **kw).text
        return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]

    def snapshot(self, table=TABLE, **meta):
        reply = self.post("/snapshots", {"table": table, "metadata": {**META, **meta}})
        assert reply.status_code == 201, reply.text
        return reply.json()


def code(reply):
    return reply.status_code, reply.json()["error"]["code"]
