"""Surface (es, es_accent): accent-variant selectors (docs/06 §4.1).

Route tail `keystroke:es_accent`.  One unit per word; plain letters are
themselves and a digit after a base letter selects its variant (á=`a1`,
ü=`u4`, ñ=`n1`).  Bijective, so no homophone layer: units carry no
`homophone_index`.
"""
from __future__ import annotations

from typing import Iterator

from keypath.errors import DecodeError, LayoutError
from keypath.layouts import es_accent as layout
from keypath.surfaces import es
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

# docs/07 §4: a-z + selector digits 1-6
ALPHABET = frozenset(LOWER + "123456")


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
    """docs/10 §9.4: every es letter and accent variant, by code point."""
    for symbol in sorted(layout.word_chars()):
        yield layout.keys_for_word(symbol), None, symbol


SURFACE = Surface(
    language=es.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(f"keystroke:{LAYOUT}",),
    alphabet=ALPHABET,
    tables=("es_accent.tsv",),
    homophone_layer=False,
    selector_modes=("keyed",),
    encode_word=encode_word,
    encode_native=tokenized_native_encoder(es.LANGUAGE, encode_word),
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    units=units,
)
