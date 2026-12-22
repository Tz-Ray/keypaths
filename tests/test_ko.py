"""M9 (docs/07 §3, §4, §6, §10): the ko language, the (ko, ko_dubeolsik)
surface and the ko<->en hops, end to end.

- The §6 goldens (tests/golden/vectors_ko.json, append-only).
- ko text: NFC only (never NFKC, no case); words are maximal runs of
  [가-힣ㄱ-ㅣ]; everything else (U+3164, archaic and conjoining jamo,
  halfwidth jamo, latin, digits, punctuation) is a tier-3 literal.  One
  unit per syllable or jamo; no homophone_index; ko is SPACED.
- The layout-local alphabet a-z + QWERTOP; 1.0 keys cannot use ko.
- analyze/lookup report 1 candidate for `rnr` on (ko, ko_dubeolsik).
- ko<->en hops over kengdic (tier 1 on exact-gloss candidates only):
  en->ko, ko->en, es->en->ko, ko->en->zh, ko->en->ja, zh->en->ko, and a ko
  message mixing native, ko->en->zh and ko->en segments.
- Free mode on ko raises; the edition must list the ko tables (§1.5(b)).
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from keypath import registry
from keypath.analyze import analyze
from keypath.cli import main
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keyspec import validate_key
from keypath.layouts import ko_dubeolsik
from keypath.lookup import describe_layouts, lookup
from keypath.normalize import normalize
from keypath.surfaces import ko
from keypath.tables import cedict, es_en, jmdict, kengdic
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_ko.json").read_text(encoding="utf-8")
)["vectors"]
KO_TAIL = ["keystroke:ko_dubeolsik"]
KO_TABLES = ("ko_dubeolsik.tsv", "ko_en_kengdic.tsv")


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _literals(key: dict[str, Any]) -> list[str]:
    return [w["literal"]["text"] for s in key["segments"] for w in s["words"] if "literal" in w]


def _round_trip(text: str, **kwargs: Any) -> Any:
    result = encode(text, **kwargs)
    source = kwargs.get("source_language", "zh")
    assert decode(result.ciphertext, result.key) == normalize(text, source)
    return result


# ================================================================ goldens

@pytest.mark.parametrize("vec", GOLDEN, ids=[v["ciphertext"] for v in GOLDEN])
def test_golden_encode_and_decode(vec: dict[str, Any]) -> None:
    result = encode(vec["plaintext"], source_language=vec["source_language"])
    assert result.ciphertext == vec["ciphertext"] == "".join(vec["units"])
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"] == [
        len(u) for u in vec["units"]]
    [segment] = result.key["segments"]
    assert (segment["language"], segment["layout"], segment["route"]) == (
        "ko", vec["layout"], KO_TAIL)
    assert all(set(u) == {"len"} for u in _units(result.key))  # no homophone_index
    assert decode(vec["ciphertext"], result.key) == vec["plaintext"]
    named = encode(vec["plaintext"], source_language="ko", layout="ko_dubeolsik")
    assert (named.ciphertext, named.key) == (result.ciphertext, result.key)
    assert [ko_dubeolsik.keys_for_unit(ch) for ch in vec["plaintext"]] == vec["units"]


def test_golden_file_covers_the_s6_list() -> None:
    assert {v["plaintext"]: v["ciphertext"] for v in GOLDEN} == {
        "안녕하세요": "dkssudgktpdy",
        "한국어": "gksrnrdj",
        "빠르다": "Qkfmek",
        "ㅋㅋㅋ": "zzz",
    }


# ================================================== registry (07 §2-§4)

def test_ko_is_registered() -> None:
    lang = registry.language("ko")
    assert lang is not None and lang.default_layout == "ko_dubeolsik"
    assert lang.spaced and not lang.lowercase
    assert registry.layouts_for("ko") == ("ko_dubeolsik",)
    surface = registry.surface("ko", "ko_dubeolsik")
    assert surface is not None
    assert surface.route_tail == tuple(KO_TAIL)
    assert surface.alphabet == frozenset("abcdefghijklmnopqrstuvwxyzQWERTOP")
    assert surface.tables == ("ko_dubeolsik.tsv",)
    assert not surface.homophone_layer and surface.selector_modes == ("keyed",)
    for pair in (("en", "ko"), ("ko", "en")):
        hop = registry.hop(*pair)
        assert hop is not None and hop.tables == ("ko_en_kengdic.tsv",)
        assert hop.name == hop.edge.name == f"translate:{pair[0]}>{pair[1]}"
    assert registry.layout_info("ko_dubeolsik") is ko_dubeolsik.INFO


# =========================================== normalization, tokenization

def test_ko_normalization_is_nfc_only() -> None:
    assert normalize("\u1100\u1161\u11a8", "ko") == "각"   # NFC composes L+V+T
    assert normalize("가\u11a8", "ko") == "각"
    assert normalize("\u110f\u110f\u110f", "ko") == "\u110f\u110f\u110f"  # no vowel: stays
    assert normalize("\uffa1 \u3164 \u3165", "ko") == "\uffa1 \u3164 \u3165"          # never NFKC
    assert normalize("Hello  안녕", "ko") == "Hello 안녕"    # no case; spaces collapse


def test_word_class_is_exactly_the_s6_ranges() -> None:
    """Over every code point: a one-character word iff U+AC00-U+D7A3 or
    U+3131-U+3163."""
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        expected = 0xAC00 <= cp <= 0xD7A3 or 0x3131 <= cp <= 0x3163
        assert (ko.tokenize(chr(cp)) == [("word", chr(cp))]) is expected, hex(cp)


def test_tokenizer_words_are_hangul_runs() -> None:
    assert ko.tokenize("안녕, ㅋㅋ world! 세계\u110f가") == [
        ("word", "안녕"), ("sep", ", "), ("word", "ㅋㅋ"), ("sep", " world! "),
        ("word", "세계"), ("sep", "\u110f"), ("word", "가"),
    ]
    assert ko.tokenize("ㅋㅋ가ㅣ") == [("word", "ㅋㅋ가ㅣ")]
    assert ko.tokenize("") == []


# ============================================================ native ko

def test_one_unit_per_syllable_or_jamo() -> None:
    result = _round_trip("ㅋㅋ가ㅘ", source_language="ko")
    [word] = result.key["segments"][0]["words"]
    assert word == {"units": [{"len": 1}, {"len": 1}, {"len": 2}, {"len": 2}]}
    assert result.ciphertext == "zzrkhk"


def test_two_word_message_has_no_space_literal() -> None:
    """ko is SPACED (07 §3): the single space between two encoded words is
    elided by encode and re-inserted by decode."""
    text = "안녕하세요 한국어 빠르다 ㅋㅋㅋ"
    result = _round_trip(text, source_language="ko")
    words = result.key["segments"][0]["words"]
    assert len(words) == 4 and _literals(result.key) == []
    assert result.ciphertext == "dkssudgktpdygksrnrdjQkfmekzzz"


@pytest.mark.parametrize(
    ("text", "literals"),
    [
        ("안녕  세계", []),              # collapsed to one space: the joiner
        ("안녕 , 세계", [" , "]),
        (" 안녕 세계 ", [" ", " "]),     # a space next to no second word is literal
        ("안녕\t세계", ["\t"]),
        ("안녕\n세계", ["\n"]),
        ("안녕 1 세계", [" 1 "]),
    ],
)
def test_other_separators_ride_as_literals(text: str, literals: list[str]) -> None:
    result = _round_trip(text, source_language="ko")
    assert _literals(result.key) == literals
    assert result.ciphertext == "dkssudtprP"


@pytest.mark.parametrize(
    ("text", "literal"),
    [
        ("\u110f\u110f\u110f", "\u110f\u110f\u110f"),   # U+110F x3: conjoining, left by NFC
        ("\u3165", "\u3165"),                           # U+3165: archaic compatibility jamo
        ("\uffa1", "\uffa1"),                           # U+FFA1: halfwidth jamo
        ("\u3164", "\u3164"),                           # U+3164 HANGUL FILLER
        ("\u318e", "\u318e"),                           # U+318E: archaic
        ("\ua960", "\ua960"),                           # extended-A conjoining initial
        ("\ud7b0", "\ud7b0"),                           # extended-B conjoining vowel
        ("\u11c3", "\u11c3"),                           # an archaic conjoining final
    ],
)
def test_tier3_hangul_is_never_compatibility_mapped(text: str, literal: str) -> None:
    result = _round_trip(text, source_language="ko")
    assert result.ciphertext == ""
    assert result.key["segments"][0]["words"] == [{"literal": {"tier": 3, "text": literal}}]
    assert result.leakage == 1.0


def test_syllable_followed_by_a_conjoining_final() -> None:
    """가 + U+11C3: NFC leaves the archaic final, so 가 is a unit and the
    final a literal; a modern final (U+11A8) is composed by NFC first."""
    result = _round_trip("가\u11c3", source_language="ko")
    assert result.ciphertext == "rk"
    assert result.key["segments"][0]["words"] == [
        {"units": [{"len": 2}]}, {"literal": {"tier": 3, "text": "\u11c3"}}]
    composed = _round_trip("가\u11a8", source_language="ko")
    assert composed.ciphertext == "rkr" and _literals(composed.key) == []
    assert decode(composed.ciphertext, composed.key) == "각"


def test_mixed_hangul_latin_digits_punctuation() -> None:
    text = "안녕 Hello, 세계! 2026년 ㅋㅋ? \u110f\u110f 가\uffa1나"
    result = _round_trip(text, source_language="ko")
    # latin keeps its case (ko is not lowercased); 년 and ㅋㅋ are joined by
    # an elided space
    assert _literals(result.key) == [" Hello, ", "! 2026", "? \u110f\u110f ", "\uffa1"]
    assert result.ciphertext == "".join(
        ko_dubeolsik.keys_for_unit(ch) for ch in "안녕세계년ㅋㅋ가나")


# ====================================================== key-level rules

def test_units_carry_no_homophone_index_and_decode_rejects_one() -> None:
    result = encode("국", source_language="ko")
    key = copy.deepcopy(result.key)
    key["segments"][0]["words"][0]["units"][0]["homophone_index"] = 0
    with pytest.raises(KeyValidationError, match="no homophone layer"):
        decode(result.ciphertext, key)


@pytest.mark.parametrize("bad", ["r,", "r1", "rY", "r ", "r;", "Rㅏ"])
def test_characters_outside_the_ko_alphabet_are_rejected(bad: str) -> None:
    key = encode("가", source_language="ko").key
    assert decode("rk", key) == "가"
    with pytest.raises(DecodeError, match="outside the ko_dubeolsik alphabet"):
        decode(bad, key)


def test_a_daqian_unit_inside_a_ko_segment_is_rejected() -> None:
    key = encode("한", source_language="ko").key  # one unit of len 3
    with pytest.raises(DecodeError, match="outside the ko_dubeolsik alphabet"):
        decode("su3", key)


@pytest.mark.parametrize("bad", ["rr", "kr", "zz"])
def test_in_alphabet_keys_that_type_no_unit_are_rejected(bad: str) -> None:
    key = encode("가", source_language="ko").key
    with pytest.raises(DecodeError, match="malformed unit"):
        decode(bad, key)


@pytest.mark.parametrize(
    ("text", "kwargs", "where"),
    [
        ("안녕", {"source_language": "ko"}, "source_language"),
        ("love", {"source_language": "en", "route_language": "ko"}, "language"),
        ("사랑", {"source_language": "ko", "route_language": "en"}, "source_language"),
    ],
)
def test_a_1_0_key_cannot_use_ko(text: str, kwargs: dict[str, Any], where: str) -> None:
    result = encode(text, **kwargs)
    assert decode(result.ciphertext, result.key) == text
    with pytest.raises(KeyValidationError, match=f"{where}.*not a v1 language"):
        decode(result.ciphertext, dict(result.key, keypath="1.0"))


def test_encode_rejects_unregistered_ko_layouts() -> None:
    for layout in ("zh_daqian", "ko_sebeolsik", "KO_DUBEOLSIK"):
        with pytest.raises(EncodeError, match="not registered for language 'ko'"):
            encode("안녕", source_language="ko", layout=layout)


# ================================================ analyze, lookup, layouts

def test_analyze_reports_1_candidate_for_rnr(tmp_path: Path,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    """07 §10 M9: analyze reports 1 for `rnr` on (ko, ko_dubeolsik)."""
    result = encode("국", source_language="ko")
    assert result.ciphertext == "rnr"
    report = analyze(result.key, "rnr")
    [segment] = report["segments"]
    assert (segment["language"], segment["layout"]) == ("ko", "ko_dubeolsik")
    assert segment["unit_candidate_counts"] == [1] and segment["unit_errors"] == []
    full = analyze(encode("한국어 ㅋㅋ", source_language="ko").key, "gksrnrdjzz")
    assert full["segments"][0]["unit_candidate_counts"] == [1, 1, 1, 1, 1]
    key_file = tmp_path / "k.json"
    key_file.write_text(json.dumps(result.key, ensure_ascii=False), encoding="utf-8")
    assert main(["analyze", "--key", str(key_file), "rnr"]) == 0
    assert "candidate set sizes: [1]" in capsys.readouterr().out


def test_lookup_rnr_shows_guk(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["lookup", "--layout", "ko_dubeolsik", "rnr"]) == 0
    out = capsys.readouterr().out
    assert "rnr · (ko, ko_dubeolsik) · well-formed: yes" in out and "0:국" in out
    report = lookup(["rnr", "rr", "su3", "ㄱ"], "ko_dubeolsik", language="ko")
    entries = [c["surfaces"][0] for c in report["chunks"]]
    assert entries[0]["reading"] == "국" and entries[0]["size"] == entries[0]["public_size"] == 1
    assert entries[0]["identity"] is True
    assert entries[0]["candidates"] == [{"rank": 0, "candidate": "국"}]
    assert [e["well_formed"] for e in entries] == [True, False, False, False]
    assert "types no single syllable or jamo" in entries[1]["error"]
    assert "outside the ko_dubeolsik alphabet" in entries[2]["error"]


def test_lookup_and_analyze_agree_on_a_ko_message() -> None:
    result = encode("안녕하세요 ㅋㅋㅋ 빠르다", source_language="ko")
    counts = analyze(result.key, result.ciphertext)["segments"][0]["unit_candidate_counts"]
    pos = 0
    for unit, count in zip(_units(result.key), counts, strict=True):
        chunk = result.ciphertext[pos : pos + unit["len"]]
        entry = lookup([chunk], "ko_dubeolsik")["chunks"][0]["surfaces"][0]
        assert entry["well_formed"] and entry["public_size"] == count == 1
        pos += unit["len"]


def test_layouts_ko_dubeolsik(capsys: pytest.CaptureFixture[str]) -> None:
    [entry] = describe_layouts("ko_dubeolsik")
    assert entry["surfaces"] == ["(ko, ko_dubeolsik)", "(zh, ko_dubeolsik)"]
    assert entry["alphabet"] == "a-z E O-R T W"
    assert entry["map"] == ko_dubeolsik.keyboard_map()
    assert main(["layouts", "ko_dubeolsik"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("ko_dubeolsik: Hangul Dubeolsik")
    assert "shifted (Shift+key): Q ㅃ" in out and "compound finals: ㄳ rt" in out


# ============================================================ tier 2 (§2)

def test_free_mode_on_ko_raises() -> None:
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello friend", source_language="en", route_language="ko",
               translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("안녕 세계", source_language="ko", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("사랑", source_language="ko", route_language="zh", translation_mode="free")


def test_hand_built_tier2_record_on_ko_does_not_decode() -> None:
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    tier2 = free.key["segments"][0]["words"][0]["translation"]
    lexical = encode("love", source_language="en", route_language="ko")
    key = copy.deepcopy(lexical.key)
    key["segments"][0]["words"][0]["translation"] = tier2
    validate_key(key)
    with pytest.raises(DecodeError, match="tier-2 translation record is only valid on"):
        decode(lexical.ciphertext, key)


@pytest.mark.parametrize("field", ["translation", "translations"])
def test_hop_free_ko_segment_carries_no_translation_record(field: str) -> None:
    """A native ko segment has zero hops: a tier-2 record (07 §2) or any
    other translation record on one of its words does not decode."""
    result = encode("안녕 세계", source_language="ko")
    for record, error in (({"tier": 2, "engine": "mockmt-1", "patch": []}, r"tier-2.*no hops"),
                          ({"tier": 1, "index": 0}, "1 translation records for 0 hops")):
        key = copy.deepcopy(result.key)
        word = key["segments"][0]["words"][0]
        word[field] = record if field == "translation" else [record]
        validate_key(key)
        with pytest.raises(DecodeError, match=error):
            decode(result.ciphertext, key)


# ============================================================ ko<->en hops

def _translated_words(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [w for s in key["segments"] for w in s["words"]
            if "translation" in w or "translations" in w]


def test_en_to_ko_takes_the_first_exact_gloss_candidate() -> None:
    """Tier 1 over kengdic: the first candidate in the
    §6 en->ko order whose merged gloss list contains the English word; the
    index points into that list."""
    table = kengdic()
    for en_word in ("love", "apple", "water", "friend", "school", "hello", "book"):
        result = _round_trip(en_word, source_language="en", route_language="ko")
        exact = [s for s in table.candidates_by_en[en_word]
                 if en_word in table.glosses_by_surface[s]]
        ko_word = exact[0]
        [word] = result.key["segments"][0]["words"]
        assert word["translation"] == {
            "tier": 1, "index": table.glosses_by_surface[ko_word].index(en_word)}
        assert result.ciphertext == "".join(ko_dubeolsik.keys_for_unit(c) for c in ko_word)
        assert [u["len"] for u in word["units"]] == [
            len(ko_dubeolsik.keys_for_unit(c)) for c in ko_word]
    assert kengdic().glosses_by_surface["사과"] == ("apology", "apple")  # DECISIONS M9-1 11
    apple = encode("apple", source_language="en", route_language="ko")
    assert apple.key["segments"][0]["words"][0]["translation"]["index"] == 1


def test_en_word_without_an_exact_gloss_candidate_is_a_literal() -> None:
    table = kengdic()
    assert table.candidates_by_en["become"]  # candidates exist, none exact
    assert not any("become" in table.glosses_by_surface[s]
                   for s in table.candidates_by_en["become"])
    result = _round_trip("become love", source_language="en", route_language="ko")
    assert _literals(result.key) == ["become "]


def test_ko_to_en_takes_the_first_single_word_gloss() -> None:
    """물's list is ('color of something', 'water'): the first gloss is no
    English word (no en->ko list, and en_identity cannot type it), so the
    hop takes 'water'.  A ko>en record indexes the decode side of the hop:
    물's position in the en->ko list of 'water' (as zh>en indexes
    CC-CEDICT's en->zh list)."""
    table = kengdic()
    assert table.glosses_by_surface["물"] == ("color of something", "water")
    assert "color of something" not in table.candidates_by_en
    result = _round_trip("물", source_language="ko", route_language="en")
    [word] = result.key["segments"][0]["words"]
    assert word["translation"] == {
        "tier": 1, "index": table.candidates_by_en["water"].index("물")}
    assert result.ciphertext == "water"
    assert result.key["segments"][0]["route"] == ["translate:ko>en", "keystroke:en_identity"]


