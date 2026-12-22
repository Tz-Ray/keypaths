"""The `zh_cangjie` builder target and the table it wrote (docs/10 §4.1,
§9.1-§9.3, §1.7).

- tables/zh_cangjie.tsv: one row `char<TAB>code` per zh_chars.tsv
  character with a Unihan kCangjie value, code lowercased, in the global zh
  candidate order of 06 §5.1 (derived_freq desc, then code point); no NFC
  filter, so the compatibility ideographs U+FA0C and U+FA0D stay;
- the builder asserts, before writing: kCangjie single-valued, every domain
  code ^[A-Y]{1,5}$, the row and code counts, the largest set, the 78
  uncovered characters, the order, and the §1.7 fingerprints of the
  Cangjie and Quick lists;
- VERSIONS.md gained exactly the Unihan source block and the zh_cangjie.tsv
  entry (every v2.0 byte kept); the write guard refuses the table once
  listed, verify mode rebuilds it from the pinned raw lines or skips;
- a byte flip of zh_cangjie.tsv makes decoding a key of the current edition
  fail naming it.

Synthetic inputs pin each rule.  The pinned raw lines
(tables/raw/unihan-kCangjie.txt, written by scripts/fetch_raw.py) are used
only when present: CI has no raw data and no wordfreq (neither is needed
here).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import statistics
import sys
from pathlib import Path
from types import ModuleType

import pytest

import golden_fingerprint as gf
from keypath import decode, encode, tables
from keypath.editions import parse_manifest
from keypath.errors import TableMismatchError
from manifest_additions import additions, additions_removed

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
RAW = TABLES / "raw"
KCANGJIE_PIN = "fccf1261026d081605dd32c3d5b3fb92d46e76b46952dde822824875a02e0b9a"
KCANTONESE_PIN = "87513d07ef4cc8c92513937caa8e0b449e03e76f6d40aaa6ce75a8a881a5dfe6"
# The committed table's sha256, as VERSIONS.md records it (docs/10 §10 ritual).
ZH_CANGJIE_SHA256 = "ac78acbb07f87d69cff72fc4660805b496df9b6acf18671aaab961f7fd831ed8"
HEADER = (
    "# char\tcode  (Unihan 18.0.0 kCangjie, lowercased, docs/10 §4.1: one row per "
    "zh_chars.tsv character with a code, derived_freq desc then code point; a code's "
    "candidates are its rows in file order)"
)
NOTE = (
    "(Unihan 18.0.0 kCangjie, lowercased, for each zh_chars.tsv character that has one; "
    "docs/10 §4.1 order: derived_freq desc, then code point)"
)
# docs/10 §9.1: constant text, whichever rung scripts/fetch_raw.py used.
UNIHAN_BLOCK = (
    "## Source: Unihan (Cangjie codes, Cantonese readings)\n"
    "\n"
    "- url: https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip\n"
    "- release: 18.0.0\n"
    "- license: Unicode License V3 (notice text https://www.unicode.org/license.txt, sha256 "
    "e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96)\n"
    "- zip sha256 (Unihan.zip, 8,340,649 bytes): "
    "4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e\n"
    "- fallback accepted: https://www.unicode.org/Public/17.0.0/ucd/Unihan.zip, sha256 "
    "f7a48b2b545acfaa77b2d607ae28747404ce02baefee16396c5d2d7a8ef34b5e "
    "(byte-identical field lines)\n"
    "- raw sha256 (unihan-kCangjie.txt, the 29,189 kCangjie data lines of "
    f"Unihan_DictionaryLikeData.txt): {KCANGJIE_PIN}\n"
    "- raw sha256 (unihan-kCantonese.txt, the 29,936 kCantonese data lines of "
    f"Unihan_Readings.txt): {KCANTONESE_PIN}\n"
    "\n"
)
FA0C, FA0D = "兀", "嗀"  # the compatibility ideographs 兀 and 嗀
WU, HU = "兀", "嗀"      # their NFC twins


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_zh_cangjie_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _kcangjie_pinned() -> bool:
    path = RAW / "unihan-kCangjie.txt"
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == KCANGJIE_PIN


needs_kcangjie = pytest.mark.skipif(
    not _kcangjie_pinned(), reason="tables/raw/unihan-kCangjie.txt absent or not the pin"
)


def _committed_rows() -> list[tuple[str, str]]:
    lines = (TABLES / "zh_cangjie.tsv").read_text(encoding="utf-8").split("\n")
    return [(r.split("\t")[0], r.split("\t")[1]) for r in lines[1:-1]]


def _zh_chars_freqs(builder: ModuleType) -> dict[str, int]:
    return builder.zh_chars_freqs((TABLES / "zh_chars.tsv").read_text(encoding="utf-8"))


def _snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()
    }


# ----------------------------------------------------- the Unihan field lines

def test_parse_unihan_field_reads_data_lines_in_file_order(builder: ModuleType) -> None:
    text = "U+4E2D\tkCangjie\tL\nU+20000\tkCangjie\tMVNL\nU+4E00\tkCangjie\tM\n"
    values = builder.parse_unihan_field(text, "kCangjie")
    assert values == {"中": "L", "\U00020000": "MVNL", "一": "M"}
    assert list(values) == ["中", "\U00020000", "一"]


@pytest.mark.parametrize(
    "text, why",
    [
        ("#\tkCangjie\nU+4E00\tkCangjie\tM\n", "line 1 is not a kCangjie data line"),
        ("U+4E00\tkCantonese\tjat1\n", "not a kCangjie data line"),
        ("U+4e00\tkCangjie\tM\n", "not a kCangjie data line"),
        ("U+4E00\tkCangjie\tM\r\n", "not a kCangjie data line"),
        ("U+4E00\tkCangjie\tM\tX\n", "not a kCangjie data line"),
        ("U+1000000\tkCangjie\tM\n", "not a kCangjie data line"),
        ("\nU+4E00\tkCangjie\tM\n", "line 1 is not"),
        ("U+4E00\tkCangjie\tM", "do not end with a newline"),
        ("U+4E00\tkCangjie\tM\nU+4E00\tkCangjie\tMM\n", "U+4E00 is listed twice"),
    ],
    ids=["header-comment", "other-field", "lowercase-hex", "crlf", "extra-tab",
         "7-digit", "blank-line", "no-final-lf", "duplicate"],
)
def test_parse_unihan_field_fails_closed(builder: ModuleType, text: str, why: str) -> None:
    with pytest.raises(builder.BuildError, match=re.escape(why)):
        builder.parse_unihan_field(text, "kCangjie")


def test_kcangjie_must_be_single_valued(builder: ModuleType) -> None:
    builder.require_single_valued({"一": "M", "中": "L"}, "kCangjie")
    for bad in ("M MM", ""):
        with pytest.raises(builder.BuildError, match="kCangjie is not single-valued"):
            builder.require_single_valued({"一": "M", "中": bad}, "kCangjie")


# ------------------------------------------------------------ the rows

def test_derived_freq_is_single_valued_per_character(builder: ModuleType) -> None:
    text = "# char\treading\tderived_freq\n乂\tㄧˋ\t7\n大\tㄉㄚˋ\t90\n乂\tㄞˋ\t7\n"
    assert builder.zh_chars_freqs(text) == {"乂": 7, "大": 90}
    with pytest.raises(builder.BuildError, match="derived_freq is not single-valued"):
        builder.zh_chars_freqs(text + "大\tㄉㄞˋ\t91\n")


def test_rows_are_the_domain_in_s4_1_order_without_an_nfc_filter(builder: ModuleType) -> None:
    """derived_freq desc, then code point; codes lowercased; the domain is
    exactly the zh_chars characters (a code outside it never matters, even a
    malformed one); a character without a code is left out."""
    freqs = {"好": 5, "你": 5, "中": 9, WU: 1, FA0C: 2, "ㄅ": 0}
    cangjie = {"好": "VND", "你": "ONF", "中": "L", WU: "MU", FA0C: "MU", "𠀀": "bad!"}
    rows = builder.zh_cangjie_rows(freqs, cangjie)
    assert rows == [("中", "l"), ("你", "onf"), ("好", "vnd"), (FA0C, "mu"), (WU, "mu")]
    assert ord("你") < ord("好")


@pytest.mark.parametrize("code", ["Z", "ABCDEF", "", "mu", "A1", "ÄB"])
def test_a_domain_code_outside_the_regex_fails(builder: ModuleType, code: str) -> None:
    with pytest.raises(builder.BuildError, match=re.escape("^[A-Y]{1,5}$")):
        builder.zh_cangjie_rows({"一": 3}, {"一": code})


def test_candidate_lists_are_stable_group_bys(builder: ModuleType) -> None:
    rows = [("x", "abc"), ("y", "ac"), ("z", "abc"), ("w", "a")]
    assert builder.group_candidates(rows) == {"abc": ("x", "z"), "ac": ("y",), "a": ("w",)}
    assert builder.group_candidates(rows, builder.quick_code) == {"ac": ("x", "y", "z"),
                                                                  "a": ("w",)}
    assert [builder.quick_code(c) for c in ("a", "ab", "abc", "hbnd", "ybysp")] == [
        "a", "ab", "ac", "hd", "yp"]
    assert tables.quick_code("ybysp") == "yp"  # the loader's rule is the same


def test_the_fingerprint_is_golden_fingerprints_serialization(builder: ModuleType) -> None:
    lists = {"mu": (WU, FA0C), "a": ("日", "曰"), "zz": ("\U00022536",)}
    assert builder.candidate_fingerprint(lists) == gf.sha256_hex(lists)


def test_every_failed_assertion_is_named(builder: ModuleType) -> None:
    freqs = {"日": 9, "曰": 3, "ㄅ": 5}
    rows = builder.zh_cangjie_rows(freqs, {"日": "A", "曰": "A"})
    facts = builder.zh_cangjie_facts(freqs, rows)
    assert (facts["rows"], facts["codes"], facts["largest sets"]) == (2, 1, {"a": "日曰"})
    assert (facts["uncovered"], facts["uncovered bopomofo letters"]) == (1, 1)
    assert facts["uncovered with derived_freq > 3"] == 1
    assert facts["rows out of order"] == 0
    builder.check_zh_cangjie_facts(facts, facts)
    with pytest.raises(builder.BuildError) as info:
        builder.check_zh_cangjie_facts(facts)  # against docs/10's numbers
    for name in ("rows is 2, not 18687", "codes is 1, not 17758",
                 "uncovered with derived_freq > 3 is 1, not 0", "zh_cangjie.candidates_by_code"):
        assert name in str(info.value), name
    unordered = builder.zh_cangjie_facts(freqs, list(reversed(rows)))
    assert unordered["rows out of order"] == 1


def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    assert builder.ZH_CANGJIE_FACTS == {
        "rows": 18_687,
        "codes": 17_758,
        "largest sets": {"ykhaf": "鵁鷟鳼鸆鴍鵺"},
        "uncovered": 78,
        "uncovered bopomofo letters": 37,
        "uncovered supplementary-plane characters": 40,
        "uncovered others": "〇",
        "uncovered with derived_freq > 3": 0,
        "rows out of order": 0,
        "zh_cangjie.candidates_by_code": (
            17_758, "815a2051263015a06648604dff7778332d1a8bafd20cdf279e5562e21e5fd803"),
        "zh_quick.candidates_by_code": (
            646, "da401ee71a28d48883af45fbd7faba1533580e88a0615ac1c1498af8955f2702"),
    }
    spec = (ROOT / "docs" / "10-v3-spec.md").read_text(encoding="utf-8")
    for name, (size, sha) in (
        ("zh_cangjie.candidates_by_code", builder.ZH_CANGJIE_FACTS["zh_cangjie.candidates_by_code"]),
        ("zh_quick.candidates_by_code", builder.ZH_CANGJIE_FACTS["zh_quick.candidates_by_code"]),
    ):
        assert f"| `{name}` | {size:,} | `{sha}` |" in spec, name


# --------------------------------------------------- the committed table

def test_committed_table_shape() -> None:
    data = (TABLES / "zh_cangjie.tsv").read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    lines = data.decode("utf-8").split("\n")
    assert lines[0] == HEADER
    rows = [line.split("\t") for line in lines[1:-1]]
    assert len(rows) == 18_687 and all(len(r) == 2 for r in rows)
    assert len({char for char, _code in rows}) == len(rows)
    for char, code in rows:
        assert len(char) == 1 and re.fullmatch(r"[a-y]{1,5}", code), (char, code)


def test_committed_table_is_the_s4_1_derivation_over_zh_chars(builder: ModuleType) -> None:
    """Every builder assertion, re-measured on the committed table against the
    committed zh_chars.tsv (no raw data needed)."""
    freqs = _zh_chars_freqs(builder)
    rows = _committed_rows()
    assert {char for char, _code in rows} <= set(freqs)
    assert builder.zh_cangjie_facts(freqs, rows) == builder.ZH_CANGJIE_FACTS
    assert (TABLES / "zh_cangjie.tsv").read_text(encoding="utf-8") == builder.zh_cangjie_text(rows)


def test_compatibility_ideographs_rank_in_lists(builder: ModuleType) -> None:
    """docs/10 §4.1: no NFC filter.  嗀 U+55C0 is index 1 of grhne because
    U+FA0D (freq 1) outranks it (freq 0); 兀 U+5140 is index 0 of mu (freq
    224 against U+FA0C's 19).  Quick: U+FA0C mu#41, 兀 mu#18; U+FA0D ge#29,
    嗀 ge#31 (the four pairs that re-encode to their NFC twins)."""
    freqs = _zh_chars_freqs(builder)
    assert (freqs[WU], freqs[FA0C], freqs[FA0D], freqs[HU]) == (224, 19, 1, 0)
    cangjie = tables.zh_cangjie().candidates_by_code
    assert cangjie["grhne"] == (FA0D, HU)
    assert cangjie["mu"] == (WU, FA0C)
    quick = tables.zh_quick().candidates_by_code
    assert (quick["mu"].index(WU), quick["mu"].index(FA0C)) == (18, 41)
    assert (quick["ge"].index(FA0D), quick["ge"].index(HU)) == (29, 31)


def test_measured_list_facts() -> None:
    """docs/10 §4.1-§4.2 "Measured" (informative there, exact here)."""
    freq = {}
    for line in (TABLES / "zh_chars.tsv").read_text(encoding="utf-8").split("\n"):
        if line and not line.startswith("#"):
            char, _reading, value = line.split("\t")
            freq[char] = int(value)

    def stats(lists: dict[str, tuple[str, ...]]) -> tuple[int, float, float, float, int, float]:
        sizes = [len(v) for v in lists.values()]
        mass = sum(freq[c] for v in lists.values() for c in v)
        return (len(lists), round(sizes.count(1) / len(sizes), 4), round(sum(sizes) / len(sizes), 3),
                statistics.median(sizes), max(sizes),
                round(sum(freq[v[0]] for v in lists.values()) / mass, 4))

    cangjie = dict(tables.zh_cangjie().candidates_by_code)
    quick = dict(tables.zh_quick().candidates_by_code)
    assert stats(cangjie) == (17_758, 0.9528, 1.052, 1, 6, 0.9960)
    assert stats(quick)[:5] == (646, 0.0387, 28.927, 26, 105) and stats(quick)[5] == 0.5751
    assert [k for k, v in quick.items() if len(v) == 105] == ["hr"]
    assert "".join(sorted(k for k in cangjie if len(k) == 1)) == "abcdefghijklmnopqrstuvwy"
    with_x = [k for k in cangjie if "x" in k]
    assert (len(with_x), sum(len(cangjie[k]) for k in with_x)) == (698, 713)
    assert not any("z" in k or re.search(r"\d", k) for k in cangjie)
    assert (cangjie["a"], cangjie["k"], cangjie["ybysp"]) == (("日", "曰"), ("大", "乂", "㐅"),
                                                              ("龍", "㡣"))
    assert cangjie["ykhaf"] == tuple("鵁鷟鳼鸆鴍鵺")


def test_loaders_follow_the_root_and_name_a_missing_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def root(name: str, text: str | None) -> Path:
        path = tmp_path / name
        path.mkdir()
        (path / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
        if text is not None:
            (path / "zh_cangjie.tsv").write_text(text, encoding="utf-8")
        return path

    a = root("a", "# h\n日\ta\n明\tab\n曰\ta\n倉\toiar\n")
    b = root("b", "# h\n曰\ta\n日\ta\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    first = tables.zh_cangjie()
    assert dict(first.candidates_by_code) == {"a": ("日", "曰"), "ab": ("明",), "oiar": ("倉",)}
    assert dict(first.code_by_char) == {"日": "a", "明": "ab", "曰": "a", "倉": "oiar"}
    quick = tables.zh_quick()
    assert dict(quick.candidates_by_code) == {"a": ("日", "曰"), "ab": ("明",), "or": ("倉",)}
    assert quick.code_by_char["倉"] == "or"
    monkeypatch.setenv("KEYPATH_TABLES", str(b))
    assert tables.zh_cangjie().candidates_by_code["a"] == ("曰", "日")  # path-keyed (07 §1.6)
    assert tables.zh_quick().candidates_by_code["a"] == ("曰", "日")
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    assert tables.zh_cangjie() == first
    monkeypatch.setenv("KEYPATH_TABLES", str(root("empty", None)))
    for loader in (tables.zh_cangjie, tables.zh_quick):
        with pytest.raises(TableMismatchError, match=r"table zh_cangjie\.tsv cannot be read"):
            loader()


# -------------------------------------------- the pinned raw lines (optional)

@needs_kcangjie
def test_pinned_kcangjie_lines(builder: ModuleType) -> None:
    text = (RAW / "unihan-kCangjie.txt").read_text(encoding="utf-8")
    values = builder.parse_unihan_field(text, "kCangjie")
    assert len(values) == 29_189 == text.count("\n")
    assert not any(" " in v for v in values.values())  # 0 of 29,189: single-valued
    builder.require_single_valued(values, "kCangjie")


@needs_kcangjie
def test_committed_table_is_the_derivation_of_the_pinned_lines(builder: ModuleType) -> None:
    values = builder.parse_unihan_field(
        (RAW / "unihan-kCangjie.txt").read_text(encoding="utf-8"), "kCangjie")
    rows = builder.zh_cangjie_rows(_zh_chars_freqs(builder), values)
    assert (TABLES / "zh_cangjie.tsv").read_text(encoding="utf-8") == builder.zh_cangjie_text(rows)


# ------------------------------------------------------------ the target

def test_zh_cangjie_target(builder: ModuleType) -> None:
    target = builder.TARGETS["zh_cangjie"]
    assert target.outputs == ("zh_cangjie.tsv",)
    assert (target.raws, target.inputs, target.tools) == (
        ("unihan-kCangjie.txt",), ("zh_chars.tsv",), ())
    assert target.notes == {"zh_cangjie.tsv": (NOTE,)}
    assert target.source_block(None) + "\n" == UNIHAN_BLOCK
    assert list(builder.TARGETS)[15] == "zh_cangjie"  # after the ru targets (M10)
    assert builder.RAW_PINS["unihan-kCangjie.txt"] == KCANGJIE_PIN
    assert builder.RAW_PINS["unihan-kCantonese.txt"] == KCANTONESE_PIN
    assert builder.RAW_LINE_COUNTS == {"unihan-kCangjie.txt": 29_189,
                                       "unihan-kCantonese.txt": 29_936}


def test_the_unihan_pins_are_docs_10_s9_1s(builder: ModuleType) -> None:
    spec = (ROOT / "docs" / "10-v3-spec.md").read_text(encoding="utf-8")
    section = spec.split("### 9.1 Pins and ladders", 1)[1].split("### 9.2", 1)[0]
    for value in (builder.UNIHAN_ZIP_SHA256, builder.UNIHAN_FALLBACK_SHA256, KCANGJIE_PIN,
                  KCANTONESE_PIN, builder.UNIHAN_URL, "8,340,649 B", "29,189 lines",
                  "29,936 lines"):
        assert value in section, value
    notice = spec.split("### 9.2 Licensing", 1)[1].split("### 9.3", 1)[0]
    assert f"`{builder.UNICODE_LICENSE_V3_SHA256}`" in notice


def test_zh_cangjie_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "zh_cangjie"]) == builder.EXIT_REFUSED
    assert "refusing to write zh_cangjie.tsv: it is listed in VERSIONS.md" in capsys.readouterr().err
    assert _snapshot(root) == before


def _v2_0_root(tmp_path: Path) -> Path:
    """tables/ as it was at v2.0: VERSIONS.md = editions/v2.0.md, no
    zh_cangjie.tsv, and no edition that lists it."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    (root / "zh_cangjie.tsv").unlink()
    for edition in (root / "editions").iterdir():
        if "zh_cangjie.tsv" in parse_manifest(edition.read_bytes(), edition.name):
            edition.unlink()
    shutil.copyfile(root / "editions" / "v2.0.md", root / "VERSIONS.md")
    return root


@needs_kcangjie
def test_building_from_v2_0_writes_the_committed_table_and_manifest(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _v2_0_root(tmp_path)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(RAW), "zh_cangjie"]) == 0
    assert "both fingerprints hold" in capsys.readouterr().out
    assert (root / "zh_cangjie.tsv").read_bytes() == (TABLES / "zh_cangjie.tsv").read_bytes()
    v20 = (TABLES / "editions" / "v2.0.md").read_text(encoding="utf-8")
    built = (root / "VERSIONS.md").read_text(encoding="utf-8")
    blocks, lines = additions(v20, built)
    assert blocks == [UNIHAN_BLOCK]
    assert lines == [f"- zh_cangjie.tsv: {ZH_CANGJIE_SHA256}", f"  {NOTE}"]
    additions(built, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))  # current extends it


def test_verify_mode_rebuilds_or_skips_zh_cangjie(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the Unihan lines in the raw dir: zh_cangjie is rebuilt
    byte-identically when they are the pin; skipped with the reason when
    their line count is wrong (checked before the hash) or their hash is."""
    raw = tmp_path / "raw"
    raw.mkdir()
    args = ["--tables-dir", str(TABLES), "--raw-dir", str(raw)]
    if _kcangjie_pinned():
        shutil.copyfile(RAW / "unihan-kCangjie.txt", raw / "unihan-kCangjie.txt")
        assert builder.main(args) == 0
        assert "[ok] zh_cangjie.tsv: rebuilt byte-identically" in capsys.readouterr().out
    (raw / "unihan-kCangjie.txt").write_text("U+4E00\tkCangjie\tM\n" * 29_190, encoding="utf-8")
    assert builder.main(args) == 0
    assert ("[skip] zh_cangjie: raw input unihan-kCangjie.txt has 29,190 lines, not the "
            "pinned 29,189") in capsys.readouterr().out
    (raw / "unihan-kCangjie.txt").write_text("U+4E00\tkCangjie\tM\n" * 29_189, encoding="utf-8")
    assert builder.main(args) == 0
    assert re.search(r"\[skip\] zh_cangjie: raw input unihan-kCangjie\.txt has sha256 \S+ not "
                     r"the pin", capsys.readouterr().out)


# ------------------------------------------------ VERSIONS.md (§1.8, §9.1)

def test_versions_md_is_v2_0_plus_the_unihan_block_and_entry_first() -> None:
    """M13 added exactly one source block and one entry (with its note) to
    the v2.0 manifest; later milestones may only add after them."""
    v20 = (TABLES / "editions" / "v2.0.md").read_text(encoding="utf-8")
    current = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    blocks, lines = additions(v20, current)
    assert blocks[:1] == [UNIHAN_BLOCK]
    assert lines[:2] == [f"- zh_cangjie.tsv: {ZH_CANGJIE_SHA256}", f"  {NOTE}"]
    assert additions_removed(current, blocks, lines) == v20  # every v2.0 byte, in place


def test_the_committed_sha256_is_the_tables(builder: ModuleType) -> None:
    listed = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")
    assert listed["zh_cangjie.tsv"] == ZH_CANGJIE_SHA256
    assert hashlib.sha256((TABLES / "zh_cangjie.tsv").read_bytes()).hexdigest() == ZH_CANGJIE_SHA256


# --------------------------------------------------- the byte-flip ritual

def test_flipping_a_byte_of_zh_cangjie_tsv_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table.  A key
    of the v2.0 edition, which does not list it, still decodes."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("你好", source_language="zh")
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    table = root / "zh_cangjie.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape("zh_cangjie.tsv")):
        decode(minted.ciphertext, minted.key)
    challenge = ROOT / "puzzles" / "challenge-06"
    key = json.loads((challenge / "key.json").read_text(encoding="utf-8"))
    assert "zh_cangjie.tsv" not in parse_manifest(
        (root / "editions" / "v2.0.md").read_bytes(), "editions/v2.0.md")
    assert decode((challenge / "ciphertext.txt").read_text(encoding="utf-8"), key) == (
        (challenge / "plaintext.txt").read_text(encoding="utf-8"))
