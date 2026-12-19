"""Short-lived state in SQLite. Claims, pasted text and secrets are never written here."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ACTIVE = ("accepted", "interpreting", "computing")
OPEN = (*ACTIVE, "awaiting_choice")
DONE = ("complete", "partial")
TERMINAL = (*DONE, "cancelled", "failed")
TOMBSTONE_SECONDS = 7 * 86400

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
  id TEXT PRIMARY KEY, session_hash TEXT NOT NULL, csv_bytes BLOB NOT NULL, manifest_json TEXT NOT NULL,
  line_map_json TEXT NOT NULL, digest TEXT NOT NULL, active INTEGER NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, session_hash TEXT NOT NULL, request_id TEXT NOT NULL, parent_id TEXT, root_id TEXT NOT NULL,
  revision INTEGER NOT NULL, snapshot_id TEXT REFERENCES snapshots(id) ON DELETE CASCADE, dataset_id TEXT NOT NULL,
  dataset_version TEXT NOT NULL, mode TEXT NOT NULL, plan_json TEXT, choices_json TEXT, provider_json TEXT NOT NULL,
  state TEXT NOT NULL, reason TEXT, superseded_by TEXT, created_at REAL NOT NULL, expires_at REAL NOT NULL,
  UNIQUE (session_hash, request_id));
CREATE TABLE IF NOT EXISTS repairs (
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, revision INTEGER NOT NULL, id TEXT NOT NULL,
  clause_json TEXT NOT NULL, status TEXT NOT NULL, PRIMARY KEY (run_id, revision, id));
CREATE TABLE IF NOT EXISTS events (
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, seq INTEGER NOT NULL, type TEXT NOT NULL,
  payload_json TEXT NOT NULL, PRIMARY KEY (run_id, seq));
CREATE TABLE IF NOT EXISTS scenarios (
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, id TEXT NOT NULL, spec_json TEXT NOT NULL,
  facts_json TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY (run_id, id));
CREATE TABLE IF NOT EXISTS traces (
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, seq INTEGER NOT NULL, stage TEXT NOT NULL, attempt INTEGER NOT NULL,
  duration_ms INTEGER NOT NULL, requested TEXT, returned TEXT, status TEXT NOT NULL, usage_json TEXT, detail_json TEXT NOT NULL,
  PRIMARY KEY (run_id, seq));
CREATE TABLE IF NOT EXISTS tombstones (id TEXT PRIMARY KEY, session_hash TEXT NOT NULL, expired_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS runs_by_session ON runs (session_hash, state);
"""


