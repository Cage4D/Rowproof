# Method

Rowproof checks whether a statement about two groups matches the supplied records. It describes those records. It does not test significance, estimate a population or explain a cause.

## Numbers

- Each rate is total events divided by total eligible records. Rates are never averaged across strata.
- Gap means group A minus group B, in percentage points. Relative difference divides that gap by group B.
- All arithmetic uses exact fractions. Rounding happens once, for display.
- A stated size is compared at the precision it was written with. "18%" holds if the true value rounds to 18 at that precision. "Exactly" and "at least" are compared exactly.

## Checks

| Check | Question |
|---|---|
| Overall | Does the claim hold on the selected records? |
| Data quality | Are any counts missing, zero or small? Below 30 is flagged as a display rule, not a test |
| By stratum | Does the direction agree in each stratum both groups share? |
| Pooled and equal mix | What if both groups had the same combined mix, or equal weights? |
| Shared-mix limits | Over every shared mix with a minimum share, what are the smallest and largest gaps? |
| Leave one out | Does dropping any single stratum change the direction? |

A check that does not apply is reported as skipped with a reason. It never counts as a pass.

## Shared-mix limits

With K strata and a minimum share m, the weights start at m each and 1 − Km is left over. The gap is linear in the weights, so each extreme puts all that remains on one stratum:

```
lower = m · sum(gaps) + (1 − Km) · min(gaps)
upper = m · sum(gaps) + (1 − Km) · max(gaps)
```

"Possible" comes with actual weights that achieve it. "Impossible" means the whole range excludes it. These mixes are hypothetical and say nothing about whether such a mix could occur.

## How much would have to change

Pick a target mix: equal, pooled or your own shares, which must total exactly 100%. Each group starts from its own observed mix and moves a share *t* of the way to that target. The rate inside each stratum stays fixed, so the gap moves in a straight line from the observed gap D0 to the target gap D1:

```
D(t) = D0 + t · (D1 − D0)
first tie at t = D0 / (D0 − D1)
```

A tie exists only when D0 and D1 have opposite signs or one is zero. The result says whether the ranking reverses beyond it, only ties at the target, or never ties. It is the earliest tie **along this path**, not the smallest change of any kind. The calculation is unavailable for raw counts, and when a stratum is missing for either group.

In the synthetic campaign D0 is 48⅓ points and D1 is −5, so the tie is at 29/32, or 90.625%.

## Imported files

CSV, TSV and XLSX files are read into memory and never run. Formulas, dates, percentages, decimals and TRUE/FALSE are refused in count columns, with the cell named. The one change ever made is removing thousands separators, and each one is listed. Headings are matched to roles by name, and two possible fits are left for the person to settle. The report keeps the file's SHA-256, the sheet, the column of each role, the address of every cell and any rows left out.

## What the model does

Nexus may read a typed claim, read an objection, and choose among corrections the code already built and checked. On request it may also suggest which column is which, from the headings and the kind of cells below them. It never sees record counts or results, and it cannot write a number or SQL. Its reading is compared with a fixed-rule reader. When the wording is ambiguous, the person is asked. If it fails, the fixed rules continue and the run says so.

## Replay

The bundle's `replay.py` uses only the Python standard library and shares no code with the engine. It rebuilds every fact from `data.csv`, works out the tipping point its own way, then checks the bounds, weights, verdicts and corrected sentences.

```bash
python3 -I replay.py --verify
```

The report's prose, the SQL text and the model trace are covered by checksums only, and the bundle's README says so.

It exits 0 on a match, 1 on a difference and 2 if it cannot run. Checksums catch damage and partial edits. They do not prove who made the file.

Code: [bounds](../apps/api/rowproof/engine/bounds.py), [checks](../apps/api/rowproof/engine/checks.py), [verifier](../apps/api/rowproof/export/replay.py).
