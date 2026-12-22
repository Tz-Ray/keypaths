"""M8 acceptance (docs/07 §5, §10): the zh_pinyin surface end to end.

- The §5 goldens (tests/golden/vectors_zh_pinyin.json, append-only).
- Index equality: for every zh case of the existing round-trip corpora and
  every zh-surface case of the frozen v1.0 corpus, the zh_pinyin key has
  exactly the zh_daqian key's words, literals, homophone_index values and
  translation records; only unit lens, layout and route tail differ.
- Mixed Dàqiān + Pinyin (+ es) messages, en->zh and es->en->zh routes.
- analyze: 32 candidates for `ni3`; free mode on zh_pinyin raises; a tier-2
  record on zh_pinyin does not decode; cross-layout units and characters
  outside the alphabet are rejected; the edition must list zh_pinyin.tsv.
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
from keypath.analyze import analyze
from keypath.cli import main
from keypath.errors import DecodeError, EncodeError, KeyValidationError, TableMismatchError
from keypath.keyspec import validate_key
from keypath.normalize import normalize
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_zh_pinyin.json").read_text(encoding="utf-8")
)["vectors"]
CORPUS = json.loads(
    (ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json").read_text(encoding="utf-8")
)
V1_0_SHA = "2e8c5305ac52868917e1f7b48fc0aae20e2f23a4828eda4945ce8230dd260995"
ZH_LAYOUTS = ("zh_daqian", "zh_pinyin")
PINYIN_UNIT = re.compile(r"[a-z]+[1-5]")
PINYIN_TAIL = ["homophone:zh", "keystroke:zh_pinyin"]


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _golden_kwargs(vec: dict[str, Any]) -> dict[str, Any]:
    return {"readings": vec["readings"]} if vec["explicit_readings"] else {}


# ================================================================ goldens

@pytest.mark.parametrize("vec", GOLDEN, ids=[v["ciphertext"] for v in GOLDEN])
def test_golden_encode_and_decode(vec: dict[str, Any]) -> None:
    result = encode(vec["plaintext"], source_language="zh", layout="zh_pinyin",
                    **_golden_kwargs(vec))
    assert result.ciphertext == vec["ciphertext"]
    assert [u["len"] for u in _units(result.key)] == vec["unit_lens"]
    assert [u["homophone_index"] for u in _units(result.key)] == vec["homophone_indices"]
    assert result.key["segments"][0]["route"] == PINYIN_TAIL
    assert decode(vec["ciphertext"], result.key) == vec["plaintext"]


@pytest.mark.parametrize("vec", GOLDEN, ids=[v["ciphertext"] for v in GOLDEN])
def test_golden_readings(vec: dict[str, Any]) -> None:
    from keypath.layouts import zh_daqian, zh_pinyin

    keys = [zh_pinyin.keys_for_reading(r) for r in vec["readings"]]
    assert "".join(keys) == vec["ciphertext"]
    assert [len(k) for k in keys] == vec["unit_lens"]
    assert "".join(zh_daqian.keys_for_reading(r) for r in vec["readings"]) == (
        vec["zh_daqian_ciphertext"])


@pytest.mark.parametrize("vec", GOLDEN, ids=[v["ciphertext"] for v in GOLDEN])
def test_golden_index_equals_the_daqian_key(vec: dict[str, Any]) -> None:
    """§5 index golden: each vector's indices equal its Dàqiān key's."""
    daqian = encode(vec["plaintext"], source_language="zh", **_golden_kwargs(vec))
    assert daqian.ciphertext == vec["zh_daqian_ciphertext"]
    assert [u["homophone_index"] for u in _units(daqian.key)] == vec["homophone_indices"]
    assert decode(daqian.ciphertext, daqian.key) == vec["plaintext"]


def test_golden_file_covers_the_s5_list() -> None:
    by_cipher = {v["ciphertext"]: v for v in GOLDEN}
    assert by_cipher["ni3hao3"]["unit_lens"] == [3, 4]
    assert by_cipher["zhi2wu4xue2"]["unit_lens"] == [4, 3, 4]
    assert by_cipher["wu2suo3bu4neng2"]["unit_lens"] == [3, 4, 3, 5]
    assert by_cipher["lvan2"]["plaintext"] == "攣"
    assert (by_cipher["eh4"]["plaintext"], by_cipher["eh4"]["readings"]) == ("誒", ["ㄝˋ"])


# ======================================================= index equality

def _to_pinyin(source: str, kwargs: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """The same encode request with every zh-surface segment that is not a
    tier-2 (free) segment typed on zh_pinyin; returns (kwargs, #switched)."""
    kw = copy.deepcopy(kwargs)
    switched = 0
    if kw.get("segments") is not None:
        for spec in kw["segments"]:
            if spec.get("route", source) == "zh" and spec.get("translation_mode") != "free":
                spec["layout"] = "zh_pinyin"
                switched += 1
    elif (kw.get("route_language") or source) == "zh" and kw.get("translation_mode") != "free":
        kw["layout"] = "zh_pinyin"
        switched = 1
    return kw, switched


def _structure(key: dict[str, Any]) -> dict[str, Any]:
    """The key minus what legitimately differs between the zh layouts:
    each zh segment's layout, route tail and unit lens."""
    out = copy.deepcopy(key)
    for segment in out["segments"]:
        if segment["layout"] in ZH_LAYOUTS:
            hops = [s for s in segment["route"] if s.startswith("translate:")]
            segment["route"] = hops
            del segment["layout"]
            for word in segment["words"]:
                for unit in word.get("units", []):
                    del unit["len"]
    return out


def _pinyin_chunks_self_delimit(ciphertext: str, key: dict[str, Any]) -> None:
    """Every zh_pinyin unit is `[a-z]+[1-5]`, so a pinyin run splits at its
    digits into exactly the key's units."""
    pos = 0
    for segment in key["segments"]:
        for word in segment["words"]:
            for unit in word.get("units", []):
                chunk = ciphertext[pos : pos + unit["len"]]
                if segment["layout"] == "zh_pinyin":
                    assert PINYIN_UNIT.fullmatch(chunk), chunk
                pos += unit["len"]
    assert pos == len(ciphertext)


def assert_index_equality(
    plaintext: str, source: str, kwargs: dict[str, Any],
    daqian_key: dict[str, Any] | None = None,
) -> int:
    """Encode on zh_pinyin; the key's structure equals the Dàqiān key's
    (the given one, else a fresh encode) and it round-trips."""
    if daqian_key is None:
        daqian_key = encode(plaintext, source_language=source, **kwargs).key
    pinyin_kwargs, switched = _to_pinyin(source, kwargs)
    pinyin = encode(plaintext, source_language=source, **pinyin_kwargs)
    shipped = {k: v for k, v in daqian_key.items() if k not in ("keypath", "tables_sha256")}
    minted = {k: v for k, v in pinyin.key.items() if k not in ("keypath", "tables_sha256")}
    assert _structure(minted) == _structure(shipped)
    layouts = [s["layout"] for s in pinyin.key["segments"]]
    assert layouts.count("zh_pinyin") <= switched
    for segment in pinyin.key["segments"]:
        if segment["layout"] == "zh_pinyin":
            assert segment["route"][-2:] == PINYIN_TAIL
    _pinyin_chunks_self_delimit(pinyin.ciphertext, pinyin.key)
    assert decode(pinyin.ciphertext, pinyin.key) == normalize(plaintext, source)
    return layouts.count("zh_pinyin")


ZH_NATIVE_CASES: list[tuple[str, dict[str, Any]]] = (
    [(text, {}) for text in zh_rt.corpus()]
    + [(text, {}) for text in zh_rt.OOV_CASES]
    + [
        ("好", {"readings": ["ㄏㄠˇ"]}),
        ("好", {"readings": ["ㄏㄠˋ"]}),
        ("醫生", {}),
        # test_m5_segmentation's lattice / explicit-split / per-segment cases
        # (its lattice texts follow the list)
        ("無所不能", {"zh_words": ["無", "所", "不能"]}),
        ("今天天氣真好", {"zh_words": ["今", "天天", "氣", "真", "好"]}),
        ("你好abc世界", {"zh_segmentation": "lattice"}),
        ("今天天氣真好", {"zh_segmentation": "lattice"}),
        ("無所不能", {"zh_segmentation": "lattice"}),
        ("無所不能你好", {"segments": [
            {"length": 4, "route": "zh", "zh_words": ["無", "所", "不能"], "hint": "part one"},
            {"length": 2, "route": "zh", "zh_segmentation": "lattice"}]}),
    ]
    + [(text, {"zh_segmentation": "lattice"})
       for text in ["長大衣", "我們去圖書館", "植物學家", "你好世界"]]
    + [(text, {"hint": "type it like a local"}) for text in ["你好"]]
)


@pytest.mark.parametrize(("text", "kwargs"), ZH_NATIVE_CASES)
def test_index_equality_zh_native_corpus(text: str, kwargs: dict[str, Any]) -> None:
    switched = assert_index_equality(text, "zh", kwargs)
    words = encode(text, source_language="zh", **kwargs).key["segments"]
    assert switched == (len(words) if normalize(text, "zh") else 0)


@pytest.mark.parametrize("text", en_rt.CORPUS)
def test_index_equality_en_to_zh_corpus(text: str) -> None:
    assert_index_equality(text, "en", {"route_language": "zh"})


@pytest.mark.parametrize(
    ("source", "text", "kwargs"),
    [
        ("es", "amigo", {"route_language": "zh"}),
        ("es", "amigo del año", {"route_language": "zh"}),
        ("es", "la canción del año es buena", {"segments": [
            {"length": 10, "route": "ja", "selector_mode": "inline"},
            {"length": 8, "route": "en"},
            {"length": 9, "route": "zh"}]}),
        ("es", "amigo año", {"segments": [
            {"length": 5, "route": "zh"}, {"length": 4, "route": "ja"}]}),
    ],
)
def test_index_equality_translated_corpus(source: str, text: str, kwargs: dict[str, Any]) -> None:
    """The zh-route cases of test_walk_roundtrip_ja_es."""
    assert assert_index_equality(text, source, kwargs) >= 1


def _frozen_zh_cases() -> list[dict[str, Any]]:
    return [
        case for case in CORPUS["cases"]
        if any(s["layout"] == "zh_daqian" for s in case["key"]["segments"])
    ]


@pytest.mark.parametrize("case", _frozen_zh_cases(), ids=lambda c: c["id"])
def test_index_equality_frozen_v1_corpus(case: dict[str, Any]) -> None:
    """Every zh-surface case of the frozen v1.0 corpus, compared with its
    SHIPPED key: the pinyin re-encode has the same words, literals,
    homophone_index values and translation records.  Tier-2 segments stay
    on Dàqiān (free mode is zh_daqian-only, 07 §2)."""
    _kwargs, switched = _to_pinyin(case["source_language"], case["encode_kwargs"])
    if switched == 0:
        # every zh segment of the case is tier 2: forcing it onto zh_pinyin raises
        assert "tier2-mockmt-1" in case["exercises"], case["id"]
        forced = copy.deepcopy(case["encode_kwargs"])
        for spec in forced.get("segments") or [forced]:
            if spec.get("route", spec.get("route_language")) == "zh":
                spec["layout"] = "zh_pinyin"
        with pytest.raises(EncodeError, match="free translation"):
            encode(case["plaintext"], source_language=case["source_language"], **forced)
        return
    typed = assert_index_equality(
        case["plaintext"], case["source_language"], case["encode_kwargs"], case["key"]
    )
    assert typed == switched or not case["plaintext"]


def test_frozen_corpus_coverage() -> None:
    cases = _frozen_zh_cases()
    assert len(cases) == 56
    tier2_only = [c["id"] for c in cases
                  if _to_pinyin(c["source_language"], c["encode_kwargs"])[1] == 0]
    assert tier2_only == ["tier2-free-hello", "tier2-free-sentence", "tier2-free-oov",
                          "multi-en-source"]


# ============================================== mixed Dàqiān + Pinyin

def test_mixed_daqian_and_pinyin_segments_round_trip() -> None:
    """07 §10 M8: one message, a Dàqiān segment and a Pinyin segment."""
    text = "我們今天去植物園你好世界"
    result = encode(text, source_language="zh", segments=[
        {"length": 5, "route": "zh"},
        {"length": 7, "route": "zh", "layout": "zh_pinyin"},
    ])
    assert [s["layout"] for s in result.key["segments"]] == ["zh_daqian", "zh_pinyin"]
    daqian_len = sum(u["len"] for w in result.key["segments"][0]["words"] for u in w["units"])
    head, tail = result.ciphertext[:daqian_len], result.ciphertext[daqian_len:]
    assert tail == "zhi2wu4yuan2ni3hao3shi4jie4"
    assert head == encode("我們今天去", source_language="zh").ciphertext
    # 我 on Dàqiān is `ji3` — pinyin-shaped (07 §4 polysemy) — but the run as
    # a whole is not a pinyin run (ㄇㄣ˙ is `ap7`)
    assert head.startswith("ji3") and re.fullmatch(r"(?:[a-z]+[1-5])+", head) is None
    assert decode(result.ciphertext, result.key) == text
    # the same indices as typing all of it on either layout
    whole = encode(text, source_language="zh", zh_words=["我們", "今天", "去", "植物園", "你好", "世界"])
    assert [u["homophone_index"] for u in _units(result.key)] == [
        u["homophone_index"] for u in _units(whole.key)]


def test_mixed_daqian_pinyin_and_es_segments_round_trip() -> None:
    text = "la canción del año es buena"
    result = encode(text, source_language="es", segments=[
        {"length": 10, "route": "es"},
        {"length": 8, "route": "zh"},
        {"length": 9, "route": "zh", "layout": "zh_pinyin"},
    ])
    assert [(s["language"], s["layout"]) for s in result.key["segments"]] == [
        ("es", "es_accent"), ("zh", "zh_daqian"), ("zh", "zh_pinyin")]
    assert result.key["segments"][2]["route"] == ["translate:es>en", "translate:en>zh",
                                                  *PINYIN_TAIL]
    assert decode(result.ciphertext, result.key) == text
    _pinyin_chunks_self_delimit(result.ciphertext, result.key)


def test_zh_source_with_pinyin_daqian_and_es_segments() -> None:
    text = "你好世界朋友"
    result = encode(text, source_language="zh", segments=[
        {"length": 2, "route": "zh", "layout": "zh_pinyin"},
        {"length": 2, "route": "zh"},
        {"length": 2, "route": "es"},
    ])
    assert [s["layout"] for s in result.key["segments"]] == ["zh_pinyin", "zh_daqian", "es_accent"]
    assert result.ciphertext.startswith("ni3hao3")
    assert decode(result.ciphertext, result.key) == text


# ========================================================== routes

@pytest.mark.parametrize("text", ["hello there", "i love you", "the bank is closed on sunday",
                                  "xqzzy florble hello", ""])
def test_en_to_zh_on_pinyin_round_trips(text: str) -> None:
    result = encode(text, source_language="en", route_language="zh", layout="zh_pinyin")
    assert set(result.ciphertext) <= set("abcdefghijklmnopqrstuvwxyz12345")
    assert decode(result.ciphertext, result.key) == normalize(text, "en")
    if text == "hello there":
        assert result.ciphertext.startswith("ni3hao3")


@pytest.mark.parametrize("text", ["amigo", "amigo del año", "mi amigo tiene un libro"])
def test_es_en_zh_pivot_on_pinyin_round_trips(text: str) -> None:
    result = encode(text, source_language="es", route_language="zh", layout="zh_pinyin")
    for segment in result.key["segments"]:
        assert segment["route"] == ["translate:es>en", "translate:en>zh", *PINYIN_TAIL]
    assert decode(result.ciphertext, result.key) == normalize(text, "es")


# ========================================================== analyze

def test_analyze_reports_32_candidates_for_ni3(tmp_path: Path,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    """07 §10 M8: `analyze` reports 32 candidates for ni3 on (zh, zh_pinyin)."""
    result = encode("你", source_language="zh", layout="zh_pinyin")
    assert result.ciphertext == "ni3"
    report = analyze(result.key, "ni3")
    assert report["segments"][0]["layout"] == "zh_pinyin"
    assert report["segments"][0]["unit_candidate_counts"] == [32]
    assert report["segments"][0]["unit_errors"] == []
    both = analyze(encode("你好", source_language="zh", layout="zh_pinyin").key, "ni3hao3")
    daqian = analyze(encode("你好", source_language="zh").key, "su3cl3")
    assert both["segments"][0]["unit_candidate_counts"] == [32, 4] == (
        daqian["segments"][0]["unit_candidate_counts"])
    key_file = tmp_path / "k.json"
    key_file.write_text(json.dumps(result.key, ensure_ascii=False), encoding="utf-8")
    assert main(["analyze", "--key", str(key_file), "ni3"]) == 0
    assert "candidate set sizes: [32]" in capsys.readouterr().out


# ======================================================= tier 2 (07 §2)

def test_free_mode_on_zh_pinyin_raises() -> None:
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", route_language="zh",
               layout="zh_pinyin", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", segments=[
            {"length": 11, "route": "zh", "layout": "zh_pinyin", "translation_mode": "free"}])
    # the same request on Dàqiān is fine
    ok = encode("hello there", source_language="en", route_language="zh", translation_mode="free")
    assert decode(ok.ciphertext, ok.key) == "hello there"


