"""The `el_greek` builder target, the table it wrote and the §7.2 CLDR check
(docs/10 §7.1-§7.2, §9.1-§9.3, §1.4, §1.7; M17).

- tables/el_greek.tsv: authored (MIT), `letter<TAB>keys`, the 36 rows of
  docs/10 §7.1 in its listing order: 25 letters on one key, the 11 accented
  ones on a dead key (`;` tonos, `:` dialytika, `W` dialytika-tonos) and
  their vowel's key;
- before writing, the target asserts: exactly the 36 letters of §3.2,
  injective, the §3.1 alphabet exactly, every accented row a dead key + its
  vowel's key, prefix-free (so §7.1's left-to-right decode is unique), every
  letter parses back, and the §1.7 fingerprint; and, when both CLDR
  release-43 keyboard files are present at their pins, §7.2's
  `derive_layout` reproduces el_greek.tsv (36/36) and the committed
  ru_jcuken.tsv (33/33) — cross-check sources, never table inputs: absent or
  off-pin, the check is skipped with a note;
- derive_layout's rules are pinned on small synthetic LDML files, so CI
  (which has no raws) covers them;
- VERSIONS.md gained the entry with a note naming docs/10 §7.1 and the CLDR
  sha256s; the write guard refuses it once listed; verify mode always
  rebuilds it; a byte flip of the table makes decoding a key of its edition
  fail naming it.

Everything runs offline; the tests that read the pinned CLDR files skip when
they are absent.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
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

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
RAW = TABLES / "raw"
SPEC = ROOT / "docs" / "10-v3-spec.md"
CLDR_COMMIT = "66d15bfc1b4762b38bf1330319534e237d4670a3"
EL_PIN = "25399fc0cbffa33732e2e8e3c61ea1db307db1a505cb67b70164e9723e2a1bd5"
RU_PIN = "102f149d9553606d2d65cbfc0800d00da6fb07220d12915b988bd94db1485999"
LICENSE_PIN = "830ec6dd25a943b70a31d74caa56b08b34c35f5c9679fba664c1658712849271"
NOTE = (
    "(layout pinned by docs/10-v3-spec.md §7.1 (Windows Greek KLID 00000408 on US key "
    "positions), not derived from raw data; cross-checked at build time by the docs/10 §7.2 "
    f"derivation from CLDR release-43 @ {CLDR_COMMIT} keyboards/windows/el-t-k0-windows.xml "
    f"(sha256 {EL_PIN}), which also derives ru_jcuken.tsv from "
    f"keyboards/windows/ru-t-k0-windows.xml (sha256 {RU_PIN}), Unicode, Inc. License "
    "Agreement – Data Files and Software, not table inputs)"
)
HEADER = ("# letter\tkeys  (Windows Greek KLID 00000408 on US key positions, docs/10 §7.1: ; is "
          "the tonos dead key, : (Shift-;) dialytika, W (Shift-W) dialytika-tonos; q types the "
          "Greek question mark and no letter)")
# docs/10 §3.2: α-ω (U+03B1-U+03C9, ς included) and the eleven accented letters.
LETTERS = [chr(cp) for cp in range(0x03B1, 0x03CA)] + list("άέήίόύώϊϋΐΰ")
RU_LETTERS = [chr(cp) for cp in range(0x0430, 0x0450)] + ["ё"]


def _pinned(name: str, pin: str) -> bool:
    path = RAW / name
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == pin


needs_cldr = pytest.mark.skipif(
    not (_pinned("cldr-el-t-k0-windows.xml", EL_PIN)
         and _pinned("cldr-ru-t-k0-windows.xml", RU_PIN)),
    reason="tables/raw/cldr-*-t-k0-windows.xml absent or not the pinned files")


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_el_greek_test", SCRIPT)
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
    text = SPEC.read_text(encoding="utf-8")
    return text.split("### 7.1 Layout", 1)[1].split("### 7.3", 1)[0]


def _ru_rows(builder: ModuleType) -> list[tuple[str, str]]:
    return builder.read_letter_table((TABLES / "ru_jcuken.tsv").read_text(encoding="utf-8"),
                                     "ru_jcuken.tsv")


def _type(word: str, rows: tuple[tuple[str, str], ...]) -> str:
    keys = dict(rows)
    return "".join(keys[ch] for ch in word)


# ------------------------------------------------ the constants are docs/10's

def test_the_rows_are_docs_10_s7_1s(builder: ModuleType) -> None:
    """§7.1's code block, `letter keys` pairs in its listing order."""
    block = _spec_section().split("```\n", 1)[1].split("\n```", 1)[0]
    tokens = block.split()
    pairs = list(zip(tokens[::2], tokens[1::2], strict=True))
    assert pairs == list(builder.EL_GREEK)
    assert len(pairs) == 36
    assert pairs[:3] == [("α", "a"), ("β", "b"), ("γ", "g")]
    assert pairs[17:19] == [("σ", "s"), ("ς", "w")]  # the spec lists σ before ς
    assert pairs[-2:] == [("ΐ", "Wi"), ("ΰ", "Wy")]


