"""M13 acceptance (docs/10 §3.4, §4.1-§4.2, §2.1, §10): the (zh, zh_cangjie)
and (zh, zh_quick) surfaces end to end.

- Registry: appended after the v2.0 surfaces (ordinals 8, 9) and layouts,
  route tails `shape:<layout>`, `keystroke:<layout>`, alphabet a-y, keyed
  only, reading chars, phrases and zh_cangjie.tsv (§1.3, §3.1).
- The §4.1-§4.2 goldens (tests/golden/vectors_zh_cangjie.json): keys, unit
  lens, indices, set sizes, unit-boundary parse counts, and the four
  compatibility-ideograph pairs.
- Exhaustive: every (code, index) pair re-encodes to itself through
  `encode`, except those four, which re-encode to their NFC twins; no
  keystroke contains `z` or a digit.
- §3.4: zh's text domain and segmentation, tier 3 at word granularity for
  uncoded characters (ㄅ, 〇, 𢔶), the zh round-trip corpus on both
  surfaces, every hop into zh unchanged (index equality with Dàqiān's
  chain records), ko→en→zh onto zh_cangjie, a Dàqiān + Cangjie + Quick
  message; free mode and the bopomofo `readings` option raise.
- §2.1: a hand-set `inline` key on either surface raises
  KeyValidationError, while the v2.0 surfaces keep ignoring the mode.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import test_walk_roundtrip_en as en_rt
import test_walk_roundtrip_zh as zh_rt
from keypath import registry
from keypath.editions import edition_tables, known_editions
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keyspec import dumps_key, loads_key, validate_key
from keypath.lookup import lookup, render
from keypath.normalize import normalize
from keypath.tables import tables_sha256, zh_cangjie, zh_quick
from keypath.walk import decode, encode
from v2_snapshot import V2_CHALLENGES, V2_LAYOUTS, V2_SURFACES

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_zh_cangjie.json").read_text(encoding="utf-8")
)
VECTORS = GOLDEN["vectors"]
LAYOUTS = ("zh_cangjie", "zh_quick")
SHAPE_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxy")
MAX_LETTERS = {"zh_cangjie": 5, "zh_quick": 2}


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _chunks(ciphertext: str, key: dict[str, Any]) -> list[str]:
    out, pos = [], 0
    for unit in _units(key):
        out.append(ciphertext[pos : pos + unit["len"]])
        pos += unit["len"]
    return out


def _table(layout: str) -> Any:
    return zh_cangjie() if layout == "zh_cangjie" else zh_quick()


@pytest.fixture(scope="module")
def analysis() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "analysis_for_cangjie", ROOT / "scripts" / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ================================================================ registry

def test_registered_after_the_v2_surfaces() -> None:
    """§1.3: (zh, zh_cangjie) and (zh, zh_quick) are surface ordinals 8 and 9,
    their layouts follow the seven v2.0 layouts, zh's default is unchanged."""
    surfaces = tuple(registry.SURFACES)
    assert surfaces[: len(V2_SURFACES)] == V2_SURFACES
    assert surfaces[8:10] == (("zh", "zh_cangjie"), ("zh", "zh_quick"))
    assert registry.surface_ordinal("zh", "zh_cangjie") == 8
    assert registry.surface_ordinal("zh", "zh_quick") == 9
    assert registry.surface_ordinal("zh", "zh_daqian") == 0
    assert registry.surface_ordinal("zh", "nope") is None
    assert registry.registered_layouts()[len(V2_LAYOUTS) : len(V2_LAYOUTS) + 2] == LAYOUTS
    assert tuple(registry.LAYOUTS)[len(V2_LAYOUTS) : len(V2_LAYOUTS) + 2] == LAYOUTS
    assert registry.layouts_for("zh")[:5] == (
        "zh_daqian", "zh_pinyin", "ko_dubeolsik", "zh_cangjie", "zh_quick")
    assert registry.LANGUAGES["zh"].default_layout == "zh_daqian"
    registry.check_registry()


@pytest.mark.parametrize("layout", LAYOUTS)
def test_surface_declarations(layout: str) -> None:
    """§3.1's rows 8 and 9."""
    surface = registry.SURFACES[("zh", layout)]
    assert surface.route_tail == (f"shape:{layout}", f"keystroke:{layout}")
    assert surface.alphabet == SHAPE_ALPHABET
    assert surface.tables == ("zh_chars.tsv", "zh_phrases.tsv", "zh_cangjie.tsv")
    assert surface.homophone_layer is True
    assert surface.selector_modes == ("keyed",)
    assert surface.units is not None and surface.romanize is not None
    assert surface.gloss is not None
    assert registry.layout_info(layout) is not None


