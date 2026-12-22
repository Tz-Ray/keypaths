"""The `zh_jyutping` builder target and the table it wrote (docs/10 §4.4,
§9.1-§9.3, §1.4, §1.7; M16).

- tables/zh_jyutping.tsv: one row `char<TAB>reading` per zh_chars.tsv
  character with a Unihan kCantonese value, the reading as written, in the
  §4.1 row order (derived_freq desc, then code point); a reading's
  candidates are the stable group-by of the rows by reading;
- the builder asserts, before writing: kCantonese single-valued, every value
  ^[a-z]{1,6}[1-6]$, 18,378 rows, 1,716 readings, 387 uncovered zh
  characters, the order, and the §1.7 fingerprint of
  zh_jyutping.candidates_by_reading;
- VERSIONS.md gained exactly the zh_jyutping.tsv entry (with its note) after
  zh_eten.tsv's, and no source block: M13's Unihan block already pins the
  kCantonese lines; the new edition's 6-byte prefix is unique; the write
  guard refuses the table once listed; verify mode rebuilds it from the
  pinned raw lines or skips;
- a byte flip of zh_jyutping.tsv makes decoding a Jyutping key fail naming
  it.

Synthetic inputs pin each rule.  The pinned raw lines
(tables/raw/unihan-kCantonese.txt, written by scripts/fetch_raw.py) are
used only when present: CI has no raw data (and no wordfreq, which is not
needed here).
"""
from __future__ import annotations

import hashlib
import importlib.util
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
from keypath.editions import manifest_files, parse_manifest
from keypath.errors import TableMismatchError
from manifest_additions import additions

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
RAW = TABLES / "raw"
SPEC = ROOT / "docs" / "10-v3-spec.md"
# The manifest M16 froze (tag v2.4): VERSIONS.md as M16 left it, before M17
# appended its source block and tables.
M16_MANIFEST = TABLES / "editions" / "v2.4.md"
KCANTONESE_PIN = "87513d07ef4cc8c92513937caa8e0b449e03e76f6d40aaa6ce75a8a881a5dfe6"
FINGERPRINT = (1_716, "c4c5d96cd6251fbf209a5b3db3c0c45955449931ab6e4e73f8ee3c275ec1fd36")
HEADER = (
    "# char\treading  (Unihan 18.0.0 kCantonese, as written, docs/10 §4.4: one row per "
    "zh_chars.tsv character with a reading, derived_freq desc then code point; a reading's "
    "candidates are its rows in file order)"
)
NOTE = (
    "(Unihan 18.0.0 kCantonese, as written, for each zh_chars.tsv character that has one; "
    "docs/10 §4.4 order: derived_freq desc, then code point)"
)


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_zh_jyutping_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _kcantonese_pinned() -> bool:
    path = RAW / "unihan-kCantonese.txt"
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == KCANTONESE_PIN


needs_kcantonese = pytest.mark.skipif(
    not _kcantonese_pinned(), reason="tables/raw/unihan-kCantonese.txt absent or not the pin"
)


def _committed_rows() -> list[tuple[str, str]]:
    lines = (TABLES / "zh_jyutping.tsv").read_text(encoding="utf-8").split("\n")
    return [(r.split("\t")[0], r.split("\t")[1]) for r in lines[1:-1]]


def _zh_chars_freqs(builder: ModuleType) -> dict[str, int]:
    return builder.zh_chars_freqs((TABLES / "zh_chars.tsv").read_text(encoding="utf-8"))


def _snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()
    }


def _entry() -> list[str]:
    sha = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")["zh_jyutping.tsv"]
    return [f"- zh_jyutping.tsv: {sha}", f"  {NOTE}"]


# ----------------------------------------------------- the kCantonese lines