def test_the_letters_and_the_alphabet_are_docs_10s(builder: ModuleType) -> None:
    """§3.2's 36 letters (α-ω is U+03B1-U+03C9, which includes ς) and §3.1's
    alphabet `a`-`p` `r`-`z` `;` `:` `W` (no `q`)."""
    assert list(builder.EL_LETTERS) == LETTERS and len(LETTERS) == 36 and "ς" in LETTERS
    assert sorted(letter for letter, _k in builder.EL_GREEK) == sorted(LETTERS)
    assert builder.EL_GREEK_ALPHABET == frozenset("abcdefghijklmnoprstuvwxyz;:W")
    assert len(builder.EL_GREEK_ALPHABET) == 28
    row = next(line for line in SPEC.read_text(encoding="utf-8").splitlines()
               if line.startswith("| … | el | `el_greek` |"))
    assert "| `a`–`p` `r`–`z` `;` `:` `W` |" in row
    assert builder.EL_DEAD_KEYS == {"\u0301": ";", "\u0308": ":", "\u0308\u0301": "W"}


def test_the_builder_asserts_docs_10_numbers(builder: ModuleType) -> None:
    facts = builder.EL_GREEK_FACTS
    assert facts["rows"] == facts["distinct keys"] == 36
    assert facts["one-key rows"] == 25
    size, sha = facts["el_greek.keys_by_letter"]
    spec = " ".join(SPEC.read_text(encoding="utf-8").split())
    assert re.search(rf"\| `el_greek.keys_by_letter` \| {size:,} \| `{sha}` \|", spec)


def test_every_assertion_holds(builder: ModuleType) -> None:
    facts = builder.el_greek_facts(builder.EL_GREEK)
    assert facts == builder.EL_GREEK_FACTS
    builder.check_el_greek_facts(facts)


GOLDENS = [
    ("καλημέρα", "kalhm;era"), ("ευχαριστώ", "eyxarist;v"), ("θάλασσα", "u;alassa"),
    ("ωραίος", "vra;iow"), ("καΐκι", "kaWiki"), ("ψυχή", "cyx;h"), ("σκύλος", "sk;ylow"),
    ("προϊόν", "pro:i;on"), ("οδος", "odow"),
]


def test_the_goldens_are_docs_10s() -> None:
    goldens = " ".join(_spec_section().split("**Goldens:**", 1)[1].split())
    for word, keys in GOLDENS[:-1]:
        assert f"{word} `{keys}`" in goldens, word
    assert "ΟΔΟΣ → οδος (ς U+03C2) `odow`" in goldens


@pytest.mark.parametrize("word, keys", GOLDENS)
def test_the_goldens_type_and_parse_back(builder: ModuleType, word: str, keys: str) -> None:
    assert _type(word, builder.EL_GREEK) == keys
    assert builder.el_greek_parse(keys, builder.EL_GREEK) == word


def test_every_letter_types_and_parses_alone_and_in_pairs(builder: ModuleType) -> None:
    """The 36-letter map exhaustively: every letter, and every ordered pair of
    letters (1,296), types to a distinct key string that parses back."""
    rows = builder.EL_GREEK
    typed = {a + b: _type(a + b, rows) for a in LETTERS for b in LETTERS}
    typed.update({a: _type(a, rows) for a in LETTERS})
    assert len(set(typed.values())) == len(typed) == 36 + 36 * 36
    for text, keys in typed.items():
        assert builder.el_greek_parse(keys, rows) == text, text


