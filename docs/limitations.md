# Limits

- A plausible denominator can still be wrong. The [spreadsheet evaluation](sheet-evaluation.md) records a case where all three models picked visitors and overlooked checkout starts. Check the formula, filters and population before confirmation. Numerical bounds rule out some mistakes but cannot determine eligibility.
- Rate questions choose four columns. They do not select rows, infer causal effects or establish the meaning of private business terms. Review the header row and text before sharing them. A header can itself carry personal information. Use non-sensitive data.

- Two groups, one way of splitting them, and counts of events out of totals. Medians and individual measurements are not supported.
- The airline source holds grouped counts for five airports. No individual flight can be opened, and other airports are not covered.
- One published transcription of the airline table prints 4,848 on-time America West flights at Phoenix. This project uses 4,840, which agrees with the published total of 7,225.
- The admissions data is aggregated. It cannot show qualifications or intent.
- A pasted table is checked for structure only. Nobody has verified its source, and reports say so.
- The fixed-rule reader knows a limited English vocabulary. It asks about words it cannot place.
- It also asks when a word before "rate" is not explained by the table. Give `rate_label` in the metadata to name the rate yourself.
- On imported data, name both groups and say “count” or “rate” explicitly. The reader asks for clarification if a group is missing or the measure is ambiguous. A bundled two-group sample may infer the other group.
- A spreadsheet's formulas are never run, so a cell holding one is refused even when the file stores its last value. Merged cells count only in their top-left cell. Old `.xls` files are not supported.
- The airline data for October 2026 covers one month and eight airports picked by a rule written beforehand. It leaves out cancelled and diverted flights.
- The tipping point is the first tie on one chosen path. Some other change could reach a tie sooner.
- "Leave one out" tests single exclusions only.
- Runs and pasted tables live on one instance and are deleted within 24 hours. A restart interrupts unfinished runs and can lose all of them where the disk is temporary.
- Behind a proxy, the per-address limits see the proxy's address unless `FORWARDED_ALLOW_IPS` is set to that proxy.

The browser keeps original wording in memory and uses the normalized claim after reload. An approved alternative is a separate comparison. The raw draft is never a checked sentence. Earlier snapshots remain readable for their lifetime when they have saved investigations. The evidence download retains any checked wording for the original plan, even when viewing a different scenario.

The original 100 cases now pass after changes to warning order. All were visible during development. The [live comparison](evaluation.md) used 18 team-authored synthetic cases, a single pass and automatic routing. Five editorial labels there and 15 earlier wording labels still need external review. The small sample cannot establish a general model advantage or a typical dollar cost.

The [pilot](study/README.md) measures structured decisions. Both drafts need revision, so guessing the decision can be misleading. We also score the two rates, subgroup findings and source. Practice, similar tasks, self-selection, repeat sessions, network time and unobserved help can bias results. The public totals count sessions. No verified human time savings are claimed.

## Editorial exports

The PDF compares the normalized claim to the checked revision. The wording describes the original selection. A changed mix or exclusion is a separate scenario. If a label uses characters outside the embedded fonts, the server refuses the PDF. The ZIP retains the original Unicode.

The [browser verifier](https://userowproof.xyz/verify) needs a WebAssembly-capable browser and an initial download of about 12 MB. Keep the tab open after disconnecting. It accepts Rowproof ZIPs up to 4 MiB compressed and 16 MiB of contents. A check times out after 15 seconds. For a larger file or an older release use a reviewed standalone verifier. The displayed digest prefixes help compare files, and cannot establish the publisher’s identity or the truth of the underlying data.
