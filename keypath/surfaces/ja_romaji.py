"""Surface (ja, ja_romaji): romaji IME over SKK candidates (docs/06 §4.2).

Route tail `homophone:ja`, `keystroke:ja_romaji`.  A ja word is ONE unit:
its romaji run, plus — in `inline` selector mode — one public digit 1-9
selecting the candidate (no `homophone_index` in the key).  A kana run
that is no SKK word rides as a kana-identity unit (the kana is its own
reading; no index).
"""
from __future__ import annotations

from typing import Iterator

from keypath.edges.ja_homophone import JaHomophoneEdge
from keypath.edges.ja_keystroke import JaKeystrokeEdge
from keypath.errors import DecodeError, LayoutError
from keypath.surfaces import ja
from keypath.surfaces.base import (
    LOWER,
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
from keypath.tables import ja_romaji as _ja_romaji_table
from keypath.tables import jmdict, skk

LAYOUT = "ja_romaji"

# docs/07 §4: a-z (+ 1-9 inline selectors)
ALPHABET = frozenset(LOWER + "123456789")

HOMOPHONE = JaHomophoneEdge()
KEYSTROKE = JaKeystrokeEdge()


def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
    """A ja word becomes ONE unit: romaji run (+ inline selector digit)."""
    for reading in HOMOPHONE.forward(word):
        candidates = HOMOPHONE.backward(reading)
        if word not in candidates:
            continue
        index = candidates.index(word)
        try:
            romaji = KEYSTROKE.forward(reading)[0]
        except LayoutError:
            continue
        if selector_mode == "inline":
            if index > 8:
                continue  # digits select candidates 1-9 only
            return [{"len": len(romaji) + 1}], romaji + str(index + 1)
        return [{"len": len(romaji), "homophone_index": index}], romaji
    return None


def kana_identity(kana: str) -> EncodedWord | None:
    """A kana run is its own reading: one unit, no candidate selection."""
    try:
        romaji = KEYSTROKE.forward(kana)[0]
    except LayoutError:
        return None
    return [{"len": len(romaji)}], romaji


def _kana_chars() -> frozenset[str]:
    return frozenset("".join(_ja_romaji_table().kana_to_romaji) + "っ")


def encode_native(text: str, options: EncodeOptions) -> Assembled:
    """Greedy SKK word match; kana runs ride as identity units; the rest
    falls to tier-3 literals."""
    table = skk()
    kana = _kana_chars()
    items: list[Item] = []
    i = 0
    while i < len(text):
        matched = None
        for length in range(min(table.max_word_len, len(text) - i), 0, -1):
            candidate = text[i : i + length]
            if candidate in table.readings_by_word:
                matched = candidate
                break
        if matched is not None:
            result = encode_word(matched, options.selector_mode)
            if result is not None:
                items.append(("word", matched, word_entry(result)))
                i += len(matched)
                continue
        if text[i] in kana:
            j = i
            while j < len(text) and text[j] in kana:
                j += 1
            run = text[i:j]
            result = kana_identity(run)
            if result is None:
                # unrepresentable っ placement: char-by-char, literal fallback
                for ch in run:
                    single = kana_identity(ch)
                    if single is None:
                        items.append(("sep", ch, None))
                    else:
                        items.append(("word", ch, word_entry(single)))
            else:
                items.append(("word", run, word_entry(result)))
            i = j
        else:
            items.append(("sep", text[i], None))
            i += 1
    return assemble_words(items, ja.LANGUAGE.code)


def _split_inline(chunk: str, selector_mode: str) -> tuple[str, int | None]:
    """-> (romaji, 0-based public selector index or None)."""
    if selector_mode == "inline" and chunk and chunk[-1].isdigit():
        digit = chunk[-1]
        if digit == "0":
            raise LayoutError(f"invalid inline selector 0 in unit {chunk!r}")
        return chunk[:-1], int(digit) - 1
    return chunk, None


def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
    index: int | None
    if selector_mode == "inline":
        if unit.get("homophone_index") is not None:
            raise DecodeError("inline segment unit must not carry homophone_index")
        try:
            romaji, index = _split_inline(chunk, selector_mode)
        except LayoutError as exc:
            raise DecodeError(str(exc)) from exc
    else:
        romaji, index = chunk, unit.get("homophone_index")
    try:
        kana = KEYSTROKE.backward(romaji)[0]
    except LayoutError as exc:
        raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc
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
    """A chunk ending in a digit (inline mode) is a publicly selected unit;
    inline without a digit is a kana-identity unit; keyed: the kana's SKK
    candidates, or — for a kana run that is no SKK reading — the kana
    itself (a kana-identity unit, 06 M4), never an empty set."""
    romaji, selected = _split_inline(chunk, selector_mode)
    kana = KEYSTROKE.backward(romaji)[0]
    if selected is not None:
        if kana not in skk().valid_readings:
            raise LayoutError(f"unit {chunk!r}: {kana!r} is not in the SKK reading table")
        candidates = HOMOPHONE.backward(kana)
        if selected >= len(candidates):
            raise LayoutError(
                f"unit {chunk!r}: selector {selected + 1} out of range for {kana!r} "
                f"({len(candidates)} candidates)"
            )
        return UnitCandidates(reading=kana, candidates=candidates, selected=selected)
    candidates = () if selector_mode == "inline" else HOMOPHONE.backward(kana)
    if candidates:
        return UnitCandidates(reading=kana, candidates=candidates)
    return UnitCandidates(reading=kana, candidates=(kana,), identity=True)


def units() -> Iterator[DomainUnit]:
    """docs/10 §9.4: every SKK reading (table order) typed in romaji, no
    index: decoded alone, the unit is the kana itself."""
    for reading in skk().candidates_by_reading:
        yield KEYSTROKE.forward(reading)[0], None, reading


def jmdict_gloss(word: str, reading: str = "") -> tuple[str, ...]:
    """JMdict glosses of a ja word (`keypath lookup --gloss`); they do not
    depend on the kana reading the unit spelled."""
    del reading
    return jmdict().glosses_by_word.get(word, ())


SURFACE = Surface(
    language=ja.LANGUAGE.code,
    layout=LAYOUT,
    route_tail=(HOMOPHONE.name, KEYSTROKE.name),
    alphabet=ALPHABET,
    tables=("ja_skk.tsv", "ja_romaji.tsv"),
    homophone_layer=True,
    selector_modes=("keyed", "inline"),
    encode_word=encode_word,
    encode_native=encode_native,
    decode_unit=decode_unit,
    candidates_for=candidates_for,
    gloss=jmdict_gloss,
    units=units,
)
