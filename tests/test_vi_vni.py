"""M15 stretch acceptance (docs/10 §3.1, §6, §8.2, §1.3, §2.1, §10 M15): the
(vi, vi_vni) surface end to end.

- Registry: (vi, vi_vni) appended as surface ordinal 11, after (vi,
  vi_telex), which stays vi's default layout; the layout after vi_telex;
  route tail `keystroke:vi_vni`, alphabet a-z 1-9, keyed only, reading
  vi_syllables.tsv and vi_vni.tsv, bijective (§1.3, §3.1).
- The §6.6 VNI goldens (tests/golden/vectors_vi_vni.json, equal to the
  spec's table): keys and unit lens.
- Exhaustive: all 111,003 syllables of G map to distinct key strings over
  a-z 1-9 that D reads back (the §1.7 fingerprint is
  tests/test_frozen_v3.py's).
- hòa / hoà round-trip with distinct keys; words outside G are tier-3.
- Alternating Telex and VNI segments round-trip (§10 M15, "with VNI").
- vi stays native-only on VNI (§6.5); free mode raises.
- §8.2: `lookup --layout vi_vni vie55` prints the (a) rejection, and a
  chunk D reads outside G prints the (b) rejection with VNI's example.
- §2.1: a hand-set `inline` key raises KeyValidationError.
- kp1 carries surface ordinal 11; trace reads each unit as its word.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from keypath import keycodec, registry
from keypath.editions import edition_tables, known_editions
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keyspec import dumps_key, loads_key, validate_key
from keypath.layouts import vi_telex as telex_layout
from keypath.layouts import vi_vni as vni_layout
from keypath.lookup import lookup, type_text
from keypath.normalize import normalize
from keypath.tables import tables_sha256, vi_syllables
from keypath.trace import render, trace
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "10-v3-spec.md"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_vi_vni.json").read_text(encoding="utf-8"))
VECTORS = GOLDEN["vectors"]
ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz123456789")
SURFACE = registry.SURFACES[("vi", "vi_vni")]


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _literals(key: dict[str, Any]) -> list[str]:
    return [w["literal"]["text"] for s in key["segments"] for w in s["words"] if "literal" in w]


# ================================================================ registry

def test_registered_after_vi_telex() -> None:
    """§1.3: (vi, vi_vni) is appended after (vi, vi_telex); vi's default
    layout stays its first surface, Telex."""
    assert tuple(registry.SURFACES)[10:12] == (("vi", "vi_telex"), ("vi", "vi_vni"))
    assert registry.surface_ordinal("vi", "vi_vni") == 11
    assert registry.layouts_for("vi")[:2] == ("vi_telex", "vi_vni")
    assert registry.LANGUAGES["vi"].default_layout == "vi_telex"
    layouts = registry.registered_layouts()
    assert layouts.index("vi_vni") == layouts.index("vi_telex") + 1
    assert registry.layout_info("vi_vni") is vni_layout.INFO
    registry.check_registry()


def test_surface_declarations() -> None:
    """§3.1's row (11)."""
    assert SURFACE.route_tail == ("keystroke:vi_vni",)
    assert SURFACE.alphabet == ALPHABET
    assert SURFACE.tables == ("vi_syllables.tsv", "vi_vni.tsv")
    assert SURFACE.homophone_layer is False
    assert SURFACE.selector_modes == ("keyed",)
    assert SURFACE.units is not None
    assert SURFACE.gloss is None and SURFACE.romanize is None


# ================================================================= goldens

def _spec_vni_column() -> list[tuple[str, str, list[int]]]:
    """docs/10 §6.6's rows as (text, VNI keys, lens), `a / b` rows split."""
    section = SPEC.read_text(encoding="utf-8").split("### 6.6 Goldens", 1)[1].split("###", 1)[0]
    rows = []
    for line in section.splitlines():
        match = re.fullmatch(r"\| (.+?) \| `.+?` \| (.+?) \| \[([\d,]+)\] \|", line)
        if not match:
            continue
        texts = match.group(1).split(" / ")
        keys = [k.strip("`") for k in match.group(2).split(" / ")]
        lens = [int(n) for n in match.group(3).split(",")]
        rows += [(t, k, lens) for t, k in zip(texts, keys, strict=True)]
    return rows


