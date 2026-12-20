"""Opt-in editorial pilot. Store grades only. Isolate both model-free checks and previews."""

import asyncio
import hashlib
import json
import secrets
import sqlite3
import time
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool

from . import study_reports as reports
from .engine import ENGINE_VERSION
from .errors import RowproofError
from .limits import SlidingWindow
from .runs import Session, session_hash
from .schemas import Strict
from .snapshots import SnapshotMetadata

# The image contains apps/api, not docs. Tests require exact agreement with the handouts.
TASKS = {
    "A": {
        "title": "Advice centres",
        "draft": "Harbour had a higher resolution rate than Hillside in every channel.",
        "event_label": "resolved enquiries", "total_label": "enquiries",
        "stratum_label": "channel", "rate_label": "resolution rate",
        "csv": "group,stratum,events,total\nHarbour,Walk-in,306,450\nHarbour,Phone,22,60\nHarbour,Online,90,200\n"
               "Hillside,Walk-in,43,60\nHillside,Phone,78,200\nHillside,Online,230,450\n",
    },
    "B": {
        "title": "Repair shops",
        "draft": "Larch had a higher repair rate than Rowan in every device type.",
        "event_label": "repaired devices", "total_label": "devices",
        "stratum_label": "device type", "rate_label": "repair rate",
        "csv": "group,stratum,events,total\nLarch,Laptop,116,150\nLarch,Phone,162,300\nLarch,Tablet,246,300\n"
               "Rowan,Laptop,120,150\nRowan,Phone,225,450\nRowan,Tablet,51,60\n",
    },
}
# Same drafts with new counts. The checker never receives the scoring key.
TASKS["C"] = {
    **TASKS["A"],
    "csv": "group,stratum,events,total\nHarbour,Walk-in,72,150\nHarbour,Phone,96,200\nHarbour,Online,144,200\n"
           "Hillside,Walk-in,54,120\nHillside,Phone,202,450\nHillside,Online,41,60\n",
}
TASKS["D"] = {
    **TASKS["B"],
    "csv": "group,stratum,events,total\nLarch,Laptop,306,600\nLarch,Phone,76,120\nLarch,Tablet,26,80\n"
           "Rowan,Laptop,68,150\nRowan,Phone,171,300\nRowan,Tablet,81,300\n",
}
DAYS = 30
ORDER = (("A", "usual"), ("A", "rowproof"), ("B", "usual"), ("B", "rowproof"))
# Slots 0–3 belong to the original A/B cohort. Never reassign a returning browser.
PAIRS = (("A", "B"), ("A", "D"), ("C", "B"))
NEW_SLOTS = range(4, 12)
Rate = Annotated[int, Field(strict=True, ge=0, le=10000, description="Hundredths of one percent")]
Lead = Literal["a", "b", "tie"]


class Enroll(Strict):
    consent: StrictBool
    role: Literal["editor", "journalist", "analyst", "other", "undisclosed"]
    usual: Literal["calculator", "spreadsheet"]


class Step(Strict):
    order: Annotated[int, Field(strict=True, ge=1, le=2)]


class Answer(Step):
    decision: Literal["publish", "revise"]
    first: Rate
    second: Rate
    leaders: tuple[Lead, Lead, Lead]
    source: Literal["table", "draft", "none"]


class Stop(Step):
    reason: Literal["stopped", "tool_failure"]


class Reflection(Step):
    confidence: Annotated[int, Field(strict=True, ge=1, le=5)] | None
    assisted: StrictBool | None


class Feedback(Strict):
    explanation: Literal["weights", "equal", "impossible"] | None
    difficulty: Literal["counts", "categories", "wording", "source", "time", "none"] | None
    use_again: Literal["yes", "no", "unsure"] | None = None


def build_id(web_dir):
    digest = hashlib.sha256(ENGINE_VERSION.encode())
    # Vite's asset names in index.html identify the exact browser bundle.
    for path in (Path(__file__), Path(reports.__file__), web_dir / "index.html"):
        if path.exists():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def database(state_dir):
    return state_dir / "study.sqlite3"


@contextmanager
def _db(state_dir):
    with closing(sqlite3.connect(database(state_dir))) as db, db:
        db.execute("PRAGMA secure_delete = ON")
        db.execute("CREATE TABLE IF NOT EXISTS study (owner TEXT, build TEXT, joined INTEGER, record TEXT, "
                   "PRIMARY KEY(owner, build))")
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM study WHERE joined <= ?", (time.time() - DAYS * 86400,))
        yield db


def _slot(slots):
    used = Counter(slots)
    # Balance subject and tool order within each block of four, variants within eight.
    totals = Counter()
    for i in NEW_SLOTS:
        totals[i % len(ORDER)] += used[i]
    counts = {i: (totals[i % len(ORDER)], used[i]) for i in NEW_SLOTS}
    smallest = min(counts.values())
    return secrets.choice([i for i in NEW_SLOTS if counts[i] == smallest])


