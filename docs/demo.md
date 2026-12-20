# Which headline would you publish?

[Live site](https://userowproof.xyz/) · [Airline result](screenshots/1440-observed.png) · [Weights](screenshots/weights.png) · [Checked sentence](screenshots/checked.png) · [Spreadsheet](passengers.md) · [Evaluation](evaluation.md)

[Public browser timings](release-evidence.md#automated-browser-timings) · [Opening screen](screenshots/landing.png)

## Set up the take

- Record with a human speaker in the [event recorder](https://ultra-fast-buildathon.fireworks.ai/dashboard/submit). Aim for four minutes. The [submission guide](https://ultra-fast-buildathon.fireworks.ai/what-to-submit) sets a five-minute limit. No synthetic narration or generated footage.
- Use a new browser session, 1440 × 900 or larger, notifications off, microphone tested. Show the browser content and a clean terminal. Keep credentials, private proof, bookmarks and personal files off screen.
- Start on the [homepage](https://userowproof.xyz/). In separate tabs, open [another airline example](https://userowproof.xyz/), [Verify](https://userowproof.xyz/verify), [the synthetic dispatch log](https://userowproof.xyz/import?example=dispatch) and [the four-way comparison](https://userowproof.xyz/evaluation). Choose **See the airline reversal** in the second tab. Keep it on the original result. Let Verify reach **Ready for offline use**. Keep the recorder online. The verification helper below isolates only its own process.
- Use a fresh downloads folder. In a terminal at the matching repository version, run `make setup` beforehand. Prepare the verification command below. Avoid displaying your shell history.
- Use the factual description of your own development work in the last minute. Verify the coding agent, model category and example against your account before recording. The runtime trace cannot establish who used which coding tool.

## Four-minute run of show

| Clock | Screen and action | Human narration |
|---|---|---|
| 0:00–0:12 | Click **See the airline reversal**. Leave the headline visible. | “You’re about to publish that America West had the lower delay rate. The numbers check out. Would you run that headline?” |
| 0:12–0:28 | Point to the rates and the qualification. Open **10.89%**. | “America West had 787 delays in 7,225 flights. That’s 10.89%, against Alaska’s 13.27%. Yet Alaska had the lower rate at every single airport. A passenger choosing where to fly needs that second fact.” |
| 0:28–0:47 | Close the inspector and choose **Equal mix**. Trace Phoenix and the gap crossing zero. | “Nearly 73% of America West flights were in Phoenix, against just over 6% for Alaska. Give each airport a fifth of each airline’s flights. The gap flips from minus 2.38 points to plus 6.58.” |
| 0:47–1:15 | In the second airline tab check **Ask Nexus to interpret this follow-up**. Paste “What if we benched Phoenix and kept all the other flights together?” Click **Test objection**. Open **Compare interpretations**. Confirm only the Phoenix exclusion. | “Let’s change the question in plain English. Here are the readings side by side. The rules offered nothing on this wording. Nexus understood ‘benched’ as ‘leave out’. I can check the proposed population before it runs. Now America West has 18.88% delayed against 13.81% for Alaska.” Use only what the live panel actually shows. |
| 1:15–1:44 | Back on the original tab choose **Review correction** → **Review wording** → **Apply and recheck**. Copy the sourced sentence. **Download PDF** and **Save evidence ZIP**. | “I’m keeping the original population. The revision keeps the true overall result and adds the airport exception. Both clauses link to counts. My editor gets the wording, the calculations and the rows.” |
| 1:44–2:10 | **Choose ZIP** in Verify. Match the codes in the PDF. In the prepared terminal run the offline command. Point to the mismatch. | “This tab checks the file on my device. Here’s the same test with networking blocked. The original passes. Change one count in a copy and the evidence fails. I’d hold that copy and check the source.” |
| 2:10–2:31 | In the dispatch log tab choose **Preview table**. Show the blank choices. Open **Ask Nexus about unfamiliar headings**, preview the four headings, then **Send headings and suggest columns** once. | “A new sheet says ‘Past promised window’ and ‘Parcels handed over’. What goes on top of the fraction? Watch what leaves my sheet. Nexus gets the headings and cell types. The counts stay here on the Rowproof server.” |
| 2:31–2:49 | Read the returned model name and changes. Confirm the columns only if correct. Choose **Confirm and use table** and **Investigate**. | “I’ll check the mapping before I use it. That’s 11 late parcels out of 120 for Swift, 21 out of 120 for River. Swift looks better overall. River does better in both zones. The same check caught a second reversal.” |
| 2:49–3:03 | **Edit table**. Change Swift, Coastal from 5 late deliveries to 3, keep 20 parcels. Preview, confirm and investigate. | “Correct two deliveries. Swift is now at 7.50% overall and wins Coastal. We can no longer say River was ahead in both zones.” |
| 3:03–3:22 | On the comparison page select **First test**. Point to Q08 and both withheld answers, then the task totals. | “The spreadsheet had approvals and withdrawals. Both general prompts picked approvals. Our Nexus reader left the event blank. On three clear sheets it matched all three, versus one for rules. In twenty tasks, direct prompting led fifteen to twelve, allowing one selection.” |
| 3:22–3:35 | Choose **After changes** and select Q28. Point to the caveat and the first-response totals. | “On ten different tasks we tied at eight, after four confirmations. Here even our model guessed. A local count check caught it. Without that check we’d score seven.” |
| 3:35–3:49 | Return to the sourced airline revision. Give your true development example. | Name your coding agent, actual track and model category. Describe your favorite Nexus feature and one development decision it changed. Distinguish the observed routing result from your own account usage. |
| 3:49–4:00 | Return to the airline revision. | “Here’s what I’d publish. America West had a lower delay rate overall in this sample. Alaska had the lower rate at each of the five airports.” |

If verified participants have finished, use the [study report](https://userowproof.xyz/study/results) to give the sample size, correct submissions over attempts for both conditions and median time among correct answers. Keep suppressed values private. Shorten the offline terminal sequence to make room. Otherwise leave human outcomes unclaimed.

## Verification and recovery

Use the actual downloaded filename. The helper requires macOS sandbox-exec or Linux with unprivileged network namespaces. It checks the verifier against the checkout before execution.

```bash
uv run python scripts/check_demo_bundle.py path/to/airlines.zip
```

- The [recorded Phoenix check](screenshots/phoenix-followup.png) and [dispatch mapping](screenshots/dispatch-columns.png) used two live calls. A fresh recording uses credits. If the exclusion is absent, leave the clarification visible and show the saved trace as a past result. A no-call alternative on the original result is **All shared mixes** with **10% minimum**. Under this assumption America West’s delay rate is at least 4.66 points higher.
- If the network fails, use the [local setup](../README.md#run-it) prepared before recording. Identify local operation. If inference fails, keep the visible reason and continue with fixed rules. Never replay a saved response as live.
- If network isolation is unavailable, show the [saved offline check](checks/airlines-verification.txt) as recorded evidence. If a fresh ZIP unexpectedly fails, stop and investigate. Do not replace it with a passing file.
- If the connection is slow, preview the dispatch log ahead of time and disclose that. If the model leaves a field blank, say which one and choose it manually. Cut the terminal replay first if behind schedule. Keep the actual input, sourced sentence, attribution and failure.
- Play back the full recording with sound. Confirm the text, desktop and terminal are readable, the development example is true, no private data appears and the selected take fits the limit.

## Automated rehearsals

Use `PW_CHANNEL=chrome EVIDENCE_DIR="$PWD/var/rehearsal" npm --prefix apps/web test -- walkthrough.spec.ts` after building. [Desktop](checks/1440-timing.json) and [phone](checks/390-timing.json) record cumulative browser automation times from the direct editor. The script also tests an invented campaign, a tie and an edited cell. [Publication checks](../apps/web/tests/publication.spec.ts) cover the homepage, weight animation and passenger upload. These tests establish that the interactions work. A human must still rehearse the spoken timing and record the take.
