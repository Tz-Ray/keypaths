"""Records and shared helpers of the (language, layout) surface registry
(docs/07 §3).

A *surface* is a (language, layout) pair with a fixed route tail: the
language of the text the ciphertext spells, and the IME the typist used.
Each surface module provides, in one place: word encode, unit decode, its
layout-local alphabet (§4), the table files it reads (§1.5(b)) and
`unit_candidates`, which `analyze` (and the `lookup` toolkit) use so they
can never disagree with decode.

`SPACED` is THE joiner constant (§3): the one set every encoder (through
`assemble_words`) and decode (through `is_spaced`) consult.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Sequence

from keypath.edges.base import Edge
from keypath.errors import DecodeError, LayoutError
from keypath.normalize import LOWERCASE_LANGUAGES

# docs/07 §3 joiner rule.  The encoder elides a single U+0020 between two
# successfully encoded words iff the message's source language is in
# SPACED; decode re-inserts exactly one U+0020 between consecutive word
# parts iff the same holds.  (ko is registered at M9, ru at M10; vi
# joins at M15 and el at M17, docs/10 §3.2.)
SPACED: frozenset[str] = frozenset({"en", "es", "ko", "ru", "vi", "el"})


def is_spaced(language: str) -> bool:
    """The §3 joiner rule's single predicate (reads SPACED at call time)."""
    return language in SPACED


LOWER = "abcdefghijklmnopqrstuvwxyz"

Unit = dict[str, Any]                       # one key unit: {"len", "homophone_index"?}
Entry = dict[str, Any]                      # one key word entry: {"units", ...} | {"literal"}
EncodedWord = tuple[list[Unit], str]        # a surface's units for one word + their keys
Encoded = tuple[Entry, str]                 # a word entry + its keystrokes
Assembled = tuple[list[Entry], list[str]]   # a segment's word entries + cipher parts
Token = tuple[str, str]                     # ("word" | "sep", text)
Item = tuple[str, str, Encoded | None]      # a token plus its encoding (None: literal)
DomainUnit = tuple[str, int | None, str]    # (keys, homophone_index or None, text)


@dataclass(frozen=True)
class EncodeOptions:
    """Per-segment encode knobs a native (hop-free) encoder may use."""

    selector_mode: str = "keyed"
    readings: Sequence[str] | None = None      # explicit per-char readings (zh)
    zh_segmentation: str = "greedy"            # zh word split: greedy | lattice
    zh_words: Sequence[str] | None = None      # explicit zh split


@dataclass(frozen=True)
class UnitCandidates:
    """What one ciphertext unit means on one surface, from the chunk alone.

    reading:    zh: bopomofo; ja: kana; en/es: the word itself.
    candidates: ordered; for a homophone surface, position i is the
                candidate a key's `homophone_index` i selects.
    selected:   the 0-based index an inline selector digit picks publicly.
    identity:   the unit is its own single candidate (no index involved):
                identity/bijective layouts and ja kana-identity units.
    """

    reading: str
    candidates: tuple[str, ...]
    selected: int | None = None
    identity: bool = False

    @property
    def public_size(self) -> int:
        """The ambiguity a solver faces for this unit: a public inline
        selector forces it (1); otherwise the candidate-set size."""
        return 1 if self.selected is not None else len(self.candidates)


@dataclass(frozen=True)
class Language:
    """A plaintext language (docs/07 §3 language table)."""

    code: str
    default_layout: str                      # the language's first surface row
    tokenize: Callable[[str], list[Token]]   # source tokenizer for translation chains

    @property
    def spaced(self) -> bool:
        return is_spaced(self.code)

    @property
    def lowercase(self) -> bool:
        """Normalization lowercases this language (keypath.normalize)."""
        return self.code in LOWERCASE_LANGUAGES


