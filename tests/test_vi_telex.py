"""M15 acceptance (docs/10 §3.1-§3.3, §6, §8.2, §1.3, §1.9, §2.1, §10 M15):
the (vi, vi_telex) surface end to end.

- Registry: language vi appended as ordinal 6, (vi, vi_telex) as surface
  ordinal 10 and vi's default layout, the layout after zh_quick; route
  tail `keystroke:vi_telex`, alphabet a-z, keyed only, reading
  vi_syllables.tsv and vi_telex.tsv, bijective (§1.3, §3.1).
- The §6.6 goldens (tests/golden/vectors_vi_telex.json): keys and unit
  lens, and the seam goldens with their words and leakage.
- Exhaustive: all 111,003 syllables of G map to distinct key strings that
  D reads back (the §1.7 fingerprints are tests/test_frozen_v3.py's).
- hòa / hoà round-trip with distinct keys; xoong, voọc, is and of as text
  are tier-3 and round-trip, while as chunks `xoong`, `is`, `of` are units.
- A message with three or more vi_telex segments round-trips.
- vi is native-only (§6.5): encode names the missing route for vi → en,
  ko, ru (and the other sources) and for en, ko, ru → vi; free mode raises.
- §8.2: `lookup --layout vi_telex vieetj` prints the (b) rejection.
- §2.1: a hand-set `inline` key raises KeyValidationError.
- §1.9: vi joins SPACED and the lowercased set, and no shipped key's
  decoding can change: no shipped key has source language vi, and on the
  v2.0 languages both sets are exactly v2.0's.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from keypath import keycodec, registry
from keypath.editions import edition_tables, known_editions
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keyspec import dumps_key, loads_key, validate_key
from keypath.layouts import vi_telex as telex_layout
from keypath.lookup import lookup, type_text
from keypath.normalize import LOWERCASE_LANGUAGES, normalize
from keypath.surfaces.base import SPACED
from keypath.tables import tables_sha256, vi_syllables
from keypath.trace import render, trace
from keypath.walk import decode, encode
from v2_snapshot import V2_CHALLENGES, V2_LANGUAGES, V2_LAYOUTS, V2_LOWERED, V2_SPACED, V2_SURFACES

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_vi_telex.json").read_text(encoding="utf-8"))
VECTORS = GOLDEN["vectors"]
SEAM = GOLDEN["seam"]
LOWER = frozenset("abcdefghijklmnopqrstuvwxyz")
SURFACE = registry.SURFACES[("vi", "vi_telex")]


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _literals(key: dict[str, Any]) -> list[str]:
    return [w["literal"]["text"] for s in key["segments"] for w in s["words"] if "literal" in w]


# ================================================================ registry

def test_registered_after_the_m13_surfaces() -> None:
    """§1.3: language vi, then (vi, vi_telex), appended; vi's default layout
    is its first surface."""
    assert tuple(registry.LANGUAGES)[: len(V2_LANGUAGES)] == V2_LANGUAGES
    assert tuple(registry.LANGUAGES)[6] == "vi"
    assert tuple(registry.SURFACES)[: len(V2_SURFACES)] == V2_SURFACES
    assert tuple(registry.SURFACES)[8:11] == (
        ("zh", "zh_cangjie"), ("zh", "zh_quick"), ("vi", "vi_telex"))
    assert registry.surface_ordinal("vi", "vi_telex") == 10
    assert registry.surface_ordinal("vi", "vi_telex") >= registry.STRICT_SELECTOR_ORDINAL
    assert registry.registered_layouts()[len(V2_LAYOUTS) :][:3] == (
        "zh_cangjie", "zh_quick", "vi_telex")
    assert registry.layouts_for("vi")[0] == "vi_telex"
    assert registry.LANGUAGES["vi"].default_layout == "vi_telex"
    assert registry.layout_info("vi_telex") is telex_layout.INFO
    registry.check_registry()


def test_surface_declarations() -> None:
    """§3.1's row 10."""
    assert SURFACE.route_tail == ("keystroke:vi_telex",)
    assert SURFACE.alphabet == LOWER
    assert SURFACE.tables == ("vi_syllables.tsv", "vi_telex.tsv")
    assert SURFACE.homophone_layer is False
    assert SURFACE.selector_modes == ("keyed",)
    assert SURFACE.units is not None
    assert SURFACE.gloss is None and SURFACE.romanize is None


