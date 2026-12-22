"""Cangjie (倉頡) shape codes (docs/10 §4.1, M13).

A unit is one character's Cangjie code: 1-5 letters `a`-`y`, typed as
written (Unihan kCangjie, lowercased; `tables/zh_cangjie.tsv`).  `z` is
unused, and no character's code is `x` alone.  This module checks a unit's
shape; whether a well-shaped unit is a code of the table is the keystroke
edge's check (keypath.edges.zh_shape), as zh_pinyin's syllable check is.

The keyboard picture (`INFO`, docs/10 §4.1) is the radical legend: each
letter's radical, where every legend except X is a character whose code is
that single letter, and X 難 is the conventional difficult-character key.
`radicals(code)` renders a code with them (the reading line's `romanize`;
display only).
"""
from __future__ import annotations

from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, keyboard_grid
from keypath.tables import table_path
from keypath.tables import zh_cangjie as _table

LAYOUT_ID = "zh_cangjie"
TABLE_FILE = "zh_cangjie.tsv"
TITLE = "Cangjie codes as in Unihan kCangjie (Unicode 18.0.0)"

# The 25 keys a code is made of; `z` is unused (docs/10 §3.1 alphabet a-y).
LETTERS = "abcdefghijklmnopqrstuvwxy"
MAX_LETTERS = 5

# docs/10 §4.1: the radical legend, in key order.
RADICALS: Mapping[str, str] = MappingProxyType(dict(zip(
    LETTERS, "日月金木水火土竹戈十大中一弓人心手口尸廿山女田難卜", strict=True
)))
LEGEND = " ".join(f"{key.upper()}{radical}" for key, radical in RADICALS.items())

DIFFICULT_KEY = "x"   # 難: no character's code is `x` alone


def check_shape(keys: str, *, max_letters: int, layout: str) -> str:
    """`keys` if it is 1..max_letters letters a-y, else LayoutError."""
    if not keys:
        raise LayoutError("empty keystroke unit")
    for ch in keys:
        if ch not in RADICALS:
            raise LayoutError(
                f"key {ch!r} in unit {keys!r} is not a shape key on layout {layout} "
                "(a-y; z is unused)"
            )
    if len(keys) > max_letters:
        raise LayoutError(
            f"unit {keys!r} has {len(keys)} letters; a code on layout {layout} has "
            f"1-{max_letters}"
        )
    return keys


def keys_for_code(code: str) -> str:
    """A Cangjie code is typed as written: 'ab' -> 'ab'."""
    return check_shape(code, max_letters=MAX_LETTERS, layout=LAYOUT_ID)


def code_for_keys(keys: str) -> str:
    """'ab' -> 'ab', after the shape check (1-5 letters a-y)."""
    return check_shape(keys, max_letters=MAX_LETTERS, layout=LAYOUT_ID)


def radicals(code: str) -> str:
    """'ab' -> '日月' (display only: `keypath lookup`'s reading line)."""
    return "".join(RADICALS.get(ch, "?") for ch in code)


# ============================================================ keyboard map

def legend_lines() -> list[str]:
    """The legend line and the radicals on the US grid (shared with Quick)."""
    return [
        LEGEND,
        *keyboard_grid(dict(RADICALS)),
        f"{DIFFICULT_KEY} {RADICALS[DIFFICULT_KEY]} is the difficult-character key "
        f"(no character's code is {DIFFICULT_KEY} alone); z is unused",
    ]


def missing_table_note() -> str | None:
    """A note when the tables root has no zh_cangjie.tsv (an older table
    set), else None."""
    if Path(table_path(TABLE_FILE)).is_file():
        return None
    return (f"no codes: {TABLE_FILE} is not under this tables root (an older "
            "table set), so this layout cannot be used here")


def keyboard_map() -> list[str]:
    """The zh_cangjie picture (docs/10 §4.1): the radical legend, then the
    unit shape with the code counts read from zh_cangjie.tsv."""
    lines = legend_lines()
    note = missing_table_note()
    if note is not None:
        return [*lines, f"unit: one character's code, 1-{MAX_LETTERS} letters a-y", note]
    by_code = _table().candidates_by_code
    characters = sum(len(chars) for chars in by_code.values())
    return [
        *lines,
        f"unit: one character's code, 1-{MAX_LETTERS} letters a-y, typed as written "
        f"({TABLE_FILE}: {len(by_code):,} codes for {characters:,} characters)",
        "a code's candidates are its characters in table order; the key's index picks one",
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4: each key's radical of §4.1, `x` the difficult-character
    key 難; `z` is unused, so the layout lacks it."""
    return dict(RADICALS)


INFO = LayoutInfo(id=LAYOUT_ID, title=TITLE, keyboard_map=keyboard_map,
                  legends=Legends(legends))
