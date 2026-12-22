"""The `el_en_freedict` builder target and the table it wrote (docs/10 §7.3,
§9.1-§9.3, §1.4, §1.7; M17).

- tables/el_en_freedict.tsv from FreeDict ell-eng 2025.11.23's TEI source,
  by the rus-eng rules of docs/07 §7 and the builder's own
  parse_rus_eng_tei / merge logic, with §7.3's changes: the headword class
  ^[α-ωάέήίόύώϊϋΐΰ]+$ on the NFC form/orth; a translation dropped if empty
  or containing a character in U+0370-U+03FF or U+1F00-U+1FFF, '/' or a tab
  (after markup removal and en-normalization); Zipf(el) = round(1000 ×
  wordfreq.zipf_frequency(w, 'el')); the el→en list in en Zipf desc order,
  ties lexicographic; ru_en_freedict.tsv's format, headwords in
  first-appearance order;
- before writing, the target asserts §7.3's counts (41,714 TEI entries →
  34,526 kept → 34,405 distinct headwords → 34,383 with translations, 51,205
  translations) and the three §1.7 el_en fingerprints, computed with the
  runtime loader (keypath.tables.el_en's);
- VERSIONS.md gained the FreeDict ell-eng source block (as rus-eng's) and
  the two M17 entries; the write guard refuses the table once listed; a
  byte flip of it makes decoding a key of its edition fail naming it.

wordfreq is build-time only: the tests that need it, or the pinned raw TEI,
skip without them (CI has neither).
"""
from __future__ import annotations

import ast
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

from keypath import decode, encode
from keypath.editions import manifest_files, parse_manifest
from keypath.errors import TableMismatchError
from manifest_additions import additions

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
RAW = TABLES / "raw"
SPEC = ROOT / "docs" / "10-v3-spec.md"
ELL_ENG_PIN = "c5476f83b7955755dc161a47c91aa4d6a9053b8781c9f3ffa3ec25435676d673"
TARBALL_SHA512 = (
    "61b64a5a89cc32f42ae99d9de14c38b6683fcdacc645aa1693d2f37c5944e49a"
    "b1a221138442c7fda0369f05c586f45567560dc606786a66dc0be15ab2c70300"
)
TARBALL_SHA256 = "3a102b1a72b5b7773dcd3669bc14c3e5d0df04616b525dca96c82d0d79ab17ef"
ELL_ENG_BLOCK = (
    "## Source: FreeDict ell-eng (el↔en; en→el derived as reverse index)\n"
    "\n"
    "- url: https://download.freedict.org/dictionaries/ell-eng/2025.11.23/"
    "freedict-ell-eng-2025.11.23.src.tar.xz\n"
    "- release: 2025.11.23 (TEI source; WikDict, from Wiktionary via DBnary)\n"
    "- retrieved: 2026-09-29\n"
    "- license: CC BY-SA 3.0\n"
    f"- tarball sha512 (as published in freedict-database.json): {TARBALL_SHA512}\n"
    f"- tarball sha256: {TARBALL_SHA256}\n"
    f"- raw sha256 (ell-eng.tei): {ELL_ENG_PIN}\n"
    "- ordering: wordfreq==3.1.1 zipf_frequency, en for the el→en order and el for the "
    "en→el order, Zipf baked at build\n"
    "\n"
)
NOTE = ("(Zipf(el) millis (wordfreq zipf_frequency, which folds ς to σ) and the el→en order "
        "baked with wordfreq==3.1.1; the en→el order is derived at load)")
HEADER = ("# el\tzipf_el_millis\ten translations ('/'-joined; FreeDict ell-eng 2025.11.23, "
          "docs/10 §7.3: en Zipf desc, tie lexicographic)")


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_el_en_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _wordfreq_pinned() -> bool:
    try:
        return importlib.metadata.version("wordfreq") == "3.1.1"
    except importlib.metadata.PackageNotFoundError:
        return False


def _ell_eng_pinned() -> bool:
    path = RAW / "ell-eng.tei"
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == ELL_ENG_PIN


needs_ell_eng = pytest.mark.skipif(
    not _ell_eng_pinned(), reason="tables/raw/ell-eng.tei absent or not the pin")
needs_ell_eng_build = pytest.mark.skipif(
    not (_ell_eng_pinned() and _wordfreq_pinned()),
    reason="tables/raw/ell-eng.tei absent/not the pin, or wordfreq != 3.1.1")
needs_wordfreq = pytest.mark.skipif(not _wordfreq_pinned(), reason="wordfreq==3.1.1 absent")


def _snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()
    }


