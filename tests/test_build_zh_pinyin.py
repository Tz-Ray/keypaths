"""The `zh_pinyin` builder target (docs/07 §5, §1.8).

- The §5 spelling rules, case by case (bopomofo base syllable -> a-z).
- Checks (a) total + injective over every base in zh_chars.tsv, (b) the
  CC-CEDICT syllable allowlist, (c) the CC-CEDICT agreement cross-check —
  (b) and (c) only against the v1.0-pinned raw snapshot, else skipped with
  a note.  The recorded measurements are pinned
  here, so the log and the code cannot drift apart.
- The committed tables/zh_pinyin.tsv is exactly the derivation; the frozen
  v1.2 edition is the v1.1 manifest byte-for-byte plus the zh_pinyin
  lines, and VERSIONS.md is every frozen edition plus later additions.
"""
from __future__ import annotations

import hashlib
import importlib.util
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest
from manifest_additions import additions, additions_removed

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
CEDICT = TABLES / "raw" / "cedict_ts.u8"
CEDICT_PIN = "30d83001458fb039cf2ab985ea834b729e2c2f12ce2cf3103e1814ee72ad2207"


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_zh_pinyin_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _pinned_cedict() -> bool:
    return CEDICT.is_file() and hashlib.sha256(CEDICT.read_bytes()).hexdigest() == CEDICT_PIN


needs_cedict = pytest.mark.skipif(
    not _pinned_cedict(), reason="tables/raw/cedict_ts.u8 absent or not the v1.0 pin"
)


# ------------------------------------------------------ §5 spelling rules

SPELLINGS = {
    # after an initial: iu ui un ong iong
    "ㄉㄧㄡ": "diu", "ㄋㄧㄡ": "niu", "ㄍㄨㄟ": "gui", "ㄉㄨㄣ": "dun", "ㄓㄨㄣ": "zhun",
    "ㄉㄨㄥ": "dong", "ㄓㄨㄥ": "zhong", "ㄒㄩㄥ": "xiong", "ㄐㄩㄥ": "jiong",
    "ㄑㄩㄥ": "qiong",
    # zero-initial forms, exactly the §5 list
    "ㄧ": "yi", "ㄧㄚ": "ya", "ㄧㄛ": "yo", "ㄧㄝ": "ye", "ㄧㄞ": "yai", "ㄧㄠ": "yao",
    "ㄧㄡ": "you", "ㄧㄢ": "yan", "ㄧㄣ": "yin", "ㄧㄤ": "yang", "ㄧㄥ": "ying",
    "ㄨ": "wu", "ㄨㄚ": "wa", "ㄨㄛ": "wo", "ㄨㄞ": "wai", "ㄨㄟ": "wei", "ㄨㄢ": "wan",
    "ㄨㄣ": "wen", "ㄨㄤ": "wang", "ㄨㄥ": "weng",
    "ㄩ": "yu", "ㄩㄝ": "yue", "ㄩㄢ": "yuan", "ㄩㄣ": "yun", "ㄩㄥ": "yong",
    # the sibilants alone
    "ㄓ": "zhi", "ㄔ": "chi", "ㄕ": "shi", "ㄖ": "ri", "ㄗ": "zi", "ㄘ": "ci", "ㄙ": "si",
    # ü after ㄌ/ㄋ is v; after ㄐㄑㄒ it is u
    "ㄌㄩ": "lv", "ㄌㄩㄝ": "lve", "ㄌㄩㄢ": "lvan", "ㄋㄩ": "nv", "ㄋㄩㄝ": "nve",
    "ㄐㄩ": "ju", "ㄒㄩㄝ": "xue", "ㄒㄩㄢ": "xuan", "ㄑㄩㄣ": "qun", "ㄐㄩㄝ": "jue",
    # the other bare initials: their letter alone
    "ㄅ": "b", "ㄆ": "p", "ㄇ": "m", "ㄈ": "f", "ㄉ": "d", "ㄊ": "t", "ㄋ": "n",
    "ㄌ": "l", "ㄍ": "g", "ㄎ": "k", "ㄏ": "h", "ㄐ": "j", "ㄑ": "q", "ㄒ": "x",
    # ê
    "ㄝ": "eh",
    # plain finals, alone and after an initial
    "ㄚ": "a", "ㄛ": "o", "ㄜ": "e", "ㄞ": "ai", "ㄟ": "ei", "ㄠ": "ao", "ㄡ": "ou",
    "ㄢ": "an", "ㄣ": "en", "ㄤ": "ang", "ㄥ": "eng", "ㄦ": "er",
    "ㄋㄧ": "ni", "ㄏㄠ": "hao", "ㄓㄜ": "zhe", "ㄙㄨㄛ": "suo", "ㄅㄨ": "bu",
    "ㄋㄥ": "neng", "ㄓㄨㄤ": "zhuang", "ㄍㄨㄚ": "gua", "ㄎㄨㄞ": "kuai",
    "ㄌㄧㄚ": "lia", "ㄋㄧㄚ": "nia", "ㄈㄨㄥ": "fong", "ㄈㄧㄠ": "fiao",
    "ㄌㄧㄤ": "liang", "ㄑㄧㄥ": "qing", "ㄅㄧㄣ": "bin", "ㄊㄧㄝ": "tie",
    "ㄕㄟ": "shei", "ㄌㄛ": "lo", "ㄏㄥ": "heng", "ㄖㄨㄢ": "ruan",
}


