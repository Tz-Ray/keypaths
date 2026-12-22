"""Greek layout (docs/10 §7.1, M17): the accent before the letter.

Windows Greek (KLID 00000408) on US key positions, from `tables/el_greek.tsv`
(authored, MIT; cross-checked at build time against CLDR release-43, §7.2).
Each of the 25 unaccented letters α-ω (ς included: `w`) is one key; each of
the 11 accented letters is a dead key and then its vowel's key: `;` is the
tonos (ά = `;a`), `:` (Shift-;) the dialytika (ϊ = `:i`) and `W` (Shift-W)
the dialytika-tonos (ΐ = `Wi`).  `q` types the Greek question mark and no
letter, so it never occurs in a unit.

A word is typed letter by letter as one unit (καλημέρα = `kalhm;era`).
Decode parses left to right: a dead key must be followed by a vowel key it
combines with, else the unit is malformed; any other key is its letter.
The 36 letters have 36 distinct key strings and no dead key types a letter
alone, so the parse is unique and the layout is a bijection between el
words and their key strings: no homophone layer, no index.

The maps are built from el_greek.tsv and cached per resolved table path
(07 §1.6).  The builder proves the table; loading re-asserts what the
parse needs (exactly the 36 letters, one or two keys each, injective, each
two-key row a dead key and its vowel's key) and refuses a table that
breaks it.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from types import MappingProxyType
from typing import Mapping

from keypath.errors import LayoutError
from keypath.layouts.keyboard import (
    US_KEY_ORDER,
    US_ROWS,
    US_SHIFTED_ROWS,
    LayoutInfo,
    Legends,
    keyboard_grid,
)
from keypath.tables import el_greek_at, table_path

LAYOUT_ID = "el_greek"
TABLE_FILE = "el_greek.tsv"
TITLE = "Greek, Windows layout (Windows Greek KLID 00000408 on US key positions)"

# docs/10 §3.2: α-ω (U+03B1-U+03C9, ς U+03C2 included) and ά έ ή ί ό ύ ώ ϊ ϋ ΐ ΰ
LETTERS: frozenset[str] = frozenset(
    [chr(cp) for cp in range(0x03B1, 0x03CA)] + list("άέήίόύώϊϋΐΰ")
)
# docs/10 §3.1: a-p, r-z, `;`, `:`, `W`
ALPHABET: frozenset[str] = frozenset("abcdefghijklmnoprstuvwxyz;:W")

# The combining marks a dead key adds (a two-key row's NFD tail) and the
# spacing accent docs/10 §8.4 gives its key as legend: tonos ΄ U+0384,
# dialytika ¨ U+00A8, dialytika-tonos ΅ U+0385.
_SPACING_ACCENT: Mapping[str, str] = MappingProxyType({
    "\u0301": "\u0384",
    "\u0308": "\u00a8",
    "\u0308\u0301": "\u0385",
})


@dataclass(frozen=True)
class _GreekMaps:
    keys_by_letter: Mapping[str, str]       # table order
    letter_by_key: Mapping[str, str]        # the one-key rows
    letter_by_pair: Mapping[str, str]       # the two-key rows: dead key + vowel key
    accent_by_dead_key: Mapping[str, str]   # `;` -> ΄, `:` -> ¨, `W` -> ΅


def _maps() -> _GreekMaps:
    return _maps_at(table_path(TABLE_FILE))


@lru_cache(maxsize=None)
def _maps_at(path: str) -> _GreekMaps:
    """The table and its inverse, keyed by the resolved table path (07
    §1.6).  Refuses a table that does not map exactly the 36 letters, gives
    a letter other than one or two keys, is not injective, or has a two-key
    row that is not a dead key (a key typing no letter alone) followed by
    its vowel's key with one accent per dead key."""
    keys_by_letter = el_greek_at(path).keys_by_letter
    missing = sorted(LETTERS - set(keys_by_letter))
    if missing:
        raise LayoutError(f"{TABLE_FILE} does not map the letters {' '.join(missing)}")
    extra = sorted(set(keys_by_letter) - LETTERS)
    if extra:
        raise LayoutError(
            f"{TABLE_FILE} maps {' '.join(extra)}, which are not docs/10 §3.2's 36 letters")
    one: dict[str, str] = {}
    two: dict[str, str] = {}
    for letter, keys in keys_by_letter.items():
        if len(keys) not in (1, 2):
            raise LayoutError(
                f"{TABLE_FILE} must give each letter one key, or a dead key and a vowel "
                f"key; it gives {letter} {keys!r}")
        target = one if len(keys) == 1 else two
        if keys in target:
            raise LayoutError(
                f"{TABLE_FILE} is not injective: {keys!r} types both {target[keys]!r} "
                f"and {letter!r}")
        target[keys] = letter
    accents: dict[str, str] = {}
    for keys, letter in two.items():
        decomposed = unicodedata.normalize("NFD", letter)
        base, marks = decomposed[0], decomposed[1:]
        accent = _SPACING_ACCENT.get(marks)
        dead, vowel = keys
        if (accent is None or dead in one or keys_by_letter.get(base) != vowel
                or accents.get(dead, accent) != accent):
            raise LayoutError(
                f"{TABLE_FILE}: {letter} = {keys!r} is not a dead key followed by the "
                f"key of {base}")
        accents[dead] = accent
    return _GreekMaps(
        keys_by_letter=MappingProxyType(dict(keys_by_letter)),
        letter_by_key=MappingProxyType(one),
        letter_by_pair=MappingProxyType(two),
        accent_by_dead_key=MappingProxyType(accents),
    )


