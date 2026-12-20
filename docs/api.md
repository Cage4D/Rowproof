# API guide for the web client

Base path `/api/v1`. The exact shapes are in [openapi.json](openapi.json). Generate types from it:

```bash
make openapi
npm --prefix apps/web run api
```

A test fails if that file is out of date. Run `make openapi` after changing the API.

## Running it beside a dev server

`make dev` serves the API on port 8000. Proxy `/api` from the web dev server to it, so the session cookie stays same-origin. If the proxy rewrites `Host`, set `ALLOWED_ORIGIN=http://localhost:5173` in `.env`. Vite needs no special setting for event streams.

In production the API serves the built client from `apps/web/dist`. The content policy allows only same-origin scripts, so inline `<script>` tags will not run. Bundle fonts locally.

## Preview and restore

`POST /preview` accepts a claim and one dataset or snapshot ID. It uses the local reader to return bindings, a draft plan or clarification options. It performs no analysis and creates no run. Confirm an edited plan through `POST /runs`. A prior run may be superseded only on the same data and snapshot.

`GET /snapshots/{id}` returns the confirmed table, original line map, provenance and active flag to its owning session. `GET /runs/{id}/scenarios/{scenario_id}` restores a saved comparison and checks its analysis digest. The browser stores opaque run, snapshot and scenario IDs within the tab. Typed drafts stay in memory.

`GET /runs/{id}` includes the parent claim, field changes, table currency and checked candidate ID. A new recheck or edit invalidates previous replay badges. `view.direction` and `bounds.constant` come from exact values. The scenario's `cached` field reports reuse of analysis.

## One investigation

1. `GET /datasets` fills the pickers, example claims, source notes and units. `live_available` means the server has a key and live mode enabled. This endpoint never contacts Nexus to test access.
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
- `credentials_rejected` means HTTP 401. Check the key. For `provider_access_denied` (HTTP 403), check that the account and key can use Nexus Auto. Neither response triggers a retry. Provider error bodies stay out of the trace.
- `trace[].returned` is null when the provider did not name a model. Show `trace[].detail.label`.
- `bindings` are character spans in the submitted text. They are kept in memory, so they are empty after a restart.
- `claim.possibility` answers "could it happen?" questions only. It is null for every other scope, including "under every mix". Use `headline` for those.
- `issues` messages may quote the claim, so they are kept in memory. After a restart only the codes remain.
- All labels are untrusted text. Render them as text, never as HTML.

## Actions on a finished run

Each takes `expected_revision`, which is the `revision` of the run on screen.

| Action | Request | Notes |
|---|---|---|
| Switch the mix | `POST /scenarios` with `scenario.kind`: `observed`, `pooled`, `equal`, `floor`, `endpoint`, `omission`, `weights`, `path` | Does not change the claim or the run |
| Challenge | `POST /challenge` with `objection` text or one `change` | Creates a child run with the next revision |
| Edit the claim | `POST /runs` with `parent_run_id` | Same dataset only. Supersedes the parent, whose corrections stop working |
| Suggest corrections | `POST /repairs` | Over the live limit it still answers, with `selection.reason` set to `rate_limited`. Where `scope_change` is true, say so before the person accepts |
| Accept a correction | `POST /recheck` with `candidate_id` | Enable copy only when `checked` is true |
| Print a checked revision | `POST /report` with `expected_revision`, `candidate_id` and optional `scenario_id` | Returns an `application/pdf` attachment after replay. A stale selection is refused. |
| Replay | `POST /replay` | Compares a fresh calculation and the independent verifier |
| Download | `GET /bundle` | ZIP |
| Cancel | `POST /cancel` | Late model replies are dropped |

`weights` takes `weights`, one exact share for each stratum `key`, totalling 1. Anything else is refused and never rescaled. `path` takes `target` (`equal`, `pooled`, or `custom` with `weights`) and `position` from 0 to 1. `result.tipping_point` then holds the first tie on that path. Send its `exact` value back as `position` to jump straight to it.

`result.stress_test` is six rows, always in the same order. Show `status` as written. The last row stays "Not yet verified" until `POST /replay` has run for that scenario.

`sourced_text` from `/recheck` is the sentence to copy. It carries the figures and the source.

A dataset whose `origin` is `synthetic` is invented. Label it wherever it appears.

Shares travel as exact fractions: `{"numerator": "1", "denominator": "20"}` is 5%.

Two things a client can get wrong:

- A claim with a stated size, such as "20% lower", cannot be turned into a shared-mix question silently. The API answers `magnitude_would_be_dropped`. Ask, then resend with `drop_magnitude: true`.
- Counts have no shared mix. `result.bounds` is null for count claims.

## Pasted tables

`POST /snapshots` with `table` (CSV or TSV text, header `group,stratum,events,total`) and `metadata`. Send `validate_only: true` for the preview and show `disclosure` before saving. Errors arrive as `details`, each with a `line`. `line_map` links a row ID to its line in the pasted text.

## Files

| Step | Request |
|---|---|
| Open | `POST /imports`, the file itself as the body, `Content-Type: application/octet-stream`, up to 1 MB |
| Change sheet or header row | `POST /imports/{id}/view` |
| Match a rate question | `POST /imports/{id}/match` with optional `sheet`, `header_row`, `question` (3–240 characters) and explicit boolean `send_question_to_nexus`. Fixed rules run first. A permitted unresolved question can trigger one Auto request with headings and cell types. Look for `reason`, `fixed`, `columns`, `trace` and the locally pooled `preview`. Multiple entries in `eligible_totals` require an explicit choice. This endpoint cannot confirm or persist a table. |
| Ask Nexus about headings | `POST /imports/{id}/suggest` with `send_headings_to_nexus: true`, after explicit consent. `sent` lists everything it was shown |
| Confirm | `POST /imports/{id}/snapshot` with `header_row`, `columns`, `skip_rows`, `metadata` and `confirmed: true`. Add `validate_only: true` to preview |
| Drop | `DELETE /imports/{id}` |

`view.suggestion` is a starting point and may leave a role empty. Let the person change every column. Problems name a `cell` such as `C3`. After an error the file stays open for 15 minutes, so the person can skip the row, or fix the file and open it again. A confirmed import gives a `snapshot_id`, used exactly like a pasted table.

## Runs on your own table

Runs on a pasted or imported table default to structured mode. To let Nexus read the typed claim, send both `mode: "live"` and `interpret_with_nexus: true`, after explicit consent.

Saving a changed table makes older runs read-only. `DELETE /snapshots/{id}` removes the table, its runs and their evidence.

## Errors

```json
{"error": {"code": "stale_revision", "message": "…", "retryable": false, "choices": null, "details": null}}
```

| Status | Meaning |
|---|---|
| 400, 413 | Not valid JSON, or over 8 KB (1 MB for a file) |
| 403 | Request came from another site |
| 404 | Unknown, or owned by another session |
| 409 | Out of date: refetch the run |
| 410 | Expired. The downloaded bundle is the lasting copy |
| 422 | Not supported. Show the message |
| 429 | Wait for `Retry-After`. `investigation_active` includes the active `run_id` in `details` |
| 503 | That dataset failed its integrity check |

## Editorial study

The [study router](../apps/api/rowproof/study.py) uses the same session and origin checks. The [OpenAPI contract](openapi.json) lists the state, enrollment, task, reflection, withdrawal and reporting operations under `/api/v1/study`. Rehearse only through [preview](https://userowproof.xyz/study/preview). Preview submissions carry `preview=true` and use an isolated memory store. The [protocol](study/README.md) explains the 30-day study retention, build fingerprint, reporting thresholds and separate anonymous export.