def test_the_golden_file_is_the_spec_table() -> None:
    spec = _spec_vni_column()
    assert len(spec) == 17
    assert [(v["plaintext"], v["ciphertext"], v["unit_lens"]) for v in VECTORS] == spec


@pytest.mark.parametrize("vec", VECTORS, ids=[v["plaintext"] for v in VECTORS])
def test_golden_vectors(vec: dict[str, Any]) -> None:
    """§6.6's VNI column: keys and unit lens, no index, leakage 0."""
    result = encode(vec["plaintext"], source_language="vi", layout="vi_vni")
    assert result.ciphertext == vec["ciphertext"]
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"]
    assert all(set(u) == {"len"} for u in _units(result.key))
    [segment] = result.key["segments"]
    assert (segment["language"], segment["layout"]) == ("vi", "vi_vni")
    assert segment["route"] == ["keystroke:vi_vni"]
    assert result.leakage == 0.0
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(
        vec["plaintext"], "vi")


def test_telex_stays_the_default() -> None:
    """Without a layout a vi message is typed in Telex (§1.3)."""
    assert encode("việt", source_language="vi").ciphertext == "vieejt"


# ============================================================== exhaustive

def test_every_syllable_of_g_types_to_distinct_keys_that_d_inverts() -> None:
    """§10 M15, for each shipped scheme: all 111,003 syllables of G map to
    distinct key strings over a-z 1-9 that D reads back; each is one unit on
    the surface."""
    grammar = vi_syllables().grammar
    maps = vni_layout.SCHEME.maps()
    seen: dict[str, str] = {}
    for syllable in sorted(grammar):
        keys = vni_layout.keys_for_syllable(syllable, maps)
        assert keys not in seen, (keys, seen.get(keys), syllable)
        seen[keys] = syllable
        assert set(keys) <= ALPHABET
        assert vni_layout.syllable_for_keys(keys, maps) == syllable
        assert SURFACE.encode_word(syllable, "keyed") == ([{"len": len(keys)}], keys)
    assert len(seen) == len(grammar) == 111_003
    assert [(k, t) for k, _i, t in SURFACE.units()] == sorted(
        seen.items(), key=lambda kt: kt[1])


def test_hoa_and_hoa_both_round_trip_with_distinct_keys() -> None:
    keys = {}
    for text in ("hòa", "hoà", "Hòa bình", "HOÀ HỢP"):
        result = encode(text, source_language="vi", layout="vi_vni")
        assert decode(result.ciphertext, result.key) == normalize(text, "vi")
        keys[text] = result.ciphertext
    assert keys["hòa"] == "ho2a" and keys["hoà"] == "hoa2"
    assert keys["Hòa bình"].startswith("ho2a") and keys["HOÀ HỢP"].startswith("hoa2")


@pytest.mark.parametrize("text", ["xoong", "voọc", "is", "of", "cat", "đắk"])
def test_words_outside_g_are_tier_3_and_round_trip(text: str) -> None:
    """G is shared, so VNI rejects the oo rhymes too (§6.5)."""
    result = encode(text, source_language="vi", layout="vi_vni")
    assert result.ciphertext == ""
    assert _literals(result.key) == [normalize(text, "vi")]
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, "vi")


def test_the_seam_messages_round_trip_on_vni() -> None:
    """The §6.6 seam texts give the same words and leakage on VNI: every
    toneless ASCII syllable types the same keys on both schemes."""
    for text, leaked in (("the man can sing", 0), ("the cat sat on the mat", 13),
                         ("xoong is of", 11)):
        telex = encode(text, source_language="vi")
        vni = encode(text, source_language="vi", layout="vi_vni")
        assert vni.ciphertext == telex.ciphertext
        assert vni.key["segments"][0]["words"] == telex.key["segments"][0]["words"]
        assert vni.leakage == telex.leakage == leaked / len(text)
        assert decode(vni.ciphertext, vni.key) == text


