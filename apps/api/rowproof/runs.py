"""The run coordinator. It owns state changes and keeps model calls apart from calculation."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import secrets
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from . import imports, present, rate_question
from .canonical import digest
from .config import Settings
from .engine import ENGINE_VERSION, corrections
from .engine.checks import Analysis, analyze, computation_digest, resolve_scenario
from .errors import RowproofError, unsupported
from .events import EventBroker
from .export import brief, replay
from .export.bundle import Bundle, build_bundle
from .language import ChallengeReading, Issue, interpret, needs_rewrite, option_label, read, read_challenge
from .limits import SlidingWindow
from .nexus import editor, prompts
from .nexus.client import Allowance, Degraded, NexusClient
from .nexus.validation import Resolution, check_challenge, check_columns, check_interpretation, check_repair
from .registry import (
    Catalog,
    Dataset,
    Manifest,
    apply_change,
    build_dataset,
    plan_diff,
    strata_in_scope,
    validate_plan,
)
from .schemas import OBSERVED, Change, Plan, ScenarioSpec
from .snapshots import SnapshotMetadata, TableError, custom_dataset, dataset_from_rows
from .storage import ACTIVE, DONE, OPEN, TERMINAL, Store, dumps

log = logging.getLogger(__name__)
CACHE_SIZE = 64
IMPORT_SECONDS = 15 * 60
MAX_IMPORTS, MAX_IMPORTS_EACH = 40, 3


@dataclass(frozen=True)
class Session:
    hash: str
    ip: str


@dataclass
class _Live:
    """Text that exists only in memory while a run is being read. Never stored or logged."""

    claim: str | None = None
    reader_comparison: dict | None = None
    bindings: list[dict] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)  # messages may quote the claim
    replayed: dict[str, str] = field(default_factory=dict)  # scenario id to what the last replay found
    evidence_version: int = 0

    def invalidate_replay(self) -> None:
        self.evidence_version += 1
        self.replayed.clear()

    partial: Analysis | None = None  # a result with a failed check belongs to this run alone


@dataclass
class _Import:
    book: imports.Workbook
    session: str
    expires: float


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(18)}"


def _scenario_id(spec: ScenarioSpec) -> str:
    return "scn_" + digest(spec.model_dump(mode="json"))[:20]


def session_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Coordinator:
    def __init__(self, settings: Settings, catalog: Catalog, store: Store, nexus: NexusClient) -> None:
        self.settings, self.catalog, self.store, self.nexus = settings, catalog, store, nexus
        self.broker = EventBroker(store, settings.heartbeat_seconds)
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="engine")
        self._tasks: dict[str, asyncio.Task] = {}
        self._live: dict[str, _Live] = {}
        self._allowances: dict[str, Allowance] = {}
        self._cache: OrderedDict[str, Analysis] = OrderedDict()
        self._custom: dict[str, Dataset] = {}
        self._imports: dict[str, _Import] = {}
        self._live_session = SlidingWindow(settings.live_runs_per_minute)
        self._live_repairs = SlidingWindow(settings.live_runs_per_minute)
        self._live_ip = SlidingWindow(settings.live_runs_per_minute_ip)
        self._any_ip = SlidingWindow(settings.requests_per_minute_ip)

    # -- lifecycle ----------------------------------------------------------------------------

    def recover(self) -> None:
        """After a restart the claim text is gone, so unfinished runs cannot resume."""
        for run_id in self.store.unfinished():
            if self.store.move(run_id, "failed", allowed=OPEN, reason="interrupted"):
                self.store.add_event(run_id, "run.finished", {"state": "failed", "reason": "interrupted"})
        self.purge()

    async def close(self) -> None:
        self.broker.close()
        self._imports.clear()
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._pool.shutdown(wait=True, cancel_futures=True)

    def purge(self) -> None:
        self._drop_old_imports()
        for record_id in self.store.purge():
            self._forget(record_id)

    def _forget(self, record_id: str) -> None:
        task = self._tasks.get(record_id)
        if task:
            task.cancel()
        self._live.pop(record_id, None)
        self._allowances.pop(record_id, None)
        dataset = self._custom.pop(record_id, None)
        if dataset:
            for key in [k for k, a in self._cache.items() if a.dataset.csv_digest == dataset.csv_digest]:
                del self._cache[key]
        self.broker.wake(record_id)

    async def _work(self, call: Callable[..., Any], *args: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(self._pool, partial(call, *args))

    # -- lookups ------------------------------------------------------------------------------

    def owned_run(self, session: Session, run_id: str) -> dict:
        self.purge()
        run = self.store.run(run_id)
        if run is None or run["session_hash"] != session.hash:
            # The same answer for "missing" and "not yours", except for the owner's own expired work.
            if self.store.expired_for(run_id, session.hash):
                raise RowproofError(410, "expired", "This investigation has expired. Start a new one or use your downloaded bundle.")
            raise RowproofError(404, "not_found", "No such investigation.")
        return run

    def _owned_snapshot(self, session: Session, snapshot_id: str) -> dict:
        self.purge()
        row = self.store.snapshot(snapshot_id)
        if row is None or row["session_hash"] != session.hash:
            if self.store.expired_for(snapshot_id, session.hash):
                raise RowproofError(410, "expired", "This table has expired. Paste it again to continue.")
            raise RowproofError(404, "not_found", "No such table.")
        return row

    def dataset_for(self, run: dict) -> Dataset:
        if not run["snapshot_id"]:
            return self._bundled(run["dataset_id"])
        return self._load_custom(run["snapshot_id"])

    def _bundled(self, dataset_id: str) -> Dataset:
        if dataset_id in self.catalog.unavailable:
            raise RowproofError(503, "dataset_unavailable", "That dataset failed its integrity check and cannot be used.")
        dataset = self.catalog.datasets.get(dataset_id)
        if dataset is None:
            raise RowproofError(404, "not_found", "No such dataset.")
        return dataset

    def _load_custom(self, snapshot_id: str) -> Dataset:
        if snapshot_id not in self._custom:
            row = self.store.snapshot(snapshot_id)
            if row is None:
                raise RowproofError(404, "not_found", "No such table.")
            manifest = Manifest.model_validate_json(row["manifest_json"])
            self._custom[snapshot_id] = build_dataset(manifest, row["csv_bytes"], json.loads(row["line_map_json"]))
        return self._custom[snapshot_id]

    def _editable(self, run: dict) -> None:
        """New work needs the current table. Evidence from an older one stays readable."""
        if run["snapshot_id"]:
            row = self.store.snapshot(run["snapshot_id"])
            if row is None or not row["active"]:
                raise RowproofError(409, "snapshot_changed", "The table has changed since this result. Recheck with the new table.")

    @staticmethod
    def _finished(run: dict) -> Plan:
        if run["state"] not in DONE or not run["plan_json"]:
            raise RowproofError(409, "not_ready", "This investigation has no finished result.", retryable=run["state"] in OPEN)
        return Plan.model_validate_json(run["plan_json"])

    @staticmethod
    def _revision(run: dict, expected: int) -> None:
        if run["revision"] != expected:
            raise RowproofError(409, "stale_revision", "This result has changed. Reload it and try again.",
                                details={"current_revision": run["revision"]})

    @staticmethod
    def _current(run: dict) -> None:
        if run["superseded_by"]:
            raise RowproofError(409, "superseded", "The sentence was edited after this result. Use the newer investigation.",
                                details={"superseded_by": run["superseded_by"]})

    # -- snapshots ----------------------------------------------------------------------------

    def create_snapshot(self, session: Session, table: str, metadata: SnapshotMetadata, *, validate_only: bool) -> dict:
        self.throttle(session)
        return self._store_snapshot(session, lambda: custom_dataset(table, metadata), validate_only)

    def _store_snapshot(self, session: Session, make: Callable[[], Dataset], validate_only: bool) -> dict:
        try:
            dataset = make()
        except TableError as exc:
            count = len(exc.problems)
            raise RowproofError(422, "invalid_table", f"The table has {count} problem{'s' if count != 1 else ''} to fix.", details=exc.problems) from exc
        out = self._snapshot_preview(dataset)
        if validate_only:
            return out
        return self._persist_snapshot(session, dataset, out)

    def snapshot_details(self, session: Session, snapshot_id: str) -> dict:
        row = self._owned_snapshot(session, snapshot_id)
        return {**self._snapshot_preview(self._load_custom(snapshot_id)), "snapshot_id": snapshot_id,
                "expires_at": row["expires_at"], "active": bool(row["active"])}

    @staticmethod
    def _snapshot_preview(dataset: Dataset) -> dict:
        return {"snapshot_id": None, "expires_at": None, "dataset": present.dataset_summary(dataset), "line_map": dataset.line_map,
               "imported": dataset.manifest.imported,
               "preview": [{"row_id": r.row_id, "group": r.group, "stratum": r.stratum, **r.counts} for r in dataset.rows],
               "disclosure": "The server receives this table and deletes it within 24 hours, or when you delete it. "
                             "Use public, non-sensitive counts only. Nothing is sent to a model unless you opt in."}

    def _persist_snapshot(self, session: Session, dataset: Dataset, out: dict) -> dict:
        now = time.time()
        row = {"id": new_id("snap"), "session_hash": session.hash, "csv_bytes": dataset.csv_bytes, "manifest_json": dataset.manifest.model_dump_json(),
               "line_map_json": dumps(dataset.line_map), "digest": dataset.csv_digest, "created_at": now,
               "expires_at": now + self.settings.run_ttl_hours * 3600}
        self.store.add_snapshot(row)
        self._custom = {k: v for k, v in self._custom.items() if self.store.snapshot(k)}
        self._custom[row["id"]] = dataset
        return {**out, "snapshot_id": row["id"], "expires_at": row["expires_at"]}

    # -- files --------------------------------------------------------------------------------

    async def open_import(self, session: Session, data: bytes) -> dict:
        """Read a file into memory. Nothing from it is stored until the person confirms four columns."""
        self.throttle(session)
        book = await self._work(imports.read_file, data)
        self._drop_old_imports()
        mine = [k for k, v in self._imports.items() if v.session == session.hash]
        for key in mine[: max(0, len(mine) - MAX_IMPORTS_EACH + 1)]:
            del self._imports[key]
        if len(self._imports) >= MAX_IMPORTS:
            raise RowproofError(429, "busy", "Too many files are open right now. Try again in a few minutes.", retryable=True, retry_after=60)
        import_id = new_id("imp")
        self._imports[import_id] = _Import(book, session.hash, time.time() + IMPORT_SECONDS)
        # Release abandoned previews even when no more requests arrive. The
        # callback retains the opaque ID only, never the workbook itself.
        asyncio.get_running_loop().call_later(IMPORT_SECONDS, self._imports.pop, import_id, None)
        return {"import_id": import_id, "expires_at": self._imports[import_id].expires, "format": book.format, "file_sha256": book.sha256,
                "sheets": [{"name": s.name, "hidden": s.hidden, "row_count": len(s.rows), "column_count": s.width} for s in book.sheets],
                "view": imports.describe(book, book.sheet(None), None),
                "disclosure": "The file stays in server memory for 15 minutes and is then dropped. Only the four columns you confirm are saved, "
                              "for up to 24 hours. Nothing is sent to a model unless you ask for a suggestion, and then only headings, cell types and any question you explicitly share."}

    def _drop_old_imports(self) -> None:
        now = time.time()
        for key in [k for k, v in self._imports.items() if v.expires <= now]:
            del self._imports[key]

    def _import(self, session: Session, import_id: str) -> imports.Workbook:
        self._drop_old_imports()
        found = self._imports.get(import_id)
        if found is None or found.session != session.hash:
            raise RowproofError(404, "not_found", "That file is no longer open. Choose it again.")
        return found.book

    def close_import(self, session: Session, import_id: str) -> None:
        self._import(session, import_id)
        del self._imports[import_id]

    def view_import(self, session: Session, import_id: str, sheet: str | None, header_row: int | None) -> dict:
        self.throttle(session)
        book = self._import(session, import_id)
        return imports.describe(book, book.sheet(sheet), header_row)

    async def suggest_columns(self, session: Session, import_id: str, sheet: str | None, header_row: int) -> dict:
        """Ask Nexus about unfamiliar headings. It can only suggest. The person still confirms every column."""
        self.throttle(session)
        book = self._import(session, import_id)
        cols = imports.columns(book.sheet(sheet), header_row)
        if not rate_question.is_header(book.sheet(sheet), header_row):
            raise unsupported("Select a text header before sharing headings.", "bad_header_row")
        sent, traces = imports.headings(cols), []
        found: dict[str, str | None] = dict.fromkeys(imports.ROLES)
        status, reason = "validated", None
        try:
            if self.nexus.available:
                self._limit_repairs(session)
            found = await self.nexus.ask("mapping", editor.MAPPING, prompts.mapping_payload(sent),
                                         lambda raw: check_columns(raw, {h["column"] for h in sent}, imports.numeric(cols)), Allowance(), traces.append)
            if imports.inconsistent_counts(book.sheet(sheet), header_row, found):
                # Never silently reverse a proposed ratio or send private rows for a retry.
                found.update(events=None, total=None)
                reason = "inconsistent_counts"
            elif competing := imports.competing_counts(cols, found):
                for role in competing:
                    found[role] = None
                reason = "competing_counts"
        except Degraded as exc:
            status, reason = "degraded", exc.reason
        return {"status": status, "reason": reason, "columns": found, "sent": sent, "trace": traces[-1] if traces else None}

    async def match_rate(self, session: Session, import_id: str, sheet: str | None, header_row: int,
                         question: str, consent: bool) -> dict:
        self.throttle(session)
        book = self._import(session, import_id)
        table = book.sheet(sheet)
        cols = imports.columns(table, header_row)
        fixed = rate_question.fixed(cols, question)
        if imports.inconsistent_counts(table, header_row, fixed):
            fixed.update(events=None, total=None)
        alternatives = rate_question.possible_totals(cols, table, header_row, question, fixed)
        if alternatives:
            fixed["total"] = None
        found = fixed.copy()
        reason = next((r for r in imports.ROLES if not found[r]), None)
        status, sent, traces = "rules", [], []
        if not rate_question.is_header(table, header_row) or rate_question.LIMIT.search(question):
            reason = "unavailable"
        elif len(rate_question.count_columns(rate_question.eligible(cols))) < 2:
            reason = "unavailable"
        elif reason and consent and not alternatives:
            headings = imports.headings(cols)
            try:
                if self.nexus.available:
                    self._limit_repairs(session)
                found, reason = await self.nexus.ask(
                    "mapping", rate_question.PROMPT, {"question": question, "columns": headings},
                    lambda raw: rate_question.validate(raw, cols), Allowance(retries=0), traces.append)
                status = "validated"
                if imports.inconsistent_counts(table, header_row, found):
                    found.update(events=None, total=None)
                    reason = "inconsistent_counts"
                elif alternatives := rate_question.possible_totals(cols, table, header_row, question, found):
                    found["total"] = None
                    reason = "total"
            except Degraded as exc:
                status, reason = "degraded", exc.reason
            if traces:
                sent = headings
        preview = rate_question.preview(book, table, header_row, found) if all(found.values()) else []
        if not preview and all(found.values()):
            reason = "invalid_table"
        return {"status": status, "reason": reason, "columns": found, "fixed": fixed, "preview": preview, "eligible_totals": alternatives,
                "sent": sent, "trace": traces[-1] if traces else None}

    def confirm_import(self, session: Session, import_id: str, *, sheet: str | None, header_row: int, columns: dict[str, str], skip_rows: list[int],
                       metadata: SnapshotMetadata, validate_only: bool) -> dict:
        self.throttle(session)
        book = self._import(session, import_id)

        def make() -> Dataset:
            rows, origin = imports.extract(book, book.sheet(sheet), header_row, columns, skip_rows)
            return dataset_from_rows(rows, metadata, origin)

        out = self._store_snapshot(session, make, validate_only)
        if not validate_only:
            self._imports.pop(import_id, None)
        return out

    def delete_snapshot(self, session: Session, snapshot_id: str) -> None:
        self._owned_snapshot(session, snapshot_id)
        runs = self.store.snapshot_runs(snapshot_id)
        for run_id in runs:
            self.store.move(run_id, "cancelled", allowed=OPEN, reason="snapshot_deleted")
        self.store.delete_snapshot(snapshot_id)
        for record_id in (*runs, snapshot_id):
            self._forget(record_id)

    # -- starting runs ------------------------------------------------------------------------

    def throttle(self, session: Session) -> None:
        self._any_ip.hit(session.ip, "Too many requests from this network. Try again in a minute.")

    def _admit(self, session: Session, *, uses_model: bool) -> None:
        self.throttle(session)
        self._one_at_a_time(session)
        if uses_model:
            self._live_ip.hit(session.ip, "Too many live investigations from this network. Structured mode still works.")
            self._live_session.hit(session.hash, "Too many live investigations. Structured mode still works.")

    def _one_at_a_time(self, session: Session) -> None:
        active = self.store.active_run(session.hash)
        if active:
            raise RowproofError(429, "investigation_active", "Wait for the current investigation to finish, or cancel it.",
                                retryable=True, details={"run_id": active}, retry_after=1)

    def _provider(self, wanted: bool) -> dict:
        if not wanted:
            return {"status": "not_used", "reason": None}
        if not self.nexus.available:
            return {"status": "degraded", "reason": self.nexus.unavailable_reason()}
        return {"status": "live", "reason": None}

    def _insert(self, session: Session, request_id: str, dataset: Dataset, snapshot_id: str | None, mode: str, provider: dict, *,
                state: str, parent: dict | None = None) -> str:
        run_id, now = new_id("run"), time.time()
        expires = now + self.settings.run_ttl_hours * 3600
        if snapshot_id:
            expires = min(expires, self.store.snapshot(snapshot_id)["expires_at"])  # type: ignore[index]
        self.store.add_run({
            "id": run_id, "session_hash": session.hash, "request_id": request_id, "parent_id": parent["id"] if parent else None,
            "root_id": parent["root_id"] if parent else run_id, "revision": parent["revision"] + 1 if parent else 1,
            "snapshot_id": snapshot_id, "dataset_id": dataset.id, "dataset_version": dataset.manifest.version, "mode": mode,
            "provider_json": dumps(provider), "state": "accepted", "created_at": now, "expires_at": expires,
        })
        self._live[run_id] = _Live()
        self.broker.emit(run_id, "run.accepted", {"state": "accepted", "mode": mode, "dataset_id": dataset.id, "parent_id": parent["id"] if parent else None})
        self.store.move(run_id, state, allowed=("accepted",))
        return run_id

    def _spawn(self, run_id: str, job: Any) -> None:
        async def guarded() -> None:
            try:
                await job
            except asyncio.CancelledError:
                if self.store.move(run_id, "failed", allowed=OPEN, reason="interrupted"):
                    self.broker.emit(run_id, "run.finished", {"state": "failed", "reason": "interrupted"})
                raise
            except Exception:
                log.exception("run failed")
                self._finish(run_id, "failed", "internal_error")

        task = asyncio.create_task(guarded())
        self._tasks[run_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(run_id, None))

    def preview(self, session: Session, claim: str, dataset_id: str | None, snapshot_id: str | None) -> dict:
        """Read a draft locally, without creating a run, querying counts or calling a provider."""
        self.throttle(session)
        if snapshot_id:
            self._owned_snapshot(session, snapshot_id)
            dataset = self._load_custom(snapshot_id)
        else:
            dataset = self._bundled(dataset_id or "")
        reading = read(claim, dataset)
        found = interpret(reading, dataset)
        return {"plan": found.plan, "bindings": reading.bindings,
                "issues": [{"code": i.code, "message": i.message} for i in found.issues],
                "options": [present.choice(dataset, plan, str(index), corrections.original_text(dataset, plan), [])
                            for index, plan in enumerate(found.options)]}

    def create_run(self, session: Session, *, dataset_id: str | None, snapshot_id: str | None, claim: str | None, plan: Plan | None,
                   mode: str | None, request_id: str, parent_id: str | None, nexus_opt_in: bool) -> dict:
        existing = self.store.run_by_request(session.hash, request_id)
        if existing:
            return existing
        if snapshot_id:
            if not self._owned_snapshot(session, snapshot_id)["active"]:
                raise RowproofError(409, "snapshot_changed", "That table has been replaced by a newer one.")
            dataset = self._load_custom(snapshot_id)
            if mode == "live" and not nexus_opt_in:
                raise unsupported("Interpreting text about your own table with Nexus needs your explicit opt-in.", "opt_in_required")
        else:
            dataset = self._bundled(dataset_id or "")
        mode = mode or ("structured" if snapshot_id or plan else "live")
        parent = self.owned_run(session, parent_id) if parent_id else None
        if parent and (parent["dataset_id"] != dataset.id or parent["snapshot_id"] != snapshot_id):
            raise unsupported("An edited claim has to stay on the same dataset. Start a new investigation instead.", "parent_mismatch")
        if plan is not None:
            plan = validate_plan(plan, dataset)
        uses_model = claim is not None and mode == "live"
        self._admit(session, uses_model=uses_model and self.nexus.available)
        run_id = self._insert(session, request_id, dataset, snapshot_id, mode, self._provider(uses_model),
                              state="computing" if plan else "interpreting", parent=parent)
        if parent:
            self.store.supersede(parent["id"], run_id)
            if parent["id"] in self._live:
                self._live[parent["id"]].invalidate_replay()
        if plan is not None:
            self._spawn(run_id, self._compute(run_id, dataset, plan))
        else:
            self._live[run_id].claim = claim
            self._spawn(run_id, self._interpret(run_id, dataset, claim or ""))
        return self.store.run(run_id)  # type: ignore[return-value]

    def challenge(self, session: Session, run_id: str, *, expected_revision: int, objection: str | None, change: Change | None,
                  mode: str | None, request_id: str) -> dict:
        parent = self.owned_run(session, run_id)
        existing = self.store.run_by_request(session.hash, request_id)
        if existing:
            return existing
        base = self._finished(parent)
        self._revision(parent, expected_revision)
        self._editable(parent)
        dataset = self.dataset_for(parent)
        after = apply_change(dataset, base, change) if change else None
        # A custom table only reaches a model if its own investigation already opted in.
        if mode == "live" and parent["snapshot_id"] and parent["mode"] != "live":
            raise unsupported("This investigation did not opt in to Nexus. Start a new one with the opt-in.", "opt_in_required")
        mode = mode or parent["mode"]
        uses_model = objection is not None and mode == "live"
        self._admit(session, uses_model=uses_model and self.nexus.available)
        child = self._insert(session, request_id, dataset, parent["snapshot_id"], mode, self._provider(uses_model),
                             state="computing" if after else "interpreting", parent=parent)
        if after is not None:
            self._spawn(child, self._compute(child, dataset, after, base))
        else:
            self._live[child].claim = objection
            self._spawn(child, self._read_challenge(child, dataset, objection or "", base, parent["revision"]))
        return self.store.run(child)  # type: ignore[return-value]

    def resolve(self, session: Session, run_id: str, choice_id: str) -> dict:
        run = self.owned_run(session, run_id)
        if run["state"] != "awaiting_choice":
            raise RowproofError(409, "not_awaiting_choice", "This investigation is not waiting for a choice.")
        self._editable(run)
        chosen = next((c for c in json.loads(run["choices_json"])["choices"] if c["id"] == choice_id), None)
        if chosen is None:
            raise unsupported("Pick one of the offered readings.", "unknown_choice")
        dataset, plan = self.dataset_for(run), Plan.model_validate(chosen["plan"])
        self.throttle(session)
        self._one_at_a_time(session)
        if not self.store.move(run_id, "computing", allowed=("awaiting_choice",)):
            raise RowproofError(409, "not_awaiting_choice", "This investigation is not waiting for a choice.")
        parent = self.store.run(run["parent_id"]) if run["parent_id"] else None
        base = Plan.model_validate_json(parent["plan_json"]) if parent and parent["plan_json"] else None
        self._spawn(run_id, self._compute(run_id, dataset, plan, base))
        return self.store.run(run_id)  # type: ignore[return-value]

    def cancel(self, session: Session, run_id: str) -> dict:
        self.owned_run(session, run_id)
        if self.store.move(run_id, "cancelled", allowed=OPEN, reason="cancelled_by_user"):
            self.broker.emit(run_id, "run.finished", {"state": "cancelled", "reason": "cancelled_by_user"})
        task = self._tasks.get(run_id)
        if task:
            task.cancel()
        return self.store.run(run_id)  # type: ignore[return-value]

    # -- understanding text -------------------------------------------------------------------

    def _allowance(self, run_id: str) -> Allowance:
        root = self.store.run(run_id)["root_id"]  # type: ignore[index]
        return self._allowances.setdefault(root, Allowance())

    async def _ask(self, run_id: str, stage: str, system: str, payload: dict, check: Callable[[dict], Any]) -> Any:
        """One model action with visible start and finish. Returns None when it degrades."""
        run = self.store.run(run_id)
        if run is None:
            return None

        def trace(t: dict) -> None:
            if self.store.run(run_id):  # the run may have been deleted while the call was out
                self.store.add_trace(run_id, t)

        self._emit(run_id, "model.started", {"stage": stage, "requested": "auto"})
        try:
            answer = await self.nexus.ask(stage, system, payload, check, self._allowance(run_id), trace)
        except Degraded as exc:
            self.store.update_run(run_id, provider_json=dumps({"status": "degraded", "reason": exc.reason}))
            self._emit(run_id, "model.finished", {"stage": stage, "status": "degraded", "reason": exc.reason})
            return None
        self._emit(run_id, "model.finished", {"stage": stage, "status": "validated", "trace": self.store.traces(run_id)[-1]})
        return answer

    def _uses_model(self, run_id: str) -> bool:
        run = self.store.run(run_id)
        return bool(run) and json.loads(run["provider_json"])["status"] == "live"  # type: ignore[index]

    def _compare_readers(self, run_id: str, dataset: Dataset, fixed: list[Plan], assisted: list[Plan],
                         *, immediate: bool, was_immediate: bool) -> None:
        """Compare actual proposals, without a second paid call or recording the draft."""
        live = self._live.get(run_id)
        if not live:
            return
        if not assisted:
            effect = "withheld"
        elif assisted[0] not in fixed:
            effect = "added_option"
        elif fixed[0] != assisted[0]:
            effect = "reordered"
        elif was_immediate and not immediate:
            effect = "confirmation"
        else:
            effect = "same"
        live.reader_comparison = dict(
            effect=effect, fixed_first=option_label(dataset, fixed[0]) if fixed else None,
            assisted_first=option_label(dataset, assisted[0]) if assisted else None,
            fixed_choices=0 if was_immediate else len(fixed), assisted_choices=0 if immediate else len(assisted),
        )

    def _stop_before_inference(self, run_id: str, dataset: Dataset, issues: list[Issue]) -> bool:
        if not needs_rewrite(issues):
            return False
        self.store.update_run(run_id, provider_json=dumps({"status": "not_used", "reason": None}))
        self._await_choice(run_id, dataset, issues, [])
        return True

    async def _interpret(self, run_id: str, dataset: Dataset, claim: str) -> None:
        reading = read(claim, dataset)
        if self._stop_before_inference(run_id, dataset, reading.issues):
            return
        answer: Resolution | None = None
        if self._uses_model(run_id):
            answer = await self._ask(run_id, "interpret", editor.INTERPRET, prompts.interpret_payload(claim, dataset),
                                     lambda raw: check_interpretation(raw, claim, dataset, reading))
        local = interpret(reading, dataset)
        if answer is None:
            answer = Resolution(local.plan, local.issues, local.options, [])
        else:
            self._compare_readers(run_id, dataset, [local.plan] if local.plan else local.options,
                                  [answer.plan] if answer.plan else answer.options,
                                  immediate=answer.plan is not None, was_immediate=local.plan is not None)
        if run_id in self._live:
            # Spans refer to the caller's own text. They stay in memory and out of every log and event.
            seen = {(b["start"], b["end"]) for b in reading.bindings}
            extra = [b for b in answer.bindings if (b["start"], b["end"]) not in seen]
            self._live[run_id].bindings = sorted(reading.bindings + extra, key=lambda b: (b["start"], b["end"]))
        if answer.plan is not None:
            await self._compute(run_id, dataset, answer.plan)
        else:
            self._await_choice(run_id, dataset, answer.issues, [(p, []) for p in answer.options])

    async def _read_challenge(self, run_id: str, dataset: Dataset, objection: str, base: Plan, revision: int) -> None:
        reading, local = read_challenge(objection, dataset, base)
        if self._stop_before_inference(run_id, dataset, local.issues):
            return
        answer: ChallengeReading | None = None
        if self._uses_model(run_id):
            answer = await self._ask(run_id, "challenge", editor.CHALLENGE, editor.challenge_payload(objection, dataset, base, revision),
                                     lambda raw: check_challenge(raw, dataset, base, revision, reading, local))
        if answer is not None:
            def plans_for(result: ChallengeReading) -> list[Plan]:
                changes = [result.change] if result.change else result.options
                return [apply_change(dataset, base, change) for change in changes]

            self._compare_readers(run_id, dataset, plans_for(local), plans_for(answer),
                                  immediate=answer.change is not None, was_immediate=local.change is not None)
        answer = answer or local
        if run_id in self._live:
            self._live[run_id].bindings = reading.bindings
        if answer.change is not None:
            await self._compute(run_id, dataset, apply_change(dataset, base, answer.change), base)
            return
        plans = [apply_change(dataset, base, c) for c in answer.options]
        self._await_choice(run_id, dataset, answer.issues, [(p, plan_diff(base, p)) for p in plans])

    def _await_choice(self, run_id: str, dataset: Dataset, issues: list[Issue], options: list[tuple[Plan, list[dict]]]) -> None:
        choices = [present.choice(dataset, p, f"choice_{i}", option_label(dataset, p), diff) for i, (p, diff) in enumerate(options, start=1)]
        if self.store.move(run_id, "awaiting_choice", allowed=ACTIVE):
            # The messages may quote the claim, so they stay in memory. Only codes are stored.
            if run_id in self._live:
                self._live[run_id].issues = [{"code": i.code, "message": i.message} for i in issues]
            self.store.update_run(run_id, choices_json=dumps({"issues": [i.code for i in issues], "choices": choices}))
            self.broker.emit(run_id, "choice.required", {"codes": [i.code for i in issues], "choices": len(choices)})

    # -- calculation --------------------------------------------------------------------------

    def _emit(self, run_id: str, kind: str, payload: dict) -> None:
        run = self.store.run(run_id)
        if run and run["state"] not in TERMINAL:
            self.broker.emit(run_id, kind, payload)

    def _finish(self, run_id: str, state: str, reason: str | None = None) -> None:
        if self.store.move(run_id, state, allowed=OPEN, reason=reason):
            self.broker.emit(run_id, "run.finished", {"state": state, "reason": reason})

    async def _compute(self, run_id: str, dataset: Dataset, plan: Plan, base: Plan | None = None) -> None:
        if not self.store.move(run_id, "computing", allowed=("interpreting", "computing")):
            return
        self.store.update_run(run_id, plan_json=dumps(plan.canonical()))
        self._emit(run_id, "plan.ready", {"plan": plan.canonical(), "normalized_claim": corrections.original_text(dataset, plan),
                                          "changes": plan_diff(base, plan) if base else []})
        started = time.monotonic()
        an: Analysis = await self._work(Analysis, dataset, plan)
        try:
            for index, (check_id, _, _) in enumerate(an.steps):
                done = await self._work(an.run_step, index)
                if check_id == "baseline" and done.status == "completed":
                    self._emit(run_id, "baseline.ready", {
                        "fact_ids": done.fact_ids, "summary": done.summary, "observed": done.outcome,
                        "facts": {i: present.cell(an, i) for i in done.fact_ids}, "duration_ms": round((time.monotonic() - started) * 1000, 1)})
                else:
                    self._emit(run_id, f"check.{done.status}", {"check_id": check_id, "outcome": done.outcome, "summary": done.summary,
                                                                "reason_code": done.reason_code, "fact_ids": done.fact_ids})
        finally:
            await asyncio.shield(self._work(an.queries.close))
        self._remember(computation_digest(dataset, plan, OBSERVED), an)
        if an.failed and run_id in self._live:
            self._live[run_id].partial = an
        self._save_scenario(run_id, dataset, plan, OBSERVED, an)
        verdict = an.verdict()
        self._emit(run_id, "narrative.ready", {"headline": verdict["headline"], "qualification": verdict["qualification"]})
        failed = an.failed
        if "baseline" in failed:
            self._finish(run_id, "failed", "baseline_failed")
        else:
            self._finish(run_id, "partial" if failed else "complete", "checks_failed" if failed else None)

    def _remember(self, key: str, an: Analysis) -> None:
        if an.failed:  # a one-off fault must not reach other runs of the same comparison
            return
        self._cache[key] = an
        self._cache.move_to_end(key)
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)

    async def _analysis(self, run_id: str, dataset: Dataset, plan: Plan, spec: ScenarioSpec) -> Analysis:
        live = self._live.get(run_id)
        if spec == OBSERVED and live and live.partial:
            return live.partial
        key = computation_digest(dataset, plan, spec)
        an = self._cache.get(key)
        if an is None:
            an = await self._work(analyze, dataset, plan, spec)
            self._remember(key, an)
        return an

    def _replayed(self, run_id: str, scenario_id: str) -> str:
        live = self._live.get(run_id)
        return live.replayed.get(scenario_id, "Not yet verified") if live else "Not yet verified"

    def _save_scenario(self, run_id: str, dataset: Dataset, plan: Plan, spec: ScenarioSpec, an: Analysis) -> str:
        scenario_id = _scenario_id(spec)
        if self.store.run(run_id):
            self.store.save_scenario(run_id, scenario_id, spec.model_dump(mode="json"), [f.core() for f in an.facts], an.analysis_digest())
        return scenario_id

    def _scenario_spec(self, run: dict, scenario_id: str | None) -> tuple[ScenarioSpec, str]:
        if scenario_id is None:
            scenario_id = _scenario_id(OBSERVED)
        row = self.store.scenario(run["id"], scenario_id)
        if row is None:
            raise RowproofError(404, "not_found", "No such scenario for this investigation.")
        return ScenarioSpec.model_validate_json(row["spec_json"]), row["digest"]

    # -- reading results ------------------------------------------------------------------------

    async def snapshot_of(self, session: Session, run_id: str) -> dict:
        run = self.owned_run(session, run_id)
        dataset = self.dataset_for(run)
        plan = Plan.model_validate_json(run["plan_json"]) if run["plan_json"] else None
        parent = self.store.run(run["parent_id"]) if run["parent_id"] else None
        checked = self.store.checked_repair(run_id, run["revision"])
        prior = Plan.model_validate_json(parent["plan_json"]) if parent and parent["plan_json"] else None
        table = self.store.snapshot(run["snapshot_id"]) if run["snapshot_id"] else None
        last_seq = self.store.last_seq(run_id)
        pending = json.loads(run["choices_json"]) if run["choices_json"] else {"issues": [], "choices": []}
        live = self._live.get(run_id)
        issues = live.issues if live and live.issues else [{"code": c, "message": "The wording needed a choice."} for c in pending["issues"]]
        out = {
            "run_id": run_id, "parent_id": run["parent_id"], "revision": run["revision"], "state": run["state"], "reason": run["reason"],
            "mode": run["mode"], "provider": json.loads(run["provider_json"]), "superseded_by": run["superseded_by"],
            "dataset_id": run["dataset_id"], "snapshot_id": run["snapshot_id"], "data_sha256": dataset.csv_digest,
            "created_at": run["created_at"], "expires_at": run["expires_at"], "last_seq": last_seq,
            "checked_candidate_id": checked["id"] if checked else None,
            "parent_claim": corrections.original_text(dataset, prior) if prior else None,
            "changes": plan_diff(prior, plan) if prior and plan else [],
            "table_current": bool(table["active"]) if table else not run["snapshot_id"],
            "plan": plan.canonical() if plan else None,
            "normalized_claim": corrections.original_text(dataset, plan) if plan else None,
            "bindings": live.bindings if live else [],
            "reader_comparison": live.reader_comparison if live else None,
            "issues": issues, "choices": pending["choices"] if run["state"] == "awaiting_choice" else [],
            "trace": self.store.traces(run_id), "result": None, "digests": None,
        }
        if run["state"] in DONE and plan:
            an = await self._analysis(run_id, dataset, plan, OBSERVED)
            out["result"] = present.result(dataset, an, resolve_scenario(dataset, plan), self._replayed(run_id, _scenario_id(OBSERVED)))
            out["digests"] = {"analysis": an.analysis_digest(), "computation": computation_digest(dataset, plan, OBSERVED),
                              "engine_version": ENGINE_VERSION}
        return out

    async def saved_scenario(self, session: Session, run_id: str, scenario_id: str) -> dict:
        run = self.owned_run(session, run_id)
        plan, dataset = self._finished(run), self.dataset_for(run)
        spec, stored = self._scenario_spec(run, scenario_id)
        cached = computation_digest(dataset, plan, spec) in self._cache
        an = await self._analysis(run_id, dataset, plan, spec)
        if an.analysis_digest() != stored:
            raise RowproofError(409, "scenario_changed", "This saved comparison has changed. Verify the evidence before using it.")
        return self._scenario_result(run, dataset, plan, spec, an, scenario_id, cached)

    async def scenario(self, session: Session, run_id: str, expected_revision: int, spec: ScenarioSpec) -> dict:
        run = self.owned_run(session, run_id)
        plan = self._finished(run)
        self._revision(run, expected_revision)
        self._editable(run)
        self.throttle(session)
        dataset = self.dataset_for(run)
        resolve_scenario(dataset, plan, spec)
        if spec.kind in ("pooled", "equal", "endpoint", "floor", "weights", "path") and dataset.metric(plan).kind != "rate":
            raise unsupported("Shared mixes apply to rates. This comparison is a raw count.", "counts_not_weighted")
        if spec.kind in ("pooled", "equal", "weights", "path") and len(strata_in_scope(dataset, plan)) < 2:
            raise unsupported("A shared mix needs at least two levels in scope.", "single_stratum")
        cached = computation_digest(dataset, plan, spec) in self._cache
        an = await self._analysis(run_id, dataset, plan, spec)
        scenario_id = self._save_scenario(run_id, dataset, plan, spec, an)
        return self._scenario_result(run, dataset, plan, spec, an, scenario_id, cached)

    def _scenario_result(self, run: dict, dataset: Dataset, plan: Plan, spec: ScenarioSpec, an: Analysis, scenario_id: str, cached: bool) -> dict:
        run_id, resolved = run["id"], resolve_scenario(dataset, plan, spec)
        return {"cached": cached, "run_id": run_id, "revision": run["revision"], "scenario_id": scenario_id, "scenario": spec.model_dump(mode="json"),
                "effective_plan": resolved.plan.canonical(), "result": present.result(dataset, an, resolved, self._replayed(run_id, scenario_id)),
                "digests": {"analysis": an.analysis_digest(), "computation": computation_digest(dataset, plan, spec), "engine_version": ENGINE_VERSION}}

    async def fact(self, session: Session, run_id: str, fact_id: str, scenario_id: str | None) -> dict:
        run = self.owned_run(session, run_id)
        plan, dataset = self._finished(run), self.dataset_for(run)
        spec, _ = self._scenario_spec(run, scenario_id)
        an = await self._analysis(run_id, dataset, plan, spec)
        if fact_id not in an.facts:
            raise RowproofError(404, "not_found", "No such fact in this scenario.")
        return present.fact_detail(dataset, an, fact_id)

    # -- corrections --------------------------------------------------------------------------

    async def repairs(self, session: Session, run_id: str, expected_revision: int, mode: str | None) -> dict:
        run = self.owned_run(session, run_id)
        plan = self._finished(run)
        self._revision(run, expected_revision)
        self._current(run)
        self._editable(run)
        self.throttle(session)
        dataset = self.dataset_for(run)
        if mode == "live" and run["snapshot_id"] and run["mode"] != "live":
            raise unsupported("This investigation did not opt in to Nexus.", "opt_in_required")
        an = await self._analysis(run_id, dataset, plan, OBSERVED)
        found = [c.dump() for c in await self._work(corrections.candidates, dataset, an)]
        self.store.save_repairs(run_id, run["revision"], found)
        selection = {"source": "deterministic", "status": "not_used", "reason": None, "trace": None}
        suggested = found[0]["id"] if found else None
        if found and (mode or run["mode"]) == "live":
            reason = an.verdict()["claim"]["reason_code"]
            traces: list[dict] = []

            def trace(t: dict) -> None:
                traces.append(t)
                if self.store.run(run_id):
                    self.store.add_trace(run_id, t)

            try:
                if self.nexus.available:
                    self._limit_repairs(session)
                suggested = await self.nexus.ask("repair", prompts.REPAIR, prompts.repair_payload(plan, reason, found),
                                                 lambda raw: check_repair(raw, found), self._allowance(run_id), trace)
                selection = {"source": "nexus", "status": "validated", "reason": None, "trace": traces[-1]}
            except Degraded as exc:
                selection = {"source": "deterministic", "status": "degraded", "reason": exc.reason, "trace": traces[-1] if traces else None}
        return {"run_id": run_id, "revision": run["revision"], "original": corrections.original_text(dataset, plan),
                "candidates": found, "suggested_id": suggested, "selection": selection}

    def _limit_repairs(self, session: Session) -> None:
        """Over the limit, the fixed ranking still answers. Corrections are never refused for lack of a model."""
        try:
            self._live_repairs.hit(session.hash, "")
            self._live_ip.hit(session.ip, "")
        except RowproofError as exc:
            raise Degraded("rate_limited") from exc

    async def recheck(self, session: Session, run_id: str, expected_revision: int, candidate_id: str) -> dict:
        run = self.owned_run(session, run_id)
        self._finished(run)
        self._revision(run, expected_revision)
        self._current(run)
        self._editable(run)
        self.throttle(session)
        row = self.store.repair(run_id, run["revision"], candidate_id)
        if row is None or row["status"] == "stale":
            raise RowproofError(409, "stale_candidate", "That correction is no longer current. Ask for corrections again.")
        bindings = [{k: c[k] for k in ("kind", "template_id", "plan")} for c in json.loads(row["clause_json"])]
        clauses, reason = await self._work(corrections.recheck, self.dataset_for(run), bindings)
        # The sentence may have been edited while this was running.
        latest = self.owned_run(session, run_id)
        self._current(latest)
        self._editable(latest)
        if run_id in self._live:
            self._live[run_id].invalidate_replay()
        self.store.set_repair(run_id, run["revision"], candidate_id, "failed" if reason else "checked")
        return {"run_id": run_id, "revision": run["revision"], "candidate_id": candidate_id, "checked": reason is None, "reason": reason,
                "text": " ".join(c.text for c in clauses) if not reason else None,
                "sourced_text": present.sourced_text(self.dataset_for(run), clauses) if not reason else None, "clauses": [c.dump() for c in clauses]}

    # -- evidence -----------------------------------------------------------------------------

    async def _bundle(self, run: dict, scenario_id: str | None, *, fresh: bool) -> tuple[Bundle, Analysis, str]:
        plan, dataset = self._finished(run), self.dataset_for(run)
        spec, stored = self._scenario_spec(run, scenario_id)
        an = await self._work(analyze, dataset, plan, spec) if fresh else await self._analysis(run["id"], dataset, plan, spec)
        row = None if run["superseded_by"] else self.store.checked_repair(run["id"], run["revision"])
        clauses = json.loads(row["clause_json"]) if row else []
        build = partial(build_bundle, dataset, plan, spec, revision=run["revision"], clauses=clauses,
                        trace=self.store.traces(run["id"]), analysis=an)
        return await self._work(build), an, stored

    async def bundle(self, session: Session, run_id: str, scenario_id: str | None) -> Bundle:
        bundle, _, _ = await self._bundle(self.owned_run(session, run_id), scenario_id, fresh=False)
        return bundle

    async def replay(self, session: Session, run_id: str, scenario_id: str | None) -> dict:
        result, _, _ = await self._verified_bundle(session, run_id, scenario_id)
        return result

    async def editorial_pdf(self, session: Session, run_id: str, expected_revision: int,
                            candidate_id: str, scenario_id: str | None) -> bytes:
        def current_copy() -> None:
            run = self.owned_run(session, run_id)
            self._revision(run, expected_revision)
            self._current(run)
            self._editable(run)
            row = self.store.checked_repair(run_id, expected_revision)
            if row is None or row["id"] != candidate_id:
                raise RowproofError(409, "stale_candidate", "Check the current wording before exporting a PDF.")

        current_copy()
        result, bundle, analysis = await self._verified_bundle(session, run_id, scenario_id)
        if not result["matched"]:
            raise RowproofError(409, "evidence_mismatch", "The evidence changed. Review the figures before exporting.")
        current_copy()
        content = await self._work(brief.render, bundle, analysis)
        current_copy()
        return content

    async def _verified_bundle(self, session: Session, run_id: str, scenario_id: str | None) -> tuple[dict, Bundle, Analysis]:
        """Recompute without the cache, then check the result with the separate offline verifier."""
        run = self.owned_run(session, run_id)
        self.throttle(session)
        live = self._live.get(run_id)
        version = live.evidence_version if live else None
        bundle, an, stored = await self._bundle(run, scenario_id, fresh=True)
        now = an.analysis_digest()
        before = json.loads(self.store.scenario(run_id, scenario_id or _scenario_id(OBSERVED))["facts_json"])  # type: ignore[index]
        old, new = {f["id"]: f for f in before}, {f.id: f.core() for f in an.facts}
        diff = [{"fact_id": i, "stored": old.get(i), "recomputed": new.get(i)} for i in sorted({*old, *new}) if old.get(i) != new.get(i)]
        try:
            _, problems = await self._work(replay.verify, bundle.files)
        except (replay.Malformed, replay.Mismatch) as exc:
            problems = [str(exc)]
        matched = now == stored and not diff and not problems
        self.owned_run(session, run_id)
        if live and live.evidence_version != version:
            raise RowproofError(409, "evidence_changed", "The checked wording changed. Verify the new evidence again.")
        if live:
            live.replayed[scenario_id or _scenario_id(OBSERVED)] = "Verified" if matched else "Does not match"
        return {"matched": matched, "original_digest": stored, "replay_digest": now, "diff": diff,
                "independent": {"matched": not problems, "problems": problems}, "facts_checked": len(new)}, bundle, an

    async def expire_forever(self, every: float = 300.0) -> None:
        while True:
            await asyncio.sleep(every)
            with contextlib.suppress(Exception):
                self.purge()
