"""The (language, layout) surface registry, the SPACED joiner constant,
layout-local alphabets and the tier-2 restriction (docs/07 §2-§4, §1.5(b)).

Tests that need an unregistered surface register a FAKE one for the
duration of the test (monkeypatching `registry.SURFACES`): a copy of (zh,
zh_daqian) under another layout name, so the key-format and restriction
rules are exercised independently of the real second zh layout M8
registers, (zh, zh_pinyin) (docs/07 §5; tests/test_zh_pinyin.py).

docs/10 §1.9 (Amendment C): from M13 the live registry grows at the end of
each list (§1.3).  A test that pins the registry *as of v2.0* compares the
live lists' v2.0 prefix with `tests/v2_snapshot.py` (V2_SURFACES etc.); a
test of a surface's own behaviour, or of a value docs/10 states
normatively (SPACED, the lowercased languages), reads the live registry.
"""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from keypath import registry
from keypath.cli import main
from keypath.editions import edition_tables
from keypath.errors import DecodeError, EncodeError, KeyValidationError, LayoutError
from keypath.keyspec import validate_key
from keypath.normalize import LOWERCASE_LANGUAGES
from keypath.surfaces import base, hops
from keypath.tables import (
    es_accent,
    ja_romaji,
    ko_dubeolsik,
    ru_jcuken,
    tables_sha256,
    zh_daqian,
    zh_pinyin,
)
from keypath.walk import decode, encode
from v2_snapshot import (
    V2_HOPS,
    V2_LANGUAGES,
    V2_LAYOUTS,
    V2_LOWERED,
    V2_SPACED,
    V2_SURFACES,
)

V1_SHA = "2e8c5305ac52868917e1f7b48fc0aae20e2f23a4828eda4945ce8230dd260995"
LOWER = set("abcdefghijklmnopqrstuvwxyz")


# ------------------------------------------------------ §3 the registry

def test_the_live_registry_starts_with_the_v2_snapshot() -> None:
    """docs/10 §1.3, §1.9: registry order is append-only, so each live list
    starts with its v2.0 tuple (kp1 ordinals and the demo depend on it)."""
    assert tuple(lang.code for lang in registry._LANGUAGE_LIST)[: len(V2_LANGUAGES)] == V2_LANGUAGES
    assert tuple((s.language, s.layout) for s in registry._SURFACE_LIST)[: len(V2_SURFACES)] == V2_SURFACES
    assert tuple(info.id for info in registry._LAYOUT_LIST)[: len(V2_LAYOUTS)] == V2_LAYOUTS
    assert tuple((h.source, h.target) for h in hops.HOPS)[: len(V2_HOPS)] == V2_HOPS
    assert tuple(registry.LANGUAGES)[: len(V2_LANGUAGES)] == V2_LANGUAGES
    assert tuple(registry.SURFACES)[: len(V2_SURFACES)] == V2_SURFACES
    assert registry.registered_layouts()[: len(V2_LAYOUTS)] == V2_LAYOUTS
    assert tuple(registry.LAYOUTS)[: len(V2_LAYOUTS)] == V2_LAYOUTS
    assert tuple(registry.HOPS)[: len(V2_HOPS)] == V2_HOPS
    # languages only ever join the joiner and lowercased sets (§3.2)
    assert V2_SPACED <= base.SPACED
    assert V2_LOWERED <= {c for c, lang in registry.LANGUAGES.items() if lang.lowercase}


def test_registered_surfaces_are_the_s3_rows_through_m10() -> None:
    """The v2.0 prefix of the registry is 07 §3's rows through M10."""
    assert tuple(registry.SURFACES)[: len(V2_SURFACES)] == V2_SURFACES
    assert {k: registry.SURFACES[k].route_tail for k in V2_SURFACES} == {
        ("zh", "zh_daqian"): ("homophone:zh", "keystroke:zh_daqian"),
        ("zh", "zh_pinyin"): ("homophone:zh", "keystroke:zh_pinyin"),
        ("ja", "ja_romaji"): ("homophone:ja", "keystroke:ja_romaji"),
        ("es", "es_accent"): ("keystroke:es_accent",),
        ("en", "en_identity"): ("keystroke:en_identity",),
        ("ko", "ko_dubeolsik"): ("keystroke:ko_dubeolsik",),
        ("zh", "ko_dubeolsik"): ("homophone:ko_hanja", "keystroke:ko_dubeolsik"),
        ("ru", "ru_jcuken"): ("keystroke:ru_jcuken",),
    }
    assert list(registry.LANGUAGES)[: len(V2_LANGUAGES)] == ["zh", "ja", "es", "en", "ko", "ru"]
    registry.check_registry()


