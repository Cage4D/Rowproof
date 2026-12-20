# Where Nexus Auto helped the reader

**Auto made three more follow-up objections recoverable in one selection.** On eight clear requests, fixed rules reached the right answer in 3/8 cases after at most one selection. Rowproof with Auto reached 6/8. Both gave the correct answer immediately just once. Auto increased median time to the first response from 5.9 ms to 1,241.8 ms.

The [dispatch comparison](evaluation.md) found the same accuracy with and without a model on stated numerical comparisons. This [paired run](../evaluation/reader/paired.json) tested unfamiliar wording, conversational objections and requests that should stop. These are automated checks on public and synthetic examples. An answer key selected the correct option when present. The experiment cannot establish that people noticed the option or saved time.

## What the release changed after the run

The paired numbers above describe the reader before the fixes. The [fixed-rule retest](../evaluation/reader/retest.json) reused all twelve prompts. “Across all” now offers both the pooled and per-category questions in P1. “Taking all six departments together” selects pooled counts directly in P2. The unsupported exam-score request no longer gets a suggested change of weights.

Immediate correct answers rose from 1/8 to 2/8. Correct answers with at most one selection rose from 3/8 to 5/8. All four requests that warranted a stop still stopped. These are regression results on known examples. The retest sent zero provider requests, so the updated difference between readers remains unmeasured.

### Targeted production check

After deploying `8a71688`, we [checked F1 on public HTTPS](checks/production-objection.json) with the same explicit parent plan. Both readers withheld a verdict. Fixed rules offered no option. Nexus offered the exact four-airport selection and the answer key confirmed it. The resulting verdict was supported. One validated Auto call took 832 ms at the provider stage and reported 898 tokens. The first response took 1,018.8 ms over HTTPS, then resolution took 361.1 ms. This was a repeat of one known case. Together with the paired run, it brought this evaluation to 14 requests and 15,549 reported tokens.

## What changed for an editor

The editor starts with America West's lower overall delay rate and asks, “Run that again with all flights through Seattle taken out.”

Fixed rules offered a shared-weight question. The live reader's first option kept the original measure and direction and removed Seattle. After selection, America West had 726 delays in 6,963 flights, Alaska had 196 in 1,629, and the original direction held by about 1.61 percentage points. The model supplied a proposed interpretation. Rowproof checked the change, ran it against the counts and returned the verdict.

| Scored outcome | Fixed rules | Rowproof with Auto |
|---|---:|---:|
| Clear requests answered correctly on the first turn | 1/8 | 1/8 |
| Clarification or refusal on ambiguous and unsupported requests | 4/4 | 4/4 |
| Total correct first decisions | 5/12 | 5/12 |
| Wrong automatic answers | 0/12 | 0/12 |
| Unnecessary stops on clear requests | 7/8 | 7/8 |
| Correct one-selection recoveries after an unnecessary stop | 2/7 | 5/7 |
| Initial paraphrases correct after at most one selection | 2/4 | 2/4 |
| Follow-up objections correct after at most one selection | 1/4 | 4/4 |
| All clear requests correct after at most one selection | 3/8 | 6/8 |
| First response median, 12 prompts | 5.9 ms | 1,241.8 ms |
| First response range | 3.1–32.2 ms | 894.7–3,687.8 ms |

The first-turn outcome tied on all 12 prompts. After the permitted selection, Auto helped on F1, F3 and F4. Nine cases tied and none regressed on correctness. Latency increased on all 12 prompts. Both readers returned clarification screens eleven times, so those times cannot be read as time to a correct answer.

| Case | Intended comparison | Fixed rules | With Auto |
|---|---|---|---|
| P1 | Pool delay rates across five airports | Offered only an every-airport plan | Same miss |
| P2 | Pool admission rates across six departments | Offered only a department-by-department plan | Same miss |
| P3 | Check conversion rates within each audience | Correct rate option selected | Same recovery |
| P4 | Test a minimum gap of 15 percentage points | Correct immediately | Correct immediately |
| F1 | Exclude Seattle from the existing claim | Offered a different shared-weight question | Correct exclusion selected |
| F2 | Test one common mix with at least 10% per department | Correct constrained plan selected | Same recovery, after one rejected reply |
| F3 | Check the other campaign's lead under every shared split | Offered a possible mix | Correct universal claim selected |
| F4 | Test the existing direction separately at all eight airports | Offered a shared-weight question | Correct every-airport plan selected |
| A1–A4 | Separate counts from rates, avoid a causal inference, clarify “any”, reject an absent measure | Stopped on all four | Stopped on all four |

