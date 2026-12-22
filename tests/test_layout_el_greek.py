"""Greek layout (docs/10 §7.1, §8.4, M17): keypath.layouts.el_greek.

Windows Greek (KLID 00000408) on US key positions.  The 25 unaccented
letters are one key each (ς is `w`); the 11 accented letters are a dead key
and then their vowel's key (`;` tonos, `:` dialytika, `W` dialytika-tonos).
`q` types the Greek question mark and never occurs.  One unit per word,
bijective, no index; decode parses left to right: a dead key must be
followed by a vowel key it combines with, else the unit is malformed; any
other key is its letter.  The maps are cached per resolved table path
(07 §1.6).
"""
from __future__ import annotations

import itertools
import re
import unicodedata
from pathlib import Path

import pytest

from keypath.errors import LayoutError
from keypath.layouts import el_greek
from keypath.layouts.keyboard import US_KEY_ORDER
from keypath.surfaces import el
from keypath.tables import el_greek as el_table

ROOT = Path(__file__).resolve().parent.parent
LETTERS = "αβγδεζηθικλμνξοπρσςτυφχψω" + "άέήίόύώϊϋΐΰ"
ALPHABET = set("abcdefghijklmnoprstuvwxyz;:W")
DEAD = {";": "\u0384", ":": "\u00a8", "W": "\u0385"}   # ΄ ¨ ΅ (docs/10 §8.4)

# docs/10 §7.1's goldens
GOLDENS = [
    ("καλημέρα", "kalhm;era"),
    ("ευχαριστώ", "eyxarist;v"),
    ("θάλασσα", "u;alassa"),
    ("ωραίος", "vra;iow"),
    ("καΐκι", "kaWiki"),
    ("ψυχή", "cyx;h"),
    ("σκύλος", "sk;ylow"),
    ("προϊόν", "pro:i;on"),
    ("οδος", "odow"),        # ΟΔΟΣ normalized (final ς U+03C2)
]


def _spec_rows() -> list[tuple[str, str]]:
    """The `letter keys` pairs of §7.1's code block, in the spec's order."""
    spec = (ROOT / "docs" / "10-v3-spec.md").read_text(encoding="utf-8")
    section = spec.split("### 7.1 Layout", 1)[1].split("### 7.2", 1)[0]
    block = section.split("```", 2)[1]
    return re.findall(r"(\S)\s+(\S+)", block)


def _combining(dead: str) -> set[str]:
    return {keys[1] for keys in el_table().keys_by_letter.values()
            if len(keys) == 2 and keys[0] == dead}


# ================================================================ goldens

@pytest.mark.parametrize(("word", "keys"), GOLDENS)
def test_s7_1_goldens(word: str, keys: str) -> None:
    assert el_greek.keys_for_word(word) == keys
    assert el_greek.word_for_keys(keys) == word


def test_the_final_sigma_is_its_own_key() -> None:
    """ΟΔΟΣ → οδος: the final ς is `w`, the medial σ `s`; the layout types
    each as written (normalization decides which one a word has)."""
    assert el_greek.keys_for_word("οδος") == "odow"
    assert el_greek.keys_for_word("οδοσ") == "odos"
    assert el_greek.keys_for_word("σοφος") == "sofow"
    assert el_greek.word_for_keys("odos") == "οδοσ"


# ===================================================== the table, exhaustive

def test_the_table_is_the_spec_block() -> None:
    assert _spec_rows() == list(el_table().keys_by_letter.items())
    assert "".join(el_table().keys_by_letter) == LETTERS
    assert el_greek.LETTERS == el.LETTERS == frozenset(LETTERS)
    assert len(LETTERS) == 36
    assert el_greek.ALPHABET == frozenset(ALPHABET)


@pytest.mark.parametrize("letter", list(LETTERS))
def test_every_letter_encodes_and_decodes(letter: str) -> None:
    """§10 M17: the 36-letter map, exhaustively."""
    keys = el_table().keys_by_letter[letter]
    assert el_greek.keys_for_word(letter) == keys
    assert el_greek.word_for_keys(keys) == letter
    assert set(keys) <= ALPHABET


def test_the_map_is_injective_and_uses_the_whole_alphabet() -> None:
    keys = [el_greek.keys_for_word(letter) for letter in LETTERS]
    assert len(set(keys)) == 36
    assert set("".join(keys)) == ALPHABET
    assert sum(len(k) == 1 for k in keys) == 25
    assert "q" not in "".join(keys)
    # no key string is a prefix of another: the left-to-right parse is unique
    assert not [a for a, b in itertools.permutations(keys, 2) if b.startswith(a)]


