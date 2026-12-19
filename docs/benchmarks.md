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

`scripts/benchmark_concurrency.py` runs eight claims one at a time and then four at a time, in six pairs with alternating order. **The model delays are simulated**, at 0.6 to 2.4 seconds each, so this shows that the app does not get in the way. It says nothing about how fast Nexus is.

| | One at a time | Four at a time |
|---|---:|---:|
| Batch of eight, median | 12.73 s | 3.91 s |
| One claim, median | 1.51 s | 1.52 s |
| One claim, 95th percentile | 2.36 s | 2.36 s |
| Right answers | 48 of 48 | 48 of 48 |

Raw results: [concurrency-simulated.json](../evaluation/results/concurrency-simulated.json). To measure real calls, which costs credit:

```bash
uv run --env-file .env python scripts/benchmark_concurrency.py --live --pairs 3 --confirm-spend
```

That makes 48 calls, or up to 96 with retries.

Not measured yet: live model latency, cold start, page load and anything on a deployed build.
