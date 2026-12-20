# How we tested Rowproof

**[Four-way comparison](four-way.md)** · [Inspect 30 tasks](https://userowproof.xyz/evaluation). Run `make compare` to regrade all 120 observations without a key. The earlier 18 cases below tested a different question.

**On 18 synthetic comparisons, Rowproof with Nexus Auto scored 18/18, direct Auto 15/18 and Auto with a structured prompt 15/18.** Rowproof’s fixed rules also scored 18/18. The results show where the workflow caught errors. They offer no evidence that adding a model improved accuracy over the fixed rules on this set.

In [case 03](../evaluation/challenge/cases.jsonl), Crest had 30 damaged parcels out of 100 and Mesa had 20 out of 100. The claim said “10% higher.” Both prompts accepted it despite citing the right counts. The gap is **10 percentage points**, or **50% higher** relative to Mesa. Rowproof rejected the stated magnitude.

## What the comparison measured

The [18 tables, claims and answer key](../evaluation/challenge/cases.jsonl) were new to this evaluation. We [froze their digest and both prompt files](../evaluation/challenge/manifest.json) at 11:22:55 UTC on 20 December 2026, before changing the engine's warning order or submitting any case. Project contributors authored and saw the examples. They are synthetic challenges, with no independent blind-test or participant claim. A [second method](../evaluation/challenge/check.py) uses decimal arithmetic, CSV recounts and a one-percentage-point grid to check 10 numerical cases and three invalid tables. Five judgments about ambiguous or unsupported wording still need an outside reader.

The [live report](../evaluation/results/challenge-live.json) started at 11:25:32 UTC, based on `280b539` with local edits, engine 1.2.1 and claim reader SHA-256 prefix `039b20789087`. The [fixed-rules comparison](../evaluation/results/challenge-offline.json) used the same reader and engine. After additional input validation changes, the [offline retest](../evaluation/results/challenge-retest.json) with reader `2e0eaee2adc6` again scored 18/18. Live results belong to the earlier reader. The [archived difference](../evaluation/live-reader.patch) reconstructs that file in an isolated copy of this release. Apply it only in a throwaway checkout with `git apply evaluation/live-reader.patch` and check the hash against the live report. The current release adds further clarifications for unsupported wording.

| Measure | Direct Auto | Structured prompt | Rowproof with Auto |
|---|---:|---:|---:|
| Eligible cases attempted | 18/18 | 18/18 | 18/18 |
| Answers returned, including appropriate refusals | 18/18 | 17/18 | 18/18 |
| Correct verdict | 15/18 | 15/18 | 18/18 |
| Fully correct including warnings, gaps and citations | 15/18 | 15/18 | 18/18 |
| False reassurance among misleading comparisons | 1/6 | 1/6 | 0/6 |
| Accepted claims requiring rejection or clarification | 3/12 | 2/12 | 0/12 |
| Correct refusals among cases requiring refusal | 6/8 | 6/8 | 8/8 |
| Correct refusals among all refusals | 6/6 | 6/6 | 8/8 |
| Exact counts and CSV line references | 10/10 | 10/10 | 10/10 |
| Correct signed gap | 10/10 | 10/10 | 10/10 |
| Validated model reply | 18/18 | 17/18 | 13/18 |
| Failed or rejected model attempts | 1/19 | 2/19 | 4/17 |
| Timeouts | 0 | 0 | 0 |
| Total tokens including retries | 15,752 | 16,161 | 16,975 |
| End-to-end median | 1.236 s | 1.455 s | 1.242 s |
| Range | 0.871–3.369 s | 0.866–4.407 s | 0.002–3.138 s |
| p95, descriptive only | 3.369 s | 4.407 s | 3.138 s |

**Where each workflow failed.** Both prompts accepted case 12 despite an unnamed comparison group. In case 11, “fewer damaged parcels” could refer to counts or rates. The key requires clarification because those measures point in opposite directions. Direct Auto accepted the claim after a retry. The structured prompt returned two unusable replies. Rowproof requested clarification on both cases. These judgments depend on the editorial rule for ambiguity.

The product rejected both model attempts on cases 04 and 07 and recovered using its fixed rules. Cases 16–18 stopped at table validation before any provider call. Those five successful outcomes count toward the workflow score only. Every baseline case reached the provider. The product used the most tokens, and the direct prompt had a slightly lower median time. The [timing breakdown](benchmarks.md#dispatch-comparison) includes routing, retries and latency on matched valid tables.

**What Auto actually did.** In case 08 the editor asked whether Echo's rate would be higher under every shared mix with at least 25% in each zone. Auto returned a valid plan for “every shared mix” with a floor of 1/4 in 1.576 seconds. The engine used the two zone gaps of +45 and −10 percentage points to establish a minimum of +3.75 points. In case 07, by contrast, the product rejected both suggestions about a possible mix and calculated the answer from the local reader. That distinction is visible in the saved plans and attempt traces.

## Fairness and scoring

Each workflow received identical synthetic tables, metadata and claims. The two [baseline prompts](../evaluation/challenge/prompts.json) send the complete input to Auto. Rowproof’s [interpretation prompt](../apps/api/rowproof/nexus/prompts.py) sends the claim and schema. The application computes the numbers locally and opens the observed-gap evidence to obtain original CSV line numbers. This tests three ways to answer the same editorial question, including the cost of obtaining citations. It cannot isolate a model or router advantage.

The [harness](../evaluation/challenge.py) rotates which workflow runs first, uses a fresh application session per case and reuses separate HTTP clients without warm-up. All request `auto`, temperature zero, 1,500 completion tokens per call, an eight-second timeout and at most one retry. The product can supply validation feedback on retry and applies a 20-second sequence limit. Baselines repeat their original prompt. The send limit was 30 attempts per arm with one initial attempt reserved for every remaining case. **55 of 90 requests** were used, with 48,888 tokens and no locally blocked attempts. The response traces contain no verified dollar price.

The scorer requires an exact verdict and primary warning. The signed overall gap must have the correct sign and be within 0.05 percentage points. Both group citations must match every relevant original data line, event count and denominator. Header line one is excluded. A refusal requires a null gap and empty evidence. Missing replies fail. The six misleading cases comprise four wrong claims and two supported claims needing a qualification. A false reassurance supports a wrong claim or drops a required warning. The larger unsupported-acceptance denominator includes the eight cases requiring abstention. Citation checks test traceability to the input, without establishing external source authenticity.

## Regression and checked copy

The team previously saw the [100 original cases](../evaluation/cases.jsonl). An [earlier clean clone](../evaluation/results/offline-71af1c6.json) scored 98/100. In `partial_contradiction-02` and `-04`, mixed subgroup directions and a shared-weight reversal both mattered. The revised engine leads with the observed subgroup split on overall claims. It [still prioritizes the shared-mix result](../tests/unit/test_finding_order.py) when asked about weights. The [current regression run](../evaluation/results/offline-280b539.json) scored 100/100 against the unchanged key, with 0/45 false reassurances and 25/25 appropriate abstentions. [Historical misses and the earlier live comparison](../evaluation/README.md) remain available.

Separate structured audits on the [100 regressions](../evaluation/results/copy-280b539.json) and [18 dispatch cases](../evaluation/results/challenge-copy.json) verified 75/75 and 10/10 suggested corrections, original rows, source notes, exact pooled gaps and independent replays. The API withheld copy on 25/25 and 8/8 cases respectively. The three-arm comparison did not grade writing quality. The [participant study](study/README.md) is the separate test of whether editors produce better sourced sentences faster.

## Reproduce locally

After `make setup`, re-score all 54 live outcomes without a provider call with `uv run python evaluation/challenge.py --rescore evaluation/results/challenge-live.json`. The following checks also require no provider key.

```bash
python3 evaluation/challenge/check.py
uv run python evaluation/challenge.py
uv run python evaluation/audit_copy.py --challenge
make eval
uv run python evaluation/audit_copy.py
uv run pytest -q evaluation tests/unit/test_finding_order.py
```

A [separate paid run](../evaluation/README.md#dispatch-comparison) requires a new budget. The archived results can be checked for consistency with the inputs, scores, token totals and request ceiling. They cannot authenticate a provider response independently.
