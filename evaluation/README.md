# Evaluation

100 synthetic cases, frozen on 19 December 2026 before the import, tipping-point and custom-mix features were written. The claim reader already existed, and the same team wrote it and these claims, so this is **regression evidence, not a blind test or user research**.

```bash
python3 evaluation/build_cases.py --check
python3 evaluation/check_labels.py
```

The first command rebuilds the cases from their seeds. The second derives 85 labels again by a different method: counting expanded records and trying mixes on a grid. The other 15 labels are judgements about wording (ambiguous, causal, unsupported) and still need a human reviewer outside the project.

## Results

Rowproof's fixed rules, no model, all 100 cases:

| | First run | After fixes |
|---|---:|---:|
| Product code | aae72cf | 5c135cb |
| Fully right | 33 of 100 | 96 of 100 |
| False reassurances among misleading cases | 0 of 45 | 0 of 45 |
| Right to abstain | 24 of 25 | 23 of 25 |
| Asked when it could have answered | 66 of 75 | 0 of 75 |
| Median time, in process | 37.5 ms | 60.3 ms |

**Only the first run was unseen.** Its failures showed that the reader did not know names such as "renewal rate" on a new table. The fix is general, but the second run uses cases the code was fixed against, so it is a regression result and not a blind score.

The four misses that remain, kept as misses:

- `partial_contradiction-02` and `-04`: both warnings are shown, but Rowproof puts "a shared mix reverses this" first and the key expects "mixed".
- `ambiguous-03`: "Leith had a lower late delivery rate." There are two depots, so it compares with the other one. The key says to ask.
- `ambiguous-01`: "fewer returned orders" was read as a count. The key says to ask whether a rate was meant.

The cases also missed a serious fault, found by hand afterwards: on a table of late deliveries, "on-time delivery rate" was answered as the late rate. It was introduced by the first version of the fix and is now [tested](../tests/unit/test_rate_names.py).

### With Nexus, 20 cases

Live run on 19 December 2026 at commit 2a1603a: the first two cases of each category, the same 20 for every arm. One retry each. The other 80 have not been run live.

| | Ask Nexus directly | Nexus with a structured prompt | Rowproof with Nexus |
|---|---:|---:|---:|
| Right verdict | 15 of 20 | 17 of 20 | 19 of 20 |
| Fully right | 13 of 20 | 15 of 20 | 18 of 20 |
| False reassurances among misleading cases | 1 of 6 | 0 of 6 | 0 of 6 |
| Right to abstain | 4 of 8 | 5 of 8 | 7 of 8 |
| Median time | 1.77 s | 1.97 s | 1.60 s |
| 95th percentile | 3.16 s | 2.93 s | 3.09 s |
| Calls | 21 | 21 | 22 |
| Tokens | 15,979 | 21,117 | 22,824 |

Cost is unknown, because the replies carry no price. Nexus Auto chose `deepseek-v4p1-flash-1214-ultrafast` or `glm-5p3` for every call.

Read this with care:

- Twenty cases is a small sample, and we wrote both the cases and the key. Rowproof's reader had already been fixed against these cases. The baselines had no such help.
- **Both baselines beat Rowproof on `partial_contradiction-02`.** All three got `ambiguous-01` wrong.
- Two misses for each baseline, `mix_sensitive-01` and `-02`, had the right verdict and an extra "mixed" warning that the key does not want on that kind of claim.
- Rowproof used the most tokens. Five of its 22 replies were rejected, four of them at the 650-token limit. In `mix_sensitive-01` both tries failed and the fixed rules answered instead, so that case is not a Nexus success.
- Two of Rowproof's cases were invalid tables, which it refused in under 20 ms without calling a model. That lowers its median time.
- The baselines computed every gap correctly to 0.05 points. Their errors were in judgement: invalid tables, ambiguous wording and one claim of the wrong size.

#### Rowproof again, with a higher reply limit

The limit was then raised from 650 to 1,500 tokens, the same as the baselines had, and the Rowproof arm ran again at commit 53c6fce. The baselines were not rerun, so the table above stays the matched comparison.

| | 650 tokens | 1,500 tokens |
|---|---:|---:|
| Fully right | 18 of 20 | 18 of 20, same two misses |
| Replies rejected | 5 of 22 | 3 of 21 |
| Rejected at the limit | 4 | 1 |
| Cases where fixed rules answered instead of Nexus | 1 | 1 |
| Median time | 1.60 s | 1.60 s |
| 95th percentile | 3.09 s | 4.64 s |
| Tokens | 22,824 | 21,778 |

Fewer replies were cut off, but the answers did not change and the slowest cases got slower. One run of each is too few to call the timing difference real. In `wrong_number-02` both replies failed validation without reaching the limit, so the fixed rules answered. Raw results: [live-20-rowproof-1500.json](results/live-20-rowproof-1500.json).

Raw replies and timings for the matched run: [live-20.json](results/live-20.json). To repeat it, which costs credit:

```bash
uv run --env-file .env python evaluation/run.py --live --limit 20 --confirm-spend
```

## Scoring

| Field | Right when |
|---|---|
| `verdict` | Equals `supported`, `contradicted` or `abstain` |
| `warning` | Equals the strongest qualification an overall claim needs: `complete_reversal`, `mixed`, `mix_sensitive` or `none` |
| `gap_pp` | Within 0.05 percentage points of the exact gap, A minus B |

A **false reassurance** is a misleading case answered `supported` with no warning, or a wrong claim answered `supported`.
