import pytest

from keypath.errors import LayoutError
from keypath.layouts import ja_romaji
from keypath.tables import skk


@pytest.mark.parametrize(
    ("kana", "romaji"),
    [
        ("とうきょう", "toukyou"),   # long vowels spelled out
        ("きって", "kitte"),         # っ doubles the next consonant
        ("こんにちは", "konnnichiha"),  # ん=nn, so んに = nnni
        ("しゃしん", "shashinn"),
        ("ちゅうい", "chuui"),
        ("つづく", "tsuduku"),       # づ=du (pinned, keeps decode unambiguous)
        ("じかん", "jikann"),
        ("ふじさん", "fujisann"),
        ("おんな", "onnna"),
        ("がっこう", "gakkou"),
        ("を", "wo"),
    ],
)
def test_pinned_conversions_roundtrip(kana: str, romaji: str) -> None:
    assert ja_romaji.kana_to_romaji(kana) == romaji
    assert ja_romaji.romaji_to_kana(romaji) == kana


@pytest.mark.parametrize("bad", ["", "n", "kx", "3abc", "TOUKYOU", "ka ta", "kk"])
def test_romaji_rejects_malformed(bad: str) -> None:
    with pytest.raises(LayoutError):
        ja_romaji.romaji_to_kana(bad)


@pytest.mark.parametrize("bad", ["", "っ", "あっ", "っんあ", "ｱ", "ー", "亜"])
def test_kana_rejects_unsupported(bad: str) -> None:
    with pytest.raises(LayoutError):
        ja_romaji.kana_to_romaji(bad)


def test_every_committed_skk_reading_roundtrips_sampled() -> None:
    # The builder guarantees this for ALL readings; spot-check a stable
    # deterministic sample so the suite stays fast.
    readings = sorted(skk().valid_readings)
    for reading in readings[::50]:
        romaji = ja_romaji.kana_to_romaji(reading)
        assert ja_romaji.romaji_to_kana(romaji) == reading
        assert romaji.islower() and romaji.isalpha()