def test_default_layout_is_the_languages_first_row() -> None:
    for code, lang in registry.LANGUAGES.items():
        assert registry.layouts_for(code)[0] == lang.default_layout
    # the v2.0 prefix of each language's layouts (later surfaces append)
    v2_layouts_for = {code: tuple(lay for lang, lay in V2_SURFACES if lang == code)
                      for code in V2_LANGUAGES}
    assert v2_layouts_for["zh"] == ("zh_daqian", "zh_pinyin", "ko_dubeolsik")
    assert v2_layouts_for["ko"] == ("ko_dubeolsik",)
    assert v2_layouts_for["ru"] == ("ru_jcuken",)
    for code, layouts in v2_layouts_for.items():
        assert registry.layouts_for(code)[: len(layouts)] == layouts, code
    assert registry.layouts_for("xx") == ()
    for layout, names in (("zh_daqian", ["(zh, zh_daqian)"]), ("zh_pinyin", ["(zh, zh_pinyin)"]),
                          ("ko_dubeolsik", ["(ko, ko_dubeolsik)", "(zh, ko_dubeolsik)"]),
                          ("ru_jcuken", ["(ru, ru_jcuken)"])):
        assert [f"({lang}, {lay})" for lang, lay in V2_SURFACES if lay == layout] == names
        assert [s.name for s in registry.surfaces_with_layout(layout)][: len(names)] == names
    assert registry.registered_layouts()[: len(V2_LAYOUTS)] == V2_LAYOUTS == (
        "zh_daqian", "zh_pinyin", "ja_romaji", "es_accent", "en_identity", "ko_dubeolsik",
        "ru_jcuken")


def test_homophone_layers_and_selector_modes() -> None:
    layers = {k: registry.SURFACES[k].homophone_layer for k in V2_SURFACES}
    assert layers == {
        ("zh", "zh_daqian"): True,
        ("zh", "zh_pinyin"): True,
        ("ja", "ja_romaji"): True,
        ("es", "es_accent"): False,
        ("en", "en_identity"): False,
        ("ko", "ko_dubeolsik"): False,
        ("zh", "ko_dubeolsik"): True,
        ("ru", "ru_jcuken"): False,
    }
    inline = [k for k in V2_SURFACES if "inline" in registry.SURFACES[k].selector_modes]
    assert inline == [("ja", "ja_romaji")]


def test_surface_and_hop_table_declarations() -> None:
    """§1.5(b): what each surface and hop reads (either direction); all of
    it is listed in the v1.0 edition, except zh_pinyin.tsv (M8), the
    Korean tables (M9) and the Russian tables (M10), which only later
    manifests list.  The declarations are pinned for the v2.0 surfaces and
    hops (docs/10 §1.9); every registered one must fit the current edition."""
    assert {k: registry.SURFACES[k].tables for k in V2_SURFACES} == {
        ("zh", "zh_daqian"): ("zh_chars.tsv", "zh_phrases.tsv", "zh_daqian.tsv"),
        ("zh", "zh_pinyin"): ("zh_chars.tsv", "zh_phrases.tsv", "zh_pinyin.tsv"),
        ("ja", "ja_romaji"): ("ja_skk.tsv", "ja_romaji.tsv"),
        ("es", "es_accent"): ("es_accent.tsv",),
        ("en", "en_identity"): (),
        ("ko", "ko_dubeolsik"): ("ko_dubeolsik.tsv",),
        ("zh", "ko_dubeolsik"): ("zh_chars.tsv", "zh_phrases.tsv", "ko_hanja.tsv",
                                 "ko_hanja_readings.tsv", "ko_dubeolsik.tsv"),
        ("ru", "ru_jcuken"): ("ru_jcuken.tsv",),
    }
    cedict = ("zh_en_cedict.tsv", "zh_phrases.tsv")
    assert {k: registry.HOPS[k].tables for k in V2_HOPS} == {
        ("en", "zh"): cedict,
        ("zh", "en"): cedict,
        ("en", "ja"): ("ja_en_jmdict.tsv",),
        ("ja", "en"): ("ja_en_jmdict.tsv",),
        ("es", "en"): ("es_en_freedict.tsv",),
        ("en", "es"): ("es_en_freedict.tsv",),
        ("en", "ko"): ("ko_en_kengdic.tsv",),
        ("ko", "en"): ("ko_en_kengdic.tsv",),
        ("en", "ru"): ("ru_en_freedict.tsv",),
        ("ru", "en"): ("ru_en_freedict.tsv",),
    }
    v1 = edition_tables(V1_SHA)
    current = edition_tables(tables_sha256())
    for owner in [*registry.SURFACES.values(), *registry.HOPS.values()]:
        assert set(owner.tables) <= current, owner
    for owner in [*(registry.SURFACES[k] for k in V2_SURFACES), *(registry.HOPS[k] for k in V2_HOPS)]:
        assert set(owner.tables) - v1 <= {
            "zh_pinyin.tsv", "ko_dubeolsik.tsv", "ko_en_kengdic.tsv", "ko_hanja.tsv",
            "ko_hanja_readings.tsv", "ru_jcuken.tsv", "ru_en_freedict.tsv"}, owner
    assert not {"zh_pinyin.tsv", "ko_dubeolsik.tsv", "ko_en_kengdic.tsv", "ko_hanja.tsv",
                "ko_hanja_readings.tsv", "ru_jcuken.tsv", "ru_en_freedict.tsv"} & v1
    for (a, b), hop in registry.HOPS.items():
        assert hop.name == hop.edge.name == f"translate:{a}>{b}"


