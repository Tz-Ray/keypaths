"""Key schema, validation, (de)serialization, and the leakage metric.

The structural schema is expressed as a JSON-Schema-style document and
enforced by a small validator covering exactly the subset used (stdlib
only, per the engineering rules).  The surface rules of key format 1.1
(docs/07 §2) are then checked against the (language, layout) registry:

- `keypath` is "1.0" or "1.1"; encode emits KEY_VERSION ("1.1");
- `source_language` and each segment `language` are registered languages;
- a segment's `layout` is registered for its `language`, and its route's
  surface tail (the steps after the leading translate:* hops) is the tail
  registered for that (language, layout);
- a "1.0" key uses only the v1 languages (source, segments and every
  language a translate:a>b step names) and the v1 layouts;
- units on a surface without a homophone layer carry no `homophone_index`
  (any version: the v1.0 encoder never emitted one there, and decode
  never read one);
- on a surface first registered in v2.1 or later (surface ordinal >=
  `registry.STRICT_SELECTOR_ORDINAL`), a segment's `selector_mode` is one
  of the surface's `selector_modes` (docs/10 §2.1; every such surface is
  keyed-only).  The v2.0 surfaces keep their v2.0 behaviour, which ignores
  the mode on a keyed-only surface, so no shipped key changes.

Translation hops themselves (known names, connectivity) are checked by
decode, which walks them.
"""
from __future__ import annotations

import json
from typing import Any, NoReturn

from keypath import registry
from keypath.errors import KeyValidationError

KEY_VERSION = "1.1"
KEY_VERSIONS = ("1.0", "1.1")

# docs/07 §2: what a "1.0" key may name.
V1_LANGUAGES = ("zh", "ja", "es", "en")
V1_LAYOUTS = ("zh_daqian", "ja_romaji", "es_accent", "en_identity")

UNIT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["len"],
    "properties": {
        "len": {"type": "integer", "minimum": 1},
        "homophone_index": {"type": "integer", "minimum": 0},
    },
}

LITERAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["tier", "text"],
    "properties": {
        "tier": {"const": 3},
        "text": {"type": "string"},
    },
}

TRANSLATION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["tier"],
    "properties": {
        "tier": {"type": "integer", "enum": [1, 2, 3]},
        "index": {"type": "integer", "minimum": 0},
        "engine": {"type": "string"},
        "patch": {"type": "array", "items": {"type": "array", "minItems": 3}},
        "text": {"type": "string"},
    },
    "anyOf": [
        {"properties": {"tier": {"const": 1}}, "required": ["index"]},
        {"properties": {"tier": {"const": 2}}, "required": ["engine", "patch"]},
        {"properties": {"tier": {"const": 3}}, "required": ["text"]},
    ],
}

WORD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "anyOf": [{"required": ["units"]}, {"required": ["literal"]}],
    "properties": {
        "units": {"type": "array", "items": UNIT_SCHEMA},
        "literal": LITERAL_SCHEMA,
        "translation": TRANSLATION_SCHEMA,
        "translations": {
            "type": "array",
            "items": TRANSLATION_SCHEMA,
            "minItems": 1,
        },
    },
}

SEGMENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["language", "layout", "route", "selector_mode", "words"],
    "properties": {
        "language": {"type": "string"},
        "layout": {"type": "string"},
        "route": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        "selector_mode": {"enum": ["keyed", "inline"]},
        "hint": {"type": "string"},
        "words": {"type": "array", "items": WORD_SCHEMA},
    },
}

KEY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["keypath", "tables_sha256", "source_language", "segments"],
    "properties": {
        "keypath": {"enum": list(KEY_VERSIONS)},
        "tables_sha256": {"type": "string", "minLength": 64, "maxLength": 64},
        "source_language": {"type": "string"},
        "segments": {"type": "array", "items": SEGMENT_SCHEMA},
    },
}

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "boolean": bool,
}


def _fail(path: str, message: str) -> NoReturn:
    raise KeyValidationError(f"{path or '$'}: {message}")


