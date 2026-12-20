"""HTTP surface. Thin on purpose: validate, find the session, call the coordinator."""

from __future__ import annotations

import asyncio
import contextlib
import csv
import io
import json
import re
import secrets
from collections.abc import AsyncIterator
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import Field, StringConstraints, model_validator
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import present, study
from . import responses as out
from .config import Settings
from .engine import ENGINE_VERSION
from .errors import RowproofError
from .imports import MAX_FILE
from .nexus.client import NexusClient
from .registry import Catalog
from .runs import Coordinator, Session, session_hash
from .schemas import Change, Plan, ScenarioSpec, Strict
from .snapshots import FORMULA_PREFIXES, SnapshotMetadata
from .storage import Store

COOKIE = "rowproof_session"
MAX_BODY = 8 * 1024
TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")
Text500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
RequestId = Annotated[str, Field(pattern=r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")]
Mode = Literal["live", "structured"]


class SnapshotRequest(Strict):
    table: Annotated[str, Field(max_length=MAX_BODY)]
    metadata: SnapshotMetadata
    validate_only: bool = False


class ImportViewRequest(Strict):
    sheet: Annotated[str, Field(max_length=100)] | None = None
    header_row: Annotated[int, Field(ge=1)] | None = None


class SuggestRequest(Strict):
    sheet: Annotated[str, Field(max_length=100)] | None = None
    header_row: Annotated[int, Field(ge=1)]
    send_headings_to_nexus: Annotated[Literal[True], Field(description="Consent. Headings and cell kinds are sent, never cell contents")]


class MatchRequest(Strict):
    sheet: Annotated[str, Field(max_length=100)] | None = None
    header_row: Annotated[int, Field(ge=1)]
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=240)]
    send_question_to_nexus: Annotated[bool, Field(strict=True, description="If needed, send question, headings and types only")]


Letter = Annotated[str, Field(pattern=r"^[A-Z]{1,3}$")]


class ColumnChoice(Strict):
    group: Letter
    stratum: Letter
    events: Letter
    total: Letter


class ConfirmRequest(Strict):
    sheet: Annotated[str, Field(max_length=100)] | None = None
    header_row: Annotated[int, Field(ge=1)]
    columns: ColumnChoice
    skip_rows: Annotated[list[int], Field(max_length=200, description="Rows to leave out, such as a totals row. They are listed in the evidence")] = []
    metadata: SnapshotMetadata
    confirmed: Annotated[Literal[True], Field(description="The person has seen the preview and chosen these columns")]
    validate_only: bool = False


class PreviewRequest(Strict):
    claim: Text500
    dataset_id: Annotated[str, Field(max_length=40)] | None = None
    snapshot_id: Annotated[str, Field(max_length=60)] | None = None

    @model_validator(mode="after")
    def _target(self) -> PreviewRequest:
        if (self.dataset_id is None) == (self.snapshot_id is None):
            raise ValueError("send either dataset_id or snapshot_id")
        return self


class RunRequest(Strict):
    dataset_id: Annotated[str, Field(max_length=40)] | None = None
    snapshot_id: Annotated[str, Field(max_length=60)] | None = None
    claim: Text500 | None = None
    plan: Plan | None = None
    mode: Mode | None = None
    client_request_id: RequestId
    parent_run_id: Annotated[str, Field(max_length=60)] | None = None
    interpret_with_nexus: bool = False

    @model_validator(mode="after")
    def _one_of(self) -> RunRequest:
        if (self.dataset_id is None) == (self.snapshot_id is None):
            raise ValueError("send either dataset_id or snapshot_id")
        if (self.claim is None) == (self.plan is None):
            raise ValueError("send either a claim or a plan")
        return self


class ResolveRequest(Strict):
    choice_id: Annotated[str, Field(max_length=40)]


class ChallengeRequest(Strict):
    expected_revision: Annotated[int, Field(ge=1)]
    objection: Text500 | None = None
    change: Change | None = None
    mode: Mode | None = None
    client_request_id: RequestId

    @model_validator(mode="after")
    def _one_of(self) -> ChallengeRequest:
        if (self.objection is None) == (self.change is None):
            raise ValueError("send either an objection or a change")
        return self


