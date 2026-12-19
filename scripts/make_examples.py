"""Write the practice files in examples/. All counts are invented."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

OUT = Path(__file__).resolve().parents[1] / "examples"
HEAD = ["Trial month", "Visitors", "Audience", "Conversions", "Campaign"]
ROWS = [["January", 100, "Returning", 90, "A"], ["January", 20, "New", 2, "A"], ["January", 20, "Returning", 19, "B"], ["January", 100, "New", 15, "B"]]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    book = Workbook()
    notes = book.active
    notes.title = "Read me"
    notes.append(["Synthetic practice file. Invented for Rowproof"])
    sheet = book.create_sheet("Results")
    sheet.append(["SYNTHETIC campaign results, invented"])
    sheet.append([])
    sheet.append(HEAD)
    for row in ROWS[:2]:
        sheet.append(row)
    sheet.append([])
    for row in ROWS[2:]:
        sheet.append(row)
    sheet.append(["Total", "=SUM(B4:B8)", None, "=SUM(D4:D8)", None])
    rates = book.create_sheet("Rates only")
    rates.append(["Campaign", "Audience", "Conversion rate", "Share"])
    for _, total, audience, events, campaign in ROWS:
        rates.append([campaign, audience, events / total, total / 120])
    book.properties.creator = "Rowproof"
    book.properties.created = book.properties.modified = datetime(2026, 12, 19)
    book.save(OUT / "synthetic-messy.xlsx")
    text = "\n".join([",".join(HEAD), *(",".join(f'"{c}"' if isinstance(c, str) else str(c) for c in row) for row in ROWS)]) + "\n"
    (OUT / "synthetic-reordered.csv").write_text(text, "utf-8")


if __name__ == "__main__":
    main()
