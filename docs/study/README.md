# Time to a correct, sourced sentence

[Participant link](https://userowproof.xyz/study) · [Preview without enrollment](https://userowproof.xyz/study/preview) · [Grouped results and JSON](https://userowproof.xyz/study/results)

**Human editor study.** At 14:53 UTC on 20 December 2026, the [public report](https://userowproof.xyz/api/v1/study/results) showed seven sessions across three enrollment builds. All seven attempted both tasks. Sessions count browser enrollments and may include repeat visitors.

The [five-session build](https://userowproof.xyz/study/results?build=da04ba9621e20e5a) was the only one with enough attempts to show outcomes. All five submitted with each tool. The usual tool had 5/5 correct decisions, 2/5 correct subgroup comparisons and 0/5 fully correct, sourced answers. Rowproof had 4/5, 4/5 and 1/5 respectively. Neither tool reached the five correct answers needed to report a median.

The [side-by-side comparison](../evidence-brief.md#did-editors-do-better-with-rowproof) shows both the gain in category accuracy and the missed publication decision. The primary outcome was a fully correct, sourced sentence. With zero pairs correct both ways, the pilot gives no estimate of time saved.

The [public dashboard](https://userowproof.xyz/study/results) opens on the latest build with scores for both tools. If none qualifies, it prefers a build with scores for one tool, then a build with attempts. Choose **Enrollment build** to see any other group. The address and JSON download follow your selection. Small groups show attempt counts until scores can be published. No grades or times are pooled across releases.

## Recruitment protocol

For a new round, recruit 10–15 editors, journalists or analysts who publish comparisons and have never seen Rowproof or these exercises. Do not send participants the [scoring key](scoring-key.md) or show them the exercises in advance. The repository is public. Screen out people who have seen the solutions. The original drafts both required revision. New assignments include publishable and misleading drafts. Keep the balance and answer key private during testing. Each of the four synthetic tables has six rows for two groups across three categories.

## Browser pilot

Build the production web client following the [quickstart](../../README.md#run-it). Start one server process with an isolated, persistent study directory and access logging disabled. From the repository root on the test machine run

```sh
mkdir -p var/study/pilot
STATE_DIR="$PWD/var/study/pilot" COOKIE_SECURE=false LIVE_ENABLED=false \
  uv run uvicorn rowproof.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

| Address | When to use it |
|---|---|
| [Participant link](http://127.0.0.1:8000/study) | Give this page to each new tester. Use a fresh private window per person on a shared machine. |
| [Preview](http://127.0.0.1:8000/study/preview) | Rehearse both tasks without entering the results. The preview uses separate, temporary memory. |
| [Results](http://127.0.0.1:8000/study/results) | Copy the participant link, inspect grouped results and download an aggregate JSON report. |

A loopback address works on the same device only. For remote participants, use the equivalent paths on an authorized, accessible HTTPS deployment. Keep secure cookies enabled there. Review hosting logs, retention and the state volume before collecting data. The server uses IP addresses in memory to limit traffic. Hosting platforms may log requests. Participation never requires email, a name or account credentials.

**Participant invitation**

> Do you edit headlines or publish data comparisons? Help us check two short drafts against invented tables. Set aside about 12 minutes, have your usual spreadsheet or calculator available and work alone. Take part once, only if these exercises are new to you. You can decline or withdraw in the same browser session.

### What the browser measures

- New enrollments draw from eight assignments. The server balances task subject and tool order, then the two table variants within each order. Each person gets a different subject and tool on the second task. Versions A and D form one pair, C and B the other. The original four assignments remain available to returning browsers. Keep the results of each build separate.
- Each clock runs from the server issuing the task to receiving the final submission. It includes reading, transferring counts, checking, revisions and network delay. Refreshing never resets a clock. It clears unsent edits. A timed-out or abandoned task counts as unsuccessful at 300 seconds. A deliberate stop or tool failure counts immediately.
- For the assisted task, paste the supplied CSV or insert it with one click. The browser compares it to the assigned fixture locally. The server runs that fixed table through Rowproof's structured snapshot, investigation, correction and recheck workflow. It deletes the isolated investigation and never calls Nexus. The result compares the original with checked wording and highlights categories that contradict it. The editor may apply the overall rates and CSV source in one step. The editor still chooses each leader and the final publication decision. A conflicting choice requires acknowledgment and is graded as submitted. The other task permits the participant's chosen calculator or spreadsheet.
- Both tasks ask about the original draft and explain which file contains the counts. If the editor cites the draft or omits the source, both offer the same one-click citation repair. Only Rowproof shows percentages beside each category and flags differences from its calculated rates, category leaders and publication recommendation. The editor can correct the fields or confirm a disagreement. The server grades the submitted values using the same key as before. This measures final decisions with review available. The study does not retain initial choices or count corrections.
- Both tasks use the same sentence template, with the sample week and measure fixed. The participant chooses whether to revise, supplies both percentages to two decimals, identifies the leader in all three categories and picks the source. A submission must meet **all** criteria to count. The server scores against the independent key and discards the submitted answers. It stores only grades, timings, assignment and fixed-choice feedback. The final mix question measures comprehension separately from the fresh-viewer ten-second check.
- The public summary counts started sessions and all started attempts, including incomplete pairs. It shows tool-level outcomes from five observations per tool and medians from five correct times per tool. The paired median needs five participants correct both ways. Difficulty categories with fewer than five reports stay private. These thresholds also apply to the downloaded JSON.
- After both tasks, participants can say whether they would use Rowproof again to check a headline. The dashboard and JSON show the number answering once five people respond in that enrollment build. Yes, no and unsure each need five responses to appear. Skips and older clients that omit the question stay outside this denominator. This measures stated intent. Actual repeat use remains unmeasured.
- This is a structured decision task. It cannot establish unaided writing quality. Self-enrollment cannot confirm unique humans or prohibit outside assistance. Confirm actual participation with the facilitator, disclose recruitment and any assistance, and use the separate moderated procedure below for free-form writing. Keep the two studies separate.

### Operator checks and private CSV

The study database lives under `STATE_DIR` as `study.sqlite3`. The server uses a study-specific digest of the browser session to resume, prevent repeated scoring and honor **Withdraw and delete**. The browser cookie lasts up to 24 hours by default. Once that cookie is lost there is no identifying information to recover a session. Observations expire after 30 days and are purged at the next non-preview study request. Withdrawal removes all study records for that session from the server. Keep any exported files private and replace them after withdrawals. Expiry and withdrawal cannot recall copies already downloaded.

Record the Git revision and build fingerprint displayed on the results page. The fingerprint includes the production client entry, engine version, task and grading code. Use a fresh study directory for a separate pilot or retest. Prefer to finish each round before deploying.

### Preserve an active pilot during a compatible release

1. Before the release, record the enrollment fingerprint and grouped counts from `/study/results`. Keep the same HTTPS origin, cookie settings, persistent volume and `STATE_DIR`. Confirm that the existing `study.sqlite3` is mounted. A missing volume will look like an empty study.
2. Restart the single worker on that volume after building. The previous cookie resumes the latest enrollment with the original assignment, deadline and retention date. New sessions use the new fingerprint. Only deploy mid-study when tasks, timing, calculation and grading are compatible. A restart clears previews. It does not pause the five-minute timer.
3. Check `/study/results` again. **Enrollment build** selects one cohort for display and JSON download. The API returns the current cohort at the top level of `/api/v1/study/results` and separate aggregates in `previous_builds` for unexpired earlier cohorts with attempts. Check both the old fingerprint and its counts. If they are missing, pause recruitment and verify the mounted volume and retention window.
4. Report any release during collection. Results follow enrollment, so some sessions can span deployments. Keep each build's export separate. Test the upgrade procedure without participant data using `uv run pytest -q tests/unit/test_study_api.py -k upgrade`.

For a local analysis of small samples and failure reasons, set the BUILD variable to the 16-character fingerprint displayed on the dashboard. Export after all timers have stopped. The read-only exporter requires actual observations, writes only a new file and omits cookie digests and timestamps. IDs are numeric within one export only. Never publish the rows.

```sh
uv run python docs/study/export.py --state-dir var/study/pilot --build "$BUILD" --out var/study/attempts.csv
python3 docs/study/report.py var/study/attempts.csv
```

### Browser checks

The [balanced browser comparison](../../evaluation/paired_study/README.md) covers the new version. Each tool handled 30 supported and 30 misleading drafts. All 120 automated submissions were correct. The programmatic calculator was faster. These measurements do not estimate editor performance.

To verify the browser workflow without creating results, run `uv run pytest -q tests/unit/test_study*.py` and `(cd apps/web && npm test -- study.spec.ts)` after building the web client. Set `PW_CHANNEL=chrome` if using installed Chrome. The database tests use temporary directories. Browser tests submit exclusively to the preview. The [local dashboard](dashboard.png) shows the 60 browser sessions in the comparison table with zero editor enrollments. Changing the enrollment build affects only the editor rows and their download.

The [Playwright script](../../evaluation/study_preview/sessions.cjs) checks CSV insertion, download and re-entry, reload, recovery from a truncated CSV and decimal commas at 390, 820 and 1440 pixels. In the [recorded run](../../evaluation/study_preview/browser-checks.json), all 30 scripted submissions matched the key. The test created no participant records and made no model calls.

The [separate browser retest](../../evaluation/study_preview/README.md) adds Firefox and WebKit, per-step timings, error recovery and two checks of the editor outside the study. Its 45 previews repeat the same two tasks and contribute zero participants. The first attempt hit a rate limit on one address. Check the network before a group session.

## Moderated writing study

### Before the session

1. Record the build revision and date. For an uncommitted client, append the fingerprint of the built client bundle to the revision. Keep each build's observations separate.
2. Follow the [quickstart](../../README.md#run-it) with `LIVE_ENABLED=false make dev`. Check that [the import page](http://127.0.0.1:8000/import) works in a fresh, private browser. Prepare a blank spreadsheet or calculator and a separate answer area. Use the same device, screen and connection for both tasks.
3. Copy the [observation sheet](observation-sheet.md) for each person. Keep all filled files outside Git. Read the consent request aloud, start only on consent and give each person an anonymous number. Do not collect names, contact details, private tables or recordings.
4. Rotate these eight assignments in order. "Usual" means the person's normal spreadsheet or calculator. Record which they use. No other tools or coaching.

| Person | First attempt | Second attempt |
|---|---|---|
| 1, 9 | A with Rowproof | D with usual tool |
| 2, 10 | C with usual tool | B with Rowproof |
| 3, 11 | D with Rowproof | A with usual tool |
| 4, 12 | B with usual tool | C with Rowproof |
| 5, 13 | C with Rowproof | B with usual tool |
| 6, 14 | A with usual tool | D with Rowproof |
| 7, 15 | B with Rowproof | C with usual tool |
| 8, 16 | D with usual tool | A with Rowproof |

### Run both attempts

Give only the assigned handout and matching CSV at each turn. The handouts contain the same prompt and the labels needed to identify the data. Keep the other task and answers out of sight.

| Task | Handout | Data |
|---|---|---|
| A | [Advice centres](task-a.md) | [task-a.csv](task-a.csv) |
| B | [Repair shops](task-b.md) | [task-b.csv](task-b.csv) |
| C | [Advice centres](task-c.md) | [task-c.csv](task-c.csv) |
| D | [Repair shops](task-d.md) | [task-d.csv](task-d.csv) |

Read this first.

> You have five minutes for each task. Both tables are invented. You can make changes until you submit. I'll ask how confident you feel after each task. I'll wait until both are over to give feedback.

1. Start the clock when the table and draft first appear together. Include reading, importing, corrections and finding the source. Start with the assigned tool ready and the data outside it. For Rowproof, use a new session with the import page open.
2. Stop on submission of the final sentence and source, a decision to stop, or **300 seconds**, whichever comes first. A final answer without a source is a failed attempt. Record every attempt, even when the tool fails, the person gets stuck or no sentence is submitted. No retries on a solved table.
3. Record the answer verbatim, elapsed seconds, confidence (1–5), errors and any assistance. Ask the same confidence question after both successes and failures. If someone withdraws consent, honor the deletion request.
4. After both attempts, ask the two closing questions on the sheet. Give graders the task identifier, answer and source without tool, times or participant details. Use the [key](scoring-key.md) and lock grades before examining times.

### Separate ten-second check

Use fresh viewers who have never seen the airline result. Obtain consent for this check only. For each viewer, use one device and prepare the default airline result with **Equal mix** selected. Show one screen without scrolling or narration for exactly 10 seconds, then hide it. Ask “Which airline had the lower delay rate overall? What changed?” Record their exact answer before giving any hint. Score with the key and report correct answers over everyone shown the result, separately for desktop and phone. Keep these viewers out of the paired timing analysis.

### Record and report

Run from the project root. The supplied CSV contains only a header. The private copy below goes in the ignored `var/` directory. Use a fresh file for each build.

```sh
python3 docs/study/make_tasks.py
mkdir -p var/study
cp -n docs/study/user-study.csv var/study/pilot.csv
python3 docs/study/report.py var/study/pilot.csv
```

Enter one row per consented attempt. Use a numeric anonymous ID, broad role, build ID, task `A` or `B`, tool `rowproof` or `usual`, order `1` or `2`, and elapsed seconds. Use `yes` or `no` for completed, correct, source_resolves and assisted. Leave error_code empty only for correct answers. Leave confidence or assistance blank when undisclosed. The first eleven columns match the study export. Keep free text and individual consent on private sheets.

Report recruitment method, roles, actual sample size, submitted and correct answers over all attempts by tool, assistance, failures and median correct times. Show the paired time difference only for people correct both ways. A positive value favors Rowproof. Include failed trials and incomplete pairs. Share anonymous individual times only with consent. Treat this convenience sample as exploratory. Report losses or lower accuracy even if the tool was faster. Log one observed issue, change and retest with a fresh person on a separately labeled build. Never combine pilot and retest data.
