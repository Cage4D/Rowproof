# Evaluation

100 synthetic cases, frozen on 19 December 2026 before the import, tipping-point and custom-mix features were written. The claim reader already existed, and the same team wrote it and these claims, so this is **regression evidence, not a blind test or user research**.

```bash
python3 evaluation/build_cases.py --check
python3 evaluation/check_labels.py
```

The first command rebuilds the cases from their seeds. The second derives 85 labels again by a different method: counting expanded records and trying mixes on a grid. The other 15 labels are judgements about wording (ambiguous, causal, unsupported) and still need a human reviewer outside the project.

## Scoring

| Field | Right when |
|---|---|
| `verdict` | Equals `supported`, `contradicted` or `abstain` |
| `warning` | Equals the strongest qualification an overall claim needs: `complete_reversal`, `mixed`, `mix_sensitive` or `none` |
| `gap_pp` | Within 0.05 percentage points of the exact gap, A minus B |

A **false reassurance** is a misleading case answered `supported` with no warning, or a wrong claim answered `supported`.
