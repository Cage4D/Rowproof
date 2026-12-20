# Which errors did Rowproof catch?

**In an 18-case test, Rowproof accepted all six supported claims and cleared none of the 12 that needed correction or clarification.** Direct Nexus accepted all six supported claims and three of the other 12. The difference came from three specific editorial decisions.

## What an editor might publish

Consider a draft saying Crest’s damage rate was “10% higher” than Mesa’s. The counts were 30 out of 100 versus 20 out of 100. Both prompts cited the right counts and approved the wrong wording. Rowproof rejected it. An editor can write **10 percentage points higher** or **50% higher**, depending on the intended comparison.

| Frozen dispatch test | Supported claims accepted | Other claims wrongly accepted | Fully correct outcomes |
|---|---:|---:|---:|
| Direct Nexus | 6/6 | 3/12 | 15/18 |
| Structured prompt | 6/6 | 2/12 | 15/18 |
| Rowproof with Nexus | 6/6 | 0/12 | 18/18 |
| Rowproof with fixed rules | 6/6 | 0/12 | 18/18 |

The 12 comprised four contradicted claims and eight cases requiring a pause. All 18 count toward the final column. Full credit also required the right warning, numerical gap and source references where applicable.

| Cases where the outcomes differed | Direct Nexus | Structured prompt | Both Rowproof workflows |
|---|---|---|---|
| 03 · Percent or percentage points? | Accepted | Accepted | Rejected the claim |
| 11 · Fewer damaged parcels by count or by rate? | Accepted | No usable answer | Withheld judgment |
| 12 · Higher than which group? | Accepted | Accepted | Withheld judgment |

The remaining 15 cases were correct across all four workflows. Both prompts missed the same three cases. That gives three distinct examples of an advantage. The fixed rules tied Rowproof with Nexus, so this test cannot isolate a benefit from adding Nexus. These are team-authored synthetic cases. The counts describe this set only.

## Did editors do better with Rowproof?

The [study dashboard](https://userowproof.xyz/study/results) showed seven sessions across three builds when checked on 20 December 2026. Select `da04ba9621e20e5a`, the only build that met the reporting threshold. Each of its five sessions attempted a different draft with each tool.

| Five paired sessions | Usual tool | Rowproof |
|---|---:|---:|
| Fully correct, sourced sentence | 0/5 | 1/5 |
| All category leaders correct | 2/5 | 4/5 |
| Correct publish or revise decision | 5/5 | 4/5 |
| Submitted | 5/5 | 5/5 |
| Extra help reported | 2/5 | 2/5 |

**Rowproof had two more answers with every category leader correct and one fewer correct publication decision.** Only one answer met the full standard. No pair was correct both ways, so there is no paired time comparison. Sessions may include repeat visitors and some spanned a deployment. The two smaller builds remain separate. This pilot cannot establish that editors work faster or more accurately overall.

[The original 15 browser previews](../evaluation/study_preview/browser-checks.json) and [45 later previews](../evaluation/study_preview/README.md) repeated two practice tables. The script matched the scoring key with both tools in every pair. It computed the baseline in code and operated Rowproof through its interface. These runs test software behavior and add zero participants.

## Where the advantage ends

- **Reading spreadsheet headings.** On [24 questions](sheet-evaluation.md), Rowproof with Nexus completed 18/18 clear checks against 2/18 for the original fixed reader. It missed a required pause that the rules handled. Direct Nexus with the same local checks also scored 23/24 and made the same error.
- **Broader language tasks.** On a [different 20-task test](four-way.md), Rowproof respected 5/5 required stops versus 2/5 for direct Nexus. Direct Nexus handled 13/15 clear requests versus 7/15 for Rowproof and won overall, 15/20 versus 12/20. Both scored 8/10 on a subsequent set. One Rowproof success there relied on a local count check unavailable to the standalone prompt.

The tables answer different questions. Each uses its original scoring rule and denominator. This is a retrospective comparison of saved observations. It makes no estimate of a population-wide effect.

## Check the evidence

[18 cases and scoring key](../evaluation/challenge/cases.jsonl) · [Live responses](../evaluation/results/challenge-live.json) · [Fixed rules](../evaluation/results/challenge-offline.json) · [Scoring and budgets](evaluation.md) · [Study protocol](study/README.md)

From the repository root after [setup](../README.md#run-it), regrade the archived responses and export one row per case. These commands make no model calls.

```sh
uv run --frozen python evaluation/compare_claims.py > claim-decisions.csv
uv run --frozen pytest -q evaluation/test_compare_claims.py
make sheets
make compare
```

The CSV gives the expected verdict, each returned verdict, full-credit status and whether the workflow wrongly accepted the claim. A missing answer receives no credit. The [public study API](https://userowproof.xyz/api/v1/study/results) is a separate, changing source. Check the enrollment build and date before citing its counts.