# ================================================================= goldens

@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("vec", VECTORS, ids=[v["plaintext"] for v in VECTORS])
def test_golden_vectors(vec: dict[str, Any], layout: str) -> None:
    want = vec[layout]
    result = encode(vec["plaintext"], source_language="zh", layout=layout)
    assert result.ciphertext == want["ciphertext"]
    assert [u["len"] for u in _units(result.key)] == want["unit_lens"]
    if want["homophone_indices"] is not None:
        assert [u["homophone_index"] for u in _units(result.key)] == want["homophone_indices"]
    surface = registry.SURFACES[("zh", layout)]
    parsed = [surface.unit_candidates(c, "keyed") for c in _chunks(result.ciphertext, result.key)]
    if want["set_sizes"] is not None:
        assert [len(p.candidates) for p in parsed] == want["set_sizes"]
    if "candidates" in want:
        assert [list(p.candidates) for p in parsed] == want["candidates"]
    assert [p.reading for p in parsed] == _chunks(result.ciphertext, result.key)
    [segment] = result.key["segments"]
    assert segment["route"] == [f"shape:{layout}", f"keystroke:{layout}"]
    assert (segment["language"], segment["layout"]) == ("zh", layout)
    assert result.leakage == 0.0
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == vec["plaintext"]


def test_the_golden_file_is_the_spec_table() -> None:
    by_text = {v["plaintext"]: v for v in VECTORS}
    assert len(by_text) == 14
    assert by_text["學而時習之"]["zh_cangjie"]["ciphertext"] == "hbndmbllagdismhaino"
    assert len(by_text["學而時習之"]["zh_cangjie"]["ciphertext"]) == 19
    assert by_text["龍"]["zh_quick"] == {
        "ciphertext": "yp", "unit_lens": [2], "homophone_indices": [3], "set_sizes": [46]}


@pytest.mark.parametrize("row", GOLDEN["unit_parses"], ids=[r["plaintext"] for r in GOLDEN["unit_parses"]])
def test_unit_boundary_parses(row: dict[str, Any], analysis: ModuleType) -> None:
    """§4.2: the unit-boundary parse counts (analysis `unit_parses`)."""
    for layout in LAYOUTS:
        result = encode(row["plaintext"], source_language="zh", layout=layout)
        surface = registry.SURFACES[("zh", layout)]
        assert analysis.unit_parses(surface, result.ciphertext, "keyed") == row[layout], layout


@pytest.mark.parametrize("row", GOLDEN["compatibility_ideographs"],
                         ids=[f"U+{ord(r['char']):04X}" for r in GOLDEN["compatibility_ideographs"]])
def test_compatibility_ideographs(row: dict[str, Any]) -> None:
    """§4.1: U+FA0C and U+FA0D rank in the lists (their own pairs decode to
    them), but encode applies NFC, so each re-encodes as its NFC twin."""
    char, twin = row["char"], row["nfc"]
    assert unicodedata.normalize("NFC", char) == twin != char
    for layout in LAYOUTS:
        want = row[layout]
        surface = registry.SURFACES[("zh", layout)]
        candidates = _table(layout).candidates_by_code[want["code"]]
        assert candidates[want["index"]] == char
        assert candidates[want["nfc_index"]] == twin
        unit = {"len": len(want["code"]), "homophone_index": want["index"]}
        assert surface.decode_unit(want["code"], unit, "keyed") == char
        for text in (char, twin):
            result = encode(text, source_language="zh", layout=layout)
            assert result.ciphertext == want["code"]
            assert _units(result.key) == [
                {"len": len(want["code"]), "homophone_index": want["nfc_index"]}]
            assert decode(result.ciphertext, result.key) == twin
    # the §4.1 ranking facts
    assert zh_cangjie().candidates_by_code["grhne"][:2] == ("嗀", "嗀")
    assert zh_cangjie().candidates_by_code["mu"][:2] == ("兀", "兀")


# =========================================================== exhaustive