def test_no_hop_leaves_or_reaches_vi() -> None:
    assert not [pair for pair in registry.HOPS if "vi" in pair]


# ================================================================= goldens

@pytest.mark.parametrize("vec", VECTORS, ids=[v["plaintext"] for v in VECTORS])
def test_golden_vectors(vec: dict[str, Any]) -> None:
    """§6.6's Telex column: keys and unit lens, no index, leakage 0."""
    result = encode(vec["plaintext"], source_language="vi")
    assert result.ciphertext == vec["ciphertext"]
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"]
    assert all(set(u) == {"len"} for u in _units(result.key))
    [segment] = result.key["segments"]
    assert (segment["language"], segment["layout"]) == ("vi", "vi_telex")
    assert segment["route"] == ["keystroke:vi_telex"]
    assert result.leakage == 0.0
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(
        vec["plaintext"], "vi")
    assert result.key == encode(vec["plaintext"], source_language="vi", layout="vi_telex").key


def test_the_golden_file_is_the_spec_table() -> None:
    by_text = {v["plaintext"]: v for v in VECTORS}
    assert len(by_text) == 17   # 15 rows, hòa / hoà and thủy / thuỷ two each
    assert by_text["chúc mừng năm mới"] == {
        "plaintext": "chúc mừng năm mới", "ciphertext": "chuscmuwfngnawmmowsi",
        "unit_lens": [5, 6, 4, 5]}
    assert [s["plaintext"] for s in SEAM] == [
        "the man can sing", "the cat sat on the mat", "xoong is of"]


@pytest.mark.parametrize("seam", SEAM, ids=[s["plaintext"] for s in SEAM])
def test_the_seam_goldens(seam: dict[str, Any]) -> None:
    """§6.6: English inside a vi text; the key and the leakage."""
    result = encode(seam["plaintext"], source_language="vi", layout="vi_telex")
    assert result.ciphertext == seam["ciphertext"]
    [segment] = result.key["segments"]
    assert segment["words"] == seam["words"]
    assert result.leakage == seam["leaked"] / seam["chars"]
    assert len(normalize(seam["plaintext"], "vi")) == seam["chars"]
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == seam["plaintext"]


def test_the_seam_leakages_are_the_acceptance_values() -> None:
    """§10 M15: `the man can sing` leakage 0; `the cat sat on the mat` 13/22."""
    assert encode("the man can sing", source_language="vi").leakage == 0
    assert encode("the cat sat on the mat", source_language="vi").leakage == 13 / 22
    assert encode("xoong is of", source_language="vi").leakage == 1


# ============================================================== exhaustive

def test_every_syllable_of_g_types_to_distinct_keys_that_d_inverts() -> None:
    """§10 M15: all 111,003 syllables of G map to distinct key strings over
    a-z that D reads back; each is one unit on the surface."""
    grammar = vi_syllables().grammar
    maps = telex_layout.SCHEME.maps()
    seen: dict[str, str] = {}
    for syllable in sorted(grammar):
        keys = telex_layout.keys_for_syllable(syllable, maps)
        assert keys not in seen, (keys, seen.get(keys), syllable)
        seen[keys] = syllable
        assert set(keys) <= LOWER
        assert telex_layout.syllable_for_keys(keys, maps) == syllable
        assert SURFACE.encode_word(syllable, "keyed") == ([{"len": len(keys)}], keys)
    assert len(seen) == len(grammar) == 111_003
    assert [(k, t) for k, _i, t in SURFACE.units()] == sorted(
        seen.items(), key=lambda kt: kt[1])


def test_hoa_and_hoa_both_round_trip_with_distinct_keys() -> None:
    keys = {}
    for text in ("hòa", "hoà", "Hòa bình", "HOÀ HỢP"):
        result = encode(text, source_language="vi")
        assert decode(result.ciphertext, result.key) == normalize(text, "vi")
        keys[text] = result.ciphertext
    assert keys["hòa"] == "hofa" and keys["hoà"] == "hoaf"
    assert keys["Hòa bình"].startswith("hofa") and keys["HOÀ HỢP"].startswith("hoaf")