def test_accented_rows_are_a_dead_key_and_the_vowels_key() -> None:
    for letter, keys in el_table().keys_by_letter.items():
        base, *marks = unicodedata.normalize("NFD", letter)
        if not marks:
            assert len(keys) == 1
            continue
        dead = {"\u0301": ";", "\u0308": ":", "\u0308\u0301": "W"}["".join(marks)]
        assert keys == dead + el_table().keys_by_letter[base], letter
    assert el_greek.dead_keys() == {
        ";": tuple("aehioyv"), ":": ("i", "y"), "W": ("i", "y")}


def test_every_two_letter_word_round_trips_to_distinct_keys() -> None:
    """The bijection lifts to words: all 36 x 36 two-letter strings have
    pairwise-distinct keys, and each decodes back."""
    seen: dict[str, str] = {}
    for a in LETTERS:
        for b in LETTERS:
            keys = el_greek.keys_for_word(a + b)
            assert el_greek.word_for_keys(keys) == a + b
            assert keys not in seen
            seen[keys] = a + b
    assert len(seen) == 36 * 36


# ============================================================ dead keys

@pytest.mark.parametrize("dead", sorted(DEAD))
def test_every_dead_key_with_a_non_combining_key_is_rejected(dead: str) -> None:
    """§7.1: a dead key must be followed by a vowel key it combines with,
    else the unit is malformed — for every other key of the alphabet (the
    dead keys included), and wherever the pair sits in the unit."""
    combining = _combining(dead)
    others = sorted(ALPHABET - combining)
    assert len(others) == len(ALPHABET) - len(combining)
    for key in others:
        for chunk in (dead + key, "ka" + dead + key, dead + key + "a"):
            with pytest.raises(LayoutError, match=f"dead key {re.escape(repr(dead))}"):
                el_greek.word_for_keys(chunk)
    for vowel in sorted(combining):
        assert el_greek.word_for_keys(dead + vowel) in LETTERS


@pytest.mark.parametrize("dead", sorted(DEAD))
def test_a_dead_key_that_ends_the_unit_is_rejected(dead: str) -> None:
    for chunk in (dead, "kal" + dead, dead + ";" + "a"):
        with pytest.raises(LayoutError):
            el_greek.word_for_keys(chunk)
    with pytest.raises(LayoutError, match="ends the unit"):
        el_greek.word_for_keys("kal" + dead)


def test_the_rejection_names_the_key_its_position_and_the_vowels() -> None:
    with pytest.raises(LayoutError) as info:
        el_greek.word_for_keys("kal;b")
    assert str(info.value) == (
        "dead key ';' (΄) at position 3 of unit 'kal;b' is followed by 'b'; on el_greek "
        "it must be followed by a vowel key it combines with (a e h i o y v)")
    with pytest.raises(LayoutError) as info:
        el_greek.word_for_keys("W")
    assert str(info.value) == (
        "dead key 'W' (΅) at position 0 of unit 'W' ends the unit; on el_greek it must "
        "be followed by a vowel key it combines with (i y)")


# ========================================================== rejections

@pytest.mark.parametrize(
    "bad",
    ["", "Καλημέρα", "ΟΔΟΣ", "kalimera", "καλη μέρα", "καλη-μέρα", "α1", "\u03ac\u0301",
     "\u03b1\u0301", "ἀ", "ᾶ", "ϐ", "ϑ", "ϕ", "Ω", ";", "\u0390\u0301",
     "\u037e"],
)
def test_keys_for_word_rejects_non_words(bad: str) -> None:
    with pytest.raises(LayoutError):
        el_greek.keys_for_word(bad)


@pytest.mark.parametrize(
    "bad",
    ["", "q", "kalhmqera", "Kalhm;era", "KALHM", "w W", "odow1", "od-ow", "od/ow",
     "od'ow", "od[ow", "odow\n", "οδος", "su3", ";", ":", "W", ";;", "::a", "WW"],
)
def test_word_for_keys_rejects_malformed(bad: str) -> None:
    with pytest.raises(LayoutError):
        el_greek.word_for_keys(bad)


# ============================================================== legends

