"""Surface (zh, ko_dubeolsik): hanja conversion — Chinese typed on a Korean
IME (docs/07 §6, M9).

Route tail `homophone:ko_hanja`, `keystroke:ko_dubeolsik`.

- **Text domain** is zh's (keypath.surfaces.zh): zh normalization and the
  zh segmentation (greedy / lattice / explicit `zh_words`).  The bopomofo
  `readings` option has no meaning here and raises EncodeError.
- **Units.** Each character of a word is one unit: the Dubeolsik keys of
  its chosen reading syllable, with `homophone_index` = its index among
  that syllable's single-character hanja.txt candidates (the edge
  `homophone:ko_hanja`, file order).  A word containing a character that
  is not in zh_chars.tsv or has no single-character entry is one tier-3
  literal (the zh_daqian word granularity).
- **Reading choice (encode only):** the baked ko_hanja_readings.tsv —
  the word's aligned hanja.txt entry, else each character's primary
  reading — then, for a word of >= 2
  characters, South-Korean orthography (`south_korean_reading`, the
  initial-sound law): 歷史 력사 -> 역사,
  女子 녀자 -> 여자, 比率 비률 -> 비율.  Decode never reads any of it: the
  syllable is in the ciphertext, the index in the key.
- `unit_candidates`: the syllable the chunk types and its candidates (`rnr`
  -> 국, 58); a lone jamo or a syllable hanja.txt never reads is an error.
- `--gloss`: hanja.txt's meaning for the (syllable, hanja) pair.
"""
from __future__ import annotations

from typing import Callable, Iterator

from keypath.edges.ko_hanja import KoHanjaEdge
from keypath.errors import DecodeError, EncodeError, LayoutError
from keypath.layouts import ko_dubeolsik as layout
from keypath.surfaces import ko_dubeolsik, zh
from keypath.surfaces.base import (
    Assembled,
    DomainUnit,
    EncodedWord,
    EncodeOptions,
    Item,
    Surface,
    Unit,
    UnitCandidates,
    assemble_words,
    word_entry,
)
from keypath.tables import ko_hanja, ko_hanja_readings, zh_chars

LAYOUT = layout.LAYOUT_ID

HANJA = KoHanjaEdge()

# docs/07 §4: the ko_dubeolsik alphabet, a-z + shifted Q W E R T O P
ALPHABET = ko_dubeolsik.ALPHABET

# The zh text domain (segmentation, the zh_chars.tsv membership rule), the
# hanja candidates (+ glosses), the baked reading choice, the key map.
TABLES = zh.TEXT_TABLES + ("ko_hanja.tsv", "ko_hanja_readings.tsv", layout.TABLE_FILE)

NAME = f"({zh.LANGUAGE.code}, {LAYOUT})"


# ================================================================== encode

# 한글 맞춤법 제10-11항: 녀 뇨 뉴 니 / 랴 려 례 료 류 리 at the start of a word
# are written 여 요 유 이 / 야 여 예 요 유 이; 제12항: 라 래 로 뢰 루 르 -> 나 내
# 노 뇌 누 느.  So word-initial ㄹ becomes ㅇ before these vowels and ㄴ before
# any other; word-initial ㄴ before them becomes ㅇ.
_Y_OR_I_VOWELS = frozenset("ㅑㅕㅖㅛㅠㅣ")
# 제11항 붙임 1: 렬 and 률 after a vowel or a ㄴ final are written 열 and 율.
_RYEOL_RYUL = {"렬": "열", "률": "율"}


def south_korean_reading(word: str, reading: str, lists: Callable[[str, str], bool]) -> str:
    """`reading` (one syllable per character of `word`) under South-Korean
    orthography, the initial-sound law:

    - syllable 0 starting with ㄹ takes ㅇ before ㅑ ㅕ ㅖ ㅛ ㅠ ㅣ and ㄴ before
      any other vowel (력사 -> 역사, 래자 -> 내자); starting with ㄴ before
      ㅑ ㅕ ㅖ ㅛ ㅠ ㅣ, it takes ㅇ (녀자 -> 여자);
    - a later 렬/률 after a syllable with no final or a ㄴ final becomes
      열/율 (비률 -> 비율, 분렬 -> 분열; 항렬 and 확률 stay).

    Each change is made only when `lists(new syllable, character)` holds, so
    the unit can always be indexed (你 is listed under 니 only: 你們 stays
    니문).  A one-character word is returned unchanged: alone it is often a
    bound noun, which keeps ㄴ/ㄹ (2026年 = 2026년)."""
    if len(word) < 2:
        return reading
    syllables = list(reading)
    initial, vowel, final = layout.decompose(syllables[0])
    if initial == "ㄹ" or (initial == "ㄴ" and vowel in _Y_OR_I_VOWELS):
        lawful = layout.compose("ㅇ" if vowel in _Y_OR_I_VOWELS else "ㄴ", vowel, final)
        if lists(lawful, word[0]):
            syllables[0] = lawful
    for i in range(1, len(syllables)):
        lawful = _RYEOL_RYUL.get(syllables[i], "")
        if lawful and layout.decompose(syllables[i - 1])[2] in ("", "ㄴ") and lists(lawful, word[i]):
            syllables[i] = lawful
    return "".join(syllables)


