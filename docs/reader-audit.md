# When did Nexus help?

[Inspect all 24 pairs in your browser](https://userowproof.xyz/evaluation) · [Requests](../evaluation/blind/requests.json) · [Raw pairs](../evaluation/blind/observations.json) · [Revised run](../evaluation/blind/revised-results.json)

**The five gains were on follow-ups. They disappeared when we improved the fixed reader and repeated the same questions.** At [R08](https://userowproof.xyz/evaluation?case=R08), for example, the original rules missed a request to set Seattle aside. Nexus proposed the exclusion. After confirmation, Alaska had 196 delays in 1,629 flights and America West had 726 in 6,963. The updated rules also proposed that exclusion.

| Original comparison on 20 December 2026 | Fixed rules | Rowproof with Nexus Auto |
|---|---:|---:|
| Clear requests correct immediately | 1/16 | 1/16 |
| Opening claims with one confirmation allowed | 3/8 | 3/8 |
| Follow-ups with one confirmation allowed | 3/8 | 8/8 |
| All clear requests with one confirmation allowed | 6/16 | 11/16 |
| Required pauses without a verdict | 8/8 | 8/8 |
| Suggestions offered on required pauses | 5/8 | 5/8 |
| Incorrect automatic answers | 0 | 0 |
| Unhelpful first suggestions on clear requests | 6 | 5 |
| Median / p95 time to first response | 3.5 / 24.2 ms | 1,340.3 / 2,551.2 ms |

The script selected the first suggestion whenever available. It never searched the options for an answer matching the key. A match requires the intended comparison, correct verdict, exact observed difference and contributing row IDs. On ambiguous or unsupported requests, the metric only checks that the system paused with an issue and gave no automatic verdict. A suggestion at a stop might still be inappropriate. There were no wrong automatic answers because both readers usually waited.

Across 24 pairs, Auto improved R06, R08, R10, R13 and R23. It lost no pairs and tied 19, including the five opening claims that both missed (R04, R09, R14, R15, R24). The gains spanned three tables. Admissions was unchanged. These counts describe a small, purposive sample. They cannot predict the fraction of real editors who would choose the intended answer.

## What was independent

The [questions and protocol](../evaluation/blind/PROTOCOL.md) were frozen in [09643a2](https://github.com/Cage4D/Rowproof/commit/09643a2). A second internal automated reviewer separately labeled the prompts from the source tables without the author's key. The [author](../evaluation/blind/author.json) and [reviewer](../evaluation/blind/review.json) agreed after treating omitted unrestricted floors in R10 and R13 as zero. Both roles had prior exposure to Rowproof. No external evaluator or human study is represented here.

The [separate calculator](../evaluation/blind/oracle.py) works from CSV with rational arithmetic and imports no product code. It checks differences, thresholds, bounds and contributing rows. [b05d48c](https://github.com/Cage4D/Rowproof/commit/b05d48c) fixed the key, scorer, application hashes and collector. For the original run, the two arms alternated order on the same API using fresh sessions and separate storage. Each follow-up started from the same typed parent. There was no warm-up. Times include the initial API action and exclude setup, selection, rendering and reading. The p95 is the nearest rank.

The first approval covered R01–R10, archived in [6a5a26d](https://github.com/Cage4D/Rowproof/commit/6a5a26d). After approval expanded, R11–R24 used the same original checkout. The second block was collected after the first ten results had informed changes on a different revision. All repeated fixed outputs agreed apart from timings. We report the timings recorded alongside the live attempts. All 24 provider responses passed validation, with no retries or fallback. Returned models were DeepSeek V4.1 Flash 1214 Ultra-fast (15) and GLM 5.3 (9), totaling 24,767 reported tokens.

## What happened after the fixes

[44c3774](https://github.com/Cage4D/Rowproof/commit/44c3774) improved exclusions, minimum shares, scope, and editorial wording. The [single-attempt repeat](../evaluation/blind/revised.py) at [083a430](https://github.com/Cage4D/Rowproof/commit/083a430) kept all 24 questions, with 24 more provider attempts and no retry. Each reader reached 3/16 immediately, 16/16 with the first suggestion allowed and 8/8 required pauses. Auto had one timeout and used fixed rules. Its median first response was 1,326.2 ms. Twenty-three responses reported 26,303 tokens in total. These are familiar questions, so the repeat measures regression. This later paired result supersedes the [offline-only repeat](../evaluation/blind/regression.json). Actual Nexus charges are unavailable.

On [12 other prompts](../evaluation/blind/transfer.json) frozen in [25970bb](https://github.com/Cage4D/Rowproof/commit/25970bb), only the fixed reader ran. It answered 2/8 clear prompts immediately and paused on 4/4 required stops. The frozen grade after selection was **7/8**. In [T02](../evaluation/blind/transfer-results.json), excluding returning visitors yielded new visitors only. A converted 2/20 versus B’s 15/100, a deficit of five percentage points. The scorer required a one-item list even though equality selected the same two rows. A [separate rescore](../evaluation/blind/review_scores.py) treating those predicates as equivalent gives **8/8** on the same records. This correction leaves the original 24-pair comparison unchanged. The 12 prompts have one internal key.

## Reproduce without a provider

From the repository root, use Python 3.14. The first command checks both keys and recomputes outcomes with the standard library. The remaining commands use the project dependencies. Reference calculations go through the API with inference off. Use a new output path on every run.

```sh
make audit-readers
uv sync --frozen
uv run pytest -q evaluation/blind
uv run python evaluation/blind/retest.py --out /tmp/rowproof-retest-new.json
uv run python evaluation/blind/publish.py
git diff --exit-code -- apps/web/src/pages/reader-results.json
```

For a new paid experiment use a separate checkout at the corresponding collector revision above. The collector checks its source digests and refuses a different application. Use an authorized server key, explicit spending cap and fresh output path. The [original capture](../evaluation/blind/capture.py) requires all three live flags. A different response or serving model is possible. The [summary](../evaluation/blind/summary.json) and individual records are the reproducible historical evidence.
