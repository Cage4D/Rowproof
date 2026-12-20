# When is it safe to copy the headline?

[Recorded checks](matrix.json) · [Collection protocol](PROTOCOL.md) · [Interrupted first attempt](first-attempt.txt) · [Original 15 Chrome previews](browser-checks.json)

These are automated checks on a Mac with a compiled local client and API. The [editor study](../../docs/study/README.md) tracks enrollment separately. The original 15 previews preserved 30 grading outcomes and no per-task timings. The measurements below come from a new run.

## 20 December 2026 · Local build `361d175551a43aea`

**All nine configurations caught an impossible count and removed a stale conclusion after the correction.** In the separate airline example, the median time from navigation until the sourced correction could be copied was **1.098 seconds**. The clock includes scripted actions and rendering. It excludes browser launch, reading, deliberation, internet latency and model calls.

In the [first attempt](first-attempt.txt), 41 browser checks reached their final assertion. A Firefox preview hit the network rate limit, the report request returned HTTP 429 and the remaining 21 checks did not run. The [retest](matrix.json) used a fresh local API for each engine and screen size with the same rate limit. **63/63 passed on that retest.** The results do not establish how many people can use one network at once.

| Retest measure | Passed | Median | Observed range |
|---|---:|---:|---:|
| Home page to the airport reversal in view | 9/9 | 379 ms | 215–567 ms |
| Home page to the rechecked sentence ready to copy | 9/9 | 1,098 ms | 864–1,214 ms |
| Home page to evidence verified in the browser | 9/9 | 1,178 ms | 925–1,532 ms |
| C3 rejection to a revised campaign result | 9/9 | 995 ms | 487–1,103 ms |
| Investigate to a sourced preview result | 45/45 | 232 ms | 186–858 ms |

The first three rows are successive milestones in the same nine runs. The other 54 runs cover the campaign and the previews. Each of the seven workflows ran once per configuration. The four tables repeat. These measurements support a claim about how the software behaved on known examples. Human time savings and production latency remain unmeasured here.

| Browser | 1440 × 900 | 820 × 1180 | 390 × 844 |
|---|---:|---:|---:|
| Chrome 159.0.8154.112 | 973 ms | 864 ms | 908 ms |
| Firefox 162.0.1 | 1,115 ms | 1,214 ms | 1,098 ms |
| WebKit 27.2 | 1,210 ms | 1,113 ms | 924 ms |

Each cell is the time to a rechecked, copyable airline correction. Narrow widths used desktop emulation. Across the 45 previews, Playwright activated Investigate by tap 24 times, by mouse 12 times and by keyboard nine times. Firefox and WebKit reported zero touch points even when the tap action succeeded. The raw records keep both values.

All 90 scripted submissions matched the scoring key. The 360 displayed rates matched calculations from the two repeated tables. Every preview was cleared. The grouped report stayed unchanged with zero participant rows and zero provider calls in all nine temporary databases.

## What can go wrong?

**A true headline can hide a reversal.** America West had fewer delays proportionally overall (10.89% vs 13.27%). Alaska led at every airport. The browser has to show both findings, reverse the ordering at equal mix, recheck the sourced correction and enable copying. The script then checks that evidence verification succeeds.

**A corrected cell can invalidate a conclusion.** In the synthetic campaign, B leads 95% to 90% among returning visitors and 15% to 10% among new ones. Every shared mix gives B a five-point lead. Enter 21 events out of 20 in C3. The importer must name C3 and return HTTP 422. Repair the count to 4/20. A now leads 20% to 15% among new visitors. The browser must show A at 78.33% overall and drop the constant-gap conclusion without a reload.

**A well-formed submission can still be wrong.** In preview mode the script computes rates from the displayed counts, checks them against the app, then submits each form for separate grading against the study key. The five paths exercise CSV insertion, download and re-entry, reload, a truncated paste and comma decimals. Repeating the same two exercises tests the interface. It cannot estimate an editor’s accuracy.

## Inspect the saved measurements

From the repository root, create a new output directory. The audit needs only Python 3.11 or later. Open the generated HTML in a browser to filter by engine, width and workflow. The file works offline.

```sh
out="$(mktemp -d)"
python3 evaluation/study_preview/audit_matrix.py --csv "$out/runs.csv" --html "$out/report.html"
echo "$out/report.html"
```

The audit checks the recorded protocol and runner hashes against this checkout, requires every scheduled case exactly once, checks stage order and rejects mixed builds or changes to study storage. The saved data contains timings and check results. Raw forms are graded in memory and discarded. The hashes check consistency. They cannot authenticate who ran a test.

## Repeat the experiment

Follow the [setup instructions](../../README.md#run-it) and install Chrome. From the repository root run the following commands.

```sh
npm --prefix apps/web run build
(cd apps/web && npx --no-install playwright install firefox webkit)
out="$(mktemp -d)"
PW_CHANNEL=chrome uv run --frozen python evaluation/study_preview/matrix.py --out "$out/run.json"
python3 evaluation/study_preview/audit_matrix.py "$out/run.json" --csv "$out/runs.csv" --html "$out/report.html"
```

The collector creates a temporary API per engine and width. It saves progress after each group of seven cases. A failed case stays in the denominator and the command exits nonzero. Keep interrupted attempts separate and preserve the partial output. No live key, paid calls or real study database are needed.
