"""Files from strangers: reading, column suggestions and refusals, each with the address of the cell."""

import datetime
import io
import zipfile

import pytest
from app_helpers import META
from openpyxl import Workbook
from rowproof import imports
from rowproof.errors import RowproofError
from rowproof.snapshots import SnapshotMetadata, TableError, custom_dataset, dataset_from_rows

ROWS = [["North", "Peak", 6, 10], ["North", "Offpeak", 81, 90], ["South", "Peak", 63, 90], ["South", "Offpeak", 10, 10]]
EASY = {"group": "A", "stratum": "B", "events": "C", "total": "D"}


def xlsx(*sheets, change=None):
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets:
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    if change:
        change(book)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def sheet_of(data, name=None):
    book = imports.read_file(data)
    return book, book.sheet(name)


def take(data, header=1, mapping=EASY, skip=(), name=None):
    book, sheet = sheet_of(data, name)
    return imports.extract(book, sheet, header, mapping, list(skip))


def guess(data, name=None):
    book, sheet = sheet_of(data, name)
    return imports.describe(book, sheet, None)


def problems(data, **kw):
    with pytest.raises(TableError) as err:
        take(data, **kw)
    return [(p["code"], p.get("cell")) for p in err.value.problems]


def refusal(data):
    with pytest.raises(RowproofError) as err:
        imports.read_file(data)
    return err.value.code


def test_reordered_columns_give_the_same_table_as_pasting():
    text = "Trips,Day part,On time,Line\n10,Peak,6,North\n90,Offpeak,81,North\n90,Peak,63,South\n10,Offpeak,10,South\n"
    rows, origin = take(text.encode(), mapping={"group": "D", "stratum": "B", "events": "C", "total": "A"})
    meta = SnapshotMetadata(**META)
    pasted = custom_dataset("group,stratum,events,total\n" + "".join(f"{r[0]},{r[1]},{r[2]},{r[3]}\n" for r in ROWS), meta)
    made = dataset_from_rows(rows, meta, origin)
    assert made.csv_bytes == pasted.csv_bytes and "imported" not in pasted.manifest.dump()
    assert made.manifest.imported["cells"]["r01"] == {"group": "D3", "stratum": "B3", "events": "C3", "total": "A3"}


def test_blank_rows_titles_quoted_commas_and_multiline_cells_keep_their_line_numbers():
    text = 'Weekly report\n\ngroup,stratum,events,total\n"Smith, Jones",Peak,6,10\n\n"Smith, Jones","Off\npeak",81,90\nSouth,Peak,63,90\n'
    book, sheet = sheet_of(text.encode())
    assert imports.find_header(sheet) == 3
    assert sheet.rows[4][0].text == "Smith, Jones" and 5 not in sheet.rows and sheet.rows[6][1].kind == "text" and 8 in sheet.rows
    assert ("bad_label", "B6") in problems(text.encode(), header=3)


def test_multiple_sheets_hidden_sheets_and_unknown_names():
    def hide(book):
        book["Notes"].sheet_state = "hidden"
        book["Data"].row_dimensions[3].hidden = True
    data = xlsx(("Notes", [["see the other sheet"]]), ("Data", [["group", "stratum", "events", "total"], *ROWS]), ("Other", [["x"]]), change=hide)
    book = imports.read_file(data)
    assert [(s.name, s.hidden) for s in book.sheets] == [("Notes", True), ("Data", False), ("Other", False)]
    view = guess(data)
    assert view["sheet"] == "Data" and view["suggestion"]["complete"] and {n["code"] for n in view["suggestion"]["notes"]} == {"hidden_rows"}
    with pytest.raises(RowproofError) as err:
        book.sheet("Missing")
    assert err.value.code == "unknown_sheet" and err.value.choices == ["Notes", "Data", "Other"]
    assert take(data, name="Data")[1]["sheet"] == "Data"


def test_percentages_without_counts_cannot_be_mapped():
    view = guess(b"airline,airport,delay rate,share\nA,X,10%,0.5\nA,Y,20%,0.5\nB,X,30%,0.5\nB,Y,12%,0.5\n")
    note = next(n for n in view["suggestion"]["notes"] if n["code"] == "no_counts")
    assert "C, D looks like a rate" in note["message"] and not view["suggestion"]["complete"]
    assert view["suggestion"]["roles"]["events"]["column"] is None


def test_a_count_that_could_be_events_or_total_is_left_open():
    view = guess(b"campaign,audience,customers,orders\nA,New,20,2\nA,Old,100,90\nB,New,100,15\nB,Old,20,19\n")
    roles = view["suggestion"]["roles"]
    assert roles["group"]["column"] == "A" and roles["stratum"]["column"] == "B"
    for role in ("events", "total"):
        assert roles[role] == {"column": None, "confidence": "ambiguous", "candidates": ["C", "D"]}
    assert {"ambiguous_events", "ambiguous_total"} <= {n["code"] for n in view["suggestion"]["notes"]}


def test_common_headings_are_suggested():
    view = guess(b"Carrier,Origin airport,Delayed,Flights\nA,X,1,10\nA,Y,2,20\nB,X,3,30\nB,Y,4,40\n")
    assert {k: v["column"] for k, v in view["suggestion"]["roles"].items()} == EASY
    assert {v["confidence"] for v in view["suggestion"]["roles"].values()} == {"likely"}


