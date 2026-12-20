# Timings and model usage

## Spreadsheet questions

The [24-task comparison](sheet-evaluation.md) measures choosing the right columns before calculating a rate. The assisted path completed 18/18 clear checks and paused on 5/6 ambiguous requests. Direct Nexus with the same local checker tied that result. Median times across the 24 tasks were 1,056 ms and 1,004 ms respectively. With only one pass and different model routing, these timings cannot establish a speed advantage. The [separate browser check](checks/production-rates.json) includes confirmation, a wording change and verification.

## Dispatch comparison

The [20 December live comparison](../evaluation/results/challenge-live.json) ran all 18 synthetic cases per arm in rotated order. It used local application code and live Nexus Auto calls without a warm-up. The [method and answer key](evaluation.md) explain the cases, scoring, coverage, fallback and retry policy. The [reader retest](../evaluation/results/challenge-retest.json) used no provider calls.

| Measurement | Direct Auto | Structured prompt | Rowproof with Auto |
|---|---:|---:|---:|
| End-to-end median, all 18 | 1,236.2 ms | 1,454.8 ms | 1,242.4 ms |
| End-to-end median, same 15 valid tables | 1,630.7 ms | 1,790.8 ms | 1,309.7 ms |
| End-to-end median, 10 quantitative questions | 1,679.5 ms | 1,840.4 ms | 1,302.7 ms |
| Provider attempts | 19 | 19 | 17 |
| Median per attempt, including retries | 1,305 ms | 1,459 ms | 1,331 ms |
| Attempt range | 871–2,840 ms | 866–2,766 ms | 986–1,648 ms |
| Prompt tokens | 8,303 | 9,129 | 11,701 |
| Completion tokens | 7,449 | 7,032 | 5,274 |
| Total tokens | 15,752 | 16,161 | 16,975 |
| Served by `deepseek-v4p1-flash-1214-ultrafast` | 17 | 12 | 15 |
| Served by `glm-5p3` | 2 | 7 | 2 |

End-to-end timing starts immediately before invoking each arm. It includes retries, refusal handling and, for Rowproof, validation, session work, polling and evidence lookup. Provider duration is measured per attempt and includes network time. Different denominators can make a per-attempt median larger than a per-case median. Original case order is fixed across arms. The first 15 cases have valid tables, the first ten have quantitative answers. Filtering to valid tables removes the product's three local rejections. All 18 remain in the headline score.