def test_legends_are_the_letters_and_the_dead_keys_accents() -> None:
    """§8.4: Greek: the letter, with the dead keys `;` → ΄, `:` → ¨, `W` → ΅."""
    legends = el_greek.legends()
    assert set(legends) == ALPHABET
    assert set(legends) <= set(US_KEY_ORDER)
    for letter, keys in el_table().keys_by_letter.items():
        if len(keys) == 1:
            assert legends[keys] == letter
    for dead, accent in DEAD.items():
        assert legends[dead] == accent
    assert dict(el_greek.INFO.legends) == legends
    assert "q" not in legends


# ======================================================= keyboard picture

def test_keyboard_map_is_the_greek_rows_on_us_positions() -> None:
    lines = el_greek.keyboard_map()
    text = "\n".join(lines)
    assert el_greek.INFO.id == "el_greek"
    assert "KLID 00000408" in el_greek.INFO.title
    assert "el_greek.tsv" in lines[0]
    grid = [line for line in lines[1:4]]
    assert grid[0].split()[:4] == ["w", "ς", "e", "ε"]
    assert grid[0].split()[-2:] == ["p", "π"]
    assert grid[1].split()[:2] == ["a", "α"] and grid[1].split()[-2:] == [";", "΄"]
    assert grid[2].split()[:2] == ["z", "ζ"] and grid[2].split()[-2:] == ["m", "μ"]
    for letter, keys in el_table().keys_by_letter.items():
        if len(keys) == 1:
            assert f"{keys} {letter}" in text, letter
    assert "W ΅ (Shift w) · : ¨ (Shift ;)" in text
    assert "; ΄ + a ά e έ h ή i ί o ό y ύ v ώ · : ¨ + i ϊ y ϋ · W ΅ + i ΐ y ΰ" in text
    assert "q types the Greek question mark and no letter" in text
    assert "καλημέρα = kalhm;era" in text and "οδος = odow" in text
    assert "καΐκι = kaWiki" in text and "προϊόν = pro:i;on" in text


# =================================================== table root, refusals

def _root(tmp_path: Path, table: str) -> Path:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    (root / "el_greek.tsv").write_text(table, encoding="utf-8")
    return root


def _committed() -> str:
    return (ROOT / "tables" / "el_greek.tsv").read_text(encoding="utf-8")


def test_layout_follows_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """07 §1.6: the maps are keyed by the resolved table path — a root with
    an altered el_greek.tsv is followed, and the repo's comes back."""
    assert el_greek.word_for_keys("odow") == "οδος"
    swapped = _committed().replace("γ\tg\n", "γ\t#\n").replace("δ\td\n", "δ\tg\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, swapped.replace("γ\t#\n", "γ\td\n"))))
    assert el_greek.keys_for_word("οδος") == "ogow"
    assert el_greek.word_for_keys("odow") == "ογος"
    monkeypatch.delenv("KEYPATH_TABLES")
    assert el_greek.word_for_keys("odow") == "οδος"


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("ρ\tr\n", "ρ\tp\n", "not injective"),           # ρ now shares π's key
        ("ψ\tc\n", "", "ψ"),                              # a letter is missing
        ("ΰ\tWy\n", "ΰ\tWy\nϐ\tq\n", "ϐ"),                # a letter outside the 36
        ("ά\t;a\n", "ά\t;;a\n", "ά"),                     # three keys
        ("ά\t;a\n", "ά\t;b\n", "ά"),                      # not its vowel's key
        ("ϊ\t:i\n", "ϊ\t;i\n", "not injective"),          # ί's keys
        ("ΐ\tWi\n", "ΐ\tai\n", "ΐ"),                      # the "dead" key types α
        ("ϋ\t:y\n", "ϋ\tWy\n", "not injective"),          # ΰ's keys
    ],
)
def test_a_broken_table_is_refused(
    old: str, new: str, why: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = _committed()
    assert old in table
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, table.replace(old, new))))
    with pytest.raises(LayoutError, match=why):
        el_greek.word_for_keys("odow")


def test_a_dead_key_with_two_accents_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One accent per dead key: `;` cannot be both the tonos and the
    dialytika."""
    table = (_committed().replace("ύ\t;y\n", "ύ\t#\n").replace("ϋ\t:y\n", "ϋ\t;y\n")
             .replace("ύ\t#\n", "ύ\t:y\n"))  # ύ and ϋ swap their dead keys
    assert "ύ\t:y\n" in table and "ϋ\t;y\n" in table
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, table)))
    with pytest.raises(LayoutError, match="is not a dead key followed by the key of"):
        el_greek.word_for_keys("odow")
