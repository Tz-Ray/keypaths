"""zh surfaces on which each character has one code (docs/10 §3.4): Cangjie
and Quick (M13), whose codes are shapes, and Jyutping (M16), whose "code"
is the character's one Cantonese reading.

`make_surface` builds one over a code edge (`shape:<layout>`, or
`homophone:zh_jyutping`: character <-> its code, the code's candidates in
table order) and that layout's keystroke edge (code <-> keys, which
validates a chunk).  Route tail = the two edge names.

- **Text domain** is zh's (keypath.surfaces.zh): zh normalization and the
  zh segmentation (greedy / lattice / explicit `zh_words`).  The bopomofo
  `readings` option has no meaning here and raises EncodeError; tier-2
  free mode is refused by walk (docs/07 §2).
- **Units.** Each character of a word is one unit: the keys of its code,
  with `homophone_index` = its position in the code's candidate list (on
  a shape layer the field means "candidate index", docs/10 §2.1).  A word
  containing a character with no code is one tier-3 literal (word
  granularity, as on Dàqiān and hanja conversion); in a translation chain
  such a target makes `encode_word` return None, so `_encode_chain` falls
  through to the next candidate.
- **Decode.** A chunk is well-formed iff it is a code of the table; its
  reading is the code; `romanize`, if given, renders the code's radicals
  (display only; Jyutping has none, docs/10 §8.2); `--gloss` uses
  CC-CEDICT.
- `units()` enumerates every (code, candidate index) pair in table order
  (docs/10 §9.4, the conformance kit).
"""
from __future__ import annotations

from typing import Callable, Iterator

from keypath.edges.base import Edge
from keypath.errors import DecodeError, EncodeError, LayoutError
from keypath.surfaces import zh
from keypath.surfaces.base import (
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


def make_surface(
    *,
    layout: str,
    code: Edge,
    keystroke: Edge,
    codes: Callable[[], Iterator[tuple[str, tuple[str, ...]]]],
    alphabet: frozenset[str],
    layout_tables: tuple[str, ...],
    romanize: Callable[[str], str | None] | None,
    unit_noun: str = "code",
) -> Surface:
    """A zh surface whose characters each have one code.

    code:      char -> (its code,) or (); code -> its candidates in order.
    keystroke: code -> (keys,); keys -> (code,) or LayoutError (malformed
               or not a code of the table).
    codes:     every (code, candidates) of the table, in table order (the
               `units()` domain).
    romanize:  the reading line's second rendering, or None for none.
    unit_noun: what a unit types, as messages name it ("code", or
               "Jyutping reading").
    """
    name = f"({zh.LANGUAGE.code}, {layout})"

    def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
        """A zh word's units, or None when some character has no code."""
        del selector_mode  # keyed only
        if not word:
            return None
        units: list[Unit] = []
        keys_parts: list[str] = []
        for char in word:
            found = code.forward(char)
            if not found:
                return None
            candidates = code.backward(found[0])
            keys = keystroke.forward(found[0])[0]
            units.append({"len": len(keys), "homophone_index": candidates.index(char)})
            keys_parts.append(keys)
        return units, "".join(keys_parts)

    def encode_native(text: str, options: EncodeOptions) -> Assembled:
        """A hop-free zh segment: the zh word split, each word encoded or
        one tier-3 literal."""
        if options.readings is not None:
            raise EncodeError(
                f"explicit readings (bopomofo) are not available on surface {name}: "
                f"it types each character's {unit_noun} (docs/10 §3.4)"
            )
        items: list[Item] = []
        for word in zh.segment(text, options.zh_segmentation, options.zh_words):
            encoded = word_entry(encode_word(word, options.selector_mode))
            items.append(("word", word, encoded) if encoded is not None else ("sep", word, None))
        return assemble_words(items, zh.LANGUAGE.code)

    def parse(chunk: str) -> tuple[str, tuple[str, ...]]:
        """(the code the chunk types, its candidates); LayoutError if the
        chunk is not a code of the table."""
        typed = keystroke.backward(chunk)[0]
        candidates = code.backward(typed)
        if not candidates:
            raise LayoutError(f"unit {chunk!r}: {unit_noun} {typed!r} has no candidates")
        return typed, candidates

    def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
        del selector_mode
        try:
            typed, candidates = parse(chunk)
        except LayoutError as exc:
            raise DecodeError(f"malformed unit {chunk!r}: {exc}") from exc
        index = unit.get("homophone_index")
        if index is None:
            raise DecodeError(f"unit {chunk!r} missing homophone_index")
        if not 0 <= index < len(candidates):
            raise DecodeError(
                f"homophone_index {index} out of range for {typed!r} "
                f"({len(candidates)} candidates)"
            )
        return candidates[index]

    def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
        del selector_mode
        typed, candidates = parse(chunk)
        return UnitCandidates(reading=typed, candidates=candidates)

    def units() -> Iterator[DomainUnit]:
        """docs/10 §9.4: every code or reading (table order), typed on this
        layout, with each candidate index and candidate."""
        for typed, candidates in codes():
            keys = keystroke.forward(typed)[0]
            for index, candidate in enumerate(candidates):
                yield keys, index, candidate

    return Surface(
        language=zh.LANGUAGE.code,
        layout=layout,
        route_tail=(code.name, keystroke.name),
        alphabet=alphabet,
        tables=zh.TEXT_TABLES + layout_tables,
        homophone_layer=True,
        selector_modes=("keyed",),
        encode_word=encode_word,
        encode_native=encode_native,
        decode_unit=decode_unit,
        candidates_for=candidates_for,
        gloss=zh.cedict_gloss,
        romanize=romanize,
        units=units,
    )
