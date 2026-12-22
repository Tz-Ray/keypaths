"""Dubeolsik (KS X 5002) Hangul layout (docs/07 §6).

A ko unit is exactly one of:

- one precomposed syllable U+AC00-U+D7A3, decomposed arithmetically
  (Unicode §3.12) into initial L, vowel V and optional final T, each typed
  as its compatibility jamo's ko_dubeolsik.tsv keys (a compound vowel such
  as ㅘ or a compound final such as ㄳ is its two table keys);
- one modern compatibility jamo U+3131-U+3163 (51 code points, compounds
  included: ㅋ = `z`, ㄳ = `rt`).

The 11,223 units map to pairwise-distinct key strings, so decode is a
lookup in the inverse enumeration.  Both the enumeration and its inverse
are built from the table and cached per resolved table path (07 §1.6).
Injectivity is proven by the builder; loading re-asserts it (and that the
table maps exactly the 51 jamo), refusing a table that breaks it.
"""
from __future__ import annotations

from functools import lru_cache
from types import MappingProxyType
from typing import Mapping

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, keyboard_grid
from keypath.tables import ko_dubeolsik_at, table_path

LAYOUT_ID = "ko_dubeolsik"
TABLE_FILE = "ko_dubeolsik.tsv"

# Unicode §3.12 syllable arithmetic: S = SBASE + (L * VCOUNT + V) * TCOUNT + T
SBASE = 0xAC00
SLAST = 0xD7A3
JAMO_FIRST = 0x3131  # ㄱ
JAMO_LAST = 0x3163   # ㅣ
VOWEL_FIRST = 0x314F  # ㅏ: U+314F-U+3163 are the vowels, the rest consonants

# The L, V and T jamo in Unicode index order, as compatibility jamo (the
# table's keys); T index 0 is "no final".
INITIALS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
VOWELS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
FINALS: tuple[str, ...] = ("",) + tuple("ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")
VCOUNT = len(VOWELS)   # 21
TCOUNT = len(FINALS)   # 28

JAMO: tuple[str, ...] = tuple(chr(cp) for cp in range(JAMO_FIRST, JAMO_LAST + 1))


def is_syllable(ch: str) -> bool:
    return len(ch) == 1 and SBASE <= ord(ch) <= SLAST


def is_jamo(ch: str) -> bool:
    return len(ch) == 1 and JAMO_FIRST <= ord(ch) <= JAMO_LAST


def is_unit(text: str) -> bool:
    """Exactly one precomposed syllable or one modern compatibility jamo."""
    return is_syllable(text) or is_jamo(text)


def decompose(syllable: str) -> tuple[str, str, str]:
    """가 -> ('ㄱ', 'ㅏ', ''), 뷁 -> ('ㅂ', 'ㅞ', 'ㄺ'): L, V, T as
    compatibility jamo (T '' when the syllable has no final)."""
    if not is_syllable(syllable):
        raise LayoutError(f"{syllable!r} is not a precomposed Hangul syllable")
    index = ord(syllable) - SBASE
    lv, t = divmod(index, TCOUNT)
    l, v = divmod(lv, VCOUNT)
    return INITIALS[l], VOWELS[v], FINALS[t]


def compose(initial: str, vowel: str, final: str = "") -> str:
    """('ㄱ', 'ㅏ', '') -> 가, the inverse of `decompose` (Unicode §3.12)."""
    if len(initial) != 1 or initial not in INITIALS:
        raise LayoutError(f"{initial!r} is not a Hangul initial consonant")
    if len(vowel) != 1 or vowel not in VOWELS:
        raise LayoutError(f"{vowel!r} is not a Hangul vowel")
    if final not in FINALS:
        raise LayoutError(f"{final!r} is not a Hangul final consonant")
    index = (INITIALS.index(initial) * VCOUNT + VOWELS.index(vowel)) * TCOUNT
    return chr(SBASE + index + FINALS.index(final))


def units() -> tuple[str, ...]:
    """Every ko unit in code point order: the 51 jamo, then the 11,172
    syllables."""
    return JAMO + tuple(chr(cp) for cp in range(SBASE, SLAST + 1))


