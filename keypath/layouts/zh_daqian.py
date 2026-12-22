"""Bopomofo Dàqiān layout (docs/06 §3, canonical).

Layout-local key semantics: digits 1/2/5/8/9/0 are PHONETIC SYMBOLS,
6/3/4/7 are the tone marks for tones 2/3/4/5 (neutral).  Tone 1 emits
nothing — the unit's `len` in the key disambiguates.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Iterable

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, keyboard_grid
from keypath.tables import table_path, zh_daqian_at
from keypath.tables import zh_daqian as _table

LAYOUT_ID = "zh_daqian"


def symbol_to_key() -> dict[str, str]:
    return dict(_table().symbol_to_key)


def tone_to_key() -> dict[str, str]:
    return dict(_table().tone_to_key)


def _inverse() -> tuple[dict[str, str], dict[str, str]]:
    return _inverse_at(table_path("zh_daqian.tsv"))


@lru_cache(maxsize=None)
def _inverse_at(path: str) -> tuple[dict[str, str], dict[str, str]]:
    """Keyed by the resolved table path (docs/07 §1.6)."""
    t = zh_daqian_at(path)
    key_to_symbol = {k: s for s, k in t.symbol_to_key.items()}
    key_to_tone = {k: s for s, k in t.tone_to_key.items()}
    return key_to_symbol, key_to_tone


def keys_for_reading(reading: str) -> str:
    """ㄋㄧˇ -> 'su3'.  Tone mark (if any) must be the final character."""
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
    """'su3' -> ㄋㄧˇ.  Shape validation only (symbols then at most one
    final tone key); syllable existence is checked by the keystroke edge."""
    key_to_symbol, key_to_tone = _inverse()
    if not keys:
        raise LayoutError("empty keystroke unit")
    out: list[str] = []
    for i, k in enumerate(keys):
        if k in key_to_symbol:
            if i > 0 and keys[i - 1] in key_to_tone:
                raise LayoutError(f"symbol after tone mark in unit {keys!r}")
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

TABLE_FILE = "zh_daqian.tsv"

# tone mark -> tone name (tone 1 has no mark and no key)
_TONE_NAME = {"ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "neutral"}
_DIGIT_ORDER = "1234567890"


def keyboard_map() -> list[str]:
    """The Dàqiān picture (docs/07 §8): the key grid with every phonetic
    symbol and tone mark in place, then the tone keys and the unit shape,
    all derived from zh_daqian.tsv."""
    t = _table()
    labels = {k: s for s, k in t.symbol_to_key.items()}
    labels.update({k: s for s, k in t.tone_to_key.items()})
    marks = sorted(t.tone_to_key, key="".join(_TONE_NAME).find)
    tone_parts = ["1 = no key"] + [
        f"{_TONE_NAME.get(mark, '?')} {mark} = {t.tone_to_key[mark]}" for mark in marks
    ]

    def digits(keys: Iterable[str]) -> str:
        return " ".join(sorted((k for k in keys if k in _DIGIT_ORDER), key=_DIGIT_ORDER.index))

    return [
        f"keyboard ({TABLE_FILE}), each key drawn as `key symbol`:",
        *keyboard_grid(labels, indent="  "),
        "tones: " + " · ".join(tone_parts),
        f"digits {digits(t.symbol_to_key.values())} are phonetic symbols; "
        f"{digits(t.tone_to_key.values())} are tone keys",
        "unit: initial? medial? final? tone key? — a tone key ends its "
        "syllable; tone 1 types nothing, so the key's unit len marks the end",
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4: each key's bopomofo symbol or tone mark (zh_daqian.tsv)."""
    t = _table()
    out = {k: s for s, k in t.symbol_to_key.items()}
    out.update({k: s for s, k in t.tone_to_key.items()})
    return out


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Bopomofo (Zhuyin) Dàqiān — the standard Taiwanese keyboard",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