def test_split_route() -> None:
    assert registry.split_route(["translate:es>en", "translate:en>zh", "homophone:zh",
                                 "keystroke:zh_daqian"]) == (
        ("translate:es>en", "translate:en>zh"), ("homophone:zh", "keystroke:zh_daqian"))
    assert registry.split_route(["keystroke:en_identity"]) == ((), ("keystroke:en_identity",))
    # a hop after the tail is part of the tail (and so never matches one)
    assert registry.split_route(["homophone:zh", "translate:en>zh"])[1] == (
        "homophone:zh", "translate:en>zh")


# ------------------------------------------------ §3 the SPACED constant

def test_spaced_is_one_constant() -> None:
    """docs/10 §3.2: vi joins SPACED and the lowercased set at M15, el at
    M17.  Each registered language reads both flags from the constants;
    vi enters registry.LANGUAGES with its first surface, (vi, vi_telex),
    and el with (el, el_greek)."""
    assert base.SPACED == frozenset({"en", "es", "ko", "ru", "vi", "el"})
    assert LOWERCASE_LANGUAGES == frozenset({"en", "es", "ru", "vi", "el"})
    assert registry.SPACED is base.SPACED
    registered = set(registry.LANGUAGES)
    assert registered >= {"en", "es", "ko", "ru"}
    spaced = {c for c, lang in registry.LANGUAGES.items() if lang.spaced}
    assert spaced == base.SPACED & registered
    lowered = {c for c, lang in registry.LANGUAGES.items() if lang.lowercase}
    assert lowered == LOWERCASE_LANGUAGES & registered