def test_hand_built_tier2_record_on_zh_pinyin_does_not_decode() -> None:
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    tier2 = free.key["segments"][0]["words"][0]["translation"]
    lexical = encode("hello there", source_language="en", route_language="zh", layout="zh_pinyin")
    key = copy.deepcopy(lexical.key)
    key["segments"][0]["words"] = [{
        "translation": tier2,
        "units": [u for w in lexical.key["segments"][0]["words"] for u in w.get("units", [])],
    }]
    assert key["keypath"] == "1.1"
    validate_key(key)  # schema-valid: the rule is decode's (07 §2)
    with pytest.raises(DecodeError, match="tier-2 translation record is only valid on"):
        decode(lexical.ciphertext, key)


# ============================================ cross-layout units, alphabet

def test_a_daqian_unit_inside_a_pinyin_segment_is_rejected() -> None:
    key = encode("你", source_language="zh", layout="zh_pinyin").key
    assert decode("ni3", key) == "你"
    with pytest.raises(DecodeError, match="not a syllable"):
        decode("su3", key)  # ㄙㄨˇ: spelled fine, but no such syllable
    with pytest.raises(DecodeError, match="not a pinyin spelling"):
        decode("cl3", key)


def test_a_pinyin_unit_inside_a_daqian_segment_is_rejected() -> None:
    key = encode("你", source_language="zh").key
    assert decode("su3", key) == "你"
    with pytest.raises(DecodeError, match="not a syllable"):
        decode("ni3", key)  # ㄙㄛˇ on Dàqiān


