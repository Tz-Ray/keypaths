"""The `vi` builder target and the two tables it wrote (docs/10 §6.1-§6.2,
§6.7, §9.2-§9.3, §1.7).

- tables/vi_syllables.tsv: `kind<TAB>spelling` rows, the 28 onsets, 55
  nuclei and 9 codas of §6.2 in the spec's order (`-` = empty);
- tables/vi_telex.tsv: `name<TAB>keys`, the 12 Telex rows of §6.1;
- the builder asserts, before writing: the inventories and the key table's
  shape; |G| = 111,003 (7,680 toneless strings from 7,700 non-stop
  triples; the stop-coda rule removes 43,716); the coda of every string is
  determined by its ending; E is injective on G and D(E(t)) = t; the §1.7
  fingerprints of G and of Telex's E over G; and, with wordfreq==3.1.1,
  the §6.7 coverage share ≤ 0.1% (skipped with a note without it);
- VERSIONS.md gained exactly the two entries after v2.2's bytes, and no
  source block (both tables are authored); the write guard refuses both
  once listed; verify mode always rebuilds them (no raw input);
- a byte flip of either table makes decoding a key of the current edition
  fail naming it;
- keypath.tables.vi_syllables() and vi_telex() derive G and E from the
  committed tables, path-keyed.

Everything runs offline without raw data.  CI has no wordfreq: the test of
the measured coverage is skipped there, and the builder's skip path is
tested with wordfreq hidden.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import sys
import unicodedata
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
SPEC = ROOT / "docs" / "10-v3-spec.md"
# The committed tables' sha256s, as VERSIONS.md records them (docs/10 §10 ritual).
VI_SYLLABLES_SHA256 = "386294d536c32b10b38f48a78ba1a9c55cada5d82043488134b9148a886f1897"
VI_TELEX_SHA256 = "56df6117cbcd5060edaa2aadcdaf2ae5c3951f6bc4f51e82087ac91b330dd17e"
SYLLABLES_NOTE = (
    "(authored here: the Vietnamese syllable grammar G pinned by docs/10-v3-spec.md §6.2, "
    "28 onsets, 55 nuclei, 9 codas; |G| = 111,003)"
)
TELEX_NOTE = "(layout pinned by docs/10-v3-spec.md §6.1 (Telex), not derived from raw data)"
ENTRIES = [
    f"- vi_syllables.tsv: {VI_SYLLABLES_SHA256}", f"  {SYLLABLES_NOTE}",
    f"- vi_telex.tsv: {VI_TELEX_SHA256}", f"  {TELEX_NOTE}",
]
SYLLABLES_HEADER = (
    "# kind\tspelling  (the Vietnamese syllable grammar G, docs/10 §6.2: its onsets, nuclei "
    "and codas in the spec's order, - = empty; G is every NFC(onset + nucleus + coda) with no "
    "tone or one tone mark on one nucleus letter, a stop coda (c ch p t) taking only sắc or nặng)"
)
TELEX_HEADER = (
    "# name\tkeys  (Telex, docs/10 §6.1: the seven modified letters, typed as base letter then "
    "modifier key, then the tones sắc huyền hỏi ngã nặng = combining U+0301 U+0300 U+0309 "
    "U+0303 U+0323)"
)
# docs/10 §6.6, the Telex column: syllable -> keys
TELEX_GOLDENS = {
    "việt": "vieejt", "người": "nguwowfi", "đường": "dduwowfng", "quốc": "quoosc", "gì": "gif",
    "hòa": "hofa", "hoà": "hoaf", "thủy": "thury", "thuỷ": "thuyr", "tiếng": "tieesng",
    "được": "dduwowjc", "phở": "phowr", "xin": "xin", "chào": "chafo", "cảm": "carm",
    "ơn": "own", "nam": "nam", "tôi": "tooi", "có": "cos", "chúc": "chusc", "mừng": "muwfng",
    "năm": "nawm", "mới": "mowsi", "the": "the", "man": "man", "can": "can", "sing": "sing",
    "on": "on",
}


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_vi_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def grammar(builder: ModuleType) -> tuple[frozenset[str], set[str], dict[str, object]]:
    """The builder's own G, removed strings and §6.2 facts on its constants."""
    return builder.vi_grammar_facts(builder.VI_ONSETS, builder.VI_NUCLEI, builder.VI_CODAS)