def test_dictionary_form_predicates_ride_as_literals_as_on_cedict() -> None:
    """§6 keeps a leading `to ` "as in CC-CEDICT", and tier 1 takes exact
    glosses only, so a predicate glossed 'to go' / 'to be good' has no hop:
    가다, 하다, 좋다 are literals on ko>en, as 去 and 吃 are on zh>en and
    `go` is on en>zh (the frozen v1.0 behaviour).  Nouns translate
    (README "How it works")."""
    table = kengdic()
    for word, gloss in (("가다", "to go"), ("하다", "to do"), ("좋다", "to be good")):
        assert gloss in table.glosses_by_surface[word]
        result = _round_trip(word, source_language="ko", route_language="en")
        assert result.ciphertext == "" and _literals(result.key) == [word]
    assert "to go" in cedict().glosses_by_trad["去"]
    zh = _round_trip("去 吃", source_language="zh", route_language="en")
    assert zh.ciphertext == "" and _literals(zh.key) == ["去 吃"]
    en = _round_trip("go", source_language="en", route_language="zh")
    assert en.ciphertext == "" and _literals(en.key) == ["go"]
    for source, route, text in (("ko", "en", "사과 물 집 학교 친구"),
                                ("en", "ko", "apple water house school friend")):
        nouns = _round_trip(text, source_language=source, route_language=route)
        assert nouns.ciphertext and _literals(nouns.key) == []