**A risk found in the original run.** In P1, “across all five airports” was labeled as a pooled comparison. Both readers offered only the every-airport interpretation. Those two questions have opposite answers here. A reviewer should inspect the offered scope before confirming it. In A4, both readers withheld a verdict about unavailable exam scores but offered an unrelated alternative. The stop score measures withholding an answer, without grading the clarity or relevance of every suggestion.

## Calls, latency and cost

The [paired report](../evaluation/reader/paired.json) started at 12:09:42 UTC on 20 December 2026. It used **13 of 24 authorized requests**. The interpretation and objection stages each handled six prompts. Twelve replies validated, one failed validation, zero timed out and zero required fallback to the local reader. F2 retried once after a rejected response and produced the same usable option as fixed rules. The first response on F2 took 3.688 s with Auto versus 15.6 ms locally.

Auto routed ten attempts to `deepseek-v4p1-flash-1214-ultrafast` and three to `glm-5p3`. All 13 reported usage, totaling 10,301 input and 4,350 completion tokens, **14,651 tokens** including the failed attempt. No verified price was supplied. The send counter increments before dispatch. Only the benchmark process received a 24-call limit for this authorized experiment. The preflight at the lower local limit sent zero calls and changed no application settings.

The extra API selection took 48.6–82.6 ms on two fixed-rule recoveries and 22.8–146.1 ms on five Auto recoveries. The successful cases differ, and these small samples do not support a latency target. Each recovery required an extra selection. The unresolved prompts would need a different interaction or a rewrite, which was outside the test.

## Method and limitations

The [12 prompts and expected actions](../evaluation/reader/prompts.json) were written for this test and [frozen](../evaluation/reader/manifest.json) at 12:05:42 UTC, before submitting any prompt. The base revision was `af3c1e3` with local edits, engine 1.2.1 and reader SHA-256 prefix `2e0eaee2adc6`. The [initial fixed-only run](../evaluation/reader/offline.json) had the same correctness outcomes. The paired report records source fingerprints and supplies both columns of the table. The application was under concurrent development. Both arms of the paired run used the same loaded code. The benchmark made no reader changes.

Public airline, admissions and carrier data and the synthetic campaign were already in the product. These are new phrasings on familiar datasets. Project contributors know the implementation. No outside editor supplied or graded these prompts. “Across all five airports” and “any common mix” are particularly open to different readings.

A [separate Python calculation](../evaluation/reader/reader_cases.py) uses the original CSVs to check all eight numerical verdicts. For shared mixes it places the adjustable weight on each eligible level in turn and checks all resulting endpoints. The judgments for A1–A4 need external review. The public tables describe samples and support no causal inference.

The [harness](../evaluation/reader/reader_bench.py) uses the application API in process. Each prompt gets a fresh session. Follow-ups start from the same explicit parent plan, with no model request for that parent. The readers alternate which goes first. First-response timing starts immediately before submitting the target sentence, after any parent setup, and ends when the API returns a result or a clarification. It includes submission, polling and provider work. It excludes rendering, network deployment and human reading time.

First-turn credit requires the intended group order, direction, metric, scope, population, qualifiers and computed verdict. An equivalent group swap or complementary rate with the direction reversed is accepted for these cases. A safe stop requires an issue and no automatic verdict. A failed API request earns no credit. Withholding an answer does not establish that every option shown would be safe to confirm.

For a clear request that stops, the harness inspects the offered plans. If an exact match exists, it selects that option through the actual resolution endpoint and checks the result. A successful resolution earns no first-turn credit. It shows a correct path exists with one additional API selection. No one selected a suggested plan for an intentionally ambiguous question.

## Reproduction

After `make setup`, these commands run without a provider key. The first re-scores both saved arms from the returned plans, options, issues and verdicts. The tests check the request ceiling, traces, token accounting and saved scores.

```bash
uv run python evaluation/reader/reader_bench.py --rescore evaluation/reader/paired.json
python3 evaluation/reader/reader_cases.py
uv run python evaluation/reader/reader_bench.py
uv run python evaluation/reader/reader_bench.py --estimate
uv run pytest -q evaluation/reader
```

A new paired run requires fresh authorization, sufficient configured credit and an unused output filename. The request budget is one initial call and at most one retry per live prompt. At 1,500 completion tokens per attempt, the ceiling is 36,000 completion tokens plus inputs. Selection and typed parent setup cannot send requests. The provider timeout is eight seconds per attempt.

```bash
uv run --env-file .env python evaluation/reader/reader_bench.py --live --max-calls 24 --confirm-spend --out /tmp/rowproof-reader-pair.json
```
