import pytest

from keypath.errors import LayoutError
from keypath.layouts import zh_daqian

CIPHERTEXT_ALPHABET = set("abcdefghijklmnopqrstuvwxyz0123456789,.;/-")

# The full canonical table from docs/06 §3 — all 41 keys.
SPEC_SYMBOLS = {
    "ㄅ": "1", "ㄆ": "q", "ㄇ": "a", "ㄈ": "z",
    "ㄉ": "2", "ㄊ": "w", "ㄋ": "s", "ㄌ": "x",
    "ㄍ": "e", "ㄎ": "d", "ㄏ": "c",
    "ㄐ": "r", "ㄑ": "f", "ㄒ": "v",
    "ㄓ": "5", "ㄔ": "t", "ㄕ": "g", "ㄖ": "b",
    "ㄗ": "y", "ㄘ": "h", "ㄙ": "n",
    "ㄧ": "u", "ㄨ": "j", "ㄩ": "m",
    "ㄚ": "8", "ㄛ": "i", "ㄜ": "k", "ㄝ": ",",
    "ㄞ": "9", "ㄟ": "o", "ㄠ": "l", "ㄡ": ".",
    "ㄢ": "0", "ㄣ": "p", "ㄤ": ";", "ㄥ": "/", "ㄦ": "-",
}
SPEC_TONES = {"ˊ": "6", "ˇ": "3", "ˋ": "4", "˙": "7"}


def test_all_41_keys_match_spec() -> None:
    assert zh_daqian.symbol_to_key() == SPEC_SYMBOLS
    assert zh_daqian.tone_to_key() == SPEC_TONES


def test_keys_are_bijective_and_in_alphabet() -> None:
    all_keys = list(SPEC_SYMBOLS.values()) + list(SPEC_TONES.values())
    assert len(all_keys) == 41
    assert len(set(all_keys)) == 41
    assert set(all_keys) <= CIPHERTEXT_ALPHABET


@pytest.mark.parametrize(
    ("reading", "keys"),
    [
        ("ㄋㄧˇ", "su3"),
        ("ㄏㄠˇ", "cl3"),
        ("ㄓˊ", "56"),
        ("ㄨˋ", "j4"),
        ("ㄒㄩㄝˊ", "vm,6"),
        ("ㄨˊ", "j6"),
        ("ㄙㄨㄛˇ", "nji3"),
        ("ㄅㄨˋ", "1j4"),
        ("ㄋㄥˊ", "s/6"),
        ("ㄙㄢ", "n0"),      # tone 1: no terminator
        ("ㄉㄜ˙", "2k7"),    # neutral tone
        ("ㄦ", "-"),         # single-final syllable
    ],
)
def test_keys_for_reading_and_back(reading: str, keys: str) -> None:
    assert zh_daqian.keys_for_reading(reading) == keys
    assert zh_daqian.reading_for_keys(keys) == reading


@pytest.mark.parametrize(
    "bad",
    [
        "",         # empty
        "3",        # bare tone, no symbols
        "3su",      # tone at start
        "s3u",      # tone in the middle
        "su36",     # two tones
        "su^",      # unknown key
        "SU3",      # uppercase is not in the ciphertext alphabet
        "su 3",     # space is not a key
    ],
)
def test_reading_for_keys_rejects_malformed(bad: str) -> None:
    with pytest.raises(LayoutError):
        zh_daqian.reading_for_keys(bad)


def test_keys_for_reading_rejects_unknown_symbol() -> None:
    with pytest.raises(LayoutError):
        zh_daqian.keys_for_reading("ㄋxˇ")
