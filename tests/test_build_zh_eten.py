"""The `zh_eten` builder target and the table it wrote (docs/10 §4.3, §9.1-§9.3,
§1.4, §1.7; M16).

- tables/zh_eten.tsv: authored (MIT), zh_daqian.tsv's format: its 37 symbol
  rows in zh_daqian.tsv's order, then ˊ ˇ ˋ ˙; tone 1 types nothing;
- before writing, the target asserts: the same 41-symbol set as the
  committed zh_daqian.tsv, injective keys that are exactly the §3.1
  alphabet, 0 key collisions over the 1,412 zh_chars.tsv readings (each
  parses back), the two §1.7 fingerprints, and equality with libchewing's
  et.rs when that raw file is present at its pin — a cross-check source,
  never a table input: absent or off-pin, the check is skipped with a note;
- VERSIONS.md gained exactly the one entry, with a note line naming docs/10
  and et.rs's sha256, and no source block; the new edition's 6-byte prefix
  is unique; the write guard refuses it once listed; verify mode always
  rebuilds it;
- a byte flip of the table makes decoding an ETen key fail naming it.

Everything runs offline; the tests that read the pinned et.rs skip when it
is absent.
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
from keypath.editions import manifest_files, parse_manifest
from keypath.errors import TableMismatchError
from manifest_additions import additions

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
SPEC = ROOT / "docs" / "10-v3-spec.md"
# The manifest M16 froze (tag v2.4): VERSIONS.md as M16 left it, before M17
# appended its source block and tables.
M16_MANIFEST = TABLES / "editions" / "v2.4.md"
ET_RS = TABLES / "raw" / "libchewing-et.rs"
ET_RS_PIN = "c425bf5a8d432086e29f7c3e7cbb22d962a6a41ba6442c19b586e7a9e154da4d"
NOTE = (
    "(layout pinned by docs/10-v3-spec.md §4.3 (ETen), not derived from raw data; "
    "cross-checked at build time against libchewing src/editor/zhuyin_layout/et.rs @ "
    "3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf, sha256 "
    f"{ET_RS_PIN}, LGPL-2.1-or-later, not a table input)"
)
HEADER = "# symbol\tkey  (Bopomofo ETen 倚天, docs/10 §4.3; tone 1 emits nothing)"


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_zh_eten_test", SCRIPT)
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


def _entry() -> list[str]:
    sha = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")["zh_eten.tsv"]
    return [f"- zh_eten.tsv: {sha}", f"  {NOTE}"]


def _et_rs_from(rows: list[tuple[str, str]], builder: ModuleType) -> str:
    """An et.rs-shaped text whose match arms spell `rows` (plus Space)."""
    names = {symbol: name for name, symbol in builder.LIBCHEWING_BOPOMOFO.items()}
    codes = {key: code for code, key in builder.LIBCHEWING_KEYS.items()}
    arms = [f"            {codes[key]} => Bopomofo::{names[symbol]}," for symbol, key in rows]
    arms.append("            KEY_SPACE => Bopomofo::TONE1,")
    return "let bopomofo = match key.code {\n" + "\n".join(arms) + "\n    _ => return;\n};\n"


# ------------------------------------------------ the constants are docs/10's

def test_the_rows_are_docs_10_s4_3s(builder: ModuleType) -> None:
    """§4.3's code block: 37 `symbol=key` pairs, then the four tones."""
    section = _spec_section("### 4.3 ETen (`zh_eten`, 倚天)", "**Goldens**")
    block = section.split("```\n", 1)[1].split("\n```", 1)[0]
    pairs: dict[str, str] = {}
    for line in block.splitlines():
        body = line.removeprefix("tones: ")
        for token in body.split():
            symbol, key = token[0], token[2:]
            assert token[1] == "=" and len(key) == 1, token
            pairs[symbol] = key
    assert pairs == builder.ZH_ETEN_KEYS
    assert len(pairs) == 41
    daqian = [s for s, _k in builder.ZH_DAQIAN]
    assert [s for s, _k in builder.ZH_ETEN] == daqian            # zh_daqian.tsv's order
    assert daqian[-4:] == ["ˊ", "ˇ", "ˋ", "˙"]
    assert builder.ZH_ETEN_ALPHABET == frozenset(
        "abcdefghijklmnopqrstuvwxyz" + "01234789" + "',-./;=")
    assert "Tone 1 types\nnothing, as on Dàqiān" in section


