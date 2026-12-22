"""kp1 — the compact key transport (docs/10 §2.2, CLI §8.5).

kp1 carries one 1.0 or 1.1 key object as a short, canonical,
table-independent string.  Key JSON stays the normative key; kp1 never
names a surface or edition the key does not.

**Text form.** `kp1.` + base64url(payload ‖ check) (RFC 4648 §5,
unpadded), check = the first 3 bytes of SHA-256(payload).  Only canonical
base64url is read: no character outside `A-Z a-z 0-9 - _`, no length
≡ 1 (mod 4), no non-zero unused bits in the last character.

**Payload** (docs/10 §2.2's table): u8 format 0x01; uv version (0 = "1.0",
1 = "1.1"); the first 6 bytes of the edition digest; uv source language
ordinal; uv segment count; per segment uv surface ordinal, uv hop count H,
H × uv hop-source language ordinals, u8 flags (bit 0 inline, bit 1 hint),
str hint iff flags bit 1, uv word count; per word u8 tag (bit 0 literal
body, bits 1-2 records none/translation/translations, bit 3 records field
first in the JSON), the body (literal: str; units: uv U, then per unit
uv 2·len + has_index and, iff has_index, uv homophone_index), then the
records (form 1: one record; form 2: uv N ≥ 1, then N records); a record
is uv tier, then tier 1: uv index; tier 2: str engine, uv P, P × (uv
start, uv end, str text); tier 3: str text.

`uv` is unsigned LEB128 for 0 … 2³²−1 (at most 5 bytes, a 5th byte
≤ 0x0F, minimal form); `str` is a uv byte length then that many bytes of
well-formed UTF-8.  Ordinals index the registry lists, which are
append-only (docs/10 §1.3): `registry.LANGUAGES` and `registry.SURFACES`
in registration order.

**Functions.**
- `payload(key)` and `text(data)` are the raw encoders; `parse(s,
  accepted)` is the raw decoder (every unpack check but the last, then
  `validate_key`).  None of them calls `pack` or `unpack` or another raw
  function.
- `unpack(s, accepted)` = `parse`, then require `text(payload(key)) ==
  s`.  It reads no table and no ciphertext: only the ordinal lists and
  `accepted`, the set of accepted edition digests (default: every edition
  under the tables root, docs/07 §1.5).
- `pack(key, accepted)` is defined only for keys that survive the round
  trip: `validate_key`, `text(payload(key))`, then require
  `dumps_key(parse(s)) == dumps_key(key)`.
- `strip_hints(key)` is the key with every segment's `hint` removed
  (`keypath key pack --no-hints`).

Every failure is `KeyValidationError`.  kp1 accepts exactly what
`validate_key` accepts: hop registration, the chain's start at
`source_language` and the edition's table list stay decode's checks, so
an unpacked key may still be refused by decode, exactly as key JSON may.
"""
from __future__ import annotations

import base64
import hashlib
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any, NoReturn

from keypath import registry
from keypath.editions import known_editions
from keypath.errors import KeyValidationError
from keypath.keyspec import dumps_key, validate_key

PREFIX = "kp1."
FORMAT = 0x01
CHECK_BYTES = 3
EDITION_BYTES = 6
UV_MAX = 2**32 - 1          # every uv, and the unit word 2·len + has_index
LEN_MAX = 2**31 - 1         # a unit's len (so 2·len + 1 fits a uv)
UV_MAX_BYTES = 5
UV_LAST_BYTE_MAX = 0x0F     # the 5th byte carries bits 28-31 only

# The key versions, by their payload number.
VERSIONS: tuple[str, ...] = ("1.0", "1.1")

# Segment flags.
FLAG_INLINE = 0x01
FLAG_HINT = 0x02
FLAGS_KNOWN = FLAG_INLINE | FLAG_HINT