def test_parse_unihan_field_reads_kcantonese_lines(builder: ModuleType) -> None:
    text = "U+4F60\tkCantonese\tnei5\nU+597D\tkCantonese\thou2\nU+20000\tkCantonese\tho1\n"
    values = builder.parse_unihan_field(text, "kCantonese")
    assert values == {"你": "nei5", "好": "hou2", "\U00020000": "ho1"}
    with pytest.raises(builder.BuildError, match="not a kCantonese data line"):
        builder.parse_unihan_field("U+4E00\tkCangjie\tM\n", "kCantonese")
    with pytest.raises(builder.BuildError, match="line 1 is not a kCantonese data line"):
        builder.parse_unihan_field("#\tkCantonese\nU+4F60\tkCantonese\tnei5\n", "kCantonese")


def test_kcantonese_must_be_single_valued(builder: ModuleType) -> None:
    """§4.4: one reading per character (UAX #38: "the most customary
    jyutping reading"); a space would separate several."""
    builder.require_single_valued({"你": "nei5", "好": "hou2"}, "kCantonese")
    for bad in ("hou2 hou3", ""):
        with pytest.raises(builder.BuildError, match="kCantonese is not single-valued"):
            builder.require_single_valued({"你": "nei5", "好": bad}, "kCantonese")


# ------------------------------------------------------------ the rows

def test_rows_are_the_domain_in_s4_1_order(builder: ModuleType) -> None:
    """derived_freq desc, then code point; readings as written; a character
    outside zh_chars.tsv never reaches the table; one without a reading is
    left out (tier 3 on the surface)."""
    freqs = {"好": 5, "你": 5, "中": 9, "〇": 7, "ㄅ": 0}
    cantonese = {"好": "hou2", "你": "nei5", "中": "zung1", "〇": "ling4", "𠀀": "hau1"}
    rows = builder.zh_jyutping_rows(freqs, cantonese)
    assert rows == [("中", "zung1"), ("〇", "ling4"), ("你", "nei5"), ("好", "hou2")]
    assert ord("你") < ord("好")


@pytest.mark.parametrize("value", ["HOU2", "hou", "hou7", "hou0", "2", "abcdefg1", "hóu2",
                                   "hou22", "h-u2"])
def test_every_value_must_be_well_formed(builder: ModuleType, value: str) -> None:
    """§4.4: every value matches ^[a-z]{1,6}[1-6]$ — even one of a character
    outside the zh_chars.tsv domain."""
    with pytest.raises(builder.BuildError, match=re.escape("^[a-z]{1,6}[1-6]$")):
        builder.zh_jyutping_rows({"一": 3}, {"一": "jat1", "\U00020000": value})


def test_candidate_lists_are_the_stable_group_by(builder: ModuleType) -> None:
    rows = [("好", "hou2"), ("你", "nei5"), ("恏", "hou2"), ("您", "nei5")]
    assert builder.group_candidates(rows) == {"hou2": ("好", "恏"), "nei5": ("你", "您")}


def test_every_failed_assertion_is_named(builder: ModuleType) -> None:
    freqs = {"好": 9, "恏": 3, "ㄅ": 5}
    cantonese = {"好": "hou2", "恏": "hou2", "\U00020000": "hou3"}
    rows = builder.zh_jyutping_rows(freqs, cantonese)
    facts = builder.zh_jyutping_facts(cantonese, freqs, rows)
    assert facts["values"] == 3 and facts["values outside ^[a-z]{1,6}[1-6]$"] == 0
    assert (facts["rows"], facts["readings"], facts["largest set"]) == (2, 1, ("hou2", 2))
    assert (facts["uncovered"], facts["rows out of order"]) == (1, 0)
    builder.check_zh_jyutping_facts(facts, facts)
    with pytest.raises(builder.BuildError) as info:
        builder.check_zh_jyutping_facts(facts)  # against docs/10's numbers
    for name in ("rows is 2, not 18378", "readings is 1, not 1716", "uncovered is 1, not 387",
                 "zh_jyutping.candidates_by_reading"):
        assert name in str(info.value), name
    unordered = builder.zh_jyutping_facts(cantonese, freqs, list(reversed(rows)))
    assert unordered["rows out of order"] == 1
    ill = builder.zh_jyutping_facts({"好": "HOU2"}, {"好": 1}, [("好", "HOU2")])
    assert ill["values outside ^[a-z]{1,6}[1-6]$"] == 1


