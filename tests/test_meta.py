"""The meta of pack II (docs/10 §10 M18 "The meta"): challenge 12's key is
the material of 07–11, and any four of the five feeders plus the meta hint
fix it.

The documented rule
-------------------
Each feeder answer (the plaintext of challenges 07, 08, 09, 10 and 11)
holds exactly one number word, and its value is the feeder's slot. A
number word is, after NFC and casefolding:

- a Chinese numeral character, anywhere in the text: 零〇一二兩三四五六七八九十百千萬億;
- a whole alphabetic word (a maximal run of letters) that is a Vietnamese
  number word (không một mốt hai ba bốn tư năm lăm sáu bảy bẩy tám chín
  mười mươi trăm nghìn ngàn triệu linh lẻ) or an English one (zero to
  twelve, twenty, thirty, fifty, hundred, thousand, million, dozen, first,
  second, third, once, twice, half, nought, nil).

Every vocabulary is applied to every plaintext, whatever its language.

The slots: five, one per feeder in order 07, 08, 09, 10, 11, each with the
alphabet of the ten digits `0`–`9` and length 1. The material is the five
slot values in that order. Read as numbers, they are the 0-based
candidate ranks (a key's `homophone_index`) of challenge 12's five 2-key
units on `zh_quick`, which is exactly what 12's key records.

The pinned predicate
--------------------
A list derived from a named `tables/` file, with no new package: the
material is accepted iff every rank is inside its unit's Quick list and
the five characters it picks spell a word of column 1 of
`tables/zh_phrases.tsv`, pinned by its sha256 (the v2.5 edition's line in
`tables/VERSIONS.md`). The five lists are the registry's `zh_quick`
surface, which derives them from `tables/zh_cangjie.tsv` (also pinned).

For each feeder f the test blanks f's slot, enumerates every value of its
alphabet and length, and asserts the predicate accepts exactly one
completion, the true material. Challenge 12's solve path quotes
`report()` verbatim; run this file (`.venv/bin/python tests/test_meta.py`)
to print it.
"""
from __future__ import annotations

import hashlib
import itertools
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from typing import Iterator

import challenge_checks as cc
from keypath import registry

FEEDERS = (7, 8, 9, 10, 11)
META = cc.puzzle_dir("challenge-12")

# The rule's number vocabularies (the module docstring lists them).
ZH_NUMERALS: dict[str, int] = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6,
    "七": 7, "八": 8, "九": 9, "十": 10, "百": 100, "千": 1_000, "萬": 10_000,
    "億": 100_000_000,
}
VI_NUMBERS: dict[str, int] = {
    "không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5,
    "lăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9, "mười": 10, "mươi": 10,
    "trăm": 100, "nghìn": 1_000, "ngàn": 1_000, "triệu": 1_000_000, "linh": 0, "lẻ": 0,
}
EN_NUMBERS: dict[str, float] = {
    **{word: value for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split())},
    "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100, "thousand": 1_000,
    "million": 1_000_000, "dozen": 12, "first": 1, "second": 2, "third": 3, "once": 1,
    "twice": 2, "half": 0.5, "nought": 0, "nil": 0,
}

DIGITS = tuple("0123456789")


@dataclass(frozen=True)
class Slot:
    """One feeder's contribution: a fixed-length string over a finite
    alphabet."""

    feeder: int
    alphabet: tuple[str, ...]
    length: int

    def values(self) -> Iterator[str]:
        """Every value of the slot's alphabet and length, in order."""
        for symbols in itertools.product(self.alphabet, repeat=self.length):
            yield "".join(symbols)


SLOTS = tuple(Slot(feeder, DIGITS, 1) for feeder in FEEDERS)
MATERIAL = ("0", "1", "9", "2", "5")

PREDICATE_TABLE = "zh_phrases.tsv"
PREDICATE_SHA256 = "856c26918c8b39d51733ec906fc6c585b6a8ba2baa8d141c086ad98f3e8a2efe"
QUICK_TABLE = "zh_cangjie.tsv"
UNIT_KEYS = 2  # the card: five characters, two keys each


