"""keypath.tables loaders for the M10 Russian tables (docs/07 §7, §1.6).

Each loader reads one fixed file name under tables_dir() and caches by the
resolved table path.  ru_en_freedict.tsv stores each headword's ru→en list
(already in en-Zipf-desc order) and its baked Zipf(ru); the en→ru reverse
index is derived at load time: for an English translation, the headwords
listing it by Zipf(ru) desc, then code point (so ё, U+0451, sorts after
я, U+044F).  The synthetic tests use tiny tables in temp roots.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from keypath import tables
from keypath.errors import TableMismatchError
from keypath.walk import decode, encode


def _root(tmp_path: Path, name: str) -> Path:
    root = tmp_path / name
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    return root


def _write(root: Path, table: str, text: str) -> None:
    (root / table).write_text(text, encoding="utf-8")


RU_EN = (
    "# ru\tzipf_ru_millis\ten translations\n"
    "чай\t4560\ttea/tea party/tea plant\n"
    "чаепитие\t3090\ttea/tea party\n"
    "ёж\t3100\thedgehog/urchin\n"
    "еж\t3100\thedgehog\n"
    "яж\t3100\thedgehog\n"
    "аж\t0\thedgehog\n"
)


def test_ru_en_lists_zipf_and_the_en_to_ru_reverse_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, "t")
    _write(root, "ru_en_freedict.tsv", RU_EN)
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    table = tables.ru_en()
    assert table.translations_by_ru["чай"] == ("tea", "tea party", "tea plant")
    assert table.translations_by_ru["ёж"] == ("hedgehog", "urchin")
    assert dict(table.zipf_by_ru) == {"чай": 4560, "чаепитие": 3090, "ёж": 3100, "еж": 3100,
                                      "яж": 3100, "аж": 0}
    assert table.candidates_by_en["tea"] == ("чай", "чаепитие")
    assert table.candidates_by_en["tea plant"] == ("чай",)
    # Zipf(ru) desc; ties by code point: е (U+0435) < я (U+044F) < ё (U+0451)
    assert table.candidates_by_en["hedgehog"] == ("еж", "яж", "ёж", "аж")
    assert table.candidates_by_en["urchin"] == ("ёж",)
    assert "party" not in table.candidates_by_en  # keyed by whole translations


def test_ru_jcuken_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path, "t")
    _write(root, "ru_jcuken.tsv", "# letter\tkey\nй\tq\nё\t`\nж\t;\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    table = tables.ru_jcuken()
    assert dict(table.keys_by_letter) == {"й": "q", "ё": "`", "ж": ";"}
    assert list(table.keys_by_letter) == ["й", "ё", "ж"]  # file order


@pytest.mark.parametrize(
    "loader, table, rows",
    [
        (tables.ru_jcuken, "ru_jcuken.tsv", ("й\tq\n", "й\tw\n")),
        (tables.ru_en, "ru_en_freedict.tsv", ("чай\t1\ttea\n", "чай\t1\tchai\n")),
    ],
)
def test_loaders_follow_the_root_and_name_a_missing_table(
    loader: object, table: str, rows: tuple[str, str], tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a = _root(tmp_path, "a")
    b = _root(tmp_path, "b")
    _write(a, table, "# h\n" + rows[0])
    _write(b, table, "# h\n" + rows[1])
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    first = loader()  # type: ignore[operator]
    monkeypatch.setenv("KEYPATH_TABLES", str(b))
    second = loader()  # type: ignore[operator]
    assert first != second  # path-keyed caches: never a stale derivation (07 §1.6)
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    assert loader() == first  # type: ignore[operator]
    empty = _root(tmp_path, "empty")
    monkeypatch.setenv("KEYPATH_TABLES", str(empty))
    with pytest.raises(TableMismatchError, match=rf"table {table} cannot be read"):
        loader()  # type: ignore[operator]


def test_ru_jcuken_at_is_the_path_level_loader() -> None:
    assert tables.ru_jcuken_at(tables.table_path("ru_jcuken.tsv")) == tables.ru_jcuken()


# ------------------------------------------------ the committed tables

def test_committed_ru_jcuken_table() -> None:
    keys = tables.ru_jcuken().keys_by_letter
    assert len(keys) == 33
    assert "".join(keys[ch] for ch in "привет") == "ghbdtn"
    assert "".join(keys[ch] for ch in "хорошо") == "[jhjij"
    assert "".join(keys[ch] for ch in "ёжик") == "`;br"


def test_committed_august() -> None:
    """07 §10 M10: август's ru→en list starts with `august` (Август, the
    capitalized proper noun with `augustus`, is not a headword)."""
    table = tables.ru_en()
    assert table.translations_by_ru["август"][0] == "august"
    assert "augustus" not in table.translations_by_ru["август"]
    assert "Август" not in table.translations_by_ru
    assert table.candidates_by_en["august"][0] == "август"


@pytest.mark.parametrize(
    "ru, en",
    [("чай", "tea"), ("друг", "friend"), ("семья", "family"), ("привет", "hi"),
     ("хорошо", "good"), ("книга", "book"), ("кот", "cat"), ("собака", "at")],
)
def test_committed_ru_to_en_starts_with(ru: str, en: str) -> None:
    assert tables.ru_en().translations_by_ru[ru][0] == en


@pytest.mark.parametrize(
    "en, ru",
    [("tea", "чай"), ("friend", "друг"), ("family", "семья"), ("hello", "привет"),
     ("good", "хорошо"), ("world", "мир"), ("love", "любовь"), ("dog", "собака")],
)
def test_committed_en_to_ru_starts_with(en: str, ru: str) -> None:
    assert tables.ru_en().candidates_by_en[en][0] == ru


def test_committed_ru_en_facts() -> None:
    table = tables.ru_en()
    assert len(table.translations_by_ru) == 38887
    assert table.translations_by_ru["семья"] == ("family",)
    assert table.translations_by_ru["друг"] == ("friend", "mate")
    assert table.translations_by_ru["чай"][:2] == ("tea", "tea party")
    assert table.zipf_by_ru["чай"] == 4560
    assert table.candidates_by_en["tea"] == ("чай", "чаепитие", "чайный")
    assert table.candidates_by_en["friend"][:2] == ("друг", "знакомый")
    assert table.candidates_by_en["family"][:2] == ("семья", "род")
    assert "ежик" not in table.translations_by_ru  # no ё→е folding: only ёжик
    assert table.translations_by_ru["ёжик"] == ("butch cut",)


# ------------------------------------------ rank 0 is often not the primary sense
# The M10 review measured these facts. They back the known-limitation entry. The tables are spec-conformant
# (07 §7), and M11 setters must check each word's rank 0 before using it.

_EN_WORD = re.compile(r"[a-z]+")  # what en_identity can type
_EN_FUNCTION_WORDS = frozenset(
    "a an the to of in on at by for from with as is it be are was were this that "
    "these those so now not no and or but if then there here one what who how when "
    "where why which all any some".split()
)


def _ru_en_pick(ru: str) -> str | None:
    """The ru>en hop's choice: the first translation en_identity can type."""
    return next((t for t in tables.ru_en().translations_by_ru[ru] if _EN_WORD.fullmatch(t)), None)


