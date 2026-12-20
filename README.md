# Rowproof

**A headline can be true and still be misleading.**

[See the airline reversal](https://userowproof.xyz/) · [Check your own claim](https://userowproof.xyz/check) · [Upload a spreadsheet](https://userowproof.xyz/import) · [Verify an evidence ZIP](https://userowproof.xyz/verify) · [Four-minute demo guide](docs/demo.md)

America West had **10.89%** of flights delayed, Alaska **13.27%**. Yet Alaska had the lower delay rate at **every one of five airports**. Would you run the headline? Give both airlines the same mix of airports and the gap changes from −2.38 to +6.58 percentage points.

Rowproof checks a draft against the rows, shows why the ranking changes and gives the editor a sourced sentence. A colleague can verify the evidence ZIP offline.

**Try one objection.** Open the airline reversal. Check **Ask Nexus to interpret this follow-up**, ask “What if we benched Phoenix and kept all the other flights together?” and choose **Test objection**. In our [live check](docs/checks/production-reader.json) the rules offered no reading. Nexus proposed excluding Phoenix. After we confirmed, America West’s delay rate was 18.88% against Alaska’s 13.81%. [See the two interpretations](docs/screenshots/phoenix-followup.png).

**One sheet, two answers.** [Try the synthetic returns log](https://userowproof.xyz/import?example=returns). Preview the table and choose **Try fixed rules**. Pine has a higher return rate per parcel sent, 10% against 8%. Choose **Only delivered parcels**, then **Ask Nexus if needed**. Check that the denominator changed to parcels delivered. Now Cedar has the higher rate, 16% against 11.11%. You can also choose **Use exact headings** and run fixed rules. You confirm the formula before the investigation runs. [See both calculations](docs/screenshots/production-rates.png) or [inspect the live mapping and verified correction](docs/checks/production-rates.json).

**What did the model add?** On [24 frozen spreadsheet questions](https://userowproof.xyz/evaluation), Rowproof with Nexus completed **18/18 clear checks** versus **2/18** for the original conservative rules. Direct Nexus with the same local checks tied Rowproof at **23/24 overall**. All three model approaches guessed the same ambiguous denominator. The app now asks the editor to choose. Stronger rules reached 7/18 on those known cases. [Read the failure and the offline retest](docs/sheet-evaluation.md) or run `make sheets` with no credentials.

![A change in the airport mix shifts the gap across zero, with the observed and equal weights alongside the result.](docs/screenshots/1440-equal.png)

## Try the workflow

1. Open the [homepage](https://userowproof.xyz/) and choose **See the airline reversal**. Select **10.89%** to inspect the counts.
2. Choose **Equal mix**. Watch the two shares for Phoenix move to 20%. The rates within airports stay fixed. This describes a different mix of flights and cannot explain what caused a delay.
3. Choose **Review correction** and **Review wording**. Read the highlighted changes against the original comparison. Choose **Apply and recheck** to copy the sourced sentence or inspect the facts behind each clause.
4. Choose **Download PDF** and **Save evidence ZIP**. The [editor’s PDF](docs/checks/airline-review.pdf) separates the original result from your scenario. Send both files to a colleague who can [check the ZIP offline](#verify-a-bundle) and compare the identifiers.
5. Return to the homepage and choose **Compare Delta and Southwest**. Delta’s lower late-arrival rate holds overall and at all eight selected airports. The same checks can confirm a headline as well as qualify it.

[Desktop result](docs/screenshots/1440-observed.png) · [Weights at every airport](docs/screenshots/weights.png) · [Mobile result](docs/screenshots/390-observed.png) · [Mobile comparison](docs/screenshots/390-equal.png) · [Checked wording](docs/screenshots/checked.png)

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

Open the [homepage](http://127.0.0.1:8000/) and select **See the airline reversal**, or go straight to the [claim editor](http://127.0.0.1:8000/check). From the editor, click **Investigate** to check the sample. Select **Equal mix** to compare both airlines at the same airports with equal weights. The client uses fixed rules by default. When a server key is configured, you can opt into Nexus before submitting.

For hot reload, keep `make dev` running on port 8000 and run `npm --prefix apps/web run dev` in another terminal. Vite proxies `/api` to the same local service.

The generated illustrations and logo are included. To rebuild them, install a C++17 compiler, pkg-config, libwebp and FFmpeg with libx264, then run `npm --prefix apps/web run art` before building the client.

**Try the complete path** · Select **Explore why** and **Exclude Phoenix**. Use **Continue without Phoenix** to keep the four-airport population, or **Reset** to return to all five. Under **All shared mixes** choose **10% minimum**. For all five airports the gap stays between +4.66 and +9.23 points. Open a number for its counts. Select **Review wording**, **Apply and recheck**, then **Copy sourced sentence**. **Download evidence** saves the current scenario and the checked wording for the original selection. **Verify evidence** checks the current bundle.

To review an interpretation before computing, select **Preview interpretation**. **Build a comparison** lets you specify the two groups, measure, direction, scope, filters and optional size directly. A new edit preserves the earlier investigation as read-only. The studio introduction is at [About](http://127.0.0.1:8000/about).

## Use your own table

Choose **Try passenger workbook** on the [import page](https://userowproof.xyz/import) to inspect a [real Excel table](docs/passengers.md) or use your own counts for two groups split into the same categories. Paste it or open a CSV, TSV or XLSX file. Rowproof suggests which column is which, and nothing is used until you confirm. It keeps the address of every cell it read, refuses formulas and percentages, and tells you which cell to fix.

Use public, non-sensitive counts only. Uploaded data reaches this server. An open preview expires after 15 minutes. Saved tables and runs expire within 24 hours. **Edit table** makes an editable copy with a new file fingerprint. **Delete table** removes that snapshot and its runs.

The [practice files](examples) contain synthetic counts. Select **Use synthetic example**, **Preview table**, **Confirm and use table** and **Investigate**. A leads overall, 76.67% to 28.33%. With equal shares B leads 55% to 50%. **Find tipping point** gives the exact tie at 29/32 along this path. Change A/New to 4 out of 20 and the constant gap disappears. A value of 21 out of 20 must be rejected.

## Verify a bundle

Open [Verify](https://userowproof.xyz/verify) in a separate tab. Wait for **Ready for offline use**. You can disconnect now. Choose the ZIP or drop it into the tab. The browser uses the verifier served by Rowproof and keeps the archive on the device. Compare the checked wording and the three codes with the PDF. Selection identifies the chosen calculation, Analysis identifies the result and Wording identifies the editorial evidence. A match establishes consistency with the included counts. Check the source separately.

For a standalone check without the site, review the downloaded verifier before executing it. Extract the ZIP, open its folder and use Python 3.11+ with no external packages.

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

The [current reader](apps/api/rowproof/nexus/editor.py) interprets opted-in claims and objections, selects among checked corrections and suggests columns with separate consent. [Rate matching](apps/api/rowproof/rate_question.py) tries local rules first. When you ask for model help it shares the question, headings and cell types only if needed. Check the selected header row and keep private details out. Relevant wording, category labels, schema or summaries can leave the server. Original tables stay on the server. Every proposed change is validated. Fixed rules remain available when a call fails. The server computes the numbers with DuckDB and exact fractions. SQLite keeps session-scoped state. No inference runs on page load.

Keep the key server-side. Configure `DAILY_CALL_LIMIT` and set `LIVE_ENABLED=false` to disable inference. The smoke command uses an isolated state directory with a ceiling of three requests including retries. Repeating it creates a new allowance. A pass requires live interpretation, challenge and correction, followed by local clause checks and independent replay. The command stops after an access denial.

## Data

| Dataset | Source | Licence and steps |
|---|---|---|
| Airline delays at five airports | Historical teaching table | [airlines](data/airlines/LICENSE.md) |
| Southwest and Delta, October 2026 | US Bureau of Transportation Statistics, all 623,037 flights counted two ways | [carriers](data/carriers/LICENSE.md), [selection rule](data/carriers/SELECTION.md) |
| Berkeley admissions, 1973 | R `datasets` | [admissions](data/admissions/LICENSE.md) |
| Titanic passengers, 1912 | R datasets, crew excluded, uploaded as Excel | [Rebuild the six rows](docs/passengers.md) |
| Campaign example | **Synthetic.** Invented for this project | [campaign](data/campaign/LICENSE.md) |

The October 2026 airports were picked by a rule committed before the file was opened. Delta had the lower late-arrival rate at all eight, so Rowproof reports it as stable. "Delta had fewer late flights" (3,394 against 14,574) is also true, but Southwest flew far more from these airports, so the rate is the fairer figure: 12.21% against 31.46%.

## What we measured

**Can the checker catch a bad claim without blocking a good one?** On [18 frozen examples](docs/evidence-brief.md), all four workflows accepted all six supported claims. Among the other 12, direct Nexus approved three, a structured prompt approved two and Rowproof approved none, with or without Nexus. The three differences involved a percentage, an ambiguous measure and a missing comparison group.

In fresh automated sessions the airport exception appeared in [3.76 seconds on desktop](docs/checks/93fba7c-1440.json) and [3.05 seconds at phone width](docs/checks/93fba7c-390.json). Those timings include loading the site and exclude reading or deliberation.

| Test | Finding |
|---|---|
| [Spreadsheet intent](docs/sheet-evaluation.md) · [Raw decisions](evaluation/sheets/observations.json) | 70 actual requests, 31,299 tokens. Rules 8/24 decisions, assisted and direct 23/24, structured 22/24. Correct pauses count separately from completed checks. All 47 subgroup comparisons matched in a subsequent audit. |
| [Four approaches](docs/four-way.md) · [Browse each task](https://userowproof.xyz/evaluation) | With at most one scripted selection, rules completed 9/20, Rowproof with Nexus 12/20, direct Nexus 15/20 and structured prompting 14/20. Both prompt baselines gave two unsupported answers. On ten different tasks the scores were 7, 8, 8 and 8. Without a local count veto on Q28, the assisted product scores 7. |
| [Paired reader audit](docs/reader-audit.md) | On an earlier set Nexus improved five of 16 clear requests after one selection. Updating the rules erased that gap on the same questions. |
| [Live comparison](docs/evaluation.md) · [Raw results](evaluation/results/challenge-live.json) | On 18 new team-authored synthetic cases, direct Nexus Auto and a structured prompt each passed 15. Rowproof with Auto passed 18, including two recoveries and three invalid tables stopped before inference. Fixed rules alone also passed 18. |
| [Reused regression cases](evaluation/README.md) | 100/100 after fixing two warning-priority misses. All 75 checked corrections replayed. Zero false reassurances among 45 misleading claims. |
| [Wording and objections](docs/reader-comparison.md) | On eight clear prompts both readers answered 1/8 correctly on the first turn. With one answer-key selection, fixed rules reached 3/8 and Nexus Auto reached 6/8. Both withheld answers on 4/4 other prompts. After fixes, the fixed reader reached 5/8 on those known examples. Only the earlier run was paired. |
| [Timing and routing](docs/benchmarks.md) | In [100 warm local HTTP runs](docs/checks/93fba7c-loopback.json) the median to the last check was 31.5 ms and p95 was 61.4 ms. The earlier 18-case live workflow median was 1.24 seconds. Actual billing is unknown. |
| [Balanced browser comparison](evaluation/paired_study/README.md) | Both workflows correctly approved 30/30 supported drafts and rejected 30/30 misleading ones. The scripted calculator reached a correct sentence faster in 58/60 pairs. The updated Rowproof warning caught 12/12 separately tested conflicts. |
| [Automated browser retest](evaluation/study_preview/README.md) | All nine browser and screen combinations flagged 21 events out of 20 at C3 and dropped the outdated conclusion after repair. On the airline example, median time to a rechecked, copyable correction was 1.098 s locally. The [first attempt](evaluation/study_preview/first-attempt.txt) hit a server rate limit. The retest isolated each configuration. |
| [Editor study](docs/study/README.md) | Among seven sessions across three builds on 20 December, only [one build](https://userowproof.xyz/study/results?build=da04ba9621e20e5a) met the reporting threshold. Rowproof had 1/5 fully correct, sourced answers versus 0/5 with the usual tool. More Rowproof answers identified every category leader (4/5 vs 2/5). Fewer had the right publication decision (4/5 vs 5/5). No pair qualified for a time comparison. |

In the 18-case test both prompting approaches accepted a comparison missing a named group. Rowproof asked which group the writer meant. That safeguard also works offline. Nexus can map an editor’s phrasing to an explicit plan without making the editor fill out each field, then interpret a follow-up or select a validated correction. [An actual three-step trace](docs/checks/nexus-live-sequence.json) shows the returned models. A proposed plan never decides the arithmetic.

To rescore the saved comparison without spending credits, run `uv run python evaluation/challenge.py --rescore evaluation/results/challenge-live.json`. The [evaluation instructions](evaluation/README.md#dispatch-comparison) separate the offline checks from a new paid run.

## Test it

| Command | Does |
|---|---|
| `make compare` and `make audit-readers` | Regrade the two four-way runs and earlier reader pairs offline |
| `make test` | Python lint and backend tests, offline |
| `npm --prefix apps/web run lint` and `npm --prefix apps/web run typecheck` | Client static checks |
| `npm --prefix apps/web test` | Browser checks against a separate local API process with live calls disabled. Build the client first and run `cd apps/web && npx playwright install chromium` once, or set `PW_CHANNEL=chrome` for installed Chrome |
| `PW_CHANNEL=chrome uv run --frozen python evaluation/study_preview/run.py` | Run [browser checks](evaluation/study_preview/browser-checks.json) on the study preview after building the client. Five workflows run at three screen widths on an isolated local server. |
| `python3 evaluation/study_preview/audit_matrix.py` | Recompute [63 automated checks](evaluation/study_preview/matrix.json) offline. [Generate an interactive report or repeat the run](evaluation/study_preview/README.md#inspect-the-saved-measurements). |
| `make verify-data` | Checks the bundled data against its sources and fingerprints |
| `make e2e` | Starts the real server, checks a claim and a messy spreadsheet, and verifies the bundle with networking off |
| `make eval` | The 100 frozen cases |
| `uv run pytest -q evaluation` and `uv run python evaluation/audit_copy.py` | Harness tests, citations and replay |
| `make bench` | Local timings |
| `make sheets` | Regrade the 96 recorded decisions, both keys and displayed results without a provider key |
| `make replay-sheets` | Run the revised product on archived replies and check the subgroup evidence without new inference |
| `make smoke-live` | Up to three real Nexus calls. Requires approved credit |
| `make build` | Docker image |

Provider unit tests use labelled stubs. See [release evidence](docs/release-evidence.md) for the test environment, known failures and remaining release work.

## Read more

[API guide](docs/api.md) · [Method](docs/methodology.md) · [Limits](docs/limitations.md) · [Demo script](docs/demo.md) · [Release evidence](docs/release-evidence.md)

## Deploy

The non-root image serves the compiled client and API together. Run a single instance with one worker behind HTTPS, preserve Host, disable proxy buffering for event streams and keep secure cookies enabled in production. The platform can supply `PORT` and a server-side secret. The health check is `/api/v1/healthz`. Temporary storage can disappear on restart. Local Docker and HTTPS checks are documented in the [release record](docs/release-evidence.md). The [public service](https://userowproof.xyz/) uses HTTPS, one worker and a persistent state directory. Set the public call budget explicitly. Use a persistent volume for the [study](docs/study/README.md) and avoid changing builds during collection.

## AI assistance

The team’s original disclosure identifies Claude Code assistance with backend code, tests and documents. The web client, artwork programs, integration changes and verification work also used AI assistance. Runtime Nexus activity is measured separately.
