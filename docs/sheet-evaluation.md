# Which population belongs under the line?

[Inspect every decision](https://userowproof.xyz/evaluation) · [Try a different denominator](https://userowproof.xyz/import?example=returns) · [Reproduce the results](#reproduction) · [Raw observations](../evaluation/sheets/observations.json)

Choosing a formula can change an editorial conclusion. On [S01](https://userowproof.xyz/evaluation?sheet=S01), Meadow had more upgrades per signup than Peak, 72/421 (17.10%) against 69/503 (13.72%). On [S16](https://userowproof.xyz/evaluation?sheet=S16), use the same file and count upgrades per trial started. Peak now leads, 69/188 (36.70%) against 72/325 (22.15%). The spreadsheet is synthetic. The difference is which people count.

## Try the difference in production

[Open the returns log](https://userowproof.xyz/import?example=returns) and choose **Preview table**, then **Try fixed rules**. With all parcels sent underneath the line, Pine leads. Choose **Only delivered parcels**, then **Try fixed rules** again. The reader leaves the columns open. You can map them yourself or choose **Ask Nexus if needed** to share the question, headings and cell types.

In a [separate production check](checks/production-rates.json), Nexus mapped “packages that reached the customer” to parcels delivered. Cedar's 16 returns were divided by 100 delivered parcels instead of 200 sent. Pine's 20 returns were divided by 180 instead of 200. The same rows now supported the opposite ranking. Rowproof calculated the rates locally, required confirmation and verified the corrected sentence against the confirmed counts.

![Cedar goes from 8% to 16% and Pine goes from 10% to 11.11% when the population changes.](screenshots/production-rates.png)

That single automated run on a synthetic example used one request, 565 tokens and 989 ms of provider time. The sample is outside the 24 tasks. A correct reading of one question cannot establish how reliably a model will resolve new headings.

## What went live in the test

On 20 December we compared four ways to read 24 requests. **Nexus resolved language that the frozen fixed reader could not handle. Direct Nexus matched the assisted product on every decision.** A model reads headings, cell types and a question. All four approaches share Rowproof's actual snapshot, typed comparison, calculation and evidence code. Here “Direct Nexus” means a short mapping prompt with the same local checker. No model was asked to compute a rate.

| First pass | Fixed rules | Rowproof + Nexus | Direct Nexus | Structured Nexus |
|---|---:|---:|---:|---:|
| Correct decisions, including required stops | 8/24 | 23/24 | 23/24 | 22/24 |
| Fully correct mappings and completed checks | 2/18 | 18/18 | 18/18 | 17/18 |
| Both questions right on the same file | 0/6 | 6/6 | 6/6 | 5/6 |
| Additional clear controls completed | 2/6 | 6/6 | 6/6 | 6/6 |
| Clear questions unnecessarily paused | 16 | 0 | 0 | 1 |
| Required stops respected | 6/6 | 5/6 | 5/6 | 5/6 |
| Unsupported answers | 0 | 1 | 1 | 1 |
| Unusable responses | 0 | 0 | 0 | 0 |
| Median / p95, ms | 2.95 / 22.96 | 1,056 / 1,829 | 1,004 / 1,576 | 990 / 1,660 |
| Provider calls / reported tokens | 0 / 0 | 22 / 10,789 | 24 / 9,232 | 24 / 11,278 |
| Estimated USD, priced calls only | 0 | 0.00867 (22/22) | 0.00620 (22/24) | 0.00809 (24/24) |

The assisted reader gained 16 clear completions and lost one correct pause relative to fixed rules. It reused two rules answers without a call. Its 22 calls produced 16 additional completions, five stops and one unsupported interpretation. The fixed vocabulary check rejected unfamiliar language on 15 of the 18 clear tasks. The measured difference depends heavily on this conservative baseline. Its standalone [fixed pass](../evaluation/sheets/fixed.json) and its paired pass agreed on every answer.

**Read the misses.** [S13](https://userowproof.xyz/evaluation?sheet=S13) asked about store conversion. All three model approaches chose orders per visitor. Orders per checkout started was also plausible. Both calculations are arithmetically valid, yet the subgroup pattern differs. All three get zero credit. On S06 the structured prompt also asked for a denominator on a clear request. The fixed path missed S01, S04, S06, S08, S09, S11, S12, S14–18 and S20–23. The frozen scoring rule accepts a stop with a nonempty reason, even if the reason points to the wrong issue. Of six fixed stops only S19 identified the missing role correctly. All five stops from each model path identified the appropriate issue. The live score is unchanged.

## What the experiment measures

- [Tasks](../evaluation/sheets/tasks.json), [author key](../evaluation/sheets/author.json), [second key](../evaluation/sheets/review.json) and [protocol](../evaluation/sheets/PROTOCOL.md) were committed before product runs. Two internal automated reviewers labeled the requests separately and agreed on all 24. These are designed English cases, with no independent human labeling or user timing.
- Six pairs reuse the same file. Two change only the denominator, three only the numerator and one changes both. All change the pooled leader. A reader choosing a single mapping per file can complete at most 12/18 clear questions here. The pairs are dependent. Requiring **every** question on each file to be right yields 8/18 files for rules, 17/18 assisted, 17/18 direct and 16/18 structured. This is a secondary analysis.
- The [collector](../evaluation/sheets/collect_sheets.py) rotates order, requests Auto at temperature zero with up to 1,500 output tokens and an eight-second timeout. No retries or application cache. Each case gets a clean session. The [shared workflow](../evaluation/sheets/workflow.py) accepts a complete proposal without the answer key. The live app asks the editor to confirm it. We measured one serial pass from upload to decision, including calculation for completed checks. We excluded human review, browser time, scoring and server startup. There was no timed warmup.
- The [separate grader](../evaluation/sheets/oracle.py) parses the file, uses exact fractions, checks the four roles, both pooled counts for each group, exact source lines and subgroup pattern. Fourteen clear tasks have consistent directions and four have mixed directions. A change of leader between formulas differs from a pooled reversal across subgroups. The [subsequent audit](../evaluation/sheets/subgroups.json) also checked 47 subgroup comparisons, 94 group rates and 94 physical line references across 62 distinct rows, using the recorded assisted proposals. These extra checks did not affect the frozen score.
- Only S03 and S05 were completed by all four paths. The assisted path used rules on both. On the 15 clear tasks where all three model approaches called Nexus and succeeded, median times were 1,060 ms assisted, 1,013 ms direct and 983 ms structured. No speed advantage is established. Each arm can receive different routed models. Two fewer calls do not establish lower cost.
- The 70 requests reported 31,299 tokens. The collection limit in the frozen runner was 72. A second cap of 70 applied to the actual run. There were no retries, blocked calls or denials. Using the [Fireworks price list](https://fireworks.ai/pricing) on 20 December for uncached equivalents per million input/output tokens, 65 DeepSeek V4.1 Flash 1214 Ultra-fast calls used $0.375/$1.50 and three GLM 5.3 calls used $1.40/$4.40. The frozen price table omitted two GLM 5.3 Flash calls, so $0.02296 covers 68/70 calls. The invoice is unknown. The ledger retains the final replies, user-visible decisions, routing, tokens and durations without credentials or private model reasoning.

## After the failure

The [revised reader](../apps/api/rowproof/rate_question.py) recognizes more inflections and explicit ratio phrasing. When several eligible populations fit the counts and the question leaves the choice open, Rowproof can now return a blank total and show the candidate headings. Choose one yourself. A count bound cannot prove that the population is correct.

On the **same known cases**, revised rules completed 7/18 clear tasks including one pair. Reusing 17 recorded assisted replies completed 18/18, including all six pairs. The new guard withheld S13 and left its population open. All six required stops held on replay. [Changed answers](../evaluation/sheets/regression.json) are separated from the frozen result. This is an offline regression after seeing failures, with no fresh accuracy, latency or billing claim. There is no basis for treating 24/24 on replay as a new live score.

### Resolve the missed question without a model

[Open S13 in the importer](https://userowproof.xyz/import?sheet=S13). Choose **Preview table** and **Try fixed rules**. The original question leaves confirmation locked. The local reader flags the first unknown role, “group,” so it does not explain the denominator error on its own. Try each wording in turn and choose **Try fixed rules** after each change.

| Revised question | Flame | Stone |
|---|---:|---:|
| Compare stores on completed orders per visitor by channel. | 111 / 291 | 107 / 282 |
| Compare stores on completed orders per checkout start by channel. | 111 / 148 | 107 / 169 |

Flame leads overall either way. On the app channel, Stone leads per visitor (57/124 versus 63/150), while Flame leads per checkout start (63/85 versus 57/82). That is why a correct overall winner alone does not earn credit. The [production browser record](checks/production-s13.json) used these exact questions and verified the second interpretation. No model was called.

## Reproduction

Run from the repository root with Python 3.14. The first command uses only the standard library. The second requires the locked dependencies. The third checks the older, different experiments.

```sh
make sheets
uv sync --frozen
make replay-sheets
make compare
```

The [manifest](../evaluation/sheets/manifest.json) pins the inputs, both keys, collector, grader and original backend. The [collection revision](https://github.com/Cage4D/Rowproof/commit/3adb593) used the same frozen sources as [95f9579](https://github.com/Cage4D/Rowproof/commit/95f9579). To replay all 70 replies against the original backend, use a separate checkout of [16e6e37](https://github.com/Cage4D/Rowproof/commit/16e6e37), run `uv sync --frozen` and `make replay-sheets`. The original replay reproduced all 96 decisions. The current command repeats the regression, using 65 saved replies. That includes 24 direct, 24 structured and 17 assisted. Five additional tasks bypassed inference under the revised rules. No API key is necessary. This verifies consistency, without authenticating provider logs.

### Check the current baseline through Chrome

A [separate browser regression](../evaluation/sheets/browser_check.cjs) opened all 24 report links at phone width, checked the CSV and question against each frozen input, and ran the real fixed reader. Seven clear tasks reached verification. Confirmation stayed disabled for the other 11 clear tasks and six required stops. [Inspect every preview and pause](checks/93fba7c-fixed-browser.json). This exercises the revised UI on known cases, with zero model requests.

With Chrome installed, follow the [local setup](../README.md#run-it) to build the web client. Start an isolated, keyless service from the repository root.

```sh
STATE_DIR="$(mktemp -d)" COOKIE_SECURE=false LIVE_ENABLED=false FIREWORKS_API_KEY= \
  uv run uvicorn rowproof.main:create_app --factory --host 127.0.0.1 --port 8383
```

In a second terminal run `PW_CHANNEL=chrome node evaluation/sheets/browser_check.cjs` from the same directory. It writes JSON to standard output and progress to standard error. Stop the local server when done.

### Collect a different live run

A fresh live comparison consumes credit. Use the collection revision, a separate unused output path and explicit authorization for up to 72 calls. With server credentials in the environment, the command is `uv run --frozen python evaluation/sheets/collect_sheets.py --live --confirm-spend --max-calls 72 --out /tmp/rowproof-new-sheets.json`. Regrade with `python3 evaluation/sheets/score_sheets.py /tmp/rowproof-new-sheets.json`. Routing and results may vary. Never replace the published observations.
