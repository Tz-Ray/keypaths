"""Quick (速成) codes (docs/10 §4.2, M13).

Quick has no table: a character's Quick code is its Cangjie code
(`tables/zh_cangjie.tsv`) if that has at most 2 letters, else the code's
first and last letters (`keypath.tables.quick_code`).  A unit is one
character's Quick code, 1-2 letters `a`-`y`, typed as written; the keys and
radicals are Cangjie's (keypath.layouts.zh_cangjie).
"""
from __future__ import annotations

from keypath.layouts import zh_cangjie
from keypath.layouts.keyboard import LayoutInfo, Legends
from keypath.tables import quick_code
from keypath.tables import zh_quick as _table

LAYOUT_ID = "zh_quick"
TABLE_FILE = zh_cangjie.TABLE_FILE   # Quick's codes derive from it
TITLE = "Quick (速成): the first and last Cangjie letters"
MAX_LETTERS = 2

radicals = zh_cangjie.radicals

__all__ = [
    "INFO", "LAYOUT_ID", "MAX_LETTERS", "TABLE_FILE", "TITLE", "code_for_keys",
    "keyboard_map", "keys_for_code", "quick_code", "radicals",
]


def keys_for_code(code: str) -> str:
    """A Quick code is typed as written: 'of' -> 'of'."""
    return zh_cangjie.check_shape(code, max_letters=MAX_LETTERS, layout=LAYOUT_ID)


def code_for_keys(keys: str) -> str:
    """'of' -> 'of', after the shape check (1-2 letters a-y)."""
    return zh_cangjie.check_shape(keys, max_letters=MAX_LETTERS, layout=LAYOUT_ID)


def keyboard_map() -> list[str]:
    """The zh_quick picture (docs/10 §4.2): Cangjie's radical legend, then
    the unit shape with the code counts derived from zh_cangjie.tsv."""
    lines = zh_cangjie.legend_lines()
    rule = ("unit: one character's Quick code — its Cangjie code if that has 1-2 "
            "letters, else the first and last Cangjie letters")
    note = zh_cangjie.missing_table_note()
    if note is not None:
        return [*lines, rule, note]
    by_code = _table().candidates_by_code
    characters = sum(len(chars) for chars in by_code.values())
    return [
        *lines,
        rule,
        f"Quick has no table: {len(by_code):,} codes for {characters:,} characters, "
        f"derived from {TABLE_FILE}",
        "a code's candidates are its characters in zh_cangjie.tsv order; the key's "
        "index picks one",
    ]


INFO = LayoutInfo(id=LAYOUT_ID, title=TITLE, keyboard_map=keyboard_map,
                  legends=Legends(zh_cangjie.legends))   # docs/10 §8.4: Cangjie's radicals