def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    facts = builder.ZH_ETEN_FACTS
    assert facts["rows"] == 41 and facts["distinct keys"] == 41
    assert facts["readings"] == facts["distinct key strings"] == 1_412
    assert facts["rows sharing a key with Dàqiān"] == [["ˇ", "3"], ["ˋ", "4"]]
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    for name in ("zh_eten.symbol_to_key", "zh_eten.tone_to_key"):
        size, sha = facts[name]
        assert re.search(rf"\| `{re.escape(name)}` \| {size:,} \| `{sha}` \|", spec), name
    assert "0 key collisions over the 1,412 readings" in spec
    assert "Only ˇ `3` and ˋ `4` share a key with Dàqiān" in spec


def test_every_assertion_holds_on_the_committed_inputs(builder: ModuleType) -> None:
    daqian = builder.read_bopomofo_table(
        (TABLES / "zh_daqian.tsv").read_text(encoding="utf-8"), "zh_daqian.tsv")
    readings = [r for _c, r in builder._zh_chars_readings(
        (TABLES / "zh_chars.tsv").read_text(encoding="utf-8"))]
    facts = builder.zh_eten_facts(builder.ZH_ETEN, daqian, readings)
    assert facts == builder.ZH_ETEN_FACTS
    builder.check_zh_eten_facts(facts)
    # "ETen never types 5 or 6, Dàqiān never ' or =" (§4.3)
    eten = {k for _s, k in builder.ZH_ETEN}
    assert not eten & {"5", "6"} and not {k for _s, k in daqian} & {"'", "="}


@pytest.mark.parametrize(
    "reading, keys",
    [("ㄋㄧˇ", "ne3"), ("ㄏㄠˇ", "hz3"), ("ㄓˊ", ",2"), ("ㄒㄩㄝˊ", "cuw2"), ("ㄉㄜ˙", "dr1"),
     ("ㄧㄥ", "e-"), ("ㄦˊ", "=2")],
)
def test_the_builders_typing_and_parse(builder: ModuleType, reading: str, keys: str) -> None:
    assert builder.bopomofo_keys(reading, builder.ZH_ETEN) == keys
    assert builder.bopomofo_reading(keys, builder.ZH_ETEN) == reading


@pytest.mark.parametrize("typed", ["", "2", "3n", "n33", "n5", "n6", "n'2x"])
def test_the_builders_parse_refuses_other_shapes(builder: ModuleType, typed: str) -> None:
    """Symbols then at most one final tone key; no bare tone key; `5`, `6`
    are not ETen keys.  (`n'2x`: a tone key before a symbol.)"""
    assert builder.bopomofo_reading(typed, builder.ZH_ETEN) is None


@pytest.mark.parametrize(
    "change, message",
    [
        ({"ㄦ": "2"}, "distinct keys is 40"),                            # a collision
        ({"ㄦ": "5"}, "keys outside the alphabet is ['5']"),
        ({"˙": "="}, "distinct keys is 40"),
    ],
)
def test_a_wrong_table_fails_its_assertions(
    builder: ModuleType, change: dict[str, str], message: str
) -> None:
    daqian = list(builder.ZH_DAQIAN)
    rows = [(s, change.get(s, k)) for s, k in builder.ZH_ETEN]
    readings = [r for _c, r in builder._zh_chars_readings(
        (TABLES / "zh_chars.tsv").read_text(encoding="utf-8"))]
    with pytest.raises(builder.BuildError, match=re.escape(message)):
        builder.check_zh_eten_facts(builder.zh_eten_facts(rows, daqian, readings))


