"""Surface (ru, ru_jcuken): Russian typed on the PC ЙЦУКЕН layout (docs/07
§7, M10).

Route tail `keystroke:ru_jcuken`.  A word is a run of the ru text domain
(keypath.surfaces.ru), typed letter by letter as one unit (привет =
`ghbdtn`).  The 33 letters are 33 distinct keys, so the layout is
bijective: no homophone layer, units carry no `homophone_index`, and
`unit_candidates` of a well-formed unit is the word itself (size 1).
"""
from __future__ import annotations

from typing import Iterator

from keypath.errors import DecodeError, LayoutError
from keypath.layouts import ru_jcuken as layout
from keypath.surfaces import ru
from keypath.surfaces.base import (
    LOWER,
    DomainUnit,
    EncodedWord,
    Surface,
    Unit,
    UnitCandidates,
    tokenized_native_encoder,
)
from keypath.tables import ru_jcuken as ru_jcuken_table

LAYOUT = layout.LAYOUT_ID

# docs/07 §4: a-z + [ ] ; ' , . ` (U+0060, for ё)
ALPHABET = frozenset(LOWER + "[];',.`")


def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
    """One unit per word; None if the word is not all а-я/ё."""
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
    """docs/10 §9.4: the 33 letters of ru_jcuken.tsv (table order)."""
    for letter in ru_jcuken_table().keys_by_letter:
        yield layout.keys_for_word(letter), None, letter


SURFACE = Surface(
    language=ru.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(f"keystroke:{LAYOUT}",),
    alphabet=ALPHABET,
    tables=(layout.TABLE_FILE,),
    homophone_layer=False,
    selector_modes=("keyed",),
    encode_word=encode_word,
    encode_native=tokenized_native_encoder(ru.LANGUAGE, encode_word),
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    units=units,
)