@pytest.mark.parametrize("bad", ["Qi3", "n,3", "ni6", "ni0", "N i", "ni;"])
def test_characters_outside_the_pinyin_alphabet_are_rejected(bad: str) -> None:
    key = encode("你", source_language="zh", layout="zh_pinyin").key
    with pytest.raises(DecodeError, match="outside the zh_pinyin alphabet"):
        decode(bad, key)


def test_lookup_rejects_cross_layout_units() -> None:
    from keypath.lookup import lookup

    report = lookup(["su3", "cl3", "ni3", "Q3"], "zh_pinyin")
    entries = [c["surfaces"][0] for c in report["chunks"]]
    assert [e["well_formed"] for e in entries] == [False, False, True, False]
    assert "not a syllable" in entries[0]["error"]
    assert "outside the zh_pinyin alphabet" in entries[3]["error"]


# ================================================== editions (07 §1.5)

@pytest.mark.parametrize("edition", ["editions/v1.0.md", "editions/v1.1.md"])
def test_a_pinyin_key_needs_an_edition_listing_zh_pinyin_tsv(edition: str) -> None:
    import hashlib

    result = encode("你好", source_language="zh", layout="zh_pinyin")
    sha = hashlib.sha256((TABLES / edition).read_bytes()).hexdigest()
    key = dict(result.key, tables_sha256=sha)
    with pytest.raises(KeyValidationError, match=r"\(zh, zh_pinyin\).*zh_pinyin\.tsv"):
        decode(result.ciphertext, key)
    assert sha == V1_0_SHA  # both v1.0 and v1.1 are the v1.0 manifest bytes


