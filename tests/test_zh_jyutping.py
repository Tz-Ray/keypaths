"""M16 acceptance, Jyutping (docs/10 §4.4, §3.1, §3.4, §2.1, §8.2, §10 M16
"Jyutping"): the (zh, zh_jyutping) surface end to end.

- Registry (§1.3): surface ordinal 13, the second M16 append, right after
  (zh, zh_eten); its layout after zh_eten's; zh's default is still Dàqiān.
  Route tail `homophone:zh_jyutping`, `keystroke:zh_jyutping`; keyed only;
  alphabet a-z 1-6; chars, phrases and zh_jyutping.tsv.
- The §4.4 goldens (tests/golden/vectors_zh_jyutping.json, equal to the
  spec's paragraph): keys, unit lens, indices, set sizes; every unit matches
  ^[a-z]{1,6}[1-6]$; units are self-delimiting (one unit-boundary parse).
- The pun facts: `hou2` is 0:侯 of 21 on Pinyin and 0:好 of 2 on Jyutping;
  詩 is si1 (#7 of 68) only on Jyutping (Pinyin shi1, #3 of 39); `nei5` is
  not well-formed on Pinyin.
- `analyze` reports 14 for nei5, 69 for zung1, 113 for jyu4; lookup's
  reading line is the syllable alone.
- §3.4: zh's text domain; a word with a character that has no reading is
  one tier-3 literal; the zh round-trip corpus round-trips; every hop into
  zh works (an unencodable target falls through); a Pinyin + Jyutping +
  Cangjie message over one text round-trips; the `readings` option and
  free mode raise.  §2.1: a hand-set inline key fails validate_key (and
  kp1 refuses it).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import test_walk_roundtrip_en as en_rt
import test_walk_roundtrip_zh as zh_rt
from keypath import registry
from keypath.analyze import analyze
from keypath.cli import main
from keypath.editions import edition_tables, known_editions
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keycodec import pack, payload, text, unpack
from keypath.keyspec import dumps_key, loads_key, validate_key
from keypath.lookup import lookup, render
from keypath.normalize import normalize
from keypath.tables import cedict, tables_sha256, zh_jyutping
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "10-v3-spec.md"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_zh_jyutping.json").read_text(encoding="utf-8")
)
VECTORS = GOLDEN["vectors"]
TAIL = ["homophone:zh_jyutping", "keystroke:zh_jyutping"]
ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz123456")
UNIT = re.compile(r"[a-z]{1,6}[1-6]")


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _chunks(ciphertext: str, key: dict[str, Any]) -> list[str]:
    out, pos = [], 0
    for unit in _units(key):
        out.append(ciphertext[pos : pos + unit["len"]])
        pos += unit["len"]
    return out


def _jyutping_chunks(ciphertext: str, key: dict[str, Any]) -> list[str]:
    """The chunks of the zh_jyutping segments' units only."""
    out, pos = [], 0
    for segment in key["segments"]:
        for word in segment["words"]:
            for unit in word.get("units", []):
                if segment["layout"] == "zh_jyutping":
                    out.append(ciphertext[pos : pos + unit["len"]])
                pos += unit["len"]
    return out


@pytest.fixture(scope="module")
def analysis() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "analysis_for_jyutping", ROOT / "scripts" / "analysis.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ================================================================ registry

def test_registered_as_the_second_m16_append() -> None:
    """§1.3: (zh, zh_jyutping) is appended after (zh, zh_eten), ordinal 13;
    its layout after zh_eten's."""
    surfaces = tuple(registry.SURFACES)
    assert surfaces[12:14] == (("zh", "zh_eten"), ("zh", "zh_jyutping"))
    assert registry.surface_ordinal("zh", "zh_jyutping") == 13
    assert registry.surface_ordinal("zh", "zh_jyutping") >= registry.STRICT_SELECTOR_ORDINAL
    layouts = registry.registered_layouts()
    assert layouts[layouts.index("zh_eten") + 1] == "zh_jyutping"
    assert tuple(registry.LAYOUTS)[layouts.index("zh_jyutping")] == "zh_jyutping"
    assert registry.layouts_for("zh")[0] == "zh_daqian"
    assert registry.layouts_for("zh")[6] == "zh_jyutping"
    assert registry.LANGUAGES["zh"].default_layout == "zh_daqian"
    registry.check_registry()