def _check(value: Any, schema: dict[str, Any], path: str) -> None:
    if "const" in schema and value != schema["const"]:
        _fail(path, f"expected {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        _fail(path, f"{value!r} not one of {schema['enum']}")
    typ = schema.get("type")
    if typ == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            _fail(path, f"expected integer, got {type(value).__name__}")
    elif typ is not None and not isinstance(value, _TYPES[typ]):
        _fail(path, f"expected {typ}, got {type(value).__name__}")
    if "minimum" in schema and value < schema["minimum"]:
        _fail(path, f"{value!r} < minimum {schema['minimum']}")
    if "minLength" in schema and len(value) < schema["minLength"]:
        _fail(path, f"length {len(value)} < minLength {schema['minLength']}")
    if "maxLength" in schema and len(value) > schema["maxLength"]:
        _fail(path, f"length {len(value)} > maxLength {schema['maxLength']}")
    if "minItems" in schema and len(value) < schema["minItems"]:
        _fail(path, f"{len(value)} items < minItems {schema['minItems']}")
    if "anyOf" in schema:
        for sub in schema["anyOf"]:
            try:
                _check(value, sub, path)
                break
            except KeyValidationError:
                continue
        else:
            _fail(path, f"matches no allowed alternative of {schema['anyOf']}")
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                _fail(path, f"missing required field {req!r}")
        for name, sub in schema.get("properties", {}).items():
            if name in value:
                _check(value[name], sub, f"{path}.{name}")
    if typ == "array" and "items" in schema:
        for i, item in enumerate(value):
            _check(item, schema["items"], f"{path}[{i}]")


def validate_key(key: Any) -> None:
    """Raise KeyValidationError unless `key` conforms to the key schema and
    names only registered surfaces (docs/07 §2)."""
    _check(key, KEY_SCHEMA, "$")
    _check_surfaces(key)


def _check_surfaces(key: dict[str, Any]) -> None:
    v1 = key["keypath"] == "1.0"
    source = key["source_language"]
    if registry.language(source) is None:
        _fail("$.source_language", f"{source!r} not one of {list(registry.LANGUAGES)}")
    if v1 and source not in V1_LANGUAGES:
        _fail("$.source_language", f"{source!r} is not a v1 language, so a 1.0 key "
              f"cannot use it (v1: {list(V1_LANGUAGES)})")
    for si, segment in enumerate(key["segments"]):
        path = f"$.segments[{si}]"
        lang, layout = segment["language"], segment["layout"]
        if registry.language(lang) is None:
            _fail(f"{path}.language", f"{lang!r} not one of {list(registry.LANGUAGES)}")
        if v1 and lang not in V1_LANGUAGES:
            _fail(f"{path}.language", f"{lang!r} is not a v1 language, so a 1.0 key "
                  f"cannot use it (v1: {list(V1_LANGUAGES)})")
        if v1 and layout not in V1_LAYOUTS:
            _fail(f"{path}.layout", f"{layout!r} is not a v1 layout, so a 1.0 key "
                  f"cannot use it (v1: {list(V1_LAYOUTS)})")
        surface = registry.surface(lang, layout)
        if surface is None:
            _fail(f"{path}.layout", f"{layout!r} is not a layout registered for "
                  f"{lang!r} (registered: {list(registry.layouts_for(lang))})")
        hop_steps, tail = registry.split_route(segment["route"])
        if v1:
            for step in hop_steps:
                for code in step.removeprefix(registry.HOP_PREFIX).split(">"):
                    if code not in V1_LANGUAGES:
                        _fail(f"{path}.route", f"hop {step!r} names {code!r}, which is "
                              "not a v1 language, so a 1.0 key cannot use it "
                              f"(v1: {list(V1_LANGUAGES)})")
        if tail != surface.route_tail:
            _fail(f"{path}.route", f"surface steps {list(tail)} are not the route tail "
                  f"{list(surface.route_tail)} registered for {surface.name}")
        mode = segment["selector_mode"]
        if mode not in surface.selector_modes:
            ordinal = registry.surface_ordinal(lang, layout)
            if ordinal is not None and ordinal >= registry.STRICT_SELECTOR_ORDINAL:
                _fail(f"{path}.selector_mode", f"{mode!r} is not a selector mode of "
                      f"{surface.name} (its modes: {list(surface.selector_modes)}; "
                      "docs/10 §2.1)")
        if not surface.homophone_layer:
            for wi, word in enumerate(segment["words"]):
                for ui, unit in enumerate(word.get("units", [])):
                    if "homophone_index" in unit:
                        _fail(f"{path}.words[{wi}].units[{ui}]",
                              f"surface {surface.name} has no homophone layer; its "
                              "units must not carry homophone_index")


def dumps_key(key: dict[str, Any]) -> str:
    validate_key(key)
    return json.dumps(key, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def loads_key(text: str) -> dict[str, Any]:
    try:
        key = json.loads(text)
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        # RecursionError: nesting past json's limit; ValueError: e.g. an
        # integer past the int digit limit.  Both are malformed JSON here.
        raise KeyValidationError(f"key is not valid JSON: {exc}") from exc
    validate_key(key)
    return key


def patch_chars(translation: dict[str, Any]) -> int:
    """Characters a tier-2 record stores in its patch (06 §6 leakage).  A span
    that is not [start, end, text] counts 0: the schema only asks for
    3-item arrays, decode rejects any other span (mockmt.apply_patch,
    DecodeError), and analyze must report that, not crash on it."""
    patch = translation.get("patch")
    if not isinstance(patch, list):
        return 0
    return sum(
        len(span[2])
        for span in patch
        if isinstance(span, list) and len(span) == 3 and isinstance(span[2], str)
    )


def compute_leakage(key: dict[str, Any], normalized_length: int) -> float:
    """Fraction of the normalized plaintext living in tier-2 patches and
    tier-3 literals (docs/06 §6).  0.0 = fully index-encoded."""
    if normalized_length <= 0:
        return 0.0
    leaked = 0
    for segment in key.get("segments", []):
        for word in segment.get("words", []):
            literal = word.get("literal")
            if literal is not None:
                leaked += len(literal["text"])
            translation = word.get("translation")
            if translation is not None:
                if translation.get("tier") == 2:
                    leaked += patch_chars(translation)
                elif translation.get("tier") == 3:
                    leaked += len(translation.get("text", ""))
    return leaked / normalized_length
