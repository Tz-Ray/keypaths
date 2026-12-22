"""M10 (docs/07 §3, §4, §7, §10): the ru language, the (ru, ru_jcuken)
surface and the ru<->en hops, end to end.

- The §7 goldens (tests/golden/vectors_ru.json, append-only).
- ru text: NFC then lowercase (Ё and Е+U+0308 both become ё); words are
  maximal runs of [а-яё]; everything else is a tier-3 literal.  One unit
  per word; no homophone_index; ru is SPACED.
- The layout-local alphabet a-z + [ ] ; ' , . ` exactly; 1.0 keys cannot
  use ru.
- analyze/lookup report 1 candidate for `ghbdtn` on (ru, ru_jcuken).
- ru<->en hops over FreeDict rus-eng: en->ru, ru->en, es->en->ru,
  ru->en->zh (Dàqiān, Pinyin, hanja), ru->en->ja, ru->en->ko, zh->en->ru.
- The M11 ladder facts (docs/design/m11-ladder.md, challenges 04 and 05).
- Free mode on ru raises; the edition must list the ru tables (§1.5(b)).
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from keypath import registry
from keypath.analyze import analyze
from keypath.cli import main
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keyspec import validate_key
from keypath.layouts import ko_dubeolsik, ru_jcuken
from keypath.lookup import describe_layouts, lookup, render
from keypath.normalize import normalize
from keypath.surfaces import ru
from keypath.tables import cedict, es_en, jmdict, kengdic, ru_en
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_ru.json").read_text(encoding="utf-8")
)["vectors"]
RU_TAIL = ["keystroke:ru_jcuken"]
RU_TABLES = ("ru_jcuken.tsv", "ru_en_freedict.tsv")
RU_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz[];',.`")
EN_WORD = re.compile("[a-z]+")


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _literals(key: dict[str, Any]) -> list[str]:
    return [w["literal"]["text"] for s in key["segments"] for w in s["words"] if "literal" in w]


def _round_trip(text: str, **kwargs: Any) -> Any:
    result = encode(text, **kwargs)
    source = kwargs.get("source_language", "zh")
    assert decode(result.ciphertext, result.key) == normalize(text, source)
    return result


def _jc(word: str) -> str:
    return ru_jcuken.keys_for_word(word)


# ================================================================ goldens

@pytest.mark.parametrize("vec", GOLDEN, ids=[v["plaintext"] for v in GOLDEN])
def test_golden_encode_and_decode(vec: dict[str, Any]) -> None:
    result = encode(vec["plaintext"], source_language=vec["source_language"])
    assert result.ciphertext == vec["ciphertext"] == "".join(vec["units"])
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"] == [
        len(u) for u in vec["units"]]
    [segment] = result.key["segments"]
    assert (segment["language"], segment["layout"], segment["route"]) == (
        "ru", vec["layout"], RU_TAIL)
    assert segment["words"] == [{"units": [{"len": n} for n in vec["unit_lens"]]}]
    assert decode(vec["ciphertext"], result.key) == vec["plaintext"]
    named = encode(vec["plaintext"], source_language="ru", layout="ru_jcuken")
    assert (named.ciphertext, named.key) == (result.ciphertext, result.key)
    assert _jc(vec["plaintext"]) == vec["ciphertext"]
    assert result.leakage == 0.0


def test_golden_file_covers_the_s7_list() -> None:
    assert {v["plaintext"]: v["ciphertext"] for v in GOLDEN} == {
        "привет": "ghbdtn",
        "хорошо": "[jhjij",
        "ёжик": "`;br",
    }


# ================================================== registry (07 §2-§4)

def test_ru_is_registered() -> None:
    lang = registry.language("ru")
    assert lang is not None and lang.default_layout == "ru_jcuken"
    assert lang.spaced and lang.lowercase
    assert registry.layouts_for("ru") == ("ru_jcuken",)
    surface = registry.surface("ru", "ru_jcuken")
    assert surface is not None
    assert surface.route_tail == tuple(RU_TAIL)
    assert surface.alphabet == RU_ALPHABET
    assert surface.tables == ("ru_jcuken.tsv",)
    assert not surface.homophone_layer and surface.selector_modes == ("keyed",)
    assert surface.gloss is None and surface.romanize is None
    for pair in (("en", "ru"), ("ru", "en")):
        hop = registry.hop(*pair)
        assert hop is not None and hop.tables == ("ru_en_freedict.tsv",)
        assert hop.name == hop.edge.name == f"translate:{pair[0]}>{pair[1]}"
    assert registry.layout_info("ru_jcuken") is ru_jcuken.INFO
    assert [s.name for s in registry.surfaces_with_layout("ru_jcuken")] == ["(ru, ru_jcuken)"]


def test_alphabet_is_exactly_the_tables_keys() -> None:
    surface = registry.surface("ru", "ru_jcuken")
    assert surface is not None
    keys = {ru_jcuken.keys_for_word(letter) for letter in ru_jcuken.LETTERS}
    assert surface.alphabet == keys == ru_jcuken.KEYS
    assert len(surface.alphabet) == 33


# =========================================== normalization, tokenization

def test_ru_is_nfc_then_lowercased() -> None:
    assert normalize("Привет  МИР", "ru") == "привет мир"
    assert normalize("ЁЖИК", "ru") == "ёжик"
    assert normalize("Е\u0308жик", "ru") == "ёжик"      # Е + combining diaeresis
    assert normalize("е\u0308жик", "ru") == "ёжик"
    assert normalize("\u0401", "ru") == normalize("\u0451", "ru") == "ё"
    assert normalize("Hello, World", "ru") == "hello, world"  # latin lowercases too
    assert normalize("ИЗ МОСКВЫ", "ru") == "из москвы"


def test_other_languages_are_unchanged() -> None:
    """Joining ru to the lowercased languages changes nothing else."""
    assert normalize("ПРИВЕТ Hello", "zh") == "ПРИВЕТ Hello"
    assert normalize("ПРИВЕТ Hello", "ja") == "ПРИВЕТ Hello"
    assert normalize("ПРИВЕТ Hello", "ko") == "ПРИВЕТ Hello"
    assert normalize("ПРИВЕТ Hello", "en") == "привет hello"
    assert normalize("ПРИВЕТ Hello", "es") == "привет hello"
    assert normalize("ПРИВЕТ Hello", "vi") == "привет hello"  # vi lowercases too (M15)
    assert normalize("ПРИВЕТ Hello", "el") == "привет hello"  # and el (M17)
    lowered = {c for c, lang in registry.LANGUAGES.items() if lang.lowercase}
    # docs/10 §3.2: vi is lowercased from M15 (registered with (vi, vi_telex)),
    # el from M17 (registered with (el, el_greek))
    assert lowered == {"en", "es", "ru", "vi", "el"} & set(registry.LANGUAGES)
    assert lowered >= {"en", "es", "ru"}


def test_uppercase_and_decomposed_input_encode_as_lowercase() -> None:
    for text in ("Ёжик", "ЁЖИК", "Е\u0308жик", "е\u0308жик"):
        result = encode(text, source_language="ru")
        assert result.ciphertext == "`;br" and _literals(result.key) == []
        assert decode(result.ciphertext, result.key) == "ёжик" == normalize(text, "ru")


def test_word_class_is_exactly_a_ya_and_yo() -> None:
    """Over every code point: a one-character word iff а-я (U+0430-U+044F)
    or ё (U+0451)."""
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        expected = 0x0430 <= cp <= 0x044F or cp == 0x0451
        assert (ru.tokenize(chr(cp)) == [("word", chr(cp))]) is expected, hex(cp)


def test_tokenizer_words_are_cyrillic_runs() -> None:
    assert ru.tokenize("привет, мир! ёж-ик 2026 ok їжак") == [
        ("word", "привет"), ("sep", ", "), ("word", "мир"), ("sep", "! "),
        ("word", "ёж"), ("sep", "-"), ("word", "ик"), ("sep", " 2026 ok ї"),
        ("word", "жак"),
    ]
    assert ru.tokenize("") == []


# ============================================================ native ru

def test_one_unit_per_word_and_the_spaced_joiner() -> None:
    """ru is SPACED (07 §3): the single space between two encoded words is
    elided by encode and re-inserted by decode."""
    result = _round_trip("привет мир", source_language="ru")
    assert result.ciphertext == "ghbdtnvbh"
    assert result.key["segments"][0]["words"] == [
        {"units": [{"len": 6}]}, {"units": [{"len": 3}]}]
    text = "съешь же ещё этих мягких французских булок да выпей чаю"
    pangram = _round_trip(text, source_language="ru")
    assert pangram.ciphertext == "".join(_jc(w) for w in text.split())
    assert _literals(pangram.key) == [] and len(pangram.key["segments"][0]["words"]) == 10
    assert set(pangram.ciphertext) == RU_ALPHABET  # the pangram uses every key


@pytest.mark.parametrize(
    ("text", "literals"),
    [
        ("привет  мир", []),                 # collapsed to one space: the joiner
        ("привет, мир", [", "]),
        (" привет мир ", [" ", " "]),        # a space next to no second word is literal
        ("привет\tмир", ["\t"]),
        ("привет\nмир", ["\n"]),
        ("привет 1 мир", [" 1 "]),
        ("привет-мир", ["-"]),
        ("привет world мир", [" world "]),
        ("привет ї мир", [" ї "]),           # a non-Russian Cyrillic letter
    ],
)
def test_other_separators_ride_as_literals(text: str, literals: list[str]) -> None:
    result = _round_trip(text, source_language="ru")
    assert _literals(result.key) == literals
    assert result.ciphertext == "ghbdtnvbh"


@pytest.mark.parametrize("text", ["і", "ў", "ґ", "ѣ", "є", "ђ", "Ѣ", "2026", "ok"])
def test_non_russian_text_is_a_literal(text: str) -> None:
    result = _round_trip(text, source_language="ru")
    assert result.ciphertext == ""
    assert result.key["segments"][0]["words"] == [
        {"literal": {"tier": 3, "text": normalize(text, "ru")}}]
    assert result.leakage == 1.0


def test_mixed_cyrillic_latin_digits_punctuation() -> None:
    text = "Привет, World! Ёжик 2026 — ХОРОШО?"
    result = _round_trip(text, source_language="ru")
    assert _literals(result.key) == [", world! ", " 2026 — ", "?"]
    assert result.ciphertext == "ghbdtn`;br[jhjij"


# ====================================================== key-level rules

def test_units_carry_no_homophone_index_and_decode_rejects_one() -> None:
    result = encode("привет", source_language="ru")
    key = copy.deepcopy(result.key)
    key["segments"][0]["words"][0]["units"][0]["homophone_index"] = 0
    with pytest.raises(KeyValidationError, match="no homophone layer"):
        decode(result.ciphertext, key)


@pytest.mark.parametrize(
    "bad",
    ["ghbdt1", "Ghbdtn", "ghbdtN", "ghb/tn", "ghb-tn", "ghb\\tn", "ghb tn", "ghb=tn",
     'ghb"tn', "ghbdtQ", "gh4dtn", "0hbdtn"],
)
def test_characters_outside_the_ru_alphabet_are_rejected(bad: str) -> None:
    key = encode("привет", source_language="ru").key
    assert decode("ghbdtn", key) == "привет"
    assert len(bad) == 6
    with pytest.raises(DecodeError, match="outside the ru_jcuken alphabet"):
        decode(bad, key)


def test_a_daqian_unit_inside_a_ru_segment_is_rejected() -> None:
    key = encode("привет", source_language="ru").key  # one unit of len 6
    with pytest.raises(DecodeError, match="outside the ru_jcuken alphabet"):
        decode("su3cl3", key)


def test_every_in_alphabet_unit_decodes() -> None:
    """The layout is a bijection on the alphabet: every in-alphabet chunk
    is some ru word (there is no malformed in-alphabet unit)."""
    key = encode("мир", source_language="ru").key
    for chunk in ("[];", "'`,", "qqq", "...", "zzz"):
        assert decode(chunk, key) == ru_jcuken.word_for_keys(chunk)


@pytest.mark.parametrize(
    ("text", "kwargs", "where"),
    [
        ("привет", {"source_language": "ru"}, "source_language"),
        ("friend", {"source_language": "en", "route_language": "ru"}, "language"),
        ("друг", {"source_language": "ru", "route_language": "en"}, "source_language"),
    ],
)
def test_a_1_0_key_cannot_use_ru(text: str, kwargs: dict[str, Any], where: str) -> None:
    result = encode(text, **kwargs)
    assert decode(result.ciphertext, result.key) == text
    with pytest.raises(KeyValidationError, match=f"{where}.*not a v1 language"):
        decode(result.ciphertext, dict(result.key, keypath="1.0"))


def test_a_1_0_key_cannot_route_through_ru() -> None:
    key = json.loads(json.dumps(encode("你好", source_language="zh", route_language="en").key))
    key["segments"][0]["route"] = [
        "translate:zh>en", "translate:en>ru", "translate:ru>en", "keystroke:en_identity"]
    validate_key(key)
    key["keypath"] = "1.0"
    with pytest.raises(KeyValidationError, match=r"route.*'ru'.*not a v1 language"):
        validate_key(key)


def test_encode_rejects_unregistered_ru_layouts() -> None:
    for layout in ("zh_daqian", "ru_phonetic", "ru_mac", "RU_JCUKEN"):
        with pytest.raises(EncodeError, match="not registered for language 'ru'"):
            encode("привет", source_language="ru", layout=layout)


# ================================================ analyze, lookup, layouts

def test_analyze_reports_1_candidate_for_ghbdtn(tmp_path: Path,
                                                capsys: pytest.CaptureFixture[str]) -> None:
    result = encode("привет", source_language="ru")
    assert result.ciphertext == "ghbdtn"
    [segment] = analyze(result.key, "ghbdtn")["segments"]
    assert (segment["language"], segment["layout"]) == ("ru", "ru_jcuken")
    assert segment["unit_candidate_counts"] == [1] and segment["unit_errors"] == []
    key_file = tmp_path / "k.json"
    key_file.write_text(json.dumps(result.key, ensure_ascii=False), encoding="utf-8")
    assert main(["analyze", "--key", str(key_file), "ghbdtn"]) == 0
    assert "candidate set sizes: [1]" in capsys.readouterr().out


def test_lookup_ghbdtn_shows_privet(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["lookup", "--layout", "ru_jcuken", "ghbdtn"]) == 0
    out = capsys.readouterr().out
    assert "ghbdtn · (ru, ru_jcuken) · well-formed: yes" in out
    assert "reading: привет" in out and "0:привет" in out
    report = lookup(["ghbdtn", "`;br", "ghbdt1", "Ghbdtn", "привет"], "ru_jcuken", language="ru")
    entries = [c["surfaces"][0] for c in report["chunks"]]
    assert entries[0]["reading"] == "привет" and entries[0]["size"] == entries[0]["public_size"] == 1
    assert entries[0]["identity"] is True
    assert entries[0]["candidates"] == [{"rank": 0, "candidate": "привет"}]
    assert entries[1]["reading"] == "ёжик"
    assert [e["well_formed"] for e in entries] == [True, True, False, False, False]
    assert all("outside the ru_jcuken alphabet" in e["error"] for e in entries[2:])
    assert main(["lookup", "--layout", "ru_jcuken", "ghbdt1"]) == 1


def test_lookup_and_analyze_agree_on_a_ru_message() -> None:
    result = encode("привет, хорошо! ёжик съел эхо", source_language="ru")
    counts = analyze(result.key, result.ciphertext)["segments"][0]["unit_candidate_counts"]
    pos = 0
    for unit, count in zip(_units(result.key), counts, strict=True):
        chunk = result.ciphertext[pos : pos + unit["len"]]
        entry = lookup([chunk], "ru_jcuken")["chunks"][0]["surfaces"][0]
        assert entry["well_formed"] and entry["public_size"] == count == 1
        pos += unit["len"]
    assert pos == len(result.ciphertext)


def test_layouts_ru_jcuken(capsys: pytest.CaptureFixture[str]) -> None:
    [entry] = describe_layouts("ru_jcuken")
    assert entry["surfaces"] == ["(ru, ru_jcuken)"]
    assert entry["alphabet"] == "a-z ' , . ; [ ] `"
    assert entry["map"] == ru_jcuken.keyboard_map()
    assert main(["layouts", "ru_jcuken"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("ru_jcuken: Russian ЙЦУКЕН, PC layout")
    assert "PC layout; Apple's default Russian differs" in out
    assert "q й" in out and "[ х" in out and "` ё" in out


# ============================================================ tier 2 (§2)

def test_free_mode_on_ru_raises() -> None:
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello friend", source_language="en", route_language="ru",
               translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("привет мир", source_language="ru", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("друг", source_language="ru", route_language="zh", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("друг", source_language="ru", route_language="en", translation_mode="free")


def test_hand_built_tier2_record_on_ru_does_not_decode() -> None:
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    tier2 = free.key["segments"][0]["words"][0]["translation"]
    lexical = encode("friend", source_language="en", route_language="ru")
    key = copy.deepcopy(lexical.key)
    key["segments"][0]["words"][0]["translation"] = tier2
    validate_key(key)
    with pytest.raises(DecodeError, match="tier-2 translation record is only valid on"):
        decode(lexical.ciphertext, key)


@pytest.mark.parametrize("field", ["translation", "translations"])
def test_hop_free_ru_segment_carries_no_translation_record(field: str) -> None:
    result = encode("привет мир", source_language="ru")
    for record, error in (({"tier": 2, "engine": "mockmt-1", "patch": []}, r"tier-2.*no hops"),
                          ({"tier": 1, "index": 0}, "1 translation records for 0 hops")):
        key = copy.deepcopy(result.key)
        word = key["segments"][0]["words"][0]
        word[field] = record if field == "translation" else [record]
        validate_key(key)
        with pytest.raises(DecodeError, match=error):
            decode(result.ciphertext, key)


# ============================================================ ru<->en hops

def _translated_words(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [w for s in key["segments"] for w in s["words"]
            if "translation" in w or "translations" in w]


def test_hop_edges_read_the_rus_eng_lists() -> None:
    table = ru_en()
    en_ru = registry.HOPS[("en", "ru")].edge
    ru_en_hop = registry.HOPS[("ru", "en")].edge
    assert en_ru.forward("friend") == table.candidates_by_en["friend"]
    assert en_ru.backward("друг") == table.translations_by_ru["друг"] == ("friend", "mate")
    assert ru_en_hop.forward("друг") == ("friend", "mate")
    assert ru_en_hop.backward("friend") == table.candidates_by_en["friend"]
    assert en_ru.forward("no such word") == () and en_ru.backward("москвы") == ()


def test_en_to_ru_takes_the_first_candidate_and_indexes_its_list() -> None:
    """The en->ru order is the derived reverse index (Zipf(ru) desc, then
    code point); every candidate lists the English word, so tier 1 takes
    candidate 0.  The record indexes the ru word's ru->en list (§7: "the
    list en→ru hop indices point into")."""
    table = ru_en()
    for en_word, ru_word in (("friend", "друг"), ("tea", "чай"), ("cat", "кот"),
                             ("august", "август"), ("family", "семья"), ("hello", "привет"),
                             ("world", "мир"), ("book", "книга")):
        assert table.candidates_by_en[en_word][0] == ru_word
        result = _round_trip(en_word, source_language="en", route_language="ru")
        [word] = result.key["segments"][0]["words"]
        assert word["translation"] == {
            "tier": 1, "index": table.translations_by_ru[ru_word].index(en_word)}
        assert result.ciphertext == _jc(ru_word)
        assert word["units"] == [{"len": len(ru_word)}]
    hello = encode("hello", source_language="en", route_language="ru")
    assert hello.key["segments"][0]["words"][0]["translation"]["index"] == 1  # ('hi', 'hello', …)


