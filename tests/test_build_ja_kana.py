"""The `ja_kana` builder target and the table it wrote (docs/10 §5, §9.1-§9.3,
§1.4, §1.7; M16).

- tables/ja_kana.tsv: authored (MIT), `kana<TAB>keys`, 77 rows in code
  point order: exactly the 76 distinct kana of ja_romaji.tsv's kana column
  plus っ; a voiced kana is its base key + `[`, a semi-voiced one + `]`;
- before writing, the target asserts: 77 rows, injective; the 54-symbol
  alphabet exactly; every ja_skk.tsv reading typeable — 130,698 rows =
  130,697 distinct readings (one duplicated row, がいひ), 0 collisions,
  parse∘type = identity on all; む in 2,615 readings (2,642 times in the
  rows); the §1.7 fingerprint; and the Mozc check in both directions when
  both Mozc raws are present at their pins — cross-check sources, never
  table inputs: absent or off-pin, the check is skipped with a note;
- VERSIONS.md gained exactly the one entry, with a note line naming docs/10
  and both Mozc sha256s, and no source block; the new edition's 6-byte
  prefix is unique; the write guard refuses it once listed; verify mode
  always rebuilds it;
- a byte flip of the table makes decoding a kana key fail naming it.

Everything runs offline; the tests that read the pinned Mozc files skip
when they are absent.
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
RAW = TABLES / "raw"
SPEC = ROOT / "docs" / "10-v3-spec.md"
# The manifest M16 froze (tag v2.4): VERSIONS.md as this target left it,
# before M17 appended its source block and tables.
M16_MANIFEST = TABLES / "editions" / "v2.4.md"
MOZC_COMMIT = "b9c3fcbd6d76b19649ef572324fa9da2559bc18e"
MAC_KANA_PIN = "e0a8535aeef495351deaf45f75806e45b02bf8ec6aa5782189b666ae6689b0fe"
KANA_PIN = "4116a66ff0eecac7f1c9a65e561b5b674828818ac1b304df271e71fcef587892"
NOTE = (
    "(layout pinned by docs/10-v3-spec.md §5 (JIS kana on US key positions), not derived "
    "from raw data; cross-checked at build time against Mozc src/data/preedit/mac-kana.tsv "
    f"(sha256 {MAC_KANA_PIN}) and src/data/preedit/kana.tsv (sha256 {KANA_PIN}) @ "
    f"{MOZC_COMMIT}, BSD-3-Clause, not table inputs)"
)
HEADER = ("# kana\tkeys  (JIS kana on US key positions, docs/10 §5: a voiced kana is its base "
          "key + [, a semi-voiced one + ]; code point order)")


def _pinned(name: str, pin: str) -> bool:
    path = RAW / name
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == pin


needs_mozc = pytest.mark.skipif(
    not (_pinned("mozc-mac-kana.tsv", MAC_KANA_PIN) and _pinned("mozc-kana.tsv", KANA_PIN)),
    reason="tables/raw/mozc-*.tsv absent or not the pinned files")


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_ja_kana_test", SCRIPT)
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


def _spec_section() -> str:
    return SPEC.read_text(encoding="utf-8").split("## 5. Japanese kana (`ja_kana`)", 1)[1].split(
        "\n## 6.", 1)[0]


def _entry() -> list[str]:
    sha = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")["ja_kana.tsv"]
    return [f"- ja_kana.tsv: {sha}", f"  {NOTE}"]


def _committed_inputs(builder: ModuleType) -> tuple[list[str], list[str]]:
    romaji = builder._first_column((TABLES / "ja_romaji.tsv").read_text(encoding="utf-8"))
    skk = builder._first_column((TABLES / "ja_skk.tsv").read_text(encoding="utf-8"))
    return romaji, skk


def _romaji_types(reading: str) -> bool:
    from keypath.errors import LayoutError
    from keypath.layouts.ja_romaji import kana_to_romaji

    try:
        kana_to_romaji(reading)
    except LayoutError:
        return False
    return True


# ------------------------------------------------ the constants are docs/10's

def test_the_rows_are_docs_10_s5s(builder: ModuleType) -> None:
    """§5's code block: the one-key `kana=key` pairs, then the voiced and
    semi-voiced kana, each its base key + `[` / `]`."""
    block = _spec_section().split("```\n", 1)[1].split("\n```", 1)[0]
    one: dict[str, str] = {}
    voiced: dict[str, list[str]] = {}
    for line in block.splitlines():
        if line.startswith("base+"):
            mark, kana = line[len("base+"):].split(" : ")
            voiced[mark] = kana.split()
            continue
        for token in line.split(" "):
            kana, key = token[0], token[2:]
            assert token[1] == "=" and len(key) == 1, token
            one[kana] = key
    assert one == builder.JA_KANA_ONE_KEY and len(one) == 52
    assert voiced == {"[": list(builder.JA_KANA_VOICED), "]": list(builder.JA_KANA_SEMI_VOICED)}
    rows = dict(builder.JA_KANA)
    for mark, kana_list in voiced.items():
        for kana in kana_list:
            base = chr(ord(kana) - (1 if mark == "[" else 2))  # が = か + 1, ぱ = は + 2
            assert rows[kana] == one[base] + mark, kana
    assert len(rows) == 77 and [k for k, _ in builder.JA_KANA] == sorted(rows)
    assert builder.JA_KANA_ALPHABET == frozenset(
        "&'()*+,-./0123456789;=VZ[\\]`abcdefghijklmnopqrstuvwxyz")
    assert len(builder.JA_KANA_ALPHABET) == 54


def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    facts = builder.JA_KANA_FACTS
    assert facts["rows"] == facts["distinct keys"] == 77
    assert facts["ja_skk.tsv rows"] == 130_698
    assert facts["readings"] == facts["distinct key strings"] == 130_697
    assert facts["duplicated rows"] == ["がいひ"]
    assert (facts["readings with む"], facts["む in the rows"]) == (2_615, 2_642)
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    size, sha = facts["ja_kana.keys_by_kana"]
    assert re.search(rf"\| `ja_kana.keys_by_kana` \| {size:,} \| `{sha}` \|", spec)
    section = " ".join(_spec_section().split())
    assert ("77 rows, injective; every `ja_skk.tsv` reading typeable — 130,698 rows = 130,697 "
            "distinct readings (one duplicated row, がいひ), 0 collisions, and parse∘type = "
            "identity on all; む occurs in 2,615 readings (2,642 times in the rows).") in section


def test_every_assertion_holds_on_the_committed_inputs(builder: ModuleType) -> None:
    romaji, skk = _committed_inputs(builder)
    facts = builder.ja_kana_facts(builder.JA_KANA, romaji, skk, _romaji_types)
    assert facts == builder.JA_KANA_FACTS
    builder.check_ja_kana_facts(facts)
    # the domain: the 76 distinct kana of ja_romaji.tsv's kana column, plus っ
    kana = set("".join(romaji))
    assert len(kana) == 76 and "っ" not in kana
    assert {k for k, _ in builder.JA_KANA} == kana | {"っ"}


@pytest.mark.parametrize(
    "reading, keys",
    [("ありがとう", "3lt[s4"), ("にっぽんご", "iZ-]yb["), ("とうきょう", "s4g(4"), ("ねこ", ",b"),
     ("むずかしい", "\\r[tde"), ("がっこう", "t[Zb4"), ("きって", "gZw"), ("ぱん", "f]y"),
     ("こゑ", "b+"), ("しほさゐ", "d-xV")],
)
def test_the_builders_typing_and_parse(builder: ModuleType, reading: str, keys: str) -> None:
    assert builder.kana_keys(reading, builder.JA_KANA) == keys
    assert builder.kana_reading(keys, builder.JA_KANA) == reading


@pytest.mark.parametrize("typed", ["", "[", "]", "4[", "t[[", "t]", "V]", "Q", " "])
def test_the_builders_parse_refuses_other_sequences(builder: ModuleType, typed: str) -> None:
    """A two-key entry before a one-key entry; nothing else parses: a lone
    voicing key, ゔ (`4[`, no row), か + ゜ (`t]`), a key off the table."""
    assert builder.kana_reading(typed, builder.JA_KANA) is None


@pytest.mark.parametrize(
    "change, message",
    [
        ({"む": "e"}, "distinct keys is 76"),                                   # a collision
        ({"む": "Q"}, "keys outside the alphabet is ['Q']"),
        ({"む": "Q"}, "alphabet keys no row uses is ['\\\\']"),
        ({"が": "t]"}, "two-key rows that are not base key + [ or ] is ['が']"),
    ],
)
def test_a_wrong_table_fails_its_assertions(
    builder: ModuleType, change: dict[str, str], message: str
) -> None:
    romaji, _skk = _committed_inputs(builder)
    rows = tuple((k, change.get(k, v)) for k, v in builder.JA_KANA)
    facts = builder.ja_kana_facts(rows, romaji, ["むら", "かあ"], _romaji_types)
    with pytest.raises(builder.BuildError, match=re.escape(message)):
        builder.check_ja_kana_facts(facts)


def test_a_missing_or_extra_kana_fails(builder: ModuleType) -> None:
    romaji, _skk = _committed_inputs(builder)
    rows = tuple((k, v) for k, v in builder.JA_KANA if k != "ゑ") + (("ゔ", "4["),)
    facts = builder.ja_kana_facts(tuple(sorted(rows)), romaji, ["こゑ"], _romaji_types)
    assert facts["kana beyond ja_romaji.tsv's kana column and っ"] == ["ゔ"]
    assert facts["ja_romaji.tsv kana and っ without a row"] == ["ゑ"]
    assert facts["readings with a kana no row types"] == ["こゑ"]
    reordered = (builder.JA_KANA[1], builder.JA_KANA[0], *builder.JA_KANA[2:])
    assert builder.ja_kana_facts(reordered, romaji, [], _romaji_types)[
        "rows in code point order"] is False


# ------------------------------------------------ the Mozc cross-check

def _mac_kana_from(builder: ModuleType, rows: tuple[tuple[str, str], ...]) -> str:
    """A mac-kana.tsv-shaped text that types `rows`' one-key rows, with the
    rows §5 ignores (JIS-only, keypad, other kana, the voicing marks)."""
    names = {cap: name for name, cap in builder.MOZC_KEYCAPS.items()}
    shifted = {cap: base for base, cap in builder.US_SHIFTED.items()}
    lines = ["kVK_JIS_Yen\tー", "Keypad0\t\t0", "Shift 3\tぁ", "LeftBracket\t゛",
             "RightBracket\t゜"]
    for kana, keys in rows:
        if len(keys) != 1:
            continue
        name = names[keys] if keys in names else f"Shift {names[shifted[keys]]}"
        lines.append(f"{name}\t{kana}")
    return "\n".join(lines) + "\n"


def _kana_tsv_from(builder: ModuleType) -> str:
    lines = ["う゛\tゔ"]
    for kana in builder.JA_KANA_VOICED + builder.JA_KANA_SEMI_VOICED:
        base = chr(ord(kana) - (1 if kana in builder.JA_KANA_VOICED else 2))
        lines.append(f"{base}{'゛' if kana in builder.JA_KANA_VOICED else '゜'}\t{kana}")
    return "\n".join(lines) + "\n"


def test_the_mozc_files_are_not_raw_inputs(builder: ModuleType) -> None:
    """§9.1: cross-check sources, never table inputs."""
    assert builder.CROSS_CHECK_PINS["mozc-mac-kana.tsv"] == MAC_KANA_PIN
    assert builder.CROSS_CHECK_PINS["mozc-kana.tsv"] == KANA_PIN
    assert not {"mozc-mac-kana.tsv", "mozc-kana.tsv"} & set(builder.RAW_PINS)
    assert builder.TARGETS["ja_kana"].raws == ()


def test_parse_mac_kana_reads_us_keycaps(builder: ModuleType) -> None:
    """§5: an unshifted name is its keycap (Grave `, Backslash \\, letters
    lowercase), Shift + key the shifted keycap (Shift 0 ), Shift Equal +,
    Shift Z Z); kVK_JIS_* and Keypad* rows are ignored."""
    parsed = builder.parse_mac_kana(_mac_kana_from(builder, builder.JA_KANA))
    assert parsed["`"] == "ろ" and parsed["\\"] == "む" and parsed["a"] == "ち"
    assert (parsed[")"], parsed["+"], parsed["Z"], parsed["V"]) == ("を", "ゑ", "っ", "ゐ")
    assert (parsed["&"], parsed["*"], parsed["("]) == ("ゃ", "ゅ", "ょ")
    assert parsed["#"] == "ぁ" and parsed["["] == "゛"
    assert "ー" not in parsed.values() and "0" in parsed and parsed["0"] == "わ"


@pytest.mark.parametrize(
    "line, message",
    [("F13\tあ", "unknown key name 'F13'"), ("Shift Tab\tあ", "unknown key name 'Shift Tab'"),
     ("う゛\tゔ", "unknown key name 'う゛'"),
     ("A\t", "key 'A' has no output"), ("A\tち\nA\tち", "keycap 'a' is listed twice")],
)
def test_parse_mac_kana_fails_closed(builder: ModuleType, line: str, message: str) -> None:
    with pytest.raises(builder.BuildError, match=re.escape(message)):
        builder.parse_mac_kana(line + "\n")
    with pytest.raises(builder.BuildError, match="no key rows"):
        builder.parse_mac_kana("Keypad1\t\t1\n")


def test_parse_mozc_compositions(builder: ModuleType) -> None:
    rows = builder.parse_mozc_compositions(_kana_tsv_from(builder))
    assert rows[0] == ("う", "゛", "ゔ") and len(rows) == 26
    with pytest.raises(builder.BuildError, match="is not a `kana mark<TAB>kana` row"):
        builder.parse_mozc_compositions("かか\tが\n")


def test_the_check_is_skipped_with_a_note_when_absent_or_off_pin(
    builder: ModuleType, tmp_path: Path
) -> None:
    romaji, _skk = _committed_inputs(builder)
    note = builder.mozc_check(tmp_path, builder.JA_KANA, romaji)
    assert note.startswith("[note] ja_kana: the Mozc check skipped: mozc-mac-kana.tsv is missing")
    assert "the authored table (docs/10 §5) stands" in note
    (tmp_path / "mozc-mac-kana.tsv").write_text(_mac_kana_from(builder, builder.JA_KANA),
                                                encoding="utf-8")
    note = builder.mozc_check(tmp_path, builder.JA_KANA, romaji)
    assert "mozc-mac-kana.tsv has sha256" in note and "not the pin e0a8535aeef4…" in note


def _repin(builder: ModuleType, monkeypatch: pytest.MonkeyPatch, raw: Path,
           mac_kana: str, kana: str) -> None:
    for name, data in (("mozc-mac-kana.tsv", mac_kana), ("mozc-kana.tsv", kana)):
        (raw / name).write_text(data, encoding="utf-8")
        monkeypatch.setitem(builder.CROSS_CHECK_PINS, name,
                            hashlib.sha256(data.encode("utf-8")).hexdigest())


def test_both_directions_of_the_check(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """(1) ja_kana → mac-kana.tsv for each one-key row; (2) the 25 two-key
    rows = kana.tsv's compositions whose result is a ja_romaji kana (ゔ is
    left out).  Synthetic files are re-pinned by their own sha256."""
    romaji, _skk = _committed_inputs(builder)
    good_mac, good_kana = _mac_kana_from(builder, builder.JA_KANA), _kana_tsv_from(builder)
    _repin(builder, monkeypatch, tmp_path, good_mac, good_kana)
    assert builder.mozc_check(tmp_path, builder.JA_KANA, romaji).startswith(
        "[..] ja_kana: equal to Mozc @ b9c3fcbd in both directions")
    # direction 1: Mozc types む on another key
    swapped = tuple((k, {"む": "e", "い": "\\"}.get(k, v)) for k, v in builder.JA_KANA)
    _repin(builder, monkeypatch, tmp_path, _mac_kana_from(builder, swapped), good_kana)
    with pytest.raises(builder.BuildError, match=re.escape(
            "い: table 'e', mac-kana.tsv ['\\\\']; む: table '\\\\', mac-kana.tsv ['e']")):
        builder.mozc_check(tmp_path, builder.JA_KANA, romaji)
    # direction 2: a composition the table lacks, and one it voices otherwise
    bad_kana = good_kana.replace("ほ゜\tぽ\n", "ほ゛\tぽ\n")
    _repin(builder, monkeypatch, tmp_path, good_mac, bad_kana)
    with pytest.raises(builder.BuildError, match=re.escape("ぽ: table '-]', kana.tsv '-['")):
        builder.mozc_check(tmp_path, builder.JA_KANA, romaji)
    # ゔ must be the one composition left out
    _repin(builder, monkeypatch, tmp_path, good_mac, good_kana.replace("う゛\tゔ\n", ""))
    with pytest.raises(builder.BuildError, match=re.escape("left out are [], not ['ゔ']")):
        builder.mozc_check(tmp_path, builder.JA_KANA, romaji)


@needs_mozc
def test_the_pinned_mozc_files_equal_the_table(builder: ModuleType) -> None:
    """docs/10 §5: the Mozc check passes in both directions (when present)."""
    romaji, _skk = _committed_inputs(builder)
    mac_kana = builder.parse_mac_kana((RAW / "mozc-mac-kana.tsv").read_text(encoding="utf-8"))
    compositions = builder.parse_mozc_compositions(
        (RAW / "mozc-kana.tsv").read_text(encoding="utf-8"))
    assert len(compositions) == 26
    problems, left_out = builder.mozc_differences(builder.JA_KANA, mac_kana, compositions, romaji)
    assert (problems, left_out) == ([], ["ゔ"])
    assert builder.mozc_check(RAW, builder.JA_KANA, romaji) == (
        "[..] ja_kana: equal to Mozc @ b9c3fcbd in both directions: mac-kana.tsv types each of "
        "the 52 one-key rows on exactly its key; 25 of kana.tsv's 26 compositions are the "
        "two-key rows (ゔ left out: neither ja surface types it)")
    # the entries with no ja_kana row are ignored (ぁ, ー, 、, 。, …)
    ignored = sorted(set(mac_kana.values()) - {k for k, _ in builder.JA_KANA})
    assert {"ぁ", "ー", "、", "。"} <= set(ignored)


# ------------------------------------------------------ the committed table

def test_the_committed_table_is_the_builders_text(builder: ModuleType) -> None:
    data = (TABLES / "ja_kana.tsv").read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    text = data.decode("utf-8")
    assert text == builder.ja_kana_text(builder.JA_KANA)
    lines = text.split("\n")
    assert lines[0] == HEADER
    assert [tuple(line.split("\t")) for line in lines[1:-1]] == list(builder.JA_KANA)
    listed = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")
    assert hashlib.sha256(data).hexdigest() == listed["ja_kana.tsv"]


def test_the_loader_reads_the_committed_table(builder: ModuleType) -> None:
    kana = tables.ja_kana()
    assert list(kana.keys_by_kana.items()) == list(builder.JA_KANA)
    attr = kana.keys_by_kana
    assert (gf.size_of(attr), gf.sha256_hex(attr)) == builder.JA_KANA_FACTS["ja_kana.keys_by_kana"]


# ------------------------------------------------------------ the target

def test_ja_kana_target(builder: ModuleType) -> None:
    """docs/10 §9.3: its own target, output ja_kana.tsv, committed inputs
    ja_romaji.tsv and ja_skk.tsv, no raw, no tool, no source block; after
    zh_jyutping."""
    target = builder.TARGETS["ja_kana"]
    assert target.outputs == ("ja_kana.tsv",)
    assert (target.raws, target.inputs, target.tools, target.source_block) == (
        (), ("ja_romaji.tsv", "ja_skk.tsv"), (), None)
    assert target.notes == {"ja_kana.tsv": (NOTE,)}
    assert builder.JA_KANA_NOTE == NOTE
    names = list(builder.TARGETS)
    assert names.index("ja_kana") == names.index("zh_jyutping") + 1


def test_ja_kana_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "ja_kana"]) == builder.EXIT_REFUSED
    assert ("refusing to write ja_kana.tsv: it is listed in VERSIONS.md"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def _before_kana_root(tmp_path: Path) -> Path:
    """tables/ as it was just before the ja_kana build: the M16 manifest
    (editions/v2.4.md; the live VERSIONS.md extends it since M17) cut right
    before the ja_kana.tsv entry (v2.3 plus the ETen and Jyutping entries),
    no ja_kana.tsv, and no edition that lists it."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    (root / "ja_kana.tsv").unlink()
    for edition in (root / "editions").iterdir():
        if "ja_kana.tsv" in parse_manifest(edition.read_bytes(), edition.name):
            edition.unlink()
    current = M16_MANIFEST.read_text(encoding="utf-8")
    cut = current[: current.index("- ja_kana.tsv: ")]
    (root / "VERSIONS.md").write_text(cut, encoding="utf-8")
    v23 = (TABLES / "editions" / "v2.3.md").read_text(encoding="utf-8")
    blocks, lines = additions(v23, cut)
    assert blocks == [] and [line.split(":")[0] for line in lines[::2]] == [
        "- zh_eten.tsv", "- zh_jyutping.tsv"]
    return root


@pytest.mark.parametrize("with_mozc", [False, True], ids=["no-raw", "mozc"])
def test_building_writes_the_committed_table_and_the_entry(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str], with_mozc: bool,
) -> None:
    if with_mozc and not (_pinned("mozc-mac-kana.tsv", MAC_KANA_PIN)
                          and _pinned("mozc-kana.tsv", KANA_PIN)):
        pytest.skip("tables/raw/mozc-*.tsv absent or not the pinned files")
    root = _before_kana_root(tmp_path)
    raw = RAW if with_mozc else tmp_path / "no-raw"
    before = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(raw), "ja_kana"]) == 0
    out = capsys.readouterr().out
    assert ("[..] ja_kana: 77 rows in code point order, injective; 130,697 ja_skk.tsv readings "
            "(130,698 rows) type to 130,697 distinct key strings that parse back; む in 2,615 "
            "readings; the fingerprint holds") in out
    if with_mozc:
        assert "[..] ja_kana: equal to Mozc @ b9c3fcbd in both directions" in out
    else:
        assert "[note] ja_kana: the Mozc check skipped: mozc-mac-kana.tsv is missing" in out
    assert (root / "ja_kana.tsv").read_bytes() == (TABLES / "ja_kana.tsv").read_bytes()
    built = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert additions(before, built) == ([], _entry())
    # the M16 manifest (v2.4) is exactly this build, and the live VERSIONS.md
    # extends it (M17 appends its tables)
    assert built == M16_MANIFEST.read_text(encoding="utf-8")
    additions(built, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))


def test_the_target_needs_the_listed_inputs(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_kana_root(tmp_path)
    with (root / "ja_romaji.tsv").open("a", encoding="utf-8") as f:
        f.write("ゔ\tvu\n")
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "ja_kana"]) == builder.EXIT_FAIL
    assert ("cannot build ja_kana: committed table ja_romaji.tsv does not match"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def test_the_builder_writes_nothing_when_an_assertion_fails(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _before_kana_root(tmp_path)
    before = _snapshot(root)
    swapped = tuple((k, {"む": "e", "い": "\\"}.get(k, v)) for k, v in builder.JA_KANA)
    monkeypatch.setattr(builder, "JA_KANA", swapped)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(tmp_path / "no-raw"),
                         "ja_kana"]) == builder.EXIT_FAIL
    assert "build failed: ja_kana assertions failed: ja_kana.keys_by_kana is" in (
        capsys.readouterr().err)
    assert _snapshot(root) == before


# ------------------------------------------------ VERSIONS.md (§1.4, §1.8, §9.1)

def test_versions_md_gained_exactly_the_kana_entry_after_jyutping() -> None:
    """No source block (§9.1: a cross-check source is never a table input);
    the entry right after zh_jyutping.tsv's, its note naming this spec and
    both Mozc sha256s.  Read on the M16 manifest (v2.4), which the live
    VERSIONS.md extends."""
    v23 = (TABLES / "editions" / "v2.3.md").read_text(encoding="utf-8")
    current = M16_MANIFEST.read_text(encoding="utf-8")
    additions(current, (TABLES / "VERSIONS.md").read_text(encoding="utf-8"))
    blocks, lines = additions(v23, current)
    assert blocks == []
    assert lines[4:6] == _entry()
    listed = parse_manifest(current.encode("utf-8"), "VERSIONS.md")
    assert list(listed).index("ja_kana.tsv") == list(listed).index("zh_jyutping.tsv") + 1
    assert "docs/10-v3-spec.md §5" in lines[5]
    assert MAC_KANA_PIN in lines[5] and KANA_PIN in lines[5]
    assert "## Source: Mozc" not in current


def test_the_edition_prefixes_stay_unique() -> None:
    """§1.4: VERSIONS.md and every edition file have pairwise-distinct
    6-byte prefixes (deduplicated by sha256)."""
    shas = {hashlib.sha256(path.read_bytes()).hexdigest() for _n, path in manifest_files(TABLES)}
    assert len({sha[:12] for sha in shas}) == len(shas)


def test_the_license_rows_say_authored_mit_and_name_the_cross_check() -> None:
    text = (TABLES / "LICENSES.md").read_text(encoding="utf-8")
    rows = [line for line in text.split("\n") if line.startswith("| `")]
    (row,) = [r for r in rows if "`ja_kana.tsv`" in r]
    derived, license_ = row.split(" | ")[1:3]
    assert derived.startswith("authored here, pinned by docs/10")
    assert license_.startswith("MIT")
    section = text.split("## Cross-check sources (not table inputs)\n", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert "Mozc" in flat and "BSD-3-Clause" in flat and MOZC_COMMIT in flat
    assert MAC_KANA_PIN in flat and KANA_PIN in flat
    assert "not committed or published" in flat


# --------------------------------------------------- the byte-flip ritual

def test_flipping_a_byte_of_ja_kana_names_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("東京", source_language="ja", layout="ja_kana")
    assert minted.ciphertext == "s4g(4"
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    table = root / "ja_kana.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape("ja_kana.tsv")):
        decode(minted.ciphertext, minted.key)
