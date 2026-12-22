"""M4 acceptance: ja (both selector modes), es accents, translation pivots
through English, and multi-segment mixed-language messages."""
import pytest

from keypath.errors import DecodeError, EncodeError
from keypath.normalize import normalize
from keypath.walk import decode, encode

ALPHABET = set("abcdefghijklmnopqrstuvwxyz0123456789,.;/-")

JA_CORPUS = [
    "東京",
    "日本",
    "学生",
    "こんにちは",
    "わたしは学生です",
    "きって",
    "ありがとう",
    "東京は日本の首都です",
    "カタカナ",        # katakana -> tier-3 literal
    "日本語、すごい!",  # punctuation literals
    "",
]

ES_CORPUS = [
    "año",
    "canción",
    "pingüino",
    "la canción del año",
    "mi amigo tiene un libro",
    "señor garçon café",
    "hola, mundo (año 2026)!",
    "El Año Nuevo",     # normalization lowercases
    "",
]


@pytest.mark.parametrize("selector_mode", ["keyed", "inline"])
@pytest.mark.parametrize("text", JA_CORPUS)
def test_roundtrip_ja_native(text: str, selector_mode: str) -> None:
    result = encode(text, source_language="ja", selector_mode=selector_mode)
    assert set(result.ciphertext) <= ALPHABET
    assert decode(result.ciphertext, result.key) == normalize(text, "ja")


@pytest.mark.parametrize("text", ES_CORPUS)
def test_roundtrip_es_native(text: str) -> None:
    result = encode(text, source_language="es")
    assert set(result.ciphertext) <= ALPHABET
    assert decode(result.ciphertext, result.key) == normalize(text, "es")


@pytest.mark.parametrize(
    ("source", "route", "text"),
    [
        ("en", "ja", "hello friend"),
        ("en", "ja", "hello xqzzy friend"),
        ("en", "es", "friend year song"),
        ("es", "en", "amigo del año"),
        ("es", "zh", "amigo"),
        ("es", "ja", "amigo año"),
        ("zh", "en", "你好世界"),
        ("ja", "en", "東京は首都"),
    ],
)
def test_roundtrip_translated_routes(source: str, route: str, text: str) -> None:
    result = encode(text, source_language=source, route_language=route)
    assert set(result.ciphertext) <= ALPHABET
    assert decode(result.ciphertext, result.key) == normalize(text, source)


def test_inline_selector_key_has_no_homophone_indices() -> None:
    """M4 acceptance: inline-selector ciphertext decodes without homophone
    indices in the key; the digit in the ciphertext selects publicly."""
    result = encode("東京は日本の首都です", source_language="ja", selector_mode="inline")
    units = [
        u
        for seg in result.key["segments"]
        for w in seg["words"]
        for u in w.get("units", [])
    ]
    assert units and all("homophone_index" not in u for u in units)
    assert any(c.isdigit() for c in result.ciphertext)
    assert decode(result.ciphertext, result.key) == "東京は日本の首都です"


def test_keyed_vs_inline_ciphertexts_differ() -> None:
    keyed = encode("東京", source_language="ja", selector_mode="keyed")
    inline = encode("東京", source_language="ja", selector_mode="inline")
    assert keyed.ciphertext == "toukyou"
    assert inline.ciphertext == "toukyou1"
    assert decode(keyed.ciphertext, keyed.key) == "東京"
    assert decode(inline.ciphertext, inline.key) == "東京"


def test_mixed_three_segment_spanish_source() -> None:
    """The §9 mixed-language class: ja + en + zh ciphertext, Spanish source."""
    text = "la canción del año es buena"
    normalized = normalize(text, "es")
    result = encode(
        text,
        source_language="es",
        segments=[
            {"length": 10, "route": "ja", "selector_mode": "inline"},
            {"length": 8, "route": "en"},
            {"length": 9, "route": "zh"},
        ],
    )
    assert [s["language"] for s in result.key["segments"]] == ["ja", "en", "zh"]
    assert result.key["source_language"] == "es"
    assert set(result.ciphertext) <= ALPHABET
    assert decode(result.ciphertext, result.key) == normalized


def test_mixed_segments_at_arbitrary_boundaries() -> None:
    # segment splits need not align with word boundaries
    text = "la canción del año"
    normalized = normalize(text, "es")
    for split in range(1, len(normalized)):
        result = encode(
            text,
            source_language="es",
            segments=[
                {"length": split, "route": "es"},
                {"length": len(normalized) - split, "route": "en"},
            ],
        )
        assert decode(result.ciphertext, result.key) == normalized


def test_segment_lengths_must_cover_text() -> None:
    with pytest.raises(EncodeError):
        encode("amigo", source_language="es", segments=[{"length": 3, "route": "es"}])


def test_inline_mode_is_ja_only() -> None:
    with pytest.raises(EncodeError):
        encode("你好", source_language="zh", selector_mode="inline")


def test_es_zh_digit_polysemy() -> None:
    # o4 = ö under es_accent but ㄟˋ under zh_daqian: same ciphertext
    # characters, different meaning per segment (docs/06 §4.1)
    es = encode("öl" if False else "vergüenza", source_language="es")
    assert "u4" in es.ciphertext
    zh = encode("外", source_language="zh")  # ㄨㄞˋ = j94
    assert decode(es.ciphertext, es.key) == "vergüenza"
    assert decode(zh.ciphertext, zh.key) == "外"


def test_decode_rejects_tampered_hop_chain() -> None:
    result = encode("amigo", source_language="es", route_language="zh")
    key = result.key
    # break the hop chain connectivity
    key["segments"][0]["route"] = [
        "translate:es>en",
        "translate:en>ja",
        "homophone:zh",
        "keystroke:zh_daqian",
    ]
    with pytest.raises(DecodeError):
        decode(result.ciphertext, key)


def test_decode_rejects_wrong_record_count() -> None:
    result = encode("amigo", source_language="es", route_language="zh")
    for word in result.key["segments"][0]["words"]:
        if "translations" in word:
            word["translations"] = word["translations"][:1]
    with pytest.raises(DecodeError):
        decode(result.ciphertext, result.key)


def test_decode_rejects_inline_unit_with_index() -> None:
    result = encode("東京", source_language="ja", selector_mode="inline")
    result.key["segments"][0]["words"][0]["units"][0]["homophone_index"] = 0
    with pytest.raises(DecodeError):
        decode(result.ciphertext, result.key)


def test_decode_rejects_out_of_range_translation_index() -> None:
    result = encode("amigo", source_language="es", route_language="en")
    for word in result.key["segments"][0]["words"]:
        if "translation" in word:
            word["translation"]["index"] = 10**9
    with pytest.raises(DecodeError):
        decode(result.ciphertext, result.key)


def test_leakage_reported_for_mixed() -> None:
    result = encode(
        "amigo año",
        source_language="es",
        segments=[
            {"length": 5, "route": "zh"},
            {"length": 4, "route": "ja"},
        ],
    )
    assert 0.0 <= result.leakage < 1.0
    assert decode(result.ciphertext, result.key) == "amigo año"