def test_surface_declarations() -> None:
    """§3.1's Jyutping row: chars, phrases and zh_jyutping.tsv; index; keyed;
    a-z 1-6; the reading line is the syllable, no romanization (§8.2)."""
    surface = registry.SURFACES[("zh", "zh_jyutping")]
    assert surface.route_tail == tuple(TAIL)
    assert surface.alphabet == ALPHABET
    assert surface.tables == ("zh_chars.tsv", "zh_phrases.tsv", "zh_jyutping.tsv")
    assert surface.homophone_layer is True
    assert surface.selector_modes == ("keyed",)
    assert surface.units is not None and surface.romanize is None
    assert surface.gloss is registry.SURFACES[("zh", "zh_daqian")].gloss  # CC-CEDICT


# ================================================================= goldens

def _spec_goldens() -> list[dict[str, Any]]:
    """§4.4's **Goldens** paragraph: text `keys` [lens] [indices] (sizes)."""
    section = SPEC.read_text(encoding="utf-8").split("### 4.4 Cantonese Jyutping", 1)[1]
    para = " ".join(section.split("**Goldens**", 1)[1].split("**The pun")[0].split())
    rows = []
    for m in re.finditer(r"(\S+) `([^`]+)` \[([\d,]+)\] \[([\d,]+)\](?: \(([\d,]+)\))?", para):
        rows.append({
            "plaintext": m.group(1), "ciphertext": m.group(2),
            "unit_lens": [int(x) for x in m.group(3).split(",")],
            "homophone_indices": [int(x) for x in m.group(4).split(",")],
            "set_sizes": [int(x) for x in m.group(5).split(",")] if m.group(5) else None,
        })
    return rows


def test_the_golden_file_is_the_spec_paragraph() -> None:
    spec = _spec_goldens()
    assert [r["plaintext"] for r in spec] == [
        "你好", "香港", "銀行", "廣東話", "中文", "倉頡", "我愛你", "歡迎家"]
    assert VECTORS == spec


@pytest.mark.parametrize("vec", VECTORS, ids=[v["plaintext"] for v in VECTORS])
def test_golden_encode_and_decode(vec: dict[str, Any], analysis: ModuleType) -> None:
    result = encode(vec["plaintext"], source_language="zh", layout="zh_jyutping")
    assert result.ciphertext == vec["ciphertext"]
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"]
    assert [u["homophone_index"] for u in _units(result.key)] == vec["homophone_indices"]
    surface = registry.SURFACES[("zh", "zh_jyutping")]
    chunks = _chunks(result.ciphertext, result.key)
    parsed = [surface.unit_candidates(c, "keyed") for c in chunks]
    if vec["set_sizes"] is not None:
        assert [len(p.candidates) for p in parsed] == vec["set_sizes"]
    assert [p.reading for p in parsed] == chunks                # the reading as written
    assert [p.candidates[i] for p, i in zip(parsed, vec["homophone_indices"])] == list(
        vec["plaintext"])
    [segment] = result.key["segments"]
    assert segment["route"] == TAIL
    assert (segment["language"], segment["layout"], segment["selector_mode"]) == (
        "zh", "zh_jyutping", "keyed")
    assert result.leakage == 0.0
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == vec["plaintext"]
    # self-delimiting: one unit-boundary parse, so 0 unit-boundary bits
    assert analysis.unit_parses(surface, result.ciphertext, "keyed") == 1


