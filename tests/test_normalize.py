import unicodedata

from keypath.normalize import normalize


def test_nfc() -> None:
    nfd = unicodedata.normalize("NFD", "café")
    assert normalize(nfd, "en") == "café"
    assert unicodedata.is_normalized("NFC", normalize(nfd, "en"))


def test_lowercase_en_es_only() -> None:
    assert normalize("HeLLo", "en") == "hello"
    assert normalize("Añõ", "es") == "añõ"
    assert normalize("ABC你好", "zh") == "ABC你好"
    assert normalize("ABC", "ja") == "ABC"


def test_space_collapse() -> None:
    assert normalize("a   b  c", "en") == "a b c"
    assert normalize("你好   世界", "zh") == "你好 世界"
    # only ASCII space runs collapse; single spaces untouched
    assert normalize(" a ", "en") == " a "


def test_idempotent() -> None:
    for text, lang in [("Héllo   Wörld", "en"), ("你好  ", "zh")]:
        once = normalize(text, lang)
        assert normalize(once, lang) == once
