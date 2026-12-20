# Release evidence · 20 December 2026

[Live service](https://userowproof.xyz/) · [Claim editor](https://userowproof.xyz/check) · [Health](https://userowproof.xyz/api/v1/healthz) · [Study preview](https://userowproof.xyz/study/preview) · [Measurement protocol](evaluation.md)

## Local publication decision check

The [balanced run](../evaluation/paired_study/README.md) on build `994e11d3994c952e` used four synthetic tables over 60 automated pairs. Both workflows produced 60/60 fully correct submissions. Median time to the sentence was 130.5 ms for the programmed calculation and 388.5 ms for Rowproof. All 12 separate disagreement checks passed. Zero participant rows and zero provider calls. The [live results table](https://userowproof.xyz/study/results) displays these local measurements alongside the earlier pilot. Each has its own denominators and download.

## Local browser retest

The [automated browser report](../evaluation/study_preview/README.md) covers the local working tree at `d266a62` with pending results-page and evaluation edits, build `361d175551a43aea`. [The first attempt](../evaluation/study_preview/first-attempt.txt) stopped after 41 completed browser checks and one Firefox rate-limit failure. WebKit did not run. With a fresh server for each engine and width and the same limit, the [retest](../evaluation/study_preview/matrix.json) passed 63/63. Capacity on a shared network remains open.

In nine airline checks the reversal was visible after 379 ms median. The rechecked sentence was ready to copy after 1,098 ms median. All nine campaign checks rejected an impossible count at C3 and revised the finding after repair. The 45 study previews produced 90 graded submissions, 360 rate comparisons and zero participant rows. The four tables repeat. These local timings exclude human reading, remote network latency and model calls.

## Current production release

At 17:40 UTC on 20 December 2026, [study build `ec577eec6a96c507`](https://userowproof.xyz/study/results?build=ec577eec6a96c507) introduced the same citation guidance in both tasks. After a Rowproof check, the form shows the two rates beside each category and flags entries that differ from the evidence. Editors can correct their choices or explicitly keep them. The [study protocol](study/README.md#what-the-browser-measures) describes these changes. Scoring, time limits and reporting thresholds stayed the same.

At 19:49 UTC, [runtime `2542981`](https://github.com/Cage4D/Rowproof/commit/2542981816b08b4291faf8ca49d8db0fbe975f16) deployed the complete pushed revision, including the Nexus rejection reason codes that were still pending on the server. All 108 packaged files matched the manifest, the isolated trial loaded four datasets, and the public health check reported live Nexus available. The client entry and three sampled assets matched the local build byte for byte. All 15 study records (1, 4 and 10 across the three builds) were unchanged; `/`, `/check`, `/study`, `/study/preview`, `/study/results`, `/verify`, `/evaluation` and health returned HTTP 200. Local lint, typecheck and 43 targeted study, paired, comparison and matrix tests passed before the push.

In HTTPS previews at 390 and 1440 pixels, the browser deliberately picked the draft as the source, corrected it in both tasks and repaired conflicting decisions, rates and leaders in the assisted task. All four submitted answers matched an independent calculation from the visible counts. The seven earlier records and their grouped downloads were unchanged. The new build had no recorded sessions immediately after verification. The earlier 1/5 result belongs to [the original pilot](https://userowproof.xyz/study/results?build=da04ba9621e20e5a). Measuring a change in editor performance requires new participants.

The local [paired browser protocol](../evaluation/paired_study/PROTOCOL.md) completed 59 of 60 scripted sessions on this build. All 118 submitted answers matched the key. A desktop Firefox reload exceeded the eight-second test limit. Repeating the full Firefox reload batch with the same limit passed at all four widths, with eight correct submissions. A separate Firefox study test that initially exceeded 30 seconds also passed at the original limit when run alone. These are automated regression checks. The published timing comparison below still describes its original build.

### Previous study release

At 16:38 UTC on 20 December 2026, fresh Chrome sessions at 1440 × 900 and 390 × 844 verified the [results page](https://userowproof.xyz/study/results) on study build `fde3ff44e3e48b14`. The Usual tool and Rowproof columns cover the editor study and 60 automated pairs in one table. The browser download matched [all 60 records](../apps/web/src/study/paired-report.json). All seven earlier enrollments and their published scores were unchanged. The live preview showed a recommendation, warned on a conflicting decision and applied the rates and source. Deleting the preview left the new build at zero enrollments.

**Human editor study.** At 14:53 UTC on 20 December 2026 the [public report](https://userowproof.xyz/api/v1/study/results) showed one session on `93c02b1d592afc3d`, five on `da04ba9621e20e5a` and one on `f75f79971c4842ac`. All seven sessions attempted both tasks. Only the five-session build met the reporting threshold. Both tools had five submissions, two reports of extra help and no timeouts. Correct, sourced answers totaled 0/5 with the usual tool and 1/5 with Rowproof. Neither tool had five correct times. The [browser checks](study/README.md#browser-checks) ran separately.

## Production release 93fba7c

[Runtime 93fba7c](https://github.com/Cage4D/Rowproof/commit/93fba7c48b8a65bcddad1a9dd542cf0310f29395) ran engine 1.2.1. All 108 checked service, data and client files matched the Ubuntu staging build. An isolated startup loaded four datasets without a provider. After the switch, HTTPS health reported all four ready and live Nexus available. HTTP and www redirected to the requested paths. The public entry, workspace and evaluation scripts matched the local build byte for byte. Workspace SHA-256 was `3091bc42b0168df982fb599edbd7ac9e1bf546e837117d1e111e9dcc784ca960`.

- **Production check with one live request.** [Compare the same returns two ways](https://userowproof.xyz/import?example=returns). Fixed rules mapped returns per parcel sent and paused on “packages that reached the customer.” [Nexus Auto](checks/production-rates.json) proposed delivered parcels in 989 ms using 565 tokens. The served model was `deepseek-v4p1-flash-1214-ultrafast`. The [two formulas](screenshots/production-rates.png) put Pine ahead by return rate per parcel sent and Cedar ahead per delivery. A clean Chrome session confirmed the second formula, ran the comparison, applied and rechecked sourced wording, and verified the evidence. The 14.425 seconds include browser automation and network time. Human completion time is unmeasured.
- **Frozen comparison.** [96 decisions](sheet-evaluation.md) across 24 synthetic tasks used 70 requests before the production check. Fixed rules completed 2/18 clear tasks. Assisted and direct Nexus each completed 18/18. Both failed the same [ambiguous conversion rate](https://userowproof.xyz/evaluation?sheet=S13). The revised guard paused on that case in offline replay. [Desktop results](screenshots/rate-benchmark.png) and [paired examples on mobile](screenshots/rate-benchmark-phone.png) show the inputs behind the scores.
- **Recovery without inference.** A [separate phone-width check](checks/production-s13.json) opened S13 from the public report. Fixed rules left all four roles blank. Explicit wording using visitors and then checkout starts produced separate previews. The second comparison verified at 75.00% versus 63.31%. No question was sent to a provider. This checks manual recovery independently of the offline model replay.
- **Clean build.** A fresh checkout of [ae22ee5](https://github.com/Cage4D/Rowproof/commit/ae22ee58a754cd82894884410699cc238e216581) from GitHub installed locked dependencies without credentials. Data checks, schema generation, client generation, lint, type checks and the production build passed. The tree remained clean. All 526 backend tests passed, including both external-process tests, which also passed separately. The evaluation suite passed 88 tests and reported 77 passing subtests. The offline regression matched all 100 cases with no false reassurance on 45 misleading claims.
- **[Browser checks](checks/93fba7c-browser.json).** Chrome passed 59 checks on HTTPS and 59 against the local container. Firefox and WebKit passed 27 targeted checks each locally. Scans reported no axe violations on 17 page states at each of three widths. The suites used fixed rules and mock provider responses. A [separate keyless run](checks/93fba7c-fixed-browser.json) tested all 24 spreadsheet questions at phone width against the current rules. Seven clear tasks reached verified evidence. Eleven clear and six ambiguous tasks paused.
- **[Walkthroughs](checks/93fba7c-walkthroughs.json).** On desktop and at phone width, the downloaded airline and campaign bundles verified offline. Changing a count in each disposable copy caused rejection. The scripts reached the final edit in 20.594 s on desktop and 17.612 s on mobile. Early container checks exposed a test selector that matched two text areas. Selecting the CSV input by its label fixed the test. During evaluation testing two output modules also shared a name. The spreadsheet exporter now has its own module.
- **Study continuity.** The switch waited for active timed tasks and current investigations to finish. A read-only check found the same study record count before and after the restart. The database integrity check passed after the browser suite. The [report](https://userowproof.xyz/study/results) keeps prior builds separate from study build `93c02b1d592afc3d`. Two old investigations were awaiting clarification. Their wording was in memory and would need to be entered again. Prior static assets were retained for open tabs.
- **Timing.** [100 warm loopback investigations](checks/93fba7c-loopback.json) reached the last check in 31.5 ms median and 61.4 ms p95 with no provider requests. The [timing report](benchmarks.md) includes the faster previous observation.

## Previous production release

[Runtime f4d45da](https://github.com/Cage4D/Rowproof/commit/f4d45da64102c48f221b5026ed22a090660880d0) runs engine 1.2.1. All 107 checked service, data and client files matched the Ubuntu stage. An isolated process loaded four datasets with inference disabled. Once switched, the public health check reported four ready datasets and live Nexus available. HTTP and www preserved the requested paths on redirect. The public entry, workspace and evaluation scripts matched the local build byte for byte. Workspace SHA-256 was `eef38e6f0216973ee3df8d32788d8e548bafba17f3d945c512a1a1b7d9591024`.

- **Two live checks.** [Recorded actions](checks/production-reader.json) include an objection the rules could not resolve and an unfamiliar sheet with four empty assignments. The [Phoenix proposal](screenshots/phoenix-followup.png) required a click. After selection, verification reproduced 18.88% versus 13.81%. The [dispatch sheet](screenshots/dispatch-columns.png) had all four roles proposed correctly. The resulting sourced sentence verified, and editing two deliveries removed the across-zone reversal. Both calls validated on the first attempt. The production cap remains 100 provider attempts per UTC day.
- **Four approaches.** The [report](four-way.md) keeps all original results, unsuccessful requests, timeouts, cost coverage and an alternate grade for Q28. Run `make compare` without a credential to check 120 observations and recompute the two production examples. The [desktop](screenshots/four-way.png) and [phone](screenshots/four-way-phone.png) views expose each task. The later offline regression feeds archived replies through the revised code. It cannot measure fresh model performance.
- **Independent internal review.** A second automated reviewer found that routes could be treated as departure airports, “leaving Seattle” as an exclusion, a losing group as the winner in a suggestion, and replacement data as the original practice sheet. The [language checks](../tests/unit/test_language.py), [provider checks](../tests/providers/test_nexus.py), [import tests](../apps/web/tests/importer.spec.ts) and [browser regressions](../apps/web/tests/reader.spec.ts) cover the fixes. Reopened count edits preserve the confirmed source. A new guard requires a choice on overlapping count headings. The checks cannot establish that every phrasing is unambiguous.
- **Clean checkout.** [16147a9](https://github.com/Cage4D/Rowproof/commit/16147a9) installed locked dependencies without a server key. API schema and generated client matched. Lint, production build, data validation, 495 backend tests and both external-process tests passed. The [evidence update](https://github.com/Cage4D/Rowproof/commit/056e9a0) passed 56 evaluation tests with 21 subtests in the refreshed checkout. All 100 reused cases matched the key. There were zero false reassurances in 45 misleading cases. Starlette issued a TestClient deprecation warning.
- **Browser checks.** The built container passed 53 Chrome tests. WebKit and Firefox passed 21 targeted checks each, including the reader, importer, evidence handoff and study preview. All [53 production checks](checks/f4d45da-browser.json) passed on the HTTPS client. The [Playwright tests](../apps/web/tests) include a real server, scripted edits and tests that inject provider failures. Automated accessibility checks found no flagged violations on 17 screens at each of 390, 820 and 1,280 pixels. A clean second browser verified a ZIP offline and rejected an edited copy. The browser regression suite used mock provider responses. The two live checks above used Nexus.
- **Study continuity.** The release retained the prior study database and cohort. No timed study was in progress at the switch. Preview tests used the separate preview route. One older investigation awaiting clarification was interrupted by the restart. Incomplete investigations must be reopened because the original wording is held in memory. No human outcome is claimed here.

The first staging attempt stopped on a changed language file. A new build from the committed release matched. One early Chrome run closed during the tipping-point test. Two complete container runs subsequently passed. The cached Firefox binary did not work with this Playwright version. The matching Firefox distribution passed. [100 warm local investigations](checks/f4d45da-loopback.json) took a median of 22.8 ms to the last check, p95 56.2 ms. These timings exclude provider requests.

## Earlier release

Runtime [8a71688](https://github.com/Cage4D/Rowproof/commit/8a7168865f132dea0b781808db9381e66fa8b811) ran engine 1.2.1. The compiled workspace JavaScript matched between the local and Ubuntu builds, SHA-256 `f0609970758a861e5c7af08990848caa43c62df23109204f740bec0beede9418`. All four datasets were ready and Nexus was configured. HTTP and www redirected to the requested HTTPS path. The hosted limit is 100 provider attempts per UTC day. A [production follow-up](checks/production-objection.json) recorded a validated Nexus response and a successful four-airport exclusion.

## Editorial handoff

- **See a headline that holds up.** Choose **Compare Delta and Southwest** from the [homepage](https://userowproof.xyz/). The lower late-arrival rate for Delta holds overall (12.21% versus 31.46%) and in all eight selected airports.
- **Check the inputs.** The [spreadsheet preview](screenshots/columns.png) ties each column role to its original cells. The example uses a historical Excel workbook. Its preview and confirmation follow the same route as a local upload.
- **Read the change.** Review the [wording changes](screenshots/checked-revision.png), then inspect the [sample PDF](checks/airline-review.pdf). The correction describes the original question. The equal-mix assumption has its own line.
- **Verify the handoff.** In the [second-editor test](../apps/web/tests/handoff.spec.ts), a new browser session loaded [Verify](https://userowproof.xyz/verify), went offline and rebuilt 148 facts and two clauses without any further requests. A copy with 4,840 changed to 4,841 and an updated CSV checksum [failed verification](screenshots/verification-mismatch.png). The verifier also recovered from a malformed ZIP.
- **Test another phrasing.** The [reader comparison](reader-comparison.md) covers the original paired run, a fixed-rule retest after the fixes and the separate production check. The two workflows had identical first-turn accuracy in the original experiment.

## What a visitor can reproduce

| Step | Actual observation | Evidence |
|---|---|---|
| Open the landing page and choose **See the airline reversal** | The homepage initiated no investigation on arrival. The button started the real fixed-rule workflow. | [Homepage](screenshots/landing.png) · [Browser test](../apps/web/tests/publication.spec.ts) |
| Inspect observed rates and the equal mix | 10.89% against 13.27% overall. All five airports favored Alaska. A shared fifth at each airport changed −2.38 pp to +6.58 pp. | [Original](screenshots/1440-observed.png) · [Equal mix](screenshots/1440-equal.png) · [Weights](screenshots/weights.png) |
| Check assumptions | Removing Phoenix changed the gap to +5.08 pp. After reset, a 10% floor at each airport bounded the five-airport gap between +4.66 and +9.23 pp. | [Walkthrough](../apps/web/tests/walkthrough.spec.ts) · [Method](methodology.md) |
| Check the alternative and evidence | The offline script reconstructed 148 airline facts and two clauses. It rejected a count changed from 497 to 496. The synthetic example reconstructed 90 facts and two clauses. The 2 to 1 edit failed. | [Airline output](checks/airlines-verification.txt) · [Campaign output](checks/custom-verification.txt) |
| Import another source | The Excel file had six passenger rows and a notes sheet. The proposed adult advantage failed at 36.62% against 52.29%. Small-group warnings appeared. | [Source, rebuild and expected results](passengers.md) |
| Rehearse the study | The preview completed both tasks, resumed after reload, allowed withdrawal and exported grouped results. It contributed no study observations. | [Protocol](study/README.md) · [Live aggregates](https://userowproof.xyz/study/results) |

## Automated browser timings

Chrome started on the public homepage with animation enabled. The [test](../apps/web/tests/decision.spec.ts) measures elapsed time from navigation through each action. There was one observation at each size on a Mac. Neither session called a model. These are automated times including network requests and rendering. They cannot measure reading or comprehension.

| Viewport at 93fba7c | Launch available | Airport exception visible | Mix animation ended | Rechecked, sourced wording |
|---|---:|---:|---:|---:|
| [1440 × 900](checks/93fba7c-1440.json) | 1.890 s | 3.763 s | 5.781 s | 7.005 s |
| [390 × 844](checks/93fba7c-390.json) | 1.695 s | 3.046 s | 4.943 s | 6.641 s |

## Earlier automated browser timings at f4d45da

Two new Chrome sessions opened the public homepage with animation enabled. Times are cumulative from navigation, including screen rendering and automation. Each viewport had one timed observation. Neither run used paid inference. The device sizes are browser viewports on a Mac.

| Viewport | Launch available | Qualification visible | Mix animation ended | Rechecked, sourced wording |
|---|---:|---:|---:|---:|
| [1440 × 900](checks/1440-live-release.json) | 1.396 s | 2.828 s | 5.830 s | 7.175 s |
| [390 × 844](checks/390-live-release.json) | 1.488 s | 2.937 s | 5.056 s | 6.871 s |

[Decision test](../apps/web/tests/decision.spec.ts) checks the 30-second reveal and 90-second sourced wording targets. The previous [desktop timing](checks/1440-handoff.json) and [phone timing](checks/390-handoff.json) are retained. The [full walkthroughs](checks/f4d45da-browser.json) started at the public editor with reduced motion. Both verified the airline and campaign bundles offline and rejected altered copies. They reached the final count edit in 17.866 seconds on desktop and 18.475 seconds on mobile. These scripts cannot tell how quickly people understand a comparison or how often they choose the right wording.

## Reproducing the checks

Start with the [quickstart](../README.md#run-it) from a fresh clone. The application was tested without a local .env or an existing state database. Native development used Python 3.14, Node 24 and installed Chrome. The container used Node 22 for the web build, Python 3.14 for the service and UID 10001 with live access disabled.

```sh
make compare
make audit-readers
make verify-data
make openapi
npm --prefix apps/web run api
git diff --exit-code -- docs/openapi.json apps/web/src/api.d.ts
npm --prefix apps/web run lint
npm --prefix apps/web run build
make test
make e2e
uv run pytest -q evaluation
make eval
make sheets
make replay-sheets
make compare
make audit-readers
make bench
uv run python evaluation/reader/reader_bench.py --rescore evaluation/reader/paired.json
uv run python evaluation/reader/reader_bench.py --rescore evaluation/reader/retest.json
uv run python evaluation/challenge/check.py
uv run python evaluation/challenge.py --rescore evaluation/results/challenge-live.json
PW_CHANNEL=chrome npm --prefix apps/web test
```

Set `HANDOFF_DIR` to save the PDF and ZIP pairs and compare their identifiers with `pdftotext` installed. Set `EVIDENCE_DIR` to an absolute private directory to retain bundles and run the [network-isolated verifier](../scripts/check_demo_bundle.py). Set `REVIEW_DIR` for screenshots and axe findings. To test your own running instance, set `PW_BASE_URL` to its origin. The test suite uses disposable public and synthetic counts and sends study answers to preview only. Provider failure tests identify which errors the test injects.

## Earlier checks on 8a71688

| Check | Result |
|---|---|
| Native clean checkout | Locked dependencies installed, regenerated OpenAPI and TypeScript had no drift, lint and build passed. All four source manifests matched. |
| Python | 472 tests passed, including the service integration and paired-study checks. Both external-process tests also passed when rerun separately. All 28 evaluation tests passed. Starlette warned about future TestClient HTTP transport changes. |
| Independent numeric cross-check | [66 generated tables in both group orders](../tests/test_exact_sweep.py) gave 132 matching extrema and interpolation checks, 33 exact ties, 132 successful bundle replays and 258 checked clauses. This is an engineering test, independent of the model cases. |
| Browser | 45/45 passed in Docker and on [production HTTPS](checks/handoff-production.json). Each of four exported ZIPs was checked with networking disabled. Each changed copy failed. The [earlier release](checks/production.json) had a smaller test suite. |
| Accessibility | The [51 page and state checks](checks/handoff-production.json) using axe at 1280, 820 and 390 pixels found no violations in the selected WCAG rules. Study tests also covered tablet and phone. Keyboard, touch emulation and reduced motion were exercised. Automated scans cannot establish full accessibility. |
| Model evaluation | [18 new cases](evaluation.md) per approach, 55 live sends including retries, 48,888 reported tokens, no verified cost. The final reader was retested offline. The [original 100 cases](../evaluation/README.md) were reused and all passed after warning changes. |

## What failed and changed

- Three Firefox checks timed out when launched with a cached browser from an older Playwright release. A page with a single button also failed in that setup. With the Firefox build selected by this project’s Playwright version, all 13 targeted checks passed. These covered the decision path, evidence handoff, importer and study. The same 13 passed in WebKit.
- The PDF initially risked mixing a changed minimum share with the original wording. [Regression tests](../tests/unit/test_editorial_pdf.py) check that the report recomputes the original comparison, labels the separate scenario and identifies the calculation that belongs to the ZIP.

- The earlier release led with a weighting result on two mixed-direction cases. The new rule prioritizes the subgroup conflict for observed questions and retains weighting priority for shared-mix questions. The historical scores remain available.
- Reproduced malformed imports, ambiguous exclusions, extreme rounding and altered-bundle problems are now covered by [adversarial tests](../tests/test_adversarial_release.py). Abandoned previews now expire without further traffic. Three earlier 1.2.0 exports remained readable by the updated verifier.
- The first accessibility run flagged the footer link at each width. Its accessible name now contains its visible text. The tablet action row was also moved clear of the artwork. The first animation test selected the similarly named landing control during navigation. It now waits for the qualification and targets the investigation controls. Three successive reruns passed.
- The first container health probe raced startup. A readiness retry returned healthy before the browser run. The production restart also required readiness retries. The prior build remains available for rollback.
- Direct prompting and the structured prompt each passed 15/18. Both accepted an unnamed comparison group. Rowproof passed 18/18, including two local recoveries and three invalid inputs rejected before a call. Fixed rules alone tied that result. Further [limits](limitations.md) include incomplete participant results, small samples, missing price data and external review of wording labels.

## Nexus access retest

These are earlier, separately budgeted checks on 20 December. They show the three-stage workflow before the latest reader changes. The [new live comparison](benchmarks.md) records its own version, inputs and routing.


On 20 December at 09:20–09:21 UTC the public airline claim completed under fixed rules twice. Both attempts requested `auto` with a Fireworks Platform inference key. The second used the [documented alternative header](https://docs.fireworks.ai/nexus/apis-and-sdks) and a one-request limit. Fireworks reported that Auto requires Nexus. Neither response disclosed a model or token usage. The first two traces retain the original combined 401/403 label.

At 09:33 UTC the [third request](checks/nexus-interpretation.json) used a key from the [Nexus dashboard](https://nexus.fireworks.ai/settings/api-keys). Auto returned HTTP 200 and named `deepseek-v4p1-flash-1214-ultrafast`. The interpretation passed validation in 1,552 ms with 857 prompt and 205 completion tokens. No dollar cost was measured. The engine supported the overall airline claim. The structured challenge ruled out every common airport mix. Fixed rules selected the corrected wording, both clauses checked out and independent replay matched all 148 facts. Only interpretation used live inference. One observation cannot establish typical latency or throughput.

At 09:35 UTC a [fresh API smoke test](checks/nexus-live-sequence.json) used three real calls to `auto`, each validated on its first attempt. The public airline comparison was supported overall. The challenge asked whether America West could still win with a common mix of airports. The engine found that impossible. Nexus selected a correction, then the local verifier checked two sourced clauses and matched all 148 facts. The three requests took a combined 4,135 ms and used 2,575 tokens. These are single-run observations, with no measured dollar cost.

| Stage | Returned model | Duration | Tokens |
|---|---|---:|---:|
| Interpretation | `deepseek-v4p1-flash-1214-ultrafast` | 1,444 ms | 1,068 |
| Challenge | `glm-5p3` | 1,633 ms | 819 |
| Correction | `deepseek-v4p1-flash-1214-ultrafast` | 1,058 ms | 688 |
