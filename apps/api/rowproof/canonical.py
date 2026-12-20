"""Canonical serialization, digests and exact number formatting.

Every digest and every displayed number goes through this module, so the same inputs
always give the same bytes.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from fractions import Fraction
from typing import Any


def canonical_json(value: Any) -> bytes:
    """Sorted keys, no whitespace, UTF-8. Floats are refused: exact values travel as strings."""

    def refuse_floats(node: Any) -> None:
        if isinstance(node, float):
            raise TypeError("floats are not allowed in canonical JSON")
        if isinstance(node, dict):
            for child in node.values():
                refuse_floats(child)
        elif isinstance(node, (list, tuple)):
            for child in node:
                refuse_floats(child)

    refuse_floats(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    return sha256_hex(canonical_json(value))


def fixed(value: Fraction, decimals: int) -> str:
    """Decimal round-half-up (away from zero for negatives) to a fixed number of places."""
    scaled = abs(value) * 10**decimals
    units = (2 * scaled.numerator + scaled.denominator) // (2 * scaled.denominator)
    digits = str(units).rjust(decimals + 1, "0")
    text = f"{digits[:-decimals]}.{digits[-decimals:]}" if decimals else digits
    return f"-{text}" if value < 0 and units else text


def decimals_for(values: Iterable[Fraction], *, keep_nonzero: bool = False, start: int = 2) -> int:
    """Fewest decimals (from `start`) at which different values do not print the same.

    With keep_nonzero, a nonzero value also may not print as zero. This stops a small real
    difference from looking like a tie.
    """
    distinct = set(values)
    if keep_nonzero:
        distinct.add(Fraction(0))
    # Distinct rational values have positive separation. A fixed precision cap can
    # hide a real difference even on valid tables with two billion records.
    places = start
    while len({fixed(v, places) for v in distinct}) < len(distinct):
        places += 1
    return places


def grouped(value: int) -> str:
    return f"{value:,}"


NUMBER_WORDS = (
    "zero one two three four five six seven eight nine ten eleven twelve".split()
)


def number_word(value: int) -> str:
    return NUMBER_WORDS[value] if 0 <= value < len(NUMBER_WORDS) else str(value)
