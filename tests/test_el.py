"""M17 (docs/10 §3.2, §7, §10 M17): the el language, the (el, el_greek)
surface and the en<->el hops, end to end.

- The §7.1 goldens and §7.3 lists (tests/golden/vectors_el_greek.json,
  append-only).
- el text (§3.2): NFC, lowercase, NFC again (el only), space collapse, so
  `ΚΑΪ́ΚΙ` is the one word `καΐκι` and `ΟΔΟΣ` is `οδος` (final ς);
  normalization is idempotent over the el and vi fixtures; words are
  maximal runs of the 36 letters, everything else is a tier-3 literal; el
  is SPACED and lowercased.
- The surface: registered as ordinal 15 after language `el` (ordinal 7),
  route tail `keystroke:el_greek`, bijective (no index), keyed only (a
  hand-set inline key fails validate_key, §2.1); lookup prints the word,
  size 1 (§8.2).
- The hops en>el (the el>en edge reversed) and el>en read
  el_en_freedict.tsv; pivots go through en (es→en→el, zh→en→el,
  ru→en→el); vi reaches only vi.  en `cat` is `g;ata`, en>el index 1 of 2.
- A message with Greek `;` next to Dàqiān `;` round-trips, through
  `keypath decode --ciphertext-file` too; free mode raises; the edition
  must list the el tables (§1.5(b)).
"""
from __future__ import annotations

import copy
import hashlib
import json
import shlex
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

import pytest

import test_walk_roundtrip_el
import test_walk_roundtrip_vi
from keypath import keycodec, registry
from keypath.analyze import analyze
from keypath.cli import main
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keyspec import dumps_key, loads_key, validate_key
from keypath.layouts import el_greek
from keypath.lookup import describe_layouts, lookup, type_text
from keypath.normalize import LOWERCASE_LANGUAGES, normalize
from keypath.surfaces import el
from keypath.surfaces.base import SPACED
from keypath.tables import el_en
from keypath.tables import el_greek as el_greek_table
from keypath.trace import render, trace
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_el_greek.json").read_text(encoding="utf-8"))
EL_TAIL = ["keystroke:el_greek"]
EL_TABLES = ("el_greek.tsv", "el_en_freedict.tsv")
EL_ALPHABET = frozenset("abcdefghijklmnoprstuvwxyz;:W")

# docs/10 §3.2's normalization fixtures (input, normalized).  Every code
# point around a Σ is assigned in Unicode 14.0 (the Final_Sigma contract).
NORMALIZATION = [
    ("ΚΑ\u03aa\u0301ΚΙ", "κα\u0390κι"),
    ("\u03aa\u0301", "\u0390"),           # ΐ
    ("\u03ab\u0301", "\u03b0"),           # ΰ
    ("ΟΔΟΣ", "οδο\u03c2"),                # final ς U+03C2
    ("ΣΟΦΟΣ", "σοφο\u03c2"),         # initial σ, final ς
    ("Α.Σ.", "α.\u03c2."),
    ("ΑΣ1", "α\u03c21"),
    ("ΟΔΟΣ ΣΟΦΟΣ", "οδο\u03c2 σοφο\u03c2"),
    ("ΣΑΣ", "σα\u03c2"),
    ("Σ", "σ"),                      # no cased letter before it: not final
    ("ΑΣΑ", "ασα"),
    ("Καλημέρα   Κόσμε", "καλημέρα κόσμε"),
    ("Ε\u0301ΝΑ", "ένα"),       # a decomposed capital with tonos
    ("\u1f08θ\u1fc6ναι", "\u1f00θ\u1fc6ναι"),   # polytonic stays polytonic
]


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _literals(key: dict[str, Any]) -> list[str]:
    return [w["literal"]["text"] for s in key["segments"] for w in s["words"] if "literal" in w]


def _round_trip(text: str, **kwargs: Any) -> Any:
    result = encode(text, **kwargs)
    source = kwargs.get("source_language", "zh")
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, source)
    return result


# ================================================================ goldens