def _wordfreq_pinned() -> bool:
    try:
        return importlib.metadata.version("wordfreq") == "3.1.1"
    except importlib.metadata.PackageNotFoundError:
        return False


def _snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()
    }


def _spec_section(start: str, end: str) -> str:
    return SPEC.read_text(encoding="utf-8").split(start, 1)[1].split(end, 1)[0]


# ------------------------------------------------ the constants are docs/10's

def test_the_inventories_are_docs_10_s6_2s(builder: ModuleType) -> None:
    section = _spec_section("### 6.2 The syllable grammar G", "### 6.3")
    lists = dict(re.findall(r"- \*\*(\w+) \(\d+\):\*\* (.+)", section))
    assert tuple(lists["onsets"].split()) == builder.VI_ONSETS
    assert tuple(lists["nuclei"].split()) == builder.VI_NUCLEI
    assert tuple(lists["codas"].split()) == builder.VI_CODAS
    for kind, count in re.findall(r"- \*\*(\w+) \((\d+)\):\*\*", section):
        assert len(lists[kind].split()) == int(count), kind
    builder.check_vi_inventories(builder.VI_ONSETS, builder.VI_NUCLEI, builder.VI_CODAS)


def test_the_telex_rows_are_docs_10_s6_1s(builder: ModuleType) -> None:
    section = _spec_section("### 6.1 Tables (authored, MIT)", "### 6.2")
    header = next(line for line in section.splitlines() if line.startswith("| row |"))
    telex = next(line for line in section.splitlines() if line.startswith("| Telex |"))
    names = [cell.strip() for cell in header.strip("|").split("|")][1:]
    keys = [cell.strip().strip("`") for cell in telex.strip("|").split("|")][1:]
    assert tuple(zip(names, keys)) == builder.VI_TELEX
    builder.check_vi_key_table(builder.VI_TELEX, builder.VI_TELEX_ALPHABET, "vi_telex")
    marks = dict(re.findall(r"(\S+) U\+([0-9A-F]{4})", section.split("combining marks", 1)[1]))
    assert {name: chr(int(cp, 16)) for name, cp in marks.items()} == dict(builder.VI_TONES)
    assert dict(builder.VI_TONES) == dict(tables.VI_TONE_MARKS)
    assert [name for name, _mark in builder.VI_TONES] == list(tables.VI_TONE_MARKS)
    assert tuple(letter for letter, _base in builder.VI_MODIFIED) == tables.VI_MODIFIED_LETTERS
    for name, _keys in builder.VI_TELEX:
        assert unicodedata.is_normalized("NFC", name), name


def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    assert builder.VI_FACTS == {
        "onsets": 28,
        "nuclei": 55,
        "codas": 9,
        "non-stop triples": 7_700,
        "toneless strings": 7_680,
        "strings the stop-coda rule removes": 43_716,
        "syllables": 111_003,
        "strings whose ending leaves the coda open": 0,
        "removed examples in G": [],
        "vi_syllables.grammar": (
            111_003, "0d81f5c95a7e13e247096e6e74c6d451266e96142e12aa3dc0a025f9bd5ccbe0"),
        "vi_telex.keys_by_syllable": (
            111_003, "73fd49b2ed5d7365428fde3587832c8240dac1e947d98bee9c8f8c34669d8116"),
        "vi_telex: distinct key strings": 111_003,
        "vi_telex: syllables D does not invert": [],
    }
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    for phrase in ("|G| = 111,003 (7,680 toneless strings from 7,700 non-stop triples; the "
                   "rule removes 43,716 strings, e.g. `viêt`, `hồc`, `cat`, `top`)",
                   "E is injective on G and D(E(t)) = t for all 111,003 t"):
        assert phrase in spec, phrase
    assert builder.VI_REMOVED_EXAMPLES == ("viêt", "hồc", "cat", "top")
    for name in ("vi_syllables.grammar", "vi_telex.keys_by_syllable"):
        size, sha = builder.VI_FACTS[name]
        assert re.search(rf"\| `{re.escape(name)}` \([^)]*\) \| {size:,} \| `{sha}` \|", spec), name


def test_every_assertion_holds_on_the_constants(
    builder: ModuleType, grammar: tuple[frozenset[str], set[str], dict[str, object]]
) -> None:
    G, _removed, facts = grammar
    facts = {**facts, **builder.vi_scheme_facts("vi_telex", builder.VI_TELEX, G)}
    assert facts == builder.VI_FACTS
    builder.check_vi_facts(facts)


