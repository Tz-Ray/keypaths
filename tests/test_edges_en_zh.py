import pytest

from keypath.edges.en_zh_lexicon import EnZhLexiconEdge


@pytest.fixture(scope="module")
def lexicon() -> EnZhLexiconEdge:
    return EnZhLexiconEdge()


def test_backward_glosses_in_entry_order(lexicon: EnZhLexiconEdge) -> None:
    assert lexicon.backward("你好") == ("hello", "hi")
    assert lexicon.backward("謝謝") == ("to thank", "thanks", "thank you")


def test_forward_exact_match_class_first(lexicon: EnZhLexiconEdge) -> None:
    # 你好 is the highest-frequency zh word whose gloss set contains
    # "hello" exactly -> first candidate (docs/06 §5.2 class ordering).
    cands = lexicon.forward("hello")
    assert cands[0] == "你好"
    assert len(cands) == len(set(cands))
    cands_bank = lexicon.forward("bank")
    assert cands_bank[0] == "銀行"


def test_forward_unknown_word(lexicon: EnZhLexiconEdge) -> None:
    assert lexicon.forward("xqzzy") == ()
    assert lexicon.backward("𠀀") == ()


def test_class_ordering_invariant(lexicon: EnZhLexiconEdge) -> None:
    # every exact-gloss candidate must rank before every candidate that
    # only word-matches inside a gloss
    for word in ("bank", "hello", "teacher", "water"):
        cands = lexicon.forward(word)
        classes = []
        for zh in cands:
            glosses = lexicon.backward(zh)
            if word in glosses:
                classes.append(0)
            else:
                classes.append(1)  # word-match somewhere
        assert classes == sorted(classes), f"class order violated for {word}"


def test_glosses_are_normalized(lexicon: EnZhLexiconEdge) -> None:
    for zh in ("你好", "銀行", "臺灣"):
        for gloss in lexicon.backward(zh):
            assert gloss == gloss.lower()