@pytest.mark.parametrize("vec", GOLDEN["vectors"], ids=[v["plaintext"] for v in GOLDEN["vectors"]])
def test_s7_1_golden_encode_and_decode(vec: dict[str, Any]) -> None:
    result = encode(vec["plaintext"], source_language="el")
    assert result.ciphertext == vec["ciphertext"]
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"]
    [segment] = result.key["segments"]
    assert (segment["language"], segment["layout"], segment["route"]) == ("el", "el_greek", EL_TAIL)
    assert segment["words"] == [{"units": [{"len": n} for n in vec["unit_lens"]]}]
    assert decode(vec["ciphertext"], result.key) == vec["normalized"]
    assert normalize(vec["plaintext"], "el") == vec["normalized"]
    assert el_greek.keys_for_word(vec["normalized"]) == vec["ciphertext"]
    assert result.leakage == 0.0


def test_golden_file_covers_the_s7_1_and_s7_3_lists() -> None:
    assert {v["plaintext"]: v["ciphertext"] for v in GOLDEN["vectors"]} == {
        "καλημέρα": "kalhm;era", "ευχαριστώ": "eyxarist;v", "θάλασσα": "u;alassa",
        "ωραίος": "vra;iow", "καΐκι": "kaWiki", "ψυχή": "cyx;h", "σκύλος": "sk;ylow",
        "προϊόν": "pro:i;on", "ΟΔΟΣ": "odow",
    }
    assert GOLDEN["vectors"][-1]["normalized"] == "οδος"
    assert GOLDEN["lists"] == {
        "el>en": {"θάλασσα": ["sea"], "φίλος": ["friend", "mate", "buddy"],
                  "γάτα": ["queen", "cat"]},
        "en>el": {"cat": ["γάτα", "γάτος", "γατί"]},
    }
    assert [(h["plaintext"], h["ciphertext"], h["index"], h["count"]) for h in GOLDEN["hops"]] == [
        ("cat", "g;ata", 1, 2), ("sea", "u;alassa", 0, 1), ("friend", "f;ilow", 0, 3)]


def test_s7_3_lists() -> None:
    """θάλασσα → [sea]; φίλος → [friend, mate, buddy]; γάτα → [queen, cat]
    (the rank-0 quirk); en→el cat → [γάτα, γάτος, γατί]."""
    table = el_en()
    for word, translations in GOLDEN["lists"]["el>en"].items():
        assert list(table.translations_by_el[word]) == translations
        assert list(registry.HOPS[("el", "en")].edge.forward(word)) == translations
        assert list(registry.HOPS[("en", "el")].edge.backward(word)) == translations
    for word, candidates in GOLDEN["lists"]["en>el"].items():
        assert list(table.candidates_by_en[word]) == candidates
        assert list(registry.HOPS[("en", "el")].edge.forward(word)) == candidates
        assert list(registry.HOPS[("el", "en")].edge.backward(word)) == candidates


@pytest.mark.parametrize("vec", GOLDEN["hops"], ids=[h["plaintext"] for h in GOLDEN["hops"]])
def test_s7_3_en_words_on_el_greek(vec: dict[str, Any]) -> None:
    """en `cat` on (el, el_greek) is `g;ata` with en>el record index 1 of 2;
    `sea` is `u;alassa`, 0 of 1; `friend` is `f;ilow`, 0 of 3."""
    result = encode(vec["plaintext"], source_language="en", route_language="el")
    assert result.ciphertext == vec["ciphertext"]
    [segment] = result.key["segments"]
    assert segment["route"] == vec["route"]
    assert segment["words"] == [{"units": [{"len": len(vec["ciphertext"])}],
                                 "translation": {"tier": 1, "index": vec["index"]}}]
    back = registry.HOPS[("en", "el")].edge.backward(vec["word"])
    assert len(back) == vec["count"] and back[vec["index"]] == vec["plaintext"]
    assert el_greek.word_for_keys(vec["ciphertext"]) == vec["word"]
    assert decode(result.ciphertext, result.key) == vec["plaintext"]
    obj = trace(result.ciphertext, result.key)
    [word] = obj["segments"][0]["words"]
    assert word["chain"] == [{"lang": "el", "word": vec["word"], "index": vec["index"],
                              "count": vec["count"]}]


def test_the_cat_trace_line() -> None:
    result = encode("cat", source_language="en", route_language="el")
    text = render(trace(result.ciphertext, result.key))
    assert "    en>el: γάτα → #1 of 2 → cat (1.00 bits)" in text
    assert "    g;ata → γάτα → identity → γάτα (0.00 bits)" in text
    assert text.splitlines()[-1] == "key bits 1.00 = index 1.00 + residual 0"


# ================================================== registry (§1.3, §3.1)

