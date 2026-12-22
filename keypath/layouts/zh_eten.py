"""Bopomofo ETen (倚天) layout (docs/10 §4.3, M16).

The same syllables as Dàqiān on other keys: `tables/zh_eten.tsv` is in
zh_daqian.tsv's format (37 phonetic symbols, then the tone marks ˊ ˇ ˋ ˙),
authored from docs/10 §4.3 and cross-checked at build time against
libchewing's et.rs.  A unit has Dàqiān's shape (docs/06 §3/§7): phonetic
symbols, then at most one final tone key, never a bare tone key; tone 1
types nothing, so the key's unit `len` marks the end.  Tones 2/3/4/neutral
are `2 3 4 1`; digits `7 8 9 0` are phonetic symbols (ㄑ ㄢ ㄣ ㄤ), and
`' , - . / ; =` are too.  Only ˇ `3` and ˋ `4` sit on Dàqiān's keys.

Readings and candidate order are zh_daqian's (the surface is built by
`zh.make_surface`), so a word's indices are the same on both keyboards;
only the keystrokes (and so the units' `len`) differ.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Iterable

from keypath.errors import LayoutError, TableMismatchError
from keypath.layouts.keyboard import LayoutInfo, Legends, keyboard_grid
from keypath.tables import table_path, zh_eten_at
from keypath.tables import zh_daqian as _daqian_table
from keypath.tables import zh_eten as _table

LAYOUT_ID = "zh_eten"
TABLE_FILE = "zh_eten.tsv"


def symbol_to_key() -> dict[str, str]:
    return dict(_table().symbol_to_key)


def tone_to_key() -> dict[str, str]:
    return dict(_table().tone_to_key)


def _inverse() -> tuple[dict[str, str], dict[str, str]]:
    return _inverse_at(table_path(TABLE_FILE))


@lru_cache(maxsize=None)
def _inverse_at(path: str) -> tuple[dict[str, str], dict[str, str]]:
    """(key -> symbol, key -> tone mark), keyed by the resolved table path
    (docs/07 §1.6).  A table whose 41 keys are not pairwise distinct cannot
    be read back one way, so it is refused, naming the table."""
    t = zh_eten_at(path)
    keys = [*t.symbol_to_key.values(), *t.tone_to_key.values()]
    if len(set(keys)) != len(keys):
        twice = sorted({k for k in keys if keys.count(k) > 1})
        raise TableMismatchError(f"{TABLE_FILE}: the keys {twice} are on more than one row")
    return ({k: s for s, k in t.symbol_to_key.items()},
            {k: s for s, k in t.tone_to_key.items()})


def keys_for_reading(reading: str) -> str:
    """ㄋㄧˇ -> 'ne3'.  The tone mark (if any) must be the final character."""
    t = _table()
    keys: list[str] = []
    for i, ch in enumerate(reading):
        if ch in t.symbol_to_key:
            keys.append(t.symbol_to_key[ch])
        elif ch in t.tone_to_key:
            if i != len(reading) - 1:
                raise LayoutError(f"tone mark not final in reading {reading!r}")
            keys.append(t.tone_to_key[ch])
        else:
            raise LayoutError(f"unknown bopomofo symbol {ch!r} in reading {reading!r}")
    if not keys or reading[0] in t.tone_to_key:
        raise LayoutError(f"reading {reading!r} has no phonetic symbols")
    return "".join(keys)


def reading_for_keys(keys: str) -> str:
    """'ne3' -> ㄋㄧˇ.  Shape validation only (symbols, then at most one
    final tone key, never a bare one); whether the reading is a syllable is
    the keystroke edge's check, as on Dàqiān."""
    key_to_symbol, key_to_tone = _inverse()
    if not keys:
        raise LayoutError("empty keystroke unit")
    out: list[str] = []
    for i, k in enumerate(keys):
        if k in key_to_symbol:
            out.append(key_to_symbol[k])
        elif k in key_to_tone:
            if i != len(keys) - 1:
                raise LayoutError(f"tone key not final in unit {keys!r}")
            if i == 0:
                raise LayoutError(f"unit {keys!r} is a bare tone key")
            out.append(key_to_tone[k])
        else:
            raise LayoutError(f"key {k!r} is not on layout {LAYOUT_ID}")
    return "".join(out)


# ============================================================ keyboard map

# tone mark -> tone name (tone 1 has no mark and no key)
_TONE_NAME = {"ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "neutral"}
_DIGIT_ORDER = "1234567890"


def legends() -> dict[str, str]:
    """docs/10 §8.4: each key's bopomofo symbol or tone mark (zh_eten.tsv);
    `1` is ˙, the neutral tone."""
    t = _table()
    out = {k: s for s, k in t.symbol_to_key.items()}
    out.update({k: s for s, k in t.tone_to_key.items()})
    return out


def keyboard_map() -> list[str]:
    """The ETen picture: the key grid with every phonetic symbol and tone
    mark in place, then the tone keys, the unit shape and the keys ETen
    shares with Dàqiān, all derived from zh_eten.tsv (and zh_daqian.tsv)."""
    t = _table()
    labels = legends()
    marks = sorted(t.tone_to_key, key="".join(_TONE_NAME).find)
    # "tone" before each name: on ETen the key `1` is the neutral tone, so
    # the tone numbers are spelled out to keep them apart from the keys
    tone_parts = ["tone 1 = no key"] + [
        f"{'tone ' if _TONE_NAME.get(mark, '?').isdigit() else ''}{_TONE_NAME.get(mark, '?')} "
        f"{mark} = {t.tone_to_key[mark]}" for mark in marks
    ]

    def digits(keys: Iterable[str]) -> str:
        return " ".join(sorted((k for k in keys if k in _DIGIT_ORDER), key=_DIGIT_ORDER.index))

    daqian = _daqian_table()
    daqian_keys = {**daqian.symbol_to_key, **daqian.tone_to_key}
    shared = [f"{s} {k}" for s, k in [*t.symbol_to_key.items(), *t.tone_to_key.items()]
              if daqian_keys.get(s) == k]
    return [
        f"keyboard ({TABLE_FILE}), each key drawn as `key symbol`:",
        *keyboard_grid(labels, indent="  "),
        "tones: " + " · ".join(tone_parts),
        f"digits {digits(t.symbol_to_key.values())} are phonetic symbols; "
        f"{digits(t.tone_to_key.values())} are tone keys",
        "unit: initial? medial? final? tone key? — a tone key ends its "
        "syllable; tone 1 types nothing, so the key's unit len marks the end",
        "readings and candidate order are zh_daqian's: same syllable, same index",
        f"on the same key as on zh_daqian: {' · '.join(shared) or 'none'}; every other "
        "symbol is on another key",
    ]


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Bopomofo (Zhuyin) ETen 倚天 — Dàqiān's syllables on the older PC keys",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