@pytest.mark.parametrize("table_present", [True, False], ids=["unlisted", "absent"])
def test_encode_refuses_a_pinyin_key_its_edition_does_not_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, table_present: bool
) -> None:
    """M8 review: on a root whose VERSIONS.md is the v1.1 edition,
    zh_pinyin.tsv may be present but unlisted, or absent.  In both cases
    encode onto zh_pinyin must fail with an EncodeError naming the segment,
    the surface and the table (07 §1.5(b), as decode would), before it reads
    the table.  It must not mint a key its own decoder refuses.  Dàqiān
    still round-trips there, and the CLI writes no key file."""
    root = tmp_path / "tables"
    ignore = ("raw",) if table_present else ("raw", "zh_pinyin.tsv")
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns(*ignore))
    shutil.copyfile(root / "editions" / "v1.1.md", root / "VERSIONS.md")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    unlisted = (r"surface \(zh, zh_pinyin\) reads table zh_pinyin\.tsv, which edition "
                r"VERSIONS\.md does not list")
    with pytest.raises(EncodeError, match="^segment 0: " + unlisted):
        encode("你好", source_language="zh", layout="zh_pinyin")
    with pytest.raises(EncodeError, match="^segment 1: " + unlisted):
        encode("我們你好", source_language="zh", segments=[
            {"length": 2, "route": "zh"},
            {"length": 2, "route": "zh", "layout": "zh_pinyin"},
        ])
    with pytest.raises(EncodeError, match="^segment 0: " + unlisted):
        encode("hello", source_language="en", route_language="zh", layout="zh_pinyin")
    daqian = encode("你好", source_language="zh")
    assert daqian.key["tables_sha256"] == V1_0_SHA
    assert decode(daqian.ciphertext, daqian.key) == "你好"
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "zh", "--layout", "zh_pinyin",
                 "--out", str(key_file), "你好"]) == 1
    assert not key_file.exists()