@pytest.mark.parametrize("layout", LAYOUTS)
def test_every_code_index_pair_re_encodes_to_itself(layout: str) -> None:
    """§10 M13: every (code, index) pair of units() decodes to its
    character, and `encode` of that character types the same pair — except
    the four compatibility-ideograph pairs, which re-encode to their NFC
    twins (pinned in test_compatibility_ideographs)."""
    surface = registry.SURFACES[("zh", layout)]
    assert surface.units is not None
    compat = {(r[layout]["code"], r[layout]["index"]): r for r in GOLDEN["compatibility_ideographs"]}
    seen = 0
    exceptions = []
    shape = f"[a-y]{{1,{MAX_LETTERS[layout]}}}"
    for keys, index, char in surface.units():
        assert re.fullmatch(shape, keys), keys
        assert index is not None
        result = encode(char, source_language="zh", layout=layout)
        got = (result.ciphertext, _units(result.key))
        if (keys, index) in compat:
            exceptions.append((keys, index))
            twin = compat[(keys, index)]
            assert got == (keys, [{"len": len(keys),
                                   "homophone_index": twin[layout]["nfc_index"]}])
        else:
            assert got == (keys, [{"len": len(keys), "homophone_index": index}]), char
        seen += 1
    assert seen == 18_687
    assert sorted(exceptions) == sorted(compat)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_no_keystroke_contains_z_or_a_digit(layout: str) -> None:
    surface = registry.SURFACES[("zh", layout)]
    assert surface.units is not None
    keys = {k for k, _index, _char in surface.units()}
    assert not any(set(k) & set("z0123456789") for k in keys)
    assert not {c for c in surface.alphabet if c == "z" or c.isdigit()}


# ================================================================ §3.4

@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("text", ["ㄅ", "〇", "\U00022536", "你ㄅ好", "〇〇七", "明〇"])
def test_uncoded_characters_round_trip_as_tier_3(text: str, layout: str) -> None:
    """ㄅ, 〇 and 𢔶 are in zh_chars.tsv but have no kCangjie value."""
    for char in "ㄅ〇\U00022536":
        assert char not in zh_cangjie().code_by_char
    result = encode(text, source_language="zh", layout=layout)
    assert decode(result.ciphertext, result.key) == text
    literals = "".join(w["literal"]["text"] for s in result.key["segments"]
                       for w in s["words"] if "literal" in w)
    assert literals == "".join(c for c in text if c not in zh_cangjie().code_by_char)
    assert set(result.ciphertext) <= SHAPE_ALPHABET


@pytest.mark.parametrize("layout", LAYOUTS)
def test_tier_3_is_at_word_granularity(layout: str) -> None:
    """§3.4: a word containing a character with no unit is one literal,
    even when its other characters have codes (Dàqiān encodes 〇)."""
    words = ["你〇", "好"]
    result = encode("你〇好", source_language="zh", layout=layout, zh_words=words)
    [segment] = result.key["segments"]
    assert segment["words"][0] == {"literal": {"tier": 3, "text": "你〇"}}
    assert "units" in segment["words"][1]
    assert decode(result.ciphertext, result.key) == "你〇好"
    daqian = encode("你〇好", source_language="zh", zh_words=words)
    assert all("units" in w for w in daqian.key["segments"][0]["words"])


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("text", zh_rt.corpus() + zh_rt.OOV_CASES)
def test_zh_round_trip_corpus(text: str, layout: str) -> None:
    result = encode(text, source_language="zh", layout=layout)
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, "zh")
    assert set(result.ciphertext) <= SHAPE_ALPHABET


@pytest.mark.parametrize("layout", LAYOUTS)
def test_segmentation_options_and_words_equal_daqian(layout: str) -> None:
    """zh's text domain: the same words and literals as Dàqiān for greedy,
    lattice and explicit splits (where every character has a code)."""
    for kwargs in ({}, {"zh_segmentation": "lattice"}, {"zh_words": ["中華", "民國"]}):
        text = "中華民國" if "zh_words" in kwargs else "我們是好朋友價格是100"
        mine = encode(text, source_language="zh", layout=layout, **kwargs)
        daqian = encode(text, source_language="zh", **kwargs)

        def shape(key: dict[str, Any]) -> list[Any]:
            return [("units", len(w["units"])) if "units" in w else w["literal"]
                    for w in key["segments"][0]["words"]]

        assert shape(mine.key) == shape(daqian.key), kwargs
        assert decode(mine.ciphertext, mine.key) == text


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("text", en_rt.CORPUS)
def test_en_to_zh_chains_equal_daqian(text: str, layout: str) -> None:
    """§3.4: every hop into zh works unchanged: an en→zh key onto a shape
    surface has exactly Dàqiān's words and translation records (an
    unencodable target falls through as _encode_chain does)."""
    mine = encode(text, source_language="en", route_language="zh", layout=layout)
    daqian = encode(text, source_language="en", route_language="zh")
    strip = lambda key: [{k: v for k, v in w.items() if k != "units"}  # noqa: E731
                         | ({"n": len(w["units"])} if "units" in w else {})
                         for s in key["segments"] for w in s["words"]]
    assert strip(mine.key) == strip(daqian.key)
    assert all(s["route"][:1] == ["translate:en>zh"] for s in mine.key["segments"])
    assert decode(mine.ciphertext, mine.key) == normalize(text, "en")


