"""kp1, the compact key transport (docs/10 §2.2, §8.5, §1.2-§1.4, §10 M14).

- the three JSONL goldens (§1.2) are canonical, `kp1.jsonl` opens with
  §2.2's eight strings in the printed order and `kp1-reject.jsonl` is
  §2.2's reject table;
- the ordinals golden equals the registry lists exactly;
- every one of the 108 shipped keys round-trips, and every golden line is
  `pack` of the key at its source/path;
- `unpack` rejects every reject vector, and the accepted-but-refused
  strings unpack, pack back and are refused by decode;
- `pack` refuses keys with no kp1 form (extra fields, another order, …);
- two accepted digests sharing a prefix, the edition-prefix uniqueness of
  the accepted editions, and the CLI of §8.5.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import statistics
from pathlib import Path
from typing import Any

import pytest

from keypath import cli, keycodec, registry
from keypath.editions import known_editions
from keypath.errors import DecodeError, KeypathError, KeyValidationError
from keypath.keycodec import pack, parse, payload, strip_hints, text, unpack
from keypath.keyspec import dumps_key, loads_key
from keypath.walk import decode
from v2_snapshot import V2_CHALLENGES

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden"
SPEC = (ROOT / "docs" / "10-v3-spec.md").read_text(encoding="utf-8")
ACCEPTED = keycodec.accepted_digests()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _jsonl(name: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (GOLDEN / name).read_text(encoding="utf-8").splitlines()]


def _key_at(source: str, path: list[str]) -> dict[str, Any]:
    obj = _read_json(ROOT / source)
    for step in path:
        obj = obj[step]
    return obj


def shipped_keys() -> list[tuple[str, dict[str, Any]]]:
    """The 108 keys in the repo at M14 (§10 M14): 6 challenges, 100 frozen
    v1.0 keys, 2 mixed goldens.  §2.2's figures are over these, so later
    challenges stay out (docs/10 §1.9; V2_CHALLENGES); each of their keys
    round-trips through its kp1.jsonl line
    (test_every_kp1_line_is_pack_of_its_key)."""
    keys = [(f"puzzles/{name}/key.json", _read_json(ROOT / "puzzles" / name / "key.json"))
            for name in V2_CHALLENGES]
    corpus = _read_json(GOLDEN / "keys-v1.0" / "corpus.json")
    keys += [(f"corpus:{case['id']}", case["key"]) for case in corpus["cases"]]
    keys += [(f"tests/golden/{name}#key", _read_json(GOLDEN / name)["key"])
             for name in ("ko_mixed_message.json", "ru_mixed_message.json")]
    return keys


SHIPPED = shipped_keys()


def _spec_goldens() -> list[tuple[str, str]]:
    """docs/10 §2.2's printed (source, kp1) lines, in order."""
    block = SPEC.split("**Goldens (`kp1.jsonl`).**", 1)[1].split("```", 2)[1]
    return [tuple(row.split()) for row in block.strip("\n").split("\n")]  # type: ignore[misc]


def _spec_rejects() -> list[tuple[str, str]]:
    table = SPEC.split("**Reject vectors (`kp1-reject.jsonl`, M14).**", 1)[1].split(
        "**Accepted but refused**", 1)[0]
    return [(why, s) for why, s in re.findall(r"^\| (.+?) \| `([^`]+)` \|$", table, re.M)
            if why != "why"]


ACCEPTED_BUT_REFUSED = {
    # string: (what decode refuses, the error class, a message fragment)
    "kp1.AQFnpAORFpsFAQABBQABAgEHAAEAkvYj": (DecodeError, "unknown hop 'translate:ru>zh'"),
    "kp1.AQFnpAORFpsFAQABAwABAgEHAAEAMGz8": (DecodeError, "hops start at 'en'"),
    "kp1.AQEujFMFrFIEAQUAAAEAAQZoE74": (KeyValidationError, "does not list"),
    "kp1.AQAujFMFrFIAAQAAAAEAAv____8P_____w8HAJ_yXA": (DecodeError, "mid-unit"),
}


# ================================================================ the goldens