def _preview_slot():
    return secrets.choice(NEW_SLOTS)


def _assignment(person):
    pair, position = divmod(person["slot"], len(ORDER))
    task, tool = ORDER[position]
    index = 0 if task == "A" else 1
    if person["order"] == 2:
        index = 1 - index
        tool = "usual" if tool == "rowproof" else "rowproof"
    return PAIRS[pair][index], tool


def _view(person):
    if person is None:
        return {"stage": "consent"}
    stage = person["stage"]
    task, tool = _assignment(person)
    out = {"stage": stage, "order": person["order"], "usual": person["usual"], "tool": tool}
    if stage == "task":
        trial = person["trials"][-1]
        out.update(task={**TASKS[task], "source": f"Synthetic task-{task.lower()}.csv"},
                   remaining_ms=max(0, int(1000 * (reports.LIMIT - time.time() + trial["started"]))))
    elif stage == "reflect":
        out["timeout"] = person["trials"][-1]["error_code"] == "timeout"
    return out


def _require(person, stage, step=None):
    if not person or person["stage"] != stage or (step and step.order != person["order"]):
        raise RowproofError(409, "study_changed", "This step has ended. Refresh to resume the study.")


async def _check(runs, session, code):
    """Run only the supplied synthetic fixture. Delete the temporary snapshot and investigation."""
    task = TASKS[code]
    metadata = SnapshotMetadata(**{k: task[k] for k in ("event_label", "total_label", "stratum_label", "rate_label")},
                                source_note=f"Synthetic task-{code.lower()}.csv", period="Sample week")
    isolated = Session(secrets.token_hex(32), session.ip)
    snapshot = runs.create_snapshot(isolated, task["csv"], metadata, validate_only=False)["snapshot_id"]
    try:
        run = runs.create_run(isolated, dataset_id=None, snapshot_id=snapshot, claim=task["draft"], plan=None,
                              mode="structured", request_id=secrets.token_hex(16), parent_id=None, nexus_opt_in=False)
        key = run["id"]
        async with asyncio.timeout(10):
            while runs.owned_run(isolated, key)["state"] in ("accepted", "interpreting", "computing"):
                await asyncio.sleep(0.02)
            result = (await runs.snapshot_of(isolated, key))["result"]
            if result and result["verdict"]["claim"]["status"] in ("supported", "contradicted"):
                supported = result["verdict"]["claim"]["status"] == "supported"
                repairs = await runs.repairs(isolated, key, run["revision"], "structured")
                for candidate in repairs["candidates"]:
                    if (candidate["edit"] == "as_written" if supported else
                            candidate["adds_qualification"] and candidate["scope_change"]):
                        checked = await runs.recheck(isolated, key, run["revision"], candidate["id"])
                        if checked["checked"]:
                            return {"wording": checked["sourced_text"], "comparison": result["comparison"],
                                    "observed": result["verdict"]["observed"],
                                    "decision": "publish" if supported else "revise",
                                    "headline": result["verdict"]["headline"]}
    except TimeoutError:
        pass
    finally:
        runs.delete_snapshot(isolated, snapshot)
    raise RowproofError(503, "study_failed", "Rowproof could not check this task. Retry or report a tool failure.")