def test_august_list_starts_with_august() -> None:
    """07 §10 M10: август's ru→en list starts with `august`."""
    assert ru_en().translations_by_ru["август"][0] == "august"
    result = _round_trip("август", source_language="ru", route_language="en")
    assert result.ciphertext == "august"
    back = _round_trip("august", source_language="en", route_language="ru")
    assert back.ciphertext == _jc("август") == "fduecn"
    assert back.key["segments"][0]["words"][0]["translation"] == {"tier": 1, "index": 0}


def test_ru_to_en_takes_the_first_single_word_translation() -> None:
    """A ru>en record indexes the decode side of the hop: the ru word's
    position in the English word's en->ru list.  A translation that is not
    one a-z word cannot be typed on en_identity, so the next is taken."""
    table = ru_en()
    assert table.translations_by_ru["бабушка"][:2] == ("old lady", "grandmother")
    for ru_word, en_word in (("привет", "hi"), ("друг", "friend"), ("бабушка", "grandmother"),
                             ("чай", "tea"), ("вместо", "instead")):
        first = next(t for t in table.translations_by_ru[ru_word] if EN_WORD.fullmatch(t))
        assert first == en_word
        result = _round_trip(ru_word, source_language="ru", route_language="en")
        [word] = result.key["segments"][0]["words"]
        assert word["translation"] == {
            "tier": 1, "index": table.candidates_by_en[en_word].index(ru_word)}
        assert result.ciphertext == en_word
        assert result.key["segments"][0]["route"] == ["translate:ru>en", "keystroke:en_identity"]


