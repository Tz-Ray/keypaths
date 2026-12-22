"""The ETen (倚天) layout (docs/10 §4.3, §3.1, §8.4; M16): keypath.layouts.zh_eten
and its keystroke edge.

- The 41 keys are §4.3's map, read from tables/zh_eten.tsv; tone 1 types
  nothing; `1` is the neutral tone ˙.
- Units have Dàqiān's shape (docs/06 §3/§7): symbols, then at most one final
  tone key, never a bare tone key; the edge refuses a shape that is no
  syllable of zh_chars.tsv.
- Every zh_chars.tsv reading (1,412) types to a distinct key string that
  reads back, and its ETen keys are its Dàqiān keys remapped symbol by
  symbol (the site's derived-rows rule, docs/10 §9.7).
- The keyboard picture and the §8.4 legends are the table.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from keypath import registry
from keypath.edges.zh_eten_keystroke import ZhEtenKeystrokeEdge
from keypath.errors import LayoutError, TableMismatchError
from keypath.layouts import zh_daqian, zh_eten
from keypath.layouts.keyboard import display_width
from keypath.lookup import describe_layouts
from keypath.tables import zh_chars
from keypath.tables import zh_eten as eten_table

ROOT = Path(__file__).resolve().parent.parent
ALPHABET = set("abcdefghijklmnopqrstuvwxyz" + "01234789" + "',-./;=")

# docs/10 §4.3, all 41 keys.
SPEC_SYMBOLS = {
    "ㄅ": "b", "ㄆ": "p", "ㄇ": "m", "ㄈ": "f", "ㄉ": "d", "ㄊ": "t", "ㄋ": "n", "ㄌ": "l",
    "ㄍ": "v", "ㄎ": "k", "ㄏ": "h", "ㄐ": "g", "ㄑ": "7", "ㄒ": "c",
    "ㄓ": ",", "ㄔ": ".", "ㄕ": "/", "ㄖ": "j", "ㄗ": ";", "ㄘ": "'", "ㄙ": "s",
    "ㄧ": "e", "ㄨ": "x", "ㄩ": "u",
    "ㄚ": "a", "ㄛ": "o", "ㄜ": "r", "ㄝ": "w", "ㄞ": "i", "ㄟ": "q", "ㄠ": "z", "ㄡ": "y",
    "ㄢ": "8", "ㄣ": "9", "ㄤ": "0", "ㄥ": "-", "ㄦ": "=",
}
SPEC_TONES = {"ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "1"}


def test_all_41_keys_match_the_spec() -> None:
    assert zh_eten.symbol_to_key() == SPEC_SYMBOLS
    assert zh_eten.tone_to_key() == SPEC_TONES
    # zh_daqian.tsv's symbol order, then the tones (§4.3)
    assert list(zh_eten.symbol_to_key()) == list(zh_daqian.symbol_to_key())
    assert list(zh_eten.tone_to_key()) == ["ˊ", "ˇ", "ˋ", "˙"]


def test_keys_are_bijective_and_exactly_the_alphabet() -> None:
    keys = [*SPEC_SYMBOLS.values(), *SPEC_TONES.values()]
    assert len(keys) == len(set(keys)) == 41
    assert set(keys) == ALPHABET == set(registry.SURFACES[("zh", "zh_eten")].alphabet)


def test_only_3_and_4_are_daqians_keys() -> None:
    """§4.3: only ˇ `3` and ˋ `4` share a key with Dàqiān; ETen never types
    `5` or `6`, Dàqiān never `'` or `=`."""
    daqian = {**zh_daqian.symbol_to_key(), **zh_daqian.tone_to_key()}
    eten = {**zh_eten.symbol_to_key(), **zh_eten.tone_to_key()}
    assert [(s, k) for s, k in eten.items() if daqian[s] == k] == [("ˇ", "3"), ("ˋ", "4")]
    assert not set(eten.values()) & {"5", "6"}
    assert not set(daqian.values()) & {"'", "="}


@pytest.mark.parametrize(
    ("reading", "keys"),
    [
        ("ㄋㄧˇ", "ne3"),
        ("ㄏㄠˇ", "hz3"),
        ("ㄓˊ", ",2"),
        ("ㄨˋ", "x4"),
        ("ㄒㄩㄝˊ", "cuw2"),
        ("ㄙㄨㄛˇ", "sxo3"),
        ("ㄅㄨˋ", "bx4"),
        ("ㄋㄥˊ", "n-2"),
        ("ㄙㄢ", "s8"),       # tone 1: no terminator
        ("ㄉㄜ˙", "dr1"),     # neutral tone on `1`
        ("ㄦ", "="),          # a single-final syllable
        ("ㄑㄩ", "7u"),       # `7` is ㄑ here, the neutral tone on Dàqiān
    ],
)
def test_keys_for_reading_and_back(reading: str, keys: str) -> None:
    assert zh_eten.keys_for_reading(reading) == keys
    assert zh_eten.reading_for_keys(keys) == reading


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ("", "empty keystroke unit"),
        ("3", "bare tone key"),
        ("1", "bare tone key"),
        ("3ne", "tone key not final"),
        ("n3e", "tone key not final"),
        ("ne32", "tone key not final"),
        ("ne5", "key '5' is not on layout zh_eten"),
        ("ne6", "key '6' is not on layout zh_eten"),
        ("NE3", "key 'N' is not on layout zh_eten"),
        ("ne 3", "key ' ' is not on layout zh_eten"),
    ],
)
def test_reading_for_keys_rejects_malformed(bad: str, message: str) -> None:
    with pytest.raises(LayoutError, match=re.escape(message)):
        zh_eten.reading_for_keys(bad)


@pytest.mark.parametrize("reading", ["ㄋxˇ", "ˇㄋ", "ㄋˇㄧ", ""])
def test_keys_for_reading_rejects_what_is_no_reading(reading: str) -> None:
    with pytest.raises(LayoutError):
        zh_eten.keys_for_reading(reading)


def test_the_edge_refuses_a_shape_that_is_no_syllable() -> None:
    edge = ZhEtenKeystrokeEdge()
    assert edge.name == "keystroke:zh_eten"
    assert edge.forward("ㄋㄧˇ") == ("ne3",) and edge.backward("ne3") == ("ㄋㄧˇ",)
    with pytest.raises(LayoutError, match=r"'ㄙㄩˇ', which is not a syllable"):
        edge.backward("su3")   # Dàqiān's 你 read on ETen


def test_every_reading_types_distinctly_and_reads_back() -> None:
    """§4.3: 0 key collisions over the 1,412 readings; each ETen unit is its
    Dàqiān unit remapped symbol by symbol (docs/10 §9.7)."""
    readings = sorted(zh_chars().valid_readings)
    assert len(readings) == 1_412
    daqian_to_eten = {
        zh_daqian.keys_for_reading(s): k
        for s, k in [*SPEC_SYMBOLS.items(), *SPEC_TONES.items()] if s not in SPEC_TONES
    }
    tone_map = {zh_daqian.tone_to_key()[m]: k for m, k in SPEC_TONES.items()}
    typed = {}
    for reading in readings:
        keys = zh_eten.keys_for_reading(reading)
        assert zh_eten.reading_for_keys(keys) == reading
        remapped = "".join(daqian_to_eten.get(k) or tone_map[k]
                           for k in zh_daqian.keys_for_reading(reading))
        assert keys == remapped, reading
        typed[reading] = keys
    assert len(set(typed.values())) == 1_412
    assert set("".join(typed.values())) <= ALPHABET


def test_a_table_with_a_key_on_two_rows_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    text = (ROOT / "tables" / "zh_eten.tsv").read_text(encoding="utf-8")
    (root / "zh_eten.tsv").write_text(text.replace("ㄦ\t=\n", "ㄦ\t2\n"), encoding="utf-8")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"zh_eten\.tsv: the keys \['2'\]"):
        zh_eten.reading_for_keys("ne3")


def test_a_missing_table_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "t"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "zh_eten.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=r"table zh_eten\.tsv cannot be read"):
        zh_eten.keys_for_reading("ㄋㄧˇ")
    # the layouts listing survives it: only this picture is lost
    [entry] = describe_layouts("zh_eten")
    assert entry["map"][0].startswith("(keyboard map unavailable: table zh_eten.tsv")


# ============================================================ the picture

def test_the_keyboard_map_is_a_grid_of_the_table() -> None:
    [entry] = describe_layouts("zh_eten")
    assert entry["surfaces"] == ["(zh, zh_eten)"]
    assert entry["alphabet"] == "a-z 0-4 7-9 ' , - . / ; ="
    lines = entry["map"]
    grid = lines[1 : next(i for i, line in enumerate(lines) if line.startswith("tones:"))]
    assert len(grid) == 4
    text = "\n".join(grid)
    for symbol, key in [*SPEC_SYMBOLS.items(), *SPEC_TONES.items()]:
        assert len(re.findall(rf"(?<!\S){re.escape(key)} {re.escape(symbol)}(?!\S)", text)) == 1
    assert [re.findall(r"(\S) \S", r) for r in grid] == [
        list("1234567890-="), list("qwertyuiop"), list("asdfghjkl;'"), list("zxcvbnm,./")]
    assert "5 ·" in grid[0] and "6 ·" in grid[0]   # ETen has no 5 or 6
    starts = [display_width(r) - display_width(r.lstrip(" ")) for r in grid]
    assert starts == sorted(starts) and len(set(starts)) == 4
    assert ("tones: tone 1 = no key · tone 2 ˊ = 2 · tone 3 ˇ = 3 · tone 4 ˋ = 4 · "
            "neutral ˙ = 1") in lines
    assert "digits 7 8 9 0 are phonetic symbols; 1 2 3 4 are tone keys" in lines
    assert ("on the same key as on zh_daqian: ˇ 3 · ˋ 4; every other symbol is on "
            "another key") in lines


def test_the_legends_are_the_table() -> None:
    """docs/10 §8.4: the bopomofo symbol or tone mark, ETen `1` = ˙."""
    legends = dict(registry.layout_info("zh_eten").legends)  # type: ignore[union-attr]
    t = eten_table()
    assert legends == {**{k: s for s, k in t.symbol_to_key.items()},
                       **{k: s for s, k in t.tone_to_key.items()}}
    assert legends["1"] == "˙" and legends["7"] == "ㄑ" and legends["="] == "ㄦ"
    assert "5" not in legends and "6" not in legends
