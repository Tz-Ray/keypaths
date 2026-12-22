"""The walk evaluator: encode walks plaintext -> keystrokes recording every
branch choice in the key; decode replays the recorded route in reverse.

A route is [translate hops...] + [surface tail].  Hops are directed
lexicon edges (English is the pivot: es->zh goes es>en, en>zh).  The
surface is a registered (language, layout) pair (keypath.registry,
docs/07 §3) whose module does the word encode and unit decode: the walk
itself knows no language or layout, except the tier-2 restriction below.
Every step is a table lookup — the implicit graph is never materialized.

Segment text reconstruction (docs/07 §3 joiner rule): adjacent WORD parts
are joined with a single ASCII space iff the message's source language is
in SPACED; literal parts carry their exact text and suppress the joiner on
both sides.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from keypath import mockmt, registry
from keypath.editions import Manifest, current_manifest, require_listed, verify_edition
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keyspec import KEY_VERSION, compute_leakage, validate_key
from keypath.normalize import normalize
from keypath.tables import pinned_table_paths
from keypath.surfaces.base import (
    Assembled,
    Encoded,
    EncodeOptions,
    Surface,
    assemble_words,
    is_spaced,
    tokens_to_items,
)

# docs/07 §2: tier-2 free translation (mockmt-1) exists only on the surface
# (zh, zh_daqian), reached by exactly the single hop en>zh.
TIER2_SURFACE = ("zh", "zh_daqian")
TIER2_HOPS = (("en", "zh"),)

SELECTOR_MODES = ("keyed", "inline")
TRANSLATION_MODES = ("lexicon", "free")
# The fields of one `segments` spec entry (encode's docstring); any other is
# refused, so a misspelt field is never silently ignored.
SEGMENT_SPEC_KEYS = (
    "length", "route", "layout", "selector_mode", "translation_mode",
    "zh_segmentation", "zh_words", "hint",
)


def _hop_langs(src: str, dst: str) -> list[tuple[str, str]]:
    """Hop sequence from source to route language (English pivots)."""
    if src == dst:
        return []
    if registry.hop(src, dst) is not None:
        return [(src, dst)]
    if registry.hop(src, "en") is not None and registry.hop("en", dst) is not None:
        return [(src, "en"), ("en", dst)]
    raise EncodeError(f"no translation route {src}->{dst}")


def _hop_names(hops: Sequence[tuple[str, str]]) -> list[str]:
    return [registry.HOPS[h].name for h in hops]


def _is_tier2_path(hops: Sequence[tuple[str, str]], surface: Surface) -> bool:
    return tuple(hops) == TIER2_HOPS and (surface.language, surface.layout) == TIER2_SURFACE


@dataclass(frozen=True)
class EncodeResult:
    ciphertext: str
    key: dict[str, Any]
    leakage: float


# ============================================================ encode entry

@pinned_table_paths()
def encode(
    plaintext: str,
    source_language: str = "zh",
    *,
    route_language: str | None = None,
    layout: str | None = None,
    translation_mode: str = "lexicon",
    readings: Sequence[str] | None = None,
    segments: Sequence[dict[str, Any]] | None = None,
    selector_mode: str = "keyed",
    zh_segmentation: str = "greedy",
    zh_words: Sequence[str] | None = None,
    hint: str | None = None,
) -> EncodeResult:
    """Encode `plaintext`, returning ciphertext + key (the recorded walk).

    route_language: ciphertext-side language (default: source language).
    layout: the IME layout of that language (default: its default layout,
      docs/07 §3); must be registered for it, else EncodeError.
    translation_mode: 'lexicon' (per-word tier-1 indices) or 'free'
      (segment-level tier-2 patch against mockmt-1; en>zh onto
      (zh, zh_daqian) only).
    readings: optional explicit per-character readings (zh->zh only).
    segments: optional multi-segment spec — a list of
      {"length": chars-of-normalized-text, "route": lang, "layout"?: ...,
       "selector_mode"?: ..., "translation_mode"?: ..., "hint"?: ...,
       "zh_segmentation"?: ..., "zh_words"?: ...} consumed in order;
      lengths must cover the normalized text exactly.  With `segments`,
      the single-segment keywords (route_language, layout, selector_mode,
      translation_mode, zh_segmentation, zh_words, hint) are not used.
    selector_mode: 'keyed' (indices in the key) or 'inline' (public digit
      selector in the ciphertext; ja only).
    zh_segmentation: word-level zh split — 'greedy' (longest match) or
      'lattice' (best path over the tsi.csv lattice).
    zh_words: explicit zh segmentation (must concatenate to the text);
      the split itself is keyed information (docs/01 §2.3).
    hint: optional puzzle-setter flavor text stored on the segment.
    """
    try:
        plaintext.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise EncodeError(f"plaintext is not valid Unicode: {exc}") from exc
    if registry.language(source_language) is None:
        raise EncodeError(f"unknown source language {source_language!r}")

    text = normalize(plaintext, source_language)
    if segments is not None and (
        not isinstance(segments, (list, tuple))
        or not all(isinstance(spec, dict) for spec in segments)
    ):
        raise EncodeError("segments must be a list of segment objects")
    # The hint is stored in the key verbatim, and a key must stay a writable
    # UTF-8 JSON document: check it like the plaintext, before any work.
    for spec_hint in [hint] if segments is None else [s.get("hint") for s in segments]:
        if isinstance(spec_hint, str):
            try:
                spec_hint.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise EncodeError(f"hint is not valid Unicode: {exc}") from None
    if segments is None:
        segments = [
            {
                "length": len(text),
                "route": route_language or source_language,
                "layout": layout,
                "selector_mode": selector_mode,
                "translation_mode": translation_mode,
                "zh_segmentation": zh_segmentation,
                "zh_words": zh_words,
                "hint": hint,
            }
        ]
    lengths: list[int] = []
    for si, spec in enumerate(segments):
        unknown = [name for name in spec if name not in SEGMENT_SPEC_KEYS]
        if unknown:
            raise EncodeError(
                f"segment {si}: unknown segment field{'s' if len(unknown) > 1 else ''} "
                f"{', '.join(repr(name) for name in unknown)} "
                f"(fields: {', '.join(SEGMENT_SPEC_KEYS)})"
            )
        length = spec.get("length")
        if type(length) is not int:  # not a bool, a float, a numeric string
            raise EncodeError(
                f"segment length must be an integer, got {length!r} (segment {si})"
            )
        lengths.append(length)
    total = sum(lengths)
    if text and total != len(text):
        raise EncodeError(
            f"segment lengths sum to {total}, normalized text has {len(text)} chars"
        )

    # docs/07 §1.3/§1.5(b): the key is stamped with the current manifest,
    # and each segment must read only tables that manifest lists.
    edition = current_manifest()
    key_segments: list[dict[str, Any]] = []
    cipher_parts: list[str] = []
    pos = 0
    for spec, length in zip(segments, lengths):
        if length < 0:
            raise EncodeError(f"segment length must be non-negative, got {length}")
        chunk = text[pos : pos + length]
        pos += length
        if not chunk:
            continue
        segment, keys = _encode_segment(
            chunk,
            source_language,
            spec.get("route", source_language),
            edition=edition,
            si=len(key_segments),
            layout=spec.get("layout"),
            selector_mode=spec.get("selector_mode", "keyed"),
            translation_mode=spec.get("translation_mode", "lexicon"),
            readings=readings if len(segments) == 1 else None,
            zh_segmentation=spec.get("zh_segmentation") or "greedy",
            zh_words=spec.get("zh_words"),
            hint=spec.get("hint"),
        )
        key_segments.append(segment)
        cipher_parts.append(keys)

    key: dict[str, Any] = {
        "keypath": KEY_VERSION,
        "tables_sha256": edition.sha256,
        "source_language": source_language,
        "segments": key_segments,
    }
    validate_key(key)
    ciphertext = "".join(cipher_parts)
    return EncodeResult(ciphertext, key, compute_leakage(key, len(text)))


def _resolve_surface(route_language: Any, layout: Any) -> Surface:
    """The surface a segment spec names: (route language, layout or the
    language's default layout)."""
    lang = registry.language(route_language)
    if lang is None:
        raise EncodeError(f"unknown route language {route_language!r}")
    if layout is None:
        layout = lang.default_layout
    surface = registry.surface(lang.code, layout)
    if surface is None:
        raise EncodeError(
            f"layout {layout!r} is not registered for language {lang.code!r} "
            f"(registered: {', '.join(registry.layouts_for(lang.code))})"
        )
    return surface


def _encode_segment(
    text: str,
    source_language: str,
    route_language: str,
    *,
    edition: Manifest,
    si: int,
    layout: str | None,
    selector_mode: str,
    translation_mode: str,
    readings: Sequence[str] | None,
    zh_segmentation: str = "greedy",
    zh_words: Sequence[str] | None = None,
    hint: str | None = None,
) -> tuple[dict[str, Any], str]:
    surface = _resolve_surface(route_language, layout)
    if selector_mode not in SELECTOR_MODES:
        raise EncodeError(f"unknown selector mode {selector_mode!r}")
    if selector_mode not in surface.selector_modes:
        raise EncodeError(
            f"{selector_mode} selector mode is not available on surface {surface.name}"
        )
    if translation_mode not in TRANSLATION_MODES:
        raise EncodeError(f"unknown translation mode {translation_mode!r}")

    hops = _hop_langs(source_language, surface.language)
    try:
        # the decoder's §1.5(b) check, before any table is read
        _require_edition_tables(edition, si, hops, surface)
    except KeyValidationError as exc:
        raise EncodeError(
            f"{exc}: this tables root cannot mint that key (docs/07 §1.5(b))"
        ) from None

    if translation_mode == "free":
        if not _is_tier2_path(hops, surface):
            raise EncodeError(
                "free translation mode (tier 2, mockmt-1) is only the single hop "
                f"en>zh onto (zh, zh_daqian), not {hops} onto {surface.name}"
            )
        words, cipher_parts = _encode_free_en_zh(text, surface)
    elif not hops:
        words, cipher_parts = surface.encode_native(
            text,
            EncodeOptions(
                selector_mode=selector_mode,
                readings=readings,
                zh_segmentation=zh_segmentation,
                zh_words=zh_words,
            ),
        )
    else:
        words, cipher_parts = _encode_chain(
            text, source_language, hops, surface, selector_mode
        )

    segment: dict[str, Any] = {
        "language": surface.language,
        "layout": surface.layout,
        "route": _hop_names(hops) + list(surface.route_tail),
        "selector_mode": selector_mode,
        "words": words,
    }
    if hint is not None:
        segment["hint"] = hint
    return segment, "".join(cipher_parts)


# ========================================================= chain encoders

def _encode_chain(
    text: str,
    source_language: str,
    hops: list[tuple[str, str]],
    surface: Surface,
    selector_mode: str,
) -> Assembled:
    edges = [registry.HOPS[h].edge for h in hops]

    def chain(word: str, hop_i: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str] | None:
        """-> (records, units, keys) or None."""
        if hop_i == len(edges):
            result = surface.encode_word(word, selector_mode)
            if result is None:
                return None
            units, keys = result
            return [], units, keys
        edge = edges[hop_i]
        for candidate in edge.forward(word):
            back = edge.backward(candidate)
            if word not in back:
                continue
            tail = chain(candidate, hop_i + 1)
            if tail is None:
                continue
            records, units, keys = tail
            record = {"tier": 1, "index": back.index(word)}
            return [record] + records, units, keys
        return None

    def encode_word(value: str) -> Encoded | None:
        result = chain(value, 0)
        if result is None:
            return None
        records, units, keys = result
        entry: dict[str, Any] = {"units": units}
        if len(records) == 1:
            entry["translation"] = records[0]
        else:
            entry["translations"] = records
        return entry, keys

    source = registry.LANGUAGES[source_language]
    return assemble_words(tokens_to_items(source.tokenize(text), encode_word), source_language)


def _encode_free_en_zh(text: str, surface: Surface) -> Assembled:
    """Free mode: one tier-2 word covering the whole segment (en>zh onto
    (zh, zh_daqian)): each en word's first zh candidate, then the patch
    from mockmt-1's back-translation to the exact source."""
    en_zh = registry.HOPS[TIER2_HOPS[0]].edge
    zh_parts: list[str] = []
    units: list[dict[str, Any]] = []
    cipher_parts: list[str] = []
    for kind, value in registry.LANGUAGES["en"].tokenize(text):
        if kind != "word":
            continue
        candidates = en_zh.forward(value)
        if not candidates:
            continue
        zh_word = candidates[0]
        encoded = surface.encode_word(zh_word, "keyed")
        if encoded is None:
            raise EncodeError(f"{zh_word!r} is not encodable on {surface.name}")
        word_units, keys = encoded
        units.extend(word_units)
        zh_parts.append(zh_word)
        cipher_parts.append(keys)
    back = mockmt.translate_zh_to_en("".join(zh_parts))
    patch = mockmt.make_patch(back, text)
    word = {
        "translation": {"tier": 2, "engine": mockmt.ENGINE_ID, "patch": patch},
        "units": units,
    }
    return [word], cipher_parts


# ================================================================== decode

def _emit_literal_text(word: dict[str, Any]) -> str:
    text = word["literal"]["text"]
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise DecodeError(f"tier-3 literal in key is not valid Unicode: {exc}") from exc
    return text


def _join_segment_parts(parts: list[tuple[str, str]], joiner: str) -> str:
    out: list[str] = []
    prev_kind = None
    for kind, text in parts:
        if joiner and kind == "word" and prev_kind == "word":
            out.append(joiner)
        out.append(text)
        prev_kind = kind
    return "".join(out)


def _parse_route(segment: dict[str, Any], si: int) -> tuple[list[tuple[str, str]], Surface]:
    """Validate a segment's route; return (hop language pairs, surface).
    (validate_key has already checked the surface and its route tail.)"""
    hop_steps, tail = registry.split_route(segment["route"])
    hops: list[tuple[str, str]] = []
    for step in hop_steps:
        pair = step.removeprefix(registry.HOP_PREFIX).split(">")
        if len(pair) != 2 or registry.hop(pair[0], pair[1]) is None:
            raise DecodeError(f"segment {si}: unknown hop {step!r}")
        hops.append((pair[0], pair[1]))
    surface = registry.surface(segment["language"], segment["layout"])
    if surface is None or tail != surface.route_tail:
        raise DecodeError(f"segment {si}: route {segment['route']} does not match language/layout")
    if hops and hops[-1][1] != surface.language:
        raise DecodeError(f"segment {si}: hops do not end at {surface.language!r}")
    for (_a1, b1), (a2, _b2) in zip(hops, hops[1:]):
        if b1 != a2:
            raise DecodeError(f"segment {si}: hop chain is not connected")
    return hops, surface


def _require_edition_tables(
    edition: Manifest, si: int, hops: list[tuple[str, str]], surface: Surface
) -> None:
    """docs/07 §1.5(b): the edition lists every table the segment reads."""
    for a, b in hops:
        hop = registry.HOPS[(a, b)]
        require_listed(edition, f"segment {si}: hop {hop.name}", hop.tables)
    require_listed(edition, f"segment {si}: surface {surface.name}", surface.tables)


def _has_tier2_record(word: dict[str, Any]) -> bool:
    """Whether a word entry carries a tier-2 record (in either field)."""
    records = list(word.get("translations") or [])
    if word.get("translation") is not None:
        records.append(word["translation"])
    return any(isinstance(r, dict) and r.get("tier") == 2 for r in records)


def _translation_records(word: dict[str, Any], n_hops: int) -> list[dict[str, Any]]:
    if "translations" in word:
        records = word["translations"]
    elif "translation" in word:
        records = [word["translation"]]
    else:
        records = []
    if len(records) != n_hops:
        raise DecodeError(
            f"word has {len(records)} translation records for {n_hops} hops"
        )
    return records


@pinned_table_paths()
def decode(ciphertext: str, key: dict[str, Any]) -> str:
    """Deterministic walk back.  Hard errors, never best-effort."""
    validate_key(key)
    # docs/07 §1.5(a): the key's edition must be known and every table it
    # lists must match its recorded sha256 (TableMismatchError otherwise).
    edition = verify_edition(key["tables_sha256"])
    source_language = key["source_language"]
    joiner = " " if is_spaced(source_language) else ""
    out: list[str] = []
    pos = 0
    for si, segment in enumerate(key["segments"]):
        hops, surface = _parse_route(segment, si)
        _require_edition_tables(edition, si, hops, surface)
        selector_mode = segment["selector_mode"]
        if hops and hops[0][0] != source_language:
            raise DecodeError(
                f"segment {si}: hops start at {hops[0][0]!r}, "
                f"source language is {source_language!r}"
            )
        parts: list[tuple[str, str]] = []
        for word in segment["words"]:
            if "literal" in word:
                parts.append(("verbatim", _emit_literal_text(word)))
                continue
            units = word.get("units")
            if units is None:
                raise DecodeError("word entry has neither literal nor units")
            # docs/07 §2: tier 2 only on (zh, zh_daqian) reached by the single
            # hop en>zh — checked for every segment, hop-free ones included.
            if _has_tier2_record(word) and not _is_tier2_path(hops, surface):
                via = f"via {_hop_names(hops)}" if hops else "with no hops"
                raise DecodeError(
                    f"segment {si}: a tier-2 translation record is only valid on "
                    f"(zh, zh_daqian) reached by the single hop en>zh, not on "
                    f"{surface.name} {via}"
                )
            if not hops:
                _translation_records(word, 0)  # zero hops: zero records
                text, pos = surface.decode_word(ciphertext, pos, units, selector_mode)
                parts.append(("word", text))
                continue
            translation = word.get("translation")
            if translation is not None and translation.get("tier") == 2:
                if translation.get("engine") != mockmt.ENGINE_ID:
                    raise DecodeError(
                        f"unknown translation engine {translation.get('engine')!r}"
                    )
                zh_text, pos = surface.decode_word(ciphertext, pos, units, selector_mode)
                back = mockmt.translate_zh_to_en(zh_text)
                parts.append(("verbatim", mockmt.apply_patch(back, translation["patch"])))
                continue
            records = _translation_records(word, len(hops))
            current, pos = surface.decode_word(ciphertext, pos, units, selector_mode)
            for (a, b), record in zip(reversed(hops), reversed(records)):
                if record.get("tier") != 1:
                    raise DecodeError(
                        f"unsupported translation tier {record.get('tier')!r} in chain"
                    )
                candidates = registry.HOPS[(a, b)].edge.backward(current)
                index = record.get("index")
                if not isinstance(index, int) or isinstance(index, bool) or not (
                    0 <= index < len(candidates)
                ):
                    raise DecodeError(
                        f"translation index {index!r} out of range for {current!r} "
                        f"({len(candidates)} candidates)"
                    )
                current = candidates[index]
            parts.append(("word", current))
        out.append(_join_segment_parts(parts, joiner))
    if pos != len(ciphertext):
        raise DecodeError(
            f"{len(ciphertext) - pos} unconsumed ciphertext characters"
        )
    return "".join(out)
