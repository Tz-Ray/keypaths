"""M16 acceptance, ETen (docs/10 §4.3, §3.1, §3.4, §2.1, §8.2, §10 M16 "ETen"):
the (zh, zh_eten) surface end to end.

- Registry (§1.3): surface ordinal 12, the first M16 append, after (vi,
  vi_vni); its layout after vi_vni's; zh's default is still Dàqiān.  Route
  tail `homophone:zh`, `keystroke:zh_eten`; keyed only; the §3.1 alphabet.
- The §4.3 goldens (tests/golden/vectors_zh_eten.json, equal to the spec's
  paragraph): keys, unit lens, indices, and the Dàqiān comparison keys.
- Index equality by construction (`zh.make_surface` over Dàqiān's parse
  rules): across the zh round-trip corpus, its segmentation options, the
  en→zh corpus and every zh-surface case of the frozen v1.0 corpus, an
  ETen key has exactly the Dàqiān key's words, literals, indices and
  translation records; each ETen unit is its Dàqiān unit remapped symbol by
  symbol.
- `analyze` reports 32 candidates for `ne3`; lookup prints `ㄋㄧˇ / ni3`;
  a Dàqiān + ETen message round-trips.
- §3.4: the bopomofo `readings` option is accepted, free mode raises;
  §2.1: a hand-set inline key fails validate_key (and kp1 refuses it).
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path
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
from keypath.layouts import zh_daqian, zh_eten
from keypath.lookup import lookup, render
from keypath.normalize import normalize
from keypath.tables import tables_sha256
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "10-v3-spec.md"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_zh_eten.json").read_text(encoding="utf-8")
)["vectors"]
CORPUS = json.loads(
    (ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json").read_text(encoding="utf-8")
)
TAIL = ["homophone:zh", "keystroke:zh_eten"]
ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz" + "01234789" + "',-./;=")


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _chunks(ciphertext: str, key: dict[str, Any]) -> list[tuple[dict[str, Any], str]]:
    """(segment, chunk) for every unit, in ciphertext order."""
    out, pos = [], 0
    for segment in key["segments"]:
        for word in segment["words"]:
            for unit in word.get("units", []):
                out.append((segment, ciphertext[pos : pos + unit["len"]]))
                pos += unit["len"]
    assert pos == len(ciphertext)
    return out


def _eten_of_daqian(chunk: str) -> str:
    """A Dàqiān unit remapped symbol by symbol to its ETen keys (§9.7)."""
    return zh_eten.keys_for_reading(zh_daqian.reading_for_keys(chunk))


# ================================================================ registry

def test_registered_as_the_first_m16_append() -> None:
    """§1.3: (zh, zh_eten) is appended after (vi, vi_vni), ordinal 12, before
    zh_jyutping and ja_kana; its layout after vi_vni's."""
    surfaces = tuple(registry.SURFACES)
    assert surfaces[11:13] == (("vi", "vi_vni"), ("zh", "zh_eten"))
    assert registry.surface_ordinal("zh", "zh_eten") == 12
    assert registry.surface_ordinal("zh", "zh_eten") >= registry.STRICT_SELECTOR_ORDINAL
    layouts = registry.registered_layouts()
    assert layouts[layouts.index("vi_vni") + 1] == "zh_eten"
    assert tuple(registry.LAYOUTS)[layouts.index("zh_eten")] == "zh_eten"
    assert registry.layouts_for("zh")[0] == "zh_daqian"
    assert registry.layouts_for("zh")[5] == "zh_eten"
    assert registry.LANGUAGES["zh"].default_layout == "zh_daqian"
    registry.check_registry()