# Word tags.
TAG_LITERAL = 0x01
TAG_RECORDS_SHIFT = 1
TAG_RECORDS_MASK = 0x06
TAG_RECORDS_FIRST = 0x08
TAG_KNOWN = TAG_LITERAL | TAG_RECORDS_MASK | TAG_RECORDS_FIRST
RECORDS_NONE, RECORDS_ONE, RECORDS_MANY = 0, 1, 2
RECORD_FIELDS = {RECORDS_ONE: "translation", RECORDS_MANY: "translations"}

# RFC 4648 §5, the URL- and filename-safe alphabet.
BASE64URL_ALPHABET = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
)
# What a caller trims before unpacking (the codec itself trims nothing):
# the WHATWG "ASCII whitespace" set, tab, LF, FF, CR and space.
ASCII_WHITESPACE = "\t\n\x0c\r "


def _fail(message: str) -> NoReturn:
    raise KeyValidationError(f"kp1: {message}")


# ================================================================ editions

def accepted_digests(root: Path | None = None) -> frozenset[str]:
    """The accepted edition digests under the tables root (docs/07 §1.5):
    `VERSIONS.md` plus every edition file, deduplicated by sha256."""
    return frozenset(known_editions(root))


def edition_prefix(digest: str) -> bytes:
    """The 6 bytes kp1 names an edition by: the first 6 bytes of the
    binary sha256 that `digest` (64 hex digits) spells."""
    if not isinstance(digest, str) or len(digest) != 64:
        _fail(f"tables_sha256 {digest!r} is not a 64-digit sha256")
    try:
        return bytes.fromhex(digest)[:EDITION_BYTES]
    except ValueError:
        _fail(f"tables_sha256 {digest!r} is not hexadecimal")


# ================================================================ ordinals

def _languages() -> list[str]:
    return list(registry.LANGUAGES)


def _surfaces() -> list[tuple[str, str]]:
    return list(registry.SURFACES)


# ========================================================== the raw encoders

class _Writer:
    """Appends the payload primitives (docs/10 §2.2) to a byte buffer."""

    def __init__(self) -> None:
        self.out = bytearray()

    def u8(self, value: int) -> None:
        self.out.append(value)

    def uv(self, value: Any, what: str) -> None:
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= UV_MAX:
            _fail(f"{what} {value!r} has no kp1 form (an integer in 0 … 2³²−1 is required)")
        while True:
            low, value = value % 128, value // 128
            if value:
                self.out.append(low + 128)
            else:
                self.out.append(low)
                return

    def string(self, value: Any, what: str) -> None:
        if not isinstance(value, str):
            _fail(f"{what} {value!r} has no kp1 form (a string is required)")
        try:
            data = value.encode("utf-8")
        except UnicodeEncodeError as exc:
            _fail(f"{what} has no UTF-8 form ({exc.reason} at index {exc.start}), "
                  "so it has no kp1 form")
        self.uv(len(data), f"{what} length")
        self.out += data


def _field(obj: Any, name: str, path: str) -> Any:
    if not isinstance(obj, Mapping) or name not in obj:
        _fail(f"{path}: missing {name!r}")
    return obj[name]


def _list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        _fail(f"{path}: expected a list, got {type(value).__name__}")
    return value


def _hop_sources(segment: Mapping[str, Any], path: str,
                 languages: list[str]) -> list[int]:
    """The language ordinals of the segment's hop sources, in route order;
    the route must be a connected chain ending at the segment language,
    followed by the surface's registered tail (else it has no kp1 form)."""
    route = _list(_field(segment, "route", path), f"{path}.route")
    if not all(isinstance(step, str) for step in route):
        _fail(f"{path}.route: every step must be a string")
    hop_steps, tail = registry.split_route(route)
    surface = registry.surface(segment.get("language"), segment.get("layout"))
    if surface is None or tail != surface.route_tail:
        _fail(f"{path}.route: its surface steps {list(tail)} are not a registered "
              "route tail, so it has no kp1 form")
    pairs: list[list[str]] = []
    for step in hop_steps:
        pair = step.removeprefix(registry.HOP_PREFIX).split(">")
        if len(pair) != 2:
            _fail(f"{path}.route: hop {step!r} is not 'translate:a>b', so it has no kp1 form")
        pairs.append(pair)
    for (_a1, b1), (a2, _b2) in zip(pairs, pairs[1:]):
        if b1 != a2:
            _fail(f"{path}.route: the hop chain is not connected, so it has no kp1 form")
    if pairs and pairs[-1][1] != segment["language"]:
        _fail(f"{path}.route: the hop chain does not end at the segment language "
              f"{segment['language']!r}, so it has no kp1 form")
    ordinals: list[int] = []
    for source, _target in pairs:
        if source not in languages:
            _fail(f"{path}.route: hop source {source!r} is not a registered language, "
                  "so it has no kp1 form")
        ordinals.append(languages.index(source))
    return ordinals