def test_a_reordered_table_fails(builder: ModuleType) -> None:
    rows = [builder.ZH_ETEN[1], builder.ZH_ETEN[0], *builder.ZH_ETEN[2:]]
    facts = builder.zh_eten_facts(rows, list(builder.ZH_DAQIAN), ["ㄋㄧˇ"])
    assert facts["symbols in zh_daqian.tsv's order, then ˊ ˇ ˋ ˙"] is False


# ------------------------------------------------ the et.rs cross-check

def test_et_rs_is_not_a_raw_input(builder: ModuleType) -> None:
    """§9.1: a cross-check source, never a table input."""
    assert builder.CROSS_CHECK_PINS["libchewing-et.rs"] == ET_RS_PIN  # Mozc joins at M16
    assert "libchewing-et.rs" not in builder.RAW_PINS
    assert builder.TARGETS["zh_eten"].raws == ()


def test_parse_et_rs_reads_the_match_arms(builder: ModuleType) -> None:
    text = _et_rs_from(list(builder.ZH_ETEN), builder)
    assert builder.parse_et_rs(text) == dict(builder.ZH_ETEN)   # Space (TONE1) left out


@pytest.mark.parametrize(
    "arm, message",
    [("KEY_F13 => Bopomofo::B,", "unknown key code KEY_F13"),
     ("KEY_B => Bopomofo::BB,", "unknown Bopomofo::BB"),
     ("KEY_B => Bopomofo::P,", "maps a key or symbol twice")],
)
def test_parse_et_rs_fails_closed(builder: ModuleType, arm: str, message: str) -> None:
    text = _et_rs_from(list(builder.ZH_ETEN), builder).replace(
        "match key.code {\n", f"match key.code {{\n            {arm}\n")
    with pytest.raises(builder.BuildError, match=re.escape(message)):
        builder.parse_et_rs(text)
    with pytest.raises(builder.BuildError, match="no `KEY_"):
        builder.parse_et_rs("fn main() {}\n")


def test_the_check_is_skipped_with_a_note_when_absent_or_off_pin(
    builder: ModuleType, tmp_path: Path
) -> None:
    note = builder.et_rs_check(tmp_path, builder.ZH_ETEN)
    assert note.startswith("[note] zh_eten: the et.rs cross-check skipped: libchewing-et.rs "
                           "is missing")
    (tmp_path / "libchewing-et.rs").write_text(_et_rs_from(list(builder.ZH_ETEN), builder),
                                               encoding="utf-8")
    note = builder.et_rs_check(tmp_path, builder.ZH_ETEN)
    assert "not the pin c425bf5a8d43…" in note and "the authored table" in note


