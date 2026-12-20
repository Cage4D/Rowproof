# Does the new check improve publication decisions?

**The two workflows tied on accuracy. The scripted calculator was faster.** Across 60 new automated sessions, each workflow correctly approved all 30 supported drafts and rejected all 30 misleading ones. In a separate regression check, the revised interface flagged an earlier conflicting choice in all 12 tests. The previous interface had kept that choice silently.

20 December 2026 · Local build `994e11d3994c952e` · [Protocol](PROTOCOL.md) · [Frozen inputs](manifest.sha256) · [60 paired results](results.json)

## Usual tool vs Rowproof

| Measure | Usual tool, scripted calculation | Rowproof |
|---|---:|---:|
| Submitted | 60/60 | 60/60 |
| Correct publication decision | 60/60 | 60/60 |
| Misleading drafts approved | 0/30 | 0/30 |
| Supported drafts rejected | 0/30 | 0/30 |
| Fully correct and sourced | 60/60 | 60/60 |
| Median time to correct sentence | 130.5 ms | 388.5 ms |
| Median through submission | 181.5 ms | 435.5 ms |
| First to a correct sentence in a pair | 58/60 | 2/60 |

For each of the 60 correct pairs we subtracted the time to a correct sentence with the usual tool from the Rowproof time. The median difference was **254.5 ms longer with Rowproof**. This is the median of the paired differences. The two tasks in a session use different tables and opposite decisions. Each tool sees the identical set of four tables 15 times each and goes first 30 times.

| Workflow | Pairs | Median usual tool | Median Rowproof |
|---|---:|---:|---:|
| Insert CSV | 12 | 101 ms | 374.5 ms |
| Download and re-enter | 12 | 146.5 ms | 367 ms |
| Reload and resume | 12 | 928.5 ms | 1,159.5 ms |
| Repair truncated CSV | 12 | 142.5 ms | 402.5 ms |
| Comma decimals | 12 | 102.5 ms | 379 ms |

All 15 batches finished with the grouped report unchanged, zero participant rows and zero model calls. Each browser engine completed 20 sessions at four viewport sizes. Chrome, Firefox and WebKit ran locally on a Mac. Narrow viewports used touch emulation.

## What changed

The two original drafts both needed revision. Two more tables now support the same headline wording. A script that always chooses “Revise” would score 30/60 on each side. The original 15 previews and 45 later previews are excluded from this comparison. The earlier scripts also matched every answer. The changed tasks and workflow prevent attributing a timing change to the update.

The updated Rowproof check places the original draft beside the checked wording, highlights exceptions and recommends publishing or revising. One action applies the rates and source. The editor still decides whether to publish and chooses each category leader. A conflict requires changing the choice or explicitly acknowledging the disagreement. The scorer grades that final choice normally.

To test the warning independently of timing, we selected an incorrect decision before investigating, in both directions, on three engines at 1440 and 390 pixels. All 12 checks displayed a warning, kept submission disabled until review, allowed an explicit override and reset the acknowledgment when the selection changed. These checks do not count toward the 60 pairs.

## What this can establish

The usual-tool script does the arithmetic from visible counts in code. It then fills the form. The Rowproof script follows the displayed recommendation, applies the rates and source, and reads the category winners from the checked table. It pays for additional interface actions, a local API call and rendering. The scripts do not mimic human reading, manual spreadsheet work, uncertainty or mistakes.

These results establish that the four examples worked in the tested browsers. They cannot establish whether the warning changes editorial decisions or saves time for people. The [earlier pilot](../../docs/evidence-brief.md) remains unchanged. A new [consented study](../../docs/study/README.md) must use the revised build and report it separately.

## Reproduce

From the repository root, audit the saved report using Python. The CSV has one row per pair. Every row identifies the browser, build, order, first and second tasks, decisions, timing and outcome.

```sh
out="$(mktemp -d)"
python3 evaluation/paired_study/paired_report.py --csv "$out/pairs.csv"
python3 evaluation/paired_study/publish_paired.py
```

The second command compares the results page’s [browser download](../../apps/web/src/study/paired-report.json) with all 60 saved pairs. It verifies the totals and the per-session timings. The download omits task answers and enrollment data. Use `--write` to regenerate it after reviewing the source report.

For a new run, follow the [setup](../../README.md#run-it), install Chrome and run the following. The collector refuses to overwrite existing evidence. A partial report is saved after each group of four sessions.

```sh
npm --prefix apps/web run build
(cd apps/web && npx --no-install playwright install firefox webkit)
out="$(mktemp -d)"
uv run --frozen python -m evaluation.paired_study.collect --out "$out/new.json"
python3 evaluation/paired_study/paired_report.py "$out/new.json" --csv "$out/new.csv"
```
