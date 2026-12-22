"""Surface (ko, ko_dubeolsik): Hangul typed on Dubeolsik (docs/07 §6, M9).

Route tail `keystroke:ko_dubeolsik`.  A word is a run of the ko text domain
(keypath.surfaces.ko); each of its characters — one precomposed syllable or
one modern compatibility jamo — is one unit, typed as its Dubeolsik keys
(한 = `gks`, ㅋ = `z`).  The 11,223 units have pairwise-distinct keys, so the
layout is bijective: no homophone layer, and units carry no
`homophone_index`; `unit_candidates` of a well-formed unit is the unit
itself (size 1).
"""
from __future__ import annotations

from typing import Iterator

from keypath.errors import DecodeError, LayoutError
from keypath.layouts import ko_dubeolsik as layout
from keypath.surfaces import ko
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

# docs/07 §4: a-z + shifted Q W E R T O P
ALPHABET = frozenset(LOWER + "QWERTOP")


def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
    """One unit per character; None if some character is not a ko unit."""
    del selector_mode
    try:
        keys = [layout.keys_for_unit(ch) for ch in word]
    except LayoutError:
        return None
    if not keys:
        return None
    return [{"len": len(k)} for k in keys], "".join(keys)


def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
    del unit, selector_mode
    try:
        return layout.unit_for_keys(chunk)
    except LayoutError as exc:
        raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc


def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
    del selector_mode
    unit = layout.unit_for_keys(chunk)
    return UnitCandidates(reading=unit, candidates=(unit,), identity=True)


def units() -> Iterator[DomainUnit]:
    """docs/10 §9.4: every ko unit (the 51 jamo, then the 11,172
    syllables, code point order) typed on Dubeolsik."""
    for unit in layout.units():
        yield layout.keys_for_unit(unit), None, unit


SURFACE = Surface(
    language=ko.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(f"keystroke:{LAYOUT}",),
    alphabet=ALPHABET,
    tables=(layout.TABLE_FILE,),
    homophone_layer=False,
    selector_modes=("keyed",),
    encode_word=encode_word,
    encode_native=tokenized_native_encoder(ko.LANGUAGE, encode_word),
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    units=units,
)
