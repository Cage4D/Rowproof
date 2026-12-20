# A real upload outside the sample catalog

In [Paste a table](https://userowproof.xyz/import), choose **Try passenger workbook**. This loads the six historical rows from the bundled Excel file into the browser with suggested labels. Preview and confirmation use the same importer as your own file. To inspect the workbook first, [download it](../apps/web/public/examples/passengers.xlsx) and open it in Excel.

The data came from the [R datasets Titanic table](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/Titanic.html), via [Rdatasets](https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/master/csv/datasets/Titanic.csv). R Core credits Dawson (1995) and the British Board of Trade. R distributes datasets under GPL-2 or GPL-3.

1. Select **Preview table**, keep the **Titanic passengers** sheet and review the mapping. Group is age, category is ticket class, events count survivors and total counts passengers in that age and class.
2. Check the **survival rate** and **ticket class** labels and the source note. If you opened the downloaded file yourself, enter those labels and credit **R datasets, Titanic, 1912**. Confirm and investigate the proposed comparison. Change the wording if you want to test a different direction.
3. The claim that the adult rate was higher fails. Select **36.62%** for the adult counts and **52.29%** for the child counts. Check the class breakdown. Two small child groups have 100% observed survival. Six observations in first class make this an especially fragile estimate.
4. Verify and download the evidence. The app treats every upload as unverified. Check the six rows against the original before publishing.

| Age | First | Second | Third | Total |
|---|---:|---:|---:|---:|
| Child | 6/6 | 24/24 | 27/79 | 57/109 |
| Adult | 197/319 | 94/261 | 151/627 | 442/1,207 |

The R table contains 2,201 people. We exclude all 885 crew, combine the two sex categories within each age and class and count 1,316 passengers. Historical accounts disagree. This example describes the table and cannot identify causes. The grouping was chosen for a worked example. It is separate from the live model evaluation.

## Rebuild

From the repository root after setup, run the following commands. The script checks the source hash before writing the two-sheet workbook. Excel file metadata may vary.

```bash
curl -fsS https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/master/csv/datasets/Titanic.csv -o /tmp/rowproof-titanic.csv
uv run python scripts/prepare_workbook.py /tmp/rowproof-titanic.csv
npm --prefix apps/web run build
PW_CHANNEL=chrome npm --prefix apps/web test -- publication.spec.ts -g spreadsheet
```

Input SHA-256 from 20 December 2026 is `ca983380c99d10ece64011fef5e07150ce49949d52b517e3fc55c7715938d179`.
