import pytest

from keypath.errors import LayoutError
from keypath.layouts import en_identity


def test_identity_roundtrip() -> None:
    for word in ("hello", "a", "zyzzyva"):
        assert en_identity.keys_for_word(word) == word
        assert en_identity.word_for_keys(word) == word


@pytest.mark.parametrize("bad", ["", "Hello", "he llo", "he-llo", "héllo", "123"])
def test_rejects_non_lowercase_words(bad: str) -> None:
    with pytest.raises(LayoutError):
        en_identity.keys_for_word(bad)
    with pytest.raises(LayoutError):
        en_identity.word_for_keys(bad)