def test_words_without_a_hop_ride_as_literals() -> None:
    """Inflected forms are not headwords (§7 keeps dictionary headwords
    only), so they have no ru>en hop; an English word no headword lists has
    no en>ru hop."""
    table = ru_en()
    assert "москвы" not in table.translations_by_ru and "книгу" not in table.translations_by_ru
    result = _round_trip("книгу из москвы", source_language="ru", route_language="en")
    assert result.ciphertext == "of"  # из is a headword
    assert _literals(result.key) == ["книгу ", " москвы"]
    assert "xyzzy" not in table.candidates_by_en
    en = _round_trip("xyzzy friend", source_language="en", route_language="ru")
    assert _literals(en.key) == ["xyzzy "] and en.ciphertext == "lheu"


ROUTES = [
    # (source, route, layout, text)
    ("en", "ru", None, "hello friend i love tea and the world"),
    ("ru", "en", None, "привет друг чай мир семья книга"),
    ("ru", "en", None, "привет, друг! 2026 ёжик"),
    ("es", "ru", None, "amigo libro agua escuela"),
    ("ru", "zh", "zh_daqian", "друг чай школа музыка"),
    ("ru", "zh", "zh_pinyin", "друг чай школа музыка"),
    ("ru", "zh", "ko_dubeolsik", "друг чай школа музыка"),
    ("ru", "ja", None, "школа музыка друг"),
    ("ru", "ko", None, "друг школа музыка"),
    ("zh", "ru", None, "朋友學校音樂世界"),
    ("ja", "ru", None, "学校 音楽"),
    ("ko", "ru", None, "친구 학교 음악"),
]


