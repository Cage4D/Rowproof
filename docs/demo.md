# Which headline would you publish?

[Live site](https://userowproof.xyz/) · [Airline result](screenshots/1440-observed.png) · [Weights](screenshots/weights.png) · [Checked sentence](screenshots/checked.png) · [Spreadsheet](passengers.md) · [Evaluation](evaluation.md)

[Public browser timings](release-evidence.md#automated-browser-timings) · [Opening screen](screenshots/landing.png)

## Set up the take

- Record with a human speaker in the [event recorder](https://ultra-fast-buildathon.fireworks.ai/dashboard/submit). Aim for four minutes. The [submission guide](https://ultra-fast-buildathon.fireworks.ai/what-to-submit) sets a five-minute limit. No synthetic narration or generated footage.
- Use a new browser session, 1440 × 900 or larger, notifications off, microphone tested. Show the browser content and a clean terminal. Keep credentials, private proof, bookmarks and personal files off screen.
- Start on the [homepage](https://userowproof.xyz/). In separate tabs, open [another airline example](https://userowproof.xyz/), [Verify](https://userowproof.xyz/verify), [the synthetic returns log](https://userowproof.xyz/import?example=returns) and [the four-way comparison](https://userowproof.xyz/evaluation). Choose **See the airline reversal** in the second tab. Keep it on the original result. Let Verify reach **Ready for offline use**. Keep the recorder online. The verification helper below isolates only its own process.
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
| 2:10–2:31 | In the synthetic returns tab choose **Preview table**, then **Try fixed rules**. Point to the first formula. | “Which courier has more returns? Per parcel sent, Pine is higher. Twenty out of two hundred, against sixteen out of two hundred.” |
| 2:31–2:49 | Choose **Only delivered parcels**. Show the wording about packages that reached the customer. Open **Preview what Nexus can see**. Choose **Ask Nexus if needed** once. | “My editor wants to count only parcels that reached the customer. The rules couldn't match that wording. Here are the headings, cell types and question I’m sharing. The counts stay on our server.” |
| 2:49–3:03 | Show the actual served model, verify that the total is parcels delivered and point to the two formulas. Confirm and investigate. | “The numerator stayed the same. Cedar now has the higher rate, sixteen percent against eleven point one one. Nexus proposed the columns. I checked the population, and Rowproof calculated the numbers.” |
| 3:03–3:22 | Open [the results](https://userowproof.xyz/evaluation). Point to the four columns and the paired cases. | “Six files. Each gets two questions with opposite leaders. Nexus helped complete all six pairs. Our original rules completed none. Direct Nexus tied us on the same checker. We needed two fewer calls.” |
| 3:22–3:35 | Choose **S13**. Point to visitors and checkout starts. | “All three models guessed that conversion meant orders per visitor. It could mean orders per checkout started. We now ask the editor. That fix passed on replay. The live score stays at twenty-three out of twenty-four.” |
| 3:35–3:49 | Return to the sourced airline revision. Give your true development example. | Name your coding agent, actual track and model category. Describe your favorite Nexus feature and one development decision it changed. Distinguish the observed routing result from your own account usage. |
| 3:49–4:00 | Return to the airline revision. | “Here’s what I’d publish. America West had a lower delay rate overall in this sample. Alaska had the lower rate at each of the five airports.” |

## Questions after the demo

**What did the checks catch?** Show [case 03](evidence-brief.md). “Thirty percent versus twenty percent means ten percentage points, or fifty percent higher. Both prompts approved ‘ten percent higher.’ Rowproof caught the error with or without Nexus. All four workflows accepted every supported claim in this 18-case test.”

**Did editors do better?** Open the [study results](https://userowproof.xyz/study/results) and select build `da04ba9621e20e5a` before quoting the 20 December results. “Rowproof had four answers with every category right versus two with usual tools. The usual tools led on publication decisions, five to four. Only one answer met the full sourcing and accuracy standard, so we cannot claim time savings.” Keep the build and sample size visible.

For a short [browser reliability example](../evaluation/study_preview/README.md), show the synthetic campaign at the C3 error and after repair. “In all nine automated browser configurations, Rowproof flagged 21 events out of 20. When we changed it to four, one category switched leaders. Rowproof withdrew the five-point claim.”

## Verification and recovery

Use the actual downloaded filename. The helper requires macOS sandbox-exec or Linux with unprivileged network namespaces. It checks the verifier against the checkout before execution.

```bash
uv run python scripts/check_demo_bundle.py path/to/airlines.zip
```

- The [recorded parcel comparison](screenshots/production-rates.png) shows the source counts, two formulas and served model in one frame. Use the [recorded response and checked wording](checks/production-rates.json) for a network outage and label the capture as a previous run.
- The [recorded Phoenix check](screenshots/phoenix-followup.png) and [dispatch mapping](screenshots/dispatch-columns.png) used two live calls. A fresh recording uses credits. If the exclusion is absent, leave the clarification visible and show the saved trace as a past result. A no-call alternative on the original result is **All shared mixes** with **10% minimum**. Under this assumption America West’s delay rate is at least 4.66 points higher.
- If the network fails, use the [local setup](../README.md#run-it) prepared before recording. Identify local operation. If inference fails, keep the visible reason and continue with fixed rules. Never replay a saved response as live.
- If network isolation is unavailable, show the [saved offline check](checks/airlines-verification.txt) as recorded evidence. If a fresh ZIP unexpectedly fails, stop and investigate. Do not replace it with a passing file.
- If the connection is slow, preview the returns log ahead of time and disclose that. If the served model is absent or the columns differ, say so. Use **Use exact headings** and **Try fixed rules** to finish, and describe it as a local check. Cut the terminal replay first if behind schedule. Keep the actual input, sourced sentence, attribution and failure.
- Play back the full recording with sound. Confirm the text, desktop and terminal are readable, the development example is true, no private data appears and the selected take fits the limit.

## Automated rehearsals

Use `PW_CHANNEL=chrome EVIDENCE_DIR="$PWD/var/rehearsal" npm --prefix apps/web test -- walkthrough.spec.ts` after building. [Current desktop and phone runs](checks/93fba7c-walkthroughs.json) record cumulative browser automation times from the direct editor. The script also tests an invented campaign, a tie and an edited cell. [Publication checks](../apps/web/tests/publication.spec.ts) cover the homepage, weight animation and passenger upload. These tests establish that the interactions work. A human must still rehearse the spoken timing and record the take.
