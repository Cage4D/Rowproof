# Facilitator scoring key

Keep this file away from participants. The key was checked on 20 December 2026 at 08:49 UTC before testing. The group totals below were added separately and checked against the fraction calculation in [make_tasks.py](make_tasks.py). Both tables are synthetic.

| Check | Task A | Task B |
|---|---|---|
| Draft | Fails in all three channels | Holds only for phones |
| Overall | Harbour 418/710 = 58.87%, Hillside 351/710 = 49.44% | Larch 524/750 = 69.87%, Rowan 396/660 = 60.00% |
| First category | Walk-in 68.00% vs 71.67% | Laptop 77.33% vs 80.00% |
| Second category | Phone 36.67% vs 39.00% | Phone 54.00% vs 50.00% |
| Third category | Online 45.00% vs 51.11% | Tablet 82.00% vs 85.00% |
| Source | [Synthetic task-a.csv](task-a.csv), sample week | [Synthetic task-b.csv](task-b.csv), sample week |

**Model sentence A.** In the sample week, Harbour resolved a higher share of enquiries overall (58.87% versus 49.44%), but Hillside led in every channel (synthetic task-a.csv).

**Model sentence B.** In the sample week, Larch repaired a higher share of devices overall (69.87% versus Rowan’s 60.00%), but Larch led only on phones and Rowan led on laptops and tablets (synthetic task-b.csv).

## Publishable variants

C and D keep the same draft wording as A and B. Both drafts may run as written. An exact comparison of events and totals puts the named group ahead in all three categories.

| Check | C · Advice centres | D · Repair shops |
|---|---|---|
| Overall | Harbour 312/550 = 56.73%, Hillside 297/630 = 47.14% | Larch 408/800 = 51.00%, Rowan 320/750 = 42.67% |
| First category | Walk-in 48.00% vs 45.00% | Laptop 51.00% vs 45.33% |
| Second category | Phone 48.00% vs 44.89% | Phone 63.33% vs 57.00% |
| Third category | Online 72.00% vs 68.33% | Tablet 32.50% vs 27.00% |
| Source | [Synthetic task-c.csv](task-c.csv), sample week | [Synthetic task-d.csv](task-d.csv), sample week |

## Grade before looking at times

Two graders should check each submission independently. Record initial disagreements and how they were resolved. If only one grader is available, disclose that limitation. Accept equivalent wording. Check each point separately.

1. Names both groups, compares the right measure and gets the overall direction right.
2. Makes the right publication decision and identifies every category leader.
3. Gives both pooled percentages to two decimal places, using summed counts as denominators.
4. Preserves the sample-week scope and avoids claims about causes, forecasts or general service quality.
5. Identifies the synthetic source. A reader can locate the exact file or supplied evidence, open it and reproduce both rates. A generic attribution to Rowproof alone fails this check.

Mark **completed** when a final answer was submitted by 300 seconds. Mark **source_resolves** from point 5. Mark **correct** only for an on-time submission meeting all five criteria. Timeouts, unfinished attempts, wrong figures and missing sources stay in the denominator. Record any assistance separately and show unassisted successes too.

Use one primary error per failed attempt. Prefer `timeout`, `stopped` or `tool_failure` for unfinished attempts. For submissions use `false_reassurance` for accepting an incorrect draft and `needless_revision` for rejecting a supported one. Otherwise use the first applicable code from `wrong_direction`, `wrong_subgroup`, `wrong_denominator`, `wrong_rates`, `overreach`, `source_error` and `other`. Retain additional problems on the sheet.

## Ten-second check

Credit both parts only if the viewer identifies America West as having the lower delay rate overall and Alaska as having the lower delay rate when airports receive equal weight. Exact numbers are optional. Count a blank answer or a coached answer as unsuccessful. Report the actual words only with permission to quote.
