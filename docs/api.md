# API guide for the web client

Base path `/api/v1`. The exact shapes are in [openapi.json](openapi.json). Generate types from it:

```bash
npx openapi-typescript docs/openapi.json -o apps/web/src/api.d.ts
```

A test fails if that file is out of date. Run `make openapi` after changing the API.

## Running it beside a dev server

`make dev` serves the API on port 8000. Proxy `/api` from the web dev server to it, so the session cookie stays same-origin. If the proxy rewrites `Host`, set `ALLOWED_ORIGIN=http://localhost:5173` in `.env`. Vite needs no special setting for event streams.

In production the API serves the built client from `apps/web/dist`. The content policy allows only same-origin scripts, so inline `<script>` tags will not run. Bundle fonts locally.

## One investigation

1. `GET /datasets` fills the pickers, example claims, source notes and units. `live_available` says whether Nexus can be used.
2. `POST /runs` with one of `dataset_id` or `snapshot_id`, one of `claim` or `plan`, and a new UUID as `client_request_id`. It returns 202 with `run_id` and `events_url`. Sending the same UUID again returns the same run.
3. Open `EventSource(events_url)`. Use each event to show progress, then `GET /runs/{id}` for the full state. Browsers resend the last sequence number when they reconnect. Polling `GET /runs/{id}` also works.
4. If the state is `awaiting_choice`, show `issues` and `choices`, then `POST /runs/{id}/resolve` with a `choice_id`. Nothing is calculated before that. `choices` can be empty, in which case the person needs to rewrite the claim.
5. When the state is `complete` or `partial`, render `result`.

| Event | Use |
|---|---|
| `run.accepted` | Show the workspace |
| `model.started`, `model.finished` | One real Nexus attempt sequence. Never sent for structured work |
| `plan.ready` | Show the editable fields and `normalized_claim` |
| `choice.required` | Show the question |
| `baseline.ready` | First numbers, with their fact IDs |
| `check.completed`, `check.skipped`, `check.failed` | Fill in one check |
| `narrative.ready` | Headline and qualification |
| `run.finished` | Last event. The stream closes |

States: `accepted`, `interpreting`, `awaiting_choice`, `computing`, `complete`, `partial`, `cancelled`, `failed`.

## Rendering rules

- Show `display` exactly as sent. `approx` is only for chart positions. Do not round or recompute it.
- Every number comes as `{fact_id, display, approx}`. Clicking it opens `GET /runs/{id}/facts/{fact_id}`, with `scenario_id` when a scenario is showing. Add `format=csv` for the source rows.
- `facts` is keyed by ID. An absent ID means the value is undefined. Show the reason, not a zero.
- `provider.status` is `live`, `degraded` or `not_used`. When degraded, say so and use `reason`. Never describe a degraded or structured run as a Nexus result.
- `trace[].returned` is null when the provider did not name a model. Show `trace[].detail.label`.
- `bindings` are character spans in the submitted text. They are kept in memory, so they are empty after a restart.
- `claim.possibility` answers "could it happen?" questions only. It is null for every other scope, including "under every mix". Use `headline` for those.
- `issues` messages may quote the claim, so they are kept in memory. After a restart only the codes remain.
- All labels are untrusted text. Render them as text, never as HTML.

## Actions on a finished run

Each takes `expected_revision`, which is the `revision` of the run on screen.

| Action | Request | Notes |
|---|---|---|
| Switch the mix | `POST /scenarios` with `scenario.kind`: `observed`, `pooled`, `equal`, `floor`, `endpoint`, `omission` | Does not change the claim or the run |
| Challenge | `POST /challenge` with `objection` text or one `change` | Creates a child run with the next revision |
| Edit the claim | `POST /runs` with `parent_run_id` | Same dataset only. Supersedes the parent, whose corrections stop working |
| Suggest corrections | `POST /repairs` | Over the live limit it still answers, with `selection.reason` set to `rate_limited`. Where `scope_change` is true, say so before the person accepts |
| Accept a correction | `POST /recheck` with `candidate_id` | Enable copy only when `checked` is true |
| Replay | `POST /replay` | Compares a fresh calculation and the independent verifier |
| Download | `GET /bundle` | ZIP |
| Cancel | `POST /cancel` | Late model replies are dropped |

Shares travel as exact fractions: `{"numerator": "1", "denominator": "20"}` is 5%.

Two things a client can get wrong:

- A claim with a stated size, such as "20% lower", cannot be turned into a shared-mix question silently. The API answers `magnitude_would_be_dropped`. Ask, then resend with `drop_magnitude: true`.
- Counts have no shared mix. `result.bounds` is null for count claims.

## Pasted tables

`POST /snapshots` with `table` (CSV or TSV text, header `group,stratum,events,total`) and `metadata`. Send `validate_only: true` for the preview and show `disclosure` before saving. Errors arrive as `details`, each with a `line`. `line_map` links a row ID to its line in the pasted text.

Runs on a pasted table default to structured mode. To let Nexus read the typed claim, send both `mode: "live"` and `interpret_with_nexus: true`, after explicit consent.

Saving a changed table makes older runs read-only. `DELETE /snapshots/{id}` removes the table, its runs and their evidence.

## Errors

```json
{"error": {"code": "stale_revision", "message": "…", "retryable": false, "choices": null, "details": null}}
```

| Status | Meaning |
|---|---|
| 400, 413 | Not valid JSON, or over 8 KB |
| 403 | Request came from another site |
| 404 | Unknown, or owned by another session |
| 409 | Out of date: refetch the run |
| 410 | Expired. The downloaded bundle is the lasting copy |
| 422 | Not supported. Show the message |
| 429 | Wait for `Retry-After`. `investigation_active` includes the active `run_id` in `details` |
| 503 | That dataset failed its integrity check |