def _section() -> str:
    text = SPEC.read_text(encoding="utf-8")
    return " ".join(text.split("### 7.3 Lexicon", 1)[1].split("\n## 8.", 1)[0].split())


# ------------------------------------------------------- the §7.3 rules

def test_headword_filter(builder: ModuleType) -> None:
    """^[α-ωάέήίόύώϊϋΐΰ]+$ on the NFC orth: α-ω is U+03B1-U+03C9 (ς
    included); capitals, polytonic and Latin letters, hyphens, spaces and
    other Greek marks fail."""
    keep = ["θάλασσα", "γάτα", "φίλος", "καΐκι", "προϊόν", "ΐ", "ΰλη", "ς", "ω"]
    drop = ["Αθήνα", "ΟΔΟΣ", "ἀγάπη", "ὁ", "cafe", "καλη-μέρα", "καλή μέρα", "", "ϐ", "ϑ", "ϲ",
            "ά\u0301", "\u037b", "α1", "ά ", "ƒ"]
    assert [w for w in keep if builder.keeps_ell_eng_headword(w)] == keep
    assert [w for w in drop if builder.keeps_ell_eng_headword(w)] == []
    # NFC first: a decomposed ά (α + U+0301) and ΐ (ι + U+0308 + U+0301) are kept
    assert builder.keeps_ell_eng_headword(unicodedata.normalize("NFD", "θάλασσα"))
    assert builder.keeps_ell_eng_headword(unicodedata.normalize("NFD", "ΐ"))


@pytest.mark.parametrize(
    "ch, greek",
    [("α", True), ("Ω", True), ("\u0370", True), ("\u03ff", True), ("ϐ", True), (";", False),
     ("\u0374", True), ("\u1f00", True), ("\u1fff", True), ("ἀ", True), ("\u036f", False),
     ("\u0400", False), ("\u1eff", False), ("\u2000", False), ("a", False), ("é", False),
     ("µ", False)],
)
def test_greek_is_two_fixed_blocks(builder: ModuleType, ch: str, greek: bool) -> None:
    """U+0370-U+03FF and U+1F00-U+1FFF as fixed ranges (not unicodedata,
    whose version differs between CI's Pythons).  The micro sign U+00B5 is
    not in them."""
    assert builder.contains_greek(f"x{ch}y") is greek


@pytest.mark.parametrize(
    "raw, clean",
    [
        ("Sea", "sea"),
        ("<u>Se</u>a", "sea"),                          # escaped wiki markup removed
        ("kilt <small> </small>", "kilt"),              # the ends are trimmed
        ("Tea  Party", "tea party"),                    # runs of spaces collapse
        ("cafe\u0301", "café"),                         # NFC
        ("five o'clock tea", "five o'clock tea"),
        ("", None), ("<small> </small>", None),          # empty
        ("π", None), ("pi (π)", None),                   # Greek and Coptic
        ("ϐeta", None), ("x\u037ey", "x;y"),            # NFC maps the Greek question mark
        ("\u0374x", "\u02b9x"),                         # U+037E to ; and U+0374 to U+02B9
        ("ἀgape", None), ("x\u1fbdy", None),             # Greek Extended
        ("and/or", None), ("a / b", None),               # '/'
        ("tab\there", None), ("\ttea", None),            # a tab (only spaces are trimmed)
        ("µm", "µm"),                                    # the micro sign is not Greek here
    ],
)
def test_translation_cleanup(builder: ModuleType, raw: str, clean: str | None) -> None:
    assert builder.clean_ell_eng_translation(raw) == clean


def test_lexicon_filters_merges_dedupes_and_drops_empty(builder: ModuleType) -> None:
    """rus_eng_lexicon's merge with the ell-eng rules: entries sharing an NFC
    headword merged in file order, duplicates keep the first, headwords with
    no translation left are dropped, first-appearance order."""
    entries = [
        ("γάτα", ["Cat", "queen"]),
        ("Γάτα", ["Cat"]),                                  # capitalized: dropped
        ("φίλος", ["friend", "buddy"]),
        ("κενό", ["π", "a/b", "<small> </small>"]),         # nothing survives: dropped
        (unicodedata.normalize("NFD", "γάτα"), ["cat", "kitty"]),  # merged under NFC γάτα
        ("φίλος", ["mate", "Friend"]),
        ("χωρίς", []),                                      # no translations: dropped
    ]
    assert list(builder.ell_eng_lexicon(entries).items()) == [
        ("γάτα", ["cat", "queen", "kitty"]),
        ("φίλος", ["friend", "buddy", "mate"]),
    ]
    stats = builder.rus_eng_stats(entries, builder.keeps_ell_eng_headword,
                                  builder.clean_ell_eng_translation)
    assert stats == {"entries": 7, "kept_entries": 6, "headwords": 4, "with_translations": 2}
    # the rus-eng defaults are unchanged: none of these is a Russian headword
    assert builder.rus_eng_lexicon(entries) == {}