def test_committed_en_to_ru_rank0_limitations() -> None:
    table = tables.ru_en()
    rank0 = {en: table.candidates_by_en[en][0] for en in (
        "the", "are", "a", "people", "power", "food", "hand", "see", "get", "come",
        "start", "water", "milk", "child", "go", "children", "made", "got", "started",
        "used", "lost", "known")}
    assert rank0 == {
        "the": "причастие", "are": "ар", "a": "один", "people": "нация", "power": "свет",
        "food": "стол", "hand": "сторона", "see": "понять", "get": "стать",
        "come": "стать", "start": "стать", "water": "водный", "milk": "молочный",
        "child": "чадо", "go": "го", "children": "ребятки", "made": "сделанный",
        "got": "приобретённый", "started": "зачатый", "used": "использованный",
        "lost": "погибший", "known": "ведомый",
    }
    assert table.translations_by_ru["причастие"] == ("the",)  # the TEI's only gloss
    assert "water" not in table.translations_by_ru["вода"]
    for en in ("an", "is", "son", "beautiful"):
        assert en not in table.candidates_by_en, en
    for ru in ("человек", "ребёнок", "молоко", "сын", "народ", "условие", "разговор"):
        assert ru not in table.translations_by_ru, ru


def test_committed_ru_to_en_rank0_limitations() -> None:
    table = tables.ru_en()
    frequent = [ru for ru, zipf in table.zipf_by_ru.items() if zipf >= 4500]
    assert len(frequent) == 1076
    picks = {ru: _ru_en_pick(ru) for ru in frequent}
    assert sum(pick in _EN_FUNCTION_WORDS for pick in picks.values()) == 87
    assert {ru: _ru_en_pick(ru) for ru in (
        "собака", "море", "хлеб", "окно", "вода", "право", "он", "сегодня", "здесь",
        "почему", "большой", "в", "на", "из", "это", "у")} == {
        "собака": "at", "море": "more", "хлеб": "living", "окно": "break",
        "вода": "drink", "право": "really", "он": "it", "сегодня": "now",
        "здесь": "now", "почему": "so", "большой": "one", "в": "to", "на": "to",
        "из": "of", "это": "it", "у": "at",
    }
    # the M11 ladder words are unaffected: rank 0 both ways
    for ru, en in (("чай", "tea"), ("друг", "friend"), ("семья", "family")):
        assert _ru_en_pick(ru) == en and table.candidates_by_en[en][0] == ru


@pytest.mark.parametrize("source, route, text, ciphertext", [
    ("en", "ru", "the children are at the table and the people made the food",
     "ghbxfcnbtht,znrbfhdghbxfcnbtcnjkbghbxfcnbtyfwbzcltkfyysqghbxfcnbtcnjk"),
    ("ru", "en", "собака море хлеб окно вода стол час право вопрос конец свет земля "
     "он сегодня здесь почему большой",
     "atmorelivingbreakdrinkfoodhourreallybusinesswayworldworlditnownowsoone"),
])
def test_rank0_limitation_messages_still_round_trip(
    source: str, route: str, text: str, ciphertext: str
) -> None:
    """The reviewer's messages: the hop choices are poor but the cipher is correct."""
    result = encode(text, source_language=source, segments=[{"length": len(text), "route": route}])
    assert result.ciphertext == ciphertext and result.leakage == 0
    assert decode(result.ciphertext, result.key) == text