def _write_record(w: _Writer, record: Any, path: str) -> None:
    tier = _field(record, "tier", path)
    w.uv(tier, f"{path}.tier")
    if tier == 1:
        w.uv(_field(record, "index", path), f"{path}.index")
    elif tier == 2:
        w.string(_field(record, "engine", path), f"{path}.engine")
        patch = _list(_field(record, "patch", path), f"{path}.patch")
        w.uv(len(patch), f"{path}.patch count")
        for i, span in enumerate(patch):
            where = f"{path}.patch[{i}]"
            if not isinstance(span, list) or len(span) != 3:
                _fail(f"{where}: a patch span is [start, end, text], so {span!r} "
                      "has no kp1 form")
            w.uv(span[0], f"{where} start")
            w.uv(span[1], f"{where} end")
            w.string(span[2], f"{where} text")
    elif tier == 3:
        w.string(_field(record, "text", path), f"{path}.text")
    else:
        _fail(f"{path}.tier: tier {tier!r} has no kp1 form")


def _write_word(w: _Writer, word: Any, path: str) -> None:
    if not isinstance(word, Mapping):
        _fail(f"{path}: a word is an object")
    fields = list(word)
    # A word with both bodies (or both record fields) is refused by pack's
    # round-trip comparison; the payload takes the one decode reads first.
    body = "literal" if "literal" in word else "units" if "units" in word else None
    if body is None:
        _fail(f"{path}: a word has 'units' or 'literal'")
    records = ("translations" if "translations" in word
               else "translation" if "translation" in word else None)
    form = RECORDS_NONE if records is None else (
        RECORDS_MANY if records == "translations" else RECORDS_ONE)
    tag = (TAG_LITERAL if body == "literal" else 0) | (form << TAG_RECORDS_SHIFT)
    if records is not None and fields.index(records) < fields.index(body):
        tag |= TAG_RECORDS_FIRST
    w.u8(tag)
    if body == "literal":
        literal = word["literal"]
        w.string(_field(literal, "text", f"{path}.literal"), f"{path}.literal.text")
    else:
        units = _list(word["units"], f"{path}.units")
        w.uv(len(units), f"{path}.units count")
        for i, unit in enumerate(units):
            where = f"{path}.units[{i}]"
            length = _field(unit, "len", where)
            if (not isinstance(length, int) or isinstance(length, bool)
                    or not 0 <= length <= LEN_MAX):
                _fail(f"{where}.len {length!r} has no kp1 form (0 … 2³¹−1)")
            has_index = "homophone_index" in unit
            w.uv(2 * length + (1 if has_index else 0), f"{where} unit word")
            if has_index:
                w.uv(unit["homophone_index"], f"{where}.homophone_index")
    if form == RECORDS_ONE:
        _write_record(w, word["translation"], f"{path}.translation")
    elif form == RECORDS_MANY:
        many = _list(word["translations"], f"{path}.translations")
        if not many:
            _fail(f"{path}.translations: an empty list has no kp1 form")
        w.uv(len(many), f"{path}.translations count")
        for i, record in enumerate(many):
            _write_record(w, record, f"{path}.translations[{i}]")