def router(reader, writer):
    api = APIRouter(prefix="/api/v1/study", tags=["Study"])
    read, write = Depends(reader), Depends(writer)
    limits = SlidingWindow(60)
    previews = {}
    build = None

    def access(request, session):
        nonlocal build
        request.app.state.coordinator.throttle(session)
        limits.hit(session.hash, "Too many study actions. Please wait a minute.")
        settings = request.app.state.settings
        if not build:
            build = build_id(settings.web_dir)
        return settings.state_dir, session_hash("study:" + session.hash)

    @contextmanager
    def record(request, session, preview, *, enroll=False, withdraw=False):
        root, owner = access(request, session)
        now = time.time()
        if preview:
            for key in list(previews):
                if previews[key]["joined"] < now - 3600:
                    del previews[key]
            if withdraw:
                previews.pop(owner, None)
            if enroll and owner not in previews:
                if len(previews) >= 500:
                    raise RowproofError(429, "study_busy", "The preview is busy. Try again later.")
                previews[owner] = {"slot": _preview_slot(), "joined": now}
            person = previews.get(owner)
            if person and not enroll:
                reports.expire(person, now)
            yield person
            return
        with _db(root) as db:
            if withdraw:
                db.execute("DELETE FROM study WHERE owner=?", (owner,))
            # The cookie follows the enrollment across compatible releases. Older
            # deployments allowed repeat enrollment, so resume only the latest one.
            row = db.execute("SELECT build, record FROM study WHERE owner=? "
                             "ORDER BY joined DESC, rowid DESC LIMIT 1", (owner,)).fetchone()
            cohort = row[0] if row else build
            person = json.loads(row[1]) if row else None
            if person:
                reports.expire(person, now)
            elif enroll:
                slots = db.execute("SELECT json_extract(record, '$.slot') FROM study WHERE build=?", (build,))
                person = {"slot": _slot(item[0] for item in slots)}
            yield person
            if person and not row:
                db.execute("INSERT INTO study VALUES (?, ?, ?, ?)", (owner, cohort, int(now), json.dumps(person)))
            elif person and json.dumps(person) != row[1]:
                if cohort != build and request.method == "POST":
                    person["continued_after_upgrade"] = True
                db.execute("UPDATE study SET record=? WHERE owner=? AND build=?", (json.dumps(person), owner, cohort))

    @api.get("")
    async def study_state(request: Request, session: Session = read, preview: bool = False) -> dict:
        with record(request, session, preview) as p:
            return _view(p)

    @api.post("/enroll")
    async def study_enroll(request: Request, body: Enroll, session: Session = write, preview: bool = False) -> dict:
        if not body.consent:
            raise RowproofError(422, "no_consent", "Join only if you agree to the study.")
        with record(request, session, preview, enroll=True) as p:
            if "stage" not in p:
                p.update(stage="ready", role=body.role, usual=body.usual, order=1, trials=[])
            return _view(p)

    @api.post("/start")
    async def study_start(request: Request, body: Step, session: Session = write, preview: bool = False) -> dict:
        with record(request, session, preview) as p:
            _require(p, "ready", body)
            code, tool = _assignment(p)
            p["stage"] = "task"
            p["trials"].append(dict(task=code, tool=tool, order=body.order, started=time.time()))
            return _view(p)

    @api.post("/assist")
    async def study_assist(request: Request, body: Step, session: Session = write, preview: bool = False) -> dict:
        with record(request, session, preview) as p:
            _require(p, "task", body)
            code, tool = _assignment(p)
            if tool != "rowproof":
                raise RowproofError(403, "wrong_tool", "Use your usual tool for this task.")
        result = await _check(request.app.state.coordinator, session, code)
        with record(request, session, preview) as p:
            _require(p, "task", body)
            p["trials"][-1]["used_rowproof"] = True
        return result

    @api.post("/submit")
    async def study_submit(request: Request, body: Answer | Stop, session: Session = write, preview: bool = False) -> dict:
        with record(request, session, preview) as p:
            if p and p["stage"] == "reflect" and body.order == p["order"]:
                return _view(p)
            _require(p, "task", body)
            trial = p["trials"][-1]
            if isinstance(body, Answer):
                if trial["tool"] == "rowproof" and not trial.get("used_rowproof"):
                    raise RowproofError(409, "check_required", "Investigate the supplied table before submitting.")
                reports.close_attempt(trial, time.time(), answer=body)
            else:
                reports.close_attempt(trial, time.time(), reason=body.reason)
            p["stage"] = "reflect"
            return _view(p)

    @api.post("/reflect")
    async def study_reflect(request: Request, body: Reflection, session: Session = write, preview: bool = False) -> dict:
        with record(request, session, preview) as p:
            _require(p, "reflect", body)
            p["trials"][-1].update(confidence=body.confidence, assisted=body.assisted)
            if body.order == 1:
                p.update(stage="ready", order=2)
            else:
                p["stage"] = "feedback"
            return _view(p)

    @api.post("/finish")
    async def study_finish(request: Request, body: Feedback, session: Session = write, preview: bool = False) -> dict:
        with record(request, session, preview) as p:
            _require(p, "feedback")
            p.update(stage="done", difficulty=body.difficulty, use_again=body.use_again,
                     comprehension=None if body.explanation is None else body.explanation == "weights")
            return _view(p)

    @api.post("/withdraw")
    async def study_withdraw(request: Request, session: Session = write, preview: bool = False) -> dict:
        with record(request, session, preview, withdraw=True):
            return _view(None)

    @api.get("/results")
    async def study_results(request: Request, session: Session = read) -> dict:
        root, _ = access(request, session)
        cohorts = defaultdict(list)
        with _db(root) as db:
            for cohort, record in db.execute("SELECT build, record FROM study ORDER BY joined DESC, rowid DESC"):
                person = json.loads(record)
                if person["trials"]:
                    cohorts[cohort].append(person)
        now = time.time()
        current = reports.public_report(cohorts.pop(build, []), build, now)
        # Apply the same disclosure thresholds separately to each enrollment build.
        current["previous_builds"] = [
            reports.public_report(people, cohort, now) for cohort, people in cohorts.items()
        ]
        return current

    return api
