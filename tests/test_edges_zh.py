import pytest

from keypath.edges.zh_homophone import ZhHomophoneEdge
from keypath.edges.zh_keystroke import ZhKeystrokeEdge
from keypath.errors import LayoutError


@pytest.fixture(scope="module")
def homophone() -> ZhHomophoneEdge:
    return ZhHomophoneEdge()


@pytest.fixture(scope="module")
def keystroke() -> ZhKeystrokeEdge:
    return ZhKeystrokeEdge()


def test_homophone_backward_is_canonically_ordered(homophone: ZhHomophoneEdge) -> None:
    # 你 is by far the most frequent ㄋㄧˇ character: index 0.
    cands = homophone.backward("ㄋㄧˇ")
    assert cands[0] == "你"
    assert len(cands) > 5
    assert len(cands) == len(set(cands))


def test_homophone_heavy_syllable_shi(homophone: ZhHomophoneEdge) -> None:
    cands = homophone.backward("ㄕˋ")  # shì: 是/事/市/世/…
    for c in "是事市世士式視":
        assert c in cands
    assert cands[0] == "是"


def test_homophone_forward_heteronym_file_order(homophone: ZhHomophoneEdge) -> None:
    assert homophone.forward("好") == ("ㄏㄠˇ", "ㄏㄠˋ")
    readings_chang = homophone.forward("長")
    assert set(readings_chang) >= {"ㄓㄤˇ", "ㄔㄤˊ"}


def test_homophone_unknown(homophone: ZhHomophoneEdge) -> None:
    assert homophone.forward("q") == ()
    assert homophone.backward("ㄅㄅㄅ") == ()


def test_ordering_invariant_freq_desc_tie_codepoint(homophone: ZhHomophoneEdge) -> None:
    # spot-check several syllables against the normative sort rule
    from keypath.tables import tables_dir, zh_chars

    table = zh_chars()
    freq = {}
    with open(tables_dir() / "zh_chars.tsv", encoding="utf-8") as f:
        next(f)
        for line in f:
            c, _r, fq = line.rstrip("\n").split("\t")
            freq[c] = int(fq)
    for reading in ("ㄕˋ", "ㄧˋ", "ㄐㄧˋ", "ㄋㄧˇ"):
        cands = table.candidates_by_reading[reading]
        keys = [(-freq[c], c) for c in cands]
        assert keys == sorted(keys), f"ordering violated for {reading}"


def test_keystroke_edge_roundtrip(keystroke: ZhKeystrokeEdge) -> None:
    assert keystroke.forward("ㄋㄧˇ") == ("su3",)
    assert keystroke.backward("su3") == ("ㄋㄧˇ",)


def test_keystroke_backward_requires_real_syllable(keystroke: ZhKeystrokeEdge) -> None:
    # "m3" is shape-valid (ㄩˇ)… ㄩˇ exists (雨? no — 雨 is ㄩˇ). Use a truly
    # impossible syllable: ㄅㄆ (two initials) is shape-parsable but absent
    # from the reading table.
    with pytest.raises(LayoutError):
        keystroke.backward("1q")  # ㄅㄆ: not a real syllable