def payload(key: Mapping[str, Any]) -> bytes:
    """The kp1 payload of `key` (docs/10 §2.2), built from its fields.
    Raises KeyValidationError for anything the layout cannot express.  It
    does not check that the key survives the round trip (that is pack's)."""
    languages, surfaces = _languages(), _surfaces()
    w = _Writer()
    w.u8(FORMAT)
    version = _field(key, "keypath", "$")
    if version not in VERSIONS:
        _fail(f"$.keypath {version!r} has no kp1 form (one of {list(VERSIONS)})")
    w.uv(VERSIONS.index(version), "$.keypath")
    w.out += edition_prefix(_field(key, "tables_sha256", "$"))
    source = _field(key, "source_language", "$")
    if source not in languages:
        _fail(f"$.source_language {source!r} is not a registered language")
    w.uv(languages.index(source), "$.source_language")
    segments = _list(_field(key, "segments", "$"), "$.segments")
    w.uv(len(segments), "$.segments count")
    for si, segment in enumerate(segments):
        path = f"$.segments[{si}]"
        pair = (_field(segment, "language", path), _field(segment, "layout", path))
        if pair not in surfaces:
            _fail(f"{path}: ({pair[0]!r}, {pair[1]!r}) is not a registered surface")
        w.uv(surfaces.index(pair), f"{path} surface")
        hops = _hop_sources(segment, path, languages)
        w.uv(len(hops), f"{path} hop count")
        for ordinal in hops:
            w.uv(ordinal, f"{path} hop source")
        mode = _field(segment, "selector_mode", path)
        if mode not in ("keyed", "inline"):
            _fail(f"{path}.selector_mode {mode!r} has no kp1 form")
        flags = (FLAG_INLINE if mode == "inline" else 0) | (FLAG_HINT if "hint" in segment else 0)
        w.u8(flags)
        if "hint" in segment:
            w.string(segment["hint"], f"{path}.hint")
        words = _list(_field(segment, "words", path), f"{path}.words")
        w.uv(len(words), f"{path}.words count")
        for wi, word in enumerate(words):
            _write_word(w, word, f"{path}.words[{wi}]")
    return bytes(w.out)


