# Evaluation

**[Four-way comparison](../docs/four-way.md)** · [Inspect 30 tasks](https://userowproof.xyz/evaluation). Run `make compare` to regrade all 120 observations without a key. The earlier 18 cases below tested a different question.

Run `make eval` from the repository root after `make setup`. It regenerates the public inputs in memory, checks their digest and labels, then submits all 100 synthetic cases to the API without a provider. The report goes to `/tmp/rowproof-eval.json` by default. The command lists every miss. It runs to completion even if some answers miss the key.

The team wrote both the reader and the cases. These are regression measurements. They cannot establish how an unfamiliar editor performs. The [user study](../docs/study/README.md) measures that separately.

## Dispatch comparison

See the [18-case comparison and scoring notes](../docs/evaluation.md) for the latest three-arm test. The [new cases and answer key](challenge/cases.jsonl) are separate from the 100 regression cases below. The [manifest](challenge/manifest.json) seals the dispatch inputs and both prompt files. The [live observations](results/challenge-live.json) include all 54 outcomes and 55 provider attempts. No dollar cost is inferred from tokens.

For a no-cost reproduction, run the following from the repository root.

```bash
python3 evaluation/challenge/check.py
uv run python evaluation/challenge.py
uv run python evaluation/challenge.py --rescore evaluation/results/challenge-live.json
uv run python evaluation/challenge.py --live --max-calls 90 --estimate
uv run pytest -q evaluation
```

At most 90 calls means 30 per arm and at most 135,000 completion tokens plus inputs. The estimate assumes 51 calls before retries if all three invalid tables stop locally. The [network guard](challenge.py) counts each send before dispatch, reserves a first attempt for remaining cases and stops after an access denial. A denied or missing reply cannot earn an abstention point. The file is checkpointed after every observation. The script refuses to overwrite an existing report. Confirm a fresh authorized budget and account rates before using the paid command with a new output path.

```bash
uv run --env-file .env python evaluation/challenge.py --live --max-calls 90 --confirm-spend --out /tmp/rowproof-dispatch-live.json
```

## Results

The [latest structured run](results/offline-280b539.json) at `280b539` with local edits scored **100/100** on the original frozen regression cases. All 75 required gaps and 25 abstentions matched, with 0/45 false reassurances. The median and p95 were 19.2 and 36.3 ms. The [copy audit](results/copy-280b539.json) checked all 75 corrections and independent replays. The two warning-order fixes below were informed by known misses. No claim of blind generalization follows.

A [clean clone of `71af1c6`](results/offline-71af1c6.json) reproduced all 100 verdicts and 98 fully correct answers. Its median was 34.9 ms and p95 was 63.7 ms. The browser build was running concurrently.

The two 20 December runs in the table used `3e77df5` with local edits, Python 3.14.4 on arm64. Other release checks were running at the same time. Each case had a new session against a single in-process server. Times include table validation, submission and polling, with no warm-up or browser.

| Offline rules | [First run](results/offline-first-run.json) | [Earlier fixes](results/offline-after-fixes.json) | [20 Dec before clarification fixes](results/offline-2026-12-20-before.json) | [20 Dec after fixes](results/offline-2026-12-20.json) |
|---|---:|---:|---:|---:|
| Revision reported by the harness | aae72cf | ec06829 | 3e77df5 + edits | 3e77df5 + edits |
| Right verdict | 33/100 | 98/100 | 98/100 | 100/100 |
| Fully right | 33/100 | 96/100 | 96/100 | 98/100 |
| False reassurances among misleading cases | 0/45 | 0/45 | 0/45 | 0/45 |
| Right to abstain | 24/25 | 23/25 | 23/25 | 25/25 |
| Asked when it could have answered | 66/75 | 0/75 | 0/75 | 0/75 |
| Median | 37.5 ms | 60.2 ms | 22.2 ms | 18.9 ms |
| p95 | 174.8 ms | 72.1 ms | 54.5 ms | 44.2 ms |
| Range | 6.4–634.7 ms | 3.1–84.6 ms | 1.0–764.4 ms | 0.9–121.4 ms |

- In `complete_reversal-01`, Eastside had 91/195 missed appointments and Westgate 327/975. Eastside was 512/39 percentage points higher overall and lower for both routine and urgent appointments. The answer included both findings.
- The first run exposed missing measure names such as “renewal rate”. A later manual review also caught a [complement error](../tests/unit/test_rate_names.py) on “on-time” versus “late” that these cases missed.
- In `ambiguous-01`, the reader interpreted “fewer returned orders” as a count. In `ambiguous-03`, it inferred an unnamed comparison group. The current structured reader asks for clarification in both. The implementation team knew the cases before these fixes.
- The two misses on the earlier build were `partial_contradiction-02` and `-04`. Both earlier answers led with a shared-mix reversal. The frozen key requires mixed subgroup directions first. Both corrected sentences included the subgroup breakdown. The current version leads with observed subgroup disagreement on pooled claims. A question about shared weights still leads with the weighting result.
- The historical live measurements below cover 20/100 cases each. The new live experiment used a separate set of 18 dispatch cases. These results cannot be pooled across protocols.

### Checking the suggested sentence

`uv run python evaluation/audit_copy.py` submits the same 100 structured cases separately. It checks the expected group order, rate, direction, scope, magnitude and floor from the fixed wording, asks for the default correction, rechecks every clause and replays the evidence with the separate verifier through the API. This additional check leaves the frozen score unchanged.

In the [20 December audit](results/copy-2026-12-20.json), 75/75 answerable cases matched the plan and exact pooled gap, the original CSV lines and counts, the supplied source note, the checked correction and both replay calculations. All 16/16 required reversal or mixed qualifications appeared in the rechecked clauses. All 10/10 shared-mix intervals matched both exact limits. The API stopped for all 25/25 cases requiring abstention. The audit checks internal agreement with synthetic input. It cannot authenticate a source, evaluate editorial clarity or establish citation accuracy for the live baselines.

### With Nexus, 20 cases

Historical live run on 19 December 2026 at `2a1603a`, using the first two cases of each category and rotating order. The [sanitized answers, timing and traces](results/live-20.json) cover the same 20 cases for every arm. The other 80 in each arm were unattempted. These small-sample p95 values are descriptive only.

| Measure | Direct Auto | Auto with a structured prompt | Rowproof with Auto |
|---|---:|---:|---:|
| Right verdict | 15/20 | 17/20 | 19/20 |
| Fully right | 13/20 | 15/20 | 18/20 |
| False reassurances among misleading cases | 1/6 | 0/6 | 0/6 |
| Valid abstentions | 4/8 | 5/8 | 7/8 |
| Cases with an accepted provider reply | 20/20 | 20/20 | 17/20 |
| Local invalid-table rejections | 0 | 0 | 2 |
| Fallback after failed attempts | 0 | 0 | 1 |
| Cases with no final answer | 0 | 0 | 0 |
| Median | 1.77 s | 1.97 s | 1.60 s |
| p95 | 3.16 s | 2.93 s | 3.09 s |
| Range | 1.34–3.91 s | 1.31–4.53 s | 0.017–3.18 s |
| Failed or rejected attempts | 1/21 | 1/21 | 5/22 |
| Timeouts | 0 | 0 | 0 |
| Tokens | 15,979 | 21,117 | 22,824 |

Both baselines beat Rowproof on `partial_contradiction-02`. All three missed `ambiguous-01`. On `mix_sensitive-01` and `-02` each baseline added a mixed warning to an already scoped claim. Both baselines computed the scored gaps correctly. Their errors involved invalid tables, ambiguity, unnecessary warnings and a wrong magnitude.

The baselines received the claim and table. Rowproof also received the synthetic dataset metadata. Rowproof's reader had already been tuned against these cases. Each baseline could retry once, with a 1,500-token reply allowance and a 60-second client timeout. Rowproof had one retry, 650 reply tokens and an 8-second call timeout. Four Rowproof replies were cut off. Both attempts failed on `mix_sensitive-01` and the local rules answered. Two invalid tables were rejected in under 20 ms without a call, lowering the median. The product had the highest token usage. The traces show `deepseek-v4p1-flash-1214-ultrafast` and `glm-5p3` with no price. The sample and resource differences preclude a general performance or cost claim.

#### Rowproof again, with a higher reply limit

[Rowproof alone at 53c6fce](results/live-20-rowproof-1500.json) used 1,500 tokens. The same two misses left 18/20 fully right. The stored trace shows 4/21 rejected replies, including one cutoff. Both replies for `wrong_number-02` failed validation, so the fixed rules answered. There were 21,778 tokens. The median was 1.60 s with a 0.016–6.54 s range and a descriptive p95 of 4.64 s. The baselines were not rerun. One run per budget cannot establish a timing effect.

## Reproducing the comparison

All commands below work without a provider key. Re-scoring reads the stored answers, rejects mismatched case IDs and labels, and recomputes scores against the sealed key. It cannot prove that an archived trace came from any particular server.

```bash
make eval
uv run python evaluation/audit_copy.py
uv run python evaluation/run.py --rescore evaluation/results/live-20.json
uv run python evaluation/run.py --rescore evaluation/results/live-20-rowproof-1500.json
uv run pytest -q evaluation
uv run python evaluation/run.py --live --limit 20 --estimate
```

The [current prompts and scorer](run.py) supply identical synthetic claims, tables and metadata to the three workflows. The [product prompt](../apps/api/rowproof/nexus/prompts.py) limits what the interpreter receives. The engine checks the counts locally. Direct and structured baselines compute the answer themselves. Every arm requests `auto` at temperature zero with at most one retry, 1,500 completion tokens per attempt and an 8-second timeout per call. The product has an additional 20-second sequence limit. The harness rotates the first arm, creates a new baseline HTTP client per case and reuses the app's provider client. An echoed route is recorded as undisclosed.

For 20 cases, expect 58 calls before retries if both invalid tables stop locally. The conservative ceiling is 120 calls and 180,000 completion tokens, plus inputs. For 100 cases the corresponding figures are 290 expected, 600 maximum and 900,000 completion tokens plus inputs. Dollar cost needs verified account pricing and the actual routing mix. After confirming authorization, credit and those limits, a paid run uses `uv run --env-file .env python evaluation/run.py --live --limit 20 --confirm-spend --out /tmp/rowproof-live.json`.

## Scoring

The [100 synthetic cases](cases.jsonl) were frozen on 19 December 2026. [The manifest](MANIFEST.json) records the SHA-256 digest, ten category quotas and exact verdict and warning requirements. [The generator](build_cases.py) uses integer and fractional arithmetic. [The independent label check](check_labels.py) expands records, counts again and enumerates a grid containing the minimum-share corners. It agrees on 85/85 numerical and validity labels, including all ten floors and both endpoints per floor. The other 15 wording judgments still need an external reader.

A fully right answer has the required verdict, the strongest required warning, and an overall first-named minus second-named gap within 0.05 percentage points when applicable. Warnings are `complete_reversal`, `mixed`, `mix_sensitive` or `none`. A false reassurance means supporting a wrong claim or supporting a misleading claim with no warning. Wrong warning priority is scored separately. Timeouts, missing answers and fallback outcomes stay in the denominator. The historical three-arm format did not request citations or a checked sentence. The [local speed tests](../docs/benchmarks.md) measure API work and independent batches separately.