def test_one_reading_per_character() -> None:
    """§4.4: 行 = hang4, so 銀行 is ngan4hang4 (never the word reading
    hong4); 話 = waa6."""
    assert encode("行", source_language="zh", layout="zh_jyutping").ciphertext == "hang4"
    assert encode("話", source_language="zh", layout="zh_jyutping").ciphertext == "waa6"
    assert encode("銀行", source_language="zh", layout="zh_jyutping").ciphertext == "ngan4hang4"


# ================================================================ the puns

@pytest.mark.parametrize("pun", GOLDEN["puns"], ids=[p["chunk"] for p in GOLDEN["puns"]])
def test_the_pun_facts(pun: dict[str, Any]) -> None:
    """§4.4 "The pun (tested)"."""
    for layout in ("zh_pinyin", "zh_jyutping"):
        [entry] = lookup([pun["chunk"]], layout, top=200)["chunks"][0]["surfaces"]
        want = pun[layout]
        if want is None:
            assert not entry["well_formed"], (layout, pun["chunk"])
            continue
        assert entry["well_formed"], (layout, pun["chunk"])
        candidates = [c["candidate"] for c in entry["candidates"]]
        assert (candidates[0], entry["size"]) == (want["rank0"], want["count"]), layout
        index = candidates.index(pun["char"]) if pun["char"] in candidates else None
        assert index == want["index"], layout


def test_the_pun_as_the_spec_states_it() -> None:
    """`hou2` is `0:侯` of 21 on Pinyin and `0:好` of 2 on Jyutping; 詩 is
    `si1` (#7 of 68) only on Jyutping (Pinyin `shi1`, #3 of 39); `nei5` is
    not well-formed on Pinyin; `si1` is no pun: 司 is rank 0 on both."""
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    assert ("`hou2` is `0:侯` of 21 on Pinyin and `0:好` of 2 on Jyutping; 詩 is `si1` (#7 of "
            "68) only on Jyutping (Pinyin `shi1`, #3 of 39); `nei5` is not well-formed on "
            "Pinyin. (`si1` is no pun: 司 is rank 0 on both.)") in spec
    by = {p["chunk"]: p for p in GOLDEN["puns"]}
    assert by["hou2"]["zh_pinyin"] == {"rank0": "侯", "count": 21, "index": None}
    assert by["hou2"]["zh_jyutping"] == {"rank0": "好", "count": 2, "index": 0}
    assert by["si1"]["zh_jyutping"]["index"] == 7 and by["si1"]["zh_pinyin"]["index"] is None
    assert by["shi1"]["zh_pinyin"]["index"] == 3 and by["shi1"]["zh_pinyin"]["count"] == 39
    assert by["si1"]["zh_pinyin"]["rank0"] == by["si1"]["zh_jyutping"]["rank0"] == "司"
    [nei5] = lookup(["nei5"], "zh_pinyin")["chunks"][0]["surfaces"]
    assert "'ㄋㄟ˙', which is not a syllable" in nei5["error"]


def test_hou2_reads_on_both_keyboards() -> None:
    """The stretch `nei5hou2` is well-formed on Jyutping only; its tail
    `hou2` on both, each keyboard reading its own character."""
    jyutping = encode("你好", source_language="zh", layout="zh_jyutping")
    pinyin = encode("侯", source_language="zh", layout="zh_pinyin")
    assert jyutping.ciphertext.endswith(pinyin.ciphertext) and pinyin.ciphertext == "hou2"
    assert decode("hou2", encode("好", source_language="zh", layout="zh_jyutping").key) == "好"
    assert decode("hou2", pinyin.key) == "侯"


# ============================================================ every unit

def test_every_unit_of_the_domain_re_encodes_to_itself() -> None:
    """Every (reading, index) pair of units() is well-formed, decodes to its
    character, and `encode` of that character types the same pair (no
    compatibility ideograph has a reading, so there is no exception)."""
    surface = registry.SURFACES[("zh", "zh_jyutping")]
    assert surface.units is not None
    seen = 0
    readings: set[str] = set()
    for keys, index, char in surface.units():
        assert UNIT.fullmatch(keys), keys
        assert index is not None and unicodedata.normalize("NFC", char) == char
        result = encode(char, source_language="zh", layout="zh_jyutping")
        assert (result.ciphertext, _units(result.key)) == (
            keys, [{"len": len(keys), "homophone_index": index}]), char
        readings.add(keys)
        seen += 1
    assert (seen, len(readings)) == (18_378, 1_716)


