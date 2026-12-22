"""ЙЦУКЕН layout (docs/07 §7): keypath.layouts.ru_jcuken.

Windows "Russian" (KLID 00000419 = macOS "Russian – PC") on US key
positions.  Each of the 33 letters а-я and ё is one key, so a ru word is
typed letter by letter: привет = `ghbdtn`.  The 33 letters map to 33
distinct keys, so the layout is a bijection between ru words and
keystroke strings over those keys; decode is a lookup in the inverse map,
cached per resolved table path (07 §1.6).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from keypath.errors import LayoutError
from keypath.layouts import ru_jcuken
from keypath.tables import ru_jcuken as ru_table

ROOT = Path(__file__).resolve().parent.parent
LETTERS = "абвгдежзийклмнопрстуфхцчшщъыьэюя" + "ё"
S4_ALPHABET = set("abcdefghijklmnopqrstuvwxyz") | set("[];',.`")


def _spec_layout() -> list[tuple[str, str]]:
    """The `X=k` tokens of the §7 layout code block, in spec order."""
    spec = (ROOT / "docs" / "07-extensions-spec.md").read_text(encoding="utf-8")
    section = spec.split("## 7. Russian", 1)[1].split("\n## 8.", 1)[0]
    block = section.split("```", 2)[1]
    return re.findall(r"(\S)=(\S)", block)


# ============================================================ goldens (§7)

@pytest.mark.parametrize(
    ("word", "keys"),
    [("привет", "ghbdtn"), ("хорошо", "[jhjij"), ("ёжик", "`;br")],
)
def test_s7_goldens(word: str, keys: str) -> None:
    assert ru_jcuken.keys_for_word(word) == keys
    assert ru_jcuken.word_for_keys(keys) == word


@pytest.mark.parametrize(
    ("word", "keys"),
    [
        ("мир", "vbh"),
        ("друг", "lheu"),
        ("тебе", "nt,t"),        # б is the comma key
        ("юбка", ".,rf"),        # ю is the period key
        ("эхо", "'[j"),          # э is the apostrophe key, х the left bracket
        ("съел", "c]tk"),        # ъ is the right bracket
        ("ёж", "`;"),
        ("кот", "rjn"),
        ("чай", "xfq"),
        ("щи", "ob"),
        ("я", "z"),
    ],
)
def test_words_and_back(word: str, keys: str) -> None:
    assert ru_jcuken.keys_for_word(word) == keys
    assert ru_jcuken.word_for_keys(keys) == word


# ======================================================= exhaustive (§10)

def test_the_33_letters_map_to_33_distinct_keys_per_s7() -> None:
    """Every letter а-я and ё is one key of the §4 alphabet, the keys are
    pairwise distinct, they use the whole alphabet, and they are exactly
    the §7 code block."""
    assert len(LETTERS) == 33 and len(set(LETTERS)) == 33
    keys = {letter: ru_jcuken.keys_for_word(letter) for letter in LETTERS}
    assert all(len(k) == 1 for k in keys.values())
    assert len(set(keys.values())) == 33
    assert set(keys.values()) == S4_ALPHABET
    for letter, key in keys.items():
        assert ru_jcuken.word_for_keys(key) == letter
    assert dict(_spec_layout()) == keys
    assert dict(ru_table().keys_by_letter) == keys
    assert ru_jcuken.LETTERS == frozenset(LETTERS)
    assert ru_jcuken.KEYS == frozenset(S4_ALPHABET)


def test_every_two_letter_word_round_trips_to_distinct_keys() -> None:
    """The bijection lifts to words: all 33 x 33 two-letter strings have
    pairwise-distinct keys, and each decodes back."""
    seen: dict[str, str] = {}
    for a in LETTERS:
        for b in LETTERS:
            keys = ru_jcuken.keys_for_word(a + b)
            assert ru_jcuken.word_for_keys(keys) == a + b
            assert keys not in seen
            seen[keys] = a + b
    assert len(seen) == 33 * 33


# ========================================================== rejections

@pytest.mark.parametrize(
    "bad",
    ["", "Привет", "ПРИВЕТ", "privet", "при вет", "при-вет", "ё1", "е\u0308",
     "\u0401", "і", "ў", "ґ", "ѣ", "a", "1"],
)
def test_keys_for_word_rejects_non_words(bad: str) -> None:
    with pytest.raises(LayoutError):
        ru_jcuken.keys_for_word(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "",          # empty
        "ghbdtn1",   # a digit
        "7",
        "Ghbdtn",    # uppercase: shifted keys type capitals, never unit keys
        "GHBDTN",
        "Q",
        "gh/dtn",    # '/' is the ЙЦУКЕН period key, not a letter
        "gh-dtn",    # '-' types no letter
        "gh\\dtn",   # backslash types no letter
        "gh dtn",    # space
        "gh=dtn",
        'gh"dtn',
        "ghbdtn\n",
        "привет",    # letters are not keys
        "su3",       # a Daqian unit
    ],
)
def test_word_for_keys_rejects_malformed(bad: str) -> None:
    with pytest.raises(LayoutError):
        ru_jcuken.word_for_keys(bad)


# ======================================================= keyboard picture

def test_keyboard_map_is_the_jcuken_rows_on_qwerty_positions() -> None:
    lines = ru_jcuken.keyboard_map()
    text = "\n".join(lines)
    assert ru_jcuken.INFO.id == "ru_jcuken"
    assert "PC" in ru_jcuken.INFO.title
    assert "ru_jcuken.tsv" in text
    assert "PC layout; Apple's default Russian differs" in text
    grid = [line for line in lines if line.startswith("  ")]
    assert lines[1:5] == grid and len(grid) == 4  # ` row, q row, a row, z row
    assert grid[0].split() == ["`", "ё"]
    assert grid[1].split()[:6] == ["q", "й", "w", "ц", "e", "у"]
    assert grid[1].split()[-4:] == ["[", "х", "]", "ъ"]
    assert grid[2].split()[-4:] == [";", "ж", "'", "э"]
    assert grid[3].split()[-4:] == [",", "б", ".", "ю"]
    for letter, key in ru_table().keys_by_letter.items():
        assert f"{key} {letter}" in text, letter
    assert "привет = ghbdtn" in text and "ёжик = `;br" in text


# =================================================== table root, bijection

def _root(tmp_path: Path, table: str) -> Path:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    (root / "ru_jcuken.tsv").write_text(table, encoding="utf-8")
    return root


def _committed() -> str:
    return (ROOT / "tables" / "ru_jcuken.tsv").read_text(encoding="utf-8")


def test_layout_follows_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """07 §1.6: both maps are keyed by the resolved table path — a root with
    an altered ru_jcuken.tsv is followed, and the repo's comes back."""
    assert ru_jcuken.word_for_keys("ghbdtn") == "привет"
    swapped = _committed().replace("п\tg\n", "п\t#\n").replace("р\th\n", "р\tg\n")
    root = _root(tmp_path, swapped.replace("п\t#\n", "п\th\n"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert ru_jcuken.keys_for_word("привет") == "hgbdtn"
    assert ru_jcuken.word_for_keys("ghbdtn") == "рпивет"
    monkeypatch.delenv("KEYPATH_TABLES")
    assert ru_jcuken.word_for_keys("ghbdtn") == "привет"


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("р\th\n", "р\tg\n", "not injective"),        # р now shares п's key
        ("щ\to\n", "", "щ"),                          # a letter is missing
        ("ё\t`\n", "ё\t`\nі\t\\\n", "і"),             # a letter outside а-я, ё
        ("ж\t;\n", "ж\t;;\n", "ж"),                   # two keys for one letter
        ("э\t'\n", "э\t\n", "э"),                     # no key
    ],
)
def test_a_broken_table_is_refused(
    old: str, new: str, why: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = _committed()
    assert old in table
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, table.replace(old, new))))
    with pytest.raises(LayoutError, match=why):
        ru_jcuken.word_for_keys("ghbdtn")
    with pytest.raises(LayoutError, match=why):
        ru_jcuken.keys_for_word("привет")
