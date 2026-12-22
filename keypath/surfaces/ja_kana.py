"""Surface (ja, ja_kana): Japanese typed on JIS kana (docs/10 §5, M16).

Route tail `homophone:ja`, `keystroke:ja_kana`.  ja_romaji with another
keystroke edge: the words, the candidate layer (SKK, `homophone:ja`) and
the kana-identity rule are ja_romaji's, unchanged.  Encode runs
ja_romaji's own keyed encoder and retypes each unit's reading on the kana
keys, so a text's words, `homophone_index` values, counts and heads equal
the keyed ja_romaji key's by construction; only the keys (and so the
units' `len`) differ.  As on ja_romaji, a keyed unit may leave the index
out and decode to its kana (`keypath.trace.READING_OPTION`).

Keyed only (docs/10 §5, §2.1): digits are kana keys, so `inline` raises
`EncodeError` on encode, a key naming it fails `validate_key`, and
`decode_unit` never splits a trailing digit off as a selector.
"""
from __future__ import annotations

from typing import Iterator

from keypath.edges.ja_kana_keystroke import JaKanaKeystrokeEdge
from keypath.errors import DecodeError, EncodeError, LayoutError
from keypath.layouts import ja_kana as layout
from keypath.surfaces import ja, ja_romaji
from keypath.surfaces.base import (
    Assembled,
    DomainUnit,
    EncodedWord,
    EncodeOptions,
    Entry,
    Surface,
    Unit,
    UnitCandidates,
)
from keypath.tables import skk

LAYOUT = layout.LAYOUT_ID

# docs/10 §5: the 54 symbols
ALPHABET = layout.ALPHABET

HOMOPHONE = ja_romaji.HOMOPHONE      # the same candidate layer, `homophone:ja`
KEYSTROKE = JaKanaKeystrokeEdge()
SELECTOR_MODES = ("keyed",)


def _keyed_only(selector_mode: str) -> None:
    if selector_mode != "keyed":
        raise EncodeError(
            f"{selector_mode} selector mode is not available on surface (ja, {LAYOUT}): "
            "its digits are kana keys"
        )


def _retype(units: list[Unit], romaji: str) -> EncodedWord:
    """One ja_romaji word's units retyped on the kana keys: each unit's
    reading (read back from its romaji) typed by this layout, its index
    kept."""
    out_units: list[Unit] = []
    parts: list[str] = []
    pos = 0
    for unit in units:
        reading = ja_romaji.KEYSTROKE.backward(romaji[pos:pos + unit["len"]])[0]
        pos += unit["len"]
        keys = KEYSTROKE.forward(reading)[0]
        retyped: Unit = {"len": len(keys)}
        if "homophone_index" in unit:
            retyped["homophone_index"] = unit["homophone_index"]
        out_units.append(retyped)
        parts.append(keys)
    return out_units, "".join(parts)


def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
    """ja_romaji's keyed encoder, retyped: ONE unit per ja word."""
    _keyed_only(selector_mode)
    result = ja_romaji.encode_word(word, "keyed")
    if result is None:
        return None
    return _retype(*result)


def encode_native(text: str, options: EncodeOptions) -> Assembled:
    """ja_romaji's keyed native encoder (greedy SKK words, kana-identity
    runs, tier-3 literals), each unit retyped on the kana keys."""
    _keyed_only(options.selector_mode)
    words, romaji_parts = ja_romaji.encode_native(text, options)
    parts = iter(romaji_parts)
    out_words: list[Entry] = []
    out_parts: list[str] = []
    for word in words:
        if "units" not in word:
            out_words.append(word)
            continue
        units, keys = _retype(word["units"], next(parts))
        out_words.append({**word, "units": units})
        out_parts.append(keys)
    return out_words, out_parts


def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
    """Always keyed (a trailing digit is a kana key, never a selector): the
    kana, or with an index the SKK candidate it picks."""
    del selector_mode  # keyed only: validate_key refuses any other mode
    try:
        kana = KEYSTROKE.backward(chunk)[0]
    except LayoutError as exc:
        raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc
    index = unit.get("homophone_index")
    if index is None:
        return kana  # kana identity unit
    if kana not in skk().valid_readings:
        raise DecodeError(f"unit {chunk!r}: {kana!r} is not in the SKK reading table")
    candidates = HOMOPHONE.backward(kana)
    if not 0 <= index < len(candidates):
        raise DecodeError(
            f"candidate index {index} out of range for {kana!r} "
            f"({len(candidates)} candidates)"
        )
    return candidates[index]


def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
    """The kana's SKK candidates, or — for a kana run that is no SKK
    reading — the kana itself (a kana-identity unit), never an empty set.
    Keyed semantics whatever the mode: no digit is a selector here."""
    del selector_mode
    kana = KEYSTROKE.backward(chunk)[0]
    candidates = HOMOPHONE.backward(kana)
    if candidates:
        return UnitCandidates(reading=kana, candidates=candidates)
    return UnitCandidates(reading=kana, candidates=(kana,), identity=True)


def units() -> Iterator[DomainUnit]:
    """docs/10 §9.4: every SKK reading (table order) typed in kana, no
    index: decoded alone, the unit is the kana itself."""
    for reading in skk().candidates_by_reading:
        yield KEYSTROKE.forward(reading)[0], None, reading


SURFACE = Surface(
    language=ja.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(HOMOPHONE.name, KEYSTROKE.name),
    alphabet=ALPHABET,
    tables=("ja_skk.tsv", "ja_romaji.tsv", layout.TABLE_FILE),
    homophone_layer=True,
    selector_modes=SELECTOR_MODES,
    encode_word=encode_word,
    encode_native=encode_native,
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    gloss=ja_romaji.jmdict_gloss,
    units=units,
)