def test_a_listed_but_missing_zh_pinyin_tsv_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A root whose VERSIONS.md lists zh_pinyin.tsv but lacks the file is
    broken.  Encode and decode on it fail with a TableMismatchError naming
    the table, never a raw FileNotFoundError."""
    minted = encode("你好", source_language="zh", layout="zh_pinyin")
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw", "zh_pinyin.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"^table zh_pinyin\.tsv cannot be read"):
        encode("你好", source_language="zh", layout="zh_pinyin")
    with pytest.raises(TableMismatchError, match=r"zh_pinyin\.tsv"):
        decode(minted.ciphertext, minted.key)


def test_a_1_0_key_cannot_use_zh_pinyin() -> None:
    result = encode("你好", source_language="zh", layout="zh_pinyin")
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        decode(result.ciphertext, dict(result.key, keypath="1.0"))


def test_flipping_a_byte_of_zh_pinyin_tsv_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    result = encode("你好", source_language="zh", layout="zh_pinyin")
    table = root / "zh_pinyin.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    table.write_bytes(bytes(data))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match="zh_pinyin.tsv"):
        decode(result.ciphertext, result.key)
    # a v1.0-edition key never reads or verifies it: challenge-01 still decodes
    key = json.loads((ROOT / "puzzles" / "challenge-01" / "key.json").read_text(encoding="utf-8"))
    assert decode("su3cl3", key) == "你好"


# ========================================================== CLI + demo

def test_cli_encode_readme_example(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "zh", "--layout", "zh_pinyin",
                 "--out", str(key_file), "你好"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "ni3hao3"
    assert main(["decode", "--key", str(key_file), "ni3hao3"]) == 0
    assert capsys.readouterr().out.strip() == "你好"


_NODE_PINYIN = r"""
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
    ("text", "decodes"),
    [
        # bu4 0 and yi4 up to 12: challenge-05 types both
        ("不亦", True),
        # no shipped challenge types ni or hao
        ("你好", False),
    ],
)
def test_demo_never_misreads_a_pinyin_key(text: str, decodes: bool) -> None:
    """M11 (docs/07 §10): the demo's JS decoder reads (zh, zh_pinyin) with
    only the spellings and candidate lists the shipped challenges need.  A
    pinyin key decodes exactly as here, or is refused naming what the demo
    lacks; it is never misread."""
    result = encode(text, source_language="zh", layout="zh_pinyin")
    proc = subprocess.run(
        ["node", "-e", _NODE_PINYIN, str(ROOT / "demo" / "index.html"), result.ciphertext,
         json.dumps(result.key, ensure_ascii=False)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    if decodes:
        assert got == {"ok": decode(result.ciphertext, result.key)}
    else:
        assert "not embedded in this demo" in got["error"], got