def test_spaced_constant_drives_encoder_and_decoder(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every encoder and decode read the same constant: adding zh to it
    makes the zh native encoder elide a single space between two encoded
    words AND decode re-insert it; without it the space is a literal."""
    plain = encode("你好 世界", source_language="zh")
    assert {"literal": {"tier": 3, "text": " "}} in plain.key["segments"][0]["words"]
    assert decode(plain.ciphertext, plain.key) == "你好 世界"

    monkeypatch.setattr(base, "SPACED", base.SPACED | {"zh"})
    spaced = encode("你好 世界", source_language="zh")
    words = spaced.key["segments"][0]["words"]
    assert all("literal" not in w for w in words) and len(words) == 2
    assert spaced.ciphertext == plain.ciphertext
    assert decode(spaced.ciphertext, spaced.key) == "你好 世界"
    # a space next to a literal is never a joiner: it stays literal
    gap = encode("你好 x 世界", source_language="zh")
    assert decode(gap.ciphertext, gap.key) == "你好 x 世界"


# ---------------------------------------------- §4 layout-local alphabets

def test_alphabets_are_the_s4_table() -> None:
    live = {k[1]: s.alphabet for k, s in registry.SURFACES.items()}
    # the alphabet is layout-local: every surface on one layout shares it
    for (_lang, layout), surf in registry.SURFACES.items():
        assert surf.alphabet == live[layout], surf.name
    # the §4 table: the v2.0 layouts' alphabets (docs/10 §1.9)
    alphabets = {layout: registry.SURFACES[(lang, layout)].alphabet for lang, layout in V2_SURFACES}
    assert alphabets == {
        "zh_daqian": frozenset(LOWER | set("0123456789,.;/-")),
        "zh_pinyin": frozenset(LOWER | set("12345")),
        "ja_romaji": frozenset(LOWER | set("123456789")),
        "es_accent": frozenset(LOWER | set("123456")),
        "en_identity": frozenset(LOWER),
        "ko_dubeolsik": frozenset(LOWER | set("QWERTOP")),
        "ru_jcuken": frozenset(LOWER | set("[];',.`")),
    }
    union = set().union(*alphabets.values())
    s4_union = LOWER | set("QWERTOP") | set("0123456789") | set(",.;/-[]'`")
    assert union == s4_union  # every §4 character is some layout's since M10
    assert not union & {" ", "\\", "\t", "\n"}


def test_layout_tables_fit_their_alphabets() -> None:
    zh = registry.surface("zh", "zh_daqian")
    keys = set("".join(zh_daqian().symbol_to_key.values()) + "".join(zh_daqian().tone_to_key.values()))
    assert keys <= zh.alphabet
    es = registry.surface("es", "es_accent")
    assert {digit for _b, digit, _v in es_accent().rows} <= es.alphabet
    assert {base_ for base_, _d, _v in es_accent().rows} <= LOWER
    assert set("".join(ja_romaji().kana_to_romaji.values())) <= LOWER
    pinyin = registry.surface("zh", "zh_pinyin")
    assert set("".join(zh_pinyin().spelling_by_base.values())) <= LOWER < pinyin.alphabet
    assert pinyin.alphabet - LOWER == set("12345")
    ko = registry.surface("ko", "ko_dubeolsik")
    assert set("".join(ko_dubeolsik().keys_by_jamo.values())) == ko.alphabet
    ru = registry.surface("ru", "ru_jcuken")
    assert set(ru_jcuken().keys_by_letter.values()) == ru.alphabet


@pytest.mark.parametrize(
    ("text", "source", "bad_cipher", "layout"),
    [
        ("hello", "en", "hel3o", "en_identity"),   # a digit in an en_identity unit
        ("你好", "zh", "Qu3cl3", "zh_daqian"),      # a shifted key in a zh_daqian unit
        ("año", "es", "an7o", "es_accent"),         # a selector digit es_accent lacks
        ("東京", "ja", "toukyo0", "ja_romaji"),      # 0 is no ja selector
        ("안녕", "ko", "dks1ud", "ko_dubeolsik"),    # a digit in a ko_dubeolsik unit
        ("привет", "ru", "ghb/tn", "ru_jcuken"),    # '/' in a ru_jcuken unit
    ],
)
def test_decode_rejects_a_char_outside_the_layout_alphabet(
    text: str, source: str, bad_cipher: str, layout: str
) -> None:
    result = encode(text, source_language=source)
    assert len(bad_cipher) == len(result.ciphertext)
    assert decode(result.ciphertext, result.key) == text
    with pytest.raises(DecodeError, match=f"outside the {layout} alphabet"):
        decode(bad_cipher, result.key)


# --------------------------------------------------- §3 unit_candidates

def test_unit_candidates_zh_daqian() -> None:
    zh = registry.surface("zh", "zh_daqian")
    found = zh.unit_candidates("su3", "keyed")
    assert found.reading == "ㄋㄧˇ"
    assert len(found.candidates) == found.public_size == 32
    assert found.candidates[0] == "你" and not found.identity
    with pytest.raises(LayoutError, match="not a syllable"):
        zh.unit_candidates("ni3", "keyed")  # ㄙㄛˇ: parses, but no syllable
    with pytest.raises(LayoutError, match="alphabet"):
        zh.unit_candidates("Su3", "keyed")
    with pytest.raises(LayoutError):
        zh.unit_candidates("", "keyed")


def test_unit_candidates_ja_romaji() -> None:
    ja = registry.surface("ja", "ja_romaji")
    keyed = ja.unit_candidates("toukyou", "keyed")
    assert keyed.reading == "とうきょう" and "東京" in keyed.candidates
    assert keyed.public_size == len(keyed.candidates) >= 2
    inline = ja.unit_candidates("toukyou1", "inline")
    assert inline.selected == 0 and inline.public_size == 1
    assert inline.candidates == keyed.candidates
    kana_only = ja.unit_candidates("arigatou", "inline")  # no digit: kana identity
    assert kana_only.identity and kana_only.candidates == ("ありがとう",)
    for bad, mode in [("toukyou0", "inline"), ("toukyou9", "inline"),
                      ("toukyou1", "keyed"), ("xq", "keyed")]:
        with pytest.raises(LayoutError):
            ja.unit_candidates(bad, mode)


def test_unit_candidates_identity_surfaces() -> None:
    en = registry.surface("en", "en_identity").unit_candidates("hello", "keyed")
    assert (en.reading, en.candidates, en.identity, en.public_size) == (
        "hello", ("hello",), True, 1)
    es = registry.surface("es", "es_accent").unit_candidates("an1o", "keyed")
    assert (es.reading, es.candidates, es.public_size) == ("año", ("año",), 1)
    with pytest.raises(LayoutError):
        registry.surface("es", "es_accent").unit_candidates("1ano", "keyed")


# ------------------------------------------- fake second zh layout (tests)

def _fake_zh(layout: str = "zh_fake", extra_tables: tuple[str, ...] = ()) -> registry.Surface:
    real = registry.surface("zh", "zh_daqian")
    assert real is not None
    return dataclasses.replace(
        real,
        layout=layout,
        route_tail=("homophone:zh", f"keystroke:{layout}"),
        tables=real.tables + extra_tables,
    )


def _register(monkeypatch: pytest.MonkeyPatch, surface: registry.Surface) -> None:
    surfaces = dict(registry.SURFACES)
    surfaces[(surface.language, surface.layout)] = surface
    monkeypatch.setattr(registry, "SURFACES", MappingProxyType(surfaces))


def _relayout(key: dict[str, Any], layout: str, version: str = "1.1") -> dict[str, Any]:
    key = json.loads(json.dumps(key))
    key["keypath"] = version
    for segment in key["segments"]:
        if segment["language"] == "zh":
            segment["layout"] = layout
            segment["route"][-1] = f"keystroke:{layout}"
    return key


def test_a_second_zh_layout_is_a_registry_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    live = registry.layouts_for("zh")
    assert live[:3] == ("zh_daqian", "zh_pinyin", "ko_dubeolsik")
    _register(monkeypatch, _fake_zh())
    # the fake layout is last, after the live zh layouts (docs/10 §1.9)
    assert registry.layouts_for("zh") == (*live, "zh_fake")
    result = encode("你好", source_language="zh", layout="zh_fake")
    segment = result.key["segments"][0]
    assert (segment["layout"], segment["route"]) == (
        "zh_fake", ["homophone:zh", "keystroke:zh_fake"])
    assert result.ciphertext == "su3cl3"
    assert decode(result.ciphertext, result.key) == "你好"
    # the default layout is still the first row
    assert encode("你好", source_language="zh").key["segments"][0]["layout"] == "zh_daqian"


def test_a_1_0_key_may_not_use_a_non_v1_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    _register(monkeypatch, _fake_zh())
    key = _relayout(encode("你好", source_language="zh").key, "zh_fake")
    validate_key(key)
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        validate_key(dict(key, keypath="1.0"))
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        decode("su3cl3", dict(key, keypath="1.0"))


def test_edition_must_list_every_table_a_registered_surface_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§1.5(b) through the registry: a surface that reads a table the key's
    edition does not list is refused, naming the surface and the table."""
    _register(monkeypatch, _fake_zh(extra_tables=("zh_fake.tsv",)))
    key = _relayout(encode("你好", source_language="zh").key, "zh_fake")
    with pytest.raises(KeyValidationError, match=r"\(zh, zh_fake\).*zh_fake\.tsv"):
        decode("su3cl3", key)


# ------------------------------------------------ §2 tier-2 restriction

@pytest.mark.parametrize(
    ("source", "route"), [("en", "ja"), ("es", "zh"), ("en", "es"), ("en", "en")]
)
def test_free_mode_is_en_to_zh_daqian_only(source: str, route: str) -> None:
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello friend", source_language=source, route_language=route,
               translation_mode="free")


