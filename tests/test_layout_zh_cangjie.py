"""Cangjie and Quick layouts (docs/10 §4.1-§4.2): keypath.layouts.zh_cangjie,
keypath.layouts.zh_quick and their shape and keystroke edges
(keypath.edges.zh_shape).

- A Cangjie unit is one character's code, 1-5 letters a-y, typed as
  written; a Quick unit is its Quick code, 1-2 letters (the Cangjie code if
  it has at most 2 letters, else its first and last letters).
- A chunk is well-formed iff it is a code of the table (zh_cangjie.tsv;
  Quick has no table, its codes derive from it).
- The keyboard picture (INFO) is the radical legend of §4.1 exactly, drawn
  on the US grid: each legend except X is a character whose code is that
  single letter, X 難 is the difficult-character key, Z is unused.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from keypath.edges.base import Edge
from keypath.edges.zh_shape import ZhShapeEdge, ZhShapeKeystrokeEdge
from keypath.errors import LayoutError
from keypath.layouts import zh_cangjie, zh_quick
from keypath.tables import quick_code
from keypath.tables import zh_cangjie as cangjie_table
from keypath.tables import zh_quick as quick_table

ROOT = Path(__file__).resolve().parent.parent
LETTERS = "abcdefghijklmnopqrstuvwxy"

# docs/10 §4.1, verbatim
LEGEND = ("A日 B月 C金 D木 E水 F火 G土 H竹 I戈 J十 K大 L中 M一 N弓 O人 P心 Q手 R口 "
          "S尸 T廿 U山 V女 W田 X難 Y卜")


def _edges(layout: str) -> tuple[ZhShapeEdge, ZhShapeKeystrokeEdge]:
    if layout == "zh_cangjie":
        shape = ZhShapeEdge(layout, cangjie_table)
        return shape, ZhShapeKeystrokeEdge(layout, shape, zh_cangjie.code_for_keys)
    shape = ZhShapeEdge(layout, quick_table)
    return shape, ZhShapeKeystrokeEdge(layout, shape, zh_quick.code_for_keys)


# ============================================================ the legend

def test_the_radical_legend_is_the_spec_line() -> None:
    assert zh_cangjie.LEGEND == LEGEND
    assert list(zh_cangjie.RADICALS) == list(LETTERS)
    assert " ".join(f"{k.upper()}{v}" for k, v in zh_cangjie.RADICALS.items()) == LEGEND
    assert zh_cangjie.RADICALS["x"] == "難"
    assert "z" not in zh_cangjie.RADICALS


def test_each_legend_but_x_is_a_character_whose_code_is_that_letter() -> None:
    """§4.1: checked for all 24; no character's code is `x`; the 1-letter
    codes are exactly a-y minus x."""
    by_code = cangjie_table().candidates_by_code
    for letter, radical in zh_cangjie.RADICALS.items():
        if letter == "x":
            continue
        assert radical in by_code[letter], (letter, radical)
        assert cangjie_table().code_by_char[radical] == letter
    assert "x" not in by_code
    assert sorted(code for code in by_code if len(code) == 1) == sorted(set(LETTERS) - {"x"})


def test_radicals_render_a_code() -> None:
    assert zh_cangjie.radicals("ab") == "日月"
    assert zh_cangjie.radicals("tgno") == "廿土弓人"
    assert zh_cangjie.radicals("x") == "難"
    assert zh_quick.radicals is zh_cangjie.radicals


# ======================================================== shape of a unit

@pytest.mark.parametrize("keys", ["a", "ab", "onf", "wirm", "ykhaf", "x", "xxxxx"])
def test_cangjie_shape_accepts_1_to_5_letters_a_to_y(keys: str) -> None:
    assert zh_cangjie.code_for_keys(keys) == keys
    assert zh_cangjie.keys_for_code(keys) == keys


@pytest.mark.parametrize("keys", ["", "z", "az", "abcdef", "A", "ab1", "a b", "日", "a-b"])
def test_cangjie_shape_rejects(keys: str) -> None:
    with pytest.raises(LayoutError):
        zh_cangjie.code_for_keys(keys)
    with pytest.raises(LayoutError):
        zh_cangjie.keys_for_code(keys)


@pytest.mark.parametrize("keys", ["a", "ab", "of", "xx"])
def test_quick_shape_accepts_1_to_2_letters_a_to_y(keys: str) -> None:
    assert zh_quick.code_for_keys(keys) == keys
    assert zh_quick.keys_for_code(keys) == keys


@pytest.mark.parametrize("keys", ["", "z", "az", "onf", "A", "a1", "日"])
def test_quick_shape_rejects(keys: str) -> None:
    with pytest.raises(LayoutError):
        zh_quick.code_for_keys(keys)


def test_quick_code_is_the_first_and_last_letters() -> None:
    assert zh_quick.quick_code is quick_code
    assert [quick_code(c) for c in ("a", "ab", "onf", "wirm", "ykhaf")] == [
        "a", "ab", "of", "wm", "yf"]


# ================================================================= edges

def test_edge_names_are_the_route_tail_steps() -> None:
    for layout in ("zh_cangjie", "zh_quick"):
        shape, keystroke = _edges(layout)
        assert isinstance(shape, Edge) and isinstance(keystroke, Edge)
        assert (shape.name, keystroke.name) == (f"shape:{layout}", f"keystroke:{layout}")


def test_shape_edge_forward_and_backward() -> None:
    shape, _ = _edges("zh_cangjie")
    assert shape.forward("明") == ("ab",)
    assert shape.backward("ab") == ("明",)
    assert shape.backward("tgno") == ("歡", "莰", "羑")
    assert shape.backward("ykhaf") == ("鵁", "鷟", "鳼", "鸆", "鴍", "鵺")
    assert shape.forward("ㄅ") == () and shape.forward("a") == ()
    assert shape.backward("zz") == () and shape.backward("x") == ()
    quick, _ = _edges("zh_quick")
    assert quick.forward("明") == ("ab",) and quick.forward("你") == ("of",)
    assert len(quick.backward("of")) == 62 and quick.backward("of")[0] == "你"
    assert len(quick.backward("hr")) == 105


@pytest.mark.parametrize("layout", ["zh_cangjie", "zh_quick"])
def test_keystroke_edge_accepts_exactly_the_codes_of_the_table(layout: str) -> None:
    """A chunk is well-formed iff it is a code of the table (§4.1)."""
    shape, keystroke = _edges(layout)
    table = cangjie_table() if layout == "zh_cangjie" else quick_table()
    for code in table.candidates_by_code:
        assert keystroke.forward(code) == (code,)
        assert keystroke.backward(code) == (code,)
    for missing in ("x", "zz" if layout == "zh_quick" else "zzzzz", "xx", "yyyyy"):
        if missing in table.candidates_by_code:
            continue
        with pytest.raises(LayoutError):
            keystroke.backward(missing)
    with pytest.raises(LayoutError, match="not a code"):
        keystroke.backward("x")
    del shape


def test_the_code_sets_are_the_measured_ones() -> None:
    assert len(cangjie_table().candidates_by_code) == 17_758
    assert len(quick_table().candidates_by_code) == 646
    assert sum(map(len, cangjie_table().candidates_by_code.values())) == 18_687
    assert sum(map(len, quick_table().candidates_by_code.values())) == 18_687
    with_x = [c for c in cangjie_table().candidates_by_code if "x" in c]
    assert len(with_x) == 698
    assert sum(len(cangjie_table().candidates_by_code[c]) for c in with_x) == 713


# ====================================================== keyboard pictures

def test_cangjie_keyboard_picture() -> None:
    info = zh_cangjie.INFO
    assert info.id == "zh_cangjie"
    assert info.title == "Cangjie codes as in Unihan kCangjie (Unicode 18.0.0)"
    lines = info.keyboard_map()
    assert LEGEND in lines
    text = "\n".join(lines)
    for fragment in ("q 手", "a 日", "x 難", "m 一", "y 卜", "17,758 codes", "18,687",
                     "no character's code is x", "z is unused", "1-5 letters a-y"):
        assert fragment in text, fragment
    grid = lines[1:4]
    assert [line.split()[0] for line in grid] == ["q", "a", "x"]  # z is off the grid
    assert all(" z " not in f" {line} " for line in grid)


def test_quick_keyboard_picture() -> None:
    info = zh_quick.INFO
    assert info.id == "zh_quick"
    assert "the first and last Cangjie letters" in info.title
    lines = info.keyboard_map()
    assert LEGEND in lines
    text = "\n".join(lines)
    for fragment in ("646 codes", "zh_cangjie.tsv", "first and last", "x 難"):
        assert fragment in text, fragment


def test_pictures_without_the_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """On an older tables root the picture is the legend plus a note."""
    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw"))
    (root / "zh_cangjie.tsv").unlink()
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    for module in (zh_cangjie, zh_quick):
        lines = module.keyboard_map()
        assert LEGEND in lines
        assert any("zh_cangjie.tsv is not under this tables root" in line for line in lines)


def test_the_edges_follow_the_tables_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """07 §1.6: the code maps are keyed by the resolved table path."""
    shape, keystroke = _edges("zh_cangjie")
    assert shape.backward("ab") == ("明",)
    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw"))
    table = root / "zh_cangjie.tsv"
    table.write_bytes(table.read_bytes().replace("明\tab\n".encode(), "明\tabab\n".encode()))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert shape.forward("明") == ("abab",)
    assert keystroke.backward("abab") == ("abab",)
    with pytest.raises(LayoutError):
        keystroke.backward("ab")
    monkeypatch.delenv("KEYPATH_TABLES")
    assert keystroke.backward("ab") == ("ab",)