def _check(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()[:CHECK_BYTES]


def text(data: bytes) -> str:
    """`kp1.` + base64url(data ‖ check), unpadded."""
    encoded = base64.urlsafe_b64encode(data + _check(data)).rstrip(b"=")
    return PREFIX + encoded.decode("ascii")


# =========================================================== the raw decoder

def _b64url_decode(body: str) -> bytes:
    """Canonical, unpadded base64url only (RFC 4648 §5): the alphabet, no
    length ≡ 1 (mod 4), and no non-zero unused bits in the last character
    (the round trip must give `body` back)."""
    for i, char in enumerate(body):
        if char not in BASE64URL_ALPHABET:
            _fail(f"character {char!r} at position {len(PREFIX) + i} is not base64url "
                  "(A-Z a-z 0-9 - _, no padding)")
    if len(body) % 4 == 1:
        _fail(f"{len(body)} base64url characters is not a possible length")
    data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    if base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii") != body:
        _fail("non-canonical base64url (non-zero unused bits in the last character)")
    return data


class _Reader:
    """Reads the payload primitives, rejecting every malformed form."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def u8(self, what: str) -> int:
        if self.pos >= len(self.data):
            _fail(f"truncated payload: {what} is missing")
        value = self.data[self.pos]
        self.pos += 1
        return value

    def uv(self, what: str) -> int:
        value = 0
        for i in range(UV_MAX_BYTES):
            byte = self.u8(what)
            if i == UV_MAX_BYTES - 1 and byte > UV_LAST_BYTE_MAX:
                _fail(f"{what}: varint out of range (5th byte {byte:#04x} > 0x0f)")
            value += (byte % 128) * 128**i
            if byte < 128:
                if i > 0 and byte == 0:
                    _fail(f"{what}: non-minimal varint")
                return value
        raise AssertionError("unreachable: a 5th byte <= 0x0f ends the varint")

    def count(self, what: str) -> int:
        """A count of items or bytes still to read: each takes at least one
        byte, so a count above the bytes remaining is rejected before any
        item is read (nothing is preallocated from it)."""
        n = self.uv(what)
        if n > self.remaining():
            _fail(f"{what} {n} exceeds the {self.remaining()} payload bytes remaining")
        return n

    def raw(self, n: int, what: str) -> bytes:
        if n > self.remaining():
            _fail(f"truncated payload: {what} needs {n} bytes, {self.remaining()} remain")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def string(self, what: str) -> str:
        data = self.raw(self.count(f"{what} length"), what)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            _fail(f"{what} is not well-formed UTF-8 ({exc.reason} at byte {exc.start})")

    def ordinal(self, items: list[Any], what: str) -> Any:
        n = self.uv(what)
        if n >= len(items):
            _fail(f"{what} ordinal {n} is outside the {len(items)} registered")
        return items[n]


def _read_record(r: _Reader, path: str) -> dict[str, Any]:
    tier = r.uv(f"{path}.tier")
    if tier == 1:
        return {"tier": 1, "index": r.uv(f"{path}.index")}
    if tier == 2:
        engine = r.string(f"{path}.engine")
        patch: list[list[Any]] = []
        for i in range(r.count(f"{path}.patch count")):
            where = f"{path}.patch[{i}]"
            start = r.uv(f"{where} start")
            end = r.uv(f"{where} end")
            patch.append([start, end, r.string(f"{where} text")])
        return {"tier": 2, "engine": engine, "patch": patch}
    if tier == 3:
        return {"tier": 3, "text": r.string(f"{path}.text")}
    _fail(f"{path}.tier: unknown tier {tier}")


def _read_word(r: _Reader, path: str) -> dict[str, Any]:
    tag = r.u8(f"{path} tag")
    if tag & ~TAG_KNOWN & 0xFF:
        _fail(f"{path}: reserved tag bits set ({tag:#04x})")
    form = (tag & TAG_RECORDS_MASK) >> TAG_RECORDS_SHIFT
    if form not in RECORD_FIELDS and form != RECORDS_NONE:
        _fail(f"{path}: records form {form} is invalid")
    records_first = bool(tag & TAG_RECORDS_FIRST)
    if records_first and form == RECORDS_NONE:
        _fail(f"{path}: tag bit 3 (records first) is set on a word without records")
    body: tuple[str, Any]
    if tag & TAG_LITERAL:
        body = ("literal", {"tier": 3, "text": r.string(f"{path}.literal.text")})
    else:
        units: list[dict[str, int]] = []
        for i in range(r.count(f"{path}.units count")):
            where = f"{path}.units[{i}]"
            unit_word = r.uv(f"{where} unit word")
            unit = {"len": unit_word // 2}
            if unit_word % 2:
                unit["homophone_index"] = r.uv(f"{where}.homophone_index")
            units.append(unit)
        body = ("units", units)
    if form == RECORDS_NONE:
        return {body[0]: body[1]}
    field = RECORD_FIELDS[form]
    value: Any
    if form == RECORDS_ONE:
        value = _read_record(r, f"{path}.translation")
    else:
        n = r.count(f"{path}.translations count")
        if n == 0:
            _fail(f"{path}.translations: N = 0 (a translations list has at least one record)")
        value = [_read_record(r, f"{path}.translations[{i}]") for i in range(n)]
    if records_first:
        return {field: value, body[0]: body[1]}
    return {body[0]: body[1], field: value}


def _read_payload(data: bytes, accepted: Collection[str]) -> dict[str, Any]:
    languages, surfaces = _languages(), _surfaces()
    r = _Reader(data)
    fmt = r.u8("format")
    if fmt != FORMAT:
        _fail(f"format {fmt:#04x} is not {FORMAT:#04x}")
    version = r.uv("version")
    if version >= len(VERSIONS):
        _fail(f"version {version} is unknown (0 = \"1.0\", 1 = \"1.1\")")
    prefix = r.raw(EDITION_BYTES, "edition").hex()
    matches = sorted(d for d in accepted if isinstance(d, str) and d[:2 * EDITION_BYTES] == prefix)
    if not matches:
        _fail(f"edition prefix {prefix} matches no accepted edition")
    if len(matches) > 1:
        _fail(f"edition prefix {prefix} matches {len(matches)} accepted editions: "
              + ", ".join(matches))
    source = r.ordinal(languages, "source language")
    segments: list[dict[str, Any]] = []
    for si in range(r.count("segment count")):
        path = f"$.segments[{si}]"
        language, layout = r.ordinal(surfaces, f"{path} surface")
        hop_sources = [r.ordinal(languages, f"{path} hop source")
                       for _ in range(r.count(f"{path} hop count"))]
        flags = r.u8(f"{path} flags")
        if flags & ~FLAGS_KNOWN & 0xFF:
            _fail(f"{path}: reserved flag bits set ({flags:#04x})")
        hint = r.string(f"{path}.hint") if flags & FLAG_HINT else None
        words = [_read_word(r, f"{path}.words[{wi}]")
                 for wi in range(r.count(f"{path}.words count"))]
        targets = [*hop_sources[1:], language]
        route = [f"{registry.HOP_PREFIX}{a}>{b}" for a, b in zip(hop_sources, targets)]
        route += list(registry.SURFACES[(language, layout)].route_tail)
        segment: dict[str, Any] = {
            "language": language,
            "layout": layout,
            "route": route,
            "selector_mode": "inline" if flags & FLAG_INLINE else "keyed",
            "words": words,
        }
        if hint is not None:
            segment["hint"] = hint
        segments.append(segment)
    if r.remaining():
        _fail(f"{r.remaining()} trailing bytes after the last segment")
    return {
        "keypath": VERSIONS[version],
        "tables_sha256": matches[0],
        "source_language": source,
        "segments": segments,
    }


def parse(s: str, accepted: Collection[str] | None = None) -> dict[str, Any]:
    """Decode a kp1 string into its key (docs/10 §2.2): every unpack check
    except the final canonical-payload one, then `validate_key`.
    `accepted` is the set of accepted edition digests (default: the tables
    root's, `accepted_digests()`)."""
    if not isinstance(s, str):
        _fail(f"a kp1 string is text, not {type(s).__name__}")
    if not s.startswith(PREFIX):
        _fail(f"no {PREFIX!r} prefix (case-sensitive)")
    data = _b64url_decode(s[len(PREFIX):])
    if len(data) < 1 + CHECK_BYTES:
        _fail(f"decoded length {len(data)} < {1 + CHECK_BYTES}")
    body, check = data[:-CHECK_BYTES], data[-CHECK_BYTES:]
    if _check(body) != check:
        _fail("check mismatch: the string is damaged or mistyped")
    key = _read_payload(body, accepted_digests() if accepted is None else accepted)
    validate_key(key)
    return key


# ============================================================ pack / unpack

def unpack(s: str, accepted: Collection[str] | None = None) -> dict[str, Any]:
    """The key a kp1 string carries.  Needs no table and no ciphertext;
    every failure is KeyValidationError."""
    key = parse(s, accepted)
    if text(payload(key)) != s:
        _fail("non-canonical payload")
    return key


def pack(key: Mapping[str, Any], accepted: Collection[str] | None = None) -> str:
    """The kp1 string of `key`, defined only when
    `dumps_key(unpack(pack(key))) == dumps_key(key)`; anything else raises
    KeyValidationError ("no kp1 form")."""
    validate_key(key)
    s = text(payload(key))
    if dumps_key(parse(s, accepted)) != dumps_key(dict(key)):
        _fail("no kp1 form: the key does not survive the round trip (an extra field, "
              "another field order, an uppercase digest, a word with both 'units' "
              "and 'literal', …)")
    return s


def strip_hints(key: Mapping[str, Any]) -> dict[str, Any]:
    """`key` with every segment's `hint` removed, all else in order
    (`keypath key pack --no-hints`)."""
    out = dict(key)
    segments = key.get("segments")
    if isinstance(segments, list):
        out["segments"] = [
            {name: value for name, value in segment.items() if name != "hint"}
            if isinstance(segment, Mapping) else segment
            for segment in segments
        ]
    return out