@pytest.mark.parametrize("layout", LAYOUTS)
def test_ko_en_zh_onto_the_shape_surface(layout: str) -> None:
    """§10 M13: ko→en→zh onto zh_cangjie round-trips (and onto Quick)."""
    text = "친구 학교 음악 세계"
    result = encode(text, source_language="ko", route_language="zh", layout=layout)
    [segment] = result.key["segments"]
    assert segment["route"] == ["translate:ko>en", "translate:en>zh",
                                f"shape:{layout}", f"keystroke:{layout}"]
    crossed = [w for w in segment["words"] if "translations" in w]
    assert len(crossed) >= 3
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == text


def test_a_daqian_cangjie_quick_message_round_trips() -> None:
    """§10 M13: one message, three zh keyboards (plus a tier-3 tail)."""
    text = "你好中國歡迎家倉頡植物學〇"
    segments = [
        {"length": 4, "route": "zh", "layout": "zh_daqian"},
        {"length": 3, "route": "zh", "layout": "zh_cangjie"},
        {"length": 2, "route": "zh", "layout": "zh_quick"},
        {"length": 3, "route": "zh", "layout": "zh_cangjie", "zh_segmentation": "lattice"},
        {"length": 1, "route": "zh", "layout": "zh_quick"},
    ]
    result = encode(text, source_language="zh", segments=segments)
    assert [s["layout"] for s in result.key["segments"]] == [
        "zh_daqian", "zh_cangjie", "zh_quick", "zh_cangjie", "zh_quick"]
    assert result.ciphertext.startswith("su3cl3") and "tgnoyhvljmso" in result.ciphertext
    assert "orgc" in result.ciphertext
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == text
    en = encode("welcome home", source_language="en", segments=[
        {"length": 7, "route": "zh", "layout": "zh_cangjie"},
        {"length": 5, "route": "zh", "layout": "zh_quick"},
    ])
    assert decode(en.ciphertext, en.key) == "welcome home"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_free_mode_raises(layout: str) -> None:
    with pytest.raises(EncodeError, match="free translation mode"):
        encode("i love the world", source_language="en", route_language="zh",
               layout=layout, translation_mode="free")


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_readings_option_raises(layout: str) -> None:
    with pytest.raises(EncodeError, match="readings"):
        encode("好", source_language="zh", layout=layout, readings=["ㄏㄠˇ"])


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_tier_2_record_does_not_decode(layout: str) -> None:
    free = encode("i love the world", source_language="en", route_language="zh",
                  translation_mode="free")
    moved = copy.deepcopy(free.key)
    moved["segments"][0]["layout"] = layout
    moved["segments"][0]["route"] = ["translate:en>zh", f"shape:{layout}",
                                     f"keystroke:{layout}"]
    with pytest.raises(DecodeError, match="tier-2"):
        decode(free.ciphertext, moved)


# ============================================================ §2.1 selector