ROUTES = [
    # (source, route, text)
    ("en", "ko", "i love the world and music"),
    ("en", "ko", "school book house tree flower sea sky"),
    ("ko", "en", "사랑 친구 학교 세계 물 음악"),
    ("ko", "en", "밤 하늘 별, 안녕하세요! ㅋㅋ 2026"),
    ("es", "ko", "amigo música agua escuela"),
    ("ko", "zh", "친구 학교 음악 세계"),
    ("ko", "ja", "학교 사랑 음악"),
    ("zh", "ko", "朋友學校音樂世界"),
]


@pytest.mark.parametrize(("source", "route", "text"), ROUTES)
def test_routes_round_trip(source: str, route: str, text: str) -> None:
    result = _round_trip(text, source_language=source, route_language=route)
    [segment] = result.key["segments"]
    hops = [step for step in segment["route"] if step.startswith("translate:")]
    expected = {
        ("en", "ko"): ["translate:en>ko"],
        ("ko", "en"): ["translate:ko>en"],
        ("es", "ko"): ["translate:es>en", "translate:en>ko"],
        ("ko", "zh"): ["translate:ko>en", "translate:en>zh"],
        ("ko", "ja"): ["translate:ko>en", "translate:en>ja"],
        ("zh", "ko"): ["translate:zh>en", "translate:en>ko"],
    }[(source, route)]
    assert hops == expected
    assert len(_translated_words(result.key)) >= 3  # the route is really taken


