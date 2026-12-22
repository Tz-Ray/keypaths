"""The `vi_vni` builder target and the table it wrote (docs/10 §6.1, §6.4,
§9.2-§9.3, §1.7; M15 stretch).

- tables/vi_vni.tsv: `name<TAB>keys`, the 12 VNI rows of §6.1, with the
  header the `vi` target's writer gives Telex;
- the target is its own (§9.3): output vi_vni.tsv, committed input the
  listed vi_syllables.tsv, so it runs in a later builder invocation than
  `vi`.  Before writing it asserts the key table's shape, that the G it
  reads back from vi_syllables.tsv has the listed fingerprint, that VNI's
  E is injective on G and D(E(t)) = t, and the §1.7 fingerprint of E;
- VERSIONS.md gained exactly the one entry after the vi entries, and no
  source block; the write guard refuses it once listed; verify mode
  always rebuilds it;
- a byte flip of the table makes decoding a VNI key of the current
  edition fail naming it.

Everything runs offline without raw data.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

import golden_fingerprint as gf
from keypath import decode, encode, tables
from keypath.editions import parse_manifest
from keypath.errors import TableMismatchError
from manifest_additions import additions

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
SPEC = ROOT / "docs" / "10-v3-spec.md"
VI_VNI_SHA256 = "b362192aeca9b3bdc38bbcfdfb16ceeefe503177d77104dafc97dafdfab9ced6"
VNI_NOTE = (
    "(layout pinned by docs/10-v3-spec.md §6.1 (VNI), not derived from raw data; "
    "E over the G of the listed vi_syllables.tsv)"
)
ENTRY = [f"- vi_vni.tsv: {VI_VNI_SHA256}", f"  {VNI_NOTE}"]
VNI_HEADER = (
    "# name\tkeys  (VNI, docs/10 §6.1: the seven modified letters, typed as base letter then "
    "modifier key, then the tones sắc huyền hỏi ngã nặng = combining U+0301 U+0300 U+0309 "
    "U+0303 U+0323)"
)


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_vi_vni_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()
    }


def _spec_section(start: str, end: str) -> str:
    return SPEC.read_text(encoding="utf-8").split(start, 1)[1].split(end, 1)[0]


# ------------------------------------------------ the constants are docs/10's

def test_the_vni_rows_are_docs_10_s6_1s(builder: ModuleType) -> None:
    section = _spec_section("### 6.1 Tables (authored, MIT)", "### 6.2")
    header = next(line for line in section.splitlines() if line.startswith("| row |"))
    vni = next(line for line in section.splitlines() if line.startswith("| VNI |"))
    names = [cell.strip() for cell in header.strip("|").split("|")][1:]
    keys = [cell.strip().strip("`") for cell in vni.strip("|").split("|")][1:]
    assert tuple(zip(names, keys)) == builder.VI_VNI
    assert [name for name, _keys in builder.VI_VNI] == [name for name, _keys in builder.VI_TELEX]
    builder.check_vi_key_table(builder.VI_VNI, builder.VI_VNI_ALPHABET, "vi_vni")
    assert builder.VI_VNI_ALPHABET == frozenset("abcdefghijklmnopqrstuvwxyz123456789")


def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    assert builder.VI_VNI_FACTS == {
        "vi_syllables.grammar": (
            111_003, "0d81f5c95a7e13e247096e6e74c6d451266e96142e12aa3dc0a025f9bd5ccbe0"),
        "vi_vni.keys_by_syllable": (
            111_003, "89e1053249ff638cf12f4b9c57800fbdb556179181712b9d250631f9d6076c48"),
        "vi_vni: distinct key strings": 111_003,
        "vi_vni: syllables D does not invert": [],
    }
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    size, sha = builder.VI_VNI_FACTS["vi_vni.keys_by_syllable"]
    assert re.search(rf"\| `vi_vni\.keys_by_syllable` \([^)]*\) \| {size:,} \| `{sha}` \|", spec)
    assert "E is injective on G and D(E(t)) = t for all 111,003 t, for both tables" in spec


def test_every_assertion_holds_on_the_committed_grammar(builder: ModuleType) -> None:
    onsets, nuclei, codas = builder.read_vi_syllables(
        (TABLES / "vi_syllables.tsv").read_text(encoding="utf-8"))
    assert (onsets, nuclei, codas) == (builder.VI_ONSETS, builder.VI_NUCLEI, builder.VI_CODAS)
    G, _removed, facts = builder.vi_grammar_facts(onsets, nuclei, codas)
    got = {"vi_syllables.grammar": facts["vi_syllables.grammar"],
           **builder.vi_scheme_facts("vi_vni", builder.VI_VNI, G)}
    assert got == builder.VI_VNI_FACTS
    builder.check_vi_facts(got, builder.VI_VNI_FACTS)


@pytest.mark.parametrize(
    "chunk, text",
    [("vie65t", "việt"), ("ho2a", "hòa"), ("hoa2", "hoà"), ("d9", "đ"), ("u7o72", "ườ"),
     ("a61", "ấ"), ("a1a", "áa"), ("", "")],
)
def test_the_builders_decode_on_vni(builder: ModuleType, chunk: str, text: str) -> None:
    """The builder's own D (docs/10 §6.4) over the VNI rows."""
    assert builder.vi_decode(chunk, builder.VI_VNI) == text


