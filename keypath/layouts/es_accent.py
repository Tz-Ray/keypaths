"""es_accent layout: accent-variant selectors (docs/06 §4.1).

Plain letters map to themselves; a digit immediately after a base letter
selects a variant (1-based): á=`a1`, é=`e1`, ü=`u4`, ñ=`n1`, ç=`c1`.
A digit not preceded by a base letter with that variant is illegal.
Note the deliberate cross-layout digit polysemy: `o4` is ö here but ㄟˋ
under zh_daqian.
"""
from __future__ import annotations

import re
from functools import lru_cache

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, cell_rows, own_legends
from keypath.tables import es_accent_at, table_path

LAYOUT_ID = "es_accent"

_PLAIN = re.compile(r"[a-z]")


def _maps() -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    return _maps_at(table_path("es_accent.tsv"))


@lru_cache(maxsize=None)
def _maps_at(path: str) -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """Keyed by the resolved table path (docs/07 §1.6)."""
    variant_by_base_digit: dict[tuple[str, str], str] = {}
    keys_by_variant: dict[str, str] = {}
    for base, digit, variant in es_accent_at(path).rows:
        variant_by_base_digit[(base, digit)] = variant
        keys_by_variant[variant] = base + digit
    return variant_by_base_digit, keys_by_variant


def word_chars() -> frozenset[str]:
    """Characters that form an es word: a-z plus the variant table."""
    _, keys_by_variant = _maps()
    return frozenset("abcdefghijklmnopqrstuvwxyz") | frozenset(keys_by_variant)


def keys_for_word(word: str) -> str:
    """'pingüino' -> 'pingu4ino'."""
    _, keys_by_variant = _maps()
    out: list[str] = []
    for ch in word:
        if _PLAIN.fullmatch(ch):
            out.append(ch)
        elif ch in keys_by_variant:
            out.append(keys_by_variant[ch])
        else:
            raise LayoutError(f"{ch!r} is not typable on {LAYOUT_ID}")
    if not out:
        raise LayoutError("empty word")
    return "".join(out)


def word_for_keys(keys: str) -> str:
    """'an1o' -> 'año'.  A digit selects a variant of the letter before it."""
    variant_by_base_digit, _ = _maps()
    if not keys:
        raise LayoutError(f"empty unit for {LAYOUT_ID}")
    out: list[str] = []
    prev_was_digit = False
    for i, ch in enumerate(keys):
        if _PLAIN.fullmatch(ch):
            out.append(ch)
            prev_was_digit = False
        elif ch.isdigit():
            if i == 0 or prev_was_digit:
                raise LayoutError(f"digit {ch!r} has no base letter in unit {keys!r}")
            variant = variant_by_base_digit.get((keys[i - 1], ch))
            if variant is None:
                raise LayoutError(
                    f"no variant {ch!r} for base {keys[i - 1]!r} in unit {keys!r}"
                )
            out[-1] = variant
            prev_was_digit = True
        else:
            raise LayoutError(f"key {ch!r} is not on layout {LAYOUT_ID}")
    return "".join(out)


# ============================================================ keyboard map

TABLE_FILE = "es_accent.tsv"


def keyboard_map() -> list[str]:
    """The accent-selector picture (docs/07 §8): each base letter's
    variants as `keys variant`, in table order, plus worked examples
    computed from the table."""
    variant_by_base_digit, _ = _maps()
    groups: dict[str, list[str]] = {}
    for (base, digit), variant in variant_by_base_digit.items():
        groups.setdefault(base, []).append(f"{base}{digit} {variant}")
    return [
        f"plain a-z type themselves; a digit right after a base letter "
        f"selects its variant ({TABLE_FILE}):",
        *cell_rows(groups.values(), indent="  "),
        f"e.g. pingüino = {keys_for_word('pingüino')}, año = "
        f"{keys_for_word('año')}, canción = {keys_for_word('canción')}; "
        "one unit per word",
    ]


# docs/06 §4.1, 07 §4: the keys this layout types (a-z, variant digits 1-6).
KEYS = "abcdefghijklmnopqrstuvwxyz123456"


def legends() -> dict[str, str]:
    """docs/10 §8.4: every key is its own legend (a digit picks a variant
    only after a letter, so alone it means nothing more)."""
    return own_legends(KEYS)


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Spanish accent selectors (a digit after a letter picks its variant)",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
