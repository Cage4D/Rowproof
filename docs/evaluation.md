# How we tested Rowproof

On 20 December 2026, a [clean clone of `71af1c6`](../evaluation/results/offline-71af1c6.json) scored **98 fully correct out of 100** on the [frozen cases](../evaluation/cases.jsonl). All cases had the expected verdict. Two answers put a different warning first. The team saw these cases before the latest fixes, so this is a regression test.

From the repository root after setup, run `make eval`. It checks the [manifest](../evaluation/MANIFEST.json), regenerates the labels independently where possible, exercises the fixed rules and lists every miss. The input SHA-256 is `0c1354ece4b90ecf1e3de7f45e042ae92abc08c6d7e20e390b4836fd62890e22`. Recounting expanded records confirmed 85 labels. The 15 wording judgments still need human review.

| Question | Result |
|---|---|
| Was the verdict correct? | 100/100 |
| Did the answer include the expected leading warning and a gap within 0.05 pp where applicable? | 98/100 |
| Was a misleading claim supported without a warning? | 0/45 |
| Did cases requiring abstention stop? | 25/25 |
| Were the gaps correct? | 75/75 |
| Did checked wording, numerical citations and independent replay pass the separate audit? | 75/75 |

In `complete_reversal-01`, Eastside missed 91 of 195 appointments and Westgate missed 327 of 975. Eastside's overall rate was higher by 512/39 percentage points. Its rate was lower in both visit categories. The corrected text gave both results.

In `partial_contradiction-02` and `-04`, a change to shared weights reversed the result and some categories disagreed. The key gives priority to category disagreement. Rowproof leads with the shared-weight reversal for these overall claims. The second warning appears in the breakdown. We retained both misses.

The [earlier working-tree results](../evaluation/results/offline-2026-12-20.json) include a timing sample of 18.9 ms median and 44.2 ms p95 per synthetic case. Run `uv run python evaluation/audit_copy.py` for the [separate audit](../evaluation/results/copy-2026-12-20.json). [Local HTTP and batch tests](benchmarks.md) measure different tasks.

## What remains unknown

The [earlier live comparison](../evaluation/README.md#with-nexus-20-cases) covered 20 cases per arm. Rowproof scored 18, the structured prompt 15 and the direct question 13. Both baselines beat Rowproof on the first warning for `partial_contradiction-02`. The prior run with the larger reply budget had four rejected attempts in 21, including one cutoff. Provider pricing and a new three-arm run are unavailable for this build.

The [paired pilot](study/README.md) has zero participants and zero attempts. Automated browser times cannot establish how quickly an editor can decide what to publish.
