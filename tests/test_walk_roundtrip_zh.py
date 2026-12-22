"""The sacred invariant: decode(encode(P, K), K) == P after normalization,
over ≥50 zh phrases covering docs/06 §9's required classes."""
import pytest

from keypath.errors import DecodeError, TableMismatchError
from keypath.normalize import normalize
from keypath.tables import zh_phrases
from keypath.walk import decode, encode

# Curated phrases covering the required test classes.
CURATED = [
    # golden / basic
    "你好", "植物學", "無所不能", "謝謝", "對不起", "中文",
    # heteronym contexts (好, 長, 行 read differently by phrase)
    "好人", "好奇", "愛好", "長大", "長度", "校長", "銀行", "行動", "行人",
    # homophone-heavy shì syllable
    "是不是", "事情", "市場", "世界", "士兵", "式樣",
    # tone-1 terminated units followed immediately by another unit
    "醫生", "三民主義", "星期", "今天", "天氣", "公司", "咖啡", "香蕉",
    # neutral tone
    "我們", "你們", "朋友", "先生",
    # longer phrases
    "中華民國", "電腦", "輸入法", "注音符號", "臺灣", "圖書館",
]

# OOV / mixed content: must round-trip via tier-3 literals.
OOV_CASES = [
    "你好abc",
    "abc",
    "價格是100",
    "你好 世界",       # ASCII space is outside the zh set -> literal
    "hello你好world",
    "①②③",
    "",                # empty message
]


def corpus() -> list[str]:
    """CURATED plus the most frequent phrases from the committed table,
    deterministically selected, to exceed 50 total."""
    table = zh_phrases()
    top = sorted(
        table.freq_by_word.items(), key=lambda kv: (-kv[1], kv[0])
    )[:40]
    phrases = CURATED + [w for w, _ in top if w not in CURATED]
    assert len(phrases) >= 50
    return phrases


@pytest.mark.parametrize("plaintext", corpus())
def test_roundtrip(plaintext: str) -> None:
    result = encode(plaintext, source_language="zh")
    assert decode(result.ciphertext, result.key) == normalize(plaintext, "zh")


@pytest.mark.parametrize("plaintext", OOV_CASES)
def test_roundtrip_oov_tier3(plaintext: str) -> None:
    result = encode(plaintext, source_language="zh")
    assert decode(result.ciphertext, result.key) == normalize(plaintext, "zh")


def test_pure_zh_has_zero_leakage() -> None:
    assert encode("你好", source_language="zh").leakage == 0.0


def test_oov_leaks_into_key() -> None:
    result = encode("你好abc", source_language="zh")
    assert result.leakage == pytest.approx(3 / 5)


def test_ciphertext_alphabet() -> None:
    alphabet = set("abcdefghijklmnopqrstuvwxyz0123456789,.;/-")
    for plaintext in CURATED:
        assert set(encode(plaintext, source_language="zh").ciphertext) <= alphabet


def test_heteronym_explicit_readings_roundtrip() -> None:
    # 好 hǎo vs hào: distinct ciphertexts, both decode back to 好.
    hao3 = encode("好", source_language="zh", readings=["ㄏㄠˇ"])
    hao4 = encode("好", source_language="zh", readings=["ㄏㄠˋ"])
    assert hao3.ciphertext == "cl3"
    assert hao4.ciphertext == "cl4"
    assert decode(hao3.ciphertext, hao3.key) == "好"
    assert decode(hao4.ciphertext, hao4.key) == "好"


def test_tone1_boundary_lens() -> None:
    # 醫生: ㄧ (tone 1, no terminator) then ㄕㄥ (also tone 1)
    result = encode("醫生", source_language="zh")
    lens = [u["len"] for s in result.key["segments"] for w in s["words"] for u in w.get("units", [])]
    assert result.ciphertext == "ug/"
    assert lens == [1, 2]


def test_decode_rejects_wrong_tables_hash() -> None:
    result = encode("你好", source_language="zh")
    bad = dict(result.key, tables_sha256="0" * 64)
    with pytest.raises(TableMismatchError):
        decode(result.ciphertext, bad)


def test_decode_rejects_leftover_ciphertext() -> None:
    result = encode("你好", source_language="zh")
    with pytest.raises(DecodeError):
        decode(result.ciphertext + "j4", result.key)


def test_decode_rejects_truncated_ciphertext() -> None:
    result = encode("你好", source_language="zh")
    with pytest.raises(DecodeError):
        decode(result.ciphertext[:-1], result.key)


def test_decode_rejects_malformed_unit() -> None:
    result = encode("你好", source_language="zh")
    # corrupt first unit into a shape-invalid chunk (tone first)
    with pytest.raises(DecodeError):
        decode("3sucl3", result.key)


def test_encode_rejects_lone_surrogates() -> None:
    from keypath.errors import EncodeError

    with pytest.raises(EncodeError):
        encode("\udcff你好", source_language="zh")


def test_decode_rejects_surrogate_literal_in_key() -> None:
    result = encode("你好abc", source_language="zh")
    for word in result.key["segments"][0]["words"]:
        if "literal" in word:
            word["literal"]["text"] = "\udcff"
    with pytest.raises(DecodeError):
        decode(result.ciphertext, result.key)


def test_decode_rejects_out_of_range_homophone_index() -> None:
    result = encode("你好", source_language="zh")
    bad = result.key
    bad["segments"][0]["words"][0]["units"][0]["homophone_index"] = 10**9
    with pytest.raises(DecodeError):
        decode(result.ciphertext, bad)


def test_encode_rejects_a_hint_with_lone_surrogates() -> None:
    """A key must stay a writable UTF-8 JSON document: the hint is checked like the plaintext (M12 final
    review)."""
    from keypath.errors import EncodeError

    with pytest.raises(EncodeError, match="hint is not valid Unicode"):
        encode("你好", source_language="zh", hint="\udcff")
    with pytest.raises(EncodeError, match="hint is not valid Unicode"):
        encode("你好", source_language="zh",
               segments=[{"length": 1, "route": "zh"},
                         {"length": 1, "route": "zh", "hint": "a\udcffb"}])
    ok = encode("你好", source_language="zh", hint="ヒント")
    assert ok.key["segments"][0]["hint"] == "ヒント"
