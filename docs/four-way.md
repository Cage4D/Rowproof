# Where does Nexus earn a call?

The [new spreadsheet experiment](sheet-evaluation.md) holds the calculation engine constant and asks two different questions of the same file. The experiments below use a different task mix and allow one scripted selection. Keep the scores separate.

[Inspect the results](https://userowproof.xyz/evaluation) · [Try a dispatch log](https://userowproof.xyz/import?example=dispatch) · [First run](../evaluation/frontier/live.json) · [Fresh tasks after changes](../evaluation/frontier/reserve/live.json)

**Start with the spreadsheet.** “Subscribers who renewed” is a count of events. “All subscribers up for renewal” is the eligible population. On Q13 the fixed reader left a role open. Nexus mapped the two correctly. The editor still chooses whether to use those columns. All three model approaches matched every clear sheet across the two sets. The advantage here was over fixed rules.

**Keep the check separate.** On Q08 a sheet contains both approved and withdrawn applications. Which event did the writer mean? Both general prompts picked approvals. Rowproof’s Nexus response left the event blank, which meant the editor had to choose. Fixed rules also paused. A model is unnecessary for computing a rate or verifying the evidence.

## Two live browser examples

After deployment we ran two scripted checks on [the public site](https://userowproof.xyz/). These examples are separate from both frozen sets. [The saved trace](checks/production-reader.json) lists the exact inputs, model, timings, counts and selected reading. Both calls returned DeepSeek V4.1 Flash 1214 Ultra-fast via Nexus Auto on the first attempt.

1. “What if we benched Phoenix and kept all the other flights together?” The [comparison panel](screenshots/phoenix-followup.png) shows the fixed reader had no proposal. Nexus offered an exclusion in 858 ms. After confirmation, America West went from the lower rate to the higher one, with 372 delays in 1,970 flights (18.88%) versus Alaska’s 489 in 3,542 (13.81%). The evidence verified.
2. The [dispatch preview](screenshots/dispatch-columns.png) started with zero roles assigned. Nexus filled all four in 1,147 ms, using only the headings and cell types. Automated navigation through confirmation, correction and verification took 7.826 seconds altogether. Swift had fewer late parcels overall but a higher rate in both zones. Changing Swift’s Coastal count from five to three lowered its overall rate to 7.50% and removed the two-zone reversal. Both versions verified. This is a synthetic sheet.

The two calls reported 1,579 tokens. At the same list rates the estimate is $0.00088125. The [offline calculation](../evaluation/frontier/outcomes.py) checks the displayed counts and the change in direction from both CSVs. It cannot verify authorship or measure human work.

## Reproduce the evidence

Run `make compare` from a checkout with Python 3.14. This uses the standard library and no credential. It checks the frozen inputs, both keys, scoring code and raw digests, grades 120 observations against the source tables, then compares every score with the saved summaries and the browser data. An archive can show internal consistency. It cannot authenticate provider responses by itself.

| 20 tasks · 13:04 UTC on 20 Dec 2026 | Fixed rules | Rowproof + Nexus | Direct Nexus | Structured prompt |
|---|---:|---:|---:|---:|
| Correct before any selection | 8/20 | 10/20 | **15/20** | 14/20 |
| Completed after at most one selection | 9/20 | 12/20 | **15/20** | 14/20 |
| Correctly interpreted clear requests, first → after selection | 3 → 4 of 15 | 5 → 7 of 15 | 13 → 13 of 15 | 12 → 12 of 15 |
| Opening comparisons | 2/6 | 2/6 | 5/6 | 4/6 |
| Follow-ups | 1/6 | 2/6 | 5/6 | 5/6 |
| Clear sheets | 1/3 | 3/3 | 3/3 | 3/3 |
| Clear requests paused → recovered | 12 → 1 | 10 → 2 | 0 → 0 | 0 → 0 |
| Required stops respected | 5/5 | 5/5 | 2/5 | 2/5 |
| Required stops with proposed alternatives | 3 | 3 | 0 | 0 |
| Unsupported automatic answers | 0 | 0 | 2 | 2 |
| Unusable responses including timeouts | 0 | 0 | 3 | 4 |
| Median / p95 initial response, ms | 4.7 / 29 | 1,331 / 3,374 | 1,835.9 / 2,434.8 | 1,764.9 / 3,882.8 |
| Estimated USD (priced / sent) | 0 (0 sent) | 0.01751 (20/20) | 0.03198 (19/20) | 0.03151 (19/20) |

The assisted product gained Q05, Q13 and Q18 over fixed rules and lost no cases. Q05 asks if **even one** common audience split would leave A ahead. The assisted reader offered the intended possibility test. The other two gains were column mappings. Direct prompting completed more clear tasks. Both prompting baselines narrowed a range on Q06 and assumed an event on Q08. Q02, Q04, Q07, Q09, Q12, Q15, Q16 and Q17 remained unresolved for the assisted product. It offered five incorrect first choices on clear requests. Accepting every suggestion is unsafe.

The first run exposed dropped qualifiers and requests for measures outside a table. The [next revision](https://github.com/Cage4D/Rowproof/commit/66ee795) improved subject handling and minimum shares, and stops on unsupported intervals or measures before inference. We ran a separate set of ten already frozen requests. The two sets differ in difficulty and composition. The percentages cannot measure a causal improvement between versions.

| 10 fresh tasks · 13:10 UTC | Fixed rules | Rowproof + Nexus | Direct Nexus | Structured prompt |
|---|---:|---:|---:|---:|
| Correct before selection | 3/10 | 4/10 | **8/10** | **8/10** |
| Completed after at most one selection | 7/10 | 8/10 | 8/10 | 8/10 |
| Correctly interpreted clear requests, first → after selection | 0 → 4 of 7 | 1 → 5 of 7 | 6 → 6 of 7 | 6 → 6 of 7 |
| Opening comparisons | 2/3 | 2/3 | 3/3 | 3/3 |
| Follow-ups | 2/3 | 2/3 | 2/3 | 2/3 |
| Clear sheets | 0/1 | 1/1 | 1/1 | 1/1 |
| Clear requests paused → recovered | 7 → 4 | 6 → 4 | 0 → 0 | 0 → 0 |
| Required stops respected | 3/3 | 3/3 | 2/3 | 2/3 |
| Required stops with proposed alternatives | 1 | 1 | 0 | 0 |
| Unsupported automatic answers | 0 | 0 | 1 | 1 |
| Unusable responses including timeouts | 0 | 0 | 1 | 1 |
| Median / p95 initial response, ms | 4.7 / 26.4 | 1,461 / 1,929.8 | 1,435 / 8,003 | 1,645.3 / 2,672.4 |
| Estimated USD (priced / sent) | 0 (0 sent) | 0.01001 (10/10) | 0.01053 (9/10) | 0.01548 (10/10) |

**Q28 changes the interpretation of the tie.** All three model responses chose damaged parcels over shipped parcels, although delivered parcels was another possible denominator. Only Rowproof checked the synthetic cells locally. The fixture generator put 24 damaged against 21 shipped. That impossible pair triggered a veto. The model guessed. The archived score credits the workflow for withholding. A headings-only sensitivity check removes this one credit, leaving **7/10 for Rowproof + Nexus**, 7/10 for rules and 8/10 for both prompts. On this task the local check had information the standalone prompts did not. A later [guard for competing counts](../apps/api/rowproof/imports.py) also asks for a choice on overlapping headings when both ratios are possible. It is a heuristic. [Tests](../tests/integration/test_imports_api.py) use simulated replies.

Q23, a trial-to-paid spreadsheet, was the only gain over rules on this set. Q21 and Q22 produced wrong first choices for both readers. Later [changes to fractions and shared mixes](https://github.com/Cage4D/Rowproof/commit/2de18c0) are regression fixes on known prompts. Neither the guards nor those changes were live-tested on another fresh cohort. Both general prompts missed Q29. Direct timed out and structured produced an unusable reply.

## What was frozen and measured

- [First tasks](../evaluation/frontier/requests.json), [original answers](../evaluation/frontier/original-author.json), [second judgments](../evaluation/frontier/review.json) and [adjudication](../evaluation/frontier/ADJUDICATION.md) preceded collection. The two internal automated labeling roles agreed on 19/20 after normalizing absent and zero minimum shares. The author corrected the scope on Q07 before any run. The developer saw the adjudication. [Reserve tasks](../evaluation/frontier/reserve/requests.json) and [separate labels](../evaluation/frontier/reserve/review.json) agreed on 10/10. These are small, intentionally challenging project examples, with no participant data or independent human validation.
- The [initial manifest](../evaluation/frontier/manifest.json) at [0f45bd5](https://github.com/Cage4D/Rowproof/commit/0f45bd5) and [reserve manifest](../evaluation/frontier/reserve/manifest.json) at [2a459e2](https://github.com/Cage4D/Rowproof/commit/2a459e2) pin collection inputs, code and app versions. [Full grades](../evaluation/frontier/summary.json) and [reserve grades](../evaluation/frontier/reserve/summary.json) include every failure. Regrading reads recorded outputs. New captures check the original app hashes too.
- The [collector and prompts](../evaluation/frontier/frontier_runtime.py) rotate arm order. Both standalone prompts receive the source table for numerical tasks. The product uses its API in an isolated session. It supplies wording and schema to Auto, then computes locally. Follow-ups start with the same approved comparison. On spreadsheet tasks all models receive only headings, column letters and cell types. Rowproof also has local validation. Mapping success means proposing all four correct roles. Every real import still requires confirmation. This design compares workflows. It cannot isolate the router or a single model.
- Each model arm requested Auto at temperature zero, up to 1,500 completion tokens, eight seconds and one send per task. No retries. First-response time includes waiting for the initial result or clarification and excludes any selection, human time, UI rendering and a public web round trip. The script accepted only the first suggestion, at most once, without looking up the key. A pause earns credit on a required stop if there is an issue and no plan or verdict. The metric does not validate suggestions on those stops. It does not measure whether an editor successfully resolves an ambiguous request.
- The [scorer](../evaluation/frontier/frontier_core.py) checks group direction, measure, scope, filters, qualifications and verdict against a [separate CSV calculator](../evaluation/blind/oracle.py). The product must match the exact pooled gap. Prompts must match its sign and be within 0.05 percentage points. All credited numerical answers also matched the contributing row IDs. Unsupported answers are automatic completions that missed the key. This is a task-level measure, not a fact check of arbitrary prose. A timeout or unusable response always fails.
- The first run used 60 requests with 86,146 tokens reported across 59. The repeat used 30 with 42,625 reported across 29. [Fireworks list prices](https://fireworks.ai/pricing) were modeled at uncached input/output USD per million tokens of 0.375/1.50 for DeepSeek V4.1 Flash 1214 Ultra-fast and 1.40/4.40 for GLM 5.3. The two timeouts and one unpriced model are excluded. The estimate is **$0.11701 for 87 of 90 requests**. Actual charges are unknown.

## What happens if an editor always clicks the first suggestion?

This is a stricter analysis after seeing the results. It leaves the original scoring unchanged. In the first run both product readers offered a wrong first interpretation on Q04, Q07, Q12, Q15 and Q16. The script accepted it and got a completed calculation for the wrong question. The same happened on Q21 and Q22 in the second run. The zero unsupported **automatic** answer count does not protect a person who accepts a bad option. Direct and structured prompts made their own unsupported assertions without requiring confirmation.

The table below gives credit for a required stop only when no alternative was offered. Each timing includes the extra API request for any first selection needed to finish a clear task. The median across all successes reflects different mixes of tasks. The common subset includes only questions solved by all four methods, just Q03 and Q20 in the first sample and Q24, Q25 and Q27 in the other. It is too small to establish a latency advantage. Cost per clear success divides all priced usage, including failed work, by correctly completed clear requests. The three unpriced calls remain missing.

| Post-run diagnostic · first / second sample | Fixed rules | Rowproof + Nexus | Direct Nexus | Structured prompt |
|---|---:|---:|---:|---:|
| Stricter completions | 6/20 · 6/10 | 9/20 · 7/10 | 15/20 · 8/10 | 14/20 · 8/10 |
| Median successful clear task, ms | 41.1 · 37.8 | 1,160.1 · 1,337.1 | 1,748.4 · 1,432.2 | 1,742.5 · 1,645.3 |
| Median on the common subset, ms | 15.6 · 43.2 | 1,243.4 · 1,277.5 | 1,534.8 · 1,407.4 | 1,275 · 1,681.5 |
| Estimated USD per clear success | 0 · 0 | 0.002501 · 0.002001 | 0.002460 · 0.001755 | 0.002625 · 0.002579 |

## How the released code handles these known cases

After the fixes, we ran the application offline with fixed rules, then fed the same code the previously captured model outputs through a mock transport. The application could skip a reply or reject it. On the [first 20](../evaluation/frontier/regression/first.json), rules went from 9 correct immediately to 16 after one choice. Archived replies gave 11 then 20. On the [other 10](../evaluation/frontier/regression/reserve.json), rules went from 3 to 9 and archived replies from 4 to 10. These are **regressions on familiar inputs**. One interpretation prompt has changed. This does not predict fresh model answers, current latency or performance on new sheets. No new provider requests were made.

The recorded replies still added the Phoenix exclusion, the possible shared mix on Q05 and three mappings that rules missed. Q06 and Q14 now stopped before a model request. Neither product reader had a wrong first option on the clear tasks in this replay. Each still offered alternatives on two required pauses, Q19 and Q30. Review the direction, scope and denominator before accepting an option. The [recheck script](../evaluation/frontier/recheck.py) runs each case in isolation. The regression test compares the results with both archives.

## Rerun

These commands check the saved results without inference. The earlier [24 pairs](reader-audit.md) and [18-case tie](evaluation.md) use different questions and scoring rules.

```sh
make compare
python3 evaluation/frontier/rescore.py evaluation/frontier/live.json
python3 evaluation/frontier/rescore.py --fixtures reserve evaluation/frontier/reserve/live.json
uv run pytest -q evaluation/frontier
uv run python evaluation/frontier/recheck.py --out /tmp/rowproof-offline-recheck
```

Collecting new replies costs credits. Only with a separate allowance, use a clean checkout of the corresponding revision, run `uv sync --frozen`, set a server-side Nexus key in a private environment file, and use a new output name. Routing and latency can vary. Run the first command at `0f45bd5` and the second at `2a459e2`.

```sh
uv run --env-file .env env LIVE_ENABLED=true DAILY_CALL_LIMIT=60 python -B evaluation/frontier/run.py --live --confirm-spend --max-calls 60 --out /tmp/new-first.json
uv run --env-file .env env LIVE_ENABLED=true DAILY_CALL_LIMIT=30 python -B evaluation/frontier/run.py --fixtures reserve --live --confirm-spend --max-calls 30 --out /tmp/new-reserve.json
```