def _first_exact(candidates: tuple[str, ...], glosses: Any, en_word: str,
                 surface: tuple[str, str]) -> str:
    """The candidate a tier-1 hop onto `surface` takes: the first whose
    gloss list holds the English word and which the surface can type."""
    target = registry.SURFACES[surface]
    return next(c for c in candidates if en_word in glosses.get(c, ())
                and target.encode_word(c, "keyed") is not None)


def test_pivot_records_point_into_each_hops_list() -> None:
    """Each record of a pivot indexes the list that hop's decode side walks
    back through: an x>en record the en->x candidates of the English word,
    an en>x record the x word's gloss list."""
    table = kengdic()
    # ko->en->zh: 친구 -> friend -> the first exact CC-CEDICT candidate
    result = _round_trip("친구", source_language="ko", route_language="zh")
    first, second = result.key["segments"][0]["words"][0]["translations"]
    assert table.candidates_by_en["friend"][first["index"]] == "친구"
    zh_word = _first_exact(cedict().candidates_by_en["friend"], cedict().glosses_by_trad,
                           "friend", ("zh", "zh_daqian"))
    assert second == {"tier": 1, "index": cedict().glosses_by_trad[zh_word].index("friend")}
    # zh->en->ko: 朋友 -> friend -> 친구
    zh_to_ko = _round_trip("朋友", source_language="zh", route_language="ko")
    back = zh_to_ko.key["segments"][0]["words"][0]["translations"]
    assert cedict().candidates_by_en["friend"][back[0]["index"]] == "朋友"
    assert _first_exact(table.candidates_by_en["friend"], table.glosses_by_surface,
                        "friend", ("ko", "ko_dubeolsik")) == "친구"
    assert table.glosses_by_surface["친구"][back[1]["index"]] == "friend"
    assert zh_to_ko.ciphertext == "clsrn"
    # es->en->ko: amigo -> friend -> 친구
    es = _round_trip("amigo", source_language="es", route_language="ko")
    assert es_en().translations_by_es["amigo"] == ("friend",)
    assert es.ciphertext == "clsrn"
    # ko->en->ja: 학교 -> school -> the first exact JMdict candidate
    ja = _round_trip("학교", source_language="ko", route_language="ja")
    ja_first, ja_second = ja.key["segments"][0]["words"][0]["translations"]
    assert table.candidates_by_en["school"][ja_first["index"]] == "학교"
    ja_word = _first_exact(jmdict().candidates_by_en["school"], jmdict().glosses_by_word,
                           "school", ("ja", "ja_romaji"))
    assert ja_word != jmdict().candidates_by_en["school"][0]  # スクール: katakana, untypable
    assert ja_second == {"tier": 1, "index": jmdict().glosses_by_word[ja_word].index("school")}