def test_el_is_registered() -> None:
    lang = registry.language("el")
    assert lang is not None and lang.default_layout == "el_greek"
    assert lang.spaced and lang.lowercase
    assert registry.layouts_for("el") == ("el_greek",)
    assert list(registry.LANGUAGES).index("el") == 7
    assert registry.surface_ordinal("el", "el_greek") == 15
    assert list(registry.LANGUAGES)[-1] == "el" and list(registry.SURFACES)[-1] == ("el", "el_greek")
    surface = registry.surface("el", "el_greek")
    assert surface is not None
    assert surface.route_tail == tuple(EL_TAIL)
    assert surface.alphabet == EL_ALPHABET and len(EL_ALPHABET) == 28
    assert surface.tables == ("el_greek.tsv",)
    assert not surface.homophone_layer and surface.selector_modes == ("keyed",)
    assert surface.gloss is None and surface.romanize is None
    assert list(surface.units()) == [
        (keys, None, letter) for letter, keys in el_greek_table().keys_by_letter.items()]
    assert len(list(surface.units())) == 36
    assert list(registry.HOPS)[-2:] == [("en", "el"), ("el", "en")]
    for pair in (("en", "el"), ("el", "en")):
        hop = registry.hop(*pair)
        assert hop is not None and hop.tables == ("el_en_freedict.tsv",)
        assert hop.name == hop.edge.name == f"translate:{pair[0]}>{pair[1]}"
    assert registry.layout_info("el_greek") is el_greek.INFO
    assert list(registry.LAYOUTS)[-1] == "el_greek"
    assert [s.name for s in registry.surfaces_with_layout("el_greek")] == ["(el, el_greek)"]


def test_the_kp1_ordinals_golden_ends_with_el() -> None:
    lines = (ROOT / "tests" / "golden" / "kp1-ordinals.jsonl").read_text(
        encoding="utf-8").splitlines()
    assert lines[-2:] == [
        '{"list": "languages", "ordinal": 7, "id": "el"}',
        '{"list": "surfaces", "ordinal": 15, "id": ["el", "el_greek"]}',
    ]


def test_an_el_key_packs_and_unpacks() -> None:
    for result in (encode("Καλημέρα θάλασσα", source_language="el"),
                   encode("cat", source_language="en", route_language="el"),
                   encode("θάλασσα φίλος", source_language="el", route_language="en")):
        string = keycodec.pack(result.key)
        assert keycodec.unpack(string) == result.key
        assert decode(result.ciphertext, keycodec.unpack(string)) == decode(
            result.ciphertext, result.key)


# ========================================================= §2.1 selector

