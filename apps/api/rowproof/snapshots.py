"""The pasted table: four columns, strict rules, and an error that names the line for every problem."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from typing import Annotated

from pydantic import Field, field_validator

from .canonical import sha256_hex
from .registry import Dataset, Manifest, build_dataset
from .schemas import Strict

HEADER = ["group", "stratum", "events", "total"]
MAX_LABEL = 60
MAX_COUNT = 1_000_000_000
FORMULA_PREFIXES = "=+-@\uff1d\uff0b\uff0d\uff20"  # ASCII and full-width
CUSTOM_ID = "custom"


def unsafe_label(text: str) -> str | None:
    """Why a label cannot be accepted, or None."""
    if not text:
        return "is empty"
    if len(text) > MAX_LABEL:
        return f"is longer than {MAX_LABEL} characters"
    if any(unicodedata.category(c).startswith("C") for c in text):
        return "contains a control or invisible character"
    if text[0] in FORMULA_PREFIXES:
        return "starts with a character that spreadsheets treat as a formula"
    return None


class SnapshotMetadata(Strict):
    event_label: Annotated[str, Field(description="What the events column counts, for example on-time services")]
    total_label: Annotated[str, Field(description="What the total column counts, for example services")] = "records"
    group_label: str = "group"
    stratum_label: Annotated[str, Field(description="What each stratum is, for example time period")]
    source_note: Annotated[str, Field(max_length=300, description="Shown as plain text. Links are never followed")]
    period: str
    higher_is_better: bool | None = None
    rate_label: Annotated[str | None, Field(description="What to call events out of total, for example renewal rate")] = None

    @field_validator("event_label", "total_label", "group_label", "stratum_label", "period", "rate_label")
    @classmethod
    def _label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = unicodedata.normalize("NFC", value).strip()
        problem = unsafe_label(value)
        if problem:
            raise ValueError(problem)
        return value

    @field_validator("source_note")
    @classmethod
    def _note(cls, value: str) -> str:
        value = unicodedata.normalize("NFC", value).strip()
        if not value or any(unicodedata.category(c).startswith("C") for c in value):
            raise ValueError("must be one line of plain text")
        return value


class TableError(Exception):
    def __init__(self, problems: list[dict]) -> None:
        super().__init__("invalid table")
        self.problems = problems


def _plural(noun: str) -> str:
    if re.search(r"[^aeiou]y$", noun):
        return noun[:-1] + "ies"
    return noun + ("es" if re.search(r"(s|x|z|ch|sh)$", noun) else "s")


def parse_table(text: str) -> list[tuple[int, str, str, int, int]]:
    """Return (line, group, stratum, events, total) rows, or raise TableError listing every problem."""
    problems: list[dict] = []

    def report(line: int | None, column: str | None, code: str, message: str) -> None:
        problems.append({"line": line, "column": column, "code": code, "message": message})

    text = text.removeprefix("\ufeff")
    delimiter = "\t" if "\t" in text.split("\n", 1)[0] else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    records: list[tuple[int, list[str]]] = []
    try:
        line = 1
        for record in reader:
            if any(cell.strip() for cell in record):
                records.append((line, [unicodedata.normalize("NFC", c).strip() for c in record]))
            line = reader.line_num + 1
    except csv.Error as exc:
        report(reader.line_num, None, "unreadable", f"This line could not be read: {exc}.")
        raise TableError(problems) from exc
    if not records or records[0][1] != HEADER:
        report(records[0][0] if records else 1, None, "bad_header", "The first line must be exactly: group, stratum, events, total.")
        raise TableError(problems)

    return check_records(records[1:])


def check_records(records: list[tuple[int, list[str]]], *, complete: bool = True) -> list[tuple[int, str, str, int, int]]:
    """Check (line, cells) records. `complete` is False when some rows already failed, so gaps would mislead."""
    problems: list[dict] = []

    def report(line: int | None, column: str | None, code: str, message: str) -> None:
        problems.append({"line": line, "column": column, "code": code, "message": message})

    rows: list[tuple[int, str, str, int, int]] = []
    for line, cells in records:
        if len(cells) != 4:
            report(line, None, "wrong_columns", f"Expected 4 columns but found {len(cells)}.")
            continue
        ok = True
        for column, value in zip(HEADER[:2], cells[:2], strict=True):
            problem = unsafe_label(value)
            if problem:
                report(line, column, "bad_label", f"The {column} label {problem}.")
                ok = False
        counts = []
        for column, value in zip(HEADER[2:], cells[2:], strict=True):
            if not re.fullmatch(r"0|[1-9][0-9]{0,9}", value) or int(value) > MAX_COUNT:
                report(line, column, "bad_count", f"{column} must be a whole number from 0 to 1,000,000,000, without separators.")
                ok = False
            else:
                counts.append(int(value))
        if len(counts) == 2:
            if counts[1] == 0:
                report(line, "total", "zero_total", "total must be greater than zero.")
                ok = False
            elif counts[0] > counts[1]:
                report(line, "events", "events_exceed_total", f"events ({counts[0]}) cannot be larger than total ({counts[1]}).")
                ok = False
        if ok:
            rows.append((line, cells[0], cells[1], counts[0], counts[1]))

    # Labels that differ only by case would silently split one group into two.
    for index, column in ((1, "group"), (2, "stratum")):
        spellings: dict[str, dict[str, int]] = {}
        for row in rows:
            spellings.setdefault(str(row[index]).casefold(), {}).setdefault(str(row[index]), row[0])
        for variants in spellings.values():
            for spelling, line in list(variants.items())[1:]:
                report(line, column, "ambiguous_label", f"\u201c{spelling}\u201d differs from \u201c{next(iter(variants))}\u201d only in letter case.")
    seen: dict[tuple[str, str], int] = {}
    for line, group, stratum, *_ in rows:
        key = (group.casefold(), stratum.casefold())
        if key in seen:
            report(line, None, "duplicate_pair", f"{group} / {stratum} already appears on line {seen[key]}.")
        seen.setdefault(key, line)
    if not problems and complete:
        groups, strata = sorted({r[1] for r in rows}), sorted({r[2] for r in rows})
        if len(groups) != 2:
            report(None, "group", "group_count", f"Use exactly two groups. Found {len(groups)}.")
        if not 2 <= len(strata) <= 12:
            report(None, "stratum", "stratum_count", f"Use between 2 and 12 strata. Found {len(strata)}.")
        if not problems:
            for group in groups:
                for stratum in strata:
                    if (group.casefold(), stratum.casefold()) not in seen:
                        report(None, "stratum", "missing_pair", f"{group} has no row for {stratum}.")
    if problems:
        raise TableError(sorted(problems, key=lambda p: (p["line"] is None, p["line"] or 0)))
    return rows


def custom_dataset(table: str, meta: SnapshotMetadata) -> Dataset:
    return dataset_from_rows(parse_table(table), meta)


def dataset_from_rows(rows: list[tuple[int, str, str, int, int]], meta: SnapshotMetadata, imported: dict | None = None) -> Dataset:
    rows = sorted(rows, key=lambda r: (r[1].casefold(), r[2].casefold()))
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["row_id", *HEADER])
    line_map = {}
    for number, (line, group, stratum, events, total) in enumerate(rows, start=1):
        writer.writerow([f"r{number:02d}", group, stratum, events, total])
        line_map[f"r{number:02d}"] = line
    data = buffer.getvalue().encode("utf-8")

    if imported:
        letters = {role: c["letter"] for role, c in imported["columns"].items()}
        imported = {**imported, "cells": {i: {role: f"{x}{n}" for role, x in letters.items()} for i, n in line_map.items()}}

    def categories(index: int, prefix: str) -> list[dict]:
        labels = sorted({str(r[index]) for r in rows}, key=str.casefold)
        return [{"value": v, "key": f"{prefix}{i:02d}", "label": v} for i, v in enumerate(labels, start=1)]

    event, total = meta.event_label, meta.total_label
    better = None if meta.higher_is_better is None else "higher" if meta.higher_is_better else "lower"
    concepts = [{"terms": [event, "events", "event"], "rate": "event_rate", "count": "event_count"}]
    if meta.rate_label and meta.rate_label.lower() != event.lower():
        concepts[0]["terms"].append(meta.rate_label)
    if re.search(r"\bon[- ]time\b", event.lower()):
        concepts.append({"terms": ["punctual", "punctuality"], "rate": "event_rate", "count": None})
    manifest = Manifest.model_validate({
        "schema_version": 1, "dataset_id": CUSTOM_ID, "version": "1", "origin": "user_supplied",
        "title": "Imported table" if imported else "Pasted table", "publisher": "Supplied by the user and not verified",
        "sources": [{"label": meta.source_note}], "source_period": meta.period, "retrieved": None,
        "redistribution_basis": "Supplied by the user. Check your right to share it before publishing.",
        "grain": f"One record per {meta.group_label} and {meta.stratum_label}. Each record is an aggregate count.",
        "row_id_column": "row_id", "represented_unit": total,
        "group": {"column": "group", "noun": meta.group_label, "noun_plural": _plural(meta.group_label), "categories": categories(1, "g")},
        "stratum": {"column": "stratum", "noun": meta.stratum_label, "noun_plural": _plural(meta.stratum_label),
                    "preposition": "in", "categories": categories(2, "s")},
        "columns": {"events": {"type": "count", "unit": total, "description": event},
                    "total": {"type": "count", "unit": total, "description": total}},
        "metrics": {
            "event_rate": {"kind": "rate", "label": meta.rate_label or f"rate of {event}", "events": ["events"], "eligible": ["total"],
                           "desirable": better, "numerator": event, "denominator": total},
            "event_count": {"kind": "count", "label": event, "events": ["events"], "eligible": [], "desirable": better,
                            "numerator": event, "denominator": None},
            "total_count": {"kind": "count", "label": total, "events": ["total"], "eligible": [], "desirable": None,
                            "numerator": total, "denominator": None},
        },
        "concepts": [*concepts, {"terms": [total], "rate": None, "count": "total_count"}],
        "period_tokens": re.findall(r"\b(?:1[5-9]|20)\d\d\b", meta.period),
        "null_rules": "Every cell is required. Nothing is imputed.",
        "caveats": ["This table was supplied by a user. Rowproof has not verified it.",
                    "Observed differences do not show why they occurred."],
        "examples": [], "suggested_objection": "Could it still hold if both groups had the same mix?",
        "csv_header": ["row_id", *HEADER], "csv_sha256": sha256_hex(data),
        "imported": imported, "row_count": len(rows), "represented_count": sum(r[4] for r in rows),
    })
    return build_dataset(manifest, data, line_map)