class RepairRequest(Strict):
    expected_revision: Annotated[int, Field(ge=1)]
    mode: Mode | None = None


class RecheckRequest(Strict):
    expected_revision: Annotated[int, Field(ge=1)]
    candidate_id: Annotated[str, Field(max_length=40)]


class EditorialReportRequest(RecheckRequest):
    scenario_id: Annotated[str | None, Field(max_length=40)] = None


class ScenarioRequest(Strict):
    expected_revision: Annotated[int, Field(ge=1)]
    scenario: ScenarioSpec


class ReplayRequest(Strict):
    scenario_id: Annotated[str, Field(max_length=40)] | None = None


class Guard:
    """Body cap and response headers, as plain ASGI so streams are never buffered."""

    HEADERS = [
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
        (b"x-frame-options", b"DENY"),
        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
        (b"content-security-policy", b"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; "
                                     b"base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
    ]

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_api = scope["path"].startswith("/api/")

        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = list(self.HEADERS)
                # Only the isolated verification worker compiles the local Python WebAssembly runtime.
                if scope["path"] == "/verification/worker.js":
                    extra = [(k, v + b"; script-src 'self' 'wasm-unsafe-eval'" if k == b"content-security-policy" else v)
                             for k, v in extra]
                if is_api and not any(k.lower() == b"cache-control" for k, _ in message["headers"]):
                    extra.append((b"cache-control", b"no-store"))
                message = {**message, "headers": [*message["headers"], *extra]}
            await send(message)

        # Read the body here, so the limit holds whatever Content-Length says.
        limit = MAX_FILE if scope["path"] == "/api/v1/imports" else MAX_BODY
        body, more = bytearray(), scope["method"] in ("POST", "PUT", "PATCH", "DELETE")
        buffered = more
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > limit:
                error = RowproofError(413, "too_large", "Files are limited to 1 MB." if limit > MAX_BODY else "Requests are limited to 8 KB.")
                await JSONResponse(error.envelope(), 413)(scope, receive, with_headers)
                return

        async def replay_body() -> Message:
            nonlocal buffered
            if buffered:
                buffered = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay_body, with_headers)


def _coordinator(request: Request) -> Coordinator:
    return request.app.state.coordinator


Runs = Annotated[Coordinator, Depends(_coordinator)]


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def reader(request: Request) -> Session:
    """Identify the caller. Without a valid cookie they simply own nothing."""
    token = request.cookies.get(COOKIE, "")
    return Session(session_hash(token if TOKEN.match(token) else secrets.token_urlsafe(32)), _ip(request))


def writer(request: Request, response: Response) -> Session:
    """As reader, but refuses cross-site requests and starts a session when there is none."""
    origin, site = request.headers.get("origin"), request.headers.get("sec-fetch-site")
    settings: Settings = request.app.state.settings
    if origin is not None:
        parsed = urlsplit(origin)
        # Behind a TLS proxy this process sees plain http, so the request's own scheme proves nothing.
        # Where cookies are https-only, a plain http page on the same host is another site.
        secure = parsed.scheme == "https" or not settings.cookie_secure or parsed.hostname in ("localhost", "127.0.0.1")
        same = parsed.netloc.lower() == request.headers.get("host", "").lower() and secure and site in (None, "same-origin")
        if not same and origin.rstrip("/") not in settings.allowed_origins:
            raise RowproofError(403, "cross_origin", "This request came from another site.")
    elif site not in (None, "same-origin", "none"):
        raise RowproofError(403, "cross_origin", "This request came from another site.")
    token = request.cookies.get(COOKIE, "")
    if not TOKEN.match(token):
        token = secrets.token_urlsafe(32)
        response.set_cookie(COOKIE, token, max_age=settings.run_ttl_hours * 3600, httponly=True, secure=settings.cookie_secure,
                            samesite="strict", path="/api")
    return Session(session_hash(token), _ip(request))


Reader, Writer = Annotated[Session, Depends(reader)], Annotated[Session, Depends(writer)]
ERRORS = {code: {"model": out.ErrorOut} for code in (400, 403, 404, 409, 410, 413, 422, 429, 503)}
api = APIRouter(prefix="/api/v1", responses=ERRORS)  # type: ignore[arg-type]


