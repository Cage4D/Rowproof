# Rowproof

Check whether a comparison holds up before you publish it. Rowproof recalculates the claim, looks for the subgroup or mix of groups that would change it, offers corrected wording, and gives you a file anyone can verify offline.

Try: **"America West had a lower delay rate than Alaska overall."** It is true, yet Alaska had the lower rate at all five airports.

This repository currently holds the backend. The web client is built separately in `apps/web`.

## Run it

Needs [uv](https://docs.astral.sh/uv/). Tested with Python 3.14.4 and uv 0.13.10.

```bash
make setup
```
```bash
make dev
```

The API is then at `http://localhost:8000/api/v1`. No key is needed: without one, claims are read by fixed rules and runs say so.

To use Fireworks Nexus, copy `.env.example` to `.env` and set `FIREWORKS_API_KEY`. The server sends model ID `auto` to `https://api.fireworks.ai/inference/v1`.

## Test it

| Command | Does |
|---|---|
| `make test` | Lint and all tests. No key or network |
| `make verify-data` | Checks the bundled data against its sources and fingerprints |
| `make e2e` | Starts the real server and walks a claim through to its bundle |
| `make bench` | Local timings |
| `make smoke-live` | Three real Nexus calls or more. Spends credit |
| `make build` | Docker image |

Provider tests use labelled stubs. They are not evidence of a live call.

## Layout

| Path | Holds |
|---|---|
| `apps/api/rowproof/engine` | Exact calculation, shared-mix limits, verdicts, corrections |
| `apps/api/rowproof/language.py` | Fixed-rule claim reader, also the guard over model output |
| `apps/api/rowproof/nexus` | Prompts, provider client, reply validation |
| `apps/api/rowproof/export` | Evidence bundle and the independent offline verifier |
| `apps/api/rowproof/runs.py`, `main.py` | Investigations and HTTP |
| `data` | Two bundled datasets with sources and licences |

## Read more

[API guide](docs/api.md) · [Method](docs/methodology.md) · [Limits](docs/limitations.md) · [Local timings](docs/benchmarks.md) · Data licences: [airlines](data/airlines/LICENSE.md), [admissions](data/admissions/LICENSE.md)

## Deploy

`make build` produces one image that serves the API and, when present, the web client. Run one instance with one worker. Set `FIREWORKS_API_KEY` as a secret and let the platform set `PORT`. Serve over HTTPS, because the session cookie requires it. The health check is `/api/v1/healthz`.

## Not done yet

- No Docker build or deployment has been tested. Live Nexus calls have only been checked with `make smoke-live`.
- The Nexus build log, user study and evaluation from the project plan have not been run.
- The team still needs to add its AI assistance disclosure.