@pytest.mark.parametrize("chunk", ["vie55", "a66", "a16", "b1", "9", "d91"])
def test_the_builders_decode_is_undefined_on_an_unconsumed_digit(
    builder: ModuleType, chunk: str
) -> None:
    assert builder.vi_decode(chunk, builder.VI_VNI) is None


def test_a_malformed_syllables_row_fails_closed(builder: ModuleType) -> None:
    with pytest.raises(builder.BuildError, match=r"not a `kind<TAB>spelling` row"):
        builder.read_vi_syllables("# h\nonset\t-\nrhyme\tx\n")


# ------------------------------------------------------ the committed table

def test_the_committed_table_is_the_builders_text(builder: ModuleType) -> None:
    data = (TABLES / "vi_vni.tsv").read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    text = data.decode("utf-8")
    assert text == builder.vi_key_table_text("VNI", builder.VI_VNI)
    lines = text.split("\n")
    assert lines[0] == VNI_HEADER
    assert [tuple(line.split("\t")) for line in lines[1:-1]] == list(builder.VI_VNI)
    assert hashlib.sha256(data).hexdigest() == VI_VNI_SHA256


def test_the_loader_derives_e_from_the_committed_table(builder: ModuleType) -> None:
    vni = tables.vi_vni()
    assert list(vni.keys_by_name.items()) == list(builder.VI_VNI)
    assert dict(vni.letter_keys) == dict(builder.VI_VNI[:7])
    assert dict(vni.tone_keys) == {"́": "1", "̀": "2", "̉": "3",
                                   "̃": "4", "̣": "5"}
    assert list(vni.keys_by_syllable) == sorted(tables.vi_syllables().grammar)
    assert (gf.size_of(vni.keys_by_syllable), gf.sha256_hex(vni.keys_by_syllable)) == (
        builder.VI_VNI_FACTS["vi_vni.keys_by_syllable"])


def test_the_loader_names_a_bad_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    shutil.copyfile(TABLES / "vi_syllables.tsv", root / "vi_syllables.tsv")
    vni = (TABLES / "vi_vni.tsv").read_text(encoding="utf-8")
    (root / "vi_vni.tsv").write_text(vni.replace("nặng\t5\n", ""), encoding="utf-8")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"vi_vni\.tsv: its rows are not"):
        tables.vi_vni()
    (root / "vi_vni.tsv").unlink()
    with pytest.raises(TableMismatchError, match=r"table vi_vni\.tsv cannot be read"):
        tables.vi_vni()


# ------------------------------------------------------------ the target

def test_vi_vni_target(builder: ModuleType) -> None:
    """docs/10 §9.3: its own target, output vi_vni.tsv, committed input the
    listed vi_syllables.tsv, after `vi`."""
    target = builder.TARGETS["vi_vni"]
    assert target.outputs == ("vi_vni.tsv",)
    assert (target.raws, target.inputs, target.tools, target.source_block) == (
        (), ("vi_syllables.tsv",), (), None)
    assert target.notes == {"vi_vni.tsv": (VNI_NOTE,)}
    names = list(builder.TARGETS)
    assert names.index("vi_vni") == names.index("vi") + 1


