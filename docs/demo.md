# Four-minute human walkthrough

Open [the live editor](https://userowproof.xyz/check) in a fresh browser session. For a local demo, follow the [quickstart](../README.md#run-it) and open [the local editor](http://127.0.0.1:8000/check). Keep a terminal at the repository root. Download the two local evidence ZIPs once before recording. Use the original files for replay. The [submission guide](https://ultra-fast-buildathon.fireworks.ai/what-to-submit) requires the builder's own voice and a maximum of five minutes.

| Elapsed | Screen and action | Narration cue |
|---|---|---|
| 0:00–0:20 | Show the editable airline sentence. | “You’re editing a headline. Would you publish that America West had the lower delay rate?” |
| 0:20–0:45 | Open Source and limitations. Select Investigate. Open 10.89% and show the Phoenix counts, then Escape. | The airline totals are 787/7,225 and 501/3,775. America West was lower overall. Alaska was lower at each of the five airports. The records are aggregates. |
| 0:45–1:20 | Choose Equal mix and point to the two markers and zero line. Explore why opens the counts and observed shares. | The gap changes from −2.38 to +6.58 percentage points. America West had a larger share of flights at Phoenix. Equal weights give each airport a fifth of each airline's comparison. |
| 1:20–1:55 | Exclude Phoenix. Show +5.08 pp. Reset, expand All shared mixes and choose 10% minimum. | Reset explicitly restores all five airports. Even the smallest possible gap is +4.66 pp. Assign the remaining half to Phoenix. For a separate four-airport analysis, choose Continue without Phoenix before setting a minimum. |
| 1:55–2:35 | Paste a table → Use synthetic example → Preview table → confirm the four roles → Investigate. Show the first tie, then Edit table and change A/New from 2 to 4 out of 20. Preview, confirm and investigate again. | A leads overall. B led by exactly five points under every shared mix before the edit. The tie at 29/32 concerns the path from two different observed mixes to the equal target. The changed count removes the constant gap. These data are invented. |
| 2:35–3:10 | Reopen the airline result from Investigations. Review wording → Apply and recheck → Copy sourced sentence. Verify evidence and download. Run the offline command below. | The revised wording names both findings. The standalone check confirms the calculations. Changing a count breaks the proof. The source still needs editorial review. |
| 3:10–3:45 | Show Calculation and model details and [evaluation](evaluation.md). | Explain the actual mode on screen. An archived live test scored 18/20 versus 15/20 and 13/20. Both baselines beat us on a mixed subgroup warning. Fixed rules now score 98/100 on reused cases. There are no participant outcomes. Describe a real personal Nexus development task and a favorite feature in your own words. |
| 3:45–4:00 | Return to the opening decision. Read the checked text. | “America West had a lower delay rate overall in this sample. Alaska had the lower rate at each of the five airports.” |

## Offline proof and recovery

On macOS or Linux with network namespaces, replace the last argument with the downloaded file path.

```bash
uv run python scripts/check_demo_bundle.py path/to/rowproof-airlines.zip
```

The script checks this build's verifier, isolates networking, verifies the original and rejects a changed count in a temporary directory. See [airline output](checks/airlines-verification.txt) and [synthetic output](checks/custom-verification.txt). For a manual check, inspect the code, extract the ZIP and run `python3 -I replay.py --verify` from its folder.

If the network fails, keep using fixed rules with the bundled data. The optional spreadsheet example is [synthetic-messy.xlsx](../examples/synthetic-messy.xlsx), sheet Results, header row 3. Exclude row 9 explicitly because it contains a formula. If the service is unavailable, show the [saved result](screenshots/1440-equal.png), name it as a saved run and replay the local ZIP. Never call a saved or structured result live.

## Automated rehearsals

These timings include screenshots, clipboard checks, two downloads, offline verification, rejection of edited copies and a fresh count edit. The automation uses no narration or thinking pauses. It checks the airline proof before importing the synthetic table. Reproduce with `PW_CHANNEL=chrome EVIDENCE_DIR="$PWD/var/walkthrough" npm --prefix apps/web test -- walkthrough` after the client build.

| Clean Chrome session on 20 December | Reversal visible | Both proofs and edit complete | Observed issues |
|---|---:|---:|---|
| [1440 × 900](checks/1440-timing.json) | 1.159 s | 3.332 s | No browser errors or scripted pauses |
| [390 × 844](checks/390-timing.json) | 1.179 s | 3.492 s | No browser errors or scripted pauses |

An earlier run exposed an out-of-date verification click, and the narrow screen initially hid the changed result. The final build waits for the selected view and shows both results together. Two timed presenter rehearsals, a ten-second comprehension check and a human recording remain outstanding. Log the real pauses, misunderstandings and final duration separately.