@pytest.mark.parametrize("typed", ["", ";", ":", "W", ";b", ";;a", ":a", "Wa", "a;", "q", "Q",
                                    "A", "ka;", " "])
def test_the_parse_refuses_malformed_units(builder: ModuleType, typed: str) -> None:
    """§7.1: a dead key must be followed by a vowel key it combines with;
    `q` (the Greek question mark) and keys off the table are no letter."""
    assert builder.el_greek_parse(typed, builder.EL_GREEK) is None


@pytest.mark.parametrize(
    "change, message",
    [
        ({"β": "a"}, "distinct keys is 35"),
        ({"β": "q"}, "keys outside the alphabet is ['q']"),
        ({"β": "q"}, "alphabet keys no row uses is ['b']"),
        ({"ά": ";e", "έ": ";a"}, "accented rows that are not a dead key + their vowel's key "
                                 "is ['ά', 'έ']"),
        ({"ΐ": ":i"}, "distinct keys is 35"),
        ({"α": ";"}, "key strings that are a prefix of another is [';']"),
    ],
)
def test_a_wrong_table_fails_its_assertions(
    builder: ModuleType, change: dict[str, str], message: str
) -> None:
    rows = tuple((letter, change.get(letter, keys)) for letter, keys in builder.EL_GREEK)
    with pytest.raises(builder.BuildError, match=re.escape(message)):
        builder.check_el_greek_facts(builder.el_greek_facts(rows))


def test_a_missing_or_extra_letter_fails(builder: ModuleType) -> None:
    rows = tuple((k, v) for k, v in builder.EL_GREEK if k != "ς") + (("Σ", "S"),)
    facts = builder.el_greek_facts(rows)
    assert facts["letters outside docs/10 §3.2's 36"] == ["Σ"]
    assert facts["docs/10 §3.2 letters without a row"] == ["ς"]
    with pytest.raises(builder.BuildError, match="el_greek assertions failed"):
        builder.check_el_greek_facts(facts)


# ------------------------------------------------ §7.2: derive_layout rules