def test_rows_order_translations_by_en_zipf_then_lexicographic(builder: ModuleType) -> None:
    lexicon = {"γάτα": ["cat", "queen"], "φίλος": ["buddy", "mate", "friend", "pal"]}
    en = {"cat": 4780, "queen": 4860, "friend": 5370, "mate": 4550, "buddy": 4400, "pal": 4400}
    el = {"γάτα": 4500, "φίλος": 4860}
    rows = builder.ru_en_freedict_rows(lexicon, en.__getitem__, el.__getitem__)
    assert rows == [("γάτα", 4500, ("queen", "cat")),
                    ("φίλος", 4860, ("friend", "mate", "buddy", "pal"))]
    text = builder.el_en_freedict_text(rows)
    assert text.split("\n") == [HEADER, "γάτα\t4500\tqueen/cat",
                                "φίλος\t4860\tfriend/mate/buddy/pal", ""]
    with pytest.raises(builder.BuildError, match="line break"):  # fails closed
        builder.el_en_freedict_text([("γάτα", 1, ("cat\u2028dog",))])


def test_zipf_el_is_the_zipf_frequency_api_form(builder: ModuleType) -> None:
    """§7.3 pins wordfreq.zipf_frequency(w, 'el') (it folds ς to σ), never
    the exact-lookup dict (get_frequency_dict('el') has no ς key)."""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    calls = [node for node in ast.walk(functions["el_zipf_millis"]) if isinstance(node, ast.Call)
             and getattr(node.func, "id", None) == "zipf_frequency"]
    assert [tuple(a.value for a in c.args if isinstance(a, ast.Constant)) for c in calls] == [
        ("el",)]
    assert "get_frequency_dict" not in ast.unparse(functions["el_zipf_millis"])


@needs_wordfreq
def test_real_wordfreq_millis(builder: ModuleType) -> None:
    """§7.3's numbers: φίλος → friend, mate, buddy at Zipf(en) 5.37, 4.55,
    4.40; γάτα → queen 4.86, cat 4.78; Zipf(el) of final-ς words is not 0."""
    assert [builder.en_zipf_millis(w) for w in ("friend", "mate", "buddy")] == [5370, 4550, 4400]
    assert [builder.en_zipf_millis(w) for w in ("queen", "cat")] == [4860, 4780]
    assert builder.el_zipf_millis("θάλασσα") == 5120
    assert builder.el_zipf_millis("φίλος") == 4860
    assert builder.el_zipf_millis("φίλος") == builder.el_zipf_millis("φίλοσ")


@needs_wordfreq
def test_the_exact_lookup_dict_has_no_final_sigma() -> None:
    """Why §7.3 pins the API form: the dict (46,916 keys) has no ς key."""
    from wordfreq import get_frequency_dict

    freqs = get_frequency_dict("el")
    assert len(freqs) == 46_916
    assert not any("ς" in word for word in freqs)
    assert "φίλοσ" in freqs and "φίλος" not in freqs


# ------------------------------------------------ the builder's assertions

def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    facts = builder.EL_EN_FACTS
    counts = (facts["entries"], facts["kept_entries"], facts["headwords"],
              facts["with_translations"], facts["translations"])
    assert counts == (41_714, 34_526, 34_405, 34_383, 51_205)
    assert ("41,714 TEI entries → 34,526 kept → 34,405 distinct headwords → **34,383 with "
            "translations, 51,205 translations**") in _section()
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    for name in ("el_en.translations_by_el", "el_en.zipf_by_el", "el_en.candidates_by_en"):
        size, sha = facts[name]
        assert re.search(rf"\| `{re.escape(name)}` \| {size:,} \| `{sha}` \|", spec), name


def test_the_fingerprints_are_the_runtime_loaders(builder: ModuleType) -> None:
    """The three el_en fingerprints are computed by keypath.tables' el_en
    loader over the table text (uncached), so they are the maps the runtime
    reads: on the committed table they are §1.7's values."""
    text = (TABLES / "el_en_freedict.tsv").read_text(encoding="utf-8")
    loaded = builder.el_en_loaded_fingerprints(text)
    assert loaded == {name: builder.EL_EN_FACTS[name] for name in loaded}
    assert len(loaded) == 3
    small = builder.el_en_loaded_fingerprints(HEADER + "\nγάτα\t4500\tqueen/cat\n")
    assert small["el_en.candidates_by_en"][0] == 2