def label(feeder: int) -> str:
    return f"#{feeder:02d}"


def number_words(text: str) -> list[tuple[str, float]]:
    """The rule's number words of `text`, in text order, with their values."""
    text = unicodedata.normalize("NFC", text).casefold()
    hits: list[tuple[int, str, float]] = [
        (i, char, ZH_NUMERALS[char]) for i, char in enumerate(text) if char in ZH_NUMERALS]
    for match in re.finditer(r"[^\W\d_]+", text):
        word = match.group()
        for vocabulary in (VI_NUMBERS, EN_NUMBERS):
            if word in vocabulary:
                hits.append((match.start(), word, vocabulary[word]))
    return [(word, value) for _i, word, value in sorted(hits, key=lambda hit: hit[0])]


def feeder_plaintext(feeder: int) -> str:
    return cc.read(cc.puzzle_dir(f"challenge-{feeder:02d}"), "plaintext.txt")


def extract() -> tuple[list[tuple[str, float]], tuple[str, ...]]:
    """Each feeder's one number word and the material it gives: the value
    written as a value of the feeder's slot."""
    words: list[tuple[str, float]] = []
    material: list[str] = []
    for slot in SLOTS:
        hits = number_words(feeder_plaintext(slot.feeder))
        assert len(hits) == 1, (label(slot.feeder), hits)
        word, value = hits[0]
        written = str(value)
        assert written in set(slot.values()), (label(slot.feeder), word, value)
        words.append((word, value))
        material.append(written)
    return words, tuple(material)


def table_sha256(name: str) -> str:
    return hashlib.sha256((cc.ROOT / "tables" / name).read_bytes()).hexdigest()


@cache
def predicate_words() -> frozenset[str]:
    """Column 1 of the pinned table."""
    assert table_sha256(PREDICATE_TABLE) == PREDICATE_SHA256
    return cc.phrase_words()


@cache
def meta_units() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Challenge 12's ciphertext cut into 2-key units, each with its Quick
    list."""
    ciphertext = cc.read(META, "ciphertext.txt")
    surface = registry.surface("zh", "zh_quick")
    assert surface is not None
    chunks = [ciphertext[i:i + UNIT_KEYS] for i in range(0, len(ciphertext), UNIT_KEYS)]
    return tuple((chunk, tuple(surface.unit_candidates(chunk, "keyed").candidates))
                 for chunk in chunks)


def picks(ranks: tuple[int, ...]) -> str | None:
    """The characters the ranks pick, or None when a rank is off its list."""
    lists = [candidates for _chunk, candidates in meta_units()]
    if len(ranks) != len(lists) or not all(0 <= r < len(lst) for r, lst in zip(ranks, lists)):
        return None
    return "".join(lst[r] for r, lst in zip(ranks, lists))


def accepts(material: tuple[str, ...]) -> bool:
    """The pinned predicate."""
    word = picks(tuple(int(value) for value in material))
    return word is not None and word in predicate_words()


def completions(material: tuple[str, ...], blanks: tuple[int, ...]) -> list[tuple[str, ...]]:
    """Every accepted material that keeps `material` outside the blanked
    slots (indices into SLOTS) and tries every value of each blanked slot."""
    found: list[tuple[str, ...]] = []
    for values in itertools.product(*(list(SLOTS[b].values()) for b in blanks)):
        trial = list(material)
        for b, value in zip(blanks, values):
            trial[b] = value
        if accepts(tuple(trial)):
            found.append(tuple(trial))
    return found


def no_feeder_words() -> list[str]:
    """Every word the predicate accepts over the whole Quick lists, with no
    feeder at all: the 5-character words of the table whose characters
    each sit in their unit's list."""
    lists = [set(candidates) for _chunk, candidates in meta_units()]
    return sorted(word for word in predicate_words()
                  if len(word) == len(lists) and all(c in lst for c, lst in zip(word, lists)))