# ================================================================ segments

def test_alternating_telex_and_vni_segments_round_trip() -> None:
    """§10 M15 (with VNI): a vi message whose segments alternate Telex and
    VNI round-trips, each segment's keys in its own alphabet."""
    text = "Xin chào, tôi là người Việt Nam. Hòa bình, hoà hợp! Chúc mừng năm mới."
    norm = normalize(text, "vi")
    cuts = [0, 9, 23, 34, 51, len(norm)]
    layouts = ["vi_telex", "vi_vni", "vi_telex", "vi_vni", "vi_telex"]
    segments = [{"length": b - a, "route": "vi", "layout": layout}
                for (a, b), layout in zip(zip(cuts, cuts[1:]), layouts, strict=True)]
    result = encode(text, source_language="vi", segments=segments)
    assert [s["layout"] for s in result.key["segments"]] == layouts
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == norm
    assert any(ch.isdigit() for ch in result.ciphertext)
    pos = 0
    for segment in result.key["segments"]:
        alphabet = registry.SURFACES[("vi", segment["layout"])].alphabet
        for unit in [u for w in segment["words"] for u in w.get("units", [])]:
            assert set(result.ciphertext[pos:pos + unit["len"]]) <= alphabet
            pos += unit["len"]
    assert pos == len(result.ciphertext)
    # the same word on both schemes, side by side
    both = encode("việt việt", source_language="vi", segments=[
        {"length": 5, "route": "vi", "layout": "vi_telex"},
        {"length": 4, "route": "vi", "layout": "vi_vni"}])
    assert both.ciphertext == "vieejtvie65t"
    assert decode(both.ciphertext, both.key) == "việt việt"


# ============================================================ native-only

@pytest.mark.parametrize("target", ["en", "ko", "ru"])
def test_a_vi_source_routed_elsewhere_names_the_missing_route(target: str) -> None:
    with pytest.raises(EncodeError, match=f"no translation route vi->{target}"):
        encode("xin chào", source_language="vi", layout="vi_vni", segments=[
            {"length": 3, "route": "vi", "layout": "vi_vni"},
            {"length": 5, "route": target}])


@pytest.mark.parametrize(("source", "text"), [("en", "hello"), ("ko", "사랑"), ("ru", "привет")])
def test_no_other_source_reaches_vi_on_vni(source: str, text: str) -> None:
    with pytest.raises(EncodeError, match=f"no translation route {source}->vi"):
        encode(text, source_language=source, route_language="vi", layout="vi_vni")


def test_free_mode_raises() -> None:
    with pytest.raises(EncodeError, match="free translation mode"):
        encode("xin chào", source_language="vi", layout="vi_vni", translation_mode="free")


# ============================================================ decode checks

@pytest.mark.parametrize(("chunk", "why"), [
    ("vie55", "key '5' at position 4 cannot follow 'vie5' (VNI: a digit must follow the "
              "letter it marks)"),
    ("vie6t", "D(vie6t) = viêt is not a syllable of G; canonical VNI types"),
    ("vieejt", "D(vieejt) = vieejt is not a syllable of G"),   # Telex keys on VNI
])
def test_non_canonical_chunks_do_not_decode(chunk: str, why: str) -> None:
    key = encode("việt", source_language="vi", layout="vi_vni").key
    key["segments"][0]["words"][0]["units"] = [{"len": len(chunk)}]
    with pytest.raises(DecodeError, match=re.escape(why)):
        decode(chunk, key)


def test_a_character_outside_the_alphabet_is_refused() -> None:
    key = encode("việt", source_language="vi", layout="vi_vni").key
    with pytest.raises(DecodeError, match="outside the vi_vni alphabet"):
        decode("vie60t", key)


# ============================================================ §2.1 selector