def dead_keys() -> dict[str, tuple[str, ...]]:
    """Each dead key -> the vowel keys it combines with (table order)."""
    maps = _maps()
    out: dict[str, list[str]] = {dead: [] for dead in maps.accent_by_dead_key}
    for pair in maps.letter_by_pair:
        out[pair[0]].append(pair[1])
    return {dead: tuple(vowels) for dead, vowels in out.items()}


def keys_for_word(word: str) -> str:
    """'καλημέρα' -> 'kalhm;era'.  Every character must be one of the 36
    letters (docs/10 §3.2)."""
    if not word:
        raise LayoutError("empty word")
    keys = _maps().keys_by_letter
    out: list[str] = []
    for ch in word:
        typed = keys.get(ch)
        if typed is None:
            raise LayoutError(
                f"{ch!r} is not one of the 36 Greek letters, so it is not typable on "
                f"{LAYOUT_ID}")
        out.append(typed)
    return "".join(out)


def word_for_keys(keys: str) -> str:
    """'kalhm;era' -> 'καλημέρα', left to right (docs/10 §7.1): a dead key
    must be followed by a vowel key it combines with, else the unit is
    malformed; any other key is its letter."""
    if not keys:
        raise LayoutError(f"empty unit for {LAYOUT_ID}")
    maps = _maps()
    out: list[str] = []
    i = 0
    while i < len(keys):
        key = keys[i]
        accent = maps.accent_by_dead_key.get(key)
        if accent is not None:
            pair = keys[i:i + 2]
            letter = maps.letter_by_pair.get(pair) if len(pair) == 2 else None
            if letter is None:
                vowels = " ".join(dict.fromkeys(p[1] for p in maps.letter_by_pair if p[0] == key))
                after = f"is followed by {pair[1]!r}" if len(pair) == 2 else "ends the unit"
                raise LayoutError(
                    f"dead key {key!r} ({accent}) at position {i} of unit {keys!r} {after}; "
                    f"on {LAYOUT_ID} it must be followed by a vowel key it combines with "
                    f"({vowels})")
            out.append(letter)
            i += 2
            continue
        letter = maps.letter_by_key.get(key)
        if letter is None:
            raise LayoutError(f"key {key!r} types no letter on layout {LAYOUT_ID}")
        out.append(letter)
        i += 1
    return "".join(out)


# ============================================================ keyboard map

_SAMPLES = ("καλημέρα", "ευχαριστώ", "θάλασσα", "καΐκι", "προϊόν", "οδος")


def legends() -> dict[str, str]:
    """docs/10 §8.4: each key's letter (el_greek.tsv's one-key rows), and
    the dead keys' accents: `;` ΄, `:` ¨, `W` ΅."""
    maps = _maps()
    return dict(sorted({**maps.letter_by_key, **maps.accent_by_dead_key}.items()))


def keyboard_map() -> list[str]:
    """The Greek picture: the US key grid with each unshifted key's letter
    (and the tonos key's accent), the shifted dead keys, the dead-key rule
    with every accented letter, and the unit shape, all from el_greek.tsv."""
    maps = _maps()
    labels = legends()
    grid_keys = set("".join(US_ROWS))
    base_of = dict(zip("".join(US_SHIFTED_ROWS), "".join(US_ROWS)))
    shifted = [f"{k} {labels[k]} (Shift {base_of[k]})" for k in US_KEY_ORDER
               if k in labels and k not in grid_keys]
    rules = " · ".join(
        f"{dead} {maps.accent_by_dead_key[dead]} + "
        + " ".join(f"{vowel} {maps.letter_by_pair[dead + vowel]}" for vowel in vowels)
        for dead, vowels in dead_keys().items())
    samples = " · ".join(f"{w} = {keys_for_word(w)}" for w in _SAMPLES)
    return [
        f"keyboard ({TABLE_FILE}), each key drawn as `key letter`:",
        *keyboard_grid({k: v for k, v in labels.items() if k in grid_keys}, indent="  "),
        "shift layer (dead keys): " + " · ".join(shifted),
        f"dead keys, typed before the vowel they accent: {rules}",
        "q types the Greek question mark and no letter, so it never occurs in a unit",
        f"unit: one word, typed letter by letter; the {len(maps.keys_by_letter)} letters "
        "have distinct keys and a dead key must be followed by a vowel it accents, so "
        "no homophone layer",
        "e.g. " + samples,
    ]


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title=TITLE,
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