@pytest.mark.parametrize("text", zh_rt.corpus() + zh_rt.OOV_CASES)
def test_zh_round_trip_corpus(text: str) -> None:
    """§10 M16: the zh round-trip corpus round-trips; every unit matches
    ^[a-z]{1,6}[1-6]$."""
    result = encode(text, source_language="zh", layout="zh_jyutping")
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, "zh")
    assert set(result.ciphertext) <= ALPHABET
    for chunk in _chunks(result.ciphertext, result.key):
        assert UNIT.fullmatch(chunk), chunk


# ================================================================ §3.4

@pytest.mark.parametrize("text", ["ㄅ", "〇", "\U00022536", "你ㄅ好", "〇〇七", "明〇"])
def test_characters_without_a_reading_round_trip_as_tier_3(text: str) -> None:
    """ㄅ, 〇 and 𢔶 are in zh_chars.tsv but have no kCantonese value."""
    by_char = zh_jyutping().reading_by_char
    for char in "ㄅ〇\U00022536":
        assert char not in by_char
    result = encode(text, source_language="zh", layout="zh_jyutping")
    assert decode(result.ciphertext, result.key) == text
    literals = "".join(w["literal"]["text"] for s in result.key["segments"]
                       for w in s["words"] if "literal" in w)
    assert literals == "".join(c for c in text if c not in by_char)


def test_tier_3_is_at_word_granularity() -> None:
    """§3.4: a word containing a character with no unit is one literal, even
    when its other characters have readings (Dàqiān encodes 〇)."""
    words = ["你〇", "好"]
    result = encode("你〇好", source_language="zh", layout="zh_jyutping", zh_words=words)
    [segment] = result.key["segments"]
    assert segment["words"][0] == {"literal": {"tier": 3, "text": "你〇"}}
    assert "units" in segment["words"][1]
    assert decode(result.ciphertext, result.key) == "你〇好"
    daqian = encode("你〇好", source_language="zh", zh_words=words)
    assert all("units" in w for w in daqian.key["segments"][0]["words"])


def test_segmentation_options_and_words_equal_daqian() -> None:
    """zh's text domain: the same words and literals as Dàqiān for greedy,
    lattice and explicit splits (where every character has a reading)."""
    for kwargs in ({}, {"zh_segmentation": "lattice"}, {"zh_words": ["中華", "民國"]}):
        plain = "中華民國" if "zh_words" in kwargs else "我們是好朋友價格是100"
        mine = encode(plain, source_language="zh", layout="zh_jyutping", **kwargs)
        daqian = encode(plain, source_language="zh", **kwargs)

        def shape(key: dict[str, Any]) -> list[Any]:
            return [("units", len(w["units"])) if "units" in w else w["literal"]
                    for w in key["segments"][0]["words"]]

        assert shape(mine.key) == shape(daqian.key), kwargs
        assert decode(mine.ciphertext, mine.key) == plain


@pytest.mark.parametrize("plain", en_rt.CORPUS)
def test_en_to_zh_chains_equal_daqian(plain: str) -> None:
    """§3.4: every hop into zh works unchanged: on the en→zh corpus an
    en→zh key onto Jyutping has exactly Dàqiān's words and translation
    records (every chosen target has a reading for each character)."""
    mine = encode(plain, source_language="en", route_language="zh", layout="zh_jyutping")
    daqian = encode(plain, source_language="en", route_language="zh")
    strip = lambda key: [{k: v for k, v in w.items() if k != "units"}  # noqa: E731
                         | ({"n": len(w["units"])} if "units" in w else {})
                         for s in key["segments"] for w in s["words"]]
    assert strip(mine.key) == strip(daqian.key)
    assert all(s["route"] == ["translate:en>zh", *TAIL] for s in mine.key["segments"])
    assert decode(mine.ciphertext, loads_key(dumps_key(mine.key))) == normalize(plain, "en")
    assert set(mine.ciphertext) <= ALPHABET


