"""Hanyu Pinyin with tone numbers (docs/07 §5).

A unit is `spelling + tone digit`: the Hanyu Pinyin spelling of the
reading's toneless bopomofo base (zh_pinyin.tsv, derived at build time from
zh_chars.tsv by the §5 rules), then 1-4 for tones 1-4 and 5 for the
neutral tone.  Tone 1 is an explicit `1`, so every unit ends in a digit and
pinyin units are self-delimiting.  Readings and candidate order are
zh_daqian's (the same zh_chars.tsv); only the keystrokes differ.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, display_width, pad, own_legends
from keypath.tables import table_path, zh_pinyin_at
from keypath.tables import zh_pinyin as _table

LAYOUT_ID = "zh_pinyin"
TABLE_FILE = "zh_pinyin.tsv"

# bopomofo tone mark ("" = tone 1, unmarked) -> tone digit
TONE_DIGITS: Mapping[str, str] = MappingProxyType(
    {"": "1", "ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "5"}
)
_MARK_BY_DIGIT = {digit: mark for mark, digit in TONE_DIGITS.items()}
_TONE_MARKS = frozenset(mark for mark in TONE_DIGITS if mark)
_SPELLING_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyz")


def _inverse() -> Mapping[str, str]:
    return _inverse_at(table_path(TABLE_FILE))


@lru_cache(maxsize=None)
def _inverse_at(path: str) -> Mapping[str, str]:
    """spelling -> base, keyed by the resolved table path (docs/07 §1.6).
    The builder guarantees injectivity; a table that breaks it is refused."""
    inverse: dict[str, str] = {}
    for base, spelling in zh_pinyin_at(path).spelling_by_base.items():
        if spelling in inverse:
            raise LayoutError(
                f"{TABLE_FILE} is not injective: {spelling!r} spells both "
                f"{inverse[spelling]!r} and {base!r}"
            )
        inverse[spelling] = base
    return MappingProxyType(inverse)


def keys_for_reading(reading: str) -> str:
    """ㄋㄧˇ -> 'ni3'.  The tone mark (if any) must be the final character."""
    mark = reading[-1:] if reading[-1:] in _TONE_MARKS else ""
    base = reading[: len(reading) - len(mark)]
    if not base:
        raise LayoutError(f"reading {reading!r} has no phonetic symbols")
    if any(ch in _TONE_MARKS for ch in base):
        raise LayoutError(f"tone mark not final in reading {reading!r}")
    spelling = _table().spelling_by_base.get(base)
    if spelling is None:
        raise LayoutError(f"{base!r} (reading {reading!r}) has no pinyin spelling in {TABLE_FILE}")
    return spelling + TONE_DIGITS[mark]


def reading_for_keys(keys: str) -> str:
    """'ni3' -> ㄋㄧˇ.  Shape validation (a-z spelling, then exactly one final
    tone digit 1-5) and spelling lookup; syllable existence is checked by
    the keystroke edge."""
    if not keys:
        raise LayoutError("empty keystroke unit")
    digit, spelling = keys[-1], keys[:-1]
    if digit not in _MARK_BY_DIGIT:
        raise LayoutError(f"unit {keys!r} does not end in a tone digit 1-5")
    if not spelling:
        raise LayoutError(f"unit {keys!r} is a bare tone digit")
    for ch in spelling:
        if ch not in _SPELLING_LETTERS:
            raise LayoutError(
                f"key {ch!r} in unit {keys!r}: a spelling is a-z and one tone "
                "digit ends the unit"
            )
    base = _inverse().get(spelling)
    if base is None:
        raise LayoutError(f"{spelling!r} is not a pinyin spelling on layout {LAYOUT_ID}")
    return base + _MARK_BY_DIGIT[digit]


# ============================================================ keyboard map

# Sample syllables for the picture, grouped by the §5 case they show; each
# is drawn with the spelling the table gives it (so the picture can never
# disagree with the table).
_SAMPLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("after an initial", ("ㄋㄧ", "ㄉㄧㄡ", "ㄍㄨㄟ", "ㄉㄨㄣ", "ㄉㄨㄥ", "ㄒㄩㄥ")),
    ("zero initial", ("ㄧ", "ㄧㄡ", "ㄨ", "ㄨㄟ", "ㄨㄥ", "ㄩ", "ㄩㄥ")),
    ("ü", ("ㄌㄩ", "ㄌㄩㄢ", "ㄋㄩㄝ", "ㄐㄩ", "ㄒㄩㄝ", "ㄑㄩㄣ")),
    ("sibilants alone", ("ㄓ", "ㄔ", "ㄕ", "ㄖ", "ㄗ", "ㄘ", "ㄙ")),
    ("bare initials", ("ㄅ", "ㄇ", "ㄋ", "ㄍ", "ㄐ", "ㄑ", "ㄒ")),
    ("finals alone", ("ㄝ", "ㄜ", "ㄦ", "ㄣ", "ㄥ")),
)
_TONE_NAMES = {"": "1", "ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "neutral"}


def keyboard_map() -> list[str]:
    """The zh_pinyin picture (docs/07 §8): the unit shape, the tone digits
    and sample spellings for every §5 case, read from zh_pinyin.tsv.  On a
    tables root without zh_pinyin.tsv (an older table set) the picture is
    the unit shape and tone digits plus a note naming the missing table."""
    tones = " · ".join(
        f"{_TONE_NAMES[mark]} {mark} = {digit}" if mark else f"{_TONE_NAMES[mark]} = {digit}"
        for mark, digit in TONE_DIGITS.items()
    )
    tones_line = f"tones: {tones} (tone 1 is typed too)"
    if not Path(table_path(TABLE_FILE)).is_file():
        return [
            f"unit: Hanyu Pinyin spelling (a-z, from {TABLE_FILE}) + one tone "
            "digit — every unit ends in a digit",
            tones_line,
            f"no sample spellings: {TABLE_FILE} is not under this tables root "
            "(an older table set), so this layout cannot be used here",
        ]
    spelling = _table().spelling_by_base
    width = max(display_width(case) for case, _bases in _SAMPLES) + 1
    samples = [
        "  " + pad(f"{case}:", width) + " "
        + " · ".join(f"{base} {spelling.get(base, '?')}" for base in bases)
        for case, bases in _SAMPLES
    ]
    return [
        f"unit: Hanyu Pinyin spelling (a-z, from {TABLE_FILE}: "
        f"{len(spelling)} syllables) + one tone digit — every unit ends in a digit",
        tones_line,
        "spelling rules (docs/07 §5), each drawn as `bopomofo spelling`:",
        *samples,
        "ü is v after l/n (lv lve lvan nv nve) and u after j q x; ê alone is eh;",
        "iu ui un ong iong only after an initial; y/w forms only without one",
        "readings and candidate order are zh_daqian's: same syllable, same index",
    ]


# docs/10 §8.4: the tone digit's mark; tone 1, unmarked in a reading, is ˉ.
TONE1_LEGEND = "ˉ"


def legends() -> dict[str, str]:
    """docs/10 §8.4: a-z are their own legends, `1`-`5` the tone marks
    ˉ ˊ ˇ ˋ ˙."""
    out = own_legends(_SPELLING_LETTERS)
    out.update({digit: mark or TONE1_LEGEND for mark, digit in TONE_DIGITS.items()})
    return out


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Hanyu Pinyin with tone numbers (1-4, neutral 5)",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