@dataclass(frozen=True)
class Hop:
    """A directed translation hop and the table files it reads (in either
    direction: encode walks `edge.forward`, decode `edge.backward`)."""

    source: str
    target: str
    edge: Edge
    tables: tuple[str, ...]

    @property
    def name(self) -> str:
        return f"translate:{self.source}>{self.target}"


@dataclass(frozen=True)
class Surface:
    """One registered (language, layout) surface.

    encode_word(word, selector_mode) -> (units, keys) | None
        One surface-language word; None means "not encodable here" (the
        caller falls back to a tier-3 literal or the next candidate).
    encode_native(text, options) -> (word entries, cipher parts)
        A hop-free segment in the surface's own language.
    decode_unit(chunk, unit, selector_mode) -> text
        One unit, already cut to `unit["len"]` and alphabet-checked.
    candidates_for(chunk, selector_mode) -> UnitCandidates
        Parse one chunk; raises a KeypathError if it does not parse or its
        reading has no candidates.  Use `unit_candidates` (adds §4).
    gloss(candidate, reading) -> glosses
        Optional: dictionary glosses of one candidate of a parsed reading
        for `keypath lookup --gloss` (docs/07 §8: CC-CEDICT, JMdict, or
        hanja.txt's meaning of the hanja under that syllable); () when the
        dictionary has none.  None means the surface has no gloss source.
    romanize(reading) -> text | None
        Optional: a second rendering of a parsed reading that `keypath
        lookup` prints next to it (docs/07 §8: zh readings as bopomofo plus
        numbered pinyin); None when unavailable.  Display only: nothing
        that encodes, decodes or counts reads it.
    units() -> iterable of (keys, index or None, text)
        The surface's finite unit domain, in a fixed order (docs/10 §9.4,
        the conformance kit): for a homophone or shape surface each reading
        or code, typed by its layout, with each candidate index and that
        candidate; for a bijective or identity surface each symbol's keys,
        None and the symbol; for ja_romaji and ja_kana each SKK reading's
        keys, None and the kana.  Every registered surface sets it.
        Nothing that encodes or decodes reads it.
    """

    language: str
    layout: str
    route_tail: tuple[str, ...]
    alphabet: frozenset[str]
    tables: tuple[str, ...]
    homophone_layer: bool
    selector_modes: tuple[str, ...]
    encode_word: Callable[[str, str], EncodedWord | None]
    encode_native: Callable[[str, EncodeOptions], Assembled]
    decode_unit: Callable[[str, Unit, str], str]
    candidates_for: Callable[[str, str], UnitCandidates]
    gloss: Callable[[str, str], tuple[str, ...]] | None = None
    romanize: Callable[[str], str | None] | None = None
    units: Callable[[], Iterable[DomainUnit]] | None = None  # docs/10 §9.4

    @property
    def name(self) -> str:
        return f"({self.language}, {self.layout})"

    def check_alphabet(self, chunk: str) -> None:
        """docs/07 §4: every character of a unit is in the layout's alphabet."""
        for ch in chunk:
            if ch not in self.alphabet:
                raise LayoutError(
                    f"unit {chunk!r} contains {ch!r}, which is outside the "
                    f"{self.layout} alphabet"
                )

    def unit_candidates(self, chunk: str, selector_mode: str) -> UnitCandidates:
        """The one per-unit parse `analyze` and `lookup` share."""
        self.check_alphabet(chunk)
        return self.candidates_for(chunk, selector_mode)

    def decode_word(
        self, ciphertext: str, pos: int, units: Sequence[Unit], selector_mode: str
    ) -> tuple[str, int]:
        """Decode one word's units starting at `pos`; returns (text, new pos)."""
        parts: list[str] = []
        for unit in units:
            length = unit["len"]
            if pos + length > len(ciphertext):
                raise DecodeError("ciphertext ends mid-unit")
            chunk = ciphertext[pos : pos + length]
            try:
                self.check_alphabet(chunk)
            except LayoutError as exc:
                raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc
            if not self.homophone_layer and "homophone_index" in unit:
                raise DecodeError(
                    f"unit {chunk!r}: surface {self.name} has no homophone layer, "
                    "so its units carry no homophone_index"
                )
            parts.append(self.decode_unit(chunk, unit, selector_mode))
            pos += length
        return "".join(parts), pos