def dumps(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


class Store:
    def __init__(self, path: Path | str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute("PRAGMA secure_delete = ON")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def _rows(self, sql: str, *args: Any) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    def _row(self, sql: str, *args: Any) -> dict | None:
        rows = self._rows(sql, *args)
        return rows[0] if rows else None

    # -- snapshots ----------------------------------------------------------------------------

    def add_snapshot(self, row: dict) -> None:
        """The new version becomes the only active one. Old versions survive only while a run pins them."""
        with self._write() as db:
            db.execute("UPDATE snapshots SET active = 0 WHERE session_hash = ?", (row["session_hash"],))
            db.execute("DELETE FROM snapshots WHERE session_hash = ? AND id NOT IN (SELECT snapshot_id FROM runs WHERE snapshot_id IS NOT NULL)",
                       (row["session_hash"],))
            db.execute(
                "INSERT INTO snapshots VALUES (:id, :session_hash, :csv_bytes, :manifest_json, :line_map_json, :digest, 1, :created_at, :expires_at)", row)

    def snapshot(self, snapshot_id: str) -> dict | None:
        return self._row("SELECT * FROM snapshots WHERE id = ?", snapshot_id)

    def snapshot_runs(self, snapshot_id: str) -> list[str]:
        return [r["id"] for r in self._rows("SELECT id FROM runs WHERE snapshot_id = ?", snapshot_id)]

    def delete_snapshot(self, snapshot_id: str) -> None:
        with self._write() as db:
            db.execute("DELETE FROM snapshots WHERE id = ?", (snapshot_id,))

    # -- runs ---------------------------------------------------------------------------------

    def add_run(self, row: dict) -> None:
        with self._write() as db:
            db.execute(
                "INSERT INTO runs VALUES (:id, :session_hash, :request_id, :parent_id, :root_id, :revision, :snapshot_id, :dataset_id, "
                ":dataset_version, :mode, NULL, NULL, :provider_json, :state, NULL, NULL, :created_at, :expires_at)", row)

    def run(self, run_id: str) -> dict | None:
        return self._row("SELECT * FROM runs WHERE id = ?", run_id)

    def run_by_request(self, session_hash: str, request_id: str) -> dict | None:
        return self._row("SELECT * FROM runs WHERE session_hash = ? AND request_id = ?", session_hash, request_id)

    def active_run(self, session_hash: str) -> str | None:
        marks = ",".join("?" * len(ACTIVE))
        row = self._row(f"SELECT id FROM runs WHERE session_hash = ? AND state IN ({marks}) LIMIT 1", session_hash, *ACTIVE)
        return row["id"] if row else None

    def update_run(self, run_id: str, **fields: Any) -> None:
        allowed = {"plan_json", "choices_json", "provider_json"}
        if not fields or set(fields) - allowed:
            raise ValueError("unexpected run field")
        with self._write() as db:
            db.execute(f"UPDATE runs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), run_id))

    def move(self, run_id: str, to: str, *, allowed: tuple[str, ...], reason: str | None = None) -> bool:
        """Change state only from an allowed one, so a cancelled run can never be revived."""
        marks = ",".join("?" * len(allowed))
        with self._write() as db:
            changed = db.execute(f"UPDATE runs SET state = ?, reason = ? WHERE id = ? AND state IN ({marks})", (to, reason, run_id, *allowed))
            return changed.rowcount == 1

    def supersede(self, run_id: str, by: str) -> None:
        with self._write() as db:
            db.execute("UPDATE runs SET superseded_by = ? WHERE id = ?", (by, run_id))
            db.execute("UPDATE repairs SET status = 'stale' WHERE run_id = ?", (run_id,))

    def unfinished(self) -> list[str]:
        marks = ",".join("?" * len(OPEN))
        return [r["id"] for r in self._rows(f"SELECT id FROM runs WHERE state IN ({marks})", *OPEN)]

    # -- events, traces, scenarios, repairs -----------------------------------------------------

    def add_event(self, run_id: str, kind: str, payload: dict) -> dict:
        with self._write() as db:
            seq = db.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM events WHERE run_id = ?", (run_id,)).fetchone()[0]
            db.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (run_id, seq, kind, dumps(payload)))
        return {"seq": seq, "run_id": run_id, "event": kind, "payload": payload}

    def events(self, run_id: str, after: int = 0) -> list[dict]:
        rows = self._rows("SELECT * FROM events WHERE run_id = ? AND seq > ? ORDER BY seq", run_id, after)
        return [{"seq": r["seq"], "run_id": run_id, "event": r["type"], "payload": json.loads(r["payload_json"])} for r in rows]

    def last_seq(self, run_id: str) -> int:
        return self._rows("SELECT COALESCE(MAX(seq), 0) AS n FROM events WHERE run_id = ?", run_id)[0]["n"]

    def add_trace(self, run_id: str, t: dict) -> None:
        with self._write() as db:
            db.execute("INSERT INTO traces SELECT ?, COALESCE(MAX(seq), 0) + 1, ?, ?, ?, ?, ?, ?, ?, ? FROM traces WHERE run_id = ?", (
                run_id, t["stage"], t["attempt"], t["duration_ms"], t["requested"], t["returned"], t["status"],
                dumps(t["usage"]) if t["usage"] else None, dumps(t["detail"]), run_id))

    def traces(self, run_id: str) -> list[dict]:
        rows = self._rows("SELECT * FROM traces WHERE run_id = ? ORDER BY seq", run_id)
        return [{**{k: r[k] for k in ("stage", "attempt", "duration_ms", "requested", "returned", "status")},
                 "usage": json.loads(r["usage_json"]) if r["usage_json"] else None, "detail": json.loads(r["detail_json"])} for r in rows]

    def save_scenario(self, run_id: str, scenario_id: str, spec: dict, facts: list, digest: str) -> None:
        with self._write() as db:
            db.execute("INSERT OR REPLACE INTO scenarios VALUES (?, ?, ?, ?, ?)", (run_id, scenario_id, dumps(spec), dumps(facts), digest))

    def scenario(self, run_id: str, scenario_id: str) -> dict | None:
        return self._row("SELECT * FROM scenarios WHERE run_id = ? AND id = ?", run_id, scenario_id)

    def save_repairs(self, run_id: str, revision: int, candidates: list[dict]) -> None:
        with self._write() as db:
            for c in candidates:
                db.execute("INSERT OR IGNORE INTO repairs VALUES (?, ?, ?, ?, 'proposed')", (run_id, revision, c["id"], dumps(c["clauses"])))

    def repair(self, run_id: str, revision: int, candidate_id: str) -> dict | None:
        return self._row("SELECT * FROM repairs WHERE run_id = ? AND revision = ? AND id = ?", run_id, revision, candidate_id)

    def set_repair(self, run_id: str, revision: int, candidate_id: str, status: str) -> None:
        """At most one sentence per run is the checked one."""
        with self._write() as db:
            db.execute("UPDATE repairs SET status = 'proposed' WHERE run_id = ? AND status = 'checked'", (run_id,))
            db.execute("UPDATE repairs SET status = ? WHERE run_id = ? AND revision = ? AND id = ?", (status, run_id, revision, candidate_id))

    def checked_repair(self, run_id: str, revision: int) -> dict | None:
        return self._row("SELECT * FROM repairs WHERE run_id = ? AND revision = ? AND status = 'checked'", run_id, revision)

    # -- budget and expiry ----------------------------------------------------------------------

    def take_call(self, limit: int) -> bool:
        """Count one provider call against today's budget. False when it is spent."""
        day = time.strftime("%Y-%m-%d", time.gmtime())
        with self._write() as db:
            db.execute("INSERT OR IGNORE INTO budget VALUES (?, 0)", (day,))
            return db.execute("UPDATE budget SET calls = calls + 1 WHERE day = ? AND calls < ?", (day, limit)).rowcount == 1

    def expired_for(self, record_id: str, session_hash: str) -> bool:
        return self._row("SELECT 1 FROM tombstones WHERE id = ? AND session_hash = ?", record_id, session_hash) is not None

    def purge(self, now: float | None = None) -> list[str]:
        """Delete expired runs and snapshots with everything that depends on them."""
        now = time.time() if now is None else now
        with self._write() as db:
            gone = [r[0] for t in ("runs", "snapshots") for r in db.execute(f"SELECT id FROM {t} WHERE expires_at <= ?", (now,))]
            for table in ("runs", "snapshots"):
                db.execute(f"INSERT OR IGNORE INTO tombstones SELECT id, session_hash, ? FROM {table} WHERE expires_at <= ?", (now, now))
                db.execute(f"DELETE FROM {table} WHERE expires_at <= ?", (now,))
            db.execute("DELETE FROM tombstones WHERE expired_at <= ?", (now - TOMBSTONE_SECONDS,))
        return gone