def test_an_unencodable_target_falls_through() -> None:
    """§3.4: a hop target with a character that has no reading is skipped,
    and the chain takes the next candidate, as _encode_chain does: 'dam' is
    堨 on Dàqiān, but 堨 has no kCantonese value, so Jyutping types 壩."""
    from keypath.surfaces import zh_jyutping as surface_module

    surface = surface_module.SURFACE
    assert surface.encode_word("〇", "keyed") is None
    assert surface.encode_word("你〇", "keyed") is None
    assert surface.encode_word("你好", "keyed") == (
        [{"len": 4, "homophone_index": 0}, {"len": 4, "homophone_index": 0}], "nei5hou2")
    assert registry.HOPS[("en", "zh")].edge.forward("dam")[:2] == ("堨", "壩")
    assert "堨" not in zh_jyutping().reading_by_char
    daqian = encode("dam", source_language="en", route_language="zh")
    mine = encode("dam", source_language="en", route_language="zh", layout="zh_jyutping")
    assert daqian.ciphertext == "94" and mine.ciphertext == "baa3"
    [word] = mine.key["segments"][0]["words"]
    assert surface.decode_unit("baa3", word["units"][0], "keyed") == "壩"
    assert decode(mine.ciphertext, mine.key) == "dam"


def test_es_and_ko_hops_onto_jyutping_round_trip() -> None:
    for source, plain in (("es", "mi amigo tiene un libro"), ("ko", "친구 학교 음악 세계")):
        result = encode(plain, source_language=source, route_language="zh",
                        layout="zh_jyutping")
        for segment in result.key["segments"]:
            assert segment["route"][-2:] == TAIL and segment["route"][-3] == "translate:en>zh"
        assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(
            plain, source)


def test_a_pinyin_jyutping_cangjie_message_round_trips() -> None:
    """§10 M16: one text, three zh keyboards."""
    plain = "你好中文歡迎家倉頡"
    segments = [
        {"length": 2, "route": "zh", "layout": "zh_pinyin"},
        {"length": 2, "route": "zh", "layout": "zh_jyutping"},
        {"length": 3, "route": "zh", "layout": "zh_cangjie"},
        {"length": 2, "route": "zh", "layout": "zh_jyutping"},
    ]
    result = encode(plain, source_language="zh", segments=segments)
    assert [s["layout"] for s in result.key["segments"]] == [
        "zh_pinyin", "zh_jyutping", "zh_cangjie", "zh_jyutping"]
    assert result.ciphertext == "ni3hao3" + "zung1man4" + "tgnoyhvljmso" + "cong1kit3"
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == plain
    assert _jyutping_chunks(result.ciphertext, result.key) == ["zung1", "man4", "cong1", "kit3"]
    en = encode("welcome home", source_language="en", segments=[
        {"length": 7, "route": "zh", "layout": "zh_jyutping"},
        {"length": 5, "route": "zh", "layout": "zh_pinyin"},
    ])
    assert decode(en.ciphertext, en.key) == "welcome home"


# ======================================================= §3.4, tier 2

def test_the_readings_option_raises() -> None:
    """§3.4: the bopomofo `readings` option raises on Jyutping."""
    with pytest.raises(EncodeError, match="readings"):
        encode("好", source_language="zh", layout="zh_jyutping", readings=["ㄏㄠˇ"])


def test_free_mode_raises() -> None:
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", route_language="zh",
               layout="zh_jyutping", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", segments=[
            {"length": 11, "route": "zh", "layout": "zh_jyutping", "translation_mode": "free"}])