def test_surface_declarations() -> None:
    """§3.1's ETen row: chars, phrases and zh_eten.tsv; index; keyed."""
    surface = registry.SURFACES[("zh", "zh_eten")]
    assert surface.route_tail == tuple(TAIL)
    assert surface.alphabet == ALPHABET
    assert surface.tables == ("zh_chars.tsv", "zh_phrases.tsv", "zh_eten.tsv")
    assert surface.homophone_layer is True
    assert surface.selector_modes == ("keyed",)
    assert surface.units is not None and surface.gloss is not None
    assert surface.romanize is not None and surface.romanize("ㄋㄧˇ") == "ni3"
    daqian = registry.SURFACES[("zh", "zh_daqian")]
    assert surface.route_tail[0] == daqian.route_tail[0] == "homophone:zh"


# ================================================================= goldens

def _spec_goldens() -> list[dict[str, Any]]:
    """§4.3's **Goldens** paragraph: text `keys` [lens] [indices] (`daqian`)."""
    section = SPEC.read_text(encoding="utf-8").split("### 4.3 ETen", 1)[1].split("### 4.4", 1)[0]
    para = " ".join(section.split("**Goldens**", 1)[1].split())
    rows = []
    for m in re.finditer(r"(\S+) `([^`]+)` \[([\d,]+)\] \[([\d,]+)\](?: \(`([^`]+)`\))?", para):
        rows.append({
            "plaintext": m.group(1), "ciphertext": m.group(2),
            "unit_lens": [int(x) for x in m.group(3).split(",")],
            "homophone_indices": [int(x) for x in m.group(4).split(",")],
            "zh_daqian_ciphertext": m.group(5),
        })
    return rows


def test_the_golden_file_is_the_spec_paragraph() -> None:
    spec = _spec_goldens()
    assert [r["plaintext"] for r in spec] == ["你好", "植物學", "無所不能", "明天見", "中國", "兒子"]
    assert len(GOLDEN) == len(spec)
    for vec, row in zip(GOLDEN, spec):
        for field in ("plaintext", "ciphertext", "unit_lens", "homophone_indices"):
            assert vec[field] == row[field], (vec["plaintext"], field)
        if row["zh_daqian_ciphertext"] is not None:   # §4.3 prints two of them
            assert vec["zh_daqian_ciphertext"] == row["zh_daqian_ciphertext"]
    assert [r["plaintext"] for r in spec if r["zh_daqian_ciphertext"]] == ["你好", "植物學"]


@pytest.mark.parametrize("vec", GOLDEN, ids=[v["plaintext"] for v in GOLDEN])
def test_golden_encode_and_decode(vec: dict[str, Any]) -> None:
    result = encode(vec["plaintext"], source_language="zh", layout="zh_eten")
    assert result.ciphertext == vec["ciphertext"]
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"]
    assert [u["homophone_index"] for u in _units(result.key)] == vec["homophone_indices"]
    assert result.key["segments"][0]["route"] == TAIL
    assert decode(vec["ciphertext"], loads_key(dumps_key(result.key))) == vec["plaintext"]
    surface = registry.SURFACES[("zh", "zh_eten")]
    assert [surface.unit_candidates(c, "keyed").reading
            for _s, c in _chunks(result.ciphertext, result.key)] == vec["readings"]


@pytest.mark.parametrize("vec", GOLDEN, ids=[v["plaintext"] for v in GOLDEN])
def test_golden_daqian_comparison(vec: dict[str, Any]) -> None:
    """The same text on Dàqiān: the given keys, the same indices, and each
    ETen unit its Dàqiān unit remapped symbol by symbol."""
    daqian = encode(vec["plaintext"], source_language="zh")
    assert daqian.ciphertext == vec["zh_daqian_ciphertext"]
    assert [u["homophone_index"] for u in _units(daqian.key)] == vec["homophone_indices"]
    assert "".join(_eten_of_daqian(c) for _s, c in _chunks(daqian.ciphertext, daqian.key)) == (
        vec["ciphertext"])


# ======================================================= index equality