Every request reported token usage. The total was 48,888 tokens over 55 sends, including rejected attempts. The response metadata did not include verified prices. Per-arm routing differed and no workflow had 30 observations, so these samples cannot establish a latency advantage or a p95 target. The [historical batch throughput run](#historical-live-run-on-19-december) answers a different question.


## HTTP investigation

Run `make bench` from the repository root after `make setup`. The script starts Uvicorn on an ephemeral loopback port with temporary storage, one HTTP client, no provider and the airline example in structured mode. Five warm-ups are excluded. All 100 timed investigations returned a supported verdict and matched both replay checks. Quantiles use nearest rank.

The [93fba7c release pass](checks/93fba7c-loopback.json) recorded 31.5 ms median and 61.4 ms p95 from submission to the last check. This was slower than the [previous release](checks/f4d45da-loopback.json) at 22.8 ms median and 56.2 ms p95. The release checks ran alongside other tests, with no controlled comparison of host load. These requests bypass the spreadsheet reader and Nexus.

The [earlier pass](../evaluation/results/http-280b539.json) used engine 1.2.1 on `280b539` with local edits, arm64, Python 3.14.4 and other local checks running. Timings are separate from browser paint, network-deployed and human measurements.

| Step, 100 observations | Median | p95 | Range |
|---|---:|---:|---:|
| Server baseline calculation | 9.5 ms | 18.2 ms | 7.9–84.9 ms |
| Submit to first numbers | 11.5 ms | 22.0 ms | 9.4–103.1 ms |
| Submit to final check | 17.6 ms | 28.8 ms | 13.7–321.8 ms |
| Submit to narrative | 19.7 ms | 31.1 ms | 15.4–326.5 ms |
| Equal mix | 3.8 ms | 6.6 ms | 3.0–11.9 ms |
| Open observed gap evidence | 1.1 ms | 2.3 ms | 0.9–5.8 ms |
| Download bundle | 4.2 ms | 6.8 ms | 3.5–16.6 ms |
| Replay with both engines | 20.4 ms | 30.8 ms | 16.9–51.2 ms |

### Earlier local runs

[20 December 2026 measurements](../evaluation/results/http-2026-12-20.json) used `3e77df5` with local edits, arm64 and Python 3.14.4, while other release checks were running. Each step has 100 observations. The server span runs from the valid plan through baseline calculation. Submission times end when the client reads the named event. The other steps time separate HTTP requests with warm calculations.

| Step | Median | p95 | Range |
|---|---:|---:|---:|
| Server baseline calculation | 8.1 ms | 21.9 ms | 7.3–31.9 ms |
| Submit to first numbers | 9.7 ms | 32.0 ms | 8.7–68.9 ms |
| Submit to final check | 14.5 ms | 45.5 ms | 12.8–81.6 ms |
| Submit to narrative | 16.3 ms | 53.6 ms | 14.3–86.1 ms |
| Equal mix | 3.4 ms | 10.7 ms | 2.9–16.0 ms |
| Open observed gap evidence | 1.0 ms | 4.0 ms | 0.8–4.9 ms |
| Download bundle | 3.7 ms | 10.8 ms | 3.3–22.0 ms |
| Replay with both engines | 17.8 ms | 43.2 ms | 15.6–130.5 ms |

A [second 100-run pass after the reader changes](../evaluation/results/http-2026-12-20-retest.json) again matched every replay. Submit to final check took 17.0 ms median and 37.6 ms p95. Equal mix took 3.9 ms median and 11.1 ms p95. The variation in both directions illustrates why these local timings should stay separate from deployment targets.

The [release pass](../evaluation/results/http-2026-12-20-release.json) used the same local procedure. Across 100 submissions the median/p95 were 11.5/18.3 ms to the baseline and 18.4/29.1 ms to the final check.

The previous 19 December run at `5c135cb` used x86-64 Linux under WSL2, Python 3.14.4 and 100 warm runs. Its “last check” actually measured the later narrative event. Median/p95 times in ms were 92.1/96.9 to first numbers, 92.2/97.3 to narrative, 44.8/47.4 for evidence, 51.9/56.3 for the bundle and 96.3/115.7 for replay. Hardware, workload and instrumentation differ. These results cannot establish a speedup or measure browser rendering, deployed response time or user think time.

## Independent investigations

The [batch script](../scripts/benchmark_concurrency.py) compares the same eight claims with one worker and four workers. It alternates which run goes first and records the ratio of sequential to concurrent wall time for each pair. Each investigation uses the production interpretation and calculation path. An objection depends on the earlier result and stays outside the parallel work. Both arms keep the same prompts, requested route, retry policy and calculation cache. Model replies are never cached. A claim's own time starts after acquiring its worker slot.

```bash
uv run python scripts/benchmark_concurrency.py --pairs 6 --out /tmp/rowproof-scheduling.json
uv run python scripts/benchmark_concurrency.py --live --pairs 3 --estimate
```

### Scheduling test with artificial delays on 20 December

The [93fba7c scheduling test](checks/93fba7c-mock-batches.json) completed six alternating pairs after one warm-up. For batches of eight independent claims, median wall time went from 12.61 s sequentially to 3.83 s with four workers. The median of the six paired ratios was 3.06× (2.90–3.64×). Both arms scored 48/48. The median for **one** claim stayed at 1.51 s, with p95 of 2.34 s and 2.33 s respectively. This tests scheduling with artificial delays. There were no provider calls or token charges, and no live speed claim follows.

The [earlier six-pair retest](../evaluation/results/concurrency-mock-280b539.json) used `280b539` with local edits and the same mock, one excluded warm-up batch, Python 3.14.4 and arm64. Sequential versus concurrent batch medians were 12.57 s and 3.83 s, with ranges of 10.63–13.33 s and 3.34–4.44 s. The median paired ratio was 3.04×, range 2.93–3.69×. Both arms returned 48/48 correct verdicts and no failed attempts. Individual median times rose from 1.48 s to 1.51 s and p95 from 2.32 s to 2.33 s. No provider traffic, token usage or cost was measured. This tests scheduling, with no new claim about live batch speed.

#### Earlier scheduling test

[Six pairs including per-claim traces](../evaluation/results/concurrency-mock-2026-12-20.json) used `3e77df5` with local edits, arm64, Python 3.14.4 and one excluded warm-up batch. A mock supplied plans with the same seeded 0.6–2.4 second delays in each pair. Other local checks were running. There were zero live calls, no billable provider use and no token measurements. The run tests scheduling and verdict preservation.

| Measure | Sequential | Four workers |
|---|---:|---:|
| Batch median, 6 batches | 12.57 s | 3.79 s |
| Batch range | 10.76–13.04 s | 3.33–4.42 s |
| One claim median, 48 claims | 1.48 s | 1.50 s |
| One claim p95 | 2.32 s | 2.32 s |
| One claim range | 0.71–2.42 s | 0.70–2.40 s |
| Right verdict | 48/48 | 48/48 |
| Failed mock attempts | 0/48 | 0/48 |

Median paired ratio was 3.085×, with a 2.92–3.72× range. Single-claim median time increased slightly. The artificial delays tell us nothing about current Nexus latency. An [earlier scheduling test](../evaluation/results/concurrency-mock.json) remains available.

### Historical live run on 19 December

[Archived Nexus Auto run](../evaluation/results/concurrency-live.json) at `2a1603a` with three pairs, no warm-up and 48 calls. Each arm had 24 claim observations. The archived p95s below are descriptive because the sample is under 30 per arm. This run retained batch times and summaries only.

| Measure | Sequential | Four workers |
|---|---:|---:|
| Batch median | 9.47 s | 2.99 s |
| Batch range | 9.12–10.27 s | 2.43–3.20 s |
| One claim median | 1.15 s | 1.18 s |
| One claim p95 | 1.56 s | 1.66 s |
| Right verdict | 24/24 | 24/24 |
| Failed calls | 0/24 | 0/24 |
| Tokens | 24,327 | 26,468 |

The median paired ratio was 3.44×, range 2.85–3.90×. Four workers finished the batch sooner. Individual median latency increased by 0.03 s and tokens increased by 8.8%. The sequential arm used `deepseek-v4p1-flash-1214-ultrafast` and `glm-5p3`. The concurrent arm used only the former. With three pairs and variable routing, the timing and token differences need a larger retest. No verified price was returned. There is no basis here for a single-user speed or dollar savings claim.

A fresh paid three-pair run would request 48 calls before retries, at most 96 calls with 144,000 completion tokens plus inputs. After confirming budget and account prices, use `uv run --env-file .env python scripts/benchmark_concurrency.py --live --pairs 3 --confirm-spend --out /tmp/rowproof-live-batches.json`. Current live throughput remains unmeasured. See the [frozen evaluation](../evaluation/README.md) for separate direct and structured baselines.