def _accepted(run: dict) -> dict:
    return {"run_id": run["id"], "parent_id": run["parent_id"], "revision": run["revision"], "state": run["state"],
            "events_url": f"/api/v1/runs/{run['id']}/events"}


@api.get("/datasets", response_model=out.DatasetList)
async def datasets(runs: Runs) -> dict:
    return {"datasets": [present.dataset_summary(d) for d in runs.catalog.datasets.values()],
            "unavailable": [{"id": k, "reason": v} for k, v in runs.catalog.unavailable.items()], "live_available": runs.nexus.available}


@api.post("/snapshots", response_model=out.SnapshotOut, status_code=201)
async def create_snapshot(body: SnapshotRequest, session: Writer, runs: Runs, response: Response) -> dict:
    if body.validate_only:
        response.status_code = 200
    return runs.create_snapshot(session, body.table, body.metadata, validate_only=body.validate_only)


@api.post("/imports", response_model=out.ImportOut, status_code=201, openapi_extra={"requestBody": {"required": True, "content": {
    "application/octet-stream": {"schema": {"type": "string", "format": "binary", "description": "The CSV, TSV or XLSX file itself, up to 1 MB"}}}}})
async def open_import(request: Request, session: Writer, runs: Runs) -> dict:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise RowproofError(422, "wrong_content_type", "Send the file itself as application/octet-stream.")
    return await runs.open_import(session, await request.body())


@api.post("/imports/{import_id}/view", response_model=out.ImportView)
async def view_import(import_id: str, body: ImportViewRequest, session: Writer, runs: Runs) -> dict:
    return runs.view_import(session, import_id, body.sheet, body.header_row)


@api.post("/imports/{import_id}/suggest", response_model=out.ColumnSuggestion)
async def suggest_columns(import_id: str, body: SuggestRequest, session: Writer, runs: Runs) -> dict:
    return await runs.suggest_columns(session, import_id, body.sheet, body.header_row)


@api.post("/imports/{import_id}/match", response_model=out.RateMatch)
async def match_rate(import_id: str, body: MatchRequest, session: Writer, runs: Runs) -> dict:
    return await runs.match_rate(session, import_id, body.sheet, body.header_row, body.question, body.send_question_to_nexus)


@api.post("/imports/{import_id}/snapshot", response_model=out.SnapshotOut, response_model_by_alias=True, status_code=201)
async def confirm_import(import_id: str, body: ConfirmRequest, session: Writer, runs: Runs, response: Response) -> dict:
    if body.validate_only:
        response.status_code = 200
    return runs.confirm_import(session, import_id, sheet=body.sheet, header_row=body.header_row, columns=body.columns.model_dump(),
                               skip_rows=body.skip_rows, metadata=body.metadata, validate_only=body.validate_only)


@api.delete("/imports/{import_id}", status_code=204)
async def close_import(import_id: str, session: Writer, runs: Runs) -> None:
    runs.close_import(session, import_id)


@api.get("/snapshots/{snapshot_id}", response_model=out.SnapshotDetails, response_model_by_alias=True)
async def get_snapshot(snapshot_id: str, session: Reader, runs: Runs) -> dict:
    return runs.snapshot_details(session, snapshot_id)


@api.delete("/snapshots/{snapshot_id}", status_code=204)
async def delete_snapshot(snapshot_id: str, session: Writer, runs: Runs) -> None:
    runs.delete_snapshot(session, snapshot_id)


@api.post("/preview", response_model=out.InterpretationOut)
async def preview(body: PreviewRequest, session: Writer, runs: Runs) -> dict:
    return runs.preview(session, body.claim, body.dataset_id, body.snapshot_id)


@api.post("/runs", response_model=out.RunAccepted, status_code=202)
async def create_run(body: RunRequest, session: Writer, runs: Runs) -> dict:
    return _accepted(runs.create_run(
        session, dataset_id=body.dataset_id, snapshot_id=body.snapshot_id, claim=body.claim, plan=body.plan, mode=body.mode,
        request_id=body.client_request_id.lower(), parent_id=body.parent_run_id, nexus_opt_in=body.interpret_with_nexus))