@lru_cache(maxsize=None)
def _enumeration_at(path: str) -> tuple[Mapping[str, str], Mapping[str, str]]:
    """(unit -> keys, keys -> unit) over all 11,223 units, keyed by the
    resolved table path (07 §1.6).  Refuses a table that does not map
    exactly the 51 jamo to non-empty keys, or whose enumeration is not
    injective."""
    keys_by_jamo = ko_dubeolsik_at(path).keys_by_jamo
    missing = [j for j in JAMO if j not in keys_by_jamo]
    if missing:
        raise LayoutError(f"{TABLE_FILE} does not map the jamo {' '.join(missing)}")
    extra = sorted(set(keys_by_jamo) - set(JAMO))
    if extra:
        raise LayoutError(f"{TABLE_FILE} maps {extra}, which are not modern compatibility jamo")
    empty = [j for j in JAMO if not keys_by_jamo[j]]
    if empty:
        raise LayoutError(f"{TABLE_FILE} gives no keys for {' '.join(empty)}")
    forward: dict[str, str] = {}
    inverse: dict[str, str] = {}
    for unit in units():
        if is_jamo(unit):
            keys = keys_by_jamo[unit]
        else:
            keys = "".join(keys_by_jamo[j] for j in decompose(unit) if j)
        if keys in inverse:
            raise LayoutError(
                f"{TABLE_FILE} is not injective: {keys!r} types both "
                f"{inverse[keys]!r} and {unit!r}"
            )
        forward[unit] = keys
        inverse[keys] = unit
    return MappingProxyType(forward), MappingProxyType(inverse)


def _enumeration() -> tuple[Mapping[str, str], Mapping[str, str]]:
    return _enumeration_at(table_path(TABLE_FILE))


def keys_for_unit(unit: str) -> str:
    """한 -> 'gks', ㅋ -> 'z'."""
    if not is_unit(unit):
        raise LayoutError(
            f"{unit!r} is not a ko unit (one precomposed syllable U+AC00-U+D7A3 "
            "or one modern compatibility jamo U+3131-U+3163)"
        )
    return _enumeration()[0][unit]


def unit_for_keys(keys: str) -> str:
    """'gks' -> 한: a lookup in the inverse enumeration."""
    if not keys:
        raise LayoutError("empty keystroke unit")
    unit = _enumeration()[1].get(keys)
    if unit is None:
        raise LayoutError(
            f"{keys!r} types no single syllable or jamo on layout {LAYOUT_ID}"
        )
    return unit


# ============================================================ keyboard map

_SAMPLES = ("한", "국", "과", "값", "빠", "있", "ㅋ", "ㄳ")


def keyboard_map() -> list[str]:
    """The Dubeolsik picture (docs/07 §8): the QWERTY grid with each
    unshifted key's jamo, the shifted keys, the compound vowels and finals,
    and the unit shape — all derived from ko_dubeolsik.tsv."""
    path = table_path(TABLE_FILE)
    forward, _inverse = _enumeration_at(path)  # validates the table first
    ordered = list(ko_dubeolsik_at(path).keys_by_jamo.items())  # the table's order
    single = {k: j for j, k in ordered if len(k) == 1 and k.islower()}
    shifted = [f"{k} {j}" for j, k in ordered if len(k) == 1 and k.isupper()]
    vowels = [f"{j} {k}" for j, k in ordered if len(k) > 1 and ord(j) >= VOWEL_FIRST]
    finals = [f"{j} {k}" for j, k in ordered if len(k) > 1 and ord(j) < VOWEL_FIRST]
    samples = " · ".join(f"{u} = {forward[u]}" for u in _SAMPLES)
    return [
        f"keyboard ({TABLE_FILE}), each key drawn as `key jamo`:",
        *keyboard_grid(single, indent="  "),
        "shifted (Shift+key): " + " · ".join(shifted),
        "compound vowels: " + " · ".join(vowels),
        "compound finals: " + " · ".join(finals),
        "unit: one syllable typed initial + vowel (+ final), or one lone jamo; "
        f"{len(forward):,} units with pairwise-distinct keys",
        "e.g. " + samples,
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4: each key's jamo (ko_dubeolsik.tsv's one-key rows),
    the shifted keys Q W E R T O P included."""
    keys_by_jamo = ko_dubeolsik_at(table_path(TABLE_FILE)).keys_by_jamo
    return {keys: jamo for jamo, keys in sorted(keys_by_jamo.items(), key=lambda jk: jk[1])
            if len(keys) == 1}


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Hangul Dubeolsik (KS X 5002) — the standard Korean keyboard",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