def test_a_tier_2_record_does_not_decode() -> None:
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    moved = copy.deepcopy(free.key)
    moved["segments"][0]["layout"] = "zh_jyutping"
    moved["segments"][0]["route"] = ["translate:en>zh", *TAIL]
    with pytest.raises(DecodeError, match="tier-2"):
        decode(free.ciphertext, moved)


# ============================================================ §2.1 selector

def test_a_hand_set_inline_key_raises() -> None:
    """§2.1: ordinal 13 ≥ 8, so an inline selector fails validate_key; kp1
    refuses it both ways (flags bit 0)."""
    result = encode("你好", source_language="zh", layout="zh_jyutping")
    inline = copy.deepcopy(result.key)
    inline["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="selector_mode"):
        validate_key(inline)
    with pytest.raises(KeyValidationError):
        decode(result.ciphertext, inline)
    with pytest.raises(KeyValidationError):
        loads_key(json.dumps(inline))
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("你好", source_language="zh", layout="zh_jyutping", selector_mode="inline")
    s = pack(result.key)
    assert dumps_key(unpack(s)) == dumps_key(result.key)
    with pytest.raises(KeyValidationError, match="selector"):
        pack(inline)
    with pytest.raises(KeyValidationError, match="selector"):
        unpack(text(payload(inline)))


def test_a_unit_without_an_index_does_not_decode() -> None:
    result = encode("你好", source_language="zh", layout="zh_jyutping")
    bare = copy.deepcopy(result.key)
    del bare["segments"][0]["words"][0]["units"][0]["homophone_index"]
    with pytest.raises(DecodeError, match="missing homophone_index"):
        decode(result.ciphertext, bare)
    far = copy.deepcopy(result.key)
    far["segments"][0]["words"][0]["units"][1]["homophone_index"] = 2
    with pytest.raises(DecodeError, match="out of range for 'hou2' \\(2 candidates\\)"):
        decode(result.ciphertext, far)


# ============================================================ editions

def test_an_older_edition_cannot_carry_the_surface() -> None:
    """07 §1.5(b): a key naming an edition that does not list zh_jyutping.tsv
    (every edition through v2.3) is refused, naming the table."""
    result = encode("你好", source_language="zh", layout="zh_jyutping")
    older = [sha for sha in known_editions() if "zh_jyutping.tsv" not in edition_tables(sha)]
    assert len(older) >= 6 and tables_sha256() not in older
    for sha in older:
        stale = dict(result.key, tables_sha256=sha)
        with pytest.raises(KeyValidationError, match="zh_jyutping.tsv"):
            decode(result.ciphertext, stale)


def test_a_1_0_key_cannot_use_zh_jyutping() -> None:
    result = encode("你好", source_language="zh", layout="zh_jyutping")
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        decode(result.ciphertext, dict(result.key, keypath="1.0"))


def test_a_listed_but_missing_table_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from keypath.errors import TableMismatchError

    minted = encode("你好", source_language="zh", layout="zh_jyutping")
    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "zh_jyutping.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"zh_jyutping\.tsv"):
        decode(minted.ciphertext, minted.key)
    key = json.loads((ROOT / "puzzles" / "challenge-01" / "key.json").read_text(encoding="utf-8"))
    assert decode("su3cl3", key) == "你好"  # Dàqiān keys never read it


# ======================================================== analyze, lookup

def test_analyze_reports_the_s10_candidate_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """§10 M16: `analyze` reports nei5 14, zung1 69, jyu4 113."""
    want = GOLDEN["analyze"]
    assert want == {"nei5": 14, "zung1": 69, "jyu4": 113}
    for reading, count in want.items():
        char = zh_jyutping().candidates_by_reading[reading][0]
        result = encode(char, source_language="zh", layout="zh_jyutping")
        assert result.ciphertext == reading
        report = analyze(result.key, reading)
        [segment] = report["segments"]
        assert segment["layout"] == "zh_jyutping"
        assert segment["unit_candidate_counts"] == [count]
        assert segment["unit_errors"] == [] and "x_codes" in segment
        assert segment["x_codes"] == []  # not a shape layer: no x flags
        key_file = tmp_path / f"{reading}.json"
        key_file.write_text(dumps_key(result.key), encoding="utf-8")
        assert main(["analyze", "--key", str(key_file), reading]) == 0
        assert f"candidate set sizes: [{count}]" in capsys.readouterr().out


def test_lookup_reading_line_is_the_syllable(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.2: Jyutping's reading line is the syllable alone."""
    assert main(["lookup", "--layout", "zh_jyutping", "--top", "3", "nei5"]) == 0
    assert capsys.readouterr().out == ("nei5 · (zh, zh_jyutping) · well-formed: yes\n"
                                       "  reading: nei5\n"
                                       "  candidates: 14\n"
                                       "  0:你 1:您 2:妳  (+11 more)\n")
    [entry] = lookup(["hou2"], "zh_jyutping")["chunks"][0]["surfaces"]
    assert (entry["reading"], entry["romanized"], entry["size"]) == ("hou2", None, 2)


def test_lookup_rejects_malformed_and_foreign_units() -> None:
    report = lookup(["cha2", "nei", "nei7", "ne3", "su3cl3"], "zh_jyutping")
    entries = [c["surfaces"][0] for c in report["chunks"]]
    assert [e["well_formed"] for e in entries] == [False] * 5
    assert "is not a Jyutping reading on layout zh_jyutping" in entries[0]["error"]
    assert "does not end in a tone digit 1-6" in entries[1]["error"]
    assert "outside the zh_jyutping alphabet" in entries[2]["error"]
    assert "is not a Jyutping reading" in entries[3]["error"]
    assert "key '3' in unit 'su3cl3'" in entries[4]["error"]


def test_lookup_gloss_uses_cc_cedict() -> None:
    [entry] = lookup(["hou2"], "zh_jyutping", gloss=True, top=1)["chunks"][0]["surfaces"]
    assert entry["gloss_source"] is True
    assert entry["candidates"][0]["candidate"] == "好"
    assert tuple(entry["candidates"][0]["gloss"]) == cedict().glosses_by_trad["好"]


# ============================================================== CLI, trace

def test_cli_encode_type_and_trace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "zh", "--layout", "zh_jyutping",
                 "--out", str(key_file), "你好"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "nei5hou2"
    assert main(["decode", "--key", str(key_file), "nei5hou2"]) == 0
    assert capsys.readouterr().out.strip() == "你好"
    assert main(["type", "--layout", "zh_jyutping", "你好"]) == 0
    assert capsys.readouterr().out == "(zh, zh_jyutping)\n你 nei5 0/14\n好 hou2 0/2\n"
    assert main(["trace", "--key", str(key_file), "nei5hou2"]) == 0
    out = capsys.readouterr().out
    assert "segment 1 · (zh, zh_jyutping) · keyed" in out
    assert "    nei5 → nei5 → #0 of 14 → 你 (3.81 bits)" in out
    assert "    hou2 → hou2 → #0 of 2 → 好 (1.00 bits)" in out
    assert "key bits 4.81" in out


_NODE_DEMO = r"""
const fs = require("fs");
const html = fs.readFileSync(process.argv[1], "utf-8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const m = { exports: {} };
new Function("module", "window", script)(m, undefined);
try { console.log(JSON.stringify({ ok: m.exports.decodeKeypath(process.argv[2], JSON.parse(process.argv[3])) })); }
catch (e) { console.log(JSON.stringify({ error: e.message })); }
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_the_demo_refuses_a_jyutping_key() -> None:
    """docs/10 §1.6: the offline demo is frozen at challenges 01–06; it knows
    the edition and the registry, and refuses the key rather than misread
    it."""
    result = encode("你好", source_language="zh", layout="zh_jyutping")
    proc = subprocess.run(
        ["node", "-e", _NODE_DEMO, str(ROOT / "demo" / "index.html"), result.ciphertext,
         json.dumps(result.key, ensure_ascii=False)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    assert got == {"error": "layout zh_jyutping is not supported by this demo"}, got