def test_a_wrong_lexicon_fails_its_assertions(builder: ModuleType) -> None:
    facts = dict(builder.EL_EN_FACTS, translations=51_204)
    with pytest.raises(builder.BuildError, match=re.escape(
            "el_en_freedict assertions failed: translations is 51204, not 51205")):
        builder.check_el_en_facts(facts)


@needs_ell_eng
def test_pinned_tei_counts(builder: ModuleType) -> None:
    entries = builder.parse_rus_eng_tei((RAW / "ell-eng.tei").read_bytes(), "ell-eng.tei")
    assert builder.rus_eng_stats(entries, builder.keeps_ell_eng_headword,
                                 builder.clean_ell_eng_translation) == {
        "entries": 41_714, "kept_entries": 34_526, "headwords": 34_405,
        "with_translations": 34_383,
    }
    lexicon = builder.ell_eng_lexicon(entries)
    assert sum(len(v) for v in lexicon.values()) == 51_205
    assert lexicon["θάλασσα"] == ["sea"]
    assert sorted(lexicon["φίλος"]) == ["buddy", "friend", "mate"]
    assert sorted(lexicon["γάτα"]) == ["cat", "queen"]


def test_parse_names_the_file(builder: ModuleType) -> None:
    tei = ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>'
           "<entry><sense/></entry></body></text></TEI>").encode("utf-8")
    with pytest.raises(builder.BuildError, match="ell-eng.tei entry 1"):
        builder.parse_rus_eng_tei(tei, "ell-eng.tei")
    with pytest.raises(builder.BuildError, match="rus-eng.tei entry 1"):
        builder.parse_rus_eng_tei(tei)


@needs_ell_eng_build
def test_committed_el_en_freedict_is_the_derivation(builder: ModuleType) -> None:
    entries = builder.parse_rus_eng_tei((RAW / "ell-eng.tei").read_bytes(), "ell-eng.tei")
    rows = builder.ru_en_freedict_rows(builder.ell_eng_lexicon(entries),
                                       builder.en_zipf_millis, builder.el_zipf_millis)
    text = builder.el_en_freedict_text(rows)
    assert (TABLES / "el_en_freedict.tsv").read_text(encoding="utf-8") == text
    facts = builder.el_en_facts(entries, rows, text)
    assert facts == builder.EL_EN_FACTS


def test_committed_el_en_freedict_rows() -> None:
    data = (TABLES / "el_en_freedict.tsv").read_bytes()
    assert b"\r" not in data
    lines = data.decode("utf-8").split("\n")
    assert lines[0] == HEADER and lines[-1] == ""
    rows = [line.split("\t") for line in lines[1:-1]]
    assert len(rows) == 34_383
    assert all(len(r) == 3 for r in rows)
    by = {r[0]: (int(r[1]), r[2].split("/")) for r in rows}
    assert len(by) == len(rows)  # one row per headword
    assert by["θάλασσα"] == (5120, ["sea"])
    assert by["φίλος"] == (4860, ["friend", "mate", "buddy"])
    assert by["γάτα"] == (4500, ["queen", "cat"])
    for word, (zipf, translations) in by.items():
        assert re.fullmatch(r"[α-ωάέήίόύώϊϋΐΰ]+", word), word
        assert unicodedata.normalize("NFC", word) == word
        assert zipf >= 0
        assert translations and all(translations), word
        assert len(set(translations)) == len(translations), word
        for t in translations:
            assert t == t.strip(" ") and "\t" not in t, word
            assert not any(0x0370 <= ord(c) <= 0x03FF or 0x1F00 <= ord(c) <= 0x1FFF
                           for c in t), word


# ------------------------------------------------------------ the target

def test_el_en_freedict_target(builder: ModuleType) -> None:
    """docs/10 §9.3: raw ell-eng.tei, tool wordfreq, the source block."""
    target = builder.TARGETS["el_en_freedict"]
    assert target.outputs == ("el_en_freedict.tsv",)
    assert (target.raws, target.inputs, target.tools) == (("ell-eng.tei",), (), ("wordfreq",))
    assert target.notes == {"el_en_freedict.tsv": (NOTE,)}
    assert builder.RAW_PINS["ell-eng.tei"] == ELL_ENG_PIN
    assert target.source_block(None) + "\n" == ELL_ENG_BLOCK
    assert list(builder.TARGETS)[-2:] == ["el_greek", "el_en_freedict"]


def test_el_en_freedict_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "el"]) == builder.EXIT_REFUSED
    err = capsys.readouterr().err
    for name in ("el_greek.tsv", "el_en_freedict.tsv"):
        assert f"refusing to write {name}: it is listed in VERSIONS.md" in err
    assert _snapshot(root) == before