def as_list(material: tuple[str, ...]) -> str:
    return "[" + ", ".join(material) + "]"


def report() -> str:
    """What the meta test finds, as challenge 12's solve path quotes it."""
    words, material = extract()
    chunks = [chunk for chunk, _ in meta_units()]
    sizes = [len(candidates) for _, candidates in meta_units()]
    lines = [
        f"predicate: the five picks spell a word of tables/{PREDICATE_TABLE}, column 1",
        f"  sha256 {PREDICATE_SHA256}",
        f"#12 on zh_quick: {' '.join(chunks)}, list sizes {sizes}",
        "slots: " + ", ".join(label(s.feeder) for s in SLOTS) + ", each one digit 0-9",
        "number words: " + ", ".join(f"{label(s.feeder)} [{word} {value}]"
                                     for s, (word, value) in zip(SLOTS, words)),
        f"material {as_list(material)} picks {picks(tuple(map(int, material)))}: "
        + ("accepted" if accepts(material) else "rejected"),
    ]
    for f, slot in enumerate(SLOTS):
        found = completions(material, (f,))
        shown = ", ".join(f"{done[f]} → {picks(tuple(map(int, done)))}" for done in found)
        lines.append(f"blank {label(slot.feeder)}, try 0-9: {len(found)} accepted, {shown}")
    pairs = [len(completions(material, pair)) for pair in itertools.combinations(range(5), 2)]
    lines.append(f"two blanks, try 0-9 each: completions per pair {pairs}")
    total = math.prod(sizes)
    lines.append(f"no feeder, whole lists ({total:,} picks): accepted {no_feeder_words()}")
    return "\n".join(lines) + "\n"


# ================================================================ the tests

def test_the_predicate_is_pinned() -> None:
    """A list derived from a named tables/ file: its sha256 is recorded
    here and is the edition's pin in tables/VERSIONS.md; so is the table
    the Quick lists derive from."""
    versions = (cc.ROOT / "tables" / "VERSIONS.md").read_text(encoding="utf-8")
    assert table_sha256(PREDICATE_TABLE) == PREDICATE_SHA256
    assert f"- {PREDICATE_TABLE}: {PREDICATE_SHA256}\n" in versions
    assert f"- {QUICK_TABLE}: {table_sha256(QUICK_TABLE)}\n" in versions
    surface = registry.surface("zh", "zh_quick")
    assert surface is not None and QUICK_TABLE in surface.tables
    assert "他鄉遇故知" in predicate_words()


def test_each_feeder_holds_exactly_one_number_word() -> None:
    words, material = extract()
    assert words == [("零", 0), ("một", 1), ("九", 9), ("二", 2), ("five", 5)]
    assert material == MATERIAL
    for slot, value in zip(SLOTS, material):
        assert len(value) == slot.length and set(value) <= set(slot.alphabet)
        assert len(list(slot.values())) == len(slot.alphabet) ** slot.length == 10


def test_the_rule_reads_all_three_vocabularies() -> None:
    """The rule is language-blind, and it would see a second number word."""
    assert number_words("hai con mèo và một con chó") == [("hai", 2), ("một", 1)]
    assert number_words("Five past twelve") == [("five", 5), ("twelve", 12)]
    assert number_words("三人行必有我師") == [("三", 3)]
    assert number_words("bạn hỏi in the long run") == []
    assert number_words("fivefold") == []  # whole words only


def test_the_material_is_twelves_key() -> None:
    """The five values are the ranks 12's key records, unit by unit, on
    the five 2-key units of its ciphertext on zh_quick."""
    key = cc.load_key(META)
    [segment] = key["segments"]
    assert (segment["language"], segment["layout"]) == ("zh", "zh_quick")
    units = [unit for word in segment["words"] for unit in word["units"]]
    assert [unit["len"] for unit in units] == [UNIT_KEYS] * 5
    assert tuple(str(unit["homophone_index"]) for unit in units) == MATERIAL
    assert [chunk for chunk, _ in meta_units()] == ["od", "vl", "yb", "jk", "or"]
    assert [len(candidates) for _, candidates in meta_units()] == [39, 33, 73, 24, 74]
    assert all(len(set(c)) == len(c) for _, c in meta_units())