def test_ko_message_mixing_native_and_translated_segments() -> None:
    """07 §10 M9 shape: source ko, segments [ko native (>= 2 words),
    ko->en->zh, ko->en], with the ko->en->zh segment on zh_daqian.  The
    acceptance variant, on the hanja-conversion surface (zh, ko_dubeolsik),
    is pinned as a golden triple in tests/test_ko_hanja.py."""
    text = "안녕하세요 한국어 친구 학교 음악 세계"
    lengths = [len("안녕하세요 한국어 "), len("친구 학교 "), len("음악 세계")]
    result = encode(text, source_language="ko", segments=[
        {"length": lengths[0], "route": "ko"},
        {"length": lengths[1], "route": "zh"},
        {"length": lengths[2], "route": "en"},
    ])
    assert decode(result.ciphertext, result.key) == text
    segs = result.key["segments"]
    assert [(s["language"], s["layout"], s["route"]) for s in segs] == [
        ("ko", "ko_dubeolsik", ["keystroke:ko_dubeolsik"]),
        ("zh", "zh_daqian",
         ["translate:ko>en", "translate:en>zh", "homophone:zh", "keystroke:zh_daqian"]),
        ("en", "en_identity", ["translate:ko>en", "keystroke:en_identity"]),
    ]
    assert len([w for w in segs[0]["words"] if "units" in w]) == 2
    assert len(_translated_words(result.key)) == 4
    # only the space closing each of the first two segments is literal
    assert _literals(result.key) == [" ", " "]
    assert result.ciphertext.startswith("dkssudgktpdygksrnrdj")
    assert result.ciphertext.endswith("musicworld")