@pytest.mark.parametrize("text", ["xoong", "voọc", "is", "of", "boong", "moóc", "coong",
                                  "cat", "đắk", "Xoong", "VOỌC"])
def test_words_outside_g_are_tier_3_and_round_trip(text: str) -> None:
    """§10 M15: xoong, voọc, is and of as text are tier-3 (G has no `oo`
    nucleus; `is` and `of` are English shapes)."""
    result = encode(text, source_language="vi")
    assert result.ciphertext == ""
    assert _literals(result.key) == [normalize(text, "vi")]
    assert result.leakage == 1
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, "vi")


def test_as_chunks_xoong_is_and_of_are_other_syllables() -> None:
    """§6.5: a chunk may be well-formed while the same letters as text are
    not: `xoong` decodes to xông, `is` to í, `of` to ò."""
    reads = {c: SURFACE.unit_candidates(c, "keyed").candidates for c in ("xoong", "is", "of")}
    assert reads == {"xoong": ("xông",), "is": ("í",), "of": ("ò",)}
    result = encode("xông í ò", source_language="vi")
    assert result.ciphertext == "xoongisof"
    assert decode(result.ciphertext, result.key) == "xông í ò"


def test_normalization_before_the_grammar() -> None:
    """Capitals and decomposed marks normalize (NFC, lowercase) before E."""
    for text in ("VIỆT", "Việt", "việt", "việt"):
        assert encode(text, source_language="vi").ciphertext == "vieejt"


# ================================================================ segments

def test_a_message_with_several_telex_segments_round_trips() -> None:
    """§10 M15: a vi message with three or more vi_telex segments."""
    text = "Xin chào, tôi là người Việt Nam. Hòa bình, hoà hợp!"
    norm = normalize(text, "vi")
    cuts = [0, 9, 23, 34, len(norm)]
    segments = [{"length": b - a, "route": "vi", "layout": "vi_telex"}
                for a, b in zip(cuts, cuts[1:])]
    result = encode(text, source_language="vi", segments=segments)
    assert len(result.key["segments"]) == 4
    assert all(s["layout"] == "vi_telex" for s in result.key["segments"])
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == norm
    whole = encode(text, source_language="vi")
    assert decode(whole.ciphertext, whole.key) == norm
    # a cut inside a word splits it; each piece is its own word (or literal)
    split = encode("người", source_language="vi", segments=[
        {"length": 2, "route": "vi"}, {"length": 3, "route": "vi"}])
    assert decode(split.ciphertext, split.key) == "người"


# ============================================================ native-only

@pytest.mark.parametrize("target", ["en", "ko", "ru", "zh", "ja", "es"])
def test_a_vi_source_routed_elsewhere_names_the_missing_route(target: str) -> None:
    with pytest.raises(EncodeError, match=f"no translation route vi->{target}"):
        encode("xin chào", source_language="vi", route_language=target)
    with pytest.raises(EncodeError, match=f"no translation route vi->{target}"):
        encode("xin chào", source_language="vi",
               segments=[{"length": 3, "route": "vi"}, {"length": 5, "route": target}])


@pytest.mark.parametrize(("source", "text"), [
    ("en", "hello"), ("ko", "사랑"), ("ru", "привет"), ("zh", "你好"), ("ja", "ねこ"),
    ("es", "hola"),
])
def test_no_other_source_reaches_vi(source: str, text: str) -> None:
    with pytest.raises(EncodeError, match=f"no translation route {source}->vi"):
        encode(text, source_language=source, route_language="vi")
    with pytest.raises(EncodeError, match=f"no translation route {source}->vi"):
        encode(text, source_language=source, route_language="vi", layout="vi_telex")


def test_free_mode_raises() -> None:
    with pytest.raises(EncodeError, match="free translation mode"):
        encode("xin chào", source_language="vi", translation_mode="free")
    with pytest.raises(EncodeError, match="no translation route en->vi"):
        encode("hello", source_language="en", route_language="vi", translation_mode="free")