def _ldml(base: str = "", shift: str = "", other: str = "", transforms: str = "") -> bytes:
    """A small LDML keyboard in CLDR release-43's shape."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE keyboard SYSTEM "../dtd/ldmlKeyboard.dtd">\n'
        '<keyboard locale="xx-t-k0-windows">\n'
        f"<keyMap>{base}</keyMap>\n"
        f'<keyMap modifiers="shift">{shift}</keyMap>\n'
        f"{other}\n"
        f'<transforms type="simple">{transforms}</transforms>\n'
        "</keyboard>\n"
    ).encode("utf-8")


def _map(iso: str, to: str) -> str:
    return f'<map iso="{iso}" to="{to}"/>'


def test_the_47_us_positions(builder: ModuleType) -> None:
    """§7.2: E00-E12, D01-D12, C01-C12 (C12 the ANSI backslash key), B01-B10."""
    positions = builder.US_KEY_POSITIONS
    assert len(positions) == 47
    assert "".join(positions[f"E{i:02d}"][0] for i in range(13)) == "`1234567890-="
    assert "".join(positions[f"E{i:02d}"][1] for i in range(13)) == "~!@#$%^&*()_+"
    assert "".join(positions[f"D{i:02d}"][0] for i in range(1, 13)) == "qwertyuiop[]"
    assert "".join(positions[f"D{i:02d}"][1] for i in range(1, 13)) == "QWERTYUIOP{}"
    assert "".join(positions[f"C{i:02d}"][0] for i in range(1, 13)) == "asdfghjkl;'\\"
    assert "".join(positions[f"C{i:02d}"][1] for i in range(1, 13)) == 'ASDFGHJKL:"|'
    assert "".join(positions[f"B{i:02d}"][0] for i in range(1, 11)) == "zxcvbnm,./"
    assert "".join(positions[f"B{i:02d}"][1] for i in range(1, 11)) == "ZXCVBNM<>?"
    assert "B00" not in positions and "A03" not in positions


def test_base_and_shift_keycaps(builder: ModuleType) -> None:
    xml = _ldml(base=_map("D01", "α") + _map("C10", "β") + _map("E00", "γ"),
                shift=_map("D01", "δ") + _map("C10", "ε") + _map("E12", "ζ"))
    assert builder.derive_layout(xml, list("αβγδεζ")) == {
        "α": "q", "β": ";", "γ": "`", "δ": "Q", "ε": ":", "ζ": "+"}


def test_b00_a03_and_other_positions_give_no_keycap(builder: ModuleType) -> None:
    xml = _ldml(base=_map("B00", "α") + _map("A03", "β") + _map("C13", "γ") + _map("B01", "δ"))
    assert builder.derive_layout(xml, ["δ"]) == {"δ": "z"}
    for letter in "αβγ":
        with pytest.raises(builder.BuildError, match=f"no keycap and no transform types {letter}"):
            builder.derive_layout(xml, [letter])


def test_only_the_base_and_shift_maps_are_read(builder: ModuleType) -> None:
    """(1): the caps, caps+shift, altR and ctrl maps give nothing."""
    other = ('<keyMap modifiers="caps">' + _map("D02", "α") + "</keyMap>"
             '<keyMap modifiers="caps+shift">' + _map("D03", "β") + "</keyMap>"
             '<keyMap modifiers="altR+caps? ctrl+alt+caps?">' + _map("D04", "γ") + "</keyMap>")
    xml = _ldml(base=_map("D01", "δ"), other=other)
    assert builder.derive_layout(xml, ["δ"]) == {"δ": "q"}
    with pytest.raises(builder.BuildError, match="no keycap and no transform types α β γ"):
        builder.derive_layout(xml, list("αβγ"))


def test_entities_and_u_escapes_are_unescaped(builder: ModuleType) -> None:
    xml = _ldml(base=_map("C11", "&apos;") + _map("B08", "&lt;") + _map("B09", "\\u{3b1}")
                + _map("C12", "\\"),
                shift=_map("C11", "\\u{22}") + _map("E07", "&amp;") + _map("B10", "\\u{1F600}"))
    assert builder.derive_layout(xml, ["'", "<", "α", "\\", '"', "&", "\U0001F600"]) == {
        "'": "'", "<": ",", "α": ".", "\\": "\\", '"': '"', "&": "&", "\U0001F600": "?"}


@pytest.mark.parametrize("value", ["\\u{}", "\\u{3b1", "\\u{xyz}", "\\u{1234567}", "\\u{110000}"])
def test_a_malformed_escape_fails(builder: ModuleType, value: str) -> None:
    with pytest.raises(builder.BuildError, match="escape|beyond U\\+10FFFF"):
        builder.derive_layout(_ldml(base=_map("D01", value)), [])


def test_the_base_keycap_wins_and_the_first_occurrence_within_a_map(builder: ModuleType) -> None:
    """(2): a character both maps produce takes the base map's keycap; within
    a map the first occurrence wins (the ru file's `\\` is C12 and B00)."""
    xml = _ldml(base=_map("D05", "α") + _map("D06", "α") + _map("B00", "β") + _map("C12", "β"),
                shift=_map("D01", "α") + _map("D02", "γ") + _map("D03", "γ") + _map("D04", "β"))
    assert builder.derive_layout(xml, list("αβγ")) == {"α": "t", "β": "\\", "γ": "W"}


def test_transforms_concatenate_keycaps(builder: ModuleType) -> None:
    """(3), (4): a transform's keys are its characters' keycaps; a direct
    keycap wins over a transform; the first transform to a character wins; a
    transform with a character without a keycap (the el file's `΄ `, whose
    space is A03) is ignored."""
    xml = _ldml(
        base=_map("C10", "΄") + _map("C01", "α") + _map("A03", " ") + _map("D08", "ι"),
        shift=_map("C10", "¨") + _map("D02", "΅"),
        transforms=('<transform from="΄ " to="΄"/>'
                    '<transform from="΄α" to="ά"/>'
                    '<transform from="¨ι" to="ϊ"/>'
                    '<transform from="΅ι" to="ΐ"/>'
                    '<transform from="α΄" to="ά"/>'
                    '<transform from="΄ι" to="α"/>'
                    '<transform from=" ι" to="ί"/>'))
    assert builder.derive_layout(xml, list("άϊΐα΄")) == {
        "ά": ";a", "ϊ": ":i", "ΐ": "Wi", "α": "a", "΄": ";"}
    with pytest.raises(builder.BuildError, match="no keycap and no transform types ί"):
        builder.derive_layout(xml, ["ί"])


@pytest.mark.parametrize(
    "xml, message",
    [
        (b"<keyboard><keyMap>", "not well-formed XML"),
        (_ldml(base='<map to="α"/>'), "a map iso without its value"),
        (_ldml(base='<map iso="D01"/>'), "a map to without its value"),
        (_ldml(transforms='<transform to="ά"/>'), "a transform from without its value"),
        (_ldml(transforms='<transform from="" to="ά"/>'), "a transform from the empty string"),
    ],
)
def test_malformed_ldml_fails_closed(builder: ModuleType, xml: bytes, message: str) -> None:
    with pytest.raises(builder.BuildError, match=re.escape(message)):
        builder.derive_layout(xml, [], "test.xml")


# ------------------------------------------------ §7.2: the CLDR check

def test_the_cldr_files_are_not_raw_inputs(builder: ModuleType) -> None:
    """§9.1: cross-check sources, never table inputs."""
    pins = {"cldr-el-t-k0-windows.xml": EL_PIN, "cldr-ru-t-k0-windows.xml": RU_PIN,
            "cldr-unicode-license.txt": LICENSE_PIN}
    for name, pin in pins.items():
        assert builder.CROSS_CHECK_PINS[name] == pin
        assert name not in builder.RAW_PINS
    assert builder.TARGETS["el_greek"].raws == ()
    assert builder.CLDR_COMMIT == CLDR_COMMIT


def test_the_check_is_skipped_with_a_note_when_absent_or_off_pin(
    builder: ModuleType, tmp_path: Path
) -> None:
    ru = _ru_rows(builder)
    note = builder.cldr_check(tmp_path, builder.EL_GREEK, ru)
    assert note.startswith("[note] el_greek: the CLDR check skipped: cldr-el-t-k0-windows.xml "
                           "is missing (see scripts/fetch_raw.py cldr-el-windows)")
    assert "the authored tables (docs/10 §7.1, docs/07 §7) stand" in note
    (tmp_path / "cldr-el-t-k0-windows.xml").write_bytes(_ldml())
    note = builder.cldr_check(tmp_path, builder.EL_GREEK, ru)
    assert "cldr-el-t-k0-windows.xml has sha256" in note and "not the pin 25399fc0cbff…" in note


def _greek_ldml(builder: ModuleType, rows: tuple[tuple[str, str], ...]) -> bytes:
    """An el file in the pinned file's shape that types `rows`: one-key rows
    as base-map keys, the dead keys ΄ (C10), ¨ (Shift C10), ΅ (Shift D02)
    and their transforms, and the space transforms that are ignored."""
    iso = {base: pos for pos, (base, _shifted) in builder.US_KEY_POSITIONS.items()}
    base = "".join(_map(iso[keys], letter) for letter, keys in rows if len(keys) == 1)
    base += _map("C10", "΄") + _map("A03", " ") + _map("D01", ";")
    shift = _map("C10", "¨") + _map("D02", "΅") + _map("D01", ":")
    marks = {";": "΄", ":": "¨", "W": "΅"}
    by_keys = {keys: letter for letter, keys in rows}
    transforms = '<transform from="΄ " to="΄"/>'
    transforms += "".join(f'<transform from="{marks[keys[0]]}{by_keys[keys[1]]}" to="{letter}"/>'
                          for letter, keys in rows if len(keys) == 2)
    return _ldml(base=base, shift=shift, transforms=transforms)


def _russian_ldml(builder: ModuleType, rows: list[tuple[str, str]]) -> bytes:
    iso = {base: pos for pos, (base, _shifted) in builder.US_KEY_POSITIONS.items()}
    base = "".join(_map(iso[key], letter) for letter, key in rows) + _map("B00", "\\")
    return _ldml(base=base, shift=_map("E00", "Ё"))


def _repin(builder: ModuleType, monkeypatch: pytest.MonkeyPatch, raw: Path,
           greek: bytes, russian: bytes) -> None:
    for name, data in (("cldr-el-t-k0-windows.xml", greek), ("cldr-ru-t-k0-windows.xml", russian)):
        (raw / name).write_bytes(data)
        monkeypatch.setitem(builder.CROSS_CHECK_PINS, name, hashlib.sha256(data).hexdigest())


def test_the_check_compares_both_tables(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Synthetic files, re-pinned by their own sha256: equal files pass; a
    file typing a letter elsewhere, or not at all, fails naming it."""
    ru = _ru_rows(builder)
    good_el, good_ru = _greek_ldml(builder, builder.EL_GREEK), _russian_ldml(builder, ru)
    _repin(builder, monkeypatch, tmp_path, good_el, good_ru)
    assert builder.cldr_check(tmp_path, builder.EL_GREEK, ru) == (
        "[..] el_greek: CLDR release-43 @ 66d15bfc derives el_greek.tsv from "
        "el-t-k0-windows.xml (36/36) and ru_jcuken.tsv from ru-t-k0-windows.xml (33/33)")
    swapped = tuple((k, {"θ": "y", "υ": "u"}.get(k, v)) for k, v in builder.EL_GREEK)
    _repin(builder, monkeypatch, tmp_path, _greek_ldml(builder, swapped), good_ru)
    with pytest.raises(builder.BuildError, match=re.escape(
            "el_greek.tsv θ: table 'u', CLDR 'y'; el_greek.tsv υ: table 'y', CLDR 'u'")):
        builder.cldr_check(tmp_path, builder.EL_GREEK, ru)
    moved = [(k, {"ё": "q", "й": "`"}.get(k, v)) for k, v in ru]
    _repin(builder, monkeypatch, tmp_path, good_el, _russian_ldml(builder, moved))
    with pytest.raises(builder.BuildError, match=re.escape(
            "ru_jcuken.tsv й: table 'q', CLDR '`'; ru_jcuken.tsv ё: table '`', CLDR 'q'")):
        builder.cldr_check(tmp_path, builder.EL_GREEK, ru)
    without = tuple(row for row in builder.EL_GREEK if row[0] != "ΰ")
    _repin(builder, monkeypatch, tmp_path, _greek_ldml(builder, without), good_ru)
    with pytest.raises(builder.BuildError, match="no keycap and no transform types ΰ"):
        builder.cldr_check(tmp_path, builder.EL_GREEK, ru)


@needs_cldr
def test_the_pinned_cldr_files_derive_both_tables(builder: ModuleType) -> None:
    """docs/10 §7.2 on the pinned release-43 files (when present)."""
    greek = builder.derive_layout((RAW / "cldr-el-t-k0-windows.xml").read_bytes(), LETTERS)
    assert greek == dict(builder.EL_GREEK)
    russian = builder.derive_layout((RAW / "cldr-ru-t-k0-windows.xml").read_bytes(), RU_LETTERS)
    assert russian == dict(_ru_rows(builder)) and len(russian) == 33
    assert builder.cldr_check(RAW, builder.EL_GREEK, _ru_rows(builder)) == (
        "[..] el_greek: CLDR release-43 @ 66d15bfc derives el_greek.tsv from "
        "el-t-k0-windows.xml (36/36) and ru_jcuken.tsv from ru-t-k0-windows.xml (33/33)")


@needs_cldr
def test_what_the_pinned_el_file_types_besides_letters(builder: ModuleType) -> None:
    """The keycaps §7.1 names: `;` (base Q) is the Greek question mark, ΄ is
    `;`, ¨ `:` (Shift-;) and ΅ `W` (Shift-W); the space transforms are the
    three ignored ones (their space is A03)."""
    xml = (RAW / "cldr-el-t-k0-windows.xml").read_bytes()
    assert builder.derive_layout(xml, [";", "΄", "¨", "΅", ":"]) == {
        ";": "q", "΄": ";", "¨": ":", "΅": "W", ":": "Q"}
    text = xml.decode("utf-8")
    assert re.findall(r'<transform from="(. )"', text) == ["΄ ", "¨ ", "΅ "]


# ------------------------------------------------------ the committed table

def test_the_committed_table_is_the_builders_text(builder: ModuleType) -> None:
    data = (TABLES / "el_greek.tsv").read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    text = data.decode("utf-8")
    assert text == builder.el_greek_text(builder.EL_GREEK)
    lines = text.split("\n")
    assert lines[0] == HEADER
    assert [tuple(line.split("\t")) for line in lines[1:-1]] == list(builder.EL_GREEK)
    listed = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")
    assert hashlib.sha256(data).hexdigest() == listed["el_greek.tsv"]


def test_the_loader_reads_the_committed_table(builder: ModuleType) -> None:
    greek = tables.el_greek()
    assert list(greek.keys_by_letter.items()) == list(builder.EL_GREEK)
    attr = greek.keys_by_letter
    assert (gf.size_of(attr), gf.sha256_hex(attr)) == builder.EL_GREEK_FACTS[
        "el_greek.keys_by_letter"]
    assert tables.el_greek_at(tables.table_path("el_greek.tsv")) == greek


# ------------------------------------------------------------ the target

def test_el_greek_target_and_the_el_group(builder: ModuleType) -> None:
    """docs/10 §9.3: output el_greek.tsv, no raw input (cross-checks when
    present); its committed input is ru_jcuken.tsv (the §7.2 check re-derives
    it); no tool, no source block; right after ja_kana, then el_en_freedict;
    the group `el` builds both."""
    target = builder.TARGETS["el_greek"]
    assert target.outputs == ("el_greek.tsv",)
    assert (target.raws, target.inputs, target.tools, target.source_block) == (
        (), ("ru_jcuken.tsv",), (), None)
    assert target.notes == {"el_greek.tsv": (NOTE,)}
    assert builder.EL_GREEK_NOTE == NOTE
    names = list(builder.TARGETS)
    assert names.index("el_greek") == names.index("ja_kana") + 1
    assert names.index("el_en_freedict") == names.index("el_greek") + 1
    assert builder.TARGET_GROUPS["el"] == ("el_greek", "el_en_freedict")


def test_el_greek_is_refused_once_listed(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "el_greek"]) == builder.EXIT_REFUSED
    assert ("refusing to write el_greek.tsv: it is listed in VERSIONS.md"
            in capsys.readouterr().err)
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


@pytest.mark.parametrize("with_cldr", [False, True], ids=["no-raw", "cldr"])
def test_building_writes_the_committed_table_and_its_entry(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str], with_cldr: bool,
) -> None:
    if with_cldr and not (_pinned("cldr-el-t-k0-windows.xml", EL_PIN)
                          and _pinned("cldr-ru-t-k0-windows.xml", RU_PIN)):
        pytest.skip("tables/raw/cldr-*-t-k0-windows.xml absent or not the pinned files")
    root = _before_el_root(tmp_path)
    raw = RAW if with_cldr else tmp_path / "no-raw"
    before = (root / "VERSIONS.md").read_text(encoding="utf-8")
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(raw), "el_greek"]) == 0
    out = capsys.readouterr().out
    assert ("[..] el_greek: 36 letters in docs/10 §7.1's order, 25 on one key and the accented "
            "ones on a dead key + their vowel's key; injective and prefix-free, every letter "
            "parses back; the fingerprint holds") in out
    if with_cldr:
        assert "[..] el_greek: CLDR release-43 @ 66d15bfc derives el_greek.tsv" in out
    else:
        assert ("[note] el_greek: the CLDR check skipped: cldr-el-t-k0-windows.xml is missing"
                in out)
    assert (root / "el_greek.tsv").read_bytes() == (TABLES / "el_greek.tsv").read_bytes()
    built = (root / "VERSIONS.md").read_text(encoding="utf-8")
    sha = hashlib.sha256((TABLES / "el_greek.tsv").read_bytes()).hexdigest()
    assert built == before + f"- el_greek.tsv: {sha}\n  {NOTE}\n"


def test_the_target_needs_the_committed_ru_jcuken(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _before_el_root(tmp_path)
    with (root / "ru_jcuken.tsv").open("a", encoding="utf-8") as f:
        f.write("ъ\t]\n")
    before = _snapshot(root)
    assert builder.main(["--tables-dir", str(root), "el_greek"]) == builder.EXIT_FAIL
    assert ("cannot build el_greek: committed table ru_jcuken.tsv does not match"
            in capsys.readouterr().err)
    assert _snapshot(root) == before


def test_the_builder_writes_nothing_when_an_assertion_fails(
    builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _before_el_root(tmp_path)
    before = _snapshot(root)
    swapped = tuple((k, {"θ": "y", "υ": "u"}.get(k, v)) for k, v in builder.EL_GREEK)
    monkeypatch.setattr(builder, "EL_GREEK", swapped)
    assert builder.main(["--tables-dir", str(root), "--raw-dir", str(tmp_path / "no-raw"),
                         "el_greek"]) == builder.EXIT_FAIL
    err = capsys.readouterr().err
    assert err.startswith("build failed: el_greek assertions failed: ")
    assert "el_greek.keys_by_letter is (36, " in err
    assert _snapshot(root) == before


# ------------------------------------------------ VERSIONS.md and LICENSES.md

def test_versions_md_lists_el_greek_right_after_ja_kana() -> None:
    current = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    listed = list(parse_manifest(current.encode("utf-8"), "VERSIONS.md"))
    assert listed.index("el_greek.tsv") == listed.index("ja_kana.tsv") + 1
    sha = hashlib.sha256((TABLES / "el_greek.tsv").read_bytes()).hexdigest()
    assert f"- el_greek.tsv: {sha}\n  {NOTE}\n" in current
    assert "docs/10-v3-spec.md §7.1" in NOTE and EL_PIN in NOTE and RU_PIN in NOTE
    assert "## Source: CLDR" not in current  # a cross-check source is not a table input


def test_the_license_row_says_authored_mit_and_names_the_cross_check() -> None:
    text = (TABLES / "LICENSES.md").read_text(encoding="utf-8")
    rows = [line for line in text.split("\n") if line.startswith("| `")]
    (row,) = [r for r in rows if "`el_greek.tsv`" in r]
    derived, license_ = row.split(" | ")[1:3]
    assert derived.startswith("authored here, pinned by docs/10")
    assert license_.startswith("MIT")
    section = text.split("## Cross-check sources (not table inputs)\n", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert "CLDR release-43" in flat and CLDR_COMMIT in flat
    for pin in (EL_PIN, RU_PIN, LICENSE_PIN):
        assert pin in flat
    assert ("Unicode, Inc. License Agreement – Data Files and Software" in flat
            and "not Unicode License V3" in flat)
    assert "not committed or published" in flat


@pytest.mark.skipif(not _pinned("cldr-unicode-license.txt", LICENSE_PIN),
                    reason="tables/raw/cldr-unicode-license.txt absent or not the pin")
def test_the_pinned_cldr_license_is_the_pre_v3_text() -> None:
    """§9.1: release-43's license is the Unicode, Inc. License Agreement –
    Data Files and Software, © 1991-2023 (not the V3 text Unihan carries)."""
    text = (RAW / "cldr-unicode-license.txt").read_text(encoding="utf-8-sig")
    assert text.startswith("UNICODE, INC. LICENSE AGREEMENT - DATA FILES AND SOFTWARE\n")
    assert "Copyright © 1991-2023 Unicode, Inc. All rights reserved." in text
    assert "UNICODE LICENSE V3" not in text


# --------------------------------------------------- the byte-flip ritual

def test_flipping_a_byte_of_el_greek_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """docs/10 §10: in a fresh root, one flipped byte of the new table makes
    decoding a key of the edition listing it fail, naming the table (every
    listed table is verified, not only the ones a key reads).  A key of an
    older edition, which does not list it, still decodes."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    minted = encode("привет", source_language="ru")
    assert minted.key["tables_sha256"] == hashlib.sha256(
        (root / "VERSIONS.md").read_bytes()).hexdigest()
    assert decode(minted.ciphertext, minted.key) == "привет"
    table = root / "el_greek.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = table.stat()
    table.write_bytes(bytes(data))
    os.utime(table, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    with pytest.raises(TableMismatchError, match=re.escape("el_greek.tsv")):
        decode(minted.ciphertext, minted.key)
    challenge = ROOT / "puzzles" / "challenge-06"
    key = json.loads((challenge / "key.json").read_text(encoding="utf-8"))
    assert decode((challenge / "ciphertext.txt").read_text(encoding="utf-8"), key) == (
        (challenge / "plaintext.txt").read_text(encoding="utf-8"))
