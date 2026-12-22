"""ЙЦУКЕН Russian layout (docs/07 §7).

The Windows "Russian" layout (KLID 00000419, = macOS "Russian – PC") on
US key positions: each of the 33 letters а-я and ё is one unshifted key —
26 letter keys plus `[` `]` `;` `'` `,` `.` and `` ` `` (ё).  Apple's
default "Russian" layout differs, so pictures and hints say "PC".

A ru word is typed letter by letter (привет = `ghbdtn`).  The 33 letters
map to 33 distinct keys, so the layout is a bijection between ru words and
keystroke strings over those keys: decode is a lookup in the inverse map.
Both maps are built from ru_jcuken.tsv and cached per resolved table path
(07 §1.6).  The builder proves the map; loading re-asserts that it maps
exactly the 33 letters, one key each, injectively, and refuses a table
that breaks it.
"""
from __future__ import annotations

from functools import lru_cache
from types import MappingProxyType
from typing import Mapping

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, keyboard_grid
from keypath.tables import ru_jcuken_at, table_path

LAYOUT_ID = "ru_jcuken"
TABLE_FILE = "ru_jcuken.tsv"

# а-я (U+0430-U+044F) and ё (U+0451, outside а-я)
LETTERS: frozenset[str] = frozenset(
    [chr(cp) for cp in range(0x0430, 0x0450)] + ["ё"]
)
# docs/07 §4: the keys the 33 letters are typed on
KEYS: frozenset[str] = frozenset("abcdefghijklmnopqrstuvwxyz[];',.`")


@lru_cache(maxsize=None)
def _maps_at(path: str) -> tuple[Mapping[str, str], Mapping[str, str]]:
    """(letter -> key, key -> letter), keyed by the resolved table path
    (07 §1.6).  Refuses a table that does not map exactly the 33 letters,
    each to one key, injectively."""
    keys_by_letter = ru_jcuken_at(path).keys_by_letter
    missing = sorted(LETTERS - set(keys_by_letter))
    if missing:
        raise LayoutError(f"{TABLE_FILE} does not map the letters {' '.join(missing)}")
    extra = sorted(set(keys_by_letter) - LETTERS)
    if extra:
        raise LayoutError(f"{TABLE_FILE} maps {' '.join(extra)}, which are not а-я or ё")
    bad = sorted(letter for letter, key in keys_by_letter.items() if len(key) != 1)
    if bad:
        raise LayoutError(
            f"{TABLE_FILE} must give each letter exactly one key; it does not for "
            f"{' '.join(bad)}"
        )
    inverse: dict[str, str] = {}
    for letter, key in keys_by_letter.items():
        if key in inverse:
            raise LayoutError(
                f"{TABLE_FILE} is not injective: {key!r} types both "
                f"{inverse[key]!r} and {letter!r}"
            )
        inverse[key] = letter
    return MappingProxyType(dict(keys_by_letter)), MappingProxyType(inverse)


def _maps() -> tuple[Mapping[str, str], Mapping[str, str]]:
    return _maps_at(table_path(TABLE_FILE))


def keys_for_word(word: str) -> str:
    """'привет' -> 'ghbdtn'.  Every character must be one of а-я, ё."""
    if not word:
        raise LayoutError("empty word")
    forward, _inverse = _maps()
    out: list[str] = []
    for ch in word:
        key = forward.get(ch)
        if key is None:
            raise LayoutError(f"{ch!r} is not a letter а-я or ё, so it is not typable on {LAYOUT_ID}")
        out.append(key)
    return "".join(out)


def word_for_keys(keys: str) -> str:
    """'ghbdtn' -> 'привет': each key is one letter (the inverse map)."""
    if not keys:
        raise LayoutError(f"empty unit for {LAYOUT_ID}")
    _forward, inverse = _maps()
    out: list[str] = []
    for ch in keys:
        letter = inverse.get(ch)
        if letter is None:
            raise LayoutError(f"key {ch!r} types no letter on layout {LAYOUT_ID}")
        out.append(letter)
    return "".join(out)


# ============================================================ keyboard map

_SAMPLES = ("привет", "хорошо", "ёжик", "тебе", "съел", "эхо")


def keyboard_map() -> list[str]:
    """The ЙЦУКЕН picture (docs/07 §8): the US key grid with each key's
    letter, derived from ru_jcuken.tsv, plus the PC-layout warning."""
    forward, inverse = _maps()
    samples = " · ".join(f"{w} = {keys_for_word(w)}" for w in _SAMPLES)
    return [
        f"keyboard ({TABLE_FILE}), each key drawn as `key letter`:",
        *keyboard_grid(dict(inverse), indent="  "),
        "PC layout; Apple's default Russian differs (this is Windows Russian, "
        "KLID 00000419 = macOS \"Russian – PC\")",
        f"unit: one word, typed letter by letter; the {len(forward)} letters а-я "
        "and ё are pairwise-distinct keys, so no homophone layer",
        "e.g. " + samples,
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4: each key's letter (ru_jcuken.tsv)."""
    _forward, inverse = _maps()
    return dict(sorted(inverse.items()))


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Russian ЙЦУКЕН, PC layout (Windows Russian on US key positions)",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