def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    assert builder.ZH_JYUTPING_FACTS == {
        "values": 29_936,
        "values outside ^[a-z]{1,6}[1-6]$": 0,
        "rows": 18_378,
        "readings": 1_716,
        "largest set": ("jyu4", 113),
        "uncovered": 387,
        "rows out of order": 0,
        "zh_jyutping.candidates_by_reading": FINGERPRINT,
    }
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    size, sha = FINGERPRINT
    assert f"| `zh_jyutping.candidates_by_reading` | {size:,} | `{sha}` |" in spec
    section = " ".join(SPEC.read_text(encoding="utf-8").split(
        "### 4.4 Cantonese Jyutping", 1)[1].split("## 5.", 1)[0].split())
    for fact in ("kCantonese single-valued (0 of 29,936 values contains a space)",
                 "every value matches `^[a-z]{1,6}[1-6]$`", "18,378 rows", "1,716 readings",
                 "387 zh characters uncovered (tier-3)", "max 113 (`jyu4`)"):
        assert fact in section, fact


# --------------------------------------------------- the committed table

def test_committed_table_shape() -> None:
    data = (TABLES / "zh_jyutping.tsv").read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    lines = data.decode("utf-8").split("\n")
    assert lines[0] == HEADER
    rows = [line.split("\t") for line in lines[1:-1]]
    assert len(rows) == 18_378 and all(len(r) == 2 for r in rows)
    assert len({char for char, _reading in rows}) == len(rows)
    for char, reading in rows:
        assert len(char) == 1 and re.fullmatch(r"[a-z]{1,6}[1-6]", reading), (char, reading)


def test_committed_table_is_the_s4_4_derivation_over_zh_chars(builder: ModuleType) -> None:
    """Every builder assertion but the raw value count, re-measured on the
    committed table against the committed zh_chars.tsv (no raw data needed)."""
    freqs = _zh_chars_freqs(builder)
    rows = _committed_rows()
    assert {char for char, _reading in rows} <= set(freqs)
    facts = builder.zh_jyutping_facts(dict(rows), freqs, rows)
    expected = dict(builder.ZH_JYUTPING_FACTS, values=len(rows))
    assert facts == expected
    assert (TABLES / "zh_jyutping.tsv").read_text(encoding="utf-8") == builder.zh_jyutping_text(rows)


def test_one_reading_per_character_never_a_word_reading() -> None:
    """§4.4: 行 = hang4 (so 銀行 is ngan4hang4), 話 = waa6."""
    by_char = tables.zh_jyutping().reading_by_char
    assert (by_char["行"], by_char["話"], by_char["銀"]) == ("hang4", "waa6", "ngan4")
    assert (by_char["你"], by_char["好"], by_char["詩"]) == ("nei5", "hou2", "si1")


def test_measured_list_facts() -> None:
    """docs/10 §4.4 "Measured" (informative there, exact here): 13.4%
    singletons, median set 7, max 113 (jyu4), frequency-weighted rank-0
    share 73.1%."""
    freq: dict[str, int] = {}
    for line in (TABLES / "zh_chars.tsv").read_text(encoding="utf-8").split("\n"):
        if line and not line.startswith("#"):
            char, _reading, value = line.split("\t")
            freq[char] = int(value)
    lists = dict(tables.zh_jyutping().candidates_by_reading)
    sizes = [len(v) for v in lists.values()]
    mass = sum(freq[c] for v in lists.values() for c in v)
    assert len(lists) == 1_716
    assert round(sizes.count(1) / len(sizes), 3) == 0.134
    assert statistics.median(sizes) == 7 and max(sizes) == 113
    assert [k for k, v in lists.items() if len(v) == 113] == ["jyu4"]
    assert round(sum(freq[v[0]] for v in lists.values()) / mass, 3) == 0.731
    assert (lists["nei5"][0], len(lists["nei5"])) == ("你", 14)
    assert (len(lists["zung1"]), len(lists["jyu4"])) == (69, 113)
    assert lists["hou2"] == ("好", "恏")


