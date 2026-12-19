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

**Nexus has not been measured.** The two baselines and the live arm exist but have not been run, because they cost credit. To run 20 cases on all three, 60 calls or up to 120 with retries:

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