def test_a_key_with_a_hop_into_vi_does_not_decode() -> None:
    """No hop is registered, so a hand-made route through one is refused."""
    result = encode("xin chào", source_language="vi")
    forged = copy.deepcopy(result.key)
    forged["source_language"] = "en"
    forged["segments"][0]["route"] = ["translate:en>vi", "keystroke:vi_telex"]
    for word in forged["segments"][0]["words"]:
        word["translation"] = {"tier": 1, "index": 0}
    with pytest.raises((KeyValidationError, DecodeError), match="en>vi"):
        decode(result.ciphertext, forged)


# ============================================================ decode checks

@pytest.mark.parametrize(("chunk", "why"), [
    ("vieetj", "D(vieetj) = viêtj is not a syllable of G"),
    ("xooong", "D(xooong) = xôong is not a syllable of G"),   # an undo escape
    ("tieengs", "D(tieengs) = tiêngs is not a syllable of G"),  # a late mark
    ("nguw", "D(nguw) = ngư"),   # well-formed: lone w after u is ư's modifier
    ("w", "D(w) = w is not a syllable of G"),                  # lone w is not ư
])
def test_non_canonical_chunks_do_not_decode(chunk: str, why: str) -> None:
    key = encode("việt", source_language="vi").key
    key["segments"][0]["words"][0]["units"] = [{"len": len(chunk)}]
    if chunk == "nguw":
        assert decode(chunk, key) == "ngư"
        return
    with pytest.raises(DecodeError, match=why.replace("(", r"\(").replace(")", r"\)")):
        decode(chunk, key)


def test_a_unit_with_an_index_does_not_decode() -> None:
    key = encode("việt", source_language="vi").key
    key["segments"][0]["words"][0]["units"] = [{"len": 6, "homophone_index": 0}]
    with pytest.raises((KeyValidationError, DecodeError), match="homophone"):
        decode("vieejt", key)


def test_a_character_outside_a_z_is_refused() -> None:
    key = encode("việt", source_language="vi").key
    with pytest.raises(DecodeError, match="outside the vi_telex alphabet"):
        decode("viee6t", key)


# ============================================================ §2.1 selector