def test_free_mode_refused_on_another_zh_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    _register(monkeypatch, _fake_zh())
    assert encode("hello there", source_language="en", route_language="zh",
                  layout="zh_fake").ciphertext == "su3cl3s84xu3"
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", route_language="zh",
               layout="zh_fake", translation_mode="free")


def test_decode_refuses_a_tier2_record_off_zh_daqian(monkeypatch: pytest.MonkeyPatch) -> None:
    _register(monkeypatch, _fake_zh())
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    assert decode(free.ciphertext, free.key) == "hello there"
    moved = _relayout(free.key, "zh_fake")
    validate_key(moved)  # structurally a fine 1.1 key ...
    with pytest.raises(DecodeError, match=r"tier-2.*zh_daqian"):
        decode(free.ciphertext, moved)  # ... but tier 2 lives on zh_daqian only


def test_decode_refuses_a_tier2_record_on_a_pivot() -> None:
    lexical = encode("amigo", source_language="es", route_language="zh")
    word = lexical.key["segments"][0]["words"][0]
    word.pop("translations")
    word["translation"] = {"tier": 2, "engine": "mockmt-1", "patch": []}
    with pytest.raises(DecodeError, match="tier-2"):
        decode(lexical.ciphertext, lexical.key)


_HOP_FREE_MESSAGES = [
    ("かんじ", "ja", {}),
    ("漢字あ", "ja", {"selector_mode": "inline"}),
    ("canción", "es", {}),
    ("hello", "en", {}),
    ("你好", "zh", {}),  # zh_daqian, but not reached by the hop en>zh
]
_TIER2 = {"tier": 2, "engine": "mockmt-1", "patch": []}