# ================================================================ helpers

def word_entry(result: EncodedWord | None) -> Encoded | None:
    """(units, keys) -> ({"units": units}, keys); None stays None."""
    if result is None:
        return None
    units, keys = result
    return {"units": units}, keys


def assemble_words(items: Sequence[Item], source_language: str) -> Assembled:
    """Shared segment assembly for every encoder.

    `items` are (kind, text, encoding) in text order; encoding None means
    the text rides as a tier-3 literal (consecutive literal texts merge).
    When the message's source language is spaced (§3), a single-space
    separator between two successfully encoded words is implicit (decode
    re-inserts it); every other separator is stored verbatim.
    """
    spaced = is_spaced(source_language)

    def is_encoded_word(i: int) -> bool:
        return 0 <= i < len(items) and items[i][0] == "word" and items[i][2] is not None

    words: list[Entry] = []
    cipher_parts: list[str] = []
    literal_run: list[str] = []

    def flush_literal() -> None:
        if literal_run:
            words.append({"literal": {"tier": 3, "text": "".join(literal_run)}})
            literal_run.clear()

    for i, (kind, value, encoded) in enumerate(items):
        if kind == "sep" or encoded is None:
            if (
                spaced
                and kind == "sep"
                and value == " "
                and is_encoded_word(i - 1)
                and is_encoded_word(i + 1)
            ):
                continue  # implicit joiner
            literal_run.append(value)
        else:
            flush_literal()
            entry, keys = encoded
            words.append(entry)
            cipher_parts.append(keys)
    flush_literal()
    return words, cipher_parts


def tokens_to_items(
    tokens: Sequence[Token], encode: Callable[[str], Encoded | None]
) -> list[Item]:
    """Encode every word token (all of them first, in order), keep seps."""
    return [
        (kind, value, encode(value) if kind == "word" else None)
        for kind, value in tokens
    ]


def regex_tokens(text: str, word_re: re.Pattern[str]) -> list[Token]:
    """Words are the regex's matches; the text between them is sep runs."""
    tokens: list[Token] = []
    pos = 0
    for m in word_re.finditer(text):
        if m.start() > pos:
            tokens.append(("sep", text[pos : m.start()]))
        tokens.append(("word", m.group()))
        pos = m.end()
    if pos < len(text):
        tokens.append(("sep", text[pos:]))
    return tokens


def greedy_tokens(
    text: str, lookup: Callable[[str], bool], max_len: int
) -> list[Token]:
    """Greedy longest-match word tokens; unmatched chars become sep runs."""
    tokens: list[Token] = []
    sep_run: list[str] = []
    i = 0
    while i < len(text):
        matched = None
        for length in range(min(max_len, len(text) - i), 0, -1):
            if lookup(text[i : i + length]):
                matched = text[i : i + length]
                break
        if matched is not None:
            if sep_run:
                tokens.append(("sep", "".join(sep_run)))
                sep_run.clear()
            tokens.append(("word", matched))
            i += len(matched)
        else:
            sep_run.append(text[i])
            i += 1
    if sep_run:
        tokens.append(("sep", "".join(sep_run)))
    return tokens


def tokenized_native_encoder(
    language: Language, encode_word: Callable[[str, str], EncodedWord | None]
) -> Callable[[str, EncodeOptions], Assembled]:
    """The native encoder of a word-per-unit surface: the language's own
    tokenizer, each word through `encode_word`, the shared assembly."""

    def encode_native(text: str, options: EncodeOptions) -> Assembled:
        def encode(word: str) -> Encoded | None:
            return word_entry(encode_word(word, options.selector_mode))

        return assemble_words(tokens_to_items(language.tokenize(text), encode), language.code)

    return encode_native
