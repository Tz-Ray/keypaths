"""Hanyu Pinyin tone-number layout (docs/07 §5): keypath.layouts.zh_pinyin
and its keystroke edge.  A unit is `spelling + tone digit` (1-4, neutral 5);
every unit ends in a digit, so pinyin units are self-delimiting."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from keypath.edges.zh_pinyin_keystroke import ZhPinyinKeystrokeEdge
from keypath.errors import LayoutError
from keypath.layouts import zh_pinyin
from keypath.tables import zh_chars

ROOT = Path(__file__).resolve().parent.parent
PINYIN_ALPHABET = set("abcdefghijklmnopqrstuvwxyz12345")


@pytest.mark.parametrize(
    ("reading", "keys"),
    [
        ("ㄋㄧˇ", "ni3"),
        ("ㄏㄠˇ", "hao3"),
        ("ㄓˊ", "zhi2"),
        ("ㄨˋ", "wu4"),
        ("ㄒㄩㄝˊ", "xue2"),
        ("ㄨˊ", "wu2"),
        ("ㄙㄨㄛˇ", "suo3"),
        ("ㄅㄨˋ", "bu4"),
        ("ㄋㄥˊ", "neng2"),
        ("ㄌㄩㄢˊ", "lvan2"),
        ("ㄝˋ", "eh4"),
        ("ㄙㄢ", "san1"),     # tone 1 is an explicit 1
        ("ㄉㄜ˙", "de5"),     # neutral tone is 5
        ("ㄦ", "er1"),
        ("ㄑ", "q1"),         # a bare initial (胠)
        ("ㄑ˙", "q5"),        # 啐
        ("ㄋㄩˇ", "nv3"),
        ("ㄐㄩ", "ju1"),
        ("ㄒㄩㄥˊ", "xiong2"),
        ("ㄉㄧㄡ", "diu1"),
        ("ㄍㄨㄟˋ", "gui4"),
        ("ㄉㄨㄣˋ", "dun4"),
        ("ㄉㄨㄥ", "dong1"),
        ("ㄧㄡˇ", "you3"),
        ("ㄧㄞˊ", "yai2"),
        ("ㄈㄨㄥˋ", "fong4"),
    ],
)
def test_keys_for_reading_and_back(reading: str, keys: str) -> None:
    assert zh_pinyin.keys_for_reading(reading) == keys
    assert zh_pinyin.reading_for_keys(keys) == reading


def test_tone_digits() -> None:
    assert zh_pinyin.TONE_DIGITS == {"": "1", "ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "5"}


def test_every_reading_round_trips_and_keys_are_distinct() -> None:
    """Exhaustive over zh_chars.tsv: every toned reading -> keys -> the
    same reading, through the layout and the edge, and no two readings
    share a key string (so decode is unambiguous)."""
    edge = ZhPinyinKeystrokeEdge()
    readings = sorted(zh_chars().valid_readings)
    assert len(readings) == 1412
    keys = {}
    for reading in readings:
        typed = zh_pinyin.keys_for_reading(reading)
        assert set(typed) <= PINYIN_ALPHABET, typed
        assert typed[-1] in "12345" and not any(c.isdigit() for c in typed[:-1]), typed
        assert zh_pinyin.reading_for_keys(typed) == reading
        assert edge.forward(reading) == (typed,)
        assert edge.backward(typed) == (reading,)
        keys[typed] = reading
    assert len(keys) == len(readings)


@pytest.mark.parametrize(
    "bad",
    [
        "",          # empty
        "3",         # a bare tone digit
        "ni",        # no tone digit: every unit ends in one
        "ni6",       # 6 is not a tone digit
        "ni0",
        "n3i3",      # a digit inside the spelling
        "ni33",      # two tone digits
        "3ni",       # digit first
        "Ni3",       # uppercase is not in the alphabet
        "nü3",       # ü is typed v
        "ni 3",      # space
        "cl3",       # a Daqian unit: 'cl' is no spelling
        "su63",
        "xyz3",      # not a spelling
        "lu:3",      # CC-CEDICT's u: is not the layout's v
    ],
)
def test_reading_for_keys_rejects_malformed(bad: str) -> None:
    with pytest.raises(LayoutError):
        zh_pinyin.reading_for_keys(bad)


@pytest.mark.parametrize("bad", ["", "ˇ", "ㄋˇㄧ", "ㄋㄧˇˇ", "ㄅㄩ", "xˇ", "ㄋㄧ3"])
def test_keys_for_reading_rejects_unspellable(bad: str) -> None:
    with pytest.raises(LayoutError):
        zh_pinyin.keys_for_reading(bad)


def test_edge_requires_a_real_syllable() -> None:
    edge = ZhPinyinKeystrokeEdge()
    assert edge.name == "keystroke:zh_pinyin"
    # shape-valid spellings whose toned reading is in no row of zh_chars.tsv
    for keys, reading in (("su3", "ㄙㄨˇ"), ("eh3", "ㄝˇ"), ("lvan4", "ㄌㄩㄢˋ")):
        assert zh_pinyin.reading_for_keys(keys) == reading
        assert reading not in zh_chars().valid_readings
        with pytest.raises(LayoutError, match="not a syllable"):
            edge.backward(keys)


def test_keyboard_map_is_derived_from_the_table() -> None:
    lines = zh_pinyin.keyboard_map()
    text = "\n".join(lines)
    assert zh_pinyin.INFO.id == "zh_pinyin"
    assert "zh_pinyin.tsv" in text and "429" in text
    for fragment in ("1 = 1", "neutral ˙ = 5", "ㄌㄩㄢ lvan", "ㄝ eh", "ㄓ zhi", "ㄑ q",
                     "ㄐㄩ ju", "ㄧㄡ you", "ㄉㄧㄡ diu", "ㄨㄥ weng", "ㄉㄨㄥ dong",
                     "ㄒㄩㄥ xiong"):
        assert fragment in text, fragment


def test_layout_map_follows_the_tables_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """07 §1.6: the spelling map and its inverse are keyed by the resolved
    table path — a root with an altered zh_pinyin.tsv is followed."""
    assert zh_pinyin.reading_for_keys("ni3") == "ㄋㄧˇ"
    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw"))
    table = root / "zh_pinyin.tsv"
    table.write_bytes(table.read_bytes().replace("ㄋㄧ\tni\n".encode(), "ㄋㄧ\tnyi\n".encode()))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert zh_pinyin.reading_for_keys("nyi3") == "ㄋㄧˇ"
    assert zh_pinyin.keys_for_reading("ㄋㄧˇ") == "nyi3"
    with pytest.raises(LayoutError):
        zh_pinyin.reading_for_keys("ni3")
    monkeypatch.delenv("KEYPATH_TABLES")
    assert zh_pinyin.reading_for_keys("ni3") == "ㄋㄧˇ"


def test_a_non_injective_table_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw"))
    table = root / "zh_pinyin.tsv"
    table.write_bytes(table.read_bytes().replace("ㄋㄧ\tni\n".encode(), "ㄋㄧ\tnv\n".encode()))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(LayoutError, match="not injective"):
        zh_pinyin.reading_for_keys("nv3")