def test_the_uncovered_characters_are_tier_3_material() -> None:
    """387 zh_chars.tsv characters have no kCantonese value; among them the
    37 bopomofo letters and 〇."""
    covered = set(tables.zh_jyutping().reading_by_char)
    uncovered = [c for c in tables.zh_chars().readings_by_char if c not in covered]
    assert len(uncovered) == 387
    assert sum(0x3100 <= ord(c) < 0x3130 for c in uncovered) == 37
    assert "〇" in uncovered and "\U00022536" in uncovered
    # §4.1: the compatibility ideographs U+FA0C and U+FA0D have no kCantonese
    assert "\uFA0C" in uncovered and "\uFA0D" in uncovered


def test_loaders_follow_the_root_and_name_a_missing_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def root(name: str, text: str | None) -> Path:
        path = tmp_path / name
        path.mkdir()
        (path / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
        if text is not None:
            (path / "zh_jyutping.tsv").write_text(text, encoding="utf-8")
        return path

    a = root("a", "# h\n好\thou2\n你\tnei5\n恏\thou2\n")
    b = root("b", "# h\n恏\thou2\n好\thou2\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    first = tables.zh_jyutping()
    assert dict(first.candidates_by_reading) == {"hou2": ("好", "恏"), "nei5": ("你",)}
    assert dict(first.reading_by_char) == {"好": "hou2", "你": "nei5", "恏": "hou2"}
    monkeypatch.setenv("KEYPATH_TABLES", str(b))
    assert tables.zh_jyutping().candidates_by_reading["hou2"] == ("恏", "好")  # path-keyed
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    assert tables.zh_jyutping() == first
    monkeypatch.setenv("KEYPATH_TABLES", str(root("empty", None)))
    with pytest.raises(TableMismatchError, match=r"table zh_jyutping\.tsv cannot be read"):
        tables.zh_jyutping()


def test_the_loader_reproduces_the_fingerprint() -> None:
    lists = tables.zh_jyutping().candidates_by_reading
    assert (gf.size_of(lists), gf.sha256_hex(lists)) == FINGERPRINT


# -------------------------------------------- the pinned raw lines (optional)

@needs_kcantonese
def test_pinned_kcantonese_lines(builder: ModuleType) -> None:
    text = (RAW / "unihan-kCantonese.txt").read_text(encoding="utf-8")
    values = builder.parse_unihan_field(text, "kCantonese")
    assert len(values) == 29_936 == text.count("\n")
    assert not any(" " in v for v in values.values())  # 0 of 29,936: single-valued
    builder.require_single_valued(values, "kCantonese")
    assert all(re.fullmatch(r"[a-z]{1,6}[1-6]", v) for v in values.values())


@needs_kcantonese
def test_committed_table_is_the_derivation_of_the_pinned_lines(builder: ModuleType) -> None:
    values = builder.parse_unihan_field(
        (RAW / "unihan-kCantonese.txt").read_text(encoding="utf-8"), "kCantonese")
    freqs = _zh_chars_freqs(builder)
    rows = builder.zh_jyutping_rows(freqs, values)
    assert builder.zh_jyutping_facts(values, freqs, rows) == builder.ZH_JYUTPING_FACTS
    assert (TABLES / "zh_jyutping.tsv").read_text(encoding="utf-8") == builder.zh_jyutping_text(rows)


# ------------------------------------------------------------ the target

def test_zh_jyutping_target(builder: ModuleType) -> None:
    """docs/10 §9.3: raw the kCantonese lines, input zh_chars.tsv, no tool,
    and no source block (M13's Unihan block pins the lines already)."""
    target = builder.TARGETS["zh_jyutping"]
    assert target.outputs == ("zh_jyutping.tsv",)
    assert (target.raws, target.inputs, target.tools, target.source_block) == (
        ("unihan-kCantonese.txt",), ("zh_chars.tsv",), (), None)
    assert target.notes == {"zh_jyutping.tsv": (NOTE,)}
    assert builder.ZH_JYUTPING_NOTE == NOTE
    names = list(builder.TARGETS)
    assert names.index("zh_jyutping") == names.index("zh_eten") + 1
    assert builder.RAW_PINS["unihan-kCantonese.txt"] == KCANTONESE_PIN
    assert builder.RAW_LINE_COUNTS["unihan-kCantonese.txt"] == 29_936
    # the Unihan block (M13) is where the kCantonese lines are pinned
    block = builder.TARGETS["zh_cangjie"].source_block(None)
    assert (f"- raw sha256 (unihan-kCantonese.txt, the 29,936 kCantonese data lines of "
            f"Unihan_Readings.txt): {KCANTONESE_PIN}") in block.split("\n")


def test_zh_jyutping_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "zh_jyutping"]) == builder.EXIT_REFUSED
    assert ("refusing to write zh_jyutping.tsv: it is listed in VERSIONS.md"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def _before_jyutping_root(tmp_path: Path) -> Path:
    """tables/ as it was just before the zh_jyutping build: the M16 manifest
    (editions/v2.4.md; the live VERSIONS.md extends it since M17) cut right
    before the zh_jyutping.tsv entry (v2.3 plus the ETen entry), no
    zh_jyutping.tsv, and no edition that lists it."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    (root / "zh_jyutping.tsv").unlink()
    for edition in (root / "editions").iterdir():
        if "zh_jyutping.tsv" in parse_manifest(edition.read_bytes(), edition.name):
            edition.unlink()
    current = M16_MANIFEST.read_text(encoding="utf-8")
    cut = current[: current.index("- zh_jyutping.tsv: ")]
    (root / "VERSIONS.md").write_text(cut, encoding="utf-8")
    v23 = (TABLES / "editions" / "v2.3.md").read_text(encoding="utf-8")
    blocks, lines = additions(v23, cut)
    assert blocks == [] and [line.split(":")[0] for line in lines[::2]] == ["- zh_eten.tsv"]
    return root


@needs_kcantonese
def test_building_writes_the_committed_table_and_the_entry(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_jyutping_root(tmp_path)
    before = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(RAW), "zh_jyutping"]) == 0
    out = capsys.readouterr().out
    assert ("[..] zh_jyutping: 29,936 kCantonese values, all single-valued and "
            "^[a-z]{1,6}[1-6]$; 18,378 rows over 1,716 readings (largest set jyu4, 113); "
            "387 zh_chars characters uncovered; the fingerprint holds") in out
    assert (root / "zh_jyutping.tsv").read_bytes() == (TABLES / "zh_jyutping.tsv").read_bytes()
    built = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert additions(before, built) == ([], _entry())
    # the committed VERSIONS.md extends this build (a later M16 table follows it)
    additions(built, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))


def test_the_target_needs_the_raw_lines(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_jyutping_root(tmp_path)
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(tmp_path / "no-raw"),
                         "zh_jyutping"]) == builder.EXIT_FAIL
    assert ("cannot build zh_jyutping: raw input unihan-kCantonese.txt is missing"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


@needs_kcantonese
def test_the_builder_writes_nothing_when_an_assertion_fails(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _before_jyutping_root(tmp_path)
    before = _snapshot(root)
    monkeypatch.setitem(builder.ZH_JYUTPING_FACTS, "readings", 1_717)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(RAW),
                         "zh_jyutping"]) == builder.EXIT_FAIL
    assert ("build failed: zh_jyutping assertions failed: readings is 1716, not 1717"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def test_verify_mode_rebuilds_or_skips_zh_jyutping(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the kCantonese lines in the raw dir: zh_jyutping is rebuilt
    byte-identically when they are the pin; skipped with the reason when
    their line count is wrong (checked before the hash) or their hash is."""
    raw = tmp_path / "raw"
    raw.mkdir()
    args = ["--tables-dir", str(TABLES), "--raw-dir", str(raw)]
    if _kcantonese_pinned():
        shutil.copyfile(RAW / "unihan-kCantonese.txt", raw / "unihan-kCantonese.txt")
        assert builder.main(args) == 0
        assert "[ok] zh_jyutping.tsv: rebuilt byte-identically" in capsys.readouterr().out
    line = "U+4F60\tkCantonese\tnei5\n"
    (raw / "unihan-kCantonese.txt").write_text(line * 29_937, encoding="utf-8")
    assert builder.main(args) == 0
    assert ("[skip] zh_jyutping: raw input unihan-kCantonese.txt has 29,937 lines, not the "
            "pinned 29,936") in capsys.readouterr().out
    (raw / "unihan-kCantonese.txt").write_text(line * 29_936, encoding="utf-8")
    assert builder.main(args) == 0
    assert re.search(r"\[skip\] zh_jyutping: raw input unihan-kCantonese\.txt has sha256 \S+ "
                     r"not the pin", capsys.readouterr().out)


# ------------------------------------------------ VERSIONS.md (§1.4, §1.8, §9.1)

def test_versions_md_gained_exactly_the_jyutping_entry_after_eten() -> None:
    """No source block (§9.1: the Unihan block already pins kCantonese); the
    entry right after zh_eten.tsv's.  Read on the M16 manifest (v2.4), which
    the live VERSIONS.md extends."""
    v23 = (TABLES / "editions" / "v2.3.md").read_text(encoding="utf-8")
    current = M16_MANIFEST.read_text(encoding="utf-8")
    additions(current, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))
    blocks, lines = additions(v23, current)
    assert blocks == []
    assert lines[2:4] == _entry()
    listed = parse_manifest(current.encode("utf-8"), "VERSIONS.md")
    assert list(listed).index("zh_jyutping.tsv") == list(listed).index("zh_eten.tsv") + 1
    assert current.count("## Source: Unihan") == 1


