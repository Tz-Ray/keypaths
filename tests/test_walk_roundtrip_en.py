"""M3 acceptance: English sentences encode to Chinese-layout ciphertext
and decode back byte-identical post-normalization; OOV via tier 3;
apply(patch, mockmt(x)) == x on the corpus; leakage reported."""
import pytest

from keypath import mockmt
from keypath.normalize import normalize
from keypath.walk import decode, encode

CORPUS = [
    "hello",
    "hello there",
    "hello world",
    "the bank is closed on sunday",
    "i love you",
    "thank you very much",
    "the teacher drinks water",
    "china and taiwan share a language",
    "my friend works at the library",
    "good morning",
    "see you tomorrow",
    "the cat sat on the mat",
    "time is money",
    "knowledge is power",
    "where is the train station",
    "one two three four five",
    "Hello There",              # normalization: lowercase
    "double  spaces   collapse",
    "punctuation, quotes 'and' (parens)!",
    "digits 123 and symbols $%^",
    "xqzzy florble hello",      # OOV words -> tier 3
    "the ubiquitous serendipity of quixotic zephyrs",
    " leading and trailing ",
    "a",
    "",
]

ALPHABET = set("abcdefghijklmnopqrstuvwxyz0123456789,.;/-")


@pytest.mark.parametrize("mode", ["lexicon", "free"])
@pytest.mark.parametrize("text", CORPUS)
def test_roundtrip_en_to_zh(text: str, mode: str) -> None:
    result = encode(text, source_language="en", route_language="zh",
                    translation_mode=mode)
    assert set(result.ciphertext) <= ALPHABET
    assert decode(result.ciphertext, result.key) == normalize(text, "en")


@pytest.mark.parametrize("text", CORPUS)
def test_roundtrip_en_identity(text: str) -> None:
    result = encode(text, source_language="en")
    assert set(result.ciphertext) <= ALPHABET
    assert decode(result.ciphertext, result.key) == normalize(text, "en")


@pytest.mark.parametrize("text", CORPUS)
def test_patch_identity_on_corpus(text: str) -> None:
    """The tier-2 proof: apply(patch, mockmt(x)) == x for every encode."""
    normalized = normalize(text, "en")
    result = encode(text, source_language="en", route_language="zh",
                    translation_mode="free")
    if not normalized:
        return
    word = result.key["segments"][0]["words"][0]
    translation = word["translation"]
    assert translation["tier"] == 2
    assert translation["engine"] == "mockmt-1"
    from keypath import registry

    zh_daqian = registry.surface("zh", "zh_daqian")
    zh_text, _ = zh_daqian.decode_word(result.ciphertext, 0, word["units"], "keyed")
    back = mockmt.translate_zh_to_en(zh_text)
    assert mockmt.apply_patch(back, translation["patch"]) == normalized


def test_fully_lexical_sentence_has_zero_leakage() -> None:
    result = encode("hello there", source_language="en", route_language="zh")
    assert result.leakage == 0.0
    # and the ciphertext is pure zh-layout: the famous opener
    assert result.ciphertext.startswith("su3cl3")


def test_oov_leaks_and_roundtrips() -> None:
    result = encode("xqzzy hello", source_language="en", route_language="zh")
    assert result.leakage == pytest.approx(6 / 11)  # "xqzzy " stored literally
    assert decode(result.ciphertext, result.key) == "xqzzy hello"


def test_translated_word_recovers_exact_gloss_index() -> None:
    # "hi" is 你好's second gloss: same zh word, different index than "hello"
    r_hello = encode("hello", source_language="en", route_language="zh")
    r_hi = encode("hi", source_language="en", route_language="zh")
    w_hello = r_hello.key["segments"][0]["words"][0]
    w_hi = r_hi.key["segments"][0]["words"][0]
    assert r_hello.ciphertext == r_hi.ciphertext == "su3cl3"
    assert w_hello["translation"]["index"] == 0
    assert w_hi["translation"]["index"] == 1
    assert decode(r_hi.ciphertext, r_hi.key) == "hi"


def test_decode_rejects_unknown_engine() -> None:
    from keypath.errors import DecodeError

    result = encode("hello there", source_language="en", route_language="zh",
                    translation_mode="free")
    result.key["segments"][0]["words"][0]["translation"]["engine"] = "mockmt-99"
    with pytest.raises(DecodeError):
        decode(result.ciphertext, result.key)


def test_decode_rejects_bool_patch_span_in_key() -> None:
    from keypath.errors import DecodeError

    result = encode("hello there", source_language="en", route_language="zh",
                    translation_mode="free")
    result.key["segments"][0]["words"][0]["translation"]["patch"] = [[True, True, "X"]]
    with pytest.raises(DecodeError):
        decode(result.ciphertext, result.key)


def test_middle_word_tier3_preserves_spacing() -> None:
    # regression: literal middle word must not eat its neighboring spaces
    text = "the bank is closed on sunday"
    result = encode(text, source_language="en", route_language="zh")
    assert decode(result.ciphertext, result.key) == text