def _to_eten(source: str, kwargs: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """The same encode request with every zh-surface segment that is not a
    tier-2 (free) segment typed on zh_eten; returns (kwargs, #switched)."""
    kw = copy.deepcopy(kwargs)
    switched = 0
    if kw.get("segments") is not None:
        for spec in kw["segments"]:
            if spec.get("route", source) == "zh" and spec.get("translation_mode") != "free" \
                    and spec.get("layout", "zh_daqian") == "zh_daqian":
                spec["layout"] = "zh_eten"
                switched += 1
    elif (kw.get("route_language") or source) == "zh" and kw.get("translation_mode") != "free":
        kw["layout"] = "zh_eten"
        switched = 1
    return kw, switched


def _structure(key: dict[str, Any]) -> dict[str, Any]:
    """The key minus what may differ between Dàqiān and ETen: each such
    segment's layout, route tail and unit lens."""
    out = copy.deepcopy({k: v for k, v in key.items() if k not in ("keypath", "tables_sha256")})
    for segment in out["segments"]:
        if segment["layout"] in ("zh_daqian", "zh_eten"):
            segment["route"] = [s for s in segment["route"] if s.startswith("translate:")]
            del segment["layout"]
            for word in segment["words"]:
                for unit in word.get("units", []):
                    del unit["len"]
    return out


def assert_index_equality(
    plaintext: str, source: str, kwargs: dict[str, Any],
    daqian: tuple[str, dict[str, Any]] | None = None,
) -> int:
    """Encode on zh_eten; the key's structure equals the Dàqiān key's (the
    given one, else a fresh encode), each ETen unit is the Dàqiān unit
    remapped, and it round-trips.  Returns how many segments are ETen."""
    if daqian is None:
        minted = encode(plaintext, source_language=source, **kwargs)
        daqian = (minted.ciphertext, minted.key)
    eten_kwargs, switched = _to_eten(source, kwargs)
    eten = encode(plaintext, source_language=source, **eten_kwargs)
    assert _structure(eten.key) == _structure(daqian[1])
    for (seg_e, chunk_e), (_seg_d, chunk_d) in zip(
            _chunks(eten.ciphertext, eten.key), _chunks(*daqian), strict=True):
        if seg_e["layout"] == "zh_eten":
            assert seg_e["route"][-2:] == TAIL
            assert chunk_e == _eten_of_daqian(chunk_d)
            assert set(chunk_e) <= ALPHABET
    assert decode(eten.ciphertext, loads_key(dumps_key(eten.key))) == normalize(plaintext, source)
    layouts = [s["layout"] for s in eten.key["segments"]]
    assert layouts.count("zh_eten") <= switched
    return layouts.count("zh_eten")


ZH_NATIVE_CASES: list[tuple[str, dict[str, Any]]] = (
    [(t, {}) for t in zh_rt.corpus()]
    + [(t, {}) for t in zh_rt.OOV_CASES]
    + [(t, {"zh_segmentation": "lattice"})
       for t in ["長大衣", "我們去圖書館", "植物學家", "你好世界", "今天天氣真好"]]
    + [
        ("無所不能", {"zh_words": ["無", "所", "不能"]}),
        ("好", {"readings": ["ㄏㄠˋ"]}),
        ("好", {"readings": ["ㄏㄠˇ"]}),
        ("你好", {"hint": "type it like an old PC"}),
    ]
)


@pytest.mark.parametrize(("text", "kwargs"), ZH_NATIVE_CASES)
def test_index_equality_zh_round_trip_corpus(text: str, kwargs: dict[str, Any]) -> None:
    """§10 M16: indices equal Dàqiān's across the zh round-trip corpus."""
    typed = assert_index_equality(text, "zh", kwargs)
    assert typed == (1 if normalize(text, "zh") else 0)


@pytest.mark.parametrize("text", en_rt.CORPUS)
def test_index_equality_en_to_zh_corpus(text: str) -> None:
    """§3.4: every hop into zh works unchanged onto ETen."""
    assert_index_equality(text, "en", {"route_language": "zh"})


def _frozen_zh_cases() -> list[dict[str, Any]]:
    return [case for case in CORPUS["cases"]
            if any(s["layout"] == "zh_daqian" for s in case["key"]["segments"])]


@pytest.mark.parametrize("case", _frozen_zh_cases(), ids=lambda c: c["id"])
def test_index_equality_frozen_v1_corpus(case: dict[str, Any]) -> None:
    """Every zh_daqian case of the frozen v1.0 corpus, against its SHIPPED
    key; tier-2 segments stay on Dàqiān (free mode is Dàqiān's alone)."""
    _kw, switched = _to_eten(case["source_language"], case["encode_kwargs"])
    if switched == 0:
        assert "tier2-mockmt-1" in case["exercises"], case["id"]
        return
    typed = assert_index_equality(case["plaintext"], case["source_language"],
                                  case["encode_kwargs"], (case["ciphertext"], case["key"]))
    assert typed == switched or not case["plaintext"]


def test_every_pair_of_the_domain_is_daqians() -> None:
    """units(): the same (index, candidate) pairs as Dàqiān's, each typed on
    ETen (26,097 pairs over 1,412 readings; the kit checks them too)."""
    eten = list(registry.SURFACES[("zh", "zh_eten")].units())
    daqian = list(registry.SURFACES[("zh", "zh_daqian")].units())
    assert len(eten) == len(daqian) == 26_097
    for (ke, ie, te), (kd, id_, td) in zip(eten, daqian, strict=True):
        assert (ie, te) == (id_, td) and ke == _eten_of_daqian(kd)


# ============================================================ analyze, lookup

def test_analyze_reports_32_candidates_for_ne3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """§10 M16: `analyze` reports 32 candidates for `ne3`."""
    result = encode("你", source_language="zh", layout="zh_eten")
    assert result.ciphertext == "ne3"
    report = analyze(result.key, "ne3")
    assert report["segments"][0]["layout"] == "zh_eten"
    assert report["segments"][0]["unit_candidate_counts"] == [32]
    assert report["segments"][0]["unit_errors"] == []
    both = analyze(encode("你好", source_language="zh", layout="zh_eten").key, "ne3hz3")
    daqian = analyze(encode("你好", source_language="zh").key, "su3cl3")
    assert both["segments"][0]["unit_candidate_counts"] == [32, 4] == (
        daqian["segments"][0]["unit_candidate_counts"])
    key_file = tmp_path / "k.json"
    key_file.write_text(dumps_key(result.key), encoding="utf-8")
    assert main(["analyze", "--key", str(key_file), "ne3"]) == 0
    assert "candidate set sizes: [32]" in capsys.readouterr().out


def test_lookup_shows_bopomofo_and_numbered_pinyin(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.2: ETen's reading line is `ㄋㄧˇ / ni3`, with Dàqiān's candidates."""
    assert main(["lookup", "--layout", "zh_eten", "--top", "3", "ne3"]) == 0
    out = capsys.readouterr().out
    assert out == ("ne3 · (zh, zh_eten) · well-formed: yes\n"
                   "  reading: ㄋㄧˇ / ni3\n"
                   "  candidates: 32\n"
                   "  0:你 1:妳 2:尼  (+29 more)\n")
    eten = lookup(["ne3"], "zh_eten", top=100)["chunks"][0]["surfaces"][0]
    daqian = lookup(["su3"], "zh_daqian", top=100)["chunks"][0]["surfaces"][0]
    for field in ("reading", "romanized", "size", "candidates"):
        assert eten[field] == daqian[field], field
    assert "  reading: ㄏㄠˇ / hao3\n" in render(lookup(["hz3"], "zh_eten"))


def test_lookup_rejects_daqian_units_and_foreign_keys() -> None:
    report = lookup(["su3", "cl3", "ne5", "ne6", "ne3"], "zh_eten")
    entries = [c["surfaces"][0] for c in report["chunks"]]
    assert [e["well_formed"] for e in entries] == [False, False, False, False, True]
    assert "'ㄙㄩˇ', which is not a syllable" in entries[0]["error"]
    assert "outside the zh_eten alphabet" in entries[2]["error"]
    assert "outside the zh_eten alphabet" in entries[3]["error"]


# ================================================ mixed messages, routes

def test_a_daqian_and_eten_message_round_trips() -> None:
    """§10 M16: one message, a Dàqiān segment and an ETen segment."""
    text = "我們今天去植物園你好世界"
    result = encode(text, source_language="zh", segments=[
        {"length": 5, "route": "zh"},
        {"length": 7, "route": "zh", "layout": "zh_eten"},
    ])
    assert [s["layout"] for s in result.key["segments"]] == ["zh_daqian", "zh_eten"]
    head = encode("我們今天去", source_language="zh").ciphertext
    tail = encode("植物園你好世界", source_language="zh", layout="zh_eten").ciphertext
    assert result.ciphertext == head + tail
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == text
    whole = encode(text, source_language="zh", zh_words=["我們", "今天", "去", "植物園", "你好", "世界"])
    assert [u["homophone_index"] for u in _units(result.key)] == [
        u["homophone_index"] for u in _units(whole.key)]


def test_daqian_eten_and_pinyin_segments_over_one_text() -> None:
    text = "你好世界朋友"
    result = encode(text, source_language="zh", segments=[
        {"length": 2, "route": "zh", "layout": "zh_eten"},
        {"length": 2, "route": "zh"},
        {"length": 2, "route": "zh", "layout": "zh_pinyin"},
    ])
    assert [s["layout"] for s in result.key["segments"]] == ["zh_eten", "zh_daqian", "zh_pinyin"]
    assert result.ciphertext.startswith("ne3hz3")
    assert decode(result.ciphertext, result.key) == text


@pytest.mark.parametrize("text", ["hello there", "i love you", "the bank is closed on sunday", ""])
def test_en_to_zh_on_eten_round_trips(text: str) -> None:
    result = encode(text, source_language="en", route_language="zh", layout="zh_eten")
    assert set(result.ciphertext) <= ALPHABET
    assert decode(result.ciphertext, result.key) == normalize(text, "en")
    if text == "hello there":
        assert result.ciphertext.startswith("ne3hz3")


def test_es_and_ko_hops_onto_eten_round_trip() -> None:
    for source, text in (("es", "mi amigo tiene un libro"), ("ko", "친구 학교 음악 세계")):
        result = encode(text, source_language=source, route_language="zh", layout="zh_eten")
        for segment in result.key["segments"]:
            assert segment["route"][-2:] == TAIL and segment["route"][-3] == "translate:en>zh"
        assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, source)


# ======================================================= §3.4, tier 2

def test_the_readings_option_is_accepted() -> None:
    """§3.4: ETen is a Bopomofo layout, so explicit readings apply (06 §9's
    heteronym style), with Dàqiān's indices."""
    for reading, keys in (("ㄏㄠˋ", "hz4"), ("ㄏㄠˇ", "hz3")):
        eten = encode("好", source_language="zh", layout="zh_eten", readings=[reading])
        daqian = encode("好", source_language="zh", readings=[reading])
        assert eten.ciphertext == keys
        assert _units(eten.key)[0]["homophone_index"] == _units(daqian.key)[0]["homophone_index"]
        assert decode(eten.ciphertext, eten.key) == "好"
    with pytest.raises(EncodeError, match="cannot be read"):
        encode("好", source_language="zh", layout="zh_eten", readings=["ㄋㄧˇ"])


def test_free_mode_raises() -> None:
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", route_language="zh",
               layout="zh_eten", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", segments=[
            {"length": 11, "route": "zh", "layout": "zh_eten", "translation_mode": "free"}])