@api.get("/runs/{run_id}", response_model=out.RunOut, response_model_by_alias=True)
async def get_run(run_id: str, session: Reader, runs: Runs) -> dict:
    return await runs.snapshot_of(session, run_id)


@api.get("/runs/{run_id}/events", response_class=StreamingResponse, responses={200: {"content": {"text/event-stream": {}}}})
async def get_events(run_id: str, session: Reader, runs: Runs, last_event_id: Annotated[str | None, Header()] = None,
                     after: Annotated[int, Query(ge=0)] = 0) -> StreamingResponse:
    runs.owned_run(session, run_id)
    if last_event_id and re.fullmatch(r"\d{1,9}", last_event_id):
        after = int(last_event_id)
    return StreamingResponse(runs.broker.stream(run_id, after), media_type="text/event-stream",
                             headers={"cache-control": "no-cache, no-transform", "x-accel-buffering": "no"})


@api.post("/runs/{run_id}/resolve", response_model=out.RunAccepted, status_code=202)
async def resolve(run_id: str, body: ResolveRequest, session: Writer, runs: Runs) -> dict:
    return _accepted(runs.resolve(session, run_id, body.choice_id))


@api.post("/runs/{run_id}/challenge", response_model=out.RunAccepted, status_code=202)
async def challenge(run_id: str, body: ChallengeRequest, session: Writer, runs: Runs) -> dict:
    return _accepted(runs.challenge(session, run_id, expected_revision=body.expected_revision, objection=body.objection,
                                    change=body.change, mode=body.mode, request_id=body.client_request_id.lower()))


@api.post("/runs/{run_id}/repairs", response_model=out.RepairsOut, response_model_by_alias=True)
async def repairs(run_id: str, body: RepairRequest, session: Writer, runs: Runs) -> dict:
    return await runs.repairs(session, run_id, body.expected_revision, body.mode)


@api.post("/runs/{run_id}/recheck", response_model=out.RecheckOut)
async def recheck(run_id: str, body: RecheckRequest, session: Writer, runs: Runs) -> dict:
    return await runs.recheck(session, run_id, body.expected_revision, body.candidate_id)


@api.get("/runs/{run_id}/scenarios/{scenario_id}", response_model=out.ScenarioOut)
async def saved_scenario(run_id: str, scenario_id: str, session: Reader, runs: Runs) -> dict:
    return await runs.saved_scenario(session, run_id, scenario_id)


@api.post("/runs/{run_id}/scenarios", response_model=out.ScenarioOut)
async def scenarios(run_id: str, body: ScenarioRequest, session: Writer, runs: Runs) -> dict:
    return await runs.scenario(session, run_id, body.expected_revision, body.scenario)


@api.get("/runs/{run_id}/facts/{fact_id}", response_model=out.FactDetail, responses={200: {"content": {"text/csv": {}}}})
async def fact(run_id: str, fact_id: str, session: Reader, runs: Runs, scenario_id: Annotated[str | None, Query(max_length=40)] = None,
               format: Literal["json", "csv"] = "json") -> object:
    detail = await runs.fact(session, run_id, fact_id, scenario_id)
    if format == "json":
        return detail
    buffer, columns = io.StringIO(), detail["rows"]["columns"]
    sheet = csv.writer(buffer)
    sheet.writerow(columns)
    for row in detail["rows"]["included"]:
        sheet.writerow([_cell(row[c]) for c in columns])
    return Response(buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"content-disposition": 'attachment; filename="rowproof-records.csv"'})


def _cell(value: object) -> object:
    """Stop a spreadsheet from running a label as a formula."""
    return f"'{value}" if isinstance(value, str) and value[:1] in (*FORMULA_PREFIXES, "\t", "\r") else value


@api.post("/runs/{run_id}/replay", response_model=out.ReplayOut)
async def replay(run_id: str, session: Writer, runs: Runs, body: ReplayRequest | None = None) -> dict:
    return await runs.replay(session, run_id, body.scenario_id if body else None)


