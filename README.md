# Rowproof

[Open Rowproof](https://userowproof.xyz/) · [Check a claim](https://userowproof.xyz/check)

Editors can check a comparison before publishing. Rowproof finds hidden reversals, suggests sourced wording and exports evidence anyone can verify offline.

**Would you publish “America West had a lower delay rate than Alaska overall”?** The historical counts support it. America West recorded 787 delays in 7,225 flights (10.89%) and Alaska recorded 501 in 3,775 (13.27%). Alaska had the lower rate at each of the five airports. Assigning each airport a fifth of both airlines’ flights moves the difference from −2.38 to +6.58 percentage points.

[Desktop result](docs/screenshots/1440-observed.png) · [Equal weights](docs/screenshots/1440-equal.png) · [Mobile result](docs/screenshots/390-observed.png) · [Mobile comparison](docs/screenshots/390-equal.png) · [Four-minute walkthrough](docs/demo.md)

## Run it

With Docker running, use these two commands.

```bash
make build
docker run --rm -p 127.0.0.1:8000:8000 -e COOKIE_SECURE=false -e LIVE_ENABLED=false rowproof
```

For a native development server, use [uv](https://docs.astral.sh/uv/) with Python 3.14 and Node 22.12+ with npm.

```bash
make setup
npm --prefix apps/web ci
npm --prefix apps/web run build
make dev
```

Open the [homepage](http://127.0.0.1:8000/) and select **Launch dashboard**, or go straight to the [claim editor](http://127.0.0.1:8000/check). Click **Investigate** to check the sample, then **Equal mix** to compare both airlines at the same airports with equal weights. The client uses fixed rules by default. When a server key is configured, you can opt into Nexus before submitting.

For hot reload, keep `make dev` running on port 8000 and run `npm --prefix apps/web run dev` in another terminal. Vite proxies `/api` to the same local service.

The generated illustrations and logo are included. To rebuild them, install a C++17 compiler, pkg-config, libwebp and FFmpeg with libx264, then run `npm --prefix apps/web run art` before building the client.

**Try the complete path** · Select **Explore why** and **Exclude Phoenix**. Use **Continue without Phoenix** to keep the four-airport population, or **Reset** to return to all five. Under **All shared mixes** choose **10% minimum**. For all five airports the gap stays between +4.66 and +9.23 points. Open a number for its counts. Select **Review wording**, **Apply and recheck**, then **Copy sourced sentence**. **Download evidence** saves the current scenario and the checked wording for the original selection. **Verify evidence** checks the current bundle.

To review an interpretation before computing, select **Preview interpretation**. **Build a comparison** lets you specify the two groups, measure, direction, scope, filters and optional size directly. A new edit preserves the earlier investigation as read-only. The studio introduction is at [About](http://127.0.0.1:8000/about).

## Use your own table

Two groups, one way of splitting them, and counts. Paste it or open a CSV, TSV or XLSX file. Rowproof suggests which column is which, and nothing is used until you confirm. It keeps the address of every cell it read, refuses formulas and percentages, and tells you which cell to fix.

Use public, non-sensitive counts only. Uploaded data reaches this server. An open preview expires after 15 minutes. Saved tables and runs expire within 24 hours. **Edit table** makes an editable copy with a new file fingerprint. **Delete table** removes that snapshot and its runs.

The [practice files](examples) contain synthetic counts. Select **Use synthetic example**, **Preview table**, **Confirm and use table** and **Investigate**. A leads overall, 76.67% to 28.33%. With equal shares B leads 55% to 50%. **Find tipping point** gives the exact tie at 29/32 along this path. Change A/New to 4 out of 20 and the constant gap disappears. A value of 21 out of 20 must be rejected.

## Verify a bundle

Review the downloaded verifier before executing it. Extract the ZIP, open its folder and use Python 3.11+ with no external packages.

```bash
python3 -I replay.py --verify
```

The [standalone verifier](apps/api/rowproof/export/replay.py) rebuilds facts, limits, verdicts and checked clauses. Exit 0 means a match, 1 a difference and 2 an unsupported or malformed bundle. This checks internal consistency. Verify source authenticity separately. The readable report and model trace are covered by checksums only.

For a local demonstration on macOS or a Linux machine supporting unprivileged network namespaces, run `uv run python scripts/check_demo_bundle.py path/to/bundle.zip`. It compares the verifier with this checkout, blocks networking, checks the original, then changes a count in a disposable copy and requires the verifier to reject it.

## How it works

```
claim → typed plan → exact calculation → checks → verdict → checked wording → evidence bundle
        Nexus or      fractions,                                              separate
        fixed rules   no model                                                offline verifier
```

| Path | Holds |
|---|---|
| [apps/web](apps/web) | React, Vite, generated TypeScript contracts and C++ artwork |
| [Calculation engine](apps/api/rowproof/engine) | Exact calculation, shared-mix limits, tipping point, verdicts, corrections |
| `apps/api/rowproof/language.py` | Fixed-rule claim reader, also the guard over model output |
| `apps/api/rowproof/imports.py` | CSV, TSV and XLSX reading and column suggestions |
| `apps/api/rowproof/nexus` | Prompts, provider client, reply validation |
| `apps/api/rowproof/export` | Evidence bundle and the independent offline verifier |
| `apps/api/rowproof/runs.py`, `main.py` | Investigations and HTTP |

## Model

Copy `.env.example` to `.env` and set `FIREWORKS_API_KEY` to a key from [Nexus API Keys](https://nexus.fireworks.ai/settings/api-keys). [Nexus and Fireworks Platform accounts are separate](https://docs.fireworks.ai/nexus/quickstart). A Platform key received HTTP 403 during our [access check](docs/release-evidence.md#nexus-access-retest). A Nexus key successfully interpreted the airline claim. Restart the server after changing the key. The server sends model ID `auto` to `https://api.fireworks.ai/inference/v1` and shows the model that answered when the provider names one.

Nexus can interpret opted-in claims and objections, select among checked corrections, and suggest columns with separate consent. Relevant wording, category labels, schema or summaries can leave the server. Original tables stay on the server. Every proposed change is validated. Fixed rules remain available when a call fails. The server computes the numbers with DuckDB and exact fractions. SQLite keeps session-scoped state. No inference runs on page load.

Keep the key server-side. Configure `DAILY_CALL_LIMIT` and set `LIVE_ENABLED=false` to disable inference. The smoke command uses an isolated state directory with a ceiling of three requests including retries. Repeating it creates a new allowance. A pass requires live interpretation, challenge and correction, followed by local clause checks and independent replay. The command stops after an access denial.

## Data

| Dataset | Source | Licence and steps |
|---|---|---|
| Airline delays at five airports | Historical teaching table | [airlines](data/airlines/LICENSE.md) |
| Southwest and Delta, October 2026 | US Bureau of Transportation Statistics, all 623,037 flights counted two ways | [carriers](data/carriers/LICENSE.md), [selection rule](data/carriers/SELECTION.md) |
| Berkeley admissions, 1973 | R `datasets` | [admissions](data/admissions/LICENSE.md) |
| Campaign example | **Synthetic.** Invented for this project | [campaign](data/campaign/LICENSE.md) |

The October 2026 airports were picked by a rule committed before the file was opened. Delta had the lower late-arrival rate at all eight, so Rowproof reports it as stable. "Delta had fewer late flights" (3,394 against 14,574) is also true, but Southwest flew far more from these airports, so the rate is the fairer figure: 12.21% against 31.46%.

## Measured so far

- [Frozen regression suite](docs/evaluation.md) · 100/100 verdicts, 98/100 fully correct, 0/45 false reassurances. Both misses concern warning priority. The cases were reused after development fixes. All 75 answerable cases passed a separate citation and replay audit.
- [Local HTTP benchmark](docs/benchmarks.md) · Median 18.4 ms, p95 29.1 ms to the final check in a 100-run pass. These times exclude browser rendering and provider calls.
- [Archived live evaluation](evaluation/README.md#with-nexus-20-cases) · On 20 cases a prior build scored 18 fully correct, the structured prompt 15 and the direct question 13. The latest three-arm comparison remains unrun.
- [Nexus Auto smoke test](docs/release-evidence.md#nexus-access-retest) · Three live calls validated interpretation, challenge and correction on the airline sample. Independent replay matched 148 facts and the corrected sentence contained two checked clauses.
- [Batch benchmark](docs/benchmarks.md) · The historical 3-pair live test measured 9.47 seconds sequentially versus 2.99 with four workers for eight independent claims. Individual median latency increased from 1.15 to 1.18 seconds. No verified dollar cost is available.
- [User study](docs/study/README.md) · Zero participants and attempts. Human time saved, comprehension and accuracy are unknown.

## Test it

| Command | Does |
|---|---|
| `make test` | Python lint and backend tests, offline |
| `npm --prefix apps/web run lint` and `npm --prefix apps/web run typecheck` | Client static checks |
| `npm --prefix apps/web test` | Browser checks against a separate local API process with live calls disabled. Build the client first and run `cd apps/web && npx playwright install chromium` once, or set `PW_CHANNEL=chrome` for installed Chrome |
| `make verify-data` | Checks the bundled data against its sources and fingerprints |
| `make e2e` | Starts the real server, checks a claim and a messy spreadsheet, and verifies the bundle with networking off |
| `make eval` | The 100 frozen cases |
| `uv run pytest -q evaluation` and `uv run python evaluation/audit_copy.py` | Harness tests, citations and replay |
| `make bench` | Local timings |
| `make smoke-live` | Up to three real Nexus calls. Requires approved credit |
| `make build` | Docker image |

Provider unit tests use labelled stubs. See [release evidence](docs/release-evidence.md) for the test environment, known failures and remaining release work.

## Read more

[API guide](docs/api.md) · [Method](docs/methodology.md) · [Limits](docs/limitations.md) · [Demo script](docs/demo.md) · [Release evidence](docs/release-evidence.md)

## Deploy

The non-root image serves the compiled client and API together. Run a single instance with one worker behind HTTPS, preserve Host, disable proxy buffering for event streams and keep secure cookies enabled in production. The platform can supply `PORT` and a server-side secret. The health check is `/api/v1/healthz`. Temporary storage can disappear on restart. Local Docker and HTTPS checks are documented in the [release record](docs/release-evidence.md). There is no public deployment from this work.

## AI assistance

The team’s original disclosure identifies Claude Code assistance with backend code, tests and documents. The web client, artwork programs, integration changes and verification work also used AI assistance. Runtime Nexus activity is measured separately. Each builder still needs to confirm their own development usage and private evidence.
