# Local timings

Measured on 19 December 2026 with `make bench` at commit 5c135cb: one client over local HTTP, structured mode, warm, 100 runs each, Python 3.14.4 on x86-64 Linux under WSL2. These are not deployment, browser or model timings.

| Step | Median | 95th percentile |
|---|---:|---:|
| Submit to first numbers | 92.1 ms | 96.9 ms |
| Submit to last check | 92.2 ms | 97.3 ms |
| Open evidence | 44.8 ms | 47.4 ms |
| Download bundle | 51.9 ms | 56.3 ms |
| Replay with both engines | 96.3 ms | 115.7 ms |

Earlier on the same day these were slower (submit to last check took 216.3 ms). Nothing was done to speed them up, so treat the difference as noise from the machine.

## Running investigations at the same time

One investigation is a chain: read the claim, calculate, read an objection to that result. Nothing in it can run in parallel, so one person checking one claim gains nothing. A batch of unrelated claims can.

`scripts/benchmark_concurrency.py` runs eight claims one at a time and then four at a time, alternating the order between pairs. This is the live run of 19 December 2026, three pairs and 48 calls to Nexus Auto, at commit 2a1603a:

| | One at a time | Four at a time |
|---|---:|---:|
| Batch of eight, median | 9.47 s | 2.99 s |
| One claim, median | 1.15 s | 1.18 s |
| One claim, 95th percentile | 1.56 s | 1.66 s |
| Right answers | 24 of 24 | 24 of 24 |
| Failed calls | 0 | 0 |
| Tokens | 24,327 | 26,468 |

The batch finished 3.4 times sooner (2.9 to 3.9 across pairs). Each claim took about as long as before. Tokens were 9% higher, which may be chance: the replies vary, and in this run Auto used only one model for the concurrent half and two for the other. Cost is unknown, because replies carry no price. Three pairs is a small sample, and there was no warm-up.

A run with simulated delays gave a similar speedup of 3.0 and is kept in [concurrency-simulated.json](../evaluation/results/concurrency-simulated.json). Live results: [concurrency-live.json](../evaluation/results/concurrency-live.json). To repeat it, which costs credit:

```bash
uv run --env-file .env python scripts/benchmark_concurrency.py --live --pairs 3 --confirm-spend
```

Not measured yet: cold start, page load and anything on a deployed build.