def _lists(syllable: str, char: str) -> bool:
    return char in HANJA.backward(syllable)


def encode_reading(word: str) -> str | None:
    """The syllables encode types for a zh word: the baked §6 reading
    (ko_hanja_readings.tsv), then `south_korean_reading`; None when some
    character has no reading."""
    reading = ko_hanja_readings().reading(word)
    if reading is None or len(reading) != len(word):
        return reading
    return south_korean_reading(word, reading, _lists)


def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
    """A zh word's units, or None (tier 3) when some character is not in
    zh_chars.tsv or has no single-character hanja entry — or when the baked
    reading choice cannot type it (no reading of one syllable per character,
    or a syllable ko_hanja.tsv does not list the character under).  The
    shipped tables never do that, but the Surface contract is None, never
    a raise: a chain encoder then tries the next candidate (docs/10 §3.4)."""
    del selector_mode  # keyed only
    if not word:
        return None
    in_zh = zh_chars().readings_by_char
    if any(char not in in_zh or not HANJA.forward(char) for char in word):
        return None
    reading = encode_reading(word)
    if reading is None or len(reading) != len(word):
        return None
    units: list[Unit] = []
    keys_parts: list[str] = []
    for char, syllable in zip(word, reading, strict=True):
        candidates = HANJA.backward(syllable)
        if char not in candidates:
            return None
        keys = layout.keys_for_unit(syllable)
        units.append({"len": len(keys), "homophone_index": candidates.index(char)})
        keys_parts.append(keys)
    return units, "".join(keys_parts)


def encode_native(text: str, options: EncodeOptions) -> Assembled:
    """A hop-free zh segment: the zh word split, each word encoded or one
    tier-3 literal."""
    if options.readings is not None:
        raise EncodeError(
            f"explicit readings (bopomofo) are not available on surface {NAME}: "
            "hanja conversion types each character as its Korean reading "
            "(docs/07 §6)"
        )
    items: list[Item] = []
    for word in zh.segment(text, options.zh_segmentation, options.zh_words):
        encoded = word_entry(encode_word(word, options.selector_mode))
        items.append(("word", word, encoded) if encoded is not None else ("sep", word, None))
    return assemble_words(items, zh.LANGUAGE.code)


# ================================================================== decode

def _syllable_candidates(chunk: str) -> tuple[str, tuple[str, ...]]:
    """(the syllable the chunk types, its hanja candidates); LayoutError if
    the chunk types no unit or a unit hanja.txt never reads."""
    syllable = layout.unit_for_keys(chunk)
    candidates = HANJA.backward(syllable)
    if not candidates:
        raise LayoutError(f"unit {chunk!r}: reading {syllable!r} has no hanja candidates")
    return syllable, candidates


def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
    del selector_mode
    try:
        syllable, candidates = _syllable_candidates(chunk)
    except LayoutError as exc:
        raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc
    index = unit.get("homophone_index")
    if index is None:
        raise DecodeError(f"unit {chunk!r} missing homophone_index")
    if not 0 <= index < len(candidates):
        raise DecodeError(
            f"homophone_index {index} out of range for {syllable!r} "
            f"({len(candidates)} candidates)"
        )
    return candidates[index]


def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
    del selector_mode
    syllable, candidates = _syllable_candidates(chunk)
    return UnitCandidates(reading=syllable, candidates=candidates)


def units() -> Iterator[DomainUnit]:
    """docs/10 §9.4: every ko_hanja.tsv syllable (table order), typed on
    Dubeolsik, with each candidate index and hanja."""
    for syllable, candidates in ko_hanja().candidates_by_syllable.items():
        keys = layout.keys_for_unit(syllable)
        for index, candidate in enumerate(candidates):
            yield keys, index, candidate


# ================================================================ glosses

def hanja_gloss(candidate: str, reading: str) -> tuple[str, ...]:
    """hanja.txt's meaning of `candidate` read as `reading` (樂 under 락:
    '즐거울 락, 즐길 락'); () when the entry has none."""
    gloss = ko_hanja().gloss_by_pair.get((reading, candidate), "")
    return (gloss,) if gloss else ()


SURFACE = Surface(
    language=zh.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(HANJA.name, f"keystroke:{LAYOUT}"),
    alphabet=ALPHABET,
    tables=TABLES,
    homophone_layer=True,
    selector_modes=("keyed",),
    encode_word=encode_word,
    encode_native=encode_native,
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    gloss=hanja_gloss,
    units=units,
)