def _before_el_root(tmp_path: Path) -> Path:
    """tables/ as it was just before the M17 build: VERSIONS.md = the v2.4
    edition, no el tables, and no edition that lists one (editions/v2.5.md
    and later freeze them)."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    for name in ("el_greek.tsv", "el_en_freedict.tsv"):
        (root / name).unlink()
    for edition in (root / "editions").iterdir():
        listed = parse_manifest(edition.read_bytes(), edition.name)
        if "el_greek.tsv" in listed or "el_en_freedict.tsv" in listed:
            edition.unlink()
    shutil.copyfile(TABLES / "editions" / "v2.4.md", root / "VERSIONS.md")
    return root


def test_the_target_needs_the_pinned_raw(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_el_root(tmp_path)
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(tmp_path / "no-raw"),
                         "el_en_freedict"]) == builder.EXIT_FAIL
    err = capsys.readouterr().err
    assert "cannot build el_en_freedict: " in err
    assert _snapshot(root) == before


@needs_ell_eng_build
def test_building_the_el_group_writes_the_committed_tables_and_manifest(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_el_root(tmp_path)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(RAW), "el"]) == 0
    out = capsys.readouterr().out
    assert ("[..] el_en_freedict: 41,714 TEI entries, 34,526 kept over 34,405 headwords, 34,383 "
            "with translations (51,205 translations; 26,561 headwords with Zipf(el) 0); the "
            "three fingerprints hold") in out
    for name in ("el_greek.tsv", "el_en_freedict.tsv", "VERSIONS.md"):
        assert (root / name).read_bytes() == (TABLES / name).read_bytes(), name


@needs_ell_eng_build
def test_the_builder_writes_nothing_when_an_assertion_fails(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _before_el_root(tmp_path)
    before = _snapshot(root)
    monkeypatch.setattr(builder, "el_zipf_millis", lambda word: 0)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(RAW),
                         "el_en_freedict"]) == builder.EXIT_FAIL
    err = capsys.readouterr().err
    assert err.startswith("build failed: el_en_freedict assertions failed: el_en.zipf_by_el is ")
    assert _snapshot(root) == before


# ------------------------------------------------ VERSIONS.md (§1.4, §1.8, §9.1)

def test_versions_md_is_v2_4_plus_the_ell_eng_block_and_the_m17_entries(
    builder: ModuleType,
) -> None:
    """M17 added exactly one source block (FreeDict ell-eng, as rus-eng's)
    and two entries with their notes to the v2.4 manifest."""
    v24 = (TABLES / "editions" / "v2.4.md").read_text(encoding="utf-8")
    current = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    blocks, lines = additions(v24, current)
    assert blocks[:1] == [ELL_ENG_BLOCK]
    listed = parse_manifest(current.encode("utf-8"), "VERSIONS.md")
    assert lines[:4] == [
        f"- el_greek.tsv: {listed['el_greek.tsv']}",
        f"  {builder.EL_GREEK_NOTE}",
        f"- el_en_freedict.tsv: {listed['el_en_freedict.tsv']}",
        f"  {NOTE}",
    ]
    assert listed["el_en_freedict.tsv"] == hashlib.sha256(
        (TABLES / "el_en_freedict.tsv").read_bytes()).hexdigest()
    assert current.index("## Source: FreeDict ell-eng") > current.index("## Source: Unihan")


def test_the_edition_prefixes_stay_unique() -> None:
    """§1.4: VERSIONS.md and every edition file have pairwise-distinct
    6-byte prefixes (deduplicated by sha256)."""
    shas = {hashlib.sha256(path.read_bytes()).hexdigest() for _n, path in manifest_files(TABLES)}
    assert len({sha[:12] for sha in shas}) == len(shas)


# --------------------------------------------------- the byte-flip ritual

def test_flipping_a_byte_of_el_en_freedict_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table; a key
    of an older edition, which does not list it, still decodes."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("hello friend", source_language="en", segments=[
        {"length": 12, "route": "ru"}])
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    assert decode(minted.ciphertext, minted.key) == "hello friend"
    table = root / "el_en_freedict.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape("el_en_freedict.tsv")):
        decode(minted.ciphertext, minted.key)
    challenge = ROOT / "puzzles" / "challenge-04"
    key = json.loads((challenge / "key.json").read_text(encoding="utf-8"))
    assert decode((challenge / "ciphertext.txt").read_text(encoding="utf-8"), key) == (
        (challenge / "plaintext.txt").read_text(encoding="utf-8"))
