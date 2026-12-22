"""Surface (el, el_greek): Greek typed on the Windows Greek layout (docs/10
§3.1, §7.1, M17).

Route tail `keystroke:el_greek`, reading `el_greek.tsv`; alphabet `a`-`p`,
`r`-`z`, `;`, `:`, `W`; keyed only (docs/10 §2.1: a hand-set inline key
fails validate_key).  A word is a run of the el text domain
(keypath.surfaces.el), typed letter by letter as one unit (καλημέρα =
`kalhm;era`).  The 36 letters have distinct key strings and a dead key only
ever prefixes a vowel key it accents, so the layout is bijective: no
homophone layer, units carry no `homophone_index`, and `unit_candidates`
of a well-formed unit is the word itself (size 1).
"""
from __future__ import annotations

from typing import Iterator

from keypath.errors import DecodeError, LayoutError
from keypath.layouts import el_greek as layout
from keypath.surfaces import el
from keypath.surfaces.base import (
    DomainUnit,
    EncodedWord,
    Surface,
    Unit,
    UnitCandidates,
    tokenized_native_encoder,
)
from keypath.tables import el_greek as el_greek_table

LAYOUT = layout.LAYOUT_ID

# docs/10 §3.1: a-p, r-z, `;`, `:`, `W`
ALPHABET = layout.ALPHABET


def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
    """One unit per word; None if the word is not all of the 36 letters."""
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
    """docs/10 §8.2: the word, size 1."""
    del selector_mode
    word = layout.word_for_keys(chunk)
    return UnitCandidates(reading=word, candidates=(word,), identity=True)


def units() -> Iterator[DomainUnit]:
    """docs/10 §9.4: the 36 letters of el_greek.tsv (table order)."""
    for letter in el_greek_table().keys_by_letter:
        yield layout.keys_for_word(letter), None, letter


SURFACE = Surface(
    language=el.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(f"keystroke:{LAYOUT}",),
    alphabet=ALPHABET,
    tables=(layout.TABLE_FILE,),
    homophone_layer=False,
    selector_modes=("keyed",),
    encode_word=encode_word,
    encode_native=tokenized_native_encoder(el.LANGUAGE, encode_word),
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    units=units,
)
