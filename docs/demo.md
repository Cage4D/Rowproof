# Which headline would you publish?

[Live site](https://userowproof.xyz/) · [Airline result](screenshots/1440-observed.png) · [Weights](screenshots/weights.png) · [Checked sentence](screenshots/checked.png) · [Spreadsheet](passengers.md) · [Evaluation](evaluation.md)

[Public browser timings](release-evidence.md#automated-browser-timings) · [Opening screen](screenshots/landing.png)

## Set up the take

- Record with a human speaker in the [event recorder](https://ultra-fast-buildathon.fireworks.ai/dashboard/submit). Aim for four minutes. The [submission guide](https://ultra-fast-buildathon.fireworks.ai/what-to-submit) sets a five-minute limit. No synthetic narration or generated footage.
- Use a new browser session, 1440 × 900 or larger, notifications off, microphone tested. Show the browser content and a clean terminal. Keep credentials, private proof, bookmarks and personal files off screen.
- Start on the [homepage](https://userowproof.xyz/). Open [the import page](https://userowproof.xyz/import), [the routing trace](checks/nexus-live-sequence.json) and [the comparison](evaluation.md) in separate tabs. Download [passengers.xlsx](../apps/web/public/examples/passengers.xlsx) first. Keep the unmodified workbook handy.
- Use a fresh downloads folder. In a terminal at the matching repository version, run `make setup` beforehand. Prepare the verification command below. Avoid displaying your shell history.
- Use the factual description of your own development work in the last minute. Verify the coding agent, model category and example against your account before recording. The runtime trace cannot establish who used which coding tool.

## Four-minute run of show

| Clock | Screen and action | Human narration |
|---|---|---|
| 0:00–0:10 | On the homepage click **See the airline reversal**. | “A headline can be true and still be misleading. You’re editing a story on flight delays. You have the totals. Would you run this?” |
| 0:10–0:26 | Point to both rates and the green qualification. Pause on the contradiction. | “America West had a lower delay rate overall, 10.89% against 13.27%. Alaska had a lower rate at every one of the five airports. Both statements are true. Which would you publish?” |
| 0:26–0:43 | Select **10.89%**, show the five source rows and close the inspector. | “There were 787 delays in 7,225 flights. These are historical grouped counts. An editor could reproduce the total in a spreadsheet and still miss what it means for a reader flying from Phoenix.” |
| 0:43–1:02 | Select **Equal mix**. Let the markers move. Point to Phoenix in the weight rows. | “America West had nearly 73% of its flights in Phoenix. Alaska had just over 6%. Give both 20% at each airport. Keep each local rate fixed. The gap crosses zero, from minus 2.38 points to plus 6.58. Alaska now has the lower rate.” |
| 1:02–1:24 | Choose **Review correction**, **Review wording**, **Apply and recheck**, **Copy sourced sentence**. Expand **Clause 2**. | “Here’s the wording I’d send to the desk. America West had a lower delay rate overall in this sample. Alaska had the lower rate at each of the five airports. Both clauses have evidence. We haven’t claimed a cause.” |
| 1:24–1:44 | Return to **All shared mixes**. Select **10% minimum** and point to the two limits. | “What if equal shares sound arbitrary? Require at least a tenth at every airport. Even the most favorable allowed mix for America West leaves it 4.66 points higher. The other extreme is 9.23.” |
| 1:44–2:03 | Select **Verify evidence**, then **Download evidence**. Keep the ZIP for the terminal. Switch to the import tab. | “The download preserves the source counts, my selected scenario and the wording for the original question. A colleague can check all three outside this browser.” |
| 2:03–2:35 | Open **passengers.xlsx**, preview it, show the four columns, set rate to **survival rate**, category to **ticket class**, and source note to **R datasets, Titanic, 1912**. Confirm and investigate. | “Now a different decision. This workbook came through the ordinary uploader. We’re checking adult and child survival by ticket class, excluding crew. The proposed adult advantage fails. Adults had 36.62% survival, children 52.29%. One class includes only six children. Check the source before drawing conclusions.” |
| 2:35–2:58 | Switch to the terminal. Run the command on the airline ZIP. Show VERIFIED, then MISMATCH and the differing fact. | “I’ve blocked networking. The standalone verifier rebuilds the claims from the counts. Now this script changes a single count in a disposable copy. The recomputed evidence disagrees. That proves consistency can be checked. It can’t authenticate the original spreadsheet.” |
| 2:58–3:26 | Open the archived trace. Point to model, elapsed time and accepted plan. Explain the architecture. | “This run used fixed rules. In this earlier live run, Fireworks Nexus Auto interpreted the claim, read an objection and selected a correction. The server checks each suggestion. DuckDB aggregates the counts and exact fractions decide the verdict. My favorite feature about Fireworks Nexus is…” **Finish in your own words and show one actual example.** |
| 3:26–3:48 | Name the actual coding agent and Open + closed option. Show the 18-case table and point to the failure row. | “On 18 new synthetic cases the two prompting approaches each passed 15. Rowproof passed 18, including two local recoveries. Fixed rules tied it. Both prompts accepted an unnamed comparison group. We asked for clarification. These are software checks. We haven’t established time saved by editors.” |
| 3:48–4:00 | Return to the airline tab, show the sourced text and stop. | “Publish the overall result and the airport exception together. Give the next editor the sentence, the rows and a way to check your work.” |

## Verification and recovery

Use the actual downloaded filename. The helper requires macOS sandbox-exec or Linux with unprivileged network namespaces. It checks the verifier against the checkout before execution.

```bash
uv run python scripts/check_demo_bundle.py path/to/airlines.zip
```

- If the network fails, use the [local setup](../README.md#run-it) prepared before recording. Identify local operation. If inference fails, keep the visible reason and continue with fixed rules. Never replay a saved response as live.
- If network isolation is unavailable, show the [saved offline check](checks/airlines-verification.txt) as recorded evidence. If a fresh ZIP unexpectedly fails, stop and investigate. Do not replace it with a passing file.
- If the file picker takes too long, use the same workbook already previewed in a second tab and say so. Cut the limits segment first if behind schedule. Keep the actual input, sourced sentence, attribution and failure.
- Play back the full recording with sound. Confirm the text, desktop and terminal are readable, the development example is true, no private data appears and the selected take fits the limit.

## Automated rehearsals

Use `PW_CHANNEL=chrome EVIDENCE_DIR="$PWD/var/rehearsal" npm --prefix apps/web test -- walkthrough.spec.ts` after building. [Desktop](checks/1440-timing.json) and [phone](checks/390-timing.json) record cumulative browser automation times from the direct editor. The script also tests an invented campaign, a tie and an edited cell. [Publication checks](../apps/web/tests/publication.spec.ts) cover the homepage, weight animation and passenger upload. These tests establish that the interactions work. A human must still rehearse the spoken timing and record the take.
