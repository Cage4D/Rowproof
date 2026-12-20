# Release evidence · 20 December 2026

[Live service](https://userowproof.xyz/) · [Claim editor](https://userowproof.xyz/check) · [Health](https://userowproof.xyz/api/v1/healthz) · [Study preview](https://userowproof.xyz/study/preview) · [Measurement protocol](evaluation.md)

## Current production release

[Runtime f4d45da](https://github.com/Cage4D/Rowproof/commit/f4d45da64102c48f221b5026ed22a090660880d0) runs engine 1.2.1. All 107 checked service, data and client files matched the Ubuntu stage. An isolated process loaded four datasets with inference disabled. Once switched, the public health check reported four ready datasets and live Nexus available. HTTP and www preserved the requested paths on redirect. The public entry, workspace and evaluation scripts matched the local build byte for byte. Workspace SHA-256 was `eef38e6f0216973ee3df8d32788d8e548bafba17f3d945c512a1a1b7d9591024`.

- **Two live checks.** [Recorded actions](checks/production-reader.json) include an objection the rules could not resolve and an unfamiliar sheet with four empty assignments. The [Phoenix proposal](screenshots/phoenix-followup.png) required a click. After selection, verification reproduced 18.88% versus 13.81%. The [dispatch sheet](screenshots/dispatch-columns.png) had all four roles proposed correctly. The resulting sourced sentence verified, and editing two deliveries removed the across-zone reversal. Both calls validated on the first attempt. The production cap remains 100 provider attempts per UTC day.
- **Four approaches.** The [report](four-way.md) keeps all original results, unsuccessful requests, timeouts, cost coverage and an alternate grade for Q28. Run `make compare` without a credential to check 120 observations and recompute the two production examples. The [desktop](screenshots/four-way.png) and [phone](screenshots/four-way-phone.png) views expose each task. The later offline regression feeds archived replies through the revised code. It cannot measure fresh model performance.
- **Independent internal review.** A second automated reviewer found that routes could be treated as departure airports, “leaving Seattle” as an exclusion, a losing group as the winner in a suggestion, and replacement data as the original practice sheet. The [language checks](../tests/unit/test_language.py), [provider checks](../tests/providers/test_nexus.py), [import tests](../apps/web/tests/importer.spec.ts) and [browser regressions](../apps/web/tests/reader.spec.ts) cover the fixes. Reopened count edits preserve the confirmed source. A new guard requires a choice on overlapping count headings. The checks cannot establish that every phrasing is unambiguous.
- **Clean checkout.** [16147a9](https://github.com/Cage4D/Rowproof/commit/16147a9) installed locked dependencies without a server key. API schema and generated client matched. Lint, production build, data validation, 495 backend tests and both external-process tests passed. The [evidence update](https://github.com/Cage4D/Rowproof/commit/056e9a0) passed 56 evaluation tests with 21 subtests in the refreshed checkout. All 100 reused cases matched the key. There were zero false reassurances in 45 misleading cases. Starlette issued a TestClient deprecation warning.
- **Browser checks.** The built container passed 53 Chrome tests. WebKit and Firefox passed 21 targeted checks each, including the reader, importer, evidence handoff and study preview. All [53 production checks](checks/f4d45da-browser.json) passed on the HTTPS client. The [Playwright tests](../apps/web/tests) include a real server, scripted edits and explicit simulations of provider failures. Automated accessibility checks found no flagged violations on 17 screens at each of 390, 820 and 1,280 pixels. A clean second browser verified a ZIP offline and rejected an edited copy. Simulated provider responses in browser regression tests are separate from the two live checks above.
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
uv run python evaluation/reader/reader_bench.py --rescore evaluation/reader/paired.json
uv run python evaluation/reader/reader_bench.py --rescore evaluation/reader/retest.json
uv run python evaluation/challenge/check.py
uv run python evaluation/challenge.py --rescore evaluation/results/challenge-live.json
PW_CHANNEL=chrome npm --prefix apps/web test
```

Set `HANDOFF_DIR` to save the PDF and ZIP pairs and compare their identifiers with `pdftotext` installed. Set `EVIDENCE_DIR` to an absolute private directory to retain bundles and run the [network-isolated verifier](../scripts/check_demo_bundle.py). Set `REVIEW_DIR` for screenshots and axe findings. To test your own running instance, set `PW_BASE_URL` to its origin. The test suite uses disposable public and synthetic counts and sends study answers to preview only. Provider failure tests label their simulated conditions.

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
- Direct prompting and the structured prompt each passed 15/18. Both accepted an unnamed comparison group. Rowproof passed 18/18, including two local recoveries and three invalid inputs rejected before a call. Fixed rules alone tied that result. Further [limits](limitations.md) include unknown human outcomes, small samples, missing price data and external review of wording labels.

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