# ----------------------------------------------------------- the rules

def test_the_grammar_rule_on_small_inventories(builder: ModuleType) -> None:
    """Onsets - c, nuclei a oa, codas - t: every toneless or singly toned
    nucleus with the empty coda, and only sắc/nặng before the stop t."""
    G, removed, facts = builder.vi_grammar_facts(("-", "c"), ("a", "oa"), ("-", "t"))
    per_onset = 6 + 2 + 11 + 4  # a: 1+5, at: 2, oa: 1+10, oat: 4
    assert len(G) == facts["syllables"] == 2 * per_onset
    assert {"a", "á", "ạ", "cát", "cạt", "oa", "óa", "oá", "coạt", "cọat"} <= G
    assert not {"at", "cat", "àt", "oat", "òat", "coảt"} & G
    assert {"at", "cat", "àt", "oat", "coảt"} <= removed
    assert facts["toneless strings"] == 4
    assert facts["non-stop triples"] == 2 * 2 * 1
    assert facts["strings the stop-coda rule removes"] == 2 * (4 + 7)
    assert facts["strings whose ending leaves the coda open"] == 0


def test_an_open_coda_is_detected(builder: ModuleType) -> None:
    """The coda must follow from the ending: with nuclei a and an and codas
    - and n, `an` is both a+n and an+-."""
    _G, _removed, facts = builder.vi_grammar_facts(("-",), ("a", "an"), ("-", "n"))
    assert facts["strings whose ending leaves the coda open"] > 0
    with pytest.raises(builder.BuildError, match="strings whose ending leaves the coda open"):
        builder.check_vi_facts(facts)


def test_every_failed_assertion_is_named(builder: ModuleType) -> None:
    G, _removed, facts = builder.vi_grammar_facts(("-",), ("a",), ("-", "t"))
    facts.update(builder.vi_scheme_facts("vi_telex", builder.VI_TELEX, G))
    builder.check_vi_facts(facts, facts)
    with pytest.raises(builder.BuildError) as info:
        builder.check_vi_facts(facts)  # against docs/10's numbers
    for name in ("onsets is 1, not 28", "syllables is 8, not 111003",
                 "vi_syllables.grammar", "vi_telex.keys_by_syllable"):
        assert name in str(info.value), name


@pytest.mark.parametrize(
    "onsets, nuclei, codas, why",
    [
        (("-", "b", "b"), ("a",), ("-",), "onset 'b' is listed twice"),
        (("b", "-"), ("a",), ("-",), "`-` (empty) is only the first onset and coda"),
        (("-",), ("-",), ("-",), "`-` (empty) is only the first onset and coda"),
        (("-",), ("á",), ("-",), "nucleus 'á' is not NFC untoned"),
        (("-",), ("a\u0302",), ("-",), "not NFC untoned"),
        (("-",), ("a",), ("c", "-"), "`-` (empty) is only the first onset and coda"),
        (("b",), ("a",), ("-",), "the first onset and the first coda must be `-`"),
    ],
    ids=["twice", "empty-later", "empty-nucleus", "toned", "decomposed", "coda-order",
         "no-empty-onset"],
)
def test_the_inventory_checks_fail_closed(
    builder: ModuleType, onsets: tuple[str, ...], nuclei: tuple[str, ...],
    codas: tuple[str, ...], why: str,
) -> None:
    with pytest.raises(builder.BuildError, match=re.escape(why)):
        builder.check_vi_inventories(onsets, nuclei, codas)


@pytest.mark.parametrize(
    "change, why",
    [
        (lambda rows: rows[1:], "the rows are not"),
        (lambda rows: [("â", "a")] + rows[1:], "is not its base letter"),
        (lambda rows: [("â", "ea")] + rows[1:], "is not its base letter"),
        (lambda rows: rows[:7] + [("sắc", "ss")] + rows[8:], "is not one key"),
        (lambda rows: rows[:7] + [("sắc", "1")] + rows[8:], "outside the alphabet"),
        (lambda rows: rows[:7] + [("sắc", "f")] + rows[8:], "two rows have the same keys"),
    ],
    ids=["missing", "short", "wrong-base", "long-tone", "digit", "same-tone-key"],
)
def test_the_key_table_check_fails_closed(builder: ModuleType, change: object, why: str) -> None:
    rows = change(list(builder.VI_TELEX))  # type: ignore[operator]
    with pytest.raises(builder.BuildError, match=re.escape(why)):
        builder.check_vi_key_table(rows, builder.VI_TELEX_ALPHABET, "vi_telex")