@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_hand_set_inline_key_raises(layout: str) -> None:
    """§2.1: on a surface first registered in v2.1+ a selector_mode outside
    its modes fails validate_key, so decode, loads_key and dumps_key raise."""
    result = encode("你好", source_language="zh", layout=layout)
    inline = copy.deepcopy(result.key)
    inline["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="selector_mode"):
        validate_key(inline)
    with pytest.raises(KeyValidationError):
        decode(result.ciphertext, inline)
    with pytest.raises(KeyValidationError):
        loads_key(json.dumps(inline))
    with pytest.raises(KeyValidationError):
        dumps_key(inline)
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("你好", source_language="zh", layout=layout, selector_mode="inline")


def test_the_v2_surfaces_keep_ignoring_the_mode() -> None:
    """§2.1: surfaces registered through v2.0 keep their v2.0 behaviour —
    an inline key on a keyed-only v2.0 surface validates and decodes as
    before, so no shipped key or golden changes."""
    for layout in ("zh_daqian", "zh_pinyin", "ko_dubeolsik"):
        result = encode("你好", source_language="zh", layout=layout)
        inline = copy.deepcopy(result.key)
        inline["segments"][0]["selector_mode"] = "inline"
        validate_key(inline)
        assert decode(result.ciphertext, inline) == "你好"
    for pair in V2_SURFACES:
        assert registry.surface_ordinal(*pair) < registry.STRICT_SELECTOR_ORDINAL


def test_every_shipped_key_names_only_v2_surfaces_and_still_validates() -> None:
    """The check cannot reach a key shipped before it: every challenge key of
    the v2.0 pack, golden key and frozen-corpus key names only ordinals 0-7
    and validates.  Challenges added later (M18, docs/10 §1.9) are minted
    under the check and must validate too."""
    for path in sorted((ROOT / "puzzles").glob("challenge-*/key.json")):
        validate_key(json.loads(path.read_text(encoding="utf-8")))
    keys: list[tuple[str, dict[str, Any]]] = []
    for name in V2_CHALLENGES:
        path = ROOT / "puzzles" / name / "key.json"
        keys.append((str(path), json.loads(path.read_text(encoding="utf-8"))))
    for path in sorted((ROOT / "tests" / "golden").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("key"), dict):
            keys.append((str(path), data["key"]))
        if isinstance(data, dict) and "segments" in data and "keypath" in data:
            keys.append((str(path), data))
    corpus = json.loads((ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json")
                        .read_text(encoding="utf-8"))
    for case in corpus["cases"]:
        keys.append((case["id"], case["key"]))
    assert len(keys) >= 106
    for where, key in keys:
        validate_key(key)
        for segment in key["segments"]:
            ordinal = registry.surface_ordinal(segment["language"], segment["layout"])
            assert ordinal is not None and ordinal < registry.STRICT_SELECTOR_ORDINAL, where


# ============================================================ editions

@pytest.mark.parametrize("layout", LAYOUTS)
def test_an_older_edition_cannot_carry_the_surface(layout: str) -> None:
    """07 §1.5(b): a key naming a v2.0 (or earlier) edition, which does not
    list zh_cangjie.tsv, is refused.  (The editions from v2.1 on list it;
    once VERSIONS.md moved past v2.2 they are no longer the current one.)"""
    result = encode("你好", source_language="zh", layout=layout)
    older = [sha for sha in known_editions() if "zh_cangjie.tsv" not in edition_tables(sha)]
    assert len(older) >= 4 and tables_sha256() not in older  # v1.0, v1.2, v1.3, v1.4
    for sha in older:
        stale = dict(result.key, tables_sha256=sha)
        with pytest.raises(KeyValidationError, match="zh_cangjie.tsv"):
            decode(result.ciphertext, stale)


# ============================================================== lookup

def test_lookup_reading_line_and_candidates() -> None:
    """§8.2: the generic reading line, `reading: ab / 日月`, and the lists."""
    report = lookup(["ab", "tgno", "ykhaf", "zz"], "zh_cangjie")
    entries = [c["surfaces"][0] for c in report["chunks"]]
    assert (entries[0]["reading"], entries[0]["romanized"]) == ("ab", "日月")
    assert [(i["rank"], i["candidate"]) for i in entries[1]["candidates"]] == [
        (0, "歡"), (1, "莰"), (2, "羑")]
    assert entries[2]["size"] == 6
    assert not entries[3]["well_formed"]
    text = render(report)
    assert "reading: ab / 日月" in text and "0:歡 1:莰 2:羑" in text
    quick = lookup(["of"], "zh_quick")["chunks"][0]["surfaces"][0]
    assert quick["size"] == 62 and quick["candidates"][0]["candidate"] == "你"
    assert quick["romanized"] == "人火"


def test_the_s8_2_lookup_goldens_from_the_cli(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.2: `--layout zh_cangjie tgno` → 3 candidates `0:歡 1:莰 2:羑`;
    `ykhaf` → 6; `--layout zh_quick of` → 62, `0:你`; `lookup tgno` exits 2."""
    from keypath.cli import main

    assert main(["lookup", "--layout", "zh_cangjie", "tgno"]) == 0
    assert capsys.readouterr().out == (
        "tgno · (zh, zh_cangjie) · well-formed: yes\n"
        "  reading: tgno / 廿土弓人\n"
        "  candidates: 3\n"
        "  0:歡 1:莰 2:羑\n")
    assert main(["lookup", "--layout", "zh_cangjie", "ykhaf"]) == 0
    out = capsys.readouterr().out
    assert "  reading: ykhaf / 卜大竹日火\n  candidates: 6\n" in out
    assert "0:鵁 1:鷟 2:鳼 3:鸆 4:鴍 5:鵺" in out
    assert main(["lookup", "--layout", "zh_quick", "of"]) == 0
    out = capsys.readouterr().out
    assert "  reading: of / 人火\n  candidates: 62\n  0:你 1:無 " in out
    with pytest.raises(SystemExit) as exc:
        main(["lookup", "tgno"])
    assert exc.value.code == 2
    assert "--layout" in capsys.readouterr().err


@pytest.mark.parametrize("layout", LAYOUTS)
def test_lookup_gloss_uses_cc_cedict(layout: str) -> None:
    """§8.2: `--gloss` on a shape surface is CC-CEDICT, as on Dàqiān."""
    from keypath.tables import cedict

    [entry] = lookup(["ab"], layout, gloss=True, top=1)["chunks"][0]["surfaces"]
    assert entry["gloss_source"] is True
    assert entry["candidates"][0]["candidate"] == "明"
    assert tuple(entry["candidates"][0]["gloss"]) == cedict().glosses_by_trad["明"]
    assert registry.SURFACES[("zh", layout)].gloss is registry.SURFACES[("zh", "zh_daqian")].gloss


# ============================================================== analyze

def _x_units(layout: str, text: str) -> tuple[list[str], list[dict[str, Any]], str]:
    from keypath.analyze import analyze, render as render_analysis

    result = encode(text, source_language="zh", layout=layout)
    report = analyze(result.key, result.ciphertext)
    [segment] = report["segments"]
    return _chunks(result.ciphertext, result.key), segment["x_codes"], render_analysis(report)


def test_analyze_flags_codes_containing_x() -> None:
    """§8.2: analyze flags every Cangjie or Quick unit whose code contains
    `x` (the codes that differ most across Cangjie generations).  The code
    is the unit's own: 與 is `hxyc` on Cangjie but `hc` on Quick."""
    chunks, flagged, text = _x_units("zh_cangjie", "我與你齊身")
    assert chunks == ["hqi", "hxyc", "onf", "yx", "hxh"]
    assert flagged == [{"unit": 1, "chunk": "hxyc"}, {"unit": 3, "chunk": "yx"},
                       {"unit": 4, "chunk": "hxh"}]
    assert ("  unit 1 'hxyc': code contains x (難), the kind of code that differs most "
            "across Cangjie generations\n") in text
    chunks, flagged, text = _x_units("zh_quick", "我與你齊身")
    assert chunks == ["hi", "hc", "of", "yx", "hh"]
    assert flagged == [{"unit": 3, "chunk": "yx"}]
    assert text.count("code contains x") == 1


@pytest.mark.parametrize("layout", LAYOUTS)
def test_analyze_flags_exactly_the_x_units_on_the_zh_corpus(layout: str) -> None:
    flagged_any = False
    for text in zh_rt.corpus() + ["我與你齊身兒"]:
        chunks, flagged, _render = _x_units(layout, text)
        assert flagged == [{"unit": i, "chunk": c} for i, c in enumerate(chunks) if "x" in c]
        flagged_any |= bool(flagged)
    assert flagged_any


def test_analyze_flags_nothing_off_the_shape_layers() -> None:
    """Dàqiān types ㄌ on `x`, en types x itself: neither is a code."""
    from keypath.analyze import analyze

    for text, source, layout in (("來了", "zh", "zh_daqian"), ("xray box", "en", "en_identity")):
        result = encode(text, source_language=source, layout=layout)
        assert "x" in result.ciphertext
        report = analyze(result.key, result.ciphertext)
        assert all(seg["x_codes"] == [] for seg in report["segments"])
    key_only = analyze(encode("與", source_language="zh", layout="zh_cangjie").key)
    assert "x_codes" not in key_only["segments"][0]  # needs the ciphertext
