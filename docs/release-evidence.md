# Release evidence · 20 December 2026

[Live service](https://userowproof.xyz/) · [Claim editor](https://userowproof.xyz/check) · [Health](https://userowproof.xyz/api/v1/healthz) · [Study preview](https://userowproof.xyz/study/preview) · [Measurement protocol](evaluation.md)

Runtime [8a71688](https://github.com/Cage4D/Rowproof/commit/8a7168865f132dea0b781808db9381e66fa8b811) runs engine 1.2.1. The compiled workspace JavaScript matched between the local and Ubuntu builds, SHA-256 `f0609970758a861e5c7af08990848caa43c62df23109204f740bec0beede9418`. All four datasets were ready and Nexus was configured. HTTP and www redirected to the requested HTTPS path. The hosted limit is 100 provider attempts per UTC day. A [production follow-up](checks/production-objection.json) recorded a validated Nexus response and a successful four-airport exclusion.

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
| [1440 × 900](checks/1440-handoff.json) | 1.588 s | 3.007 s | 4.964 s | 6.229 s |
| [390 × 844](checks/390-handoff.json) | 1.450 s | 2.897 s | 5.183 s | 6.574 s |

[Decision test](../apps/web/tests/decision.spec.ts) checks the 30-second reveal and 90-second sourced wording targets. The longer [desktop](checks/1440-handoff-walk.json) and [phone](checks/390-handoff-walk.json) runs started at the public editor with reduced motion. These scripts cannot tell how quickly people understand a comparison or how often they choose the right wording.

## Reproducing the checks

Start with the [quickstart](../README.md#run-it) from a fresh clone. The application was tested without a local .env or an existing state database. Native development used Python 3.14, Node 24 and installed Chrome. The container used Node 22 for the web build, Python 3.14 for the service and UID 10001 with live access disabled.

```sh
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
