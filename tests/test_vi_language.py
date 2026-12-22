"""M15 (docs/10 §3.2): the vi language's text rules.

- Normalization: NFC, then lowercase (vi joins en, es and ru), then
  space-run collapse; idempotent over the vi fixtures.
- A vi word is a maximal run of the 93 letters: `a`-`z` plus the 67
  precomposed non-ASCII letters of §3.2; every other character is a
  separator (a tier-3 literal on every surface).
- The tokenizer is the regex tokenizer over that word class.
- vi is SPACED.

The (vi, vi_telex) surface and the language's registry entry land
together (a language's default layout is its first registered surface,
keypath.registry.check_registry); these tests need neither.
"""
from __future__ import annotations

import unicodedata
from pathlib import Path

import pytest

from keypath.normalize import LOWERCASE_LANGUAGES, normalize
from keypath.surfaces import vi
from keypath.surfaces.base import SPACED, is_spaced

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "10-v3-spec.md"
TONES = ("\u0301", "\u0300", "\u0309", "\u0303", "\u0323")  # sắc huyền hỏi ngã nặng
VOWELS = "aăâeêioôơuưy"

# §3.2's normalization fixtures (idempotence is asserted over all of them)
FIXTURES = (
    "việt nam",
    "VIỆT NAM",
    "Việt   Nam",
    "vie\u0323\u0302t",          # decomposed, marks in canonical order
    "vie\u0302\u0323t",          # decomposed, marks in the other order
    "ĐƯỜNG  PHỐ",
    "Chúc mừng năm mới!",
    "tôi có gì",
    "the cat sat on the mat",
    "xoong is of",
    "Hòa / hoà, THỦY / thuỷ",
    "x\u0301 ç Ñ 123",
)


def test_the_67_non_ascii_letters_are_the_spec_list() -> None:
    spec = SPEC.read_text(encoding="utf-8")
    section = spec.split("### 3.2 Languages vi and el", 1)[1].split("### 3.3", 1)[0]
    listed = " ".join(section.split("plus the 67\n  non-ASCII letters `", 1)[1]
                      .split("`;", 1)[0].split())
    assert listed.replace(" ", "") == vi.NON_ASCII_LETTERS
    assert len(vi.NON_ASCII_LETTERS) == len(set(vi.NON_ASCII_LETTERS)) == 67
    assert len(vi.LETTERS) == 93 and vi.LETTERS >= set("abcdefghijklmnopqrstuvwxyz")


def test_the_67_letters_are_every_toned_vowel_the_modified_vowels_and_d_bar() -> None:
    """12 vowels x 5 tones, the six modified vowels untoned, and đ: each one
    precomposed (NFC is a single code point) and lowercase."""
    toned = {unicodedata.normalize("NFC", v + t) for v in VOWELS for t in TONES}
    expected = toned | set("ăâêôơư") | {"đ"}
    assert set(vi.NON_ASCII_LETTERS) == expected
    for letter in vi.LETTERS:
        assert len(letter) == 1 and unicodedata.is_normalized("NFC", letter)
        assert letter.lower() == letter
        assert normalize(letter.upper(), "vi") == letter  # its capital normalizes to it


def test_word_class_is_exactly_the_93_letters() -> None:
    """Over every code point: a one-character word iff one of the 93."""
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        ch = chr(cp)
        assert vi.is_word(ch) is (ch in vi.LETTERS), hex(cp)
    assert not vi.is_word("")


def test_tokenize_splits_on_everything_else() -> None:
    text = normalize("Xin chào, Việt Nam! Đường-phố 2024 x\u0301", "vi")
    assert text == "xin chào, việt nam! đường-phố 2024 x\u0301"
    assert vi.tokenize(text) == [
        ("word", "xin"), ("sep", " "), ("word", "chào"), ("sep", ", "), ("word", "việt"),
        ("sep", " "), ("word", "nam"), ("sep", "! "), ("word", "đường"), ("sep", "-"),
        ("word", "phố"), ("sep", " 2024 "), ("word", "x"), ("sep", "\u0301"),
    ]
    assert vi.tokenize("the cat") == [("word", "the"), ("sep", " "), ("word", "cat")]
    assert vi.tokenize("") == []


def test_normalization_lowercases_composes_and_collapses() -> None:
    assert normalize("VIỆT NAM", "vi") == "việt nam"
    assert normalize("vie\u0323\u0302t", "vi") == "việt" == normalize("vie\u0302\u0323t", "vi")
    assert normalize("ĐƯỜNG  PHỐ", "vi") == "đường phố"
    assert normalize("Hòa / hoà", "vi") == "hòa / hoà"  # placement is kept, never moved


@pytest.mark.parametrize("text", FIXTURES)
def test_normalization_is_idempotent(text: str) -> None:
    """docs/10 §3.2: normalize(normalize(x)) == normalize(x) over the vi
    fixtures (el's join at M17)."""
    once = normalize(text, "vi")
    assert normalize(once, "vi") == once
    assert unicodedata.is_normalized("NFC", once)


def test_vi_is_spaced_and_lowercased() -> None:
    assert "vi" in SPACED and is_spaced("vi")
    assert "vi" in LOWERCASE_LANGUAGES
    assert vi.LANGUAGE.code == "vi"
    assert vi.LANGUAGE.default_layout == "vi_telex"  # docs/10 §1.3
    assert vi.LANGUAGE.spaced and vi.LANGUAGE.lowercase
    assert vi.LANGUAGE.tokenize is vi.tokenize