def test_en_message_with_ko_and_en_segments() -> None:
    text = "i love music and the world"
    result = encode(text, source_language="en", segments=[
        {"length": 13, "route": "ko"},
        {"length": len(text) - 13, "route": "en"},
    ])
    assert decode(result.ciphertext, result.key) == text
    assert result.key["segments"][0]["layout"] == "ko_dubeolsik"


# ===================================================== editions (§1.5(b))

@pytest.mark.parametrize("edition", ["v1.0", "v1.1", "v1.2"])
@pytest.mark.parametrize(
    ("text", "kwargs", "owner", "table"),
    [
        ("안녕", {"source_language": "ko"}, r"surface \(ko, ko_dubeolsik\)", "ko_dubeolsik"),
        ("사랑", {"source_language": "ko", "route_language": "en"},
         r"hop translate:ko>en", "ko_en_kengdic"),
        ("love", {"source_language": "en", "route_language": "ko"},
         r"hop translate:en>ko", "ko_en_kengdic"),
    ],
)
def test_a_ko_key_needs_an_edition_listing_the_ko_tables(
    edition: str, text: str, kwargs: dict[str, Any], owner: str, table: str
) -> None:
    result = encode(text, **kwargs)
    sha = hashlib.sha256((TABLES / "editions" / f"{edition}.md").read_bytes()).hexdigest()
    key = dict(result.key, tables_sha256=sha)
    with pytest.raises(KeyValidationError, match=rf"{owner} reads table {table}\.tsv"):
        decode(result.ciphertext, key)