@pytest.mark.parametrize(
    "chunk, text",
    [
        ("vieejt", "việt"), ("hofa", "hòa"), ("hoaf", "hoà"), ("dd", "đ"), ("ddd", "đd"),
        ("aaa", "âa"), ("as", "á"), ("ass", "ás"), ("sa", "sa"), ("xoong", "xông"),
        ("is", "í"), ("of", "ò"), ("uow", "uơ"), ("w", "w"), ("dduwowfng", "đường"),
        ("", ""), ("bs", "bs"), ("aas", "ấ"), ("saj", "sạ"),
    ],
)
def test_decode_is_docs_10_s6_4s(builder: ModuleType, chunk: str, text: str) -> None:
    """D, one left-to-right pass: modify, else tone a vowel's cell once, else
    a new cell (docs/10 §6.4; §6.5's `xoong`, `is`, `of`)."""
    assert builder.vi_decode(chunk, builder.VI_TELEX) == text


@pytest.mark.parametrize("chunk", ["a1", "1", "vie6t", "đ", "A"])
def test_decode_is_undefined_off_the_letters(builder: ModuleType, chunk: str) -> None:
    assert builder.vi_decode(chunk, builder.VI_TELEX) is None


def test_telex_goldens(grammar: tuple[frozenset[str], set[str], dict[str, object]],
                       builder: ModuleType) -> None:
    """docs/10 §6.6's Telex column, syllable by syllable, from the loader's E
    over G; D inverts each; both placements of hòa and thủy are distinct."""
    G, _removed, _facts = grammar
    keys = tables.vi_telex().keys_by_syllable
    for syllable, typed in TELEX_GOLDENS.items():
        assert syllable in G, syllable
        assert keys[syllable] == typed, syllable
        assert builder.vi_decode(typed, builder.VI_TELEX) == syllable
    assert keys["hòa"] != keys["hoà"] and keys["thủy"] != keys["thuỷ"]
    for word in ("viêt", "hồc", "cat", "top", "xoong", "is", "of", "voọc", "đắk"):
        assert word not in keys, word


# ------------------------------------------------------ the committed tables

def test_committed_tables_are_the_builders_text(builder: ModuleType) -> None:
    syllables = (TABLES / "vi_syllables.tsv").read_bytes()
    telex = (TABLES / "vi_telex.tsv").read_bytes()
    for data in (syllables, telex):
        assert b"\r" not in data and data.endswith(b"\n")
        assert unicodedata.is_normalized("NFC", data.decode("utf-8"))
    assert syllables.decode("utf-8") == builder.vi_syllables_text()
    assert telex.decode("utf-8") == builder.vi_key_table_text("Telex", builder.VI_TELEX)
    lines = syllables.decode("utf-8").split("\n")
    assert lines[0] == SYLLABLES_HEADER and len(lines) == 1 + 28 + 55 + 9 + 1
    assert [line.split("\t")[0] for line in lines[1:-1]] == (
        ["onset"] * 28 + ["nucleus"] * 55 + ["coda"] * 9)
    lines = telex.decode("utf-8").split("\n")
    assert lines[0] == TELEX_HEADER
    assert [tuple(line.split("\t")) for line in lines[1:-1]] == list(builder.VI_TELEX)


def test_the_loaders_derive_g_and_e_from_the_committed_tables(
    builder: ModuleType, grammar: tuple[frozenset[str], set[str], dict[str, object]]
) -> None:
    G, _removed, _facts = grammar
    syllables = tables.vi_syllables()
    empty = lambda s: "" if s == "-" else s  # noqa: E731
    assert syllables.onsets == tuple(map(empty, builder.VI_ONSETS))
    assert syllables.nuclei == builder.VI_NUCLEI
    assert syllables.codas == tuple(map(empty, builder.VI_CODAS))
    assert isinstance(syllables.grammar, frozenset) and syllables.grammar == G
    telex = tables.vi_telex()
    assert list(telex.keys_by_name.items()) == list(builder.VI_TELEX)
    assert dict(telex.letter_keys) == dict(builder.VI_TELEX[:7])
    assert dict(telex.tone_keys) == {"\u0301": "s", "\u0300": "f", "\u0309": "r",
                                     "\u0303": "x", "\u0323": "j"}
    assert list(telex.keys_by_syllable) == sorted(G)
    assert (gf.size_of(telex.keys_by_syllable), gf.sha256_hex(telex.keys_by_syllable)) == (
        builder.VI_FACTS["vi_telex.keys_by_syllable"])
    assert (gf.size_of(syllables.grammar), gf.sha256_hex(syllables.grammar)) == (
        builder.VI_FACTS["vi_syllables.grammar"])


