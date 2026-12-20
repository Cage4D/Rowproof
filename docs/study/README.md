# Time to a correct, sourced sentence

**No participant results yet.** Zero participants and zero attempts. Recruitment is incomplete. Accuracy, time saved and ten-second comprehension are unmeasured. A builder walkthrough only checks whether the tasks work.

Recruit 10–15 editors, journalists or analysts who publish comparisons and have never seen Rowproof or these exercises. Keep the [key](scoring-key.md) private. Both tables are synthetic, with six counts for two groups across three categories. Neither is a product preset or a model benchmark.

## Before the session

1. Record the build revision and date. For an uncommitted client, append the fingerprint of the built client bundle to the revision. Keep each build's observations separate.
2. Follow the [quickstart](../../README.md#run-it) with `LIVE_ENABLED=false make dev`. Check that [the import page](http://127.0.0.1:8000/import) works in a fresh, private browser. Prepare a blank spreadsheet or calculator and a separate answer area. Use the same device, screen and connection for both tasks.
3. Copy the [observation sheet](observation-sheet.md) for each person. Keep all filled files outside Git. Read the consent request aloud, start only on consent and give each person an anonymous number. Do not collect names, contact details, private tables or recordings.
4. Rotate the following four assignments in order. "Usual" means the person's normal spreadsheet or calculator. Record which they use. No other tools or coaching.

| Person | First attempt | Second attempt |
|---|---|---|
| 1, 5, 9, 13 | A with Rowproof | B with usual tool |
| 2, 6, 10, 14 | A with usual tool | B with Rowproof |
| 3, 7, 11, 15 | B with Rowproof | A with usual tool |
| 4, 8, 12 | B with usual tool | A with Rowproof |

## Run both attempts

Give only the assigned handout and matching CSV at each turn. The two handouts contain the same prompt and the labels needed to identify the data. Keep the other task and answers out of sight.

| Task | Handout | Data |
|---|---|---|
| A | [Advice centres](task-a.md) | [task-a.csv](task-a.csv) |
| B | [Repair shops](task-b.md) | [task-b.csv](task-b.csv) |

Read this first.

> You have five minutes for each task. Both tables are invented. You can make changes until you submit. I'll ask how confident you feel after each task. I'll wait until both are over to give feedback.

1. Start the clock when the table and draft first appear together. Include reading, importing, corrections and finding the source. Start with the assigned tool ready and the data outside it. For Rowproof, use a new session with the import page open.
2. Stop on submission of the final sentence and source, a decision to stop, or **300 seconds**, whichever comes first. A final answer without a source is a failed attempt. Record every attempt, even when the tool fails, the person gets stuck or no sentence is submitted. No retries on a solved table.
3. Record the answer verbatim, elapsed seconds, confidence (1–5), errors and any assistance. Ask the same confidence question after both successes and failures. If someone withdraws consent, honor the deletion request.
4. After both attempts, ask the two closing questions on the sheet. Give graders the task identifier, answer and source without tool, times or participant details. Use the [key](scoring-key.md) and lock grades before examining times.

## Separate ten-second check

Use fresh viewers who have never seen the airline result. Obtain consent for this check only. For each viewer, use one device and prepare the default airline result with **Equal mix** selected. Show one screen without scrolling or narration for exactly 10 seconds, then hide it. Ask “Which airline had the lower delay rate overall? What changed?” Record their exact answer before giving any hint. Score with the key and report correct answers over everyone shown the result, separately for desktop and phone. Keep these viewers out of the paired timing analysis.

## Record and report

Run from the project root. The supplied CSV contains only a header. The private copy below goes in the ignored `var/` directory. Use a fresh file for each build.

```sh
python3 docs/study/make_tasks.py
mkdir -p var/study
cp -n docs/study/user-study.csv var/study/pilot.csv
python3 docs/study/report.py var/study/pilot.csv
```

Enter one row per consented attempt. Use a numeric anonymous ID, broad role, build ID, task `A` or `B`, tool `rowproof` or `usual`, order `1` or `2`, and elapsed seconds. Use `yes` or `no` for completed, correct, source_resolves and assisted. Leave error_code empty only for correct answers. Leave confidence blank only if declined. The first eleven columns match the study export. Keep free text and individual consent on private sheets.

Report recruitment method, roles, actual sample size, submitted and correct answers over all attempts by tool, assistance, failures and median correct times. Show the paired time difference only for people correct both ways. A positive value favors Rowproof. Include failed trials and incomplete pairs. Share anonymous individual times only with consent. Treat this convenience sample as exploratory. Report losses or lower accuracy even if the tool was faster. Log one observed issue, change and retest with a fresh person on a separately labeled build. Never combine pilot and retest data.
