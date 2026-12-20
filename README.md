<div align="center">

<img src="apps/web/public/rowproof.svg" alt="Rowproof" width="96" />

# Rowproof

[![live](https://img.shields.io/badge/live-userowproof.xyz-5BA4FF)](https://userowproof.xyz)
![tests](https://img.shields.io/badge/tests-551%20backend%20%C2%B7%20115%20evaluation-2FA46A)
![arithmetic](https://img.shields.io/badge/arithmetic-exact%20fractions-black)
![evidence](https://img.shields.io/badge/evidence-offline%20verifiable-2FA46A)
![stack](https://img.shields.io/badge/stack-React%2019%20%C2%B7%20FastAPI%20%C2%B7%20DuckDB%20%C2%B7%20Python%203.14-1f1f23)

### A headline can be true and still be misleading.

**Challenge a draft against the rows. See when a comparison reverses. Publish a correction your colleague can verify offline.**

[**Open the live app ↗**](https://userowproof.xyz) · [**Check your own claim ↗**](https://userowproof.xyz/check) · [**Upload a spreadsheet ↗**](https://userowproof.xyz/import) · [**Verify an evidence ZIP ↗**](https://userowproof.xyz/verify) · [**See the editor study ↗**](https://userowproof.xyz/study/results)

Built for the **Fireworks Ultra-fast Buildathon — Indie track** · Live at **[userowproof.xyz](https://userowproof.xyz)** · Engine `1.2.1`

</div>

---

## ▶ Demo

*Thirty seconds on the live site. No signup. No model request on page load.*

Open the [live app](https://userowproof.xyz/) and choose **See the airline reversal**. You are about to publish:

> America West had a lower delay rate than Alaska overall.

The numbers are real: America West had **787 delayed flights out of 7,225 (10.89%)**; Alaska had **501 out of 3,775 (13.27%)**. The pooled claim holds. Yet Alaska had the lower delay rate at **every one of the five airports**. Give both airlines the same airport mix and the gap swings **−2.38 → +6.58 percentage points**.

One click changes a misleading headline into a sentence an editor can defend:

> **In this five-airport sample, America West had fewer delays proportionally overall (10.89% vs 13.27%), while Alaska had a lower delay rate at every airport.**

Rowproof checks the draft against the rows, shows why the ranking changes, lets the editor challenge the assumption in plain English, and exports an evidence ZIP that a colleague can verify with networking off.

[![Rowproof shows the original result, the airport-by-airport reversal, and the equal-mix comparison with the gap crossing zero.](docs/screenshots/1440-equal.png)](https://userowproof.xyz/)

**[Try one objection](#challenge-it-yourself)** · **[See the exact counts](#why-the-reversal-happens)** · **[Verify a bundle offline](#verify-an-evidence-bundle)** · **[Four-minute run of show](docs/demo.md)**

**Try the spreadsheet reversal too.** Open [the synthetic returns log](https://userowproof.xyz/import?example=returns), choose **Preview table** → **Try fixed rules**, then choose **Only delivered parcels** and run it again. Counting returns per parcel sent, Pine leads (10% vs 8%). Counting returns per delivered parcel, Cedar leads (16% vs 11.11%). The numerator stays the same; the population changes. You confirm the formula before any calculation runs. [See both calculations](docs/screenshots/production-rates.png) · [Inspect the live trace](docs/checks/production-rates.json).

---

## Table of contents

- [The problem](#the-problem)
- [What Rowproof is](#what-rowproof-is)
- [Verify it yourself in 30 seconds](#verify-it-yourself-in-30-seconds)
- [Judge's two-minute audit trail](#judges-two-minute-audit-trail)
- [Live proof from production](#live-proof-from-production)
- [What editors actually did](#what-editors-actually-did)
- [Why the reversal happens](#why-the-reversal-happens)
- [Architecture](#architecture)
- [The checks every claim runs](#the-checks-every-claim-runs)
- [Challenge it yourself](#challenge-it-yourself)
- [The tipping point](#the-tipping-point)
- [Nexus: what the model can and cannot change](#nexus-what-the-model-can-and-cannot-change)
- [Verify an evidence bundle](#verify-an-evidence-bundle)
- [Use your own table](#use-your-own-table)
- [The API](#the-api)
- [Engineering decisions](#engineering-decisions)
- [What's real vs simplified: the honesty table](#whats-real-vs-simplified-the-honesty-table)
- [Tech stack](#tech-stack)
- [Project layout](#project-layout)
- [Run it locally](#run-it-locally)
- [Tests and measurements](#tests-and-measurements)
- [Data and sources](#data-and-sources)
- [Read more](#read-more)
- [AI assistance and disclosure](#ai-assistance-and-disclosure)

---

## The problem

A comparison of two groups can be **true overall and false in every subgroup** when the groups are unevenly spread across the subgroups. This is Simpson's paradox, and it shows up in real editorial work: airline delays by airport, hospital outcomes by severity, admissions by department, returns by delivery status, campaign conversions by audience.

The pooled number is not a lie. The problem is that it is **incomplete**. An editor who publishes only “America West had the lower delay rate” has told the reader something true and hidden the fact that Alaska won every airport. Giving America West and Alaska the same passenger mix reverses the ranking, because America West flew 72.73% of its flights through Phoenix — its best airport — while Alaska flew 6.17% there.

Two things are missing from ordinary tools:

1. **A check against the rows.** A chat model can read a table, cite the right counts, and still approve “10% higher” when the counts differ by 10 percentage points. It can also guess a denominator the data cannot settle.
2. **A sentence the editor can hand to someone else.** A chart or a spreadsheet does not carry its assumptions, exact arithmetic, source cells and checked wording into the next person's hands.

Rowproof is built around both. It does not decide what the data means, prove causation or test statistical significance. It checks whether a stated comparison follows from the supplied rows, shows the assumptions that change the answer, and gives the editor wording and evidence that survive scrutiny.

## What Rowproof is

**Editorial verification infrastructure**: a typed claim compiler, an exact calculation engine, a deterministic check runner, an optional Nexus-backed interpretation layer, an offline evidence bundle, and a browser verifier that runs without a server.

<div align="center">

**`CLAIM → VERIFY → CHALLENGE → REWRITE → VERIFY OFFLINE`**

</div>

1. **Claim** — Start from the editor's draft, or build a typed comparison directly. Rows, not model prose, are the source of truth.
2. **Verify** — Rowproof compiles the claim into a typed plan, pools the real counts and computes rates as exact fractions. Then it runs the checks: overall accuracy, subgroup consistency, equal mix, every permitted shared mix, data quality and evidence replay.
3. **Challenge** — Change the airport mix, exclude a stratum, set a minimum share, edit weights to 100%, or ask a follow-up in plain English. The original result stays pinned beside the scenario. Impossible constraints are refused with an explanation.
4. **Rewrite** — Rowproof proposes corrections from checked clauses only. A correction cannot invent a rate, a group, a scope or a cause. The editor applies and rechecks one before copying it.
5. **Verify offline** — Download the PDF and ZIP. The browser verifier runs in a WebAssembly sandbox after the page is ready, or a colleague can run the bundled standalone Python verifier with no external packages. Editing one count in a disposable copy makes verification fail.

**What Rowproof is not.** It does not select a causal explanation, replace a statistics test, open individual rows hidden inside aggregate counts, or authenticate the source of an uploaded file. It describes the supplied records and makes the editorial assumptions explicit.

## Verify it yourself in 30 seconds

Use a fresh browser session on the public site.

1. Open **[userowproof.xyz](https://userowproof.xyz/)** and choose **See the airline reversal**. Notice that the headline is already on screen with the overall result and the five-airport qualification together. Click **10.89%** to open the 787 delayed / 7,225 total counts.
2. Choose **Equal mix**. Set 20% at each airport for both airlines. The original observed result stays visible. The gap moves from **−2.38 pp** to **+6.58 pp**, and the chart crosses a labeled zero line.
3. Choose **Explore why** → **Exclude Phoenix** → **Continue without Phoenix**. America West's delay rate becomes **18.88%** against Alaska's **13.81%**, a **+5.08 pp** gap. Choose **Reset** to return to the exact original result.
4. Under **All shared mixes**, choose **10% minimum**. With every airport at least one-tenth of both airlines' shared mix, the gap must stay between **+4.66 and +9.23 pp**. Open either bound to see the weights and counts attaining it.
5. Choose **Review correction** → **Review wording** → **Apply and recheck**. Read each clause beside its supporting facts. Choose **Copy sourced sentence**, **Download PDF**, and **Save evidence ZIP**.
6. Open **[Verify](https://userowproof.xyz/verify)** in another tab. Wait for **Ready for offline use**. Disconnect the network, drop in the ZIP, and compare the three codes with the PDF. In [the recorded run](docs/checks/airlines-verification.txt), the verifier rebuilt **148 facts and 2 checked clauses**. Changing one count from 497 to 496 produced a mismatch.

**Try a live objection.** On the airline result, tick **Ask Nexus to interpret this follow-up**, enter *“What if we benched Phoenix and kept all the other flights together?”*, and choose **Test objection**. The fixed rules offered no reading for that phrasing. Nexus proposed excluding Phoenix; nothing ran until it was confirmed. [Phoenix follow-up screenshot](docs/screenshots/phoenix-followup.png) · [Recorded live checks](docs/checks/production-reader.json).

**Try a claim that holds up.** Return to the homepage and choose **Compare Delta and Southwest**. Delta's lower late-arrival rate holds overall (**12.21% vs 31.46%**) and at all eight selected October 2026 airports. A good checker must confirm a supported claim as clearly as it flags a reversal.

**See it on a phone:** [Observed result](docs/screenshots/390-observed.png) · [Equal mix](docs/screenshots/390-equal.png) · [Weights](docs/screenshots/weights.png) · [Checked wording](docs/screenshots/checked.png)

## Judge's two-minute audit trail

No self-awarded scores. Each rubric row links to something you can run or inspect yourself.

| What to check | Where to look | What you should see |
|---|---|---|
| **User value: an editor finishes with a correct, sourced sentence** | [Live editor study](https://userowproof.xyz/study/results) · [Protocol](docs/study/README.md) · [Scoring key](docs/study/scoring-key.md) | Balanced assignments across four synthetic tables; 10 self-selected sessions on the current build; **10/10 fully correct, sourced answers with Rowproof vs 8/10 with the usual tool**. Denominators, timings and limits are shown, including the honest misses. |
| **Technical execution: inspect the exact math** | [Method](docs/methodology.md) · [Exact engine](apps/api/rowproof/engine) · [Independent verifier](apps/api/rowproof/export/replay.py) | Exact fractions, pooled counts before division, closed-form shared-mix bounds with witness weights, exact tipping-point solve. Run `make test` and `make compare` without credentials. |
| **Technical execution: break the evidence** | [Verify](https://userowproof.xyz/verify) · [Tamper check](docs/checks/airlines-verification.txt) | One count edited in a disposable copy fails offline verification; the original bundle reconstructs from source rows using an independent verifier. [Mismatch screenshot](docs/screenshots/verification-mismatch.png). |
| **Demo: understand the reversal in under 30 seconds** | [Live site](https://userowproof.xyz/) · [Automated timings](docs/release-evidence.md#automated-browser-timings) · [Four-minute run of show](docs/demo.md) | In an automated Chrome session, the airport exception was visible **3.76 s** after navigation on desktop and **3.05 s** at phone width. Those are software timings, not human comprehension. A human records the spoken demo in their own voice. |
| **Documentation: reproduce from a clean checkout** | [Run it locally](#run-it-locally) · [Release evidence](docs/release-evidence.md) · [Tests](#tests-and-measurements) | Docker or native setup, no key required; 551 backend and 115 evaluation tests pass locally; production deployment verified file-by-file. |
| **Judgment: does it know where it fails?** | [Honesty table](#whats-real-vs-simplified-the-honesty-table) · [Limits](docs/limitations.md) · [Sheet failure S13](docs/sheet-evaluation.md#after-the-failure) · [Four-way result](docs/four-way.md) | Rowproof loses on a broader 20-task four-way test (12/20 vs 15/20 for direct Nexus) and misses an ambiguous conversion denominator until a later guard pauses it. Both are documented with raw data. |

## Live proof from production

At **19:49 UTC on 20 December 2026**, runtime [`2542981`](https://github.com/Cage4D/Rowproof/commit/2542981816b08b4291faf8ca49d8db0fbe975f16) was deployed to **[userowproof.xyz](https://userowproof.xyz)** from the committed release. The live health endpoint reports:

```json
{"status":"ok","engine_version":"1.2.1","datasets":{"airlines":"ready","admissions":"ready","carriers":"ready","campaign":"ready"},"live":"available"}
```

- All **108 packaged files** matched the release manifest; the isolated trial loaded all four datasets; the public client entry and three sampled assets matched the local build byte-for-byte.
- `/`, `/check`, `/study`, `/study/preview`, `/study/results`, `/verify`, `/evaluation` and `/api/v1/healthz` returned HTTP 200 from a fresh HTTPS client.
- The switch preserved **15 study records** across three builds (1 + 4 + 10), with the database integrity check passing before and after.
- Live Nexus is available with a server-side **100 provider-attempt daily cap**. The public app shows the model that actually served a response, or marks metadata unavailable. Nexus is never called on page load.
- **[Live study results](https://userowproof.xyz/study/results)** and the downloadable JSON are served by the production API. Counts below are described with their denominator and date because this is an active, self-selected study.

[Release evidence and rollback record](docs/release-evidence.md) · [Raw production traces](docs/checks/production-reader.json) · [Live health](https://userowproof.xyz/api/v1/healthz)

## What editors actually did

The public [editor study](https://userowproof.xyz/study/results) measures **time to a correct, sourced sentence**. It is a structured decision task, not a claim that Rowproof writes better prose unaided.

Four synthetic tables (two subjects × two variants) are balanced across eight rotations so each participant sees a different subject and a different tool on the second task. Both arms receive the same draft, sentence template and citation repair. In the assisted arm, Rowproof additionally shows the computed rates beside each category and flags entries that conflict with the evidence; the participant may correct a choice or explicitly keep it. The server grades only the submitted sentence and discards the answer fields.

**Live public report on build `ec577eec6a96c507`** (10 self-selected browser sessions; each attempted both tasks; 0 active when read):

| Outcome | Usual tool | Rowproof |
|---|---:|---:|
| Submitted | 10/10 | 10/10 |
| **Fully correct, sourced sentence** | **8/10** | **10/10** |
| Correct publish/revise decision | 9/10 | 10/10 |
| Correct leader in all three categories | 8/10 | 10/10 |
| Extra assistance reported | 5/10 | 4/10 |
| Median time among correct answers | 90.6 s | 96.2 s |

- Among the **8 sessions where both answers were correct**, the paired median difference (usual minus Rowproof) was **+1.7 s**. The overall correct-answer medians point the other way (90.6 s vs 96.2 s). With 10 self-selected sessions, possible repeat visitors and no unique-human verification, **we make no speed-savings claim.**
- The final mix-comprehension question was answered correctly by **8 of 9** respondents. **9 of 9** who answered said they would use Rowproof again to check a headline — stated intent, not measured repeat use.
- An earlier [five-session build](https://userowproof.xyz/study/results?build=da04ba9621e20e5a) is kept separate: Rowproof had **1/5** fully correct, sourced answers vs **0/5** for the usual tool, and more correct category leaders (4/5 vs 2/5), but fewer correct publication decisions (4/5 vs 5/5). Neither tool reached the five-correct threshold for a median.
- The score that matters is the first row: **a sentence that is fully right and sourced**, not a faster wrong sentence. The pilot is small and exploratory; sessions are not a probability sample, and some may span a deployment. [Protocol and limitations](docs/study/README.md) · [Evidence brief](docs/evidence-brief.md#did-editors-do-better-with-rowproof).

**Software speed and reliability, measured separately.** Automated browser runs are not human studies:

| Automated check | Observed result | Scope |
|---|---|---|
| [Public 1440 × 900 Chrome run](docs/checks/93fba7c-1440.json) | Airport exception visible **3.763 s**; rechecked sourced wording **7.005 s** after navigation | One automated session, no model call |
| [Public 390 × 844 Chrome run](docs/checks/93fba7c-390.json) | Airport exception visible **3.046 s**; rechecked sourced wording **6.641 s** | One automated session, no model call |
| [100 warm local HTTP runs](docs/checks/93fba7c-loopback.json) | Submit to last check **31.5 ms median**, **61.4 ms p95**; equal mix **7.5 ms median** | Loopback, structured mode, excludes human reading |
| [Cross-browser matrix](evaluation/study_preview/matrix.json) | **63/63** checks across Chromium, Firefox and WebKit at 390, 820 and 1440 px; nine airline reversal runs **379 ms median** locally | Emulated sizes, local server, includes an earlier rate-limit failure and retest |
| [Balanced 60-pair scripted comparison](evaluation/paired_study/results.json) | Both workflows **60/60** fully correct; programmed calculator **130.5 ms** median vs Rowproof **388.5 ms**; conflict warning **12/12** | Zero participants, zero provider calls; Rowproof is slower when a scripted calculator already knows the answer |

## Why the reversal happens

| Airport | America West delayed / flights | Rate | Alaska delayed / flights | Rate | Lower rate |
|---|---:|---:|---:|---:|---|
| LAX | 117 / 811 | 14.43% | 62 / 559 | 11.09% | Alaska by 3.34 pp |
| PHX | 415 / 5,255 | 7.90% | 12 / 233 | 5.15% | Alaska by 2.75 pp |
| SAN | 65 / 448 | 14.51% | 20 / 232 | 8.62% | Alaska by 5.89 pp |
| SEA | 61 / 262 | 23.28% | 305 / 2,146 | 14.21% | Alaska by 9.07 pp |
| SFO | 129 / 449 | 28.73% | 102 / 605 | 16.86% | Alaska by 11.87 pp |
| **Pooled** | **787 / 7,225** | **10.89%** | **501 / 3,775** | **13.27%** | **America West by 2.38 pp** |

America West flew **72.73%** of its flights through Phoenix, where both airlines have low delay rates; Alaska flew **6.17%** there. Phoenix carries more weight in America West's pooled rate, pulling its overall average down. When each airport receives the same weight — **20%** for a five-airport equal mix — Alaska's per-airport advantage produces a **6.58 pp** gap in Alaska's favor.

The arithmetic is exact:

- Each rate is `events / (events + eligible non-events)` pooled across every row in that group, never an average of subgroup rates unless the mix is explicitly equal.
- A gap is **percentage points** (difference of rates). It is not a relative percent. On the frozen test case, 30/100 vs 20/100 is **10 percentage points** higher or **50% higher** relative to the smaller group; “10% higher” is wrong.
- Rounding happens once, at display. Every intermediate value is a `Fraction`; witness weights and tipping points are exported as exact rationals.
- The shared-mix bounds are complete. With minimum share `f` across `k` strata, every stratum gets `f`, and the remaining `1 − kf` mass goes to the smallest per-stratum gap for the minimum and the largest for the maximum. Blending those two mixes attains every value between them. [Engine derivation](apps/api/rowproof/engine/bounds.py).

Observed differences do not show why flights were delayed or how either airline would perform under a different schedule. The airline table is a **historical teaching table** with five grouped airport counts; no individual flight records exist in the source. [Dataset notes](data/airlines/LICENSE.md) · [Method](docs/methodology.md).

## Architecture

```
             ┌──────────────────────────────────────────────────────────────────────┐
             │                         Browser client (React)                       │
             │  claim editor · scenario controls · stress test · study dashboard    │
             └───────────────┬──────────────────────────────────────┬───────────────┘
                             │ typed HTTP + SSE                     │ offline verification
                             ▼                                      ▼
        ┌────────────────────────────────────┐        ┌─────────────────────────────┐
        │      FastAPI service (one worker)   │        │  Browser verifier (Pyodide) │
        │  preview → run → events → scenario  │        │  replay.py + WASM Python    │
        │  challenge → recheck → PDF / ZIP    │        │  no network after load      │
        └───────────┬──────────────┬──────────┘        └─────────────────────────────┘
                    │              │
       Nexus or fixed rules       │ exact engine
                    │              ▼
        ┌───────────▼──────┐  ┌───────────────────────────────────────┐
        │ typed plan       │  │ Fractions + DuckDB                    │
        │ validated, never │  │ pooled rates · subgroup checks ·      │
        │ does arithmetic  │  │ equal / pooled / custom weights ·     │
        └──────────────────┘  │ shared-mix bounds · tipping point     │
                              └───────────────────┬───────────────────┘
                                                  ▼
                              ┌───────────────────────────────────────┐
                              │ Evidence ZIP                          │
                              │ rows · plan · scenario · facts ·      │
                              │ checks · bounds · clauses · SQL ·     │
                              │ report · independent replay.py        │
                              └───────────────────────────────────────┘
```

| Layer | Responsibility |
|---|---|
| **[apps/web](apps/web)** | React 19 + Vite client, generated TypeScript contracts, accessible scenario UI, offline verifier worker, generated artwork programs |
| **[apps/api/rowproof/engine](apps/api/rowproof/engine)** | Exact fraction arithmetic, stratum checks, shared-mix bounds and witness weights, tipping-point solve, verdicts, checked corrections |
| **[language.py](apps/api/rowproof/language.py)** | Deterministic claim reader **and** the guard that validates every model-proposed plan |
| **[imports.py](apps/api/rowproof/imports.py)** | Bounded CSV, TSV and XLSX reader with sheet selection, cell provenance, header mapping and explicit refusal of formulas/percentages without counts |
| **[nexus](apps/api/rowproof/nexus)** | Prompt construction, provider client, reply validation, retries, reason codes, served-model metadata |
| **[export](apps/api/rowproof/export)** | Evidence bundle builder, PDF report, independent standalone verifier that shares no calculation code with the engine |
| **[runs.py](apps/api/rowproof/runs.py), [main.py](apps/api/rowproof/main.py)** | Session-scoped runs, SSE events, scenarios, challenges, replay, rate limiting, static client serving |
| **[study.py](apps/api/rowproof/study.py), [study_reports.py](apps/api/rowproof/study_reports.py)** | Opt-in balanced editor study, grade-only storage, cohort separation, public report thresholds |

## The checks every claim runs

Each finished investigation exposes a six-row **Claim Stress Test**. A status is never a confidence score; it is a statement about the supplied records.

| Check | Question it answers | How Rowproof decides |
|---|---|---|
| **Numerical accuracy** | Does the stated direction, magnitude and precision hold? | Recomputes pooled rates and the signed gap as exact fractions; compares wording at its written precision; distinguishes percentage from percentage points and detects ambiguous group/measure references. |
| **Subgroup consistency** | Does the direction agree wherever both groups appear? | Checks every shared stratum. Reports *Stable*, *Mixed* or *Reverses* without calling a true overall claim false merely because a stratum disagrees. |
| **Equal mix** | What happens with the same mix for both groups? | Standardizes both groups to equal stratum shares, pooling counts first. Shows standardized rates and the gap change against the observed baseline. |
| **Sensitivity across feasible weights** | Over every permitted shared mix, how large and small can the gap get? | Exact closed-form lower and upper bounds with the weights attaining each; reports a tie witness when zero is feasible; rejects infeasible floors. |
| **Data quality** | Are counts missing, zero, negative or small? | Rejects malformed counts; warns below 30 observations as a display rule, not a significance test; never silently imputes or drops rows. |
| **Evidence replay** | Does an independent implementation agree? | Runs a fresh calculation and the standalone verifier. The row stays **Not yet verified** until replay actually runs, and a later edit invalidates the badge. |

The stress test accompanies scenarios rather than silently mutating the claim. The original result stays pinned while the editor changes one assumption. Every number links to the exact rows, filters, formula and fact ID behind it.

## Challenge it yourself

On any result:

- **Equal mix** gives both groups identical stratum weights.
- **All shared mixes** lets the editor set a minimum share per stratum and reports the feasible gap range plus the exact weights attaining each bound.
- **Edit weights** accepts exact shares that must total 100%; anything else is rejected and never rescaled.
- **Explore why** excludes a stratum, restores it with **Reset**, and shows the changed population and weights.
- **Build a comparison** lets the editor specify groups, measure, direction, scope, filters and label directly. A new edit preserves the previous investigation as read-only history.
- **Ask Nexus to interpret this follow-up** turns a plain-English objection into a proposed typed change. The editor sees the interpretations side by side, confirms the selected change, and only then does Rowproof compute. When the fixed rules cannot read a follow-up, the app says so rather than guessing.

**Keyboard and accessibility.** Controls have visible focus order, the mix transition honors `prefers-reduced-motion`, and color is paired with words and shapes. Every finding opens its own counts, formula, assumptions and source; no chart depends on hover. The automated suite runs axe scans at desktop, tablet and phone widths; those scans do not establish full accessibility. [Limits](docs/limitations.md) · [Method](docs/methodology.md).

## The tipping point

“How much would have to change before the ranking ties?” is answered for a **specified path**, not for all possible data changes.

Move both groups from their observed mix toward a chosen shared target with parameter `t ∈ [0, 1]`, keeping stratum rates fixed. The signed gap along that path is linear:

```
D(t) = D0 + t (D1 − D0)
```

The first tie is at `t = D0 / (D0 − D1)` when defined and feasible. Rowproof returns the exact fraction, states whether the direction strictly reverses beyond it, and lets the editor jump directly to that point. If denominators or common support are missing, the calculation is disabled.

For the **synthetic campaign** in [the bundled fixture](data/campaign/data.csv) (clearly labeled synthetic), moving both groups toward 50/50:

- Overall: A has **90/100** returning and **2/20** new → **76.67%**; B has **19/20** returning and **15/100** new → **28.33%**. A leads overall by **48.33 pp**.
- At equal weights: A is **50%**, B is **55%**; B leads by **5 pp**.
- Along the path toward equal weights, tie occurs at **t = 29/32 = 90.625%** of the path. Just below it A still leads; at it the gap is zero; beyond it B leads.
- Restore A/New to **4/20**: the constant five-point “B leads under every shared mix” conclusion disappears. Enter **21/20**: input validation rejects the row with an actionable message. Restore a valid row and recover without reload.

The app also provides **Find tipping point**, equal mix, pooled mix and custom weights as separate scenario views. The tipping point is the earliest tie along the chosen path, never a claim of a global minimum over arbitrary changes. [Boundary and regression tests](tests/test_exact_sweep.py) · [Method](docs/methodology.md).

## Nexus: what the model can and cannot change

When a server-side Nexus key is configured and live mode is enabled, [Nexus Auto](https://docs.fireworks.ai/nexus/quickstart) can interpret opted-in language and propose structure. It **never** performs arithmetic and never writes an unchecked sentence.

| Job | What Nexus may do | Guardrail | What happens without a key / on failure |
|---|---|---|---|
| Interpret a claim or objection | Return a typed plan or a clarification request | Validated against the app schema and dataset vocabulary; names, measures, scopes and filters must match known concepts; the fixed-rule reader also guards the proposal | Fixed rules run the structured workflow; ambiguous language asks for clarification; the original input is preserved |
| Select spreadsheet columns | Map headings to group, stratum, events and total | Only after separate consent; shares question, headings and cell types, not full tables; proposals that are ambiguous or duplicate roles are left blank for manual mapping | Manual mapping remains fully available; preview and validation work offline |
| Choose or word a correction | Select among checked clauses and return editorial wording | Clauses are computed locally from checked facts; the model cannot introduce a figure, source, scope or cause; accepted wording is rechecked before copy is enabled | Fixed templates supply a checked sentence |
| Recover from provider failure | — | 401/403 access errors are not retried; timeout, rate-limit, malformed or truncated responses surface a short reason code and degrade cleanly; stale responses are dropped by revision | The editor keeps their draft and can continue with fixed rules |

**Inspectability.** The interface shows real stage status and elapsed time; the requested model; the served model when the provider returns one; and whether a response is live, structured or degraded. Missing metadata is marked unavailable, replay badges stay unverified until replay actually runs, and no verified dollar cost is claimed. The server sends model ID `auto` to `https://api.fireworks.ai/inference/v1`.

**Live evidence.** In the [recorded production check](docs/checks/production-rates.json), Nexus mapped “packages that reached the customer” to delivered parcels in **989 ms**, using **565 tokens** and **one request**; the served model was `deepseek-v4p1-flash-1214-ultrafast`. Rowproof then calculated the rates locally and required confirmation. A single synthetic example does not establish model reliability. [Production spreadsheet trace](docs/screenshots/production-rates.png) · [Three-step live trace](docs/checks/nexus-live-sequence.json).

**Consent, privacy and budgets.** Copy `.env.example` to `.env` and set `FIREWORKS_API_KEY` to a **Nexus API key**. Nexus and Fireworks Platform accounts are separate; a Platform key received HTTP 403 during the [access check](docs/release-evidence.md#nexus-access-retest). The key stays server-side. Set `DAILY_CALL_LIMIT` and `LIVE_ENABLED=false` to disable inference. Uploaded tables reach the server; untrusted data is rendered as text, never HTML. Previews expire after 15 minutes; saved runs and tables expire within `RUN_TTL_HOURS` (max 24). No inference runs on page load. The live service currently caps provider attempts at 100 per UTC day.

## Verify an evidence bundle

**In the browser.** Open [Verify](https://userowproof.xyz/verify) and wait for **Ready for offline use** (about 12 MB of WebAssembly and Python on first load). Disconnect the network, then choose or drop the ZIP. The archive stays on the device. Match three identifiers against the PDF: **Selection** identifies the chosen calculation, **Analysis** the result and **Wording** the editorial evidence. The verifier accepts Rowproof ZIPs up to 4 MiB compressed / 16 MiB unpacked; checks time out after 15 seconds.

**Standalone, with no dependencies.** Extract the ZIP, open the folder and review `replay.py` before running it with Python 3.11+:

```bash
python3 -I replay.py --verify
```

Exit **0** means verified, **1** means mismatch, **2** means unsupported or malformed input. The verifier reconstructs facts, checks, bounds, verdicts and checked clauses from `data.csv`, `plan.json`, `scenario.json` and `queries.sql`; it does not import the production calculation engine. The readable report, model trace and checksums are checked for integrity, not re-derived. Verified output names the fact and clause counts, for example:

```
VERIFIED: 148 facts and 2 checked clause(s) rebuilt from data.csv
```

**A tamper test with networking disabled.** On macOS with `sandbox-exec`, or Linux with unprivileged user namespaces:

```bash
uv run python scripts/check_demo_bundle.py path/to/rowproof-airlines-*.zip
```

The helper compares the bundled verifier against this checkout, runs it with networking blocked, verifies the original, then edits one count in a disposable copy and requires rejection. Recorded output: [airline bundle](docs/checks/airlines-verification.txt) · [synthetic campaign](docs/checks/custom-verification.txt) · [mismatch screenshot](docs/screenshots/verification-mismatch.png).

**What verification does and does not prove.** A match establishes **internal consistency**: the sentence follows from the included counts and plan. It does not prove that the original data is authentic, current or correctly transcribed. Check the source separately, including the dataset fingerprint and licence notes.

## Use your own table

Open **[Paste a table](https://userowproof.xyz/import)** and paste CSV/TSV or choose a local `.csv`, `.tsv` or `.xlsx` file. Limits are explicit: up to 1 MiB file, 2,000 rows, 40 columns per sheet, 20 sheets. (The bundled [synthetic messy workbook](examples/synthetic-messy.xlsx) and [reordered CSV](examples/synthetic-reordered.csv) exercise the importer.)

1. **Preview** — Choose a sheet, inspect the header row and the proposed column roles. Each role is tied back to its original cell and line or sheet coordinate.
2. **Confirm mapping** — Rowproof suggests group, stratum, events and total using aliases. You can always map manually. Ambiguous or duplicate roles must be resolved; nothing runs on unconfirmed suggestions.
3. **Validate** — Errors name the row or cell and say how to fix them without retyping valid rows. Formulas are never executed and are refused even if the workbook cached a value. `.xls`, merged-cell side effects and percentages without counts are explained, not silently coerced.
4. **Investigate** — The confirmed table enters the same calculation, challenge, wording, export and verification path as the bundled datasets.
5. **Manage** — **Edit table** creates an editable copy with a new fingerprint; **Delete table** removes the snapshot and its runs. Pasted data is always labeled **unverified**.

**Real Excel example:** [Try passenger workbook](https://userowproof.xyz/import) loads six historical Titanic age/class rows from an Excel workbook, including a notes sheet. The proposed claim that adults had the higher survival rate fails: **36.62%** adult vs **52.29%** child. Two child cells are 100% survival from tiny groups, and Rowproof flags the fragility. [Source, rebuild steps and expected result](docs/passengers.md).

**Nexus-assisted column naming.** For unfamiliar headings, tick the consent option to share only the question, headings and cell types. When several denominators fit and the question is ambiguous, Rowproof leaves the role blank and asks the editor to choose; see the recorded [S13 production recovery](docs/checks/production-s13.json), which verified 75.00% vs 63.31% without any model call.

## The API

Base path `/api/v1`; exact schemas live in [docs/openapi.json](docs/openapi.json) with a drift test against the generated TypeScript client. Full guide: [docs/api.md](docs/api.md).

| Method and path | Purpose |
|---|---|
| `GET /datasets` | Bundled datasets, source notes, units and whether live inference is configured |
| `POST /preview` | Local reader returns typed bindings, a draft plan or clarification options; creates no run |
| `POST /runs` | Start an investigation from a claim or typed plan; idempotent via `client_request_id` |
| `GET /runs/{id}/events` | SSE stream: `run.accepted`, `plan.ready`, `baseline.ready`, `check.completed`, `narrative.ready`, `run.finished` |
| `POST /runs/{id}/resolve` | Answer a required clarification; nothing is computed before a choice |
| `POST /scenarios` | Observed, pooled, equal, floor, endpoint, omission, custom weights or path scenario without mutating the claim |
| `POST /challenge` | Create a child run from an objection or explicit change |
| `POST /repairs` → `POST /recheck` | Suggest checked corrections, then accept one; copy stays disabled until recheck succeeds |
| `POST /report` | Replayed PDF for the checked revision and optional scenario |
| `POST /replay` | Compare a fresh calculation with the independent verifier |
| `GET /bundle` | Deterministic evidence ZIP for the current selection and checked wording |
| `GET /facts/{id}` | Exact display, fractional rational and supporting rows; `format=csv` exports source rows |
| `GET /study/results` | Thresholded aggregate study report, current build plus separate earlier cohorts |

Rendering rules are part of the contract: display the server's `display` string, never recompute or round it; treat absent facts as undefined with a reason, never zero; render labels as text, never HTML; mark degraded/structured runs honestly; do not call a structured run a Nexus result. Scenarios carry `expected_revision`; stale corrections are refused.

## Engineering decisions

**Why exact fractions instead of floats?** Rounding traps change editorial verdicts. `Fraction` arithmetic means a stated boundary like “exactly 10%” or a tipping point like `29/32` is checked and exported exactly; rounding happens once for display. Witness weights reconstruct the reported extrema inside the engine and raise if they fail.

**Why let the model propose but never compute?** Language is genuinely hard for fixed rules; arithmetic and scope discipline are genuinely hard for models. Rowproof splits the work at the typed plan boundary. A model proposal that fails schema or dataset validation is rejected with a short reason code; local code computes every number. In the [18-case test](docs/evidence-brief.md), fixed rules tied the model-assisted product at 18/18 — the gain there came from validation, not from having a model. On [24 spreadsheet questions](docs/sheet-evaluation.md), Nexus raised clear-task completion from 2/18 to 18/18 over the conservative fixed reader, matching direct Nexus with the same checker. On [20 broader tasks](docs/four-way.md), direct Nexus beat Rowproof **15/20 vs 12/20**; we publish that loss.

**Why bounds are closed-form, not sampled.** Sampling shared mixes can miss the extremum or produce weights nobody checked. Putting the floor on every stratum and the free mass on one extremum stratum proves the bound, gives a witness, and makes the feasible interval complete. The `bounds.py` docstring states the proof; boundary tests cover infeasible floors, varying strata counts and ties.

**Why keep the original visible during every challenge?** The observed comparison is a fact about the supplied population. A changed mix is a different question. Conflating them lets an editor accidentally publish a standardized rate as if it were observed. Rowproof keeps the original pinned, labels the scenario, draws observed and adjusted gaps on the same scale with a zero line, and preserves scenario state while evidence is inspected.

**Why a separate verifier instead of trusting the engine's output?** A bug shared by calculation and export would pass a self-check. `replay.py` is bundled source: stdlib-only, independent of the production engine, and reviewable by a colleague. The ZIP also ships `queries.sql`, `parameters.json` and a fingerprint so the reader can inspect the actual DuckDB queries.

**Why cohort-separate study results?** The product changes during a live study. Pooling across releases would mix different guidance and implementations. Results are grouped by enrollment build; scores appear only at five observations, paired timing only at five both-correct sessions; earlier cohorts stay separate and downloadable. Active timed tasks and current runs block deployment switches.

**Why deterministic output?** The evidence ZIP pins timestamps to 1980 and sorts entries, so identical inputs produce identical bytes. That makes source diffs, checksums and offline reproduction meaningful.

## What's real vs simplified: the honesty table

| Claim or feature | Status | Honest limit |
|---|---|---|
| Pooled rates, subgroup directions, bounds, ties and tipping points | **Real** — recomputed exactly from supplied rows | Describes only the supplied aggregate counts; no inference about causes, significance or future behavior |
| Offline evidence verification | **Real** — browser Pyodide and standalone stdlib Python | Proves internal consistency with included counts and plan, not source authenticity |
| Live Nexus interpretation and mapping | **Real when configured** — model and served metadata shown | One production mapping and a small frozen set; models can misinterpret phrasing; rate limits and failures degrade to fixed rules |
| Human editor study | **Real opt-in browser pilot** — grade-only storage, balanced rotations | 10 self-selected sessions on the current build; repeat visitors can't be excluded; no unique-human verification; no speed claim |
| Automated browser and scripted comparisons | **Real automation, not people** | Timings exclude human reading; scripted calculator already knows the answer and is faster; zero participants |
| Spreadsheet import and mapping | **Real** — CSV, TSV, XLSX with provenance | Formulas refused; cannot determine whether a plausible denominator matches editorial intent; user confirms |
| Fixed-rule claim reader | **Real** — deterministic, auditable | Limited English vocabulary; asks rather than guesses outside it; bound to bundled dataset concepts |
| 100 frozen evaluation cases | **Real but reused** — 100/100 after fixes | All were visible during development; regression evidence, not a held-out test |
| Four-way 20-task comparison | **Real one-pass live run** — raw data retained | Rowproof with Nexus lost to direct Nexus (12/20 vs 15/20); one Rowproof success depended on a local count veto unavailable to standalone prompts |
| Cost and live latency | **Only partially measured** | Tokens reported by provider; actual billing unknown; one frozen price table covered 68/70 sheet calls; timings come from small runs with differing routing |
| Parallel scheduling speedup | **Mock timing only** | Artificial delays show scheduling gain; no live speed or cost claim; single-claim latency did not improve |
| Tipping point | **Exact for one path** | Earliest tie along the chosen interpolation, not a global minimum across arbitrary data changes |
| Demo recording | **Human action required** | The recorded walkthrough must be made by the human builder in their own voice; no synthetic narration or generated footage |

## Tech stack

- **Backend:** Python 3.14, FastAPI, Pydantic 2, DuckDB 2, SQLite, openpyxl, ReportLab, `fractions`
- **Frontend:** React 19, TypeScript 5.9, Vite 8, React Router 7, Pyodide 0.29 for the in-browser verifier
- **Quality:** pytest (551 backend, 115 evaluation including 77 subtests), ruff, oxlint, `tsc --noEmit`, Playwright with Chromium/Firefox/WebKit, axe-core, OpenAPI drift test
- **Artwork:** generated logo/background assets built by C++17 and FFmpeg programs (`npm --prefix apps/web run art`); committed outputs ship with the app
- **Operational:** Docker non-root image, systemd service, single Uvicorn worker, Caddy HTTPS, persistent state volume, daily provider budget

## Project layout

```
.
├── apps/
│   ├── api/rowproof/
│   │   ├── engine/            exact rates, checks, bounds, tipping point, verdicts, wording
│   │   ├── export/            bundle, PDF templates, independent replay.py
│   │   ├── nexus/             prompts, client, validation, telemetry, reason codes
│   │   ├── language.py        deterministic reader + model-proposal guard
│   │   ├── imports.py         CSV/TSV/XLSX preview, provenance and mapping
│   │   ├── rate_question.py   spreadsheet rate-question reader
│   │   ├── study.py           opt-in study storage and grading
│   │   ├── study_reports.py   thresholds, cohort summaries, disclosure
│   │   └── main.py, runs.py   HTTP API, SSE, sessions, serving the client
│   └── web/
│       ├── src/               React workspace, study UI, guide, evaluation pages
│       ├── tests/             Playwright accessibility, walkthrough, import, study specs
│       ├── public/            logo, art, verification runtime, sample workbook
│       └── dist/              production build (generated)
├── data/                      airlines, carriers, admissions, campaign + licences/manifests
├── evaluation/                100 frozen cases, 18-case dispatch test, 24 sheet tasks,
│                              paired study, browser matrix, raw observations
├── docs/                      demo script, method, API, limits, evidence, screenshots
├── scripts/                   data preparation, benchmark, live smoke, bundle checker
├── tests/                     backend unit/integration/provider/e2e tests
├── examples/                  synthetic CSV, TSV and messy XLSX practice files
├── Makefile                   setup, test, e2e, bench, eval, compare, sheets, build
├── Dockerfile                 non-root production image
└── pyproject.toml, uv.lock    locked Python dependencies
```

## Run it locally

**Docker (two commands with Docker running):**

```bash
make build
docker run --rm -p 127.0.0.1:8000:8000 -e COOKIE_SECURE=false -e LIVE_ENABLED=false rowproof
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) and choose **See the airline reversal**. Real structured workflows run with **no API key and no network**.

**Native with [uv](https://docs.astral.sh/uv/), Python 3.14 and Node 22.12+:**

```bash
make setup
npm --prefix apps/web ci
npm --prefix apps/web run build
make dev
```

For hot reload, keep `make dev` on port 8000 and run `npm --prefix apps/web run dev` in a second terminal; Vite proxies `/api` to the same origin. Rebuild artwork with `npm --prefix apps/web run art` if you have a C++17 compiler, pkg-config, libwebp and FFmpeg with libx264.

**Turn on live Nexus (optional):**

```bash
cp .env.example .env
# set FIREWORKS_API_KEY to a Nexus API key (not a Fireworks Platform key)
```

Restart the server after editing `.env`. Key settings: `LIVE_ENABLED`, `DAILY_CALL_LIMIT`, `RUN_TTL_HOURS`, `COOKIE_SECURE`, `DATA_DIR`, `STATE_DIR`, `WEB_DIR`, `PORT`. Never put the key in client code. `make smoke-live` makes up to three real calls only with approved credit and stops on access denial.

**Try the complete path locally:**

1. Choose **See the airline reversal** → inspect **10.89%** → **Equal mix**.
2. **Explore why** → **Exclude Phoenix** → **Continue without Phoenix**, then **Reset**.
3. **All shared mixes** → **10% minimum** → open a bound's weights.
4. **Review correction** → **Review wording** → **Apply and recheck** → **Copy sourced sentence**.
5. **Download PDF** and **Save evidence ZIP**; open **Verify**, wait for ready, go offline, drop the ZIP.
6. Open **[Paste a table](http://127.0.0.1:8000/import)**: choose **Try passenger workbook** for the Excel example, or **Use synthetic example** for the campaign fixture. Change A/New from 2/20 to 4/20 to remove the universal gap, or to 21/20 to see rejection and recovery.

**Deploy:** run one worker per instance behind HTTPS, preserve `Host`, disable proxy buffering for SSE, keep `COOKIE_SECURE=true`, and mount a persistent `STATE_DIR`. The study database lives at `STATE_DIR/study.sqlite3`; a missing volume looks like an empty study. The health check is `/api/v1/healthz`. Local Docker and HTTPS checks are in the [release record](docs/release-evidence.md).

**Study operator quickstart** (no email, name or account required):

```bash
mkdir -p var/study/pilot
STATE_DIR="$PWD/var/study/pilot" COOKIE_SECURE=false LIVE_ENABLED=false \
  uv run uvicorn rowproof.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Give participants `/study`; rehearse at `/study/preview` without creating records; inspect `/study/results` and download JSON. [Full protocol, rotations, thresholds and moderated sheet](docs/study/README.md).

## Tests and measurements

**Last verified locally on 20 December 2026 (engine 1.2.1):** `ruff check .` passed; **551 backend tests passed**; **115 evaluation tests and 77 subtests passed**; client `oxlint` and `tsc --noEmit` passed. The README update changes no application code.

| Command | What it does |
|---|---|
| `make test` | Ruff + all 551 backend tests, offline |
| `uv run pytest -q evaluation` | Evaluation harness tests (115 tests, 77 subtests) |
| `make compare` | Regrade the 20-task four-way run and recompute production examples; no key |
| `make audit-readers` | Regrade earlier paired reader experiments offline |
| `make sheets` | Regrade 96 recorded spreadsheet decisions and keys; no key |
| `make replay-sheets` | Replay archived replies against the current guard and audit subgroup evidence |
| `make eval` | The 100 frozen cases with fixed rules; no key or network |
| `make verify-data` | Validate bundled datasets against source manifests and fingerprints |
| `make e2e` | Real server over HTTP: claim and messy spreadsheet, offline bundle verification |
| `make bench` | 100 warm local loopback investigations |
| `make build` | Production Docker image |
| `make smoke-live` | Up to three live Nexus calls; needs key and approved credit; never a stub pass |
| `npm --prefix apps/web run lint` / `run typecheck` | Client static checks |
| `npm --prefix apps/web run build` | Type-check and production Vite build |
| `npm --prefix apps/web test` | Playwright browser suite against a separate local API with live calls disabled (build first; `npx playwright install chromium`, or set `PW_CHANNEL=chrome`) |
| `PW_CHANNEL=chrome uv run --frozen python evaluation/study_preview/run.py` | Five workflows at three widths on Chromium, Firefox and WebKit |
| `python3 evaluation/study_preview/audit_matrix.py` | Recompute 63 recorded browser matrix checks offline |
| `uv run python scripts/check_demo_bundle.py <zip>` | Network-isolated verifier check + tamper rejection |
| `uv run python evaluation/compare_claims.py` | Export one row per frozen claim decision |

**Key recorded evidence**

- **Production release:** 108/108 manifest files, four ready datasets, live Nexus available, byte-identical client assets, all study records preserved ([release evidence](docs/release-evidence.md)).
- **Backend and browser suites:** 59/59 Chrome checks on production HTTPS in the `93fba7c` release; 27 targeted Firefox and 27 WebKit checks locally; axe scans reported no violations in selected WCAG rules across 17 states at each of three widths. Provider failure tests use labelled stubs and inject their own errors; live checks are recorded separately.
- **Frozen dispatch test:** 18 new synthetic cases; Rowproof with Nexus **18/18**, direct Nexus **15/18**, structured prompt **15/18**, fixed rules **18/18**. Rowproof accepted 0/12 misleading or ambiguous claims vs 3/12 direct and 2/12 structured. Team-authored, not held out from later tuning.
- **Spreadsheet questions:** 24 tasks, 70 actual requests, 31,299 tokens; Rowproof + Nexus **23/24 decisions, 18/18 clear**; direct Nexus 23/24, 18/18; structured 22/24, 17/18; fixed rules 8/24, 2/18. All model arms missed ambiguous S13; the later guard pauses it on replay. One single-pass live run; no speed advantage established.
- **100 frozen cases:** 100/100 after fixing two warning-priority misses; zero false reassurances among 45 misleading claims; 75/75 checked corrections replayed. Reused regression cases, not a blind test.
- **Numeric cross-check:** 66 generated tables in both group orders; 132 matching extrema/interpolation checks, 33 exact ties, 132 bundle replays, 258 checked clauses.
- **Browser reliability:** 63/63 matrix checks passed after an initial Firefox rate-limit failure; all 45 study previews produced 90 graded submissions, 360 rate comparisons and zero participant rows; nine campaign checks rejected 21 events out of 20 at C3 and withdrew the five-point claim after repair.
- **Balanced scripted comparison:** 60 paired sessions on four synthetic tables; both workflows 60/60 fully correct; 12/12 conflict warnings; zero participants and zero provider calls. The programmed calculator was faster in 58/60 pairs.
- **Live Nexus sample:** one production mapping in 989 ms, 565 tokens, served model `deepseek-v4p1-flash-1214-ultrafast`; actual billing not verified.

## Data and sources

| Dataset | Source | Scope and honest use | Licence / notes |
|---|---|---|---|
| **Airline delays at five airports** | Historical textbook teaching table (Moore), re-keyed from public transcriptions; second independent arithmetic cross-check | 10 aggregate rows; America West vs Alaska; no individual flights; one differing transcription uses 4,848 where totals agree only with 4,840 | [LICENSE.md](data/airlines/LICENSE.md) |
| **Southwest and Delta, October 2026** | US Bureau of Transportation Statistics, Reporting Carrier On-Time Performance; 623,037 flights counted two ways | One month, eight airports selected by a rule committed before opening the file; Delta lower at all eight (**12.21% vs 31.46%**); cancels/diverts excluded | [LICENSE.md](data/carriers/LICENSE.md) · [Selection rule](data/carriers/SELECTION.md) |
| **Berkeley admissions, 1973** | R `datasets` | Aggregated only; describes the table, cannot show qualifications or intent | [LICENSE.md](data/admissions/LICENSE.md) |
| **Titanic passengers, 1912** | R `datasets`; crew excluded; 1,316 passengers across six age/class rows; bundled as an Excel workbook | Small cells (6 first-class children) make estimates fragile; source transcription differs from some historical accounts | [Rebuild steps](docs/passengers.md) |
| **Synthetic campaign** | Invented for this project; clearly labeled synthetic | 2 groups × 2 audiences; demonstrates mixed directions and the exact tipping point at 29/32; never evidence of campaign performance | [LICENSE.md](data/campaign/LICENSE.md) · [CSV](data/campaign/data.csv) |

All bundled datasets carry manifests and SHA-256 fingerprints checked by `make verify-data`. Pasted and uploaded tables are explicitly unverified; their sources remain the user's responsibility.

## Read more

- **[Four-minute demo run of show](docs/demo.md)** — timed path, narration outline, recovery if network/model fails
- **[Method](docs/methodology.md)** — exact definitions, rate/precision rules, check semantics
- **[Limits](docs/limitations.md)** — denominators, aggregation, imports, PDFs, browser verifier and study limits
- **[API guide](docs/api.md)** — endpoints, states, rendering rules, events
- **[Evidence brief](docs/evidence-brief.md)** — what Rowproof caught and where it lost
- **[Spreadsheet evaluation](docs/sheet-evaluation.md)** — 24 tasks, ambiguity failure S13, replay and cost caveats
- **[Four-way comparison](docs/four-way.md)** — 20 tasks, direct Nexus win over Rowproof, Q28 local-veto caveat
- **[Reader audit](docs/reader-audit.md)** and **[reader comparison](docs/reader-comparison.md)** — wording and objection experiments
- **[Benchmarks](docs/benchmarks.md)** — loopback timings, live routing, mock scheduling
- **[Editor study protocol](docs/study/README.md)** — balanced rotations, scoring key, thresholds, consent and private export
- **[Release evidence](docs/release-evidence.md)** — deployment history, production checks, browser and clean-checkout evidence
- **[Evaluation index](evaluation/README.md)** — 100 frozen cases and reproduction commands

## AI assistance and disclosure

The project used AI coding assistants for backend implementation, tests, client refactoring, artwork programs, evaluation harnesses and documentation, alongside human editorial decisions, review and deployment. Runtime Nexus usage is an application feature and is measured separately from development-assistant use: **live Nexus calls reported in this README are app requests, not coding-agent usage.**

A human builder must record the submission walkthrough in their own voice and verify the track, model category, Nexus account ID, usage note and private usage/savings screenshots before submission. Those private proofs are intentionally not stored in this repository. No synthetic narration or generated footage is used in the demo; all quoted timings are labelled as automated, local or live. Final eligibility and submission remain human actions.
