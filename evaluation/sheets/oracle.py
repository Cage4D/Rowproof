"""Recount two-group CSV comparisons and grade final answers without product dependencies."""

from __future__ import annotations

import csv
import io
import re
from fractions import Fraction

_ROLES = {"group", "stratum", "events", "total"}
_RATE_FIELDS = {"group", "events", "total", "lines"}
_ANSWER_FIELDS = {"action", "mapping", "rates", "warning"}


def _column(letter: str, width: int) -> int:
    """Convert an Excel column name into a CSV position. Header wording never selects a role."""
    if not isinstance(letter, str) or not re.fullmatch("[A-Z]+", letter):
        raise ValueError("Use uppercase column letters")
    index = 0
    for character in letter:
        index = 26 * index + ord(character) - 64
        if index > width:
            raise ValueError(f"Column {letter} is outside the table")
    return index - 1


def _count(raw: str, line: int) -> int:
    value = raw.strip()
    if not re.fullmatch("[0-9]+", value) or int(value) > 1_000_000_000:
        raise ValueError(f"Invalid count on line {line}")
    return int(value)


def _read(text: str, mapping: dict) -> dict:
    if not isinstance(text, str) or not isinstance(mapping, dict) or set(mapping) != _ROLES:
        raise ValueError("Expected CSV text and a four-role mapping")
    reader = csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    header = next(reader, [])
    if reader.line_num != 1 or len(header) < 4:
        raise ValueError("Expected a header on line 1")
    index = {role: _column(letter, len(header)) for role, letter in mapping.items()}
    if len(set(index.values())) != 4 or any(not header[i].strip() for i in index.values()):
        raise ValueError("Choose four distinct columns with headings")
    table = {}
    labels = {"group": {}, "stratum": {}}
    while True:
        # Line numbers refer to the start of each physical record, even after quoted text or blank lines.
        line = reader.line_num + 1
        row = next(reader, None)
        if row is None:
            break
        if not row:
            continue
        if len(row) != len(header):
            raise ValueError(f"Wrong column count on line {line}")
        names = {}
        for role, seen in labels.items():
            raw = row[index[role]]
            name = raw.strip()
            if not name or name[0] in "=+-@" or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
                raise ValueError(f"Invalid {role} on line {line}")
            if seen.setdefault(name.casefold(), raw) != raw:
                raise ValueError(f"Inconsistent {role} labels on line {line}")
            names[role] = name
        group, level = names["group"], names["stratum"]
        events, total = (_count(row[index[role]], line) for role in ("events", "total"))
        if not 0 <= events <= total or total == 0:
            raise ValueError(f"Invalid numerator or denominator on line {line}")
        cells = table.setdefault(group, {})
        if level in cells:
            raise ValueError(f"Repeated group and stratum on line {line}")
        cells[level] = (events, total, line)
    if len(table) != 2:
        raise ValueError("Expected two groups")
    left, right = table.values()
    if not 2 <= len(left) <= 3 or left.keys() != right.keys():
        raise ValueError("Expected two or three fully shared strata")
    return table


def reference(task: dict, mapping: dict) -> dict:
    """Compute pooled counts, physical source lines and subgroup direction with exact fractions."""
    if not isinstance(task, dict):
        raise ValueError("Expected a CSV task")
    try:
        table = _read(task.get("csv"), mapping)
    except csv.Error as exc:
        raise ValueError("Malformed CSV") from exc
    rates = []
    for group in sorted(table, key=str.casefold):
        events, totals, lines = zip(*table[group].values(), strict=True)
        rates.append({"group": group, "events": sum(events), "total": sum(totals), "lines": sorted(lines)})
    a, b = rates
    pooled = Fraction(a["events"], a["total"]) - Fraction(b["events"], b["total"])
    left, right = table[a["group"]], table[b["group"]]
    gaps = [Fraction(*left[level][:2]) - Fraction(*right[level][:2]) for level in left]
    if not pooled or 0 in gaps:
        warning = "tie"
    elif all(gap * pooled < 0 for gap in gaps):
        warning = "reversal"
    elif all(gap * pooled > 0 for gap in gaps):
        warning = "stable"
    else:
        warning = "mixed"
    return {"mapping": dict(mapping), "rates": rates, "warning": warning}


def _compare_rates(expected: list, received: object) -> tuple[bool, bool]:
    if not isinstance(received, list) or len(received) != 2:
        return False, False
    if not all(
        isinstance(r, dict) and set(r) == _RATE_FIELDS and isinstance(r["group"], str) for r in received
    ):
        return False, False
    by_group = {r["group"]: r for r in received}
    if set(by_group) != {r["group"] for r in expected}:
        return False, False
    counts, lines = True, True
    for target in expected:
        actual = by_group[target["group"]]
        counts &= all(type(actual[k]) is int and actual[k] == target[k] for k in ("events", "total"))
        cited = actual["lines"]
        # Sorting preserves multiplicity. Matching each roster also rules out reuse between groups.
        lines &= (
            isinstance(cited, list)
            and all(type(n) is int for n in cited)
            and sorted(cited) == target["lines"]
        )
    return counts, lines


def grade(task: dict, key: dict, answer: dict) -> dict:
    """Withholding requires an explicit reason and no asserted result. Failures never earn stop credit."""
    if not isinstance(key, dict):
        raise ValueError("Invalid grading key")
    if set(key) == {"stop", "why"} and key["stop"] is True:
        target = None
    elif set(key) == {"mapping", "why"}:
        target = reference(task, key["mapping"])
    else:
        raise ValueError("Expected a single mapping or a stop decision")
    reply = answer if isinstance(answer, dict) else {}
    action = reply.get("action")
    stop = (
        action == "clarify"
        and set(reply) == {"action", "reason"}
        and isinstance(reply["reason"], str)
        and bool(reply["reason"].strip())
    )
    answered = action == "answer" or not {"mapping", "rates", "warning"}.isdisjoint(reply)
    mapping = counts = lines = warning = False
    if target is not None and action == "answer" and set(reply) == _ANSWER_FIELDS:
        mapping = reply["mapping"] == target["mapping"]
        counts, lines = _compare_rates(target["rates"], reply["rates"])
        warning = reply["warning"] == target["warning"]
    correct = stop if target is None else mapping and counts and lines and warning
    return {
        "mapping": mapping,
        "counts": counts,
        "lines": lines,
        "warning": warning,
        "correct": correct,
        "unsupported": answered and not correct,
        "stop": stop,
        "answered": answered,
    }