def test_a_hand_set_inline_key_raises() -> None:
    result = encode("tôi có gì", source_language="vi")
    inline = copy.deepcopy(result.key)
    inline["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="selector_mode"):
        validate_key(inline)
    with pytest.raises(KeyValidationError):
        decode(result.ciphertext, inline)
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("tôi có gì", source_language="vi", selector_mode="inline")


# ================================================================ editions

def test_an_older_edition_cannot_carry_the_surface() -> None:
    """07 §1.5(b): an edition that does not list the vi tables refuses a vi
    key (v1.0 … v2.2 list neither: five distinct manifests)."""
    result = encode("việt", source_language="vi")
    older = [sha for sha in known_editions() if "vi_telex.tsv" not in edition_tables(sha)]
    assert len(older) == 5 and tables_sha256() not in older
    for sha in older:
        stale = dict(result.key, tables_sha256=sha)
        with pytest.raises(KeyValidationError, match=r"vi_(syllables|telex)\.tsv"):
            decode(result.ciphertext, stale)


# ======================================================= toolkit and kp1

def test_the_s8_2_lookup_golden_from_the_cli(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.2: `lookup --layout vi_telex vieetj` → the (b) rejection; a
    well-formed chunk reads the word, size 1."""
    from keypath.cli import main

    assert main(["lookup", "--layout", "vi_telex", "vieetj"]) == 1
    assert capsys.readouterr().out == (
        "vieetj · (vi, vi_telex) · well-formed: no\n"
        "  violated rule: D(vieetj) = viêtj is not a syllable of G; canonical Telex types "
        "a vowel's tone key right after that vowel and its modifier key (e.g. việt = vieejt)\n")
    assert main(["lookup", "--layout", "vi_telex", "vieejt"]) == 0
    assert capsys.readouterr().out == (
        "vieejt · (vi, vi_telex) · well-formed: yes\n"
        "  reading: việt\n"
        "  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)\n"
        "  0:việt\n")


def test_lookup_names_no_other_layout() -> None:
    report = lookup(["xoong", "cat"], "vi_telex")
    assert [e["surface"] for c in report["chunks"] for e in c["surfaces"]] == [
        "(vi, vi_telex)", "(vi, vi_telex)"]
    xoong, cat = (c["surfaces"][0] for c in report["chunks"])
    assert (xoong["well_formed"], xoong["reading"], xoong["size"]) == (True, "xông", 1)
    assert not cat["well_formed"] and cat["error"].startswith("D(cat) = cat is not")


def test_type_agrees_with_encode() -> None:
    report = type_text("Tôi có gì, xoong is of", "vi_telex")
    [block] = report["surfaces"]
    assert block["items"] == [
        {"text": "tôi", "keys": "tooi", "index": None, "size": None},
        {"text": "có", "keys": "cos", "index": None, "size": None},
        {"text": "gì", "keys": "gif", "index": None, "size": None},
        {"literal": ", xoong is of"},
    ]


def test_kp1_and_trace() -> None:
    """kp1 carries the new ordinals (language 6, surface 10); trace reads
    each unit as its word, identity."""
    result = encode("chúc mừng năm mới", source_language="vi")
    packed = keycodec.pack(result.key)
    assert dumps_key(keycodec.unpack(packed)) == dumps_key(result.key)
    obj = trace(result.ciphertext, result.key)
    assert obj["text"] == "chúc mừng năm mới"
    units = [u for s in obj["segments"] for w in s["words"] for u in w["units"]]
    assert [(u["keys"], u["reading"], u["count"], u["index"], u["choice"]) for u in units] == [
        ("chusc", "chúc", 1, None, None), ("muwfng", "mừng", 1, None, None),
        ("nawm", "năm", 1, None, None), ("mowsi", "mới", 1, None, None)]
    assert "    muwfng → mừng → identity → mừng (0.00 bits)" in render(obj)


# ============================================================== §1.9 sets

def test_vi_joins_spaced_and_the_lowercased_set_and_no_shipped_key_changes() -> None:
    """§1.9: SPACED and the lowercased set gain vi (and el at M17).  Decode
    reads only is_spaced(source_language), and encode normalizes with the
    source language: on the v2.0 languages both sets are exactly v2.0's,
    and no key shipped before M15 has source language vi (it could not
    validate then), so no such key's decoding can change.  Challenges added
    at M18 (docs/10 §1.9) may be Vietnamese: they are minted with vi in
    both sets."""
    assert "vi" in SPACED and "vi" in LOWERCASE_LANGUAGES
    assert SPACED == V2_SPACED | {"vi", "el"} and LOWERCASE_LANGUAGES == V2_LOWERED | {"vi", "el"}
    assert SPACED & set(V2_LANGUAGES) == V2_SPACED
    assert LOWERCASE_LANGUAGES & set(V2_LANGUAGES) == V2_LOWERED
    sources: set[str] = set()
    for name in V2_CHALLENGES:
        path = ROOT / "puzzles" / name / "key.json"
        sources.add(json.loads(path.read_text(encoding="utf-8"))["source_language"])
    for path in sorted((ROOT / "tests" / "golden").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("key"), dict):
            sources.add(data["key"]["source_language"])
        if isinstance(data, dict) and "segments" in data and "keypath" in data:
            sources.add(data["source_language"])
    corpus = json.loads((ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json")
                        .read_text(encoding="utf-8"))
    sources.update(case["key"]["source_language"] for case in corpus["cases"])
    later = {f"puzzles/{p.name}/key.json" for p in (ROOT / "puzzles").glob("challenge-*")
             if p.name not in V2_CHALLENGES}
    for line in (ROOT / "tests" / "golden" / "kp1.jsonl").read_text(encoding="utf-8").splitlines():
        if json.loads(line)["source"] not in later:
            sources.add(keycodec.unpack(json.loads(line)["kp1"])["source_language"])
    assert sources and sources <= set(V2_LANGUAGES)
