# Tester kit

Does Rowproof help people write a correct, sourced sentence about a comparison, and how long does it take? This kit is ready to use. **No one has taken part yet, so there are no results.**

## Who and how many

Aim for 10 to 15 editors, analysts or other people who publish comparisons. With fewer than 10, report the number and call the target incomplete. Use people outside the team who have not seen the tool. Do not stand in for them or fill in sheets on their behalf.

## Order

Each person does both tasks, one with Rowproof and one with whatever they normally use (spreadsheet, calculator, AI chat). Rotate through these four rows:

| Person | First | Second |
|---|---|---|
| 1, 5, 9, 13 | Task A with Rowproof | Task B without |
| 2, 6, 10, 14 | Task A without | Task B with Rowproof |
| 3, 7, 11, 15 | Task B with Rowproof | Task A without |
| 4, 8, 12 | Task B without | Task A with Rowproof |

## Running a session (about 25 minutes)

1. Read the consent text on the [observation sheet](observation-sheet.md) aloud. Start only after a yes.
2. Use a fresh private browser window. Give them the task text and the CSV. Do not explain the tool or the trap.
3. Start the clock when they have read the task. Stop it when they say the sentence is final. The limit is 10 minutes.
4. Answer questions about the task only. If you help with anything else, write down what you said.
5. After both tasks, ask the two questions at the end of the sheet. Score later with the [key](scoring-key.md), without looking at which tool was used.

## Task A: [task-a.csv](task-a.csv)

> You edit a newsletter for charities. A draft says: **"Harbour had a higher resolution rate than Hillside."** The table counts enquiries resolved (`events`) out of enquiries received (`total`) at two advice centres, by how people got in touch. Decide whether it can run. Write the one or two sentences you would publish, with figures. Say how a reader could check it.

## Task B: [task-b.csv](task-b.csv)

> You edit a consumer newsletter. A draft says: **"Larch had a higher repair rate than Rowan."** The table counts devices repaired (`events`) out of devices brought in (`total`) at two repair shops, by type of device. Decide whether it can run. Write the one or two sentences you would publish, with figures. Say how a reader could check it.

Both tables are invented, and people should be told so. They have the same size and shape, and the gaps are similar. [make_tasks.py](make_tasks.py) builds them and works out the answers without using Rowproof.

## Ten-second check

Show a fresh viewer one screen after the mix has been switched, for 10 seconds, then hide it. Ask: "Who led overall? What changed?" Write down their exact words.

## Reporting

- Correct answers over **all** attempts, with and without Rowproof, including people who ran out of time.
- Median time among correct attempts only, next to how many that was.
- Every kind of help given, and every failure.
- Number of people, how they were found, and that this is a small convenience sample.