@pytest.mark.parametrize(("source", "route", "layout", "text"), ROUTES)
def test_routes_round_trip(source: str, route: str, layout: str | None, text: str) -> None:
    result = _round_trip(text, source_language=source, route_language=route, layout=layout)
    [segment] = result.key["segments"]
    hops = [step for step in segment["route"] if step.startswith("translate:")]
    expected = {
        ("en", "ru"): ["translate:en>ru"],
        ("ru", "en"): ["translate:ru>en"],
        ("es", "ru"): ["translate:es>en", "translate:en>ru"],
        ("ru", "zh"): ["translate:ru>en", "translate:en>zh"],
        ("ru", "ja"): ["translate:ru>en", "translate:en>ja"],
        ("ru", "ko"): ["translate:ru>en", "translate:en>ko"],
        ("zh", "ru"): ["translate:zh>en", "translate:en>ru"],
        ("ja", "ru"): ["translate:ja>en", "translate:en>ru"],
        ("ko", "ru"): ["translate:ko>en", "translate:en>ru"],
    }[(source, route)]
    assert hops == expected
    if layout is not None:
        assert segment["layout"] == layout
    assert len(_translated_words(result.key)) >= 2  # the route is really taken


def _first_typable(candidates: tuple[str, ...], glosses: Any, en_word: str,
                   surface: tuple[str, str]) -> str:
    """The candidate a tier-1 hop onto `surface` takes: the first whose
    gloss list holds the English word and which the surface can type."""
    target = registry.SURFACES[surface]
    return next(c for c in candidates if en_word in glosses.get(c, ())
                and target.encode_word(c, "keyed") is not None)


