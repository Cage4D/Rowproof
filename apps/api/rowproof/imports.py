"""Read a CSV, TSV or XLSX file into plain cells, suggest which columns matter, and hand over four of them.

Nothing here evaluates a formula, follows a link or changes a value without listing it. A cell that
cannot be read as it stands is reported with its address, and the person fixes it or leaves the row out.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
import warnings
import zipfile
import zlib
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, time

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter

from .canonical import sha256_hex
from .errors import unsupported
from .snapshots import HEADER, TableError, check_records

MAX_FILE = 1024 * 1024
MAX_UNPACKED = 20 * 1024 * 1024
MAX_CELLS = 250_000  # in one sheet, filled or not. A tiny file can unpack to millions
FAR_ROW, FAR_COLUMN = 20_000, 200  # a cell beyond these is refused, so nothing is left unread without saying so
MAX_PARTS, MAX_SHEETS, MAX_ROWS, MAX_COLUMNS, MAX_CELL = 300, 20, 2000, 40, 200
PREVIEW = 12
ROLES = tuple(HEADER)

# Headings that name a role on their own. Words in VAGUE could mean either number, so they only raise a question.
ALIASES = {
    "group": "group arm variant campaign carrier airline company team store branch vendor supplier provider treatment cohort plan product site",
    "stratum": "stratum strata segment category subgroup airport department dept region audience channel shift type tier source device city state",
    "events": "events event successes success conversions converted delayed late admitted passed passes defects returns returned renewals renewed "
              "resolved missed failures failed clicks signups wins purchases orders_returned deaths cases",
    "total": "total totals n denominator trials eligible population sample visitors visits sessions flights applicants attempts exposures "
             "impressions deliveries appointments subscriptions",
}
ALIASES = {role: set(words.split()) for role, words in ALIASES.items()}
VAGUE = set("count counts number numbers users customers people value values amount orders quantity qty volume records".split())
RATE_WORDS = set("rate rates percent percentage pct share ratio proportion average avg mean".split())


@dataclass(frozen=True)
class Cell:
    text: str
    kind: str  # blank, text, integer, decimal, percent, date, boolean, formula or error


@dataclass
class Sheet:
    name: str
    hidden: bool
    rows: dict[int, list[Cell]]  # only rows that hold something, by their number in the file
    hidden_rows: bool = False

    @property
    def width(self) -> int:
        return max((len(r) for r in self.rows.values()), default=0)


@dataclass
class Workbook:
    format: str
    sha256: str
    sheets: list[Sheet]

    def sheet(self, name: str | None) -> Sheet:
        for s in self.sheets:
            if name is None and s.rows and not s.hidden:
                return s
            if s.name == name:
                return s
        if name is None and self.sheets:
            return self.sheets[0]
        raise unsupported("That sheet is not in this file.", "unknown_sheet", choices=[s.name for s in self.sheets])


def clean(text: str) -> str:
    return unicodedata.normalize("NFC", text).strip()


def _typed(text: str) -> Cell:
    """What a piece of typed text is. Only the kind is decided here. The text itself is kept."""
    text = clean(text)
    if not text:
        return Cell("", "blank")
    if len(text) > MAX_CELL:
        text = text[:MAX_CELL] + "\u2026"
    if text[0] == "=":
        return Cell(text, "formula")
    if re.fullmatch(r"-?\d+", text) or re.fullmatch(r"-?\d{1,3}(,\d{3})+", text):
        return Cell(text, "integer")
    if re.fullmatch(r"-?[\d.,]+\s?%", text):
        return Cell(text, "percent")
    if re.fullmatch(r"-?\d*\.\d+(?:[eE][+-]?\d+)?", text):
        return Cell(text, "decimal")
    return Cell(text, "text")


def _stored(cell) -> Cell:
    """A spreadsheet cell as it was stored, without evaluating anything."""
    value = cell.value
    if value is None:
        return Cell("", "blank")
    if cell.data_type == "f":
        return Cell(str(getattr(value, "text", value))[:MAX_CELL], "formula")
    if cell.data_type == "e":
        return Cell(str(value), "error")
    if isinstance(value, bool):
        return Cell(str(value).upper(), "boolean")
    if isinstance(value, (date, time)):
        return Cell(value.isoformat(), "date")
    if isinstance(value, (int, float)):
        shown = str(cell.number_format or "")
        if "%" in shown:
            return Cell(f"{value * 100:.10g}%", "percent")
        whole = float(value).is_integer() and abs(value) < 10**15
        return Cell(str(int(value)) if whole else repr(value), "integer" if whole else "decimal")
    found = _typed(str(value))
    return Cell(found.text, "text") if found.kind == "formula" else found


def _collect(rows: Iterable[tuple[int, list[Cell]]], where: str) -> dict[int, list[Cell]]:
    kept: dict[int, list[Cell]] = {}
    for number, cells in rows:
        while cells and cells[-1].kind == "blank":
            cells.pop()
        if not cells:
            continue
        if len(cells) > MAX_COLUMNS:
            raise unsupported(f"{where} has more than {MAX_COLUMNS} columns. Copy the part you need into a smaller file.", "too_many_columns")
        kept[number] = cells
        if len(kept) > MAX_ROWS:
            raise unsupported(f"{where} has more than {MAX_ROWS:,} rows. Summarise it to one row per group and level first.", "too_many_rows")
    return kept


def _delimited(data: bytes) -> list[Sheet]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise unsupported("This file is not UTF-8 text. Save it again as CSV UTF-8.", "bad_encoding") from exc
    if "\x00" in text:
        raise unsupported("This is not a text table or an XLSX file.", "unreadable_file")
    sample = [line for line in text.splitlines()[:20] if line.strip()]
    # A TSV or semicolon file can contain more thousands separators than
    # delimiters. Prefer a four-column header to punctuation inside data.
    def heading_width(mark: str) -> int:
        for row in csv.reader(sample, delimiter=mark):
            if len(row) >= 4 and all(_typed(value).kind == "text" for value in row):
                return len(row)
        return 0

    try:
        mark = max("\t,;", key=lambda m: (heading_width(m), sum(line.count(m) for line in sample)))
    except csv.Error as exc:
        raise unsupported("The header could not be read. Check the separators and field lengths.", "unreadable_file") from exc
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=mark, strict=True)

    def rows():
        line = 1
        for record in reader:
            yield line, [_typed(c) for c in record]
            line = reader.line_num + 1

    try:
        return [Sheet("Table", False, _collect(rows(), "This file"))]
    except csv.Error as exc:
        raise unsupported(f"Line {reader.line_num} could not be read: {exc}.", "unreadable_file") from exc


def _check_extent(xml: bytes) -> None:
    if xml.count(b"<c") + xml.count(b":c") + xml.count(b"<row") > MAX_CELLS:
        raise unsupported("A sheet holds too many cells. Copy the table into a new file.", "sheet_too_large")
    for letters, row in re.findall(rb"<(?:\w+:)?c\b[^>]*?\sr=[\"']([A-Z]{1,3})(\d{1,7})[\"']", xml):
        if int(row) > FAR_ROW or column_index_from_string(letters.decode()) > FAR_COLUMN:
            raise unsupported(f"A sheet uses cells past row {FAR_ROW:,} or column {get_column_letter(FAR_COLUMN)}. "
                              "Copy the table into a new file.", "sheet_too_large")


def _spreadsheet(data: bytes) -> list[Sheet]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            parts = archive.infolist()
            if len(parts) > MAX_PARTS or sum(p.file_size for p in parts) > MAX_UNPACKED:
                raise unsupported("This spreadsheet is too large once unpacked. Copy the table into a new file.", "too_large_unpacked")
            names = {p.filename.lower() for p in parts}
            if any(n.endswith("vbaproject.bin") for n in names):
                raise unsupported("Files with macros are not accepted. Save a copy as .xlsx.", "macros")
            if "xl/workbook.xml" not in names:
                raise unsupported("This is not an XLSX spreadsheet.", "unreadable_file")
            hidden = set()
            for part in parts:
                name = part.filename.lower()
                if not name.endswith((".xml", ".rels")):
                    continue
                xml = archive.read(part)
                if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml or xml[:2] in (b"\xff\xfe", b"\xfe\xff"):
                    raise unsupported("This spreadsheet has unexpected XML and was not opened.", "unreadable_file")
                if name.startswith("xl/worksheets/"):
                    _check_extent(xml)
                    if re.search(rb"<(?:\w+:)?row\b[^>]*\shidden=[\"'](?:1|true)", xml):
                        hidden.add(name)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
        try:
            if len(book.worksheets) > MAX_SHEETS:
                raise unsupported(f"This file has more than {MAX_SHEETS} sheets.", "too_many_sheets")
            found = []
            for sheet in book.worksheets:
                sheet.reset_dimensions()  # the declared size is only a hint, and can be wrong
                cells = enumerate(sheet.iter_rows(max_row=FAR_ROW, max_col=FAR_COLUMN), start=1)
                rows = _collect(((n, [_stored(c) for c in row]) for n, row in cells), f"Sheet \u201c{sheet.title}\u201d")
                part = str(getattr(sheet, "_worksheet_path", "")).lstrip("/").lower()
                found.append(Sheet(sheet.title, sheet.sheet_state != "visible", rows, part in hidden))
            return found
        finally:
            book.close()
    except (zipfile.BadZipFile, zlib.error, LookupError, ValueError, TypeError, AttributeError, EOFError, OSError, ArithmeticError, SyntaxError,
            RuntimeError) as exc:
        raise unsupported("This spreadsheet could not be read. It may be damaged or password protected.", "unreadable_file") from exc


def read_file(data: bytes) -> Workbook:
    if not data.strip():
        raise unsupported("The file is empty.", "empty_file")
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise unsupported("Old .xls files and password-protected files are not supported. Save a copy as .xlsx.", "old_spreadsheet")
    packed = data[:2] == b"PK"
    sheets = _spreadsheet(data) if packed else _delimited(data)
    if not any(s.rows for s in sheets):
        raise unsupported("The file has no filled cells.", "empty_file")
    return Workbook("xlsx" if packed else "delimited", sha256_hex(data), sheets)


# --- choosing columns ------------------------------------------------------------------------


def find_header(sheet: Sheet) -> int | None:
    """The first row of at least four words that has numbers below it. Titles and notes above it are passed over."""
    numbers = sorted(sheet.rows)
    for i, n in enumerate(numbers):
        row = sheet.rows[n]
        if len(row) >= 4 and all(c.kind == "text" for c in row) and any(
                c.kind != "text" and c.kind != "blank" for m in numbers[i + 1: i + 4] for c in sheet.rows[m]):
            return n
    return None


@dataclass(frozen=True)
class Column:
    letter: str
    heading: str
    kinds: tuple[str, ...]

    @property
    def words(self) -> list[str]:
        return re.findall(r"[a-z]+", self.heading.lower())


def columns(sheet: Sheet, header: int) -> list[Column]:
    if header not in sheet.rows:
        raise unsupported("That header row is empty or not in this sheet.", "bad_header_row")
    heads, below = sheet.rows[header], [r for n, r in sheet.rows.items() if n > header]
    return [Column(get_column_letter(i + 1), heads[i].text if i < len(heads) else "",
                   tuple(sorted({r[i].kind for r in below if i < len(r)} - {"blank"}))) for i in range(sheet.width)]


def suggest(cols: list[Column]) -> dict:
    """Map headings to roles by name and content. Two fits, or none, stay open for the person to settle."""
    roles: dict[str, dict] = {}
    whole = numeric(cols)
    counts = [c for c in cols if c.letter in whole]
    for role in ROLES:
        pool = counts if role in ("events", "total") else [c for c in cols if "text" in c.kinds]
        exact = [c for c in pool if c.heading.lower() == role]
        named = exact or [c for c in pool if set(c.words) & ALIASES[role] and not set(c.words) & RATE_WORDS]
        vague = [c for c in pool if set(c.words) & VAGUE and c not in named]
        if len(named) == 1 and (exact or not (role in ("events", "total") and vague and len(counts) < 3)):
            roles[role] = {"column": named[0].letter, "confidence": "exact" if exact else "likely", "candidates": [c.letter for c in named]}
        else:
            open_to = named or vague or pool
            roles[role] = {"column": None, "confidence": "ambiguous" if open_to else "missing", "candidates": [c.letter for c in open_to]}
    taken = [r["column"] for r in roles.values() if r["column"]]
    for role in roles.values():
        if role["column"] and taken.count(role["column"]) > 1:
            role.update(column=None, confidence="ambiguous")
    notes = []
    if not counts:
        shown = [c.letter for c in cols if set(c.kinds) & {"percent", "decimal"} or set(c.words) & RATE_WORDS]
        notes.append({"code": "no_counts", "message": "No column holds whole-number counts." + (
            f" Column {', '.join(shown)} looks like a rate. A rate alone cannot be checked, because it hides how many records are behind it." if shown else "")})
    for role in ("events", "total"):
        if roles[role]["confidence"] == "ambiguous":
            notes.append({"code": f"ambiguous_{role}", "message": f"More than one column could be the {role}. Choose it yourself."})
    return {"roles": roles, "notes": notes, "complete": all(r["column"] for r in roles.values())}


MAX_HEADING = 60


def headings(cols: list[Column]) -> list[dict]:
    """All a model is ever shown of a file: column letters, headings and what kind of cells sit below them."""
    return [{"column": c.letter, "heading": c.heading[:MAX_HEADING], "cells": list(c.kinds)} for c in cols if c.heading]


def numeric(cols: list[Column]) -> set[str]:
    return {c.letter for c in cols if "integer" in c.kinds and not set(c.kinds) & {"decimal", "percent"}}


def competing_counts(cols: list[Column], found: dict[str, str | None]) -> set[str]:
    """Require an editor when parallel headings describe different counts of the same unit."""
    whole = numeric(cols)
    ignored = RATE_WORDS | {"id", "identifier", "year", "code", "index"}
    candidates = {c.letter: set(c.words) for c in cols if c.letter in whole and not ignored.intersection(c.words)}
    spare = candidates.keys() - set(found.values())
    uncertain = set()
    for role in ("events", "total"):
        chosen = found[role]
        if not chosen or chosen not in candidates:
            continue
        words = candidates[chosen]
        if words == {role} or (role == "total" and words & {"all", "total", "eligible", "denominator"}):
            continue
        units = words - {"the", "and", "all", "of", "per", "for", "number", "count", "in", "with", "on", "by", "from"}
        if any(units.intersection(candidates[other]) for other in spare):
            uncertain.add(role)
    return uncertain


def inconsistent_counts(sheet: Sheet, header: int, found: dict[str, str | None]) -> bool:
    """Check a proposed pair against the local rows without disclosing cells to a model."""
    events, total = found["events"], found["total"]
    if not events or not total:
        return False
    e, t = (column_index_from_string(letter) - 1 for letter in (events, total))
    for line, row in sheet.rows.items():
        if line <= header or len(row) <= max(e, t) or row[e].kind != "integer" or row[t].kind != "integer":
            continue
        numerator, denominator = (int(row[i].text.replace(",", "")) for i in (e, t))
        if numerator < 0 or denominator <= 0 or numerator > denominator:
            return True
    return False


def preview(sheet: Sheet, header: int | None) -> list[dict]:
    """The header and the first rows below it, each with its row number. Nothing above the header is hidden."""
    first = [n for n in sorted(sheet.rows) if header is None or n >= header][: PREVIEW + 1]
    above = [n for n in sorted(sheet.rows) if header is not None and n < header][:5]
    return [{"row": n, "cells": [{"cell": f"{get_column_letter(i)}{n}", "text": c.text, "kind": c.kind} for i, c in enumerate(sheet.rows[n], start=1)]}
            for n in above + first]


def describe(book: Workbook, sheet: Sheet, header: int | None) -> dict:
    """What the person sees before choosing: the cells as read, the columns and a suggestion that still needs a yes."""
    header = header if header is not None else find_header(sheet)
    cols = columns(sheet, header) if header is not None else []
    guess = suggest(cols) if cols else {"roles": {r: {"column": None, "confidence": "missing", "candidates": []} for r in ROLES},
                                        "notes": [{"code": "no_header", "message": "No header row was found. Choose the row with the column names."}],
                                        "complete": False}
    if sheet.hidden_rows:
        guess["notes"].append({"code": "hidden_rows", "message": "This sheet has hidden rows. They are read like any other row."})
    if sheet.hidden:
        guess["notes"].append({"code": "hidden_sheet", "message": "This sheet is hidden in the file."})
    if header and book.format == "delimited":
        extra = [n for n, row in sheet.rows.items() if n > header and len(row) > len(sheet.rows[header])]
        if extra:
            guess["notes"].append({"code": "extra_fields", "message":
                f"Line {extra[0]} extends past the header. Check the separators and quote values that contain commas."})
    return {"sheet": sheet.name, "header_row": header, "row_count": len(sheet.rows), "preview": preview(sheet, header),
            "columns": [{"column": c.letter, "heading": c.heading, "kinds": list(c.kinds)} for c in cols], "suggestion": guess}


def check_mapping(mapping: dict[str, str], cols: list[Column]) -> None:
    known = [c.letter for c in cols]
    unknown = [v for v in mapping.values() if v not in known]
    if unknown:
        raise unsupported("That column is not in this sheet.", "unknown_column", choices=known)
    if len(set(mapping.values())) != len(mapping):
        raise unsupported("Each column can only be used once.", "duplicate_mapping")


WHY = {
    "formula": "holds a formula. Formulas are never run here. Paste its result as a value",
    "error": "holds a spreadsheet error",
    "percent": "holds a percentage. Counts are needed, because a rate hides how many records are behind it",
    "decimal": "is not a whole number",
    "date": "holds a date. Type it as text if it is a label",
    "boolean": "holds TRUE or FALSE",
}


def extract(book: Workbook, sheet: Sheet, header: int, mapping: dict[str, str], skip: list[int]) -> tuple[list, dict]:
    """The four mapped columns as checked rows, with the address of every cell. Raises TableError with all problems."""
    cols = columns(sheet, header)
    check_mapping(mapping, cols)
    index = {role: next(i for i, c in enumerate(cols) if c.letter == mapping[role]) for role in ROLES}
    unknown = [n for n in skip if n not in sheet.rows or n <= header]
    if unknown:
        raise unsupported("Rows to leave out must be filled rows below the header.", "bad_skip_row", details={"rows": unknown})
    problems, records, changed = [], [], []
    for number, row in sorted(sheet.rows.items()):
        if number <= header or number in skip:
            continue
        # An extra separator may shift every mapped field after it. In particular,
        # unquoted thousands separators can produce valid-looking but false counts.
        width = len(sheet.rows[header])
        if book.format == "delimited" and len(row) > width:
            problems.append({"line": number, "column": None, "cell": f"{get_column_letter(width + 1)}{number}",
                             "code": "extra_fields", "message": f"Line {number} has {len(row)} columns under {width} headings. "
                             "Quote values that contain commas or add the missing headings."})
            continue
        cells = []
        for role in ROLES:
            cell = row[index[role]] if index[role] < len(row) else Cell("", "blank")
            value = cell.text
            refused = cell.kind in WHY and not (role in ("group", "stratum") and cell.kind in ("decimal", "percent", "boolean"))
            if refused:
                problems.append({"line": number, "column": role, "code": f"{cell.kind}_cell", "message": f"{mapping[role]}{number} {WHY[cell.kind]}."})
            elif role in ("events", "total") and "," in value and cell.kind == "integer":
                changed.append({"cell": f"{mapping[role]}{number}", "from": value, "to": value.replace(",", "")})
                value = value.replace(",", "")
            cells.append(value)
        if not any(p["line"] == number for p in problems):
            records.append((number, cells))
    rows = []
    try:
        rows = check_records(records, complete=not problems)
    except TableError as exc:
        problems += exc.problems
    if problems:
        for p in problems:
            if "cell" not in p:
                p["cell"] = f"{mapping[p['column']]}{p['line']}" if p["line"] and p["column"] else None
        raise TableError(sorted(problems, key=lambda p: (p["line"] is None, p["line"] or 0)))
    origin = {"format": book.format, "file_sha256": book.sha256, "sheet": sheet.name if book.format == "xlsx" else None, "header_row": header,
              "columns": {role: {"letter": mapping[role], "heading": cols[index[role]].heading} for role in ROLES},
              "rows_left_out": sorted(skip), "conversions": changed}
    return rows, origin