@pytest.mark.parametrize("base, spelling", sorted(SPELLINGS.items()))
def test_s5_spelling_rules(builder: ModuleType, base: str, spelling: str) -> None:
    assert builder.pinyin_spelling(base) == spelling


@pytest.mark.parametrize(
    "base",
    ["", "ㄅㄩ", "ㄓㄩ", "ㄓㄧ", "ㄙㄧㄠ", "ㄐㄨ", "ㄑㄚ", "ㄒㄨㄥ", "ㄉㄩㄥ", "ㄌㄩㄥ", "ㄍㄝ",
     "ㄦㄚ", "ㄅㄦ", "ㄋˇ", "x", "ㄋㄧㄧ"],
)
def test_unspellable_bases_fail(builder: ModuleType, base: str) -> None:
    with pytest.raises(builder.BuildError):
        builder.pinyin_spelling(base)


# ----------------------------------------------- (a) total and injective

def _zh_chars_text(*rows: tuple[str, str]) -> str:
    return "# char\treading\tderived_freq\n" + "".join(f"{c}\t{r}\t1\n" for c, r in rows)


def test_rows_are_sorted_bases_toneless(builder: ModuleType) -> None:
    text = _zh_chars_text(("你", "ㄋㄧˇ"), ("妮", "ㄋㄧ"), ("好", "ㄏㄠˇ"), ("的", "ㄉㄜ˙"),
                          ("八", "ㄅㄚ"))
    assert builder.zh_pinyin_rows(text) == [
        ("ㄅㄚ", "ba"), ("ㄉㄜ", "de"), ("ㄋㄧ", "ni"), ("ㄏㄠ", "hao"),
    ]


def test_not_total_fails_naming_the_base(builder: ModuleType) -> None:
    with pytest.raises(builder.BuildError, match="not total.*ㄅㄩ"):
        builder.zh_pinyin_rows(_zh_chars_text(("你", "ㄋㄧˇ"), ("?", "ㄅㄩˊ")))


def test_tone_mark_must_be_final(builder: ModuleType) -> None:
    with pytest.raises(builder.BuildError, match="not total.*ㄋˇㄧ"):
        builder.zh_pinyin_rows(_zh_chars_text(("?", "ㄋˇㄧ")))


