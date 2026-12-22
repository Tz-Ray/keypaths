"""The JIS kana layout (docs/10 §5, §3.1, §8.4; M16): keypath.layouts.ja_kana
and its keystroke edge.

- The 77 rows are §5's map, read from tables/ja_kana.tsv: 52 one-key rows
  (the shift layer `V Z + ) & * (` included) and 25 two-key rows, a base
  key + `[` (voiced) or `]` (semi-voiced).
- forward(reading) is defined iff ja_romaji's kana_to_romaji(reading) is;
  backward parses a two-key entry before a one-key entry and fails on any
  other key sequence, or on a kana reading that cannot be typed.
- All 130,697 ja_skk.tsv readings type to distinct key strings and parse
  back, through the layout and through the edge.
- The keyboard picture and the §8.4 legends are the table (`\\` = む, the
  shift layer included); `[` and `]` are their own legends, and the picture
  shows the marks ゛ ゜ they add.
"""
from __future__ import annotations

import re
import shutil
import unicodedata
from pathlib import Path

import pytest

from keypath import registry
from keypath.edges.ja_kana_keystroke import JaKanaKeystrokeEdge
from keypath.errors import LayoutError, TableMismatchError
from keypath.layouts import ja_kana, ja_romaji
from keypath.lookup import describe_layouts
from keypath.tables import ja_kana as kana_table
from keypath.tables import skk

ROOT = Path(__file__).resolve().parent.parent
SHIFTED = {"V": "ゐ", "Z": "っ", "+": "ゑ", ")": "を", "&": "ゃ", "*": "ゅ", "(": "ょ"}


def test_the_table_is_77_rows_in_code_point_order() -> None:
    rows = dict(kana_table().keys_by_kana)
    assert len(rows) == 77 and list(rows) == sorted(rows)
    one = {k: v for k, v in rows.items() if len(v) == 1}
    two = {k: v for k, v in rows.items() if len(v) == 2}
    assert (len(one), len(two)) == (52, 25)
    assert len(set(rows.values())) == 77
    assert {v: k for k, v in one.items() if not v.islower() and v in SHIFTED} == SHIFTED
    assert set("".join(rows.values())) == ja_kana.ALPHABET
    assert {v[1] for v in two.values()} == {"[", "]"}
    assert not {"[", "]"} & set(one.values())


@pytest.mark.parametrize(
    ("reading", "keys"),
    [("ありがとう", "3lt[s4"), ("にっぽんご", "iZ-]yb["), ("とうきょう", "s4g(4"), ("ねこ", ",b"),
     ("むずかしい", "\\r[tde"), ("がっこう", "t[Zb4"), ("きって", "gZw"), ("ぱん", "f]y"),
     ("こゑ", "b+"), ("しほさゐ", "d-xV"), ("ぢゃ", "a[&"), ("をん", ")y")],
)
def test_kana_to_keys_and_back(reading: str, keys: str) -> None:
    assert ja_kana.kana_to_keys(reading) == keys
    assert ja_kana.keys_to_kana(keys) == reading
    edge = JaKanaKeystrokeEdge()
    assert edge.name == "keystroke:ja_kana"
    assert edge.forward(reading) == (keys,) and edge.backward(keys) == (reading,)


@pytest.mark.parametrize(
    ("keys", "message"),
    [
        ("", "empty keystroke unit"),
        ("4[", "key '[' (゛) at position 1 of unit '4[' voices no kana after '4' on layout ja_kana"),
        ("[t", "key '[' (゛) at position 0 of unit '[t' voices no kana at the start"),
        ("t]", "key ']' (゜) at position 1 of unit 't]' voices no kana after 't'"),
        ("tQ", "key 'Q' is not on layout ja_kana"),
        ("Z", "unit 'Z' reads 'っ', which cannot be typed: っ must come before the kana it doubles"),
        ("Z3", "reads 'っあ', which cannot be typed: っ cannot come before あ (no consonant to double)"),
        ("Zu", "っ cannot come before な (no consonant to double)"),
        ("Zy", "っ cannot come before ん (no consonant to double)"),
        ("&", "reads 'ゃ', which cannot be typed: ゃ cannot stand here"),
        ("t&", "ゃ cannot stand here (a small ゃ ゅ ょ follows a kana it combines with)"),
        ("ZZt", "っ cannot come before っ"),
    ],
)
def test_keys_to_kana_rejects_other_sequences(keys: str, message: str) -> None:
    with pytest.raises(LayoutError, match=re.escape(message)):
        ja_kana.keys_to_kana(keys)


@pytest.mark.parametrize("reading", ["ゔ", "っ", "ゃ", "きっ", "っあ", "あA", ""])
def test_kana_to_keys_is_defined_iff_romaji_is(reading: str) -> None:
    """§5: forward(reading) is defined iff ja_romaji's kana_to_romaji is."""
    with pytest.raises(LayoutError):
        ja_romaji.kana_to_romaji(reading)
    with pytest.raises(LayoutError):
        ja_kana.kana_to_keys(reading)


def test_every_letter_run_is_a_kana_reading() -> None:
    """All 26 lowercase letters are one-key kana with a romaji row, so any
    a-z run parses on ja_kana (docs/08: romaji and kana puns)."""
    one = {v: k for k, v in kana_table().keys_by_kana.items() if len(v) == 1}
    assert set("abcdefghijklmnopqrstuvwxyz") <= set(one)
    assert ja_kana.keys_to_kana("lheu") == "りくいな"
    assert ja_kana.keys_to_kana("kami") == "のちもに"


