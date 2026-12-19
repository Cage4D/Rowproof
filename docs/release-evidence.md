# Release evidence

Overall: **PARTIAL.** The backend works and is tested. Only the speed gate is complete, because there is no web client here, no one outside the team has tested it, and the live comparison covers only 20 of 100 cases.

- Tested revision: `32182e7`, from a fresh clone. Live runs used `2a1603a`, which differs only in this file, and then `53c6fce`, which raises the model reply limit. All 19 December 2026, Linux under WSL2, Python 3.14.4.
- Baseline before this round: `9440d3b`, 311 tests passing.
- This is a **self-review** by the AI coding assistant that wrote the code. It is not independent feedback.

## Checks

| Check | Result |
|---|---|
| `make test` | 393 passed, lint clean |
| `make verify-data` | All four datasets match their sources and fingerprints |
| `make e2e` | 2 passed. Real server, messy XLSX, bundle verified with networking off, edited copy rejected |
| `make eval` | 96 of 100 fully right on cases already seen. First unseen run was 33 |
| `make bench` | Last check 92 ms after submitting, median of 100. Measured at `5c135cb` |
| `make build` | **Could not run.** Docker is not available on this machine |
| `make smoke-live` | Passed at `2a1603a`. All three model steps validated on the first try |
| Live evaluation, 20 cases | Rowproof 18 fully right, structured prompt 15, direct question 13. Rowproof still 18 after raising its reply limit |
| Live speed test, 3 pairs | Eight claims in 2.99 s four at a time, 9.47 s one at a time |
| Client lint, build and browser tests | **Could not run.** There is no client |

## Gates

"Backend" is what this repository can prove. "Gate" is the whole requirement.

| Gate | Owner | Backend | Gate | Evidence | Largest weakness | Next action |
|---|---|---|---|---|---|---|
| A. One full investigation | Backend, client teammate | PASS | BLOCKED | [test_api.py](../tests/integration/test_api.py), [test_replay.py](../tests/integration/test_replay.py), [test_server.py](../tests/e2e/test_server.py) | No screen to use it on | Build the client against [api.md](api.md) |
| B. Works on new tables | Same | PASS | BLOCKED | [test_tipping.py](../tests/unit/test_tipping.py), [test_snapshots.py](../tests/unit/test_snapshots.py), [test_rate_names.py](../tests/unit/test_rate_names.py) | The fixed rules know limited English | Client, then tables from real users |
| C. Nexus useful and inspectable | Backend, team | PASS | BLOCKED | Smoke test above, [live-20.json](../evaluation/results/live-20.json), failures with stubs in [test_nexus.py](../tests/providers/test_nexus.py) | With the higher limit, 3 of 21 replies were still rejected. Column suggestions have never met a real model. No Nexus development task is recorded | Record why replies are rejected. The team records its own Nexus work |
| D. Try to break it | Same | PASS, except Docker | BLOCKED | Checks above, defects below | Docker image and HTTPS deployment never tested | Run `make build` on a machine with Docker |
| E. User value | Team | Live comparison on 20 cases | BLOCKED | [study](study/README.md), [evaluation](../evaluation/README.md) | No participants. 80 cases not run live | Recruit 10 to 15 people |
| F. Claim Stress Test | Backend, client teammate | PASS | BLOCKED | [test_stress.py](../tests/unit/test_stress.py) | Nothing visual exists | Draw `result.stress_test` |
| G. Tipping point | Same | PASS | BLOCKED | [test_tipping.py](../tests/unit/test_tipping.py): 60 random paths match a hand calculation and the verifier | No controls yet | Weight and path controls, with a jump to the exact tie |
| H. Imports and real data | Same | PASS | BLOCKED | [test_imports.py](../tests/unit/test_imports.py), [test_imports_api.py](../tests/integration/test_imports_api.py), [carriers](../data/carriers/LICENSE.md) | Tested on files we made, not on strangers' files | Import screen. Try real spreadsheets |
| I. Speed | Backend | PASS | PASS | [benchmarks.md](benchmarks.md), [concurrency-live.json](../evaluation/results/concurrency-live.json) | Three pairs. Cost unknown. Helps batches, not one person with one claim | More pairs if credit allows |
| J. Rehearse | Presenter | Script ready | BLOCKED | [demo.md](demo.md) | No rehearsal | Two timed rehearsals by the presenter |

## Compared with other entries

These are the proofs this project set itself. None was tested against the other products, so no claim to beat them is made.

| Reference | What we can show today | Status | Weakness | Retest |
|---|---|---|---|---|
| Owly | Every figure opens its counts and rows | BLOCKED | No unfamiliar user has tried it | Run the [study](study/README.md) |
| Photo Finish | A batch of eight finished 3.4 times sooner with the same answers, 9% more tokens | BLOCKED | The reply carries no price, so cost is unknown | Read cost from the Fireworks usage page |
| Ramah | One request turns the gap from −2.38 to +6.58 points | BLOCKED | No screen to record | Time it in a fresh browser |
| DropAudit | Real October 2026 comparison rebuilt from 623,037 flights, counted two ways, with the count wording and the fairer rate wording | PASS | One month and eight airports. The result is stable, so it shows no reversal | `scripts/extract_carriers.py` |
| ProofSheet | Messy XLSX with every figure traced to its cells, then a mix effect | PASS | Files were made by us | Use a file we have not seen |
| Blitz | Frozen cases, commands, raw results and misses published | PASS | Only 20 cases live. Both baselines win one case | `evaluation/run.py --live` |
| Rosetta | Every permitted mix bounded, tie threshold derived twice, verified offline | PASS | One path at a time | `tests/unit/test_tipping.py` |
| Kiln | Nothing yet | BLOCKED | No client | Captures and the ten-second check |

Every row is owned by the backend builder, except Ramah and Kiln (client) and Owly (team). Revision and raw outputs are as above.

## Self-review scores

0 absent, 1 asserted, 2 works on a prepared sample, 3 reproduced with new input, 4 reproduced independently with measurements. For deciding what to do next, not a prediction.

| Area | Score | Weighted | Why |
|---|---:|---:|---|
| User value | 1 of 4 | 10 of 40 | Works through the API, but an editor cannot use an API. No user results |
| Technical execution | 3 of 4 | 22.5 of 30 | New files, changed inputs and offline proof all work. Nobody independent has repeated it |
| Demo | 1 of 4 | 6.25 of 25 | A script only |
| Documentation | 3 of 4 | 3.75 of 5 | Reproduced from a fresh clone |

## Defects found and fixed in this round

| Defect | Found by | Fixed in |
|---|---|---|
| Asked about 66 of 75 answerable claims on new tables | First evaluation run | `1cace75` |
| On a table of late deliveries, "on-time delivery rate" was answered as the late rate. Introduced by the fix above | Trying opposite wording | `5c135cb` |
| A 20 KB spreadsheet kept the server busy for about 9 seconds | Hostile file | `5c135cb` |
| A damaged spreadsheet caused a server error | Cutting a file at many points | `ec06829` |
| Raw count claims did not say the groups differ in size | Reading real output | `71a4749` |

## Only people can do these

1. Build or connect the web client. It decides 65% of the score.
2. Recruit testers and run the kit.
3. Look up the cost of the live runs of 19 December on the Fireworks usage page.
4. Have someone outside the project review the 15 wording labels in the evaluation.
5. Give each builder's Nexus Account ID, a real account of how they used it, and the two private screenshots. Never commit those.
6. Check the AI assistance statement in the [README](../README.md) and name the coding agents used.
7. Rehearse twice, record the demo in a human voice, confirm and submit before 21 December 2026, 04:59 UTC.
