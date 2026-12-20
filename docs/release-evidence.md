# Release evidence

**PARTIAL · 20 December 2026.** The structured workflow ran locally through Chrome, Docker and an HTTPS proxy. A separate API smoke test completed all three live Nexus Auto stages, checked both clauses and replayed 148 facts. Public deployment, current live benchmarks, independent evaluation of the remaining cases, participant outcomes and the human demo remain open.

The original measurements were taken on the working tree based on `3e77df5` before the changes were grouped into commits. The clean copy contained tracked and non-ignored working files, without Git metadata, local credentials, private reference documents, cached dependencies or prior state. The tested Docker image digest was `sha256:95bdaad6173aa5a509a95e2eb0342d69c3e0ce069cf0fc8ef4aeb1e8ecc0d080`. The client workspace chunk SHA-256 was `b895902b735bf30a33e5a24400863d3ef9ee49e89595f51850d88c03f5d7ef25`. Environment was Apple silicon, Python 3.14.4, Node 22 in Docker and installed Chrome in headless mode.

## Clean-clone verification

A fresh local clone of [`71af1c6`](https://github.com/Cage4D/Rowproof/commit/71af1c68f1885668068eec14ae8640bc1b38cac2) had no credentials or uncommitted product changes. With live inference disabled, `uv sync --frozen`, `make verify-data`, `make test` and `uv run pytest -q evaluation` verified four datasets and passed 413 backend tests and 12 evaluation tests. The [100-case report](../evaluation/results/offline-71af1c6.json) reproduced all verdicts and the same two first-warning misses. The client passed a clean npm install, lint, type checking, production build and 21 Chrome tests. Its workspace bundle matched the updated SHA-256 below. This retest ran on the same machine and made zero provider calls.

## Baseline and retest

The first browser visit found zero claim editors at the root. Equal mix showed +6.58 pp but a reload lost the adjustment. Six earlier browser tests passed despite these defects. An independent technical review reproduced a clarified negative draft under a positive verdict, ignored challenge sizes, stale replay status after rechecking, dropped exclusions, incomplete reports and a 422 on pasted category names. This was a technical review with no human comprehension data.

The [editor tests](../apps/web/tests/acceptance.spec.ts), [language regressions](../tests/unit/test_language.py) and [evidence state tests](../tests/unit/test_evidence_state.py) cover those cases. Another retest caught a click on Verify while changing views. The app now waits for the selected view before enabling verification and downloads. The delayed-response regression holds the real response open to reproduce this timing. A browser-only expiration case simulates the 410 response. The API suite independently tests actual expiry.

| Reproduction | Observed result |
|---|---|
| [Quickstart](../README.md#run-it), `make setup`, `npm --prefix apps/web ci`, `npm --prefix apps/web run build`, `make build` | Native and container builds succeeded from the clean copy. The container passed its health check as UID 10001. |
| `make test`, `uv run pytest -q evaluation`, `make e2e` | 410 backend tests and 12 evaluation tests passed. Both real-server tests passed again separately. Starlette warns about the deprecated HTTPX TestClient integration. |
| `make verify-data` | Four snapshots matched. 11,000 flights, 4,526 applicants, 74,114 reporting-carrier flights and 240 synthetic visitors. |
| `npm --prefix apps/web run lint`, `npm --prefix apps/web run typecheck`, `PW_CHANNEL=chrome npm --prefix apps/web test` | Lint and types clean. All 20 browser tests passed on the native service and all 20 passed on the clean-copy Docker service through local HTTPS. |
| [Local proxy check](checks/local-https.txt) | A test certificate on loopback terminated TLS. Secure HttpOnly cookies, cross-origin refusal, duplicate request ID, 11 ordered events, eight events resumed after sequence 3, verification and ZIP passed. No external traffic was needed for this check. |
| [Evaluation](evaluation.md), [benchmarks](benchmarks.md) | `make eval` gave 100 correct verdicts and 98 fully correct. `make bench` measured 18.4 ms median and 29.1 ms p95 from submission to final check across 100 warm local runs. |
| `make smoke-live` and two capped checks | The [first attempt](checks/nexus-smoke.json) stopped at interpretation. A [diagnostic](checks/nexus-auth-check.json) confirmed HTTP 403. A [Nexus key](checks/nexus-interpretation.json) delivered one validated interpretation. A separately authorized [three-stage test](checks/nexus-live-sequence.json) passed in full. |
| [Automated walkthrough](demo.md#automated-rehearsals) | Desktop and mobile exported two bundles each. The verifier rebuilt 148 airline facts and 90 synthetic facts with two checked clauses in each. Both disposable edits were rejected with networking blocked. |

### Nexus access retest

On 20 December at 09:20–09:21 UTC the public airline claim completed under fixed rules twice. Both attempts requested `auto` with a Fireworks Platform inference key. The second used the [documented alternative header](https://docs.fireworks.ai/nexus/apis-and-sdks) and a one-request limit. Fireworks reported that Auto requires Nexus. Neither response disclosed a model or token usage. The first two traces retain the original combined 401/403 label.

At 09:33 UTC the [third request](checks/nexus-interpretation.json) used a key from the [Nexus dashboard](https://nexus.fireworks.ai/settings/api-keys). Auto returned HTTP 200 and named `deepseek-v4p1-flash-1214-ultrafast`. The interpretation passed validation in 1,552 ms with 857 prompt and 205 completion tokens. No dollar cost was measured. The engine supported the overall airline claim. The structured challenge ruled out every common airport mix. Fixed rules selected the corrected wording, both clauses checked out and independent replay matched all 148 facts. Only interpretation used live inference. One observation cannot establish typical latency or throughput.

At 09:35 UTC a [fresh API smoke test](checks/nexus-live-sequence.json) used three real calls to `auto`, each validated on its first attempt. The public airline comparison was supported overall. The challenge asked whether America West could still win with a common mix of airports. The engine found that impossible. Nexus selected a correction, then the local verifier checked two sourced clauses and matched all 148 facts. The three requests took a combined 4,135 ms and used 2,575 tokens. These are single-run observations, with no measured dollar cost.

| Stage | Returned model | Duration | Tokens |
|---|---|---:|---:|
| Interpretation | `deepseek-v4p1-flash-1214-ultrafast` | 1,444 ms | 1,068 |
| Challenge | `glm-5p3` | 1,633 ms | 819 |
| Correction | `deepseek-v4p1-flash-1214-ultrafast` | 1,058 ms | 688 |

The updated build distinguishes access denial from an invalid key. On this build, `make test` passed 413 tests and `uv run pytest -q evaluation` passed 12. Client lint and build passed. All 21 Chrome tests passed both natively and against a fresh Docker build over loopback HTTP, including a simulated denial with working evidence verification. The container was healthy as UID 10001 without credentials. Its image ID was `sha256:268d0bef5f4391e855fb2eb0a8f9b28946d29ee4981ff2094db4afc854f29e23`. The updated native workspace chunk SHA-256 is `40379cbacf4f45dc9e98b9bdf46b86989c2e29c1bfd632a2f32ae65e389a6c3c`. The HTTPS results above predate these changes.

To test a separately running build, set `PW_BASE_URL` to its local origin. Set `PW_LOCAL_TLS=1` only for a local test certificate. Set `EVIDENCE_DIR` to an absolute output directory to retain the two walkthroughs and run the network-isolated verifier. The [walkthrough source](../apps/web/tests/walkthrough.spec.ts) uses public and synthetic data. Do not put account evidence in this directory.

## Gates

The runtime changes are included in `71af1c6`. The live traces and original HTTPS results predate the clean-clone retest. PASS applies only to the stated local boundary. Roles identify who can close each remaining gap.

| Gate | Owner | Status | Check and result | Weakest remaining point and next step |
|---|---|---|---|---|
| A · Airline investigation | Product | PASS | [Walkthrough](demo.md) and [offline proof](checks/airlines-verification.txt). −2.38 pp overall, +6.58 equal, +5.08 without Phoenix, +4.66 to +9.23 with a 10% floor on five airports. | The data are aggregate. Keep the [source discrepancy](limitations.md) visible. |
| B · New table | Product | PASS | [Browser cases](../apps/web/tests/acceptance.spec.ts) and [proof](checks/custom-verification.txt). 76.67% vs 28.33%, equal 50% vs 55%, constant −5 pp. Changing A/New to 4 makes both signs possible. 21 fails at C3. | Strict two-group scope. Preserve explicit mapping when adding vocabularies. |
| C · Nexus | Integration | PASS for runtime | [Provider tests](../tests/providers/test_nexus.py) exercise rejection, timeouts, rate limits and fallback. [Live API test](checks/nexus-live-sequence.json) validated all three runtime stages. | Builders must supply real development evidence. The live test covers one data set. |
| D · Production checks | Release | PASS locally | Native and Docker HTTPS suites above. [Session and event check](checks/local-https.txt). No public deployment. | Rerun against a public URL only after authorization. |
| E · User value | Research | BLOCKED | [Study kit](study/README.md) and [frozen evaluation](evaluation.md). 0 participants, 0 attempts. 85 labels independently recomputed. | Recruit 10–15 participants, independently review 15 wording cases and budget a fresh three-arm comparison. |
| F · Comprehension | Design | BLOCKED | [Desktop](screenshots/1440-equal.png) and [mobile](screenshots/390-equal.png). Six expandable checks, focus return, keyboard input, reduced motion, long labels and narrow layout passed. | An actual ten-second answer and physical-device observations remain unmeasured. |
| G · Tipping point | Analysis | PASS | [Exact path tests](../tests/unit/test_tipping.py), [bounds](../tests/unit/test_bounds.py), [browser](../apps/web/tests/acceptance.spec.ts). Strict reversal either side of 29/32. Berkeley upper endpoint changes from +1.60 to −0.63 pp. | Threshold applies only to the named path. Keep the exact jump beside the slider. |
| H · Import and adoption | Data | PASS locally | [Import tests](../tests/unit/test_imports.py), [browser spreadsheet cases](../apps/web/tests/workspace.spec.ts), [BTS selection](../data/carriers/SELECTION.md). CSV, TSV and XLSX handled. Delta's rate was lower at all eight airports. | Latest provider mapping remains untested. Use manual confirmation. The full BTS source recount is documented in [provenance](../data/carriers/LICENSE.md), this run revalidated the bundled snapshot. |
| I · Speed | Integration | BLOCKED for current live results | [Six simulated pairs](benchmarks.md) retained 48/48 right per arm with zero provider calls. The earlier three live pairs increased individual latency and token use. | Confirm prices and obtain separate authorization for repeated live batches. |
| J · Walkthrough | Presenter | BLOCKED | [Two clean automated runs](demo.md) were timed. Automated reversal appeared in 1.159 and 1.179 seconds. | Rehearse aloud twice and record a human walkthrough. |

The optional Motor Trend individual-record extension stays deferred until the deployed P0 build passes. The path slider is also required by gate G. The print rules are basic, with the ZIP report available for a complete appendix.

## Competitive tests

These checks describe Rowproof. We did not measure the other products or establish a ranking.

| Reference | Owner | Status | Capability and reproducible evidence | Weakness and retest |
|---|---|---|---|---|
| Owly | Research | BLOCKED | [Two paired tasks](study/README.md) run through the same editor and source checks. | No unfamiliar users. Record correct attempts and assistance. |
| Photo Finish | Integration | BLOCKED | [Matched batches](benchmarks.md) preserve quality and improve throughput under simulated delays. | Current live price missing. Retest with separate budget. |
| Ramah | Design | PASS locally | One Equal mix action shows the ranking reversal in the [timed captures](demo.md). | Publication still requires explicit rechecking. Observe a first-time reader. |
| DropAudit | Data | PASS | [Carrier counts and extraction](../data/carriers/LICENSE.md), `make verify-data` and `tests/unit/test_stress.py`. The eight-airport direction holds. | One month only. Preserve the filter when testing another month. |
| ProofSheet | Import | UNTESTED on unseen workbooks | [Browser import tests](../apps/web/tests) trace reordered counts and catch formula rows. | Available spreadsheets are development fixtures. Obtain a consented unseen file. |
| Blitz | Evaluation | PASS for reproducibility | [Raw runs and failures](../evaluation/README.md) retain two warning misses and a case both live baselines won. | Historical live scope is 20/100. Retest when budgeted. |
| Rosetta | Analysis | PASS | [Property checks](../tests/unit/test_properties.py) and [offline threshold](checks/custom-verification.txt). | This is a descriptive path. Include the target in every demonstration. |
| Kiln | Design | BLOCKED | [Before](screenshots/390-observed.png) and [after](screenshots/390-equal.png) include labels and a common scale. | Record the first unaided explanation from a fresh viewer. |

## Self-review

Internal diagnostics use the [rubric weights](https://ultra-fast-buildathon.fireworks.ai/rubrics) multiplied by rating divided by four. The prior review at `32182e7` gave 1, 3, 1 and 3 respectively. Four requires independent measurement with limitations. These ratings do not override open gates.

| Area | Previous → current | Weighted | Evidence |
|---|---|---:|---|
| User value | 1 → 3 | 30/40 | Two fresh table tasks worked through corrected copy and replay. No human benefit estimate. |
| Execution | 3 → 3 | 22.5/30 | Clean HTTPS build, changed input, isolated verifier, duplicate-session checks and live API smoke test. Public deployment remains untested. |
| Demo | 1 → 3 | 18.75/25 | Two timed automated paths through new data. No recorded human explanation. |
| Documentation | 3 → 3 | 3.75/5 | Rebuilt using quickstart commands and the dependency locks. External reproduction remains open. |

## Human and release decisions

The [official guide](https://ultra-fast-buildathon.fireworks.ai/what-to-submit) calls for a public GitHub link, a human-voiced demo of at most five minutes, matching team track and model category, social profiles, and each builder’s personal Nexus account and usage evidence. Keep Usage and Savings screenshots private, with the required account ID visible and other sensitive details hidden. Confirm the development disclosure, personal favorite feature and actual tasks. A live link is optional for submission. A public deployment is separately required for the product release. The [event page](https://ultra-fast-buildathon.fireworks.ai/) lists 21 December 2026 at 04:59 UTC, 05:59 in Lagos. Public deployment and event submission remain open.