def test_the_edition_prefixes_stay_unique() -> None:
    """§1.4: VERSIONS.md and every edition file have pairwise-distinct
    6-byte prefixes (deduplicated by sha256)."""
    shas = {hashlib.sha256(path.read_bytes()).hexdigest() for _n, path in manifest_files(TABLES)}
    assert len({sha[:12] for sha in shas}) == len(shas)


def test_the_license_row_is_the_combined_unihan_row() -> None:
    """§9.2: one row for zh_cangjie.tsv and zh_jyutping.tsv."""
    text = (TABLES / "LICENSES.md").read_text(encoding="utf-8")
    rows = [line for line in text.split("\n") if line.startswith("| `")]
    (row,) = [r for r in rows if "`zh_jyutping.tsv`" in r]
    assert row == ("| `zh_cangjie.tsv`, `zh_jyutping.tsv` | Unihan kCangjie / kCantonese; "
                   "character set and order from `zh_chars.tsv` | Unicode License V3 (codes, "
                   "readings) and LGPL-2.1-or-later (set, order) |")
    unihan = text.split("## Source: Unihan (Cangjie codes, Cantonese readings)\n", 1)[1]
    tables_line = " ".join(unihan.split("- license:", 1)[0].split())
    assert "`zh_jyutping.tsv` (the kCantonese readings, as written" in tables_line


# --------------------------------------------------- the byte-flip ritual

def test_flipping_a_byte_of_zh_jyutping_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("你好", source_language="zh", layout="zh_jyutping")
    assert minted.ciphertext == "nei5hou2"
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    table = root / "zh_jyutping.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape("zh_jyutping.tsv")):
        decode(minted.ciphertext, minted.key)