def test_not_injective_fails_naming_both_bases(
    builder: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(builder.ZH_PINYIN_BARE_FINALS, "ㄝ", "e")  # collides with ㄜ
    with pytest.raises(builder.BuildError, match="not injective.*ㄜ.*ㄝ"):
        builder.zh_pinyin_rows(_zh_chars_text(("誒", "ㄝˋ"), ("鵝", "ㄜˊ")))


def test_committed_table_is_the_derivation_and_total(builder: ModuleType) -> None:
    zh_chars = (TABLES / "zh_chars.tsv").read_text(encoding="utf-8")
    rows = builder.zh_pinyin_rows(zh_chars)
    committed = (TABLES / "zh_pinyin.tsv").read_text(encoding="utf-8")
    assert committed == builder.zh_pinyin_text(rows)
    bases = {
        line.split("\t")[1].rstrip("ˊˇˋ˙")
        for line in zh_chars.splitlines()
        if line and not line.startswith("#")
    }
    assert [b for b, _ in rows] == sorted(bases)
    assert len(rows) == 429
    spellings = [s for _, s in rows]
    assert len(set(spellings)) == len(spellings)
    assert all(s and set(s) <= set("abcdefghijklmnopqrstuvwxyz") for s in spellings)
    assert b"\r" not in (TABLES / "zh_pinyin.tsv").read_bytes()


# ------------------------------------------------ (b) and (c): CC-CEDICT

ALLOWLIST = {
    "b", "p", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q", "x",
    "eh", "fong", "lvan", "nia", "yai",
}


def test_allowlist_is_recorded_with_reasons(builder: ModuleType) -> None:
    assert set(builder.ZH_PINYIN_ALLOWLIST) == ALLOWLIST
    assert all(reason.strip() for reason in builder.ZH_PINYIN_ALLOWLIST.values())


@needs_cedict
def test_b_absent_spellings_are_exactly_the_allowlist(builder: ModuleType) -> None:
    rows = builder.zh_pinyin_rows((TABLES / "zh_chars.tsv").read_text(encoding="utf-8"))
    cedict = builder.parse_cedict_pinyin(CEDICT)
    assert {s for _, s in rows if s not in cedict.syllables} == ALLOWLIST
    assert "m" in cedict.syllables and "lv" in cedict.syllables  # 呣 m2, 旅 lu:3
    assert "k" not in cedict.syllables  # a toneless Latin letter (卡拉OK) is not a syllable


@needs_cedict
def test_c_cross_check_matches_the_recorded_measurement(builder: ModuleType) -> None:
    zh_chars = (TABLES / "zh_chars.tsv").read_text(encoding="utf-8")
    rows = builder.zh_pinyin_rows(zh_chars)
    result = builder.cedict_cross_check(zh_chars, dict(rows), builder.parse_cedict_pinyin(CEDICT))
    assert (result.population, result.agree, result.tone_differs) == (7539, 7341, 156)
    assert result.rate >= 0.95
    classes = [d.cls for d in result.disagreements]
    assert (classes.count("lexical"), classes.count("other")) == (194, 4)
    others = {d.char: d.cedict for d in result.disagreements if d.cls == "other"}
    assert others == {"粨": ("bai3mi3",), "働": ("xx5",), "嗲": ("dia3",), "噷": ("hm5",)}
    lexical = {d.char: (d.rule, d.cedict) for d in result.disagreements if d.cls == "lexical"}
    assert lexical["垃"] == ("le4", ("la1",))
    assert "息" in {c for c, _r, _t in result.tone_examples}


def test_cross_check_fails_below_95_percent(builder: ModuleType, tmp_path: Path) -> None:
    cedict = tmp_path / "cedict_ts.u8"
    cedict.write_text(
        "# test\n你 你 [ni3] /you/\n好 好 [hao3] /good/\n他 他 [ta1] /he/\n",
        encoding="utf-8",
    )
    zh_chars = _zh_chars_text(("你", "ㄋㄧˇ"), ("好", "ㄏㄠˇ"), ("他", "ㄊㄚ"), ("她", "ㄊㄚ"))
    rows = builder.zh_pinyin_rows(zh_chars)
    parsed = builder.parse_cedict_pinyin(cedict)
    ok = builder.cedict_cross_check(zh_chars, dict(rows), parsed)
    assert (ok.population, ok.agree, ok.rate) == (3, 3, 1.0)
    bad = builder.cedict_cross_check(
        _zh_chars_text(("你", "ㄋㄧˇ"), ("好", "ㄏㄠˋ"), ("他", "ㄏㄠ")),
        {"ㄋㄧ": "ni", "ㄏㄠ": "hao"}, parsed,
    )
    assert (bad.population, bad.agree, bad.tone_differs) == (3, 2, 1)
    with pytest.raises(builder.BuildError, match="agreement 66.67% < 95%"):
        builder.require_agreement(bad)


def test_checks_are_skipped_with_a_note_without_the_pinned_cedict(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    raw = tmp_path / "raw"
    raw.mkdir()
    for content in (None, "# a rolling snapshot of another day\n"):
        if content is not None:
            (raw / "cedict_ts.u8").write_text(content, encoding="utf-8")
        assert builder.main(["--tables-dir", str(root), "--raw-dir", str(raw)]) == 0
        out = capsys.readouterr().out
        assert "[ok] zh_pinyin.tsv: rebuilt byte-identically" in out
        assert "[note] zh_pinyin: CC-CEDICT checks (b)-(c) skipped" in out


# ------------------------------------------ VERSIONS.md: append-only (§1.8)

NOTE = "  (layout pinned by docs/07-extensions-spec.md §5; derived from zh_chars.tsv)\n"


def _editions() -> list[tuple[str, str]]:
    def version(path: Path) -> tuple[int, int]:
        major, minor = path.stem[1:].split(".")
        return int(major), int(minor)

    paths = sorted((TABLES / "editions").glob("v*.md"), key=version)
    return [(p.name, p.read_text(encoding="utf-8")) for p in paths]


def test_versions_md_is_every_frozen_edition_plus_additions() -> None:
    """§1.8: VERSIONS.md minus later-inserted source blocks and
    later-appended entries is, byte for byte, every frozen edition; and
    each edition is its predecessor extended the same way."""
    current = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    editions = _editions()
    assert [name for name, _ in editions][:3] == ["v1.0.md", "v1.1.md", "v1.2.md"]
    for name, text in editions:
        blocks, lines = additions(text, current)
        rebuilt = additions_removed(current, blocks, lines)
        assert rebuilt == text, name
    for (_a, older), (name, newer) in zip(editions, editions[1:]):
        additions(older, newer)


def test_v1_2_edition_is_v1_1_plus_the_zh_pinyin_lines() -> None:
    """What M8 appended, pinned forever by the frozen v1.2 edition."""
    v11 = (TABLES / "editions" / "v1.1.md").read_text(encoding="utf-8")
    v12 = (TABLES / "editions" / "v1.2.md").read_text(encoding="utf-8")
    sha = hashlib.sha256((TABLES / "zh_pinyin.tsv").read_bytes()).hexdigest()
    assert additions(v11, v12) == ([], [f"- zh_pinyin.tsv: {sha}", NOTE.rstrip("\n")])


@pytest.mark.parametrize(
    "mutate",
    [
        lambda t: t.replace("- license: CC BY-SA 4.0", "- license: CC BY 4.0", 1),
        lambda t: t.replace("## Processed tables\n", "## Processed tables\n\n", 1),
        lambda t: t.replace("\n- zh_chars.tsv", "\n- extra.tsv: " + "0" * 64 + "\n- zh_chars.tsv", 1),
        lambda t: t + "free text\n",
        lambda t: t + "  a note first\n",
        lambda t: t.replace("## Source: CC-CEDICT", "## Source: X\n\n- url: y\n\n## Source: CC-CEDICT", 1),
        lambda t: t.replace("## Processed", "## Source: X\n\n- url: y\n\n## Processed", 1),
        lambda t: t.rstrip("\n"),
    ],
    ids=["edited-line", "blank-in-list", "entry-inserted-mid-list", "free-text-appended",
         "note-without-entry", "block-inserted-early", "block-without-license", "no-final-newline"],
)
def test_additions_is_strict(mutate: object) -> None:
    v12 = (TABLES / "editions" / "v1.2.md").read_text(encoding="utf-8")
    with pytest.raises(AssertionError):
        additions(v12, mutate(v12))  # type: ignore[operator]


def test_zh_pinyin_target_declaration(builder: ModuleType) -> None:
    target = builder.TARGETS["zh_pinyin"]
    assert target.outputs == ("zh_pinyin.tsv",)
    assert target.inputs == ("zh_chars.tsv",)
    assert target.raws == ()  # CC-CEDICT is a check, never an input
    assert target.notes == {"zh_pinyin.tsv": (NOTE.strip(),)}
    assert list(builder.TARGETS)[9] == "zh_pinyin"  # right after the nine v1.0 targets