def test_every_skk_reading_types_distinctly_and_reads_back() -> None:
    """§5, §10 M16: all 130,697 readings type to distinct strings (through
    the layout, the edge and ja_romaji's rule) and parse back."""
    edge = JaKanaKeystrokeEdge()
    typed: dict[str, str] = {}
    for reading in skk().candidates_by_reading:
        keys = ja_kana.kana_to_keys(reading)
        assert ja_kana.keys_to_kana(keys) == reading
        assert edge.backward(keys) == (reading,)
        typed[reading] = keys
    assert len(typed) == 130_697
    assert len(set(typed.values())) == 130_697
    assert set("".join(typed.values())) == ja_kana.ALPHABET
    assert sum("む" in r for r in typed) == 2_615
    assert sum("\\" in k for k in typed.values()) == 2_615


def test_a_table_with_a_key_on_two_rows_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = (ROOT / "tables" / "ja_kana.tsv").read_text(encoding="utf-8")
    for name, changed, message in (
        ("twice", text.replace("む\t\\\n", "む\te\n"),
         r"ja_kana\.tsv: the keys 'e' are on more than one row"),
        ("voicing", text.replace("が\tt[\n", "が\t3[\n"), r"が = '3\[' is not its base kana's key"),
        ("mark", text.replace("む\t\\\n", "む\t[\n"), r"a voicing key is also a kana key"),
    ):
        root = tmp_path / name
        root.mkdir()
        (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
        shutil.copyfile(ROOT / "tables" / "ja_romaji.tsv", root / "ja_romaji.tsv")
        (root / "ja_kana.tsv").write_text(changed, encoding="utf-8")
        monkeypatch.setenv("KEYPATH_TABLES", str(root))
        with pytest.raises(TableMismatchError, match=message):
            ja_kana.keys_to_kana("e")


def test_a_malformed_row_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    (root / "ja_kana.tsv").write_text("# kana\tkeys\nあ\n", encoding="utf-8")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"is not a `kana<TAB>keys` row"):
        kana_table()


def test_a_missing_table_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "t"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "ja_kana.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"table ja_kana\.tsv cannot be read"):
        ja_kana.kana_to_keys("ねこ")
    [entry] = describe_layouts("ja_kana")
    assert entry["map"][0].startswith("(keyboard map unavailable: table ja_kana.tsv")


# ============================================================ the picture

def test_the_keyboard_map_is_a_grid_of_the_table() -> None:
    [entry] = describe_layouts("ja_kana")
    assert entry["surfaces"] == ["(ja, ja_kana)"]
    assert entry["alphabet"] == "a-z V Z 0-9 & ' ( ) * + , - . / ; = [ \\ ] `"
    lines = entry["map"]
    assert lines[0] == "keyboard (ja_kana.tsv), each key drawn as `key kana`:"
    grid = lines[1:5]
    text = "\n".join(grid)
    for kana, keys in kana_table().keys_by_kana.items():
        if len(keys) == 1 and keys not in SHIFTED:
            assert len(re.findall(rf"(?<!\S){re.escape(keys)} {kana}(?!\S)", text)) == 1, kana
    assert "[ ゛" in grid[1] and "] ゜" in grid[1] and "\\ む" in grid[1]
    assert lines[5] == ("shift layer: & ゃ (Shift 7) · * ゅ (Shift 8) · ( ょ (Shift 9) · ) を "
                        "(Shift 0) · + ゑ (Shift =) · Z っ (Shift z) · V ゐ (Shift v)")
    assert lines[6].startswith("voiced kana: base key + [ (゛): が t[ ぎ g[ ぐ h[ … (20 kana) · "
                               "base key + ] (゜): ぱ f] ぴ v] ぷ 2] … (5 kana)")


def test_the_legends_are_the_table() -> None:
    """docs/10 §8.4: the kana of each one-key row, shift layer included.
    §8.4's kana override names only the one-key rows, so `[` and `]` (on no
    one-key row) keep the default: each is its own legend (M16 review)."""
    legends = dict(registry.layout_info("ja_kana").legends)  # type: ignore[union-attr]
    rows = kana_table().keys_by_kana
    assert {k: v for k, v in legends.items() if k not in "[]"} == {
        keys: kana for kana, keys in rows.items() if len(keys) == 1}
    assert legends["\\"] == "む" and legends["Z"] == "っ" and legends["V"] == "ゐ"
    assert legends["["] == "[" and legends["]"] == "]"
    assert not any(len(keys) == 1 for keys in rows.values() if keys in "[]")
    assert set(legends) == ja_kana.ALPHABET


def test_the_picture_shows_the_voicing_marks() -> None:
    """The keyboard picture (INFO) draws each key's legend, except that `[`
    and `]` show the marks ゛ and ゜ they add, read from the two-key rows."""
    labels = ja_kana.picture_labels()
    legends = ja_kana.legends()
    assert {k: v for k, v in labels.items() if k not in "[]"} == {
        k: v for k, v in legends.items() if k not in "[]"}
    assert (labels["["], labels["]"]) == ("゛", "゜")
    rows = kana_table().keys_by_kana
    assert {unicodedata.normalize("NFD", kana)[1:] for kana, keys in rows.items()
            if len(keys) == 2 and keys[1] == "["} == {"\u3099"}
    assert {unicodedata.normalize("NFD", kana)[1:] for kana, keys in rows.items()
            if len(keys) == 2 and keys[1] == "]"} == {"\u309a"}
