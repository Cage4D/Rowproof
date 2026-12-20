"""Build the optional historical passenger upload from R's Titanic table."""

import csv
import hashlib
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

SOURCE_HASH = "ca983380c99d10ece64011fef5e07150ce49949d52b517e3fc55c7715938d179"
OUTPUT = Path(__file__).resolve().parents[1] / "apps/web/public/examples/passengers.xlsx"


def prepare(source: Path):
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_HASH:
        raise ValueError("Expected R Titanic.csv. See docs/passengers.md for the exact input.")
    with source.open(encoding="utf-8") as stream:
        raw = list(csv.DictReader(stream))
    if sum(int(row["Freq"]) for row in raw) != 2201:
        raise ValueError("Unexpected population")
    book = Workbook()
    book.properties.creator = "Rowproof"
    sheet = book.active
    sheet.title = "Titanic passengers"
    sheet.append(["Group", "Category", "Events", "Total"])
    for age in ("Child", "Adult"):
        for code, label in zip(("1st", "2nd", "3rd"), ("First", "Second", "Third"), strict=True):
            rows = [r for r in raw if r["Age"] == age and r["Class"] == code]
            sheet.append(
                [
                    age,
                    label,
                    sum(int(r["Freq"]) for r in rows if r["Survived"] == "Yes"),
                    sum(int(r["Freq"]) for r in rows),
                ]
            )
    sheet.freeze_panes = "A2"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="294BCC")
        sheet.column_dimensions[cell.column_letter].width = 16
    notes = book.create_sheet("Read me")
    notes.column_dimensions["A"].width = 108
    for line in (
        "Titanic, 1912 · Passenger survival by age and ticket class",
        "Events count survivors. Total counts passengers. Crew excluded. Both sexes combined.",
        "Source · R datasets, Titanic, after Dawson (1995). Historical accounts differ.",
        "https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/Titanic.html",
    ):
        notes.append([line])
    OUTPUT.parent.mkdir(exist_ok=True)
    book.save(OUTPUT)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