def test_vi_vni_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "vi_vni"]) == builder.EXIT_REFUSED
    assert ("refusing to write vi_vni.tsv: it is listed in VERSIONS.md"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


# The manifest the vi_vni build wrote: the v2.3 edition (VERSIONS.md at tag
# v2.3), which later milestones' VERSIONS.md extends (M16 appends zh_eten.tsv).
AFTER_VNI = TABLES / "editions" / "v2.3.md"


def _before_vni_root(tmp_path: Path) -> Path:
    """tables/ as it was just before the vi_vni build: the v2.3 manifest
    without its vi_vni entry as VERSIONS.md, no vi_vni.tsv, and no edition
    listing it."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    (root / "vi_vni.tsv").unlink()
    for edition in (root / "editions").iterdir():
        if "vi_vni.tsv" in parse_manifest(edition.read_bytes(), edition.name):
            edition.unlink()
    text = AFTER_VNI.read_text(encoding="utf-8")
    block = "\n".join(ENTRY) + "\n"
    assert text.count(block) == 1 and text.endswith(block)
    (root / "VERSIONS.md").write_text(text.replace(block, ""), encoding="utf-8")
    return root


def test_building_writes_the_committed_table_and_manifest(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_vni_root(tmp_path)
    before = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(tmp_path / "no-raw"),
                         "vi_vni"]) == 0
    assert ("[..] vi_vni: 111,003 syllables of the listed G; VNI E is injective on G and D "
            "inverts it; the fingerprint holds") in capsys.readouterr().out
    assert (root / "vi_vni.tsv").read_bytes() == (TABLES / "vi_vni.tsv").read_bytes()
    assert (root / "VERSIONS.md").read_bytes() == AFTER_VNI.read_bytes()
    assert additions(before, (root / "VERSIONS.md").read_text(encoding="utf-8")) == ([], ENTRY)
    # the live VERSIONS.md extends it (later milestones append their tables)
    additions(AFTER_VNI.read_text(encoding="utf-8"),
              (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))


def test_the_target_needs_the_listed_grammar(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its input is the committed vi_syllables.tsv as listed: a root whose
    copy differs from the manifest cannot build it."""
    root = _before_vni_root(tmp_path)
    with (root / "vi_syllables.tsv").open("a", encoding="utf-8") as f:
        f.write("coda\tx\n")
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "vi_vni"]) == builder.EXIT_FAIL
    assert ("cannot build vi_vni: committed table vi_syllables.tsv does not match"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def test_the_builder_writes_nothing_when_an_assertion_fails(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _before_vni_root(tmp_path)
    before = _snapshot(root)
    swapped = builder.VI_VNI[:7] + (("sắc", "2"), ("huyền", "1")) + builder.VI_VNI[9:]
    monkeypatch.setattr(builder, "VI_VNI", swapped)
    assert builder.main(["--tables-dir", str(root), "vi_vni"]) == builder.EXIT_FAIL
    assert "build failed: vi assertions failed: vi_vni.keys_by_syllable is" in (
        capsys.readouterr().err)
    assert _snapshot(root) == before


# ------------------------------------------------ VERSIONS.md (§1.8, §9.1)

def test_versions_md_gained_exactly_the_vni_entry_after_the_vi_entries() -> None:
    """Read on the M15 manifest (v2.3, AFTER_VNI), which the live VERSIONS.md
    extends (later milestones append source blocks and tables)."""
    v22 = (TABLES / "editions" / "v2.2.md").read_text(encoding="utf-8")
    current = AFTER_VNI.read_text(encoding="utf-8")
    additions(current, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))
    blocks, lines = additions(v22, current)
    assert blocks == []
    assert lines[4:6] == ENTRY
    listed = parse_manifest(current.encode("utf-8"), "VERSIONS.md")
    assert list(listed).index("vi_vni.tsv") == list(listed).index("vi_telex.tsv") + 1
    assert listed["vi_vni.tsv"] == VI_VNI_SHA256


def test_the_license_row_says_authored_and_mit() -> None:
    rows = [line for line in (TABLES / "LICENSES.md").read_text(encoding="utf-8").split("\n")
            if line.startswith("| `")]
    (row,) = [r for r in rows if "`vi_vni.tsv`" in r]
    derived, license_ = row.split(" | ")[1:3]
    assert derived.startswith("authored here, pinned by docs/10")
    assert license_.startswith("MIT")


# --------------------------------------------------- the byte-flip ritual

def test_flipping_a_byte_of_vi_vni_names_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("việt", source_language="vi", layout="vi_vni")
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    table = root / "vi_vni.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape("vi_vni.tsv")):
        decode(minted.ciphertext, minted.key)