def test_encode_refuses_a_ko_key_its_edition_does_not_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a root whose VERSIONS.md is the v1.2 edition (no ko tables listed),
    encode onto ko or through a ko hop fails naming the segment, the
    surface or hop and the table, and writes no key; zh still works."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    shutil.copyfile(root / "editions" / "v1.2.md", root / "VERSIONS.md")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(EncodeError, match=r"^segment 0: surface \(ko, ko_dubeolsik\) reads "
                       r"table ko_dubeolsik\.tsv, which edition VERSIONS\.md does not list"):
        encode("안녕", source_language="ko")
    with pytest.raises(EncodeError, match=r"^segment 0: hop translate:ko>en reads table "
                       r"ko_en_kengdic\.tsv"):
        encode("사랑", source_language="ko", route_language="en")
    with pytest.raises(EncodeError, match=r"^segment 0: hop translate:en>ko"):
        encode("love", source_language="en", route_language="ko")
    zh = encode("你好", source_language="zh")
    assert decode(zh.ciphertext, zh.key) == "你好"
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "ko", "--out", str(key_file), "안녕"]) == 1
    assert not key_file.exists()


def test_an_older_table_set_without_the_ko_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A v1.2 table set (no ko tables, VERSIONS.md = editions/v1.2.md):
    `keypath layouts` still prints every map, the Dubeolsik picture as one
    line naming its table; lookup on ko_dubeolsik names the missing table
    (exit 1, never a raw Errno); encode refuses before reading anything."""
    full = {e["layout"]: e for e in describe_layouts()}
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw", "ko_*.tsv"))
    shutil.copyfile(root / "editions" / "v1.2.md", root / "VERSIONS.md")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    older = {e["layout"]: e for e in describe_layouts()}
    assert list(older) == list(full)
    for layout in full:
        if layout != "ko_dubeolsik":
            assert older[layout] == full[layout], layout
    [line] = older["ko_dubeolsik"]["map"]
    assert line.startswith("(keyboard map unavailable: table ko_dubeolsik.tsv cannot be read")
    assert main(["layouts"]) == 0
    capsys.readouterr()
    assert main(["lookup", "--layout", "ko_dubeolsik", "rnr"]) == 1
    assert capsys.readouterr().err.startswith("error: table ko_dubeolsik.tsv cannot be read")
    with pytest.raises(EncodeError, match=r"ko_dubeolsik\.tsv, which edition VERSIONS\.md"):
        encode("안녕", source_language="ko")


def test_the_current_edition_lists_the_ko_tables() -> None:
    from keypath.editions import edition_tables
    from keypath.tables import tables_sha256

    assert set(KO_TABLES) <= edition_tables(tables_sha256())


# ============================================================= CLI + demo

def test_cli_encode_and_decode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "ko", "--out", str(key_file), "안녕하세요"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "dkssudgktpdy"
    assert main(["decode", "--key", str(key_file), "dkssudgktpdy"]) == 0
    assert capsys.readouterr().out.strip() == "안녕하세요"
    assert main(["encode", "--source-lang", "en", "--route", "ko", "--out", str(key_file),
                 "love"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "tkfkd"
    assert main(["decode", "--key", str(key_file), "tkfkd"]) == 0
    assert capsys.readouterr().out.strip() == "love"


_NODE_DECODE = r"""
const fs = require("fs");
const html = fs.readFileSync(process.argv[1], "utf-8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const m = { exports: {} };
new Function("module", "window", script)(m, undefined);
try { console.log(JSON.stringify({ ok: m.exports.decodeKeypath(process.argv[2], JSON.parse(process.argv[3])) })); }
catch (e) { console.log(JSON.stringify({ error: e.message })); }
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
@pytest.mark.parametrize(
    ("text", "kwargs", "decodes"),
    [
        # the Dubeolsik key map is embedded whole (challenge-03 types on it)
        ("안녕", {"source_language": "ko"}, True),
        # no shipped challenge walks ko>en, so its lists are not embedded
        ("친구", {"source_language": "ko", "route_language": "zh"}, False),
    ],
)
def test_demo_never_misreads_ko_keys(text: str, kwargs: dict[str, Any], decodes: bool) -> None:
    """M11 (docs/07 §10): the demo's JS decoder reads (ko, ko_dubeolsik)
    with only the tables the shipped challenges need.  A ko key decodes
    exactly as here, or is refused naming what the demo lacks; it is never
    misread."""
    result = encode(text, **kwargs)
    proc = subprocess.run(
        ["node", "-e", _NODE_DECODE, str(ROOT / "demo" / "index.html"), result.ciphertext,
         json.dumps(result.key, ensure_ascii=False)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    if decodes:
        assert got == {"ok": decode(result.ciphertext, result.key)}
    else:
        assert "not embedded in this demo" in got["error"], got