@pytest.mark.parametrize("version", ["1.0", "1.1"])
@pytest.mark.parametrize("field", ["translation", "translations"])
@pytest.mark.parametrize(("text", "source", "kwargs"), _HOP_FREE_MESSAGES)
def test_decode_refuses_a_tier2_record_on_a_hop_free_segment(
    text: str, source: str, kwargs: dict[str, Any], field: str, version: str
) -> None:
    """§2: tier 2 lives only on (zh, zh_daqian) reached by the single hop
    en>zh, so a hop-free segment (whatever its layout) may not carry one."""
    result = encode(text, source_language=source, **kwargs)
    assert decode(result.ciphertext, result.key) == text
    key = json.loads(json.dumps(result.key))
    key["keypath"] = version
    word = next(w for w in key["segments"][0]["words"] if "units" in w)
    word[field] = dict(_TIER2) if field == "translation" else [dict(_TIER2)]
    validate_key(key)  # structurally fine; the §2 rule is decode's
    with pytest.raises(DecodeError, match=r"tier-2.*no hops"):
        decode(result.ciphertext, key)


@pytest.mark.parametrize("field", ["translation", "translations"])
@pytest.mark.parametrize(("text", "source", "kwargs"), _HOP_FREE_MESSAGES)
def test_decode_refuses_any_translation_record_on_a_hop_free_segment(
    text: str, source: str, kwargs: dict[str, Any], field: str
) -> None:
    """A hop-free segment has zero hops, so its words carry zero translation
    records (the same count rule as a translated segment's)."""
    result = encode(text, source_language=source, **kwargs)
    key = json.loads(json.dumps(result.key))
    word = next(w for w in key["segments"][0]["words"] if "units" in w)
    tier1 = {"tier": 1, "index": 0}
    word[field] = tier1 if field == "translation" else [tier1]
    with pytest.raises(DecodeError, match="1 translation records for 0 hops"):
        decode(result.ciphertext, key)


def test_no_shipped_or_frozen_key_has_a_translation_record_without_hops() -> None:
    """The rule above changes no shipped decode: no such key has one."""
    root = Path(__file__).resolve().parent.parent
    corpus = json.loads(
        (root / "tests" / "golden" / "keys-v1.0" / "corpus.json").read_text(encoding="utf-8")
    )
    keys = [case["key"] for case in corpus["cases"]] + [
        json.loads(p.read_text(encoding="utf-8")) for p in sorted(root.glob("puzzles/*/key.json"))
    ]
    assert len(keys) >= 102
    for key in keys:
        for segment in key["segments"]:
            hops, _tail = registry.split_route(segment["route"])
            if not hops:
                assert not any(
                    "translation" in w or "translations" in w for w in segment["words"]
                )