def test_a_disagreeing_pinned_et_rs_fails_the_build(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pinned file that disagrees fails (the pin is the file's own sha, so
    the test re-pins a synthetic one)."""
    swapped = [(s, {"ㄑ": "c", "ㄒ": "7"}.get(s, k)) for s, k in builder.ZH_ETEN]
    text = _et_rs_from(swapped, builder)
    (tmp_path / "libchewing-et.rs").write_text(text, encoding="utf-8")
    monkeypatch.setitem(builder.CROSS_CHECK_PINS, "libchewing-et.rs",
                        hashlib.sha256(text.encode("utf-8")).hexdigest())
    with pytest.raises(builder.BuildError, match=r"differs from libchewing et\.rs: ㄑ: table '7', "
                                                 r"et\.rs 'c'; ㄒ: table 'c', et\.rs '7'"):
        builder.et_rs_check(tmp_path, builder.ZH_ETEN)
    good = _et_rs_from(list(builder.ZH_ETEN), builder)
    (tmp_path / "libchewing-et.rs").write_text(good, encoding="utf-8")
    monkeypatch.setitem(builder.CROSS_CHECK_PINS, "libchewing-et.rs",
                        hashlib.sha256(good.encode("utf-8")).hexdigest())
    assert builder.et_rs_check(tmp_path, builder.ZH_ETEN).startswith(
        "[..] zh_eten: equal to libchewing et.rs")


@pytest.mark.skipif(not ET_RS.is_file(), reason="tables/raw/libchewing-et.rs absent")
def test_the_pinned_et_rs_equals_the_table(builder: ModuleType) -> None:
    """docs/10 §4.3: equal to libchewing's et.rs (when the raw is present)."""
    if hashlib.sha256(ET_RS.read_bytes()).hexdigest() != ET_RS_PIN:
        pytest.skip("tables/raw/libchewing-et.rs is not the pinned file")
    assert builder.parse_et_rs(ET_RS.read_text(encoding="utf-8")) == dict(builder.ZH_ETEN)
    assert builder.et_rs_check(ET_RS.parent, builder.ZH_ETEN) == (
        "[..] zh_eten: equal to libchewing et.rs @ 3c4a93aa (sha256 c425bf5a8d43…): 41 rows, "
        "tone 1 (Space) types nothing")


# ------------------------------------------------------ the committed table

def test_the_committed_table_is_the_builders_text(builder: ModuleType) -> None:
    data = (TABLES / "zh_eten.tsv").read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    text = data.decode("utf-8")
    assert text == builder.zh_eten_text(builder.ZH_ETEN)
    lines = text.split("\n")
    assert lines[0] == HEADER
    assert [tuple(line.split("\t")) for line in lines[1:-1]] == list(builder.ZH_ETEN)
    listed = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")
    assert hashlib.sha256(data).hexdigest() == listed["zh_eten.tsv"]


def test_the_loader_reads_the_committed_table(builder: ModuleType) -> None:
    eten = tables.zh_eten()
    assert list(eten.symbol_to_key.items()) == list(builder.ZH_ETEN[:37])
    assert list(eten.tone_to_key.items()) == list(builder.ZH_ETEN[37:])
    for name, attr in (("zh_eten.symbol_to_key", eten.symbol_to_key),
                       ("zh_eten.tone_to_key", eten.tone_to_key)):
        assert (gf.size_of(attr), gf.sha256_hex(attr)) == builder.ZH_ETEN_FACTS[name]


# ------------------------------------------------------------ the target

def test_zh_eten_target(builder: ModuleType) -> None:
    """docs/10 §9.3: its own target, output zh_eten.tsv, committed inputs
    zh_daqian.tsv and zh_chars.tsv, no raw, no tool, no source block."""
    target = builder.TARGETS["zh_eten"]
    assert target.outputs == ("zh_eten.tsv",)
    assert (target.raws, target.inputs, target.tools, target.source_block) == (
        (), ("zh_daqian.tsv", "zh_chars.tsv"), (), None)
    assert target.notes == {"zh_eten.tsv": (NOTE,)}
    assert builder.ZH_ETEN_NOTE == NOTE
    names = list(builder.TARGETS)
    assert names.index("zh_eten") == names.index("vi_vni") + 1


def test_zh_eten_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "zh_eten"]) == builder.EXIT_REFUSED
    assert ("refusing to write zh_eten.tsv: it is listed in VERSIONS.md"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def _before_eten_root(tmp_path: Path) -> Path:
    """tables/ as it was just before the zh_eten build: the v2.3 edition as
    VERSIONS.md (M16's first table lands on it), no zh_eten.tsv."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    (root / "zh_eten.tsv").unlink()
    for edition in (root / "editions").iterdir():
        if "zh_eten.tsv" in parse_manifest(edition.read_bytes(), edition.name):
            edition.unlink()
    shutil.copyfile(root / "editions" / "v2.3.md", root / "VERSIONS.md")
    return root


@pytest.mark.parametrize("with_et_rs", [False, True], ids=["no-raw", "et-rs"])
def test_building_writes_the_committed_table_and_the_entry(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str], with_et_rs: bool,
) -> None:
    if with_et_rs and not (ET_RS.is_file()
                           and hashlib.sha256(ET_RS.read_bytes()).hexdigest() == ET_RS_PIN):
        pytest.skip("tables/raw/libchewing-et.rs absent or not the pinned file")
    root = _before_eten_root(tmp_path)
    raw = ET_RS.parent if with_et_rs else tmp_path / "no-raw"
    before = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(raw), "zh_eten"]) == 0
    out = capsys.readouterr().out
    assert ("[..] zh_eten: 41 rows, zh_daqian.tsv's symbols, injective; 1,412 readings type to "
            "1,412 distinct key strings that parse back; both fingerprints hold") in out
    if with_et_rs:
        assert "[..] zh_eten: equal to libchewing et.rs @ 3c4a93aa" in out
    else:
        assert "[note] zh_eten: the et.rs cross-check skipped: libchewing-et.rs is missing" in out
    assert (root / "zh_eten.tsv").read_bytes() == (TABLES / "zh_eten.tsv").read_bytes()
    built = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert additions(before, built) == ([], _entry())
    # the committed VERSIONS.md extends this build (later M16 tables follow it)
    additions(built, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))


def test_the_target_needs_the_listed_inputs(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_eten_root(tmp_path)
    with (root / "zh_daqian.tsv").open("a", encoding="utf-8") as f:
        f.write("ㄪ\t=\n")
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "zh_eten"]) == builder.EXIT_FAIL
    assert ("cannot build zh_eten: committed table zh_daqian.tsv does not match"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def test_the_builder_writes_nothing_when_an_assertion_fails(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _before_eten_root(tmp_path)
    before = _snapshot(root)
    swapped = tuple((s, {"ˊ": "1", "˙": "2"}.get(s, k)) for s, k in builder.ZH_ETEN)
    monkeypatch.setattr(builder, "ZH_ETEN", swapped)
    assert builder.main(["--tables-dir", str(root), "zh_eten"]) == builder.EXIT_FAIL
    assert "build failed: zh_eten assertions failed: zh_eten.tone_to_key is" in (
        capsys.readouterr().err)
    assert _snapshot(root) == before


# ------------------------------------------------ VERSIONS.md (§1.4, §1.8, §9.1)

def test_versions_md_gained_exactly_the_eten_entry_after_vi_vni() -> None:
    """Read on the M16 manifest (v2.4), which the live VERSIONS.md extends."""
    v23 = (TABLES / "editions" / "v2.3.md").read_text(encoding="utf-8")
    current = M16_MANIFEST.read_text(encoding="utf-8")
    additions(current, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))
    blocks, lines = additions(v23, current)
    assert blocks == []
    assert lines[:2] == _entry()
    listed = parse_manifest(current.encode("utf-8"), "VERSIONS.md")
    assert list(listed).index("zh_eten.tsv") == list(listed).index("vi_vni.tsv") + 1
    # §9.1, last paragraph: the note names this spec and the cross-check's sha256
    assert "docs/10-v3-spec.md §4.3" in lines[1] and ET_RS_PIN in lines[1]


def test_the_edition_prefixes_stay_unique() -> None:
    """§1.4: VERSIONS.md and every edition file have pairwise-distinct
    6-byte prefixes (deduplicated by sha256)."""
    shas = {hashlib.sha256(path.read_bytes()).hexdigest() for _n, path in manifest_files(TABLES)}
    assert len({sha[:12] for sha in shas}) == len(shas)


def test_the_license_rows_say_authored_mit_and_name_the_cross_check() -> None:
    text = (TABLES / "LICENSES.md").read_text(encoding="utf-8")
    rows = [line for line in text.split("\n") if line.startswith("| `")]
    (row,) = [r for r in rows if "`zh_eten.tsv`" in r]
    derived, license_ = row.split(" | ")[1:3]
    assert derived.startswith("authored here, pinned by docs/10")
    assert license_.startswith("MIT")
    section = text.split("## Cross-check sources (not table inputs)\n", 1)[1].split("\n## ", 1)[0]
    assert "et.rs" in section and "LGPL-2.1-or-later" in section
    assert ET_RS_PIN in section and "3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf" in section
    assert "not committed or published" in " ".join(section.split())


# --------------------------------------------------- the byte-flip ritual

def test_flipping_a_byte_of_zh_eten_names_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("你好", source_language="zh", layout="zh_eten")
    assert minted.ciphertext == "ne3hz3"
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    table = root / "zh_eten.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape("zh_eten.tsv")):
        decode(minted.ciphertext, minted.key)