def test_vi_keystrokes_types_letters_only() -> None:
    telex = tables.vi_telex()
    assert tables.vi_keystrokes("ượ", telex.letter_keys, telex.tone_keys) == "uwowj"
    for bad in ("ç", "ф", "1", "A", "\u0301", "a\u0301\u0323"):
        with pytest.raises(ValueError):
            tables.vi_keystrokes(bad, telex.letter_keys, telex.tone_keys)


def test_loaders_follow_the_root_and_name_a_bad_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def root(name: str, syllables: str | None, telex: str | None) -> Path:
        path = tmp_path / name
        path.mkdir()
        (path / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
        if syllables is not None:
            (path / "vi_syllables.tsv").write_text(syllables, encoding="utf-8")
        if telex is not None:
            (path / "vi_telex.tsv").write_text(telex, encoding="utf-8")
        return path

    telex = (TABLES / "vi_telex.tsv").read_text(encoding="utf-8")
    small = "# h\nonset\t-\nonset\tb\nnucleus\ta\ncoda\t-\ncoda\tt\n"
    monkeypatch.setenv("KEYPATH_TABLES", str(root("a", small, telex)))
    loaded = tables.vi_syllables()
    assert (loaded.onsets, loaded.nuclei, loaded.codas) == (("", "b"), ("a",), ("", "t"))
    assert loaded.grammar == frozenset({
        "a", "á", "à", "ả", "ã", "ạ", "át", "ạt",
        "ba", "bá", "bà", "bả", "bã", "bạ", "bát", "bạt"})
    assert dict(tables.vi_telex().keys_by_syllable) == {
        s: k for s, k in sorted({
            "a": "a", "á": "as", "à": "af", "ả": "ar", "ã": "ax", "ạ": "aj", "át": "ast",
            "ạt": "ajt", "ba": "ba", "bá": "bas", "bà": "baf", "bả": "bar", "bã": "bax",
            "bạ": "baj", "bát": "bast", "bạt": "bajt"}.items())}
    monkeypatch.setenv("KEYPATH_TABLES", str(root("b", small.replace("coda\tt\n", ""), telex)))
    assert tables.vi_syllables().codas == ("",)  # path-keyed (07 §1.6)
    assert len(tables.vi_telex().keys_by_syllable) == 12
    monkeypatch.setenv("KEYPATH_TABLES", str(root("bad-kind", small + "rhyme\tx\n", telex)))
    with pytest.raises(TableMismatchError, match=r"vi_syllables\.tsv: .* not a `kind<TAB>"):
        tables.vi_syllables()
    missing_row = telex.replace("nặng\tj\n", "")
    monkeypatch.setenv("KEYPATH_TABLES", str(root("bad-telex", small, missing_row)))
    with pytest.raises(TableMismatchError, match=r"vi_telex\.tsv: its rows are not"):
        tables.vi_telex()
    monkeypatch.setenv("KEYPATH_TABLES", str(root("empty", None, None)))
    with pytest.raises(TableMismatchError, match=r"table vi_syllables\.tsv cannot be read"):
        tables.vi_syllables()
    with pytest.raises(TableMismatchError, match=r"table vi_telex\.tsv cannot be read"):
        tables.vi_telex()


# ------------------------------------------------------------ the target

def test_vi_target(builder: ModuleType) -> None:
    target = builder.TARGETS["vi"]
    assert target.outputs == ("vi_syllables.tsv", "vi_telex.tsv")
    assert (target.raws, target.inputs, target.tools, target.source_block) == ((), (), (), None)
    assert target.notes == {"vi_syllables.tsv": (SYLLABLES_NOTE,), "vi_telex.tsv": (TELEX_NOTE,)}
    names = list(builder.TARGETS)
    assert names.index("vi") == names.index("zh_cangjie") + 1  # docs/10 §9.3, M15


def test_vi_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "vi"]) == builder.EXIT_REFUSED
    err = capsys.readouterr().err
    for name in ("vi_syllables.tsv", "vi_telex.tsv"):
        assert f"refusing to write {name}: it is listed in VERSIONS.md" in err, name
    assert _snapshot(root) == before


