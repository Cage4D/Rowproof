# Local timings

Measured on 19 December 2026 with `make bench`: one client over local HTTP, structured mode, warm, 100 runs each, Python 3.14.4 on x86-64 Linux under WSL2. These are not deployment, browser or model timings.

| Step | Median | 95th percentile |
|---|---:|---:|
| Submit to first numbers | 122.8 ms | 134.6 ms |
| Submit to last check | 216.3 ms | 243.3 ms |
| Open evidence | 50.1 ms | 54.0 ms |
| Download bundle | 79.8 ms | 80.6 ms |
| Replay with both engines | 255.7 ms | 291.8 ms |

Not measured yet: live model latency, cold start, page load and anything on a deployed build.
