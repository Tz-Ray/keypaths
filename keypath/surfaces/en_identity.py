"""Surface (en, en_identity): letters are their own keystrokes (docs/06 §2).

Route tail `keystroke:en_identity`.  One unit per a-z word; no homophone
layer, so units carry no `homophone_index`.
"""
from __future__ import annotations

from typing import Iterator

from keypath.errors import DecodeError, LayoutError
from keypath.layouts import en_identity as layout
from keypath.surfaces import en
from keypath.surfaces.base import (
    LOWER,
    DomainUnit,
    EncodedWord,
    Surface,
    Unit,
    UnitCandidates,
    tokenized_native_encoder,
)

LAYOUT = layout.LAYOUT_ID

# docs/07 §4: a-z
ALPHABET = frozenset(LOWER)


def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
    del selector_mode
    try:
        keys = layout.keys_for_word(word)
    except LayoutError:
        return None
    return [{"len": len(keys)}], keys


def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
    del unit, selector_mode
    try:
        return layout.word_for_keys(chunk)
    except LayoutError as exc:
        raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc


def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
    del selector_mode
    word = layout.word_for_keys(chunk)
    return UnitCandidates(reading=word, candidates=(word,), identity=True)


def units() -> Iterator[DomainUnit]:
    """docs/10 §9.4: every letter a-z, by code point."""
    for letter in sorted(ALPHABET):
        yield layout.keys_for_word(letter), None, letter


SURFACE = Surface(
    language=en.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(f"keystroke:{LAYOUT}",),
    alphabet=ALPHABET,
    tables=(),
    homophone_layer=False,
    selector_modes=("keyed",),
    encode_word=encode_word,
    encode_native=tokenized_native_encoder(en.LANGUAGE, encode_word),
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    units=units,
)