def test_es_en_ru_pivot() -> None:
    """07 §10 M10: an es→en→ru pivot round-trips.  Each record indexes the
    list its hop's decode side walks back through."""
    table = ru_en()
    for es_word, en_word, ru_word in (("amigo", "friend", "друг"), ("libro", "book", "книга")):
        result = _round_trip(es_word, source_language="es", route_language="ru")
        first, second = result.key["segments"][0]["words"][0]["translations"]
        assert es_en().translations_by_es[es_word][0] == en_word
        assert es_en().candidates_by_en[en_word][first["index"]] == es_word
        assert second == {"tier": 1, "index": table.translations_by_ru[ru_word].index(en_word)}
        assert result.ciphertext == _jc(ru_word)
    # gato's en list is ('jack', 'cat'): tier 1 walks it in order, and
    # 'jack' has a ru candidate, so gato goes to домкрат, not кот
    assert es_en().translations_by_es["gato"] == ("jack", "cat")
    gato = _round_trip("gato", source_language="es", route_language="ru")
    assert gato.ciphertext == _jc(table.candidates_by_en["jack"][0])


def test_pivot_records_point_into_each_hops_list() -> None:
    table = ru_en()
    # ru->en->zh: друг -> friend -> the first exact CC-CEDICT candidate
    result = _round_trip("друг", source_language="ru", route_language="zh")
    first, second = result.key["segments"][0]["words"][0]["translations"]
    assert table.candidates_by_en["friend"][first["index"]] == "друг"
    zh_word = _first_typable(cedict().candidates_by_en["friend"], cedict().glosses_by_trad,
                             "friend", ("zh", "zh_daqian"))
    assert second == {"tier": 1, "index": cedict().glosses_by_trad[zh_word].index("friend")}
    # zh->en->ru: 朋友 -> friend -> друг
    zh_to_ru = _round_trip("朋友", source_language="zh", route_language="ru")
    back = zh_to_ru.key["segments"][0]["words"][0]["translations"]
    assert cedict().candidates_by_en["friend"][back[0]["index"]] == "朋友"
    assert back[1] == {"tier": 1, "index": 0}
    assert zh_to_ru.ciphertext == "lheu"
    # ru->en->ja: школа -> school -> the first typable exact JMdict candidate
    ja = _round_trip("школа", source_language="ru", route_language="ja")
    ja_first, ja_second = ja.key["segments"][0]["words"][0]["translations"]
    assert table.candidates_by_en["school"][ja_first["index"]] == "школа"
    ja_word = _first_typable(jmdict().candidates_by_en["school"], jmdict().glosses_by_word,
                             "school", ("ja", "ja_romaji"))
    assert ja_second == {"tier": 1, "index": jmdict().glosses_by_word[ja_word].index("school")}
    # ru->en->ko: друг -> friend -> 친구
    ko = _round_trip("друг", source_language="ru", route_language="ko")
    ko_first, ko_second = ko.key["segments"][0]["words"][0]["translations"]
    assert table.candidates_by_en["friend"][ko_first["index"]] == "друг"
    assert ko_second == {"tier": 1,
                         "index": kengdic().glosses_by_surface["친구"].index("friend")}
    assert ko.ciphertext == "".join(ko_dubeolsik.keys_for_unit(c) for c in "친구") == "clsrn"


@pytest.mark.parametrize(
    ("layout", "ciphertext"),
    [("zh_daqian", "t86"), ("zh_pinyin", "cha2"), ("ko_dubeolsik", "ek")],
)
def test_ru_to_zh_on_every_zh_surface(layout: str, ciphertext: str) -> None:
    """ru->en->zh reaches all three zh surfaces: чай -> tea -> 茶 (on the
    hanja surface by its primary reading 다, the commoner in hanja.txt's
    compounds than 차)."""
    result = _round_trip("чай", source_language="ru", route_language="zh", layout=layout)
    [segment] = result.key["segments"]
    assert segment["layout"] == layout and result.ciphertext == ciphertext
    first, _second = segment["words"][0]["translations"]
    assert first == {"tier": 1, "index": ru_en().candidates_by_en["tea"].index("чай")} == {
        "tier": 1, "index": 0}


# ================================== §10: the acceptance message (golden)

TRIPLE_FILE = ROOT / "tests" / "golden" / "ru_mixed_message.json"
ACCEPTANCE_TEXT = "на ужин суп, мясо, хлеб и чай. дай ещё два"
ACCEPTANCE_SEGMENTS = [
    {"length": len("на ужин "), "route": "ru"},
    {"length": len("суп, мясо"), "route": "zh", "layout": "zh_daqian"},
    {"length": len(", хлеб и чай. дай ещё "), "route": "ru", "layout": "ru_jcuken"},
    {"length": len("два"), "route": "zh", "layout": "zh_daqian"},
]
ZH_TAIL = ["translate:ru>en", "translate:en>zh", "homophone:zh", "keystroke:zh_daqian"]