def test_the_true_material_is_accepted() -> None:
    assert picks(tuple(map(int, MATERIAL))) == cc.read(META, "plaintext.txt") == "他鄉遇故知"
    assert accepts(MATERIAL)


def test_any_four_of_five_fix_the_fifth() -> None:
    """docs/10 §10 M18: for each feeder, blank its slot, enumerate every
    value of its alphabet and length, and the predicate accepts exactly
    one completion, the true material."""
    for f, slot in enumerate(SLOTS):
        blanked = MATERIAL[:f] + ("?",) + MATERIAL[f + 1:]
        assert completions(blanked, (f,)) == [MATERIAL], label(slot.feeder)


def test_beyond_the_requirement() -> None:
    """Recorded, not required: any two blanks still leave one completion,
    over all of 0-9^5 only the material is accepted, and with no feeder at
    all the whole Quick lists (166,856,976 picks) hold one table word."""
    for pair in itertools.combinations(range(5), 2):
        assert completions(MATERIAL, pair) == [MATERIAL], pair
    assert completions(MATERIAL, tuple(range(5))) == [MATERIAL]
    assert math.prod(len(c) for _, c in meta_units()) == 166_856_976
    assert no_feeder_words() == ["他鄉遇故知"]


def test_counting_from_one_misses() -> None:
    """#7's 零 fixes the zero-based count: counted from one, 零 names no
    candidate, and shifting every rank by one reads no word."""
    assert picks(tuple(int(v) - 1 for v in MATERIAL)) is None
    assert picks(tuple(int(v) + 1 for v in MATERIAL)) == "保娜端窗佔"
    assert not accepts(tuple(str(int(v) + 1) for v in MATERIAL))


def test_the_report() -> None:
    assert report() == (
        "predicate: the five picks spell a word of tables/zh_phrases.tsv, column 1\n"
        "  sha256 856c26918c8b39d51733ec906fc6c585b6a8ba2baa8d141c086ad98f3e8a2efe\n"
        "#12 on zh_quick: od vl yb jk or, list sizes [39, 33, 73, 24, 74]\n"
        "slots: #07, #08, #09, #10, #11, each one digit 0-9\n"
        "number words: #07 [零 0], #08 [một 1], #09 [九 9], #10 [二 2], #11 [five 5]\n"
        "material [0, 1, 9, 2, 5] picks 他鄉遇故知: accepted\n"
        "blank #07, try 0-9: 1 accepted, 0 → 他鄉遇故知\n"
        "blank #08, try 0-9: 1 accepted, 1 → 他鄉遇故知\n"
        "blank #09, try 0-9: 1 accepted, 9 → 他鄉遇故知\n"
        "blank #10, try 0-9: 1 accepted, 2 → 他鄉遇故知\n"
        "blank #11, try 0-9: 1 accepted, 5 → 他鄉遇故知\n"
        "two blanks, try 0-9 each: completions per pair [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]\n"
        "no feeder, whole lists (166,856,976 picks): accepted ['他鄉遇故知']\n"
    )


def test_the_solve_path_quotes_the_report() -> None:
    """docs/10 §10 M18: the solve path quotes the test's output, in one
    fenced block of its published steps, and gives away no more of 07–11
    than the one number word of each."""
    doc = cc.read(META, "solve-path.md")
    published = cc.published_solve_path(doc)
    assert report() in cc.fenced_blocks(published)
    assert doc.count(report()) == 1
    spoilers = cc.check_spoilers()
    feeders = [p for p in spoilers.load_plaintexts(cc.ROOT, None)
               if p.label in {f"challenge-{n:02d}" for n in FEEDERS}]
    assert len(feeders) == len(FEEDERS)
    assert spoilers.find_leaks(published, feeders, frozenset()) == []


if __name__ == "__main__":
    print(report(), end="")