def test_refused_cells_are_listed_with_their_address():
    rows = [["group", "stratum", "events", "total"], ["North", "Peak", "=2+4", 10], ["North", "Offpeak", 81.5, 90],
            ["South", "Peak", datetime.date(2026, 1, 2), 90], ["South", "Offpeak", True, 10], ["South", "Late", None, 10]]

    def style(book):
        book["S"]["D3"] = 0.9
        book["S"]["D3"].number_format = "0%"
    assert problems(xlsx(("S", rows), change=style)) == [
        ("formula_cell", "C2"), ("decimal_cell", "C3"), ("percent_cell", "D3"), ("date_cell", "C4"), ("boolean_cell", "C5"), ("bad_count", "C6")]


def test_more_events_than_total_names_the_cell_and_can_be_fixed():
    bad = b"group,stratum,events,total\nA,Returning,90,100\nA,New,21,20\nB,Returning,19,20\nB,New,15,100\n"
    assert problems(bad) == [("events_exceed_total", "C3")]
    assert len(take(bad.replace(b"21,20", b"2,20"))[0]) == 4


def test_thousands_separators_are_converted_and_listed():
    rows, origin = take(b'group;stratum;events;total\nA;x;"1,234";"2,000"\nA;y;1;2\nB;x;1;2\nB;y;1;2\n')
    assert rows[0][3:] == (1234, 2000)
    assert origin["conversions"] == [{"cell": "C2", "from": "1,234", "to": "1234"}, {"cell": "D2", "from": "2,000", "to": "2000"}]
    assert problems(b"group;stratum;events;total\nA;x;1,5;20\nA;y;1;2\nB;x;1;2\nB;y;1;2\n") == [("bad_count", "C2")]


def test_total_rows_are_never_dropped_without_being_asked():
    data = b"group,stratum,events,total\nA,x,1,2\nA,y,1,2\nB,x,1,2\nB,y,1,2\nTotal,,4,8\n"
    assert problems(data) == [("bad_label", "B6")]
    rows, origin = take(data, skip=[6])
    assert len(rows) == 4 and origin["rows_left_out"] == [6]
    for skip in ([1], [99]):
        with pytest.raises(RowproofError):
            take(data, skip=skip)


def test_mapping_must_be_four_different_real_columns():
    data = b"group,stratum,events,total\nA,x,1,2\n"
    for mapping, code in [({**EASY, "total": "C"}, "duplicate_mapping"), ({**EASY, "total": "Z"}, "unknown_column")]:
        with pytest.raises(RowproofError) as err:
            take(data, mapping=mapping)
        assert err.value.code == code


def test_files_that_are_not_opened():
    assert refusal(b"") == refusal(b"\n\n,,\n") == "empty_file"
    assert refusal(b"\xff\xfe\x00a") == "bad_encoding"
    assert refusal(b"PK\x03\x04 not a zip") == "unreadable_file"
    assert refusal(b"\xd0\xcf\x11\xe0" + b"0" * 600) == "old_spreadsheet"
    assert refusal(b'a,b\n"unclosed') == "unreadable_file"
    assert refusal((",".join("abcde"[i % 5] for i in range(41)) + "\n").encode()) == "too_many_columns"
    assert refusal(b"a,b\n" * 2001) == "too_many_rows"


def rebuilt(data, change):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            body = change(item.filename, old.read(item))
            if body is not None:
                new.writestr(item.filename, body)
        change("add", new)
    return out.getvalue()


def test_hostile_spreadsheets():
    good = xlsx(("S", [["group", "stratum", "events", "total"], *ROWS]))

    def macro(name, body):
        return body.writestr("xl/vbaProject.bin", b"x") if name == "add" else body

    def bomb(name, body):
        return body.writestr("xl/media/big.xml", b"0" * (imports.MAX_UNPACKED + 1)) if name == "add" else body

    def doctype(name, body):
        return body.replace(b"<worksheet", b'<!DOCTYPE x [<!ENTITY a "b">]><worksheet', 1) if name.startswith("xl/worksheets/") else body if name != "add" else None

    def far(name, body):
        return body.replace(b'r="A2"', b'r="A1048576"') if name.startswith("xl/worksheets/") else body if name != "add" else None

    def swarm(name, body):
        return body.replace(b"</sheetData>", b"<row>" + b"<c/>" * 300_000 + b"</row></sheetData>") if name.startswith("xl/worksheets/") else (
            body if name != "add" else None)

    def missing(name, body):
        return None if name in ("xl/workbook.xml", "add") else body

    def broken(name, body):
        return body[:200] if name.startswith("xl/worksheets/") else body if name != "add" else None

    assert [refusal(rebuilt(good, f)) for f in (macro, bomb, doctype, far, swarm, missing, broken)] == [
        "macros", "too_large_unpacked", "unreadable_file", "sheet_too_large", "sheet_too_large", "unreadable_file", "unreadable_file"]


def test_damaged_files_never_raise_anything_else():
    good = xlsx(("S", [["group", "stratum", "events", "total"], *ROWS]))
    for cut in range(0, len(good), 97):
        for data in (good[:cut], good[:cut] + b"\x00\xff" + good[cut + 2:]):
            try:
                imports.read_file(data)
            except RowproofError as exc:
                assert exc.status == 422