def test_a_hand_set_inline_key_fails_validate_key() -> None:
    result = encode("καλημέρα", source_language="el")
    key = copy.deepcopy(result.key)
    key["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="inline"):
        validate_key(key)
    with pytest.raises(KeyValidationError):
        decode(result.ciphertext, key)
    with pytest.raises(KeyValidationError):
        keycodec.pack(key)
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("καλημέρα", source_language="el", selector_mode="inline")


# ================================================ normalization (§3.2)

@pytest.mark.parametrize(("text", "normalized"), NORMALIZATION)
def test_normalization(text: str, normalized: str) -> None:
    assert normalize(text, "el") == normalized
    assert unicodedata.is_normalized("NFC", normalized)


def test_kaiki_is_one_word_with_no_tier3_acute() -> None:
    """§10 M17: `ΚΑΪ́ΚΙ` normalizes to `καΐκι` — one word, no tier-3 U+0301."""
    text = "ΚΑ\u03aa\u0301ΚΙ"
    assert [hex(ord(c)) for c in text] == ["0x39a", "0x391", "0x3aa", "0x301", "0x39a", "0x399"]
    assert normalize(text, "el") == "καΐκι"
    assert el.tokenize(normalize(text, "el")) == [("word", "καΐκι")]
    result = _round_trip(text, source_language="el")
    assert result.ciphertext == "kaWiki" and _literals(result.key) == []
    assert result.key["segments"][0]["words"] == [{"units": [{"len": 6}]}]


def test_only_el_recomposes_after_lowercasing() -> None:
    """The second NFC is el's alone (§3.2): lowercasing capital Ϊ + U+0301
    leaves ϊ + U+0301, which only el composes to ΐ."""
    assert normalize("\u03aa\u0301", "el") == "\u0390"
    assert normalize("\u03aa\u0301", "vi") == "ϊ\u0301"
    assert normalize("\u03aa\u0301", "ru") == "ϊ\u0301"
    assert normalize("\u03aa\u0301", "zh") == "\u03aa\u0301"


def test_final_sigma_fixtures_use_only_unicode_14_code_points() -> None:
    """§3.2: Final_Sigma results are part of the contract only when every
    code point around a Σ is assigned in Unicode 14.0; every fixture with a
    Σ is ASCII or assigned Greek and Coptic (U+0370-U+03FF), whose
    assignments predate 14.0."""
    for text, _normalized in NORMALIZATION:
        if "Σ" not in text:
            continue
        for ch in text:
            assert ord(ch) < 0x80 or (
                0x0370 <= ord(ch) <= 0x03FF and unicodedata.category(ch) != "Cn"), (text, ch)


def test_the_final_sigma_drift_example() -> None:
    """§3.2's example of Final_Sigma drifting between Unicode versions.
    U+1E030 is unassigned in Unicode 14.0 (neither cased nor
    case-ignorable), so 3.11 ends the Σ there; 15.0 made it a cased,
    case-ignorable Lm, which 3.12 and JS `toLowerCase` skip to read the
    cased Α.  The site's normalize.js decides Σ over 14.0's properties and
    gives ς, as 3.11 does (site tests/unicode.test.js), and the sentence no
    longer groups the site with σ."""
    text = "ΑΣ\U0001e030Α"
    final = "ας\U0001e030α" if unicodedata.category("\U0001e030") == "Cn" else "ασ\U0001e030α"
    assert text.lower() == final and normalize(text, "el") == final
    spec = " ".join((ROOT / "docs" / "10-v3-spec.md").read_text(encoding="utf-8").split())
    assert ("`ΑΣ` + U+1E030 + `Α` lowercases to ς with 3.11's `str.lower` and to σ with "
            "3.12's and with JS `toLowerCase`; the site's `normalize.js` decides each "
            "capital Σ over Unicode 14.0's Cased and Case_Ignorable properties, which it "
            "carries, so it gives ς there, as 3.11 does)") in spec
    assert "σ on the others" not in spec


def _el_fixtures() -> list[str]:
    return ([text for text, _n in NORMALIZATION] + list(test_walk_roundtrip_el.CORPUS)
            + [v["plaintext"] for v in GOLDEN["vectors"]])


def test_normalization_is_idempotent_over_the_el_and_vi_fixtures() -> None:
    """§3.2: normalize(normalize(x)) == normalize(x) over the el and vi
    fixtures (vi's round-trip corpus)."""
    for text in _el_fixtures():
        once = normalize(text, "el")
        assert normalize(once, "el") == once, text
    for text in test_walk_roundtrip_vi.CORPUS:
        once = normalize(text, "vi")
        assert normalize(once, "vi") == once, text
    assert len(_el_fixtures()) >= 30 and len(test_walk_roundtrip_vi.CORPUS) >= 10


def test_el_is_spaced_and_lowercased() -> None:
    assert "el" in SPACED and "el" in LOWERCASE_LANGUAGES
    assert el.LANGUAGE.spaced and el.LANGUAGE.lowercase


# ======================================================= words (§3.2)

def test_word_class_is_exactly_the_36_letters() -> None:
    """Over every code point: a one-character word iff one of the 36."""
    words = set()
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        if el.is_word(chr(cp)):
            words.add(chr(cp))
    assert words == set(el.LETTERS) == set(el_greek.LETTERS)
    assert len(words) == 36


def test_tokenizer_words_are_greek_letter_runs() -> None:
    assert el.tokenize("καλημέρα, κόσμε!") == [
        ("word", "καλημέρα"), ("sep", ", "), ("word", "κόσμε"), ("sep", "!")]
    assert el.tokenize("ἀθῆναι") == [("sep", "ἀ"), ("word", "θ"), ("sep", "ῆ"), ("word", "ναι")]
    assert el.tokenize("α1β") == [("word", "α"), ("sep", "1"), ("word", "β")]


def test_one_unit_per_word_and_the_spaced_joiner() -> None:
    result = _round_trip("Καλημέρα κόσμε, ΟΔΟΣ!", source_language="el")
    assert result.ciphertext == "kalhm;erak;osmeodow"
    assert result.key["segments"][0]["words"] == [
        {"units": [{"len": 9}]}, {"units": [{"len": 6}]},
        {"literal": {"tier": 3, "text": ", "}}, {"units": [{"len": 4}]},
        {"literal": {"tier": 3, "text": "!"}},
    ]


@pytest.mark.parametrize("text", ["\u1f00θ\u1fc6ναι", "ϐϑϕ", "Hello", "2024", "\u037e", "\u0387"])
def test_non_greek_letters_ride_as_literals(text: str) -> None:
    result = _round_trip(text, source_language="el")
    assert set(result.ciphertext) <= EL_ALPHABET


# ======================================================= decode rules

def test_units_carry_no_homophone_index_and_decode_rejects_one() -> None:
    result = encode("καλημέρα", source_language="el")
    key = copy.deepcopy(result.key)
    key["segments"][0]["words"][0]["units"][0]["homophone_index"] = 0
    with pytest.raises((DecodeError, KeyValidationError)):
        decode(result.ciphertext, key)


@pytest.mark.parametrize("bad", ["kal;b", "kal;", "q", "Kalhm", ":a", "W", "su3", "odow1"])
def test_a_malformed_unit_is_a_decode_error(bad: str) -> None:
    key = copy.deepcopy(encode("καλημέρα", source_language="el").key)
    key["segments"][0]["words"][0]["units"][0]["len"] = len(bad)
    with pytest.raises(DecodeError, match="malformed unit"):
        decode(bad, key)


def test_every_dead_key_and_non_combining_key_is_a_malformed_unit() -> None:
    surface = registry.SURFACES[("el", "el_greek")]
    for dead, vowels in el_greek.dead_keys().items():
        for key in sorted(EL_ALPHABET - set(vowels)):
            with pytest.raises(DecodeError, match="must be followed by a vowel key"):
                surface.decode_unit(dead + key, {"len": 2}, "keyed")


# ================================================ lookup, analyze, type

def test_lookup_prints_the_word_size_1(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.2: vi and el: the word, size 1."""
    assert main(["lookup", "--layout", "el_greek", "kalhm;era"]) == 0
    out = capsys.readouterr().out
    assert out == ("kalhm;era · (el, el_greek) · well-formed: yes\n"
                   "  reading: καλημέρα\n"
                   "  candidates: 1 (identity: the unit is its reading; a key carries no "
                   "homophone_index)\n"
                   "  0:καλημέρα\n")
    report = lookup(["kaWiki", "kal;b", "odow"], "el_greek")
    entries = [c["surfaces"][0] for c in report["chunks"]]
    assert [e["well_formed"] for e in entries] == [True, False, True]
    assert entries[0]["reading"] == "καΐκι" and entries[0]["size"] == 1
    assert "dead key ';'" in entries[1]["error"]
    assert main(["lookup", "--layout", "el_greek", "kal;b"]) == 1


def test_analyze_reports_1_candidate_per_unit() -> None:
    result = encode("Καλημέρα θάλασσα ψυχή", source_language="el")
    [segment] = analyze(result.key, result.ciphertext)["segments"]
    assert (segment["language"], segment["layout"]) == ("el", "el_greek")
    assert segment["unit_candidate_counts"] == [1, 1, 1] and segment["unit_errors"] == []


def test_type_on_el_greek(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["type", "--layout", "el_greek", "Καλημέρα κόσμε, ΟΔΟΣ!"]) == 0
    assert capsys.readouterr().out == (
        "(el, el_greek)\nκαλημέρα kalhm;era -\nκόσμε k;osme -\n(literal: \", \")\n"
        "οδος odow -\n(literal: \"!\")\n")
    assert type_text("ΚΑ\u03aa\u0301ΚΙ", "el_greek")["surfaces"][0]["text"] == "κα\u0390κι"


def test_layouts_el_greek(capsys: pytest.CaptureFixture[str]) -> None:
    [entry] = describe_layouts("el_greek")
    assert entry["surfaces"] == ["(el, el_greek)"]
    assert entry["alphabet"] == "a-p r-z W : ;"
    assert entry["map"] == el_greek.keyboard_map()
    assert main(["layouts", "el_greek"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("el_greek: Greek, Windows layout")
    assert "a α" in out and "; ΄" in out and "W ΅ (Shift w)" in out and ": ¨ (Shift ;)" in out


# ================================================ routes (§7.3, §9.5)

ROUTES: list[tuple[str, str, str]] = [
    ("el", "el", "Καλημέρα, η θάλασσα είναι ωραία."),     # native el, >= 2 words
    ("el", "en", "θάλασσα φίλος γάτα"),                   # el→en
    ("en", "el", "the cat and the sea"),                   # en→el
    ("es", "el", "el gato y el mar"),                      # es→en→el
    ("ru", "el", "кошка и море"),                          # ru→en→el
    ("zh", "el", "海"),                                    # zh→en→el
]


@pytest.mark.parametrize(("source", "route", "text"), ROUTES,
                         ids=[f"{s}-{r}" for s, r, _t in ROUTES])
def test_routes_round_trip(source: str, route: str, text: str) -> None:
    result = _round_trip(text, source_language=source, route_language=route)
    [segment] = result.key["segments"]
    hops = [step for step in segment["route"] if step.startswith("translate:")]
    expected = {("el", "el"): [], ("el", "en"): ["translate:el>en"],
                ("en", "el"): ["translate:en>el"]}.get(
        (source, route), [f"translate:{source}>en", "translate:en>el"])
    assert hops == expected
    translated = [w for w in segment["words"] if "translation" in w or "translations" in w]
    assert translated or not hops, "no word crossed the hop"


def test_the_el_to_en_list_is_the_en_candidates_backward() -> None:
    """el>en: an el word takes its first translation whose backward list
    names it; the record indexes the English word's el candidates."""
    result = _round_trip("θάλασσα φίλος γάτα", source_language="el", route_language="en")
    assert result.ciphertext == "seafriendqueen"
    records = [w["translation"]["index"] for w in result.key["segments"][0]["words"]]
    table = el_en()
    for word, en_word, index in zip(["θάλασσα", "φίλος", "γάτα"], ["sea", "friend", "queen"],
                                    records, strict=True):
        assert table.candidates_by_en[en_word][index] == word


def test_pivot_records_point_into_each_hops_list() -> None:
    result = _round_trip("кошка", source_language="ru", route_language="el")
    [word] = result.key["segments"][0]["words"]
    assert result.ciphertext == "g;ata"
    assert word["translations"] == [{"tier": 1, "index": 1}, {"tier": 1, "index": 1}]


def test_vi_reaches_only_vi_and_nothing_reaches_it() -> None:
    with pytest.raises(EncodeError, match="no translation route vi->el"):
        encode("tôi", source_language="vi", route_language="el")
    with pytest.raises(EncodeError, match="no translation route el->vi"):
        encode("γάτα", source_language="el", route_language="vi")


def test_el_reaches_every_language_but_vi_through_en() -> None:
    for target in registry.LANGUAGES:
        if target in ("vi",):
            continue
        result = _round_trip("θάλασσα", source_language="el", route_language=target)
        route = result.key["segments"][0]["route"]
        hops = [s for s in route if s.startswith("translate:")]
        assert hops == ([] if target == "el" else ["translate:el>en"] if target == "en"
                        else ["translate:el>en", f"translate:en>{target}"]), target


def test_free_mode_raises() -> None:
    for kwargs in ({"source_language": "en", "route_language": "el"},
                   {"source_language": "el"},
                   {"source_language": "el", "route_language": "zh"},
                   {"source_language": "el", "route_language": "en"}):
        with pytest.raises(EncodeError, match="free translation"):
            encode("cat", translation_mode="free", **kwargs)


# ============================== Greek `;` next to Dàqiān `;` (§10 M17)

def _semicolon_message() -> Any:
    """en `light` onto Dàqiān (光 = `ej;`, ㄤ is `;`), then en `sun` onto
    Greek (ήλιος = `;hliow`, `;` the tonos): the ciphertext has `;;`."""
    return encode("light sun", source_language="en",
                  segments=[{"length": 6, "route": "zh"}, {"length": 3, "route": "el"}])


def test_greek_semicolon_next_to_daqian_semicolon_round_trips() -> None:
    result = _semicolon_message()
    assert result.ciphertext == "ej;;hliow"
    zh_seg, el_seg = result.key["segments"]
    assert (zh_seg["layout"], el_seg["layout"]) == ("zh_daqian", "el_greek")
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == "light sun"
    assert trace(result.ciphertext, result.key)["text"] == "light sun"
    # an el source: φως → light → 光 on Dàqiān, then native όταν (tonos first)
    mixed = encode("φως όταν", source_language="el",
                   segments=[{"length": 4, "route": "zh"}, {"length": 4, "route": "el"}])
    assert mixed.ciphertext == "ej;;otan"
    assert [s["route"][0] for s in mixed.key["segments"]] == ["translate:el>en", "keystroke:el_greek"]
    assert decode(mixed.ciphertext, loads_key(dumps_key(mixed.key))) == "φως όταν"
    native = encode("θάλασσα όμορφη", source_language="el")
    assert native.ciphertext == "u;alassa;omorfh"
    assert decode(native.ciphertext, native.key) == "θάλασσα όμορφη"


def test_the_semicolon_message_through_decode_ciphertext_file(tmp_path: Path) -> None:
    """§3.3: `;` is in the shell set, so the ciphertext goes through
    --ciphertext-file with a quoted heredoc."""
    result = _semicolon_message()
    key_file = tmp_path / "key.json"
    key_file.write_text(dumps_key(result.key), encoding="utf-8")
    script = (
        f"{shlex.quote(sys.executable)} -m keypath decode "
        f"--key {shlex.quote(str(key_file))} --ciphertext-file - <<'EOF'\n"
        f"{result.ciphertext}\nEOF\n"
    )
    proc = subprocess.run(["bash", "-c", script], capture_output=True, cwd=ROOT, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.decode("utf-8") == "light sun\n"
    text_file = tmp_path / "ct.txt"
    text_file.write_text(result.ciphertext + "\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, "-m", "keypath", "decode", "--key", str(key_file),
                           "--ciphertext-file", str(text_file)],
                          capture_output=True, cwd=ROOT, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.decode("utf-8") == "light sun\n"


# ============================================ editions (07 §1.5(b))

@pytest.mark.parametrize(
    ("text", "kwargs", "owner", "table"),
    [
        ("καλημέρα", {"source_language": "el"}, r"surface \(el, el_greek\)", "el_greek"),
        ("θάλασσα", {"source_language": "el", "route_language": "en"},
         r"hop translate:el>en", "el_en_freedict"),
        ("cat", {"source_language": "en", "route_language": "el"},
         r"hop translate:en>el", "el_en_freedict"),
    ],
)
def test_an_el_key_needs_an_edition_listing_the_el_tables(
    text: str, kwargs: dict[str, Any], owner: str, table: str
) -> None:
    result = encode(text, **kwargs)
    sha = hashlib.sha256((TABLES / "editions" / "v2.4.md").read_bytes()).hexdigest()
    key = dict(result.key, tables_sha256=sha)
    with pytest.raises(KeyValidationError, match=rf"{owner} reads table {table}\.tsv"):
        decode(result.ciphertext, key)


def test_the_current_edition_lists_the_el_tables() -> None:
    from keypath.editions import edition_tables
    from keypath.tables import tables_sha256

    assert set(EL_TABLES) <= edition_tables(tables_sha256())


# ======================================================= CLI

def test_cli_encode_and_decode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "el", "--out", str(key_file), "Καλημέρα κόσμε"]) == 0
    assert capsys.readouterr().out.splitlines() == ["kalhm;erak;osme", "leakage: 0.000"]
    assert main(["decode", "--key", str(key_file), "kalhm;erak;osme"]) == 0
    assert capsys.readouterr().out == "καλημέρα κόσμε\n"
    assert main(["encode", "--source-lang", "en", "--route", "el", "--out", str(key_file),
                 "cat"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "g;ata"
    assert main(["decode", "--key", str(key_file), "g;ata"]) == 0
    assert capsys.readouterr().out == "cat\n"


# ================================================ §7.3: ru_en unchanged

def test_the_ru_en_fingerprints_still_reproduce() -> None:
    """§7.3: el_en is loaded by its own loader (no helper shared with
    ru_en), and the ru_en fingerprints of derived-order-v3.jsonl still
    reproduce."""
    import test_frozen_v3 as frozen
    from keypath import tables

    entries = {e["map"]: e for e in frozen.ENTRIES}
    for name in ("ru_en.translations_by_ru", "ru_en.zipf_by_ru", "ru_en.candidates_by_en"):
        assert frozen.fingerprint(name) == {"sha256": entries[name]["sha256"],
                                            "size": entries[name]["size"]}, name
    assert tables.el_en() is not tables.ru_en()
    assert tables._load_el_en is not tables._load_ru_en