def test_acceptance_message_round_trips() -> None:
    """07 §10 M10: a message whose ciphertext has ЙЦУКЕН punctuation keys
    next to Dàqiān punctuation keys round-trips.  суп -> soup -> 湯 `w;`
    (ㄊㄤ) is followed by мясо -> meat -> 肉 `b.4` (ㄖㄡˋ), then by хлеб
    `[kt,`; ещё `to`` is followed by два -> two -> 二 `-4` (ㄦˋ).  The
    segment boundaries are `yw`, `4[` and `` `- ``, and only `` `- `` joins
    punctuation keys of the two layouts (ё, then ㄦ)."""
    result = encode(ACCEPTANCE_TEXT, source_language="ru", segments=ACCEPTANCE_SEGMENTS)
    assert decode(result.ciphertext, result.key) == ACCEPTANCE_TEXT
    segs = result.key["segments"]
    assert [(s["language"], s["layout"], s["route"]) for s in segs] == [
        ("ru", "ru_jcuken", RU_TAIL), ("zh", "zh_daqian", ZH_TAIL),
        ("ru", "ru_jcuken", RU_TAIL), ("zh", "zh_daqian", ZH_TAIL)]
    parts = ["yfe;by", "w;b.4", "[kt,bxfqlfqto`", "-4"]
    assert result.ciphertext == "".join(parts) == "yfe;byw;b.4[kt,bxfqlfqto`-4"
    assert parts[0] == _jc("на") + _jc("ужин") and parts[2] == "".join(
        _jc(w) for w in ("хлеб", "и", "чай", "дай", "ещё"))
    # 湯 肉 then хлеб (Dàqiān ㄤ and ㄡ, the tone ˋ, then ЙЦУКЕН х), and ещё
    # then 二 (ЙЦУКЕН ё, then Dàqiān ㄦ)
    assert "w;b.4[kt," in result.ciphertext and "to`-4" in result.ciphertext
    # the segment boundaries, as the key's unit lengths split the ciphertext
    assert [a[-1] + b[0] for a, b in zip(parts, parts[1:])] == ["yw", "4[", "`-"]
    # `;` is ж (ужин) in segment 0 and ㄤ (湯) in segment 1
    assert ";" in parts[0] and ";" in parts[1]
    zh_units = [u for s in segs if s["language"] == "zh" for w in s["words"]
                for u in w.get("units", [])]
    assert all("homophone_index" in u for u in zh_units) and len(zh_units) == 3
    assert _literals(result.key) == [" ", ", ", ", ", ". ", " "]
    assert result.leakage == pytest.approx(8 / 42)


def test_acceptance_message_golden_triple() -> None:
    """07 §1.9 for the pinned triple: re-encoding gives the identical
    ciphertext and the shipped key (minus keypath and tables_sha256); the
    shipped key names an accepted edition and decodes to the plaintext."""
    from keypath.editions import known_editions

    triple = json.loads(TRIPLE_FILE.read_text(encoding="utf-8"))
    assert triple["plaintext"] == ACCEPTANCE_TEXT
    assert triple["source_language"] == "ru" and triple["segments"] == ACCEPTANCE_SEGMENTS
    shipped = triple["key"]
    assert shipped["tables_sha256"] in known_editions()
    assert decode(triple["ciphertext"], shipped) == triple["plaintext"]
    minted = encode(triple["plaintext"], source_language=triple["source_language"],
                    segments=triple["segments"])
    assert minted.ciphertext == triple["ciphertext"]

    def strip(key: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in key.items() if k not in ("keypath", "tables_sha256")}

    assert strip(minted.key) == strip(shipped)
    assert shipped["keypath"] == "1.1"


def test_analyze_and_lookup_agree_on_every_unit_of_the_new_goldens() -> None:
    """The same per-unit parse: on the triple, a ЙЦУКЕН `;` unit is one
    word (size 1) and a Dàqiān `;` unit a homophone set."""
    triple = json.loads(TRIPLE_FILE.read_text(encoding="utf-8"))
    messages = [(triple["ciphertext"], triple["key"])] + [
        (v["ciphertext"], encode(v["plaintext"], source_language="ru").key) for v in GOLDEN]
    checked = 0
    for ciphertext, key in messages:
        counts = [c for s in analyze(key, ciphertext)["segments"]
                  for c in s["unit_candidate_counts"]]
        units = [(s, u) for s in key["segments"] for w in s["words"] for u in w.get("units", [])]
        pos = 0
        for (segment, unit), count in zip(units, counts, strict=True):
            chunk = ciphertext[pos : pos + unit["len"]]
            pos += unit["len"]
            entry = lookup([chunk], segment["layout"],
                           language=segment["language"])["chunks"][0]["surfaces"][0]
            assert entry["well_formed"] and entry["public_size"] == count, chunk
            if segment["language"] == "ru":
                assert count == 1 and entry["reading"] == ru_jcuken.word_for_keys(chunk)
            else:
                assert count > 1
            checked += 1
        assert pos == len(ciphertext)
    assert checked == 10 + 3  # 7 ru + 3 zh units in the triple, 3 one-word goldens


# ================================================ M11 ladder facts (design)

LADDER_04_TEXT = "привет друг еду к тебе из москвы в сеул везу книгу и чай"
LADDER_04_SEGMENTS = [
    {"length": 53, "route": "ru", "layout": "ru_jcuken", "selector_mode": "keyed"},
    {"length": 3, "route": "zh", "layout": "zh_pinyin", "selector_mode": "keyed"},
]