def test_a_hand_set_inline_key_raises() -> None:
    result = encode("tôi có gì", source_language="vi", layout="vi_vni")
    inline = copy.deepcopy(result.key)
    inline["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="selector_mode"):
        validate_key(inline)
    with pytest.raises(KeyValidationError):
        decode(result.ciphertext, inline)
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("tôi có gì", source_language="vi", layout="vi_vni", selector_mode="inline")


# ================================================================ editions

def test_an_older_edition_cannot_carry_the_surface() -> None:
    """07 §1.5(b): an edition that does not list vi_vni.tsv refuses a VNI
    key (v1.0 … v2.2 list none of the vi tables: five distinct manifests)."""
    result = encode("việt", source_language="vi", layout="vi_vni")
    older = [sha for sha in known_editions() if "vi_vni.tsv" not in edition_tables(sha)]
    assert len(older) == 5 and tables_sha256() not in older
    for sha in older:
        stale = dict(result.key, tables_sha256=sha)
        with pytest.raises(KeyValidationError, match=r"vi_(syllables|vni)\.tsv"):
            decode(result.ciphertext, stale)


# ======================================================= toolkit and kp1

def test_the_s8_2_lookup_goldens_from_the_cli(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.2 (a): `lookup --layout vi_vni vie55`; (b) with VNI's example; a
    well-formed chunk reads the word, size 1."""
    from keypath.cli import main

    assert main(["lookup", "--layout", "vi_vni", "vie55"]) == 1
    assert capsys.readouterr().out == (
        "vie55 · (vi, vi_vni) · well-formed: no\n"
        "  violated rule: key '5' at position 4 cannot follow 'vie5' (VNI: a digit must "
        "follow the letter it marks)\n")
    assert main(["lookup", "--layout", "vi_vni", "vie6t"]) == 1
    assert capsys.readouterr().out == (
        "vie6t · (vi, vi_vni) · well-formed: no\n"
        "  violated rule: D(vie6t) = viêt is not a syllable of G; canonical VNI types a "
        "vowel's tone key right after that vowel and its modifier key (e.g. việt = vie65t)\n")
    assert main(["lookup", "--layout", "vi_vni", "vie65t"]) == 0
    assert capsys.readouterr().out == (
        "vie65t · (vi, vi_vni) · well-formed: yes\n"
        "  reading: việt\n"
        "  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)\n"
        "  0:việt\n")


def test_lookup_names_no_other_layout() -> None:
    report = lookup(["cha2", "vieejt"], "vi_vni")
    assert [e["surface"] for c in report["chunks"] for e in c["surfaces"]] == [
        "(vi, vi_vni)", "(vi, vi_vni)"]
    cha2, telex_keys = (c["surfaces"][0] for c in report["chunks"])
    assert (cha2["well_formed"], cha2["reading"], cha2["size"]) == (True, "chà", 1)
    assert not telex_keys["well_formed"]


def test_type_agrees_with_encode() -> None:
    report = type_text("Tôi có gì, xoong is of", "vi_vni")
    [block] = report["surfaces"]
    assert block["items"] == [
        {"text": "tôi", "keys": "to6i", "index": None, "size": None},
        {"text": "có", "keys": "co1", "index": None, "size": None},
        {"text": "gì", "keys": "gi2", "index": None, "size": None},
        {"literal": ", xoong is of"},
    ]
    assert telex_layout.keys_for_syllable("tôi") == "tooi"


def test_kp1_and_trace() -> None:
    """kp1 carries surface ordinal 11; trace reads each unit as its word,
    identity."""
    result = encode("chúc mừng năm mới", source_language="vi", layout="vi_vni")
    packed = keycodec.pack(result.key)
    assert dumps_key(keycodec.unpack(packed)) == dumps_key(result.key)
    obj = trace(result.ciphertext, result.key)
    assert obj["text"] == "chúc mừng năm mới"
    units = [u for s in obj["segments"] for w in s["words"] for u in w["units"]]
    assert [(u["keys"], u["reading"], u["count"], u["index"], u["choice"]) for u in units] == [
        ("chu1c", "chúc", 1, None, None), ("mu72ng", "mừng", 1, None, None),
        ("na8m", "năm", 1, None, None), ("mo71i", "mới", 1, None, None)]
    assert "    mu72ng → mừng → identity → mừng (0.00 bits)" in render(obj)
    assert "segment 1 · (vi, vi_vni) · keyed" in render(obj)
