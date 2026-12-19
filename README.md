# Rowproof

Check whether a comparison holds up before you publish it. Rowproof recalculates the claim, looks for the subgroup or mix of groups that would change it, writes corrected wording with its source, and gives you a file anyone can verify offline.

Try: **"America West had a lower delay rate than Alaska overall."** It is true, yet Alaska had the lower rate at all five airports.

> Project description (155 characters): Editors can check a comparison before publishing: Rowproof finds hidden reversals, writes a sourced correction and exports proof anyone can verify offline.

This repository currently holds the backend. The web client is built separately in `apps/web` and is not here yet.

## Run it

Needs [uv](https://docs.astral.sh/uv/). Tested with Python 3.14.4 and uv 0.13.10.

```bash
make setup
```
```bash
make dev
```

The API is then at `http://localhost:8000/api/v1`. No key is needed: without one, claims are read by fixed rules and runs say so.

Check the sample claim from a second terminal:

```bash
curl -s -c /tmp/rp -H 'content-type: application/json' localhost:8000/api/v1/runs -d '{"dataset_id":"airlines","claim":"America West had a lower delay rate than Alaska overall.","client_request_id":"00000000-0000-4000-8000-000000000001"}'
```

Open the `events_url` it returns, without `/events`, using the same cookie file (`curl -b /tmp/rp`).

## Use your own table

Two groups, one way of splitting them, and counts. Paste it or open a CSV, TSV or XLSX file. Rowproof suggests which column is which, and nothing is used until you confirm. It keeps the address of every cell it read, refuses formulas and percentages, and tells you which cell to fix.

Practice files are in [examples](examples). They are invented.

## Verify a bundle

Download the evidence, unzip it, and run this in the folder. It needs Python only, with no network and no Rowproof code:

```bash
python3 -I replay.py --verify
```

It exits 0 on a match and 1 if any number, limit, verdict or sentence does not follow from the data. It shows the numbers follow from the table. It cannot show that the table is right.

## How it works

```
claim → typed plan → exact calculation → checks → verdict → checked wording → evidence bundle
        Nexus or      fractions,                                              separate
        fixed rules   no model                                                offline verifier
```

| Path | Holds |
|---|---|
| `apps/api/rowproof/engine` | Exact calculation, shared-mix limits, tipping point, verdicts, corrections |
| `apps/api/rowproof/language.py` | Fixed-rule claim reader, also the guard over model output |
| `apps/api/rowproof/imports.py` | CSV, TSV and XLSX reading and column suggestions |
| `apps/api/rowproof/nexus` | Prompts, provider client, reply validation |
| `apps/api/rowproof/export` | Evidence bundle and the independent offline verifier |
| `apps/api/rowproof/runs.py`, `main.py` | Investigations and HTTP |

## Model

Copy `.env.example` to `.env` and set `FIREWORKS_API_KEY` to use Fireworks Nexus. The server sends model ID `auto` to `https://api.fireworks.ai/inference/v1`, which routes between open and closed models, and shows the model that answered when the provider names one.

Nexus reads claims and objections, picks among corrections the code has already checked, and can suggest columns from headings. It never receives counts and cannot write a number. If it fails, fixed rules carry on and the run says so.

## Data

| Dataset | Source | Licence and steps |
|---|---|---|
| Airline delays at five airports | Historical teaching table | [airlines](data/airlines/LICENSE.md) |
| Southwest and Delta, October 2026 | US Bureau of Transportation Statistics, all 623,037 flights counted two ways | [carriers](data/carriers/LICENSE.md), [selection rule](data/carriers/SELECTION.md) |
| Berkeley admissions, 1973 | R `datasets` | [admissions](data/admissions/LICENSE.md) |
| Campaign example | **Synthetic.** Invented for this project | [campaign](data/campaign/LICENSE.md) |

The October 2026 airports were picked by a rule committed before the file was opened. Delta had the lower late-arrival rate at all eight, so Rowproof reports it as stable. "Delta had fewer late flights" (3,394 against 14,574) is also true, but Southwest flew far more from these airports, so the rate is the fairer figure: 12.21% against 31.46%.

## Measured so far

- **100 frozen cases, no model:** 33 fully right on the first, unseen run. 96 after fixes, on the same cases, so not a blind score. No false reassurance in either. [Details and misses](evaluation/README.md).
- **Local speed:** all checks done 92 ms after submitting, median of 100. [Details](docs/benchmarks.md).
- **20 of those cases with live Nexus:** 18 fully right, against 13 for asking Nexus directly and 15 with a structured prompt. Small sample, and our own cases. [Caveats](evaluation/README.md#with-nexus-20-cases).
- **Eight claims at once with live Nexus:** 3.0 s four at a time, 9.5 s one at a time, same answers. One claim on its own is no faster. [Details](docs/benchmarks.md).
- **Not measured:** cost, or whether it helps real people. The [tester kit](docs/study/README.md) is ready and no one has taken part.

## Test it

| Command | Does |
|---|---|
| `make test` | Lint and all tests. No key or network |
| `make verify-data` | Checks the bundled data against its sources and fingerprints |
| `make e2e` | Starts the real server, checks a claim and a messy spreadsheet, and verifies the bundle with networking off |
| `make eval` | The 100 frozen cases |
| `make bench` | Local timings |
| `make smoke-live` | Three real Nexus calls or more. Spends credit |
| `make build` | Docker image |

Provider tests use labelled stubs. They are not evidence of a live call.

## Read more

[API guide](docs/api.md) · [Method](docs/methodology.md) · [Limits](docs/limitations.md) · [Demo script](docs/demo.md) · [Release evidence](docs/release-evidence.md)

## Deploy

`make build` produces one image that serves the API and, when present, the web client. Run one instance with one worker. Set `FIREWORKS_API_KEY` as a secret and let the platform set `PORT`. Serve over HTTPS, because the session cookie requires it. The health check is `/api/v1/healthz`. No Docker build or deployment has been tested yet.

## AI assistance

Most of the backend code, tests and documents in this repository were written with Claude Code, an AI coding assistant, under the direction of the team. The app itself calls Fireworks Nexus when a key is set.

The team still needs to check this statement, add how the web client was made, and describe its own use of Nexus.