def test_a_1_0_key_may_not_route_through_a_non_v1_language() -> None:
    """§2: a "1.0" key uses only v1 languages, including every language a
    translate:a>b step names (not just the source and segment languages).
    ko and its en<->ko hops are registered at M9."""
    key = json.loads(json.dumps(
        encode("你好", source_language="zh", route_language="en").key
    ))
    key["segments"][0]["route"] = [
        "translate:zh>en", "translate:en>ko", "translate:ko>en", "keystroke:en_identity",
    ]
    validate_key(key)  # a 1.1 key may name any registered language
    key["keypath"] = "1.0"
    with pytest.raises(KeyValidationError, match=r"segments\[0\]\.route.*'ko'.*not a v1 language"):
        validate_key(key)
    # the v1-only routes of a 1.0 key stay valid
    validate_key(dict(encode("amigo", source_language="es", route_language="zh").key,
                      keypath="1.0"))


# ------------------------------------------------ encode API: layout knob

def test_encode_layout_kwarg_and_segment_field() -> None:
    default = encode("你好", source_language="zh")
    named = encode("你好", source_language="zh", layout="zh_daqian")
    assert (named.ciphertext, named.key) == (default.ciphertext, default.key)
    mixed = encode(
        "la canción del año",
        source_language="es",
        segments=[
            {"length": 10, "route": "es", "layout": "es_accent"},
            {"length": 8, "route": "zh", "layout": "zh_daqian"},
        ],
    )
    assert [s["layout"] for s in mixed.key["segments"]] == ["es_accent", "zh_daqian"]
    assert decode(mixed.ciphertext, mixed.key) == "la canción del año"


@pytest.mark.parametrize("layout", ["ja_romaji", "zh_fake", "ZH_PINYIN", "ZH_DAQIAN", "", 3])
def test_encode_rejects_a_layout_not_registered_for_the_language(layout: Any) -> None:
    with pytest.raises(EncodeError, match="not registered for language 'zh'"):
        encode("你好", source_language="zh", layout=layout)
    with pytest.raises(EncodeError, match="not registered for language 'zh'"):
        encode("你好", source_language="zh",
               segments=[{"length": 2, "route": "zh", "layout": layout}])


def test_encode_emits_key_format_1_1() -> None:
    assert encode("hello", source_language="en").key["keypath"] == "1.1"


def test_cli_layout_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    rc = main(["encode", "--source-lang", "zh", "--layout", "zh_daqian",
               "--out", str(key_file), "你好"])
    assert rc == 0
    assert capsys.readouterr().out.splitlines()[0] == "su3cl3"
    assert json.loads(key_file.read_text(encoding="utf-8"))["segments"][0]["layout"] == "zh_daqian"

    rc = main(["encode", "--source-lang", "zh", "--layout", "ja_romaji",
               "--out", str(key_file), "你好"])
    assert rc == 1
    assert re.search(r"not registered for language 'zh'", capsys.readouterr().err)

    rc = main(["encode", "--source-lang", "zh", "--layout", "zh_daqian",
               "--segments", '[{"length":2,"route":"zh"}]', "--out", str(key_file), "你好"])
    assert rc == 2
    assert "--segments" in capsys.readouterr().err


def _spec_union() -> set[str]:
    """docs/10 §3.3's union: `a`–`z`; the capitals; `0`–`9`; the listed
    punctuation (62 symbols)."""
    spec = (Path(__file__).resolve().parent.parent / "docs" / "10-v3-spec.md").read_text(
        encoding="utf-8")
    para = " ".join(spec.split("### 3.3 Alphabets", 1)[1].split("**Shell characters", 1)[0].split())
    listed = para.split("symbols: ", 1)[1].split(". Added:", 1)[0]
    out: set[str] = set()
    for part in listed.split("; "):
        spans = re.findall(r"`` (.) ``|`([^`]+)`", part)
        codes = [single or other for single, other in spans]
        if "–" in part:
            first, last = codes
            out.update(chr(c) for c in range(ord(first), ord(last) + 1))
        else:
            out.update(" ".join(codes).split())
    return out


def test_the_s3_3_union_is_the_live_union() -> None:
    """docs/10 §3.3 (with Amendment A, §1.5): the union of every registered
    alphabet is §3.3's 62 symbols; `:` arrives with Greek (M17)."""
    union = set().union(*(s.alphabet for s in registry.SURFACES.values()))
    spec = _spec_union()
    assert len(spec) == 62 and "\\" in spec and " " not in spec
    later = set() if ("el", "el_greek") in registry.SURFACES else {":"}
    assert union == spec - later
    assert len(union) == 62 - len(later)
