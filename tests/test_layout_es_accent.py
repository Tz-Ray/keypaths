import pytest

from keypath.errors import LayoutError
from keypath.layouts import es_accent
from keypath.tables import es_accent as es_table


@pytest.mark.parametrize(
    ("word", "keys"),
    [
        ("año", "an1o"),
        ("canción", "cancio1n"),
        ("pingüino", "pingu4ino"),   # ü = u4 (docs/06 §9)
        ("café", "cafe1"),
        ("garçon", "garc1on"),
        ("hola", "hola"),
    ],
)
def test_accent_goldens(word: str, keys: str) -> None:
    assert es_accent.keys_for_word(word) == keys
    assert es_accent.word_for_keys(keys) == word


def test_full_variant_table_roundtrips() -> None:
    for base, digit, variant in es_table().rows:
        assert es_accent.keys_for_word(variant) == base + digit
        assert es_accent.word_for_keys(base + digit) == variant


@pytest.mark.parametrize("bad", ["", "1abc", "a11", "b1", "a7", "Hola", "ni-o"])
def test_rejects_malformed_keys(bad: str) -> None:
    with pytest.raises(LayoutError):
        es_accent.word_for_keys(bad)


def test_rejects_untypable_word() -> None:
    with pytest.raises(LayoutError):
        es_accent.keys_for_word("naïve+")