@api.post("/runs/{run_id}/report", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
async def editorial_report(run_id: str, body: EditorialReportRequest, session: Writer, runs: Runs) -> Response:
    content = await runs.editorial_pdf(session, run_id, body.expected_revision, body.candidate_id, body.scenario_id)
    return Response(content, media_type="application/pdf", headers={"content-disposition": 'attachment; filename="rowproof-report.pdf"'})


@api.get("/runs/{run_id}/bundle", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
async def bundle(run_id: str, session: Reader, runs: Runs, scenario_id: Annotated[str | None, Query(max_length=40)] = None) -> Response:
    built = await runs.bundle(session, run_id, scenario_id)
    return Response(built.zip_bytes(), media_type="application/zip", headers={"content-disposition": f'attachment; filename="{built.filename}"'})


@api.post("/runs/{run_id}/cancel", response_model=out.RunAccepted)
async def cancel(run_id: str, session: Writer, runs: Runs) -> dict:
    return _accepted(runs.cancel(session, run_id))


@api.get("/healthz", response_model=out.Health)
async def healthz(runs: Runs, response: Response) -> dict:
    catalog = runs.catalog
    status = "unavailable" if not catalog.datasets else "degraded" if catalog.unavailable else "ok"
    if status == "unavailable":
        response.status_code = 503
    return {"status": status, "engine_version": ENGINE_VERSION, "live": "available" if runs.nexus.available else "unavailable",
            "datasets": {**dict.fromkeys(catalog.datasets, "ready"), **dict.fromkeys(catalog.unavailable, "unavailable")}}


def _error(exc: RowproofError) -> JSONResponse:
    headers = {"retry-after": str(exc.retry_after)} if exc.retry_after else None
    return JSONResponse(exc.envelope(), exc.status, headers=headers)


def create_app(settings: Settings | None = None, *, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = Store(settings.state_dir / "rowproof.sqlite3")
        nexus = NexusClient(settings, store, transport)
        coordinator = Coordinator(settings, Catalog.load(settings.data_dir), store, nexus)
        coordinator.recover()
        app.state.coordinator = coordinator
        sweeper = asyncio.create_task(coordinator.expire_forever())
        try:
            yield
        finally:
            sweeper.cancel()
            await coordinator.close()
            await nexus.close()
            store.close()

    app = FastAPI(title="Rowproof API", version=ENGINE_VERSION, lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url="/api/v1/openapi.json")
    app.state.settings = settings
    app.add_middleware(Guard)

    @app.exception_handler(RowproofError)
    async def known(_: Request, exc: RowproofError) -> JSONResponse:
        return _error(exc)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        malformed = any(e["type"] == "json_invalid" for e in exc.errors())
        # Field names and rules only. Echoing the input would put a claim or a table into logs.
        details = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()[:10]]
        if malformed:
            return _error(RowproofError(400, "malformed", "The request is not valid JSON."))
        return _error(RowproofError(422, "invalid_request", "Some fields are missing or not allowed.", details=details))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        codes = {404: ("not_found", "No such page."), 405: ("method_not_allowed", "That method is not supported here.")}
        code, message = codes.get(exc.status_code, ("error", "The request could not be completed."))
        return _error(RowproofError(exc.status_code, code, message))

    @app.exception_handler(Exception)
    async def unexpected(_: Request, __: Exception) -> JSONResponse:
        return _error(RowproofError(500, "internal_error", "Something went wrong on our side.", retryable=True))

    app.include_router(api)
    app.include_router(study.router(reader, writer))

    @app.get("/{path:path}", include_in_schema=False)
    async def web(path: str) -> Response:
        """The built client, when there is one. Unknown paths get index.html for client-side routing."""
        root = settings.web_dir.resolve()
        if path.startswith("api/") or not (root / "index.html").is_file():
            raise HTTPException(404)
        target = (root / path).resolve()
        if target.is_relative_to(root) and target.is_file():
            hashed = path.startswith("assets/")
            return FileResponse(target, headers={"cache-control": "public, max-age=31536000, immutable" if hashed else "no-cache"})
        return FileResponse(root / "index.html", headers={"cache-control": "no-cache"})

    return app


def openapi_json() -> str:
    return json.dumps(create_app(Settings()).openapi(), indent=1, sort_keys=True) + "\n"