def test_ladder_04_mother_tongue() -> None:
    """docs/design/m11-ladder.md challenge 04: the ЙЦУКЕН message whose one
    Mandarin word is чай, typed `cha2` via ru>en>zh on zh_pinyin."""
    assert len(LADDER_04_TEXT) == 56
    result = encode(LADDER_04_TEXT, source_language="ru", segments=LADDER_04_SEGMENTS)
    assert result.ciphertext == "ghbdtnlheutlernt,tbpvjcrdsdctekdtperybuebcha2"
    assert result.leakage == pytest.approx(1 / 56)
    assert decode(result.ciphertext, result.key) == LADDER_04_TEXT
    seg0, seg1 = result.key["segments"]
    assert (seg0["language"], seg0["layout"], seg0["route"]) == ("ru", "ru_jcuken", RU_TAIL)
    assert [w for w in seg0["words"] if "literal" in w] == [
        {"literal": {"tier": 3, "text": " "}}]  # the one boundary space
    assert seg1["route"] == ["translate:ru>en", "translate:en>zh", "homophone:zh",
                             "keystroke:zh_pinyin"]
    [cha] = seg1["words"]
    assert cha["translations"][0] == {"tier": 1, "index": 0}  # чай is 'tea' → чай first
    assert "".join(_jc(w) for w in LADDER_04_TEXT.split()[:-1]) == result.ciphertext[:-4]


def test_ladder_05_friend_from_afar() -> None:
    """docs/design/m11-ladder.md challenge 05: 朋 routed zh>en>ru onto
    ЙЦУКЕН is `lheu` = друг, records [4, 0]."""
    result = _round_trip("朋", source_language="zh", route_language="ru")
    [segment] = result.key["segments"]
    assert segment["route"] == ["translate:zh>en", "translate:en>ru", *RU_TAIL]
    assert result.ciphertext == "lheu"
    [word] = segment["words"]
    assert word == {"translations": [{"tier": 1, "index": 4}, {"tier": 1, "index": 0}],
                    "units": [{"len": 4}]}
    assert cedict().candidates_by_en["friend"][4] == "朋"


# ===================================================== editions (§1.5(b))

@pytest.mark.parametrize("edition", ["v1.0", "v1.1", "v1.2", "v1.3"])
@pytest.mark.parametrize(
    ("text", "kwargs", "owner", "table"),
    [
        ("привет", {"source_language": "ru"}, r"surface \(ru, ru_jcuken\)", "ru_jcuken"),
        ("друг", {"source_language": "ru", "route_language": "en"},
         r"hop translate:ru>en", "ru_en_freedict"),
        ("friend", {"source_language": "en", "route_language": "ru"},
         r"hop translate:en>ru", "ru_en_freedict"),
    ],
)
def test_a_ru_key_needs_an_edition_listing_the_ru_tables(
    edition: str, text: str, kwargs: dict[str, Any], owner: str, table: str
) -> None:
    result = encode(text, **kwargs)
    sha = hashlib.sha256((TABLES / "editions" / f"{edition}.md").read_bytes()).hexdigest()
    key = dict(result.key, tables_sha256=sha)
    with pytest.raises(KeyValidationError, match=rf"{owner} reads table {table}\.tsv"):
        decode(result.ciphertext, key)


def test_encode_refuses_a_ru_key_its_edition_does_not_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a root whose VERSIONS.md is the v1.3 edition (no ru tables),
    encode onto ru or through a ru hop fails naming the segment, the
    surface or hop and the table, and writes no key; ko still works."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    shutil.copyfile(root / "editions" / "v1.3.md", root / "VERSIONS.md")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(EncodeError, match=r"^segment 0: surface \(ru, ru_jcuken\) reads "
                       r"table ru_jcuken\.tsv, which edition VERSIONS\.md does not list"):
        encode("привет", source_language="ru")
    with pytest.raises(EncodeError, match=r"^segment 0: hop translate:ru>en reads table "
                       r"ru_en_freedict\.tsv"):
        encode("друг", source_language="ru", route_language="en")
    with pytest.raises(EncodeError, match=r"^segment 0: hop translate:en>ru"):
        encode("friend", source_language="en", route_language="ru")
    ko = encode("안녕", source_language="ko")
    assert decode(ko.ciphertext, ko.key) == "안녕"
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "ru", "--out", str(key_file), "привет"]) == 1
    assert not key_file.exists()


