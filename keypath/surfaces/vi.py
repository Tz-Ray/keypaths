"""The vi language (docs/10 §3.2, §6.5): its text domain.

- Normalization is keypath.normalize's: NFC, then lowercase (vi is a
  lowercased language, like en, es and ru), then space-collapsing.  So a
  capital or a decomposed letter (`VIỆT`, `vie` + U+0323 + U+0302 + `t`)
  becomes the precomposed lowercase one before any tokenizing.
- A word is a maximal run of the 93 letters `LETTERS`: `a`-`z` plus the
  67 precomposed non-ASCII letters of Vietnamese (`NON_ASCII_LETTERS`: the
  vowels a ă â e ê i o ô ơ u ư y with each of the five tones, the modified
  vowels ă â ê ô ơ ư untoned, and đ).  Everything else — digits,
  punctuation, other latin letters, a combining mark NFC cannot compose
  (`x` + U+0301) — is a separator, so it rides as a tier-3 literal.
- The same word runs are the source tokenizer (docs/10 §3.2), though no
  hop leaves or reaches vi (docs/10 §6.5).
- vi is SPACED (keypath.surfaces.base.SPACED).

Whether a word is typeable is the surface's question (its syllable
grammar G, docs/10 §6.2), not the tokenizer's: a word outside G is a
tier-3 literal there.

`make_surface` builds a vi surface over one key scheme
(keypath.layouts.vi_keys; docs/10 §6.5): one word = one unit, no
`homophone_index`.  Encode: a word is a unit iff it is in G (keys E(word));
otherwise it is a tier-3 literal.  Decode: after the alphabet check, a
chunk c is well-formed iff D(c) is defined, D(c) ∈ G and E(D(c)) = c, and
it decodes to D(c).  vi is native-only: no hop leaves or reaches it, so
`encode` refuses any other route (keypath.walk._hop_langs names the
missing route) and free mode (docs/10 §6.5).
"""
from __future__ import annotations

import re
from typing import Iterator

from keypath.errors import DecodeError, LayoutError
from keypath.layouts.vi_keys import SYLLABLES_FILE, KeyScheme
from keypath.surfaces.base import (
    DomainUnit,
    EncodedWord,
    Language,
    Surface,
    Token,
    Unit,
    UnitCandidates,
    regex_tokens,
    tokenized_native_encoder,
)

# docs/10 §3.2, in the spec's order (each is one NFC code point).
NON_ASCII_LETTERS = (
    "àáảãạ" "ăằắẳẵặ" "âầấẩẫậ" "đ" "èéẻẽẹ" "êềếểễệ" "ìíỉĩị" "òóỏõọ"
    "ôồốổỗộ" "ơờớởỡợ" "ùúủũụ" "ưừứửữự" "ỳýỷỹỵ"
)
LETTERS: frozenset[str] = frozenset("abcdefghijklmnopqrstuvwxyz" + NON_ASCII_LETTERS)

_WORD = re.compile("[a-z" + NON_ASCII_LETTERS + "]+")


def is_word(text: str) -> bool:
    """True iff `text` (already normalized) is one whole vi word."""
    return _WORD.fullmatch(text) is not None


def tokenize(text: str) -> list[Token]:
    return regex_tokens(text, _WORD)


LANGUAGE = Language(code="vi", default_layout="vi_telex", tokenize=tokenize)


def make_surface(scheme: KeyScheme, alphabet: frozenset[str]) -> Surface:
    """The (vi, <scheme's layout>) surface (docs/10 §3.1, §6.5): route tail
    `keystroke:<layout>`, reading vi_syllables.tsv and the scheme's table,
    bijective (no homophone layer), keyed only."""

    def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
        """One unit per word of G; None (a tier-3 literal) otherwise."""
        del selector_mode
        keys = scheme.maps().keys_by_syllable.get(word)
        if keys is None:
            return None
        return [{"len": len(keys)}], keys

    def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
        del unit, selector_mode
        try:
            return scheme.syllable_for_keys(chunk)
        except LayoutError as exc:
            raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc

    def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
        del selector_mode
        word = scheme.syllable_for_keys(chunk)
        return UnitCandidates(reading=word, candidates=(word,), identity=True)

    def units() -> Iterator[DomainUnit]:
        """docs/10 §9.4: every syllable of G, in code point order: E(t), no
        index, t."""
        for syllable, keys in scheme.maps().keys_by_syllable.items():
            yield keys, None, syllable

    return Surface(
        language=LANGUAGE.code,
        layout=scheme.layout_id,
        route_tail=(f"keystroke:{scheme.layout_id}",),
        alphabet=alphabet,
        tables=(SYLLABLES_FILE, scheme.table_file),
        homophone_layer=False,
        selector_modes=("keyed",),
        encode_word=encode_word,
        encode_native=tokenized_native_encoder(LANGUAGE, encode_word),
        decode_unit=decode_unit,
        candidates_for=candidates_for,
        units=units,
    )
