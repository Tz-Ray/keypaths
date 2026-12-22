"""Cantonese Jyutping with tone numbers (docs/10 §4.4, M16).

A unit is one character's Jyutping reading as written (Unihan kCantonese,
`tables/zh_jyutping.tsv`, one reading per character): 1-6 letters `a`-`z`,
then one tone digit `1`-`6`.  Every unit ends in its tone digit and no
other digit occurs, so units are self-delimiting.  This module checks a
unit's shape; whether a well-shaped unit is a reading of the table is the
keystroke edge's check (keypath.edges.zh_jyutping), as zh_pinyin's
syllable check is.

The keyboard picture (`INFO`) states the unit shape and the six tones and
reads its counts and examples from the table.  Every key is its own legend
(docs/10 §8.4: "Jyutping digits ... is its own legend").
"""
from __future__ import annotations

from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, own_legends
from keypath.tables import table_path
from keypath.tables import zh_jyutping as _table

LAYOUT_ID = "zh_jyutping"
TABLE_FILE = "zh_jyutping.tsv"
TITLE = "Cantonese Jyutping with tone numbers 1-6 (Unihan kCantonese, Unicode 18.0.0)"

LETTERS = "abcdefghijklmnopqrstuvwxyz"
TONE_DIGITS = "123456"
MAX_LETTERS = 6
# docs/10 §3.1: a-z 1-6
ALPHABET = frozenset(LETTERS + TONE_DIGITS)

# The six Cantonese tones Jyutping numbers (the keyboard picture's names).
TONE_NAMES: Mapping[str, str] = MappingProxyType({
    "1": "high level", "2": "high rising", "3": "mid level",
    "4": "low falling", "5": "low rising", "6": "low level",
})
# Characters the picture shows with their readings (read from the table).
_EXAMPLES = "你好香港廣東話"


def check_shape(keys: str) -> str:
    """`keys` if it is 1-6 letters a-z then one tone digit 1-6, else
    LayoutError naming the rule it breaks."""
    if not keys:
        raise LayoutError("empty keystroke unit")
    digit, letters = keys[-1], keys[:-1]
    if digit not in TONE_DIGITS:
        raise LayoutError(f"unit {keys!r} does not end in a tone digit 1-6")
    if not letters:
        raise LayoutError(f"unit {keys!r} is a bare tone digit")
    for ch in letters:
        if ch not in LETTERS:
            raise LayoutError(
                f"key {ch!r} in unit {keys!r}: a Jyutping syllable is letters a-z, and "
                "one tone digit 1-6 ends the unit"
            )
    if len(letters) > MAX_LETTERS:
        raise LayoutError(
            f"unit {keys!r} has {len(letters)} letters; a Jyutping syllable has "
            f"1-{MAX_LETTERS}"
        )
    return keys


def keys_for_reading(reading: str) -> str:
    """A Jyutping reading is typed as written: 'nei5' -> 'nei5'."""
    return check_shape(reading)


def reading_for_keys(keys: str) -> str:
    """'nei5' -> 'nei5', after the shape check; whether it is a reading of
    the table is the keystroke edge's check."""
    return check_shape(keys)


# ============================================================ keyboard map

def rule_lines() -> list[str]:
    """The unit shape and the tones (drawn with or without the table)."""
    tones = " · ".join(f"{digit} {name}" for digit, name in TONE_NAMES.items())
    return [
        f"unit: one character's Jyutping reading as written — 1-{MAX_LETTERS} letters a-z, "
        "then its tone digit 1-6; every unit ends in a digit",
        f"tones: {tones}",
    ]


def keyboard_map() -> list[str]:
    """The zh_jyutping picture: the unit shape and tones, then the counts
    and example readings read from zh_jyutping.tsv (a note instead when the
    tables root has no such table: an older table set)."""
    lines = rule_lines()
    if not Path(table_path(TABLE_FILE)).is_file():
        return [*lines, f"no readings: {TABLE_FILE} is not under this tables root (an older "
                        "table set), so this layout cannot be used here"]
    table = _table()
    characters = sum(len(chars) for chars in table.candidates_by_reading.values())
    examples = " · ".join(f"{char} {table.reading_by_char.get(char, '?')}" for char in _EXAMPLES)
    return [
        *lines,
        f"{TABLE_FILE}: {len(table.candidates_by_reading):,} readings for {characters:,} "
        "characters (Unihan kCantonese, one reading per character)",
        f"e.g. {examples}",
        "a reading's candidates are its characters in table order; the key's index picks one",
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4: every key — the letters and the tone digits 1-6 — is
    its own legend."""
    return own_legends(ALPHABET)


INFO = LayoutInfo(id=LAYOUT_ID, title=TITLE, keyboard_map=keyboard_map,
                  legends=Legends(legends))
