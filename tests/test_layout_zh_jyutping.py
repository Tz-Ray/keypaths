"""The Jyutping layout (docs/10 §4.4, §8.4; M16): keypath.layouts.zh_jyutping
and its edges (keypath.edges.zh_jyutping).

- A unit is one character's Jyutping reading as written (Unihan kCantonese,
  tables/zh_jyutping.tsv): 1-6 letters a-z, then one tone digit 1-6.  Every
  unit ends in a digit, so units are self-delimiting.
- A chunk is well-formed iff it is a reading of the table: the layout checks
  the shape, the keystroke edge `keystroke:zh_jyutping` that the reading
  has candidates.  The route-tail edge `homophone:zh_jyutping` maps a
  character to its one reading and a reading to its candidates in table
  order.
- The keyboard picture states the unit shape and the six tones and draws
  its counts and examples from the table; the legends (§8.4) are the keys
  themselves: Jyutping digits are their own legends.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from keypath.edges.base import Edge
from keypath.edges.zh_jyutping import ZhJyutpingEdge, ZhJyutpingKeystrokeEdge
from keypath.errors import LayoutError
from keypath.layouts import zh_jyutping
from keypath.layouts.keyboard import Legends, own_legends
from keypath.tables import zh_jyutping as jyutping_table

ROOT = Path(__file__).resolve().parent.parent
ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz123456")

HOMOPHONE = ZhJyutpingEdge()
KEYSTROKE = ZhJyutpingKeystrokeEdge()


# ======================================================== shape of a unit

def test_the_alphabet_is_a_to_z_and_1_to_6() -> None:
    """docs/10 §3.1: `a`–`z` `1`–`6`."""
    assert zh_jyutping.ALPHABET == ALPHABET
    assert zh_jyutping.TONE_DIGITS == "123456"
    assert zh_jyutping.LAYOUT_ID == "zh_jyutping"
    assert zh_jyutping.TABLE_FILE == "zh_jyutping.tsv"


@pytest.mark.parametrize("keys", ["nei5", "hou2", "hoeng1", "gwong2", "waa6", "m4", "ng5",
                                  "zzzzzz6", "a1"])
def test_the_shape_is_letters_then_one_tone_digit(keys: str) -> None:
    assert zh_jyutping.reading_for_keys(keys) == keys
    assert zh_jyutping.keys_for_reading(keys) == keys


@pytest.mark.parametrize(
    ("keys", "message"),
    [
        ("", "empty keystroke unit"),
        ("nei", "does not end in a tone digit 1-6"),
        ("nei7", "does not end in a tone digit 1-6"),
        ("nei0", "does not end in a tone digit 1-6"),
        ("5", "is a bare tone digit"),
        ("ne5i5", "key '5' in unit 'ne5i5'"),
        ("NEI5", "key 'N' in unit 'NEI5'"),
        ("hoengg1x", "does not end in a tone digit 1-6"),
        ("abcdefg1", "has 7 letters; a Jyutping syllable has 1-6"),
    ],
)
def test_the_shape_check_names_the_rule(keys: str, message: str) -> None:
    with pytest.raises(LayoutError, match=message.replace("(", r"\(")):
        zh_jyutping.reading_for_keys(keys)
    with pytest.raises(LayoutError):
        zh_jyutping.keys_for_reading(keys)


# ================================================================== edges

def test_edge_names_are_the_route_tail_steps() -> None:
    assert isinstance(HOMOPHONE, Edge) and isinstance(KEYSTROKE, Edge)
    assert (HOMOPHONE.name, KEYSTROKE.name) == ("homophone:zh_jyutping", "keystroke:zh_jyutping")


def test_the_homophone_edge_both_ways() -> None:
    """forward: a character's one reading (or none); backward: a reading's
    candidates in table order (position i = index i)."""
    assert HOMOPHONE.forward("你") == ("nei5",)
    assert HOMOPHONE.forward("行") == ("hang4",)          # §4.4: never a word reading
    assert HOMOPHONE.forward("ㄅ") == ()                  # no kCantonese: tier 3
    assert HOMOPHONE.forward("〇") == ()
    assert HOMOPHONE.backward("hou2") == ("好", "恏")
    assert HOMOPHONE.backward("nei5")[:3] == ("你", "您", "妳")
    assert len(HOMOPHONE.backward("jyu4")) == 113
    assert HOMOPHONE.backward("cha2") == () and HOMOPHONE.backward("") == ()


def test_the_keystroke_edge_accepts_exactly_the_readings_of_the_table() -> None:
    readings = jyutping_table().candidates_by_reading
    for reading in readings:
        assert KEYSTROKE.forward(reading) == (reading,)
        assert KEYSTROKE.backward(reading) == (reading,)
    for keys in ("cha2", "shi1", "nei2", "zzzzzz6"):
        assert keys not in readings
        with pytest.raises(LayoutError, match="is not a Jyutping reading on layout zh_jyutping"):
            KEYSTROKE.backward(keys)
    with pytest.raises(LayoutError, match="does not end in a tone digit"):
        KEYSTROKE.backward("nei")


def test_every_reading_is_well_shaped_and_self_delimiting() -> None:
    """Every unit ends in its tone digit and no other digit occurs, so a
    stream of units cuts itself: a cut goes right after each digit."""
    readings = list(jyutping_table().candidates_by_reading)
    assert len(readings) == 1_716
    for reading in readings:
        assert zh_jyutping.reading_for_keys(reading) == reading
        assert reading[-1] in "123456" and reading[:-1].isalpha()
    stream = "".join(readings)
    cuts, start = [], 0
    for i, ch in enumerate(stream):
        if ch.isdigit():
            cuts.append(stream[start : i + 1])
            start = i + 1
    assert cuts == readings


def test_the_edges_follow_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "t"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw"))
    (root / "zh_jyutping.tsv").write_text("# h\n好\tnei5\n", encoding="utf-8")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert HOMOPHONE.forward("好") == ("nei5",) and HOMOPHONE.forward("你") == ()
    assert KEYSTROKE.backward("nei5") == ("nei5",)
    with pytest.raises(LayoutError, match="not a Jyutping reading"):
        KEYSTROKE.backward("hou2")


# ========================================================= keyboard picture

def test_the_keyboard_picture_is_drawn_from_the_table() -> None:
    lines = zh_jyutping.keyboard_map()
    assert lines == [
        "unit: one character's Jyutping reading as written — 1-6 letters a-z, then its tone "
        "digit 1-6; every unit ends in a digit",
        "tones: 1 high level · 2 high rising · 3 mid level · 4 low falling · 5 low rising · "
        "6 low level",
        "zh_jyutping.tsv: 1,716 readings for 18,378 characters (Unihan kCantonese, one "
        "reading per character)",
        "e.g. 你 nei5 · 好 hou2 · 香 hoeng1 · 港 gong2 · 廣 gwong2 · 東 dung1 · 話 waa6",
        "a reading's candidates are its characters in table order; the key's index picks one",
    ]
    assert zh_jyutping.INFO.id == "zh_jyutping"
    assert zh_jyutping.INFO.keyboard_map() == lines
    assert "Jyutping" in zh_jyutping.INFO.title


def test_the_picture_without_the_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "t"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "zh_jyutping.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    lines = zh_jyutping.keyboard_map()
    assert lines[:2] == zh_jyutping.rule_lines()
    assert lines[-1].startswith("no readings: zh_jyutping.tsv is not under this tables root")


def test_the_legends_are_the_keys_themselves() -> None:
    """docs/10 §8.4: Jyutping digits are their own legends (and so are its
    letters); the layout lacks every other key."""
    legends = zh_jyutping.INFO.legends
    assert isinstance(legends, Legends)
    assert dict(legends) == own_legends(ALPHABET)
    assert [legends[d] for d in "123456"] == list("123456")
    assert "7" not in legends and "0" not in legends
