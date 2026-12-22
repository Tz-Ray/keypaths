"""The zh language: its text domain, shared by every zh surface.

- Source tokenizer (translation chains start here): greedy longest match
  over CC-CEDICT traditional headwords.
- Native segmentation (docs/06 M5): greedy longest tsi.csv match, the
  unigram lattice, or explicit `zh_words` (keyed information, docs/01
  §2.3).
- Reading choice: a word's tsi.csv readings, else each char's primary
  reading; a phrase-only reading absent from the char table (a sandhi
  variant) falls back to the char's primary reading.
- `make_surface` builds a zh homophone surface (route tail
  `homophone:zh` + one keystroke edge) over any bopomofo keystroke layout:
  words, readings and `homophone_index` values depend only on the text, so
  every such surface indexes identically (docs/07 §5 index equality).
  Its `units` enumerate every (reading, candidate index) pair typed on
  its layout (docs/10 §9.4, the conformance kit).
- `numbered_pinyin` renders a bopomofo reading as a zh_pinyin unit for
  `keypath lookup` (docs/07 §8), on every zh surface, once zh_pinyin.tsv
  exists under the tables root.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Iterator, Sequence

from keypath.edges.base import Edge
from keypath.edges.zh_homophone import ZhHomophoneEdge
from keypath.errors import DecodeError, EncodeError, LayoutError
from keypath.layouts import zh_pinyin as pinyin_layout
from keypath.surfaces.base import (
    Assembled,
    DomainUnit,
    EncodedWord,
    EncodeOptions,
    Item,
    Language,
    Surface,
    Token,
    Unit,
    UnitCandidates,
    assemble_words,
    greedy_tokens,
)
from keypath.tables import cedict, table_path, zh_chars, zh_phrases, zh_phrases_at

HOMOPHONE = ZhHomophoneEdge()

# Tables the zh text domain reads (char readings + candidate order; tsi
# phrases for segmentation and reading choice).
TEXT_TABLES = ("zh_chars.tsv", "zh_phrases.tsv")


def tokenize(text: str) -> list[Token]:
    """Source tokenizer: greedy longest match over CC-CEDICT headwords."""
    table = cedict()
    return greedy_tokens(text, lambda w: w in table.glosses_by_trad, table.max_trad_len)


LANGUAGE = Language(code="zh", default_layout="zh_daqian", tokenize=tokenize)


# ============================================================ segmentation

def greedy_segment(text: str) -> list[str]:
    """Longest-match segmentation (M1 behavior): tsi word, else single
    char (encodable or not — the encoder loop sorts literals out)."""
    phrases = zh_phrases()
    out: list[str] = []
    i = 0
    while i < len(text):
        matched = None
        for length in range(min(phrases.max_word_len, len(text) - i), 0, -1):
            if text[i : i + length] in phrases.readings_by_word:
                matched = text[i : i + length]
                break
        out.append(matched if matched is not None else text[i])
        i += len(out[-1])
    return out


@lru_cache(maxsize=None)
def _total_freq(phrases_path: str) -> int:
    """Keyed by the resolved zh_phrases.tsv path (docs/07 §1.6)."""
    return sum(zh_phrases_at(phrases_path).freq_by_word.values()) or 1


def lattice_segment(text: str) -> list[str]:
    """Best-path segmentation over the tsi.csv lattice: a unigram model —
    each word scores log((freq+1)/total), so every extra word costs
    ~log(total) and frequent long words win (single chars are always
    allowed; unknown chars become literals downstream).  Deterministic
    tie-break: prefer the longer last word (smaller split point)."""
    phrases = zh_phrases()
    log_total = math.log(_total_freq(table_path("zh_phrases.tsv")))
    n = len(text)
    NEG = float("-inf")
    best: list[float] = [NEG] * (n + 1)
    back: list[int] = [-1] * (n + 1)
    best[0] = 0.0
    for i in range(1, n + 1):
        for j in range(max(0, i - phrases.max_word_len), i):
            if best[j] == NEG:
                continue
            word = text[j:i]
            if len(word) > 1 and word not in phrases.readings_by_word:
                continue
            score = math.log1p(phrases.freq_by_word.get(word, 0)) - log_total
            total = best[j] + score
            # strict > keeps the SMALLEST j (longest last word) on ties,
            # because j iterates ascending
            if total > best[i]:
                best[i] = total
                back[i] = j
    out: list[str] = []
    i = n
    while i > 0:
        j = back[i]
        out.append(text[j:i])
        i = j
    out.reverse()
    return out


def segment(
    text: str, zh_segmentation: str, zh_words: Sequence[str] | None
) -> list[str]:
    """The native zh word split: explicit words, else the named strategy."""
    if zh_words is not None:
        if not isinstance(zh_words, (list, tuple)) or not all(
            isinstance(word, str) for word in zh_words
        ):
            raise EncodeError("explicit zh_words must be a list of strings")
        if "".join(zh_words) != text:
            raise EncodeError("explicit zh_words must concatenate to the segment text")
        return list(zh_words)
    if zh_segmentation == "lattice":
        return lattice_segment(text)
    if zh_segmentation == "greedy":
        return greedy_segment(text)
    raise EncodeError(f"unknown zh segmentation {zh_segmentation!r}")


# ========================================================== reading choice

def readings_for_word(word: str) -> Sequence[str]:
    phrase_readings = zh_phrases().readings_by_word.get(word)
    if phrase_readings is not None and len(phrase_readings) == len(word):
        return phrase_readings
    return tuple(HOMOPHONE.forward(c)[0] for c in word)


def encode_unit(char: str, reading: str, keystroke: Edge) -> tuple[Unit, str]:
    """One char read as `reading` (strict: no fallback)."""
    candidates = HOMOPHONE.backward(reading)
    if char not in candidates:
        raise EncodeError(f"{char!r} cannot be read {reading!r}")
    keys = keystroke.forward(reading)[0]
    return {"len": len(keys), "homophone_index": candidates.index(char)}, keys


def word_units(word: str, keystroke: Edge) -> EncodedWord:
    """A zh word's units with the chosen readings.  Raises (EncodeError,
    LayoutError, IndexError) if some char cannot be encoded."""
    units: list[Unit] = []
    keys_parts: list[str] = []
    for char, reading in zip(word, readings_for_word(word), strict=True):
        if char not in HOMOPHONE.backward(reading):
            # Rare phrase-only readings (sandhi variants) absent from the
            # char table: fall back to the char's primary reading.
            reading = HOMOPHONE.forward(char)[0]
        unit, keys = encode_unit(char, reading, keystroke)
        units.append(unit)
        keys_parts.append(keys)
    return units, "".join(keys_parts)


# ================================================================ glosses

def cedict_gloss(word: str, reading: str = "") -> tuple[str, ...]:
    """CC-CEDICT glosses of a zh word (`keypath lookup --gloss`); they do
    not depend on the bopomofo reading the unit spelled."""
    del reading
    return cedict().glosses_by_trad.get(word, ())


def numbered_pinyin(reading: str) -> str | None:
    """ㄋㄧˇ -> 'ni3': the reading as its zh_pinyin unit (docs/07 §8 lookup
    reading line).  None while the tables root has no zh_pinyin.tsv (an
    older table set) or the table cannot spell the reading."""
    if not Path(table_path(pinyin_layout.TABLE_FILE)).is_file():
        return None
    try:
        return pinyin_layout.keys_for_reading(reading)
    except LayoutError:
        return None


# ================================================================ surfaces

def make_surface(
    *,
    layout: str,
    keystroke: Edge,
    alphabet: frozenset[str],
    layout_tables: tuple[str, ...],
) -> Surface:
    """A zh homophone surface over one keystroke edge.  The keystroke
    edge's backward() must validate the unit (shape and syllable existence),
    raising LayoutError."""

    def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
        del selector_mode  # zh has no inline mode
        try:
            return word_units(word, keystroke)
        except (EncodeError, LayoutError, IndexError):
            return None

    def encode_native(text: str, options: EncodeOptions) -> Assembled:
        if options.readings is not None:
            readings = options.readings
            if len(readings) != len(text):
                raise EncodeError(
                    f"explicit readings length {len(readings)} != text length {len(text)}"
                )
            units: list[Unit] = []
            keys_parts: list[str] = []
            for char, reading in zip(text, readings, strict=True):
                unit, keys = encode_unit(char, reading, keystroke)
                units.append(unit)
                keys_parts.append(keys)
            return [{"units": units}], ["".join(keys_parts)]

        chars = zh_chars()
        items: list[Item] = []
        for word in segment(text, options.zh_segmentation, options.zh_words):
            if all(c in chars.readings_by_char for c in word):
                units, keys = word_units(word, keystroke)
                items.append(("word", word, ({"units": units}, keys)))
            else:
                items.append(("sep", word, None))  # tier-3 literal
        return assemble_words(items, LANGUAGE.code)

    def reading_of(chunk: str) -> str:
        return keystroke.backward(chunk)[0]

    def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
        del selector_mode
        try:
            reading = reading_of(chunk)
        except LayoutError as exc:
            raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc
        candidates = HOMOPHONE.backward(reading)
        index = unit.get("homophone_index")
        if index is None:
            raise DecodeError(f"unit {chunk!r} missing homophone_index")
        if not 0 <= index < len(candidates):
            raise DecodeError(
                f"homophone_index {index} out of range for {reading!r} "
                f"({len(candidates)} candidates)"
            )
        return candidates[index]

    def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
        del selector_mode
        reading = reading_of(chunk)
        candidates = HOMOPHONE.backward(reading)
        if not candidates:
            raise LayoutError(f"unit {chunk!r}: reading {reading!r} has no candidates")
        return UnitCandidates(reading=reading, candidates=candidates)

    def units() -> Iterator[DomainUnit]:
        """docs/10 §9.4: every zh_chars.tsv reading (table order), typed on
        this layout, with each candidate index and candidate."""
        for reading, candidates in zh_chars().candidates_by_reading.items():
            keys = keystroke.forward(reading)[0]
            for index, candidate in enumerate(candidates):
                yield keys, index, candidate

    return Surface(
        language=LANGUAGE.code,
        layout=layout,
        route_tail=(HOMOPHONE.name, keystroke.name),
        alphabet=alphabet,
        tables=TEXT_TABLES + layout_tables,
        homophone_layer=True,
        selector_modes=("keyed",),
        encode_word=encode_word,
        encode_native=encode_native,
        decode_unit=decode_unit,
        candidates_for=candidates_for,
        gloss=cedict_gloss,
        romanize=numbered_pinyin,
        units=units,
    )
