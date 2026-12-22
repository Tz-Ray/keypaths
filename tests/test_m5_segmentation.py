"""M5 acceptance: word-level zh encoding via the tsi.csv lattice, explicit
segmentation as keyed information, per-segment knobs, analyze helper."""
import pytest

from keypath.errors import EncodeError
from keypath.surfaces.zh import greedy_segment as _zh_greedy_segment
from keypath.surfaces.zh import lattice_segment as _zh_lattice_segment
from keypath.walk import decode, encode


def word_unit_shape(result) -> list[int]:
    return [
        len(w["units"])
        for s in result.key["segments"]
        for w in s["words"]
        if "units" in w
    ]


def test_acceptance_wusuobuneng_both_ways() -> None:
    """無所不能 encodes both as one word and as 無/所/不能 with distinct
    keys; both round-trip (docs/06 §10 M5)."""
    one = encode("無所不能", source_language="zh")
    multi = encode("無所不能", source_language="zh", zh_words=["無", "所", "不能"])
    assert word_unit_shape(one) == [4]
    assert word_unit_shape(multi) == [1, 1, 2]
    assert one.key != multi.key
    assert decode(one.ciphertext, one.key) == "無所不能"
    assert decode(multi.ciphertext, multi.key) == "無所不能"


def test_lattice_prefers_words_over_chars() -> None:
    assert _zh_lattice_segment("無所不能") == ["無所不能"]
    assert _zh_lattice_segment("今天天氣真好") == ["今天", "天氣", "真好"]


def test_lattice_covers_and_roundtrips() -> None:
    for text in ["長大衣", "我們去圖書館", "植物學家", "你好世界"]:
        seg = _zh_lattice_segment(text)
        assert "".join(seg) == text
        result = encode(text, source_language="zh", zh_segmentation="lattice")
        assert decode(result.ciphertext, result.key) == text


def test_lattice_deterministic() -> None:
    for text in ["今天天氣真好", "無所不能"]:
        assert _zh_lattice_segment(text) == _zh_lattice_segment(text)
        assert _zh_greedy_segment(text) == _zh_greedy_segment(text)


def test_lattice_handles_oov() -> None:
    result = encode("你好abc世界", source_language="zh", zh_segmentation="lattice")
    assert decode(result.ciphertext, result.key) == "你好abc世界"


def test_explicit_words_must_cover_text() -> None:
    with pytest.raises(EncodeError):
        encode("無所不能", source_language="zh", zh_words=["無", "所"])


def test_explicit_words_as_difficulty_knob() -> None:
    # a non-obvious split is legal as long as every word is encodable
    weird = encode("今天天氣真好", source_language="zh",
                   zh_words=["今", "天天", "氣", "真", "好"])
    assert decode(weird.ciphertext, weird.key) == "今天天氣真好"
    assert word_unit_shape(weird) == [1, 2, 1, 1, 1]


def test_hint_field_stored_and_ignored_by_decode() -> None:
    result = encode("你好", source_language="zh", hint="type it like a local")
    assert result.key["segments"][0]["hint"] == "type it like a local"
    assert decode(result.ciphertext, result.key) == "你好"


def test_per_segment_knobs_in_mixed_message() -> None:
    text = "無所不能你好"
    result = encode(
        text,
        source_language="zh",
        segments=[
            {"length": 4, "route": "zh", "zh_words": ["無", "所", "不能"],
             "hint": "part one"},
            {"length": 2, "route": "zh", "zh_segmentation": "lattice"},
        ],
    )
    assert decode(result.ciphertext, result.key) == text
    assert result.key["segments"][0]["hint"] == "part one"
    assert word_unit_shape(result) == [1, 1, 2, 2]