def test_a_tier_2_record_does_not_decode() -> None:
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    moved = copy.deepcopy(free.key)
    moved["segments"][0]["layout"] = "zh_eten"
    moved["segments"][0]["route"] = ["translate:en>zh", *TAIL]
    with pytest.raises(DecodeError, match="tier-2"):
        decode(free.ciphertext, moved)


# ============================================================ §2.1 selector

def test_a_hand_set_inline_key_raises() -> None:
    """§2.1: ordinal 12 ≥ 8, so an inline selector fails validate_key; kp1
    refuses it both ways (flags bit 0)."""
    result = encode("你好", source_language="zh", layout="zh_eten")
    inline = copy.deepcopy(result.key)
    inline["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="selector_mode"):
        validate_key(inline)
    with pytest.raises(KeyValidationError):
        decode(result.ciphertext, inline)
    with pytest.raises(KeyValidationError):
        loads_key(json.dumps(inline))
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("你好", source_language="zh", layout="zh_eten", selector_mode="inline")
    s = pack(result.key)
    assert dumps_key(unpack(s)) == dumps_key(result.key)
    with pytest.raises(KeyValidationError, match="selector"):
        pack(inline)
    with pytest.raises(KeyValidationError, match="selector"):
        unpack(text(payload(inline)))


# ============================================================ editions

def test_an_older_edition_cannot_carry_the_surface() -> None:
    """07 §1.5(b): a key naming an edition that does not list zh_eten.tsv
    (every edition through v2.3) is refused, naming the table."""
    result = encode("你好", source_language="zh", layout="zh_eten")
    older = [sha for sha in known_editions() if "zh_eten.tsv" not in edition_tables(sha)]
    assert len(older) >= 6 and tables_sha256() not in older
    for sha in older:
        stale = dict(result.key, tables_sha256=sha)
        with pytest.raises(KeyValidationError, match="zh_eten.tsv"):
            decode(result.ciphertext, stale)


def test_a_1_0_key_cannot_use_zh_eten() -> None:
    result = encode("你好", source_language="zh", layout="zh_eten")
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        decode(result.ciphertext, dict(result.key, keypath="1.0"))


def test_a_listed_but_missing_table_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from keypath.errors import TableMismatchError

    minted = encode("你好", source_language="zh", layout="zh_eten")
    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "zh_eten.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"zh_eten\.tsv"):
        decode(minted.ciphertext, minted.key)
    # Dàqiān keys never read it
    key = json.loads((ROOT / "puzzles" / "challenge-01" / "key.json").read_text(encoding="utf-8"))
    assert decode("su3cl3", key) == "你好"


# ============================================================== CLI, trace

def test_cli_encode_type_and_trace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "zh", "--layout", "zh_eten",
                 "--out", str(key_file), "你好"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "ne3hz3"
    assert main(["decode", "--key", str(key_file), "ne3hz3"]) == 0
    assert capsys.readouterr().out.strip() == "你好"
    assert main(["type", "--layout", "zh_eten", "你好"]) == 0
    assert capsys.readouterr().out == "(zh, zh_eten)\n你 ne3 0/32\n好 hz3 0/4\n"
    assert main(["trace", "--key", str(key_file), "ne3hz3"]) == 0
    out = capsys.readouterr().out
    assert "segment 1 · (zh, zh_eten) · keyed" in out
    assert "    ne3 → ㄋㄧˇ / ni3 → #0 of 32 → 你 (5.00 bits)" in out
    assert "    hz3 → ㄏㄠˇ / hao3 → #0 of 4 → 好 (2.00 bits)" in out
    assert "key bits 7.00" in out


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
def test_the_demo_refuses_an_eten_key() -> None:
    """docs/10 §1.6: the offline demo is frozen at challenges 01–06, whose
    layouts do not include ETen; it knows the edition and the registry, and
    refuses the key rather than misread it."""
    result = encode("你好", source_language="zh", layout="zh_eten")
    proc = subprocess.run(
        ["node", "-e", _NODE_DEMO, str(ROOT / "demo" / "index.html"), result.ciphertext,
         json.dumps(result.key, ensure_ascii=False)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    assert got == {"error": "layout zh_eten is not supported by this demo"}, got