def _v2_2_root(tmp_path: Path) -> Path:
    """tables/ as it was at v2.2: VERSIONS.md = editions/v2.2.md, no vi
    tables, and no edition that lists them."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    for name in ("vi_syllables.tsv", "vi_telex.tsv"):
        (root / name).unlink()
    for edition in (root / "editions").iterdir():
        listed = parse_manifest(edition.read_bytes(), edition.name)
        if "vi_syllables.tsv" in listed or "vi_telex.tsv" in listed:
            edition.unlink()
    shutil.copyfile(root / "editions" / "v2.2.md", root / "VERSIONS.md")
    return root


def test_building_from_v2_2_writes_the_committed_tables_and_manifest(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _v2_2_root(tmp_path)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(tmp_path / "no-raw"),
                         "vi"]) == 0
    out = capsys.readouterr().out
    assert ("[..] vi: 111,003 syllables in G (7,680 toneless; the stop-coda rule removes "
            "43,716); Telex E is injective on G and D inverts it; both fingerprints hold") in out
    if _wordfreq_pinned():
        assert ("[..] vi: coverage (docs/10 §6.7): 66 of 4,156 tokens of T not in G, "
                "frequency-weighted share 0.044% (bound 0.1%)") in out
    else:
        assert "[note] vi: the docs/10 §6.7 coverage check skipped: wordfreq" in out
    for name in ("vi_syllables.tsv", "vi_telex.tsv"):
        assert (root / name).read_bytes() == (TABLES / name).read_bytes(), name
    v22 = (TABLES / "editions" / "v2.2.md").read_text(encoding="utf-8")
    built = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert additions(v22, built) == ([], ENTRIES)
    additions(built, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))  # current extends it


def test_the_builder_writes_nothing_when_an_assertion_fails(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _v2_2_root(tmp_path)
    before = _snapshot(root)
    monkeypatch.setattr(builder, "VI_CODAS", builder.VI_CODAS[:-1])  # drop t
    assert builder.main(["--tables-dir", str(root), "vi"]) == builder.EXIT_FAIL
    assert "build failed: vi assertions failed: codas is 8, not 9" in capsys.readouterr().err
    assert _snapshot(root) == before


# ------------------------------------------------ VERSIONS.md (§1.8, §9.1)

def test_versions_md_is_v2_2_plus_the_vi_entries_first() -> None:
    """M15 appended the two vi entries (with their notes) to the v2.2
    manifest, and no source block: both tables are authored (docs/10 §9.1)."""
    v22 = (TABLES / "editions" / "v2.2.md").read_text(encoding="utf-8")
    current = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    blocks, lines = additions(v22, current)
    assert lines[:4] == ENTRIES
    assert not any("vi_" in block for block in blocks)
    assert additions_removed(current, blocks, lines) == v22  # every v2.2 byte, in place


def test_the_committed_sha256s_are_the_tables() -> None:
    listed = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")
    for name, sha in (("vi_syllables.tsv", VI_SYLLABLES_SHA256),
                      ("vi_telex.tsv", VI_TELEX_SHA256)):
        assert listed[name] == sha
        assert hashlib.sha256((TABLES / name).read_bytes()).hexdigest() == sha


def test_the_license_row_says_authored_and_mit() -> None:
    """docs/10 §9.2: both tables are authored here, pinned by docs/10, MIT."""
    rows = [line for line in (TABLES / "LICENSES.md").read_text(encoding="utf-8").split("\n")
            if line.startswith("| `")]
    for name in ("vi_syllables.tsv", "vi_telex.tsv"):
        (row,) = [r for r in rows if f"`{name}`" in r]
        derived, license_ = row.split(" | ")[1:3]
        assert derived.startswith("authored here, pinned by docs/10"), name
        assert license_.startswith("MIT"), name


# --------------------------------------------------- the byte-flip ritual

@pytest.mark.parametrize("name", ["vi_syllables.tsv", "vi_telex.tsv"])
def test_flipping_a_byte_of_a_vi_table_names_it(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table.  A key
    of the v1.0 edition (challenge-01's), which does not list it, still
    decodes."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("你好", source_language="zh")
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    table = root / name
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape(name)):
        decode(minted.ciphertext, minted.key)
    challenge = ROOT / "puzzles" / "challenge-01"
    key = json.loads((challenge / "key.json").read_text(encoding="utf-8"))
    assert key["tables_sha256"] == hashlib.sha256(
        (root / "editions" / "v1.0.md").read_bytes()).hexdigest()
    assert name not in parse_manifest(
        (root / "editions" / "v1.0.md").read_bytes(), "editions/v1.0.md")
    assert decode((challenge / "ciphertext.txt").read_text(encoding="utf-8"), key) == (
        (challenge / "plaintext.txt").read_text(encoding="utf-8"))


# ------------------------------------------------ §6.7: coverage (wordfreq)

def test_coverage_counts_on_synthetic_tokens(
    builder: ModuleType, grammar: tuple[frozenset[str], set[str], dict[str, object]]
) -> None:
    """T is the class-matching tokens with a non-ASCII letter, taken after
    NFC lowercase; the share is weighted by frequency."""
    G, removed, _facts = grammar
    freq = {"Việt": 5.0, "đươc": 1.0, "the": 3.0, "cat": 2.0, "x\u0301": 9.0, "123": 9.0,
            "đắk": 1.0, "NGƯỜI": 3.0}
    coverage = builder.vi_coverage(list(freq), freq.__getitem__, G, removed)
    assert coverage == {
        "tokens": 8,
        "class-matching tokens": 6,
        "T": 4,
        "T not in G": 2,
        "T not in G that the stop-coda rule removes": ["đươc"],
        "share of T not in G": 2.0 / 10.0,
        "class-matching share not in G": 4.0 / 15.0,
        "ASCII tokens in G": 1,
        "first tokens of T not in G": ["đươc", "đắk"],
    }
    with pytest.raises(builder.BuildError, match=r"20\.000% of T's frequency is not in G"):
        builder.check_vi_coverage(coverage)
    builder.check_vi_coverage({**coverage, "share of T not in G": 0.001})  # the bound itself


def test_without_wordfreq_the_check_is_skipped_with_a_note(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def version(dist: str) -> str:
        if dist == "wordfreq":
            raise importlib.metadata.PackageNotFoundError(dist)
        return "0"

    monkeypatch.setattr(builder.importlib.metadata, "version", version)
    assert builder._vi_wordfreq() == "wordfreq is not installed"
    monkeypatch.setattr(builder.importlib.metadata, "version", lambda dist: "3.0.0")
    assert builder._vi_wordfreq() == "wordfreq 3.0.0 is installed, not 3.1.1"
    out = tmp_path / "out"
    out.mkdir()
    ctx = builder.Ctx(raw=tmp_path, tables=TABLES, writer=builder.TableWriter(out, frozen={}))
    builder.build_vi(ctx)
    assert ("[note] vi: the docs/10 §6.7 coverage check skipped: wordfreq 3.0.0 is installed, "
            "not 3.1.1; the recorded result stands"
            ) in capsys.readouterr().out
    for name in ("vi_syllables.tsv", "vi_telex.tsv"):
        assert (out / name).read_bytes() == (TABLES / name).read_bytes()


@pytest.mark.skipif(not _wordfreq_pinned(), reason="wordfreq==3.1.1 is build-only (not in CI)")
def test_coverage_is_what_docs_10_s6_7_measured(
    builder: ModuleType, grammar: tuple[frozenset[str], set[str], dict[str, object]]
) -> None:
    G, removed, _facts = grammar
    tokens, frequency = builder._vi_wordfreq()
    coverage = builder.vi_coverage(tokens, frequency, G, removed)
    assert (coverage["tokens"], coverage["class-matching tokens"], coverage["T"],
            coverage["T not in G"], coverage["ASCII tokens in G"]) == (
        10_622, 10_390, 4_156, 66, 657)
    assert coverage["T not in G that the stop-coda rule removes"] == [
        "đươc", "môt", "viêc", "biêt", "thưc", "rât", "hơp", "tâp"]
    assert round(coverage["share of T not in G"] * 100, 3) == 0.044
    assert coverage["share of T not in G"] <= builder.VI_COVERAGE_BOUND
    assert round(coverage["class-matching share not in G"] * 100, 2) == 3.02
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    for phrase in ("(10,622 returned)", "(4,156 tokens)", "measured **0.044%** (66 tokens",
                   "đươc, môt, viêc, biêt, thưc, rât, hơp, tâp", "10,390 class-matching tokens",
                   "is 3.02%", "657 ASCII tokens"):
        assert phrase in spec, phrase
