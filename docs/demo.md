# Four-minute demo

A person on the team must record this in their own voice. The official guide allows five minutes at most and rules out AI voices. Screen names below depend on the web client.

| Time | Do | Say |
|---|---|---|
| 0:00 | Show the claim, nothing else | "You are about to publish this: America West had a lower delay rate than Alaska overall. Would you?" |
| 0:20 | **Investigate** on the airline sample | "It is true. 10.89% against 13.27%. And Alaska had the lower rate at all five airports." |
| 0:45 | Switch to the same airport mix, then open Phoenix | "America West flew mostly from Phoenix, where few flights were late. Give both airlines the same mix and the gap turns to 6.58 points the other way." |
| 1:20 | Leave Phoenix out, then require 10% for each airport | "I can argue with it. Here are the smallest and largest gaps any allowed mix can give, and the mixes that give them." |
| 1:55 | Open `examples/synthetic-messy.xlsx`, sheet **Results**. Confirm columns, leave out row 9, save | "My own file, with a title, a blank row and a formula. It names the cell it will not read. This data is invented." |
| 2:15 | Ask how much would have to change | "Move both campaigns toward an equal mix and they tie 90.625% of the way there. That is the first tie on this path, not the smallest change possible." |
| 2:35 | Copy the corrected sentence, download the evidence | "One sentence with both findings, the figures and the source." |
| 2:50 | In a terminal, verify the bundle. Change one count in a copy and verify again | "No network, no Rowproof code. It matches. Change one number and it fails." |
| 3:10 | Show the evaluation and one miss | "On 100 frozen cases it first got 33 right, because it kept asking questions. We fixed that and reran the same cases, so 96 is not a blind score. With live Nexus on 20 of them we got 18, a structured prompt 15 and a plain question 13. Both beat us on one case." |
| 3:35 | Add measured user results here, or say there are none | "My favorite feature about Fireworks Nexus is…" (the guide asks for this line, in your own words) |
| 3:45 | Back to the claim | "So this is what I would publish." Read the corrected sentence |

Commands for 2:50, run in the unzipped bundle:

```bash
unshare -rn python3 -I replay.py --verify
```
```bash
sed -i 's/,90,100/,91,100/' data.csv && python3 -I replay.py --verify
```

`unshare -rn` switches networking off for that one command on Linux. On other systems, turn off Wi-Fi.

## If something fails

| Problem | Do |
|---|---|
| Nexus is slow or down | Carry on. The run says it used fixed rules. Say so too |
| No network | Everything above except live reading works on `localhost` |
| The app will not start | Open a bundle saved beforehand, read `report.md` and verify it. Say it was saved earlier |
| A file will not import | Paste `examples/synthetic-reordered.csv`, or use the synthetic campaign sample |

Never present a saved result as a live one.

## Rehearsal log

`tests/e2e/test_server.py` walks the import, verify and tamper steps against the real server. That is not a rehearsal. Two timed run-throughs by the presenter are still needed.

| Date | Presenter | Commit | Total time | Pauses and failures | Fixed |
|---|---|---|---|---|---|
| | | | | | |
| | | | | | |
