import pytest

from keypath.edges.en_ja_lexicon import EnJaLexiconEdge
from keypath.edges.es_en_lexicon import EsEnLexiconEdge
from keypath.edges.ja_homophone import JaHomophoneEdge


@pytest.fixture(scope="module")
def ja_h() -> JaHomophoneEdge:
    return JaHomophoneEdge()


@pytest.fixture(scope="module")
def en_ja() -> EnJaLexiconEdge:
    return EnJaLexiconEdge()


@pytest.fixture(scope="module")
def es_en() -> EsEnLexiconEdge:
    return EsEnLexiconEdge()


def test_skk_candidates_file_order(ja_h: JaHomophoneEdge) -> None:
    cands = ja_h.backward("とうきょう")
    assert cands[0] == "東京"
    assert len(cands) == len(set(cands))


def test_skk_reverse_index(ja_h: JaHomophoneEdge) -> None:
    readings = ja_h.forward("東京")
    assert "とうきょう" in readings
    for r in readings:
        assert "東京" in ja_h.backward(r)


def test_jmdict_backward_glosses(en_ja: EnJaLexiconEdge) -> None:
    assert "tokyo" in en_ja.backward("東京")


def test_jmdict_forward_priority(en_ja: EnJaLexiconEdge) -> None:
    cands = en_ja.forward("tokyo")
    assert "東京" in cands
    # every exact-gloss candidate ranks before every word-match-only one
    # (東 also has the exact gloss "tokyo" and wins the codepoint tie-break)
    classes = [0 if "tokyo" in en_ja.backward(c) else 1 for c in cands]
    assert classes == sorted(classes)
    assert cands.index("東京") <= 1


def test_es_en_forward_zipf_order(es_en: EsEnLexiconEdge) -> None:
    assert es_en.forward("amigo") == ("friend",) or es_en.forward("amigo")[0] == "friend"
    assert es_en.forward("año")[0] == "year"
    assert es_en.forward("canción")[0] == "song"


def test_es_en_backward_reverse_index(es_en: EsEnLexiconEdge) -> None:
    for en_word, es_word in [("friend", "amigo"), ("year", "año"), ("song", "canción")]:
        cands = es_en.backward(en_word)
        assert es_word in cands
        assert len(cands) == len(set(cands))


def test_unknown_words_empty(ja_h: JaHomophoneEdge, en_ja: EnJaLexiconEdge, es_en: EsEnLexiconEdge) -> None:
    assert ja_h.backward("ぱぴぷぺぽぱぴ") == ()
    assert en_ja.forward("xqzzy") == ()
    assert es_en.forward("xqzzy") == ()