def test_an_older_table_set_without_the_ru_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A v1.3 table set (no ru tables): `keypath layouts` still prints every
    map, the ЙЦУКЕН picture as one line naming its table; lookup on
    ru_jcuken names the missing table (exit 1); encode refuses."""
    full = {e["layout"]: e for e in describe_layouts()}
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw", "ru_*.tsv"))
    shutil.copyfile(root / "editions" / "v1.3.md", root / "VERSIONS.md")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    older = {e["layout"]: e for e in describe_layouts()}
    assert list(older) == list(full)
    for layout in full:
        if layout != "ru_jcuken":
            assert older[layout] == full[layout], layout
    [line] = older["ru_jcuken"]["map"]
    assert line.startswith("(keyboard map unavailable: table ru_jcuken.tsv cannot be read")
    assert main(["layouts"]) == 0
    capsys.readouterr()
    assert main(["lookup", "--layout", "ru_jcuken", "ghbdtn"]) == 1
    assert capsys.readouterr().err.startswith("error: table ru_jcuken.tsv cannot be read")
    with pytest.raises(EncodeError, match=r"ru_jcuken\.tsv, which edition VERSIONS\.md"):
        encode("привет", source_language="ru")


def test_the_current_edition_lists_the_ru_tables() -> None:
    from keypath.editions import edition_tables
    from keypath.tables import tables_sha256

    assert set(RU_TABLES) <= edition_tables(tables_sha256())


# ============================================================= CLI

def test_cli_encode_and_decode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "ru", "--out", str(key_file), "Привет мир"]) == 0
    assert capsys.readouterr().out.splitlines() == ["ghbdtnvbh", "leakage: 0.000"]
    assert main(["decode", "--key", str(key_file), "ghbdtnvbh"]) == 0
    assert capsys.readouterr().out.strip() == "привет мир"
    assert main(["encode", "--source-lang", "en", "--route", "ru", "--out", str(key_file),
                 "friend"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "lheu"
    assert main(["decode", "--key", str(key_file), "lheu"]) == 0
    assert capsys.readouterr().out.strip() == "friend"


def test_cli_metacharacter_ciphertext_via_quoted_heredoc(tmp_path: Path) -> None:
    """07 §7: ЙЦУКЕН ciphertext holds shell metacharacters (ё is a backtick,
    ж a semicolon, х and ъ brackets, э a quote), so decode and analyze read
    it with --ciphertext-file and a quoted heredoc."""
    key_file = tmp_path / "key.json"
    result = encode("ёжик съел эхо", source_language="ru")
    assert result.ciphertext == "`;brc]tk'[j"
    key_file.write_text(json.dumps(result.key, ensure_ascii=False), encoding="utf-8")
    for command, expected in (("decode", "ёжик съел эхо\n"),
                              ("analyze", "candidate set sizes: [1, 1, 1]")):
        script = (
            f"{shlex.quote(sys.executable)} -m keypath {command} "
            f"--key {shlex.quote(str(key_file))} --ciphertext-file - <<'EOF'\n"
            f"{result.ciphertext}\nEOF\n"
        )
        proc = subprocess.run(["bash", "-c", script], capture_output=True, cwd=ROOT,
                              timeout=120)
        assert proc.returncode == 0, proc.stderr
        out = proc.stdout.decode("utf-8")
        assert out == expected if command == "decode" else expected in out


@pytest.mark.parametrize("command", ["decode", "analyze"])
def test_cli_help_shows_the_heredoc_pattern(command: str,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main([command, "--help"])
    out = capsys.readouterr().out
    assert (f"\nkeypath {command} --key key.json --ciphertext-file - <<'EOF'\n"
            "`;br\nEOF\n") in out  # copy-pasteable: the closing EOF at column 0


# ============================================================= README

_METACHARS = set("'\"$\\;[]`")


def _readme_lines() -> list[str]:
    return (ROOT / "README.md").read_text(encoding="utf-8").splitlines()


def test_readme_never_passes_a_metacharacter_ciphertext_as_an_argument() -> None:
    """07 §7: docs use --ciphertext-file with a quoted heredoc whenever a
    ciphertext contains ' " $ \\ ; [ ] or a backtick."""
    for line in _readme_lines():
        if not re.match(r"^(\.venv/bin/)?keypath (decode|analyze) ", line):
            continue
        argv = shlex.split(line.split(" #", 1)[0])
        if "--ciphertext-file" in " ".join(argv):
            assert "<<'EOF'" in line or "--ciphertext-file -" not in line, line
            continue
        positional = [a for i, a in enumerate(argv[2:], 2)
                      if not a.startswith("--") and argv[i - 1] != "--key"]
        for arg in positional:
            assert not set(arg) & _METACHARS, line


def _readme_ru_encodes() -> list[tuple[list[str], list[str]]]:
    lines = _readme_lines()
    out = []
    for i, line in enumerate(lines):
        if line.startswith(".venv/bin/keypath encode ") and (
                "--source-lang ru" in line or "--route ru" in line):
            shown = []
            for nxt in lines[i + 1 :]:
                if not nxt.startswith("# "):
                    break
                shown.append(nxt[2:])
            out.append((shlex.split(line)[1:], shown))
    return out


def test_readme_russian_examples_are_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    examples = _readme_ru_encodes()
    commands = [" ".join(argv) for argv, _shown in examples]
    assert any("--source-lang ru" in c and "привет мир" in c for c in commands)
    assert any("--source-lang es" in c and "--route ru" in c for c in commands)
    monkeypatch.chdir(tmp_path)
    for argv, shown in examples:
        assert main(argv) == 0, argv
        assert capsys.readouterr().out.splitlines() == shown, argv
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert "`ru_jcuken`" in readme and "PC layout" in readme
    assert "привет мир is `ghbdtn` + `vbh`" in readme


def test_readme_russian_heredoc_example() -> None:
    lines = _readme_lines()
    start = lines.index(".venv/bin/keypath encode --source-lang ru --out key-ru.json \"ёжик\"")
    result = encode("ёжик", source_language="ru")
    assert lines[start + 1 : start + 3] == [f"# {result.ciphertext}", "# leakage: 0.000"]
    assert lines[start + 3] == ".venv/bin/keypath decode --key key-ru.json --ciphertext-file - <<'EOF'"
    assert lines[start + 4 : start + 7] == [result.ciphertext, "EOF", "# ёжик"]


# ============================================================= demo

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
        # the ЙЦУКЕН key map is embedded whole (challenge-04 types on it)
        ("привет", {"source_language": "ru"}, True),
        # друг's ru->en list up to 'friend' (index 0): challenge-05 walks it
        ("friend", {"source_language": "en", "route_language": "ru"}, True),
        # no shipped challenge walks 'friend' back through ru>en
        ("друг", {"source_language": "ru", "route_language": "zh"}, False),
    ],
)
def test_demo_never_misreads_ru_keys(text: str, kwargs: dict[str, Any], decodes: bool) -> None:
    """M11 (docs/07 §10): the demo's JS decoder reads (ru, ru_jcuken) and
    the ru hops with only the tables the shipped challenges need.  A ru key
    decodes exactly as here, or is refused naming what the demo lacks; it
    is never misread."""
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


def test_render_of_a_ru_lookup() -> None:
    text = render(lookup(["ghbdtn"], "ru_jcuken"))
    assert text.splitlines()[:4] == [
        "ghbdtn · (ru, ru_jcuken) · well-formed: yes",
        "  reading: привет",
        "  candidates: 1 (identity: the unit is its reading; a key carries no "
        "homophone_index)",
        "  0:привет",
    ]