@pytest.mark.parametrize("name, fields", [
    ("kp1-ordinals.jsonl", ["list", "ordinal", "id"]),
    ("kp1.jsonl", ["source", "path", "kp1"]),
    ("kp1-reject.jsonl", ["why", "kp1"]),
])
def test_the_goldens_are_canonical_jsonl(name: str, fields: list[str]) -> None:
    """docs/10 §1.2: each line is json.dumps(obj, ensure_ascii=False) + LF,
    fields in the listed order; UTF-8."""
    raw = (GOLDEN / name).read_bytes()
    raw.decode("utf-8")
    assert raw.endswith(b"\n") and b"\r" not in raw
    for line in raw.splitlines(keepends=True):
        obj = json.loads(line)
        assert list(obj) == fields, line
        assert (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8") == line


def test_the_ordinals_golden_equals_the_registry_lists() -> None:
    """§2.2: per list, ordinals 0..n-1 with no gaps or duplicates, and the
    ids in ordinal order equal registry.LANGUAGES / registry.SURFACES
    exactly (same length, same order: not merely a prefix)."""
    lines = _jsonl("kp1-ordinals.jsonl")
    assert {line["list"] for line in lines} == {"languages", "surfaces"}
    for name, live in (("languages", list(registry.LANGUAGES)),
                       ("surfaces", [list(pair) for pair in registry.SURFACES])):
        ours = [line for line in lines if line["list"] == name]
        assert [line["ordinal"] for line in ours] == list(range(len(ours))), name
        assert [line["id"] for line in ours] == live, name
    assert [line["id"] for line in lines if line["list"] == "languages"][:6] == [
        "zh", "ja", "es", "en", "ko", "ru"]


def test_kp1_jsonl_opens_with_the_spec_strings_in_order() -> None:
    lines = _jsonl("kp1.jsonl")
    printed = [(f"{line['source']}#{line['path'][0]}" if line["path"] else line["source"],
                line["kp1"]) for line in lines[:8]]
    assert printed == _spec_goldens()
    assert len(_spec_goldens()) == 8


def test_every_kp1_line_is_pack_of_its_key() -> None:
    for line in _jsonl("kp1.jsonl"):
        key = _key_at(line["source"], line["path"])
        assert pack(key) == line["kp1"], line["source"]
        assert dumps_key(unpack(line["kp1"])) == dumps_key(key), line["source"]


def test_kp1_jsonl_names_every_shipped_puzzle_key() -> None:
    """Each challenge's key has its line (later ones are appended when their
    challenge lands, docs/10 §10 M18); the frozen-corpus keys are not
    stored (the 108-key round trip covers them)."""
    sources = [line["source"] for line in _jsonl("kp1.jsonl")]
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        assert f"puzzles/{folder.name}/key.json" in sources
    assert len(sources) == len(set(sources))


def test_the_reject_golden_is_the_spec_table() -> None:
    assert [(line["why"], line["kp1"]) for line in _jsonl("kp1-reject.jsonl")] == _spec_rejects()
    assert len(_spec_rejects()) == 28


# ================================================================ round trips

def test_all_108_keys_round_trip() -> None:
    assert len(SHIPPED) == 108
    for name, key in SHIPPED:
        s = pack(key, ACCEPTED)
        assert dumps_key(unpack(s, ACCEPTED)) == dumps_key(key), name
        assert s.startswith("kp1.") and set(s[4:]) <= keycodec.BASE64URL_ALPHABET, name


def test_the_lengths_docs_10_prints() -> None:
    """§2.2: challenges 35/128/144/267/254/202 (--no-hints 35/95/72/99/152/
    142), mixed 106 and 136; median 59 over the 108 keys against a key-JSON
    median of 1,148 bytes; the largest ratio among the goldens, 0.110, is
    challenge-04's."""
    lengths = {source: len(s) for source, s in _spec_goldens()}
    assert list(lengths.values()) == [35, 128, 144, 267, 254, 202, 106, 136]
    no_hints = [len(pack(strip_hints(_read_json(ROOT / f"puzzles/challenge-0{n}/key.json"))))
                for n in range(1, 7)]
    assert no_hints == [35, 95, 72, 99, 152, 142]
    assert statistics.median(len(pack(key, ACCEPTED)) for _, key in SHIPPED) == 59
    assert statistics.median(len(dumps_key(key).encode("utf-8")) for _, key in SHIPPED) == 1148
    ratios = {}
    for source, s in _spec_goldens():
        file, _, fragment = source.partition("#")
        key = _key_at(file, [fragment] if fragment else [])
        ratios[source] = len(s) / len(dumps_key(key).encode("utf-8"))
    worst = max(ratios, key=lambda source: ratios[source])
    assert worst == "puzzles/challenge-04/key.json" and round(ratios[worst], 3) == 0.110


def test_unpack_of_each_challenge_string_is_its_key_file_byte_for_byte() -> None:
    for source, s in _spec_goldens():
        if source.startswith("puzzles/"):
            assert dumps_key(unpack(s)).encode("utf-8") == (ROOT / source).read_bytes(), source


def test_no_hints_strings_decode_to_the_same_text() -> None:
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        key = _read_json(folder / "key.json")
        s = pack(strip_hints(key))
        stripped = unpack(s)
        assert all("hint" not in segment for segment in stripped["segments"])
        ciphertext = (folder / "ciphertext.txt").read_text(encoding="utf-8")
        assert decode(ciphertext, stripped) == decode(ciphertext, key), folder.name


def test_strip_hints_keeps_every_other_field_in_order() -> None:
    key = _read_json(ROOT / "puzzles" / "challenge-02" / "key.json")
    stripped = strip_hints(key)
    assert "hint" in key["segments"][0]  # the original is untouched
    for before, after in zip(key["segments"], stripped["segments"]):
        assert list(after) == [f for f in before if f != "hint"]
    assert list(stripped) == list(key)


# ============================================================ what unpack refuses

# Which rule catches each reject vector in this implementation (the spec
# asks only that each is refused, "whichever rule catches it").
REJECT_RULES = {
    "base64: unused bits 01 in the last character": "non-canonical base64url",
    "base64: unused bits 10 in the last character": "non-canonical base64url",
    "base64: unused bits 11 in the last character": "non-canonical base64url",
    "base64: padding character": "is not base64url",
    "prefix is case-sensitive": "prefix",
    "decoded length < 4": "decoded length 3 < 4",
    "check mismatch": "check mismatch",
    "format 0x02": "format 0x02",
    "version 0 as non-minimal 80 00": "version: non-minimal varint",
    "version 2": "version 2 is unknown",
    "edition prefix matches no accepted edition": "matches no accepted edition",
    "language ordinal 2^32-1": "source language ordinal 4294967295",
    "surface ordinal 2^32-1": "surface ordinal 4294967295",
    "flags bit 7": "reserved flag bits",
    "word tag bit 4": "reserved tag bits",
    "tag bit 3 without records": "tag bit 3",
    "records form 3": "records form 3",
    "translations with N = 0": "N = 0",
    "tier 4": "unknown tier 4",
    "hint with invalid UTF-8": "hint is not well-formed UTF-8",
    "homophone_index 0 as 80 00": "homophone_index: non-minimal varint",
    "5th varint byte 0x10": "5th byte 0x10",
    "trailing 00 byte": "1 trailing bytes",
    "segment count 2^32-1 exceeds the remaining bytes": "segment count 4294967295 exceeds",
    "hint length 2^32-1 exceeds the remaining bytes": "hint length 4294967295 exceeds",
    'a "1.0" key with source language ru fails validate_key': "not a v1 language",
    "homophone_index on a surface with no homophone layer": "no homophone layer",
    'a "1.0" key with a hop through ko': "hop 'translate:ko>zh' names 'ko'",
}


@pytest.mark.parametrize("line", _jsonl("kp1-reject.jsonl"), ids=lambda line: line["why"])
def test_unpack_rejects_every_reject_vector(line: dict[str, str]) -> None:
    with pytest.raises(KeyValidationError) as caught:
        unpack(line["kp1"])
    assert REJECT_RULES[line["why"]] in str(caught.value)
    with pytest.raises(KeyValidationError):
        parse(line["kp1"])


def test_the_rows_after_check_mismatch_carry_a_valid_check() -> None:
    """§2.2: those rows are caught by a payload rule, not by the check."""
    rows = _spec_rejects()
    after = rows[[why for why, _ in rows].index("check mismatch") + 1:]
    assert len(after) == 21
    for why, s in after:
        data = base64.urlsafe_b64decode(s[4:] + "=" * (-len(s[4:]) % 4))
        assert hashlib.sha256(data[:-3]).digest()[:3] == data[-3:], why


@pytest.mark.parametrize("s", sorted(ACCEPTED_BUT_REFUSED))
def test_accepted_but_refused_strings(s: str) -> None:
    """§2.2: they unpack, pack back to themselves, and decode refuses the
    key (hop registration, the chain's start, the edition's table list
    and the ciphertext are decode's checks, not kp1's)."""
    key = unpack(s)
    assert pack(key) == s
    error, fragment = ACCEPTED_BUT_REFUSED[s]
    with pytest.raises(error, match=re.escape(fragment)):
        decode("su3cl3", key)


def test_the_accepted_but_refused_keys_are_the_ones_the_spec_describes() -> None:
    keys = [unpack(s) for s in ACCEPTED_BUT_REFUSED]
    assert keys[0]["segments"][0]["route"][0] == "translate:ru>zh"
    assert keys[1]["source_language"] == "ru"
    assert keys[1]["segments"][0]["route"][0] == "translate:en>zh"
    assert (keys[2]["keypath"], keys[2]["tables_sha256"][:12]) == ("1.1", "2e8c5305ac52")
    assert keys[2]["segments"][0]["layout"] == "ko_dubeolsik"
    assert keys[3]["segments"][0]["words"][0]["units"][0] == {
        "len": 2**31 - 1, "homophone_index": 2**32 - 1}


def test_two_accepted_digests_sharing_a_prefix_are_refused_naming_both() -> None:
    """§10 M14: no hash collision is constructed; two synthetic digests."""
    first, second = "ab" * 6 + "0" * 52, "ab" * 6 + "1" * 52
    key = _read_json(ROOT / "puzzles" / "challenge-01" / "key.json")
    s = text(payload({**key, "tables_sha256": first}))
    assert unpack(s, {first})["tables_sha256"] == first
    with pytest.raises(KeyValidationError) as caught:
        unpack(s, {first, second})
    assert first in str(caught.value) and second in str(caught.value)


def test_unpack_reads_no_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """§2.2: only the ordinal lists and `accepted`.  Under an empty tables
    root it still unpacks with an explicit digest set; the default set is
    the root's editions, here none."""
    monkeypatch.setenv("KEYPATH_TABLES", str(tmp_path))
    s = _spec_goldens()[0][1]
    digest = _read_json(ROOT / "puzzles" / "challenge-01" / "key.json")["tables_sha256"]
    assert unpack(s, {digest})["tables_sha256"] == digest
    assert keycodec.accepted_digests() == frozenset()
    with pytest.raises(KeyValidationError, match="matches no accepted edition"):
        unpack(s)


def test_the_default_accepted_set_is_the_roots_editions() -> None:
    assert ACCEPTED == frozenset(known_editions())
    assert {d[:12] for d in ACCEPTED} >= {
        "2e8c5305ac52", "d076af7695e4", "b6007ff8d6ab", "67a40391169b"}


def test_accepted_edition_prefixes_are_unique() -> None:
    """§1.4: the accepted editions (VERSIONS.md plus every edition file,
    deduplicated by sha256) have pairwise-distinct 6-byte prefixes."""
    digests = sorted(known_editions())
    prefixes = [bytes.fromhex(d)[:6] for d in digests]
    assert len(set(prefixes)) == len(prefixes) == len(digests)


def test_a_hand_set_inline_selector_on_a_new_surface_is_refused() -> None:
    """§2.1: unpack inherits the selector check through validate_key, and
    pack refuses such a key (flags bit 0 on zh_cangjie)."""
    key = loads_key(json.dumps({
        "keypath": "1.1", "tables_sha256": sorted(ACCEPTED)[0], "source_language": "zh",
        "segments": [{"language": "zh", "layout": "zh_cangjie",
                      "route": ["shape:zh_cangjie", "keystroke:zh_cangjie"],
                      "selector_mode": "keyed", "words": [{"units": [{"len": 2,
                                                                      "homophone_index": 0}]}]}],
    }))
    s = pack(key)
    key["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="selector"):
        pack(key)
    inline = text(payload(key))  # the payload itself can say it
    assert inline != s
    with pytest.raises(KeyValidationError, match="selector"):
        unpack(inline)


# ============================================================ what pack refuses

def _challenge(n: int) -> dict[str, Any]:
    return _read_json(ROOT / "puzzles" / f"challenge-0{n}" / "key.json")


def _refused(key: dict[str, Any], fragment: str = "") -> None:
    with pytest.raises(KeyValidationError, match=re.escape(fragment)):
        pack(key)


def test_pack_refuses_extra_fields() -> None:
    key = _challenge(2)
    _refused({**key, "comment": "x"}, "no kp1 form")
    seg = _challenge(2)
    seg["segments"][0]["note"] = "x"
    _refused(seg, "no kp1 form")
    word = _challenge(2)
    word["segments"][1]["words"][0]["extra"] = 1
    _refused(word, "no kp1 form")
    unit = _challenge(1)
    unit["segments"][0]["words"][0]["units"][0]["x"] = 0
    _refused(unit, "no kp1 form")
    record = _challenge(2)
    [first] = [w for w in record["segments"][1]["words"] if "translations" in w][:1]
    first["translations"][0]["note"] = "x"
    _refused(record, "no kp1 form")


def test_pack_refuses_another_field_order_and_an_uppercase_digest() -> None:
    key = _challenge(1)
    _refused({"tables_sha256": key["tables_sha256"], **key}, "no kp1 form")
    segment = _challenge(1)
    segment["segments"][0] = dict(reversed(list(segment["segments"][0].items())))
    _refused(segment, "no kp1 form")
    unit = _challenge(1)
    unit["segments"][0]["words"][0]["units"][0] = {"homophone_index": 0, "len": 3}
    _refused(unit, "no kp1 form")
    upper = _challenge(1)
    upper["tables_sha256"] = upper["tables_sha256"].upper()
    _refused(upper, "no kp1 form")


@pytest.mark.parametrize("tier", ["3.0", "3e0"])
def test_pack_refuses_a_literal_tier_written_as_a_float(tier: str) -> None:
    """A literal's tier is a bare const 3, so the float 3.0 validates and
    decodes (3.0 == 3); kp1 carries integers only, so the round trip writes
    3 and the key has no kp1 form.  The site's JS pack must refuse it too
    (its fixture is this key, review finding 2026-09-28)."""
    text = (ROOT / "puzzles" / "challenge-01" / "key.json").read_text(encoding="utf-8")
    key = json.loads(text.replace('"words": [', '"words": [{"literal": {"tier": ' + tier + ', "text": "a"}}, ', 1))
    assert type(key["segments"][0]["words"][0]["literal"]["tier"]) is float
    assert decode("su3cl3", key) == "a你好"
    _refused(key, "no kp1 form")


def test_pack_refuses_a_word_with_both_bodies() -> None:
    key = _challenge(1)
    key["segments"][0]["words"][0]["literal"] = {"tier": 3, "text": "x"}
    _refused(key, "no kp1 form")


def test_pack_refuses_what_the_layout_cannot_express() -> None:
    too_long = _challenge(1)
    too_long["segments"][0]["words"][0]["units"][0]["len"] = 2**31
    _refused(too_long, "len 2147483648 has no kp1 form")
    too_big = _challenge(1)
    too_big["segments"][0]["words"][0]["units"][0]["homophone_index"] = 2**32
    _refused(too_big, "no kp1 form")
    surrogate = _challenge(2)
    surrogate["segments"][0]["hint"] = "a\ud800b"
    _refused(surrogate, "no UTF-8 form")
    loose = _challenge(2)
    loose["segments"][1]["route"] = ["translate:es>en", "translate:ja>zh",
                                     "homophone:zh", "keystroke:zh_daqian"]
    _refused(loose, "not connected")
    wrong_end = _challenge(2)
    wrong_end["segments"][1]["route"] = ["translate:es>en", "homophone:zh",
                                         "keystroke:zh_daqian"]
    _refused(wrong_end, "does not end at the segment language")
    three = _challenge(2)
    three["segments"][1]["route"] = ["translate:es>en>zh", "homophone:zh",
                                     "keystroke:zh_daqian"]
    _refused(three, "is not 'translate:a>b'")
    unknown = _challenge(4)  # a 1.1 key: validate_key leaves hop languages to decode
    assert unknown["segments"][1]["route"][:2] == ["translate:ru>en", "translate:en>zh"]
    unknown["segments"][1]["route"][0] = "translate:xx>en"
    _refused(unknown, "not a registered language")


def test_pack_refuses_a_patch_span_of_another_shape() -> None:
    corpus = _read_json(GOLDEN / "keys-v1.0" / "corpus.json")
    [case] = [c for c in corpus["cases"] if c["id"] == "tier2-free-sentence"]
    key = case["key"]
    assert pack(key)
    words = [w for w in key["segments"][0]["words"] if "translation" in w]
    words[0]["translation"]["patch"] = [[0, 1, "a", 4]]
    _refused(key, "patch span")
    words[0]["translation"]["patch"] = [[0, True, "a"]]
    _refused(key, "no kp1 form")


def test_pack_refuses_an_edition_it_cannot_name() -> None:
    key = _challenge(1)
    _refused({**key, "tables_sha256": "0" * 64}, "matches no accepted edition")
    _refused({**key, "tables_sha256": "g" * 64}, "not hexadecimal")


# ====================================================== primitives and raw functions

@pytest.mark.parametrize("value, encoded", [
    (0, b"\x00"), (1, b"\x01"), (127, b"\x7f"), (128, b"\x80\x01"), (300, b"\xac\x02"),
    (2**28 - 1, b"\xff\xff\xff\x7f"), (2**28, b"\x80\x80\x80\x80\x01"),
    (2**32 - 1, b"\xff\xff\xff\xff\x0f"),
])
def test_uv_is_minimal_unsigned_leb128(value: int, encoded: bytes) -> None:
    w = keycodec._Writer()
    w.uv(value, "v")
    assert bytes(w.out) == encoded
    r = keycodec._Reader(encoded)
    assert r.uv("v") == value and r.remaining() == 0


@pytest.mark.parametrize("data, fragment", [
    (b"\x80\x00", "non-minimal"), (b"\xff\xff\xff\xff\x10", "out of range"),
    (b"\xff\xff\xff\xff\x80\x01", "out of range"), (b"\x80", "truncated"), (b"", "truncated"),
])
def test_uv_rejects_malformed_varints(data: bytes, fragment: str) -> None:
    with pytest.raises(KeyValidationError, match=fragment):
        keycodec._Reader(data).uv("v")


@pytest.mark.parametrize("value", [-1, 2**32, True, 1.0, "1"])
def test_uv_writes_only_integers_in_range(value: Any) -> None:
    with pytest.raises(KeyValidationError, match="no kp1 form"):
        keycodec._Writer().uv(value, "v")


def test_a_count_above_the_remaining_bytes_is_refused_before_reading() -> None:
    r = keycodec._Reader(b"\x03ab")
    with pytest.raises(KeyValidationError, match="exceeds the 2 payload bytes remaining"):
        r.count("units count")
    assert keycodec._Reader(b"\x02ab").string("s") == "ab"


@pytest.mark.parametrize("body", ["", "A", "AAAAA", "AA=A", "AA+A", "AA/A", "AA A", "AAé"])
def test_the_base64url_decoder_is_canonical(body: str) -> None:
    if body == "":
        assert keycodec._b64url_decode(body) == b""
        return
    with pytest.raises(KeyValidationError):
        keycodec._b64url_decode(body)


def test_text_is_prefix_base64url_payload_and_check() -> None:
    data = b"\x01\x02\x03"
    s = text(data)
    raw = base64.urlsafe_b64decode(s[4:] + "=" * (-len(s[4:]) % 4))
    assert s.startswith("kp1.") and "=" not in s
    assert raw == data + hashlib.sha256(data).digest()[:3]


def test_the_raw_functions_call_neither_pack_nor_unpack_nor_each_other(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§2.2: `payload`, `text` and `parse` are independent raw functions."""
    key = _challenge(4)
    s = pack(key)

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("a raw function called another codec function")

    with monkeypatch.context() as patch:
        for name in ("pack", "unpack", "text", "parse"):
            patch.setattr(keycodec, name, forbidden)
        data = payload(key)
    with monkeypatch.context() as patch:
        for name in ("pack", "unpack", "payload", "parse"):
            patch.setattr(keycodec, name, forbidden)
        assert text(data) == s
    with monkeypatch.context() as patch:
        for name in ("pack", "unpack", "payload", "text"):
            patch.setattr(keycodec, name, forbidden)
        assert dumps_key(parse(s)) == dumps_key(key)


def test_unpack_does_not_trim_whitespace() -> None:
    s = _spec_goldens()[0][1]
    for padded in (f" {s}", f"{s}\n", f"{s} "):
        with pytest.raises(KeyValidationError):
            unpack(padded)


def test_every_failure_is_a_key_validation_error() -> None:
    for bad in (None, b"kp1.AAAA", 42):
        with pytest.raises(KeyValidationError):
            unpack(bad)  # type: ignore[arg-type]
    with pytest.raises(KeyValidationError):
        payload({"keypath": "1.1"})
    with pytest.raises(KeyValidationError):
        payload([])  # type: ignore[arg-type]


# ===================================================================== the CLI

def _main(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = cli.main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def test_key_unpack_of_challenge_06_is_its_key_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    [(_, s)] = [g for g in _spec_goldens() if g[0] == "puzzles/challenge-06/key.json"]
    out = tmp_path / "k.json"
    assert _main(["key", "unpack", s, "--out", str(out)], capsys) == (0, "", "")
    assert out.read_bytes() == (ROOT / "puzzles" / "challenge-06" / "key.json").read_bytes()


def test_key_pack_prints_the_line(capsys: pytest.CaptureFixture[str]) -> None:
    for source, s in _spec_goldens()[:6]:
        assert _main(["key", "pack", str(ROOT / source)], capsys) == (0, s + "\n", "")
    code, out, _ = _main(["key", "pack", "--no-hints", str(ROOT / "puzzles/challenge-03/key.json")],
                         capsys)
    assert code == 0 and len(out) == 72 + 1


def test_decode_and_trace_take_a_key_string(capsys: pytest.CaptureFixture[str]) -> None:
    s = _spec_goldens()[0][1]
    assert _main(["decode", "--key-string", s, "su3cl3"], capsys) == (0, "你好\n", "")
    assert _main(["decode", "--key-string", f" \t{s}\r\n", "su3cl3"], capsys) == (0, "你好\n", "")
    code, out, _ = _main(["trace", "--key-string", s, "--json", "su3cl3"], capsys)
    assert code == 0
    assert out == (GOLDEN / "trace" / "challenge-01.json").read_text(encoding="utf-8")
    code, out, _ = _main(["trace", "--key-string", s, "su3cl3"], capsys)
    assert code == 0 and "key bits 7.00" in out


def test_encode_compact_prints_the_kp1_line_last(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    out = tmp_path / "k.json"
    code, printed, _ = _main(["encode", "--compact", "--layout", "zh_cangjie", "--out", str(out),
                              "歡迎家"], capsys)
    assert code == 0
    ciphertext, leakage, compact = printed.splitlines()
    assert (ciphertext, leakage) == ("tgnoyhvljmso", "leakage: 0.000")
    assert dumps_key(unpack(compact)) == out.read_text(encoding="utf-8")
    assert _main(["decode", "--key-string", compact, ciphertext], capsys) == (0, "歡迎家\n", "")


def test_kp1_errors_exit_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "k.json"
    for line in _jsonl("kp1-reject.jsonl")[:6]:
        code, printed, err = _main(["key", "unpack", line["kp1"], "--out", str(out)], capsys)
        assert (code, printed) == (1, "") and err.startswith("error: kp1: "), line["why"]
        assert not out.exists()
        code, _, err = _main(["decode", "--key-string", line["kp1"], "su3cl3"], capsys)
        assert code == 1 and err.startswith("error: "), line["why"]
    extra = tmp_path / "extra.json"
    extra.write_text(json.dumps({**_challenge(1), "comment": "x"}), encoding="utf-8")
    code, printed, err = _main(["key", "pack", str(extra)], capsys)
    assert (code, printed) == (1, "") and "no kp1 form" in err
    code, printed, err = _main(["key", "unpack", "-kp1", "--out", str(out)], capsys)
    assert (code, printed) == (1, "") and "prefix" in err


@pytest.mark.parametrize("argv", [
    ["decode", "su3cl3"],
    ["decode", "--key", "k.json", "--key-string", "kp1.x", "su3cl3"],
    ["trace", "--key", "k.json", "--key-string", "kp1.x", "su3cl3"],
    ["key"],
    ["key", "unpack", "kp1.x"],
    ["key", "pack"],
])
def test_kp1_usage_errors_exit_2(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(argv)
    assert caught.value.code == 2
    assert capsys.readouterr().out == ""


def test_an_existing_out_file_survives_a_failed_unpack(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    out = tmp_path / "k.json"
    out.write_text("keep", encoding="utf-8")
    assert _main(["key", "unpack", "kp1.AAAA", "--out", str(out)], capsys)[0] == 1
    assert out.read_text(encoding="utf-8") == "keep"


def test_decode_errors_through_a_key_string_are_decodes(capsys: pytest.CaptureFixture[str]) -> None:
    s = sorted(ACCEPTED_BUT_REFUSED)[0]
    code, _, err = _main(["decode", "--key-string", s, "su3cl3"], capsys)
    assert code == 1 and err.startswith("error: ")
    with pytest.raises(KeypathError):
        decode("su3cl3", unpack(s))
