"""mockmt-1 is pinned: these goldens define its behavior.  If they fail,
the engine changed — that is a spec change to record in docs/
and an engine id bump, never a golden edit."""
import pytest

from keypath import mockmt
from keypath.errors import DecodeError


def test_engine_id() -> None:
    assert mockmt.ENGINE_ID == "mockmt-1"


@pytest.mark.parametrize(
    ("zh", "en"),
    [
        ("你好", "hello"),
        ("你好世界", "hello world"),
        ("銀行", "bank"),
        ("無所不能abc", "omnipotent a b c"),
        ("", ""),
    ],
)
def test_pinned_translations(zh: str, en: str) -> None:
    assert mockmt.translate_zh_to_en(zh) == en


def test_greedy_longest_match() -> None:
    # 銀行 must match as one word, not 銀 + 行
    assert mockmt.translate_zh_to_en("銀行") == "bank"


@pytest.mark.parametrize(
    ("back", "source"),
    [
        ("hello world", "hello world"),          # identity: empty patch
        ("hello world", "goodbye world"),
        ("", "anything at all"),
        ("something", ""),
        ("a b c", "abc"),
        ("the bank of taiwan", "the Bank of Taiwan!"),
        ("同 same", "different 完全"),
    ],
)
def test_patch_identity(back: str, source: str) -> None:
    patch = mockmt.make_patch(back, source)
    assert mockmt.apply_patch(back, patch) == source
    if back == source:
        assert patch == []


def test_apply_patch_rejects_malformed() -> None:
    with pytest.raises(DecodeError):
        mockmt.apply_patch("abc", [[0, 99, "x"]])
    with pytest.raises(DecodeError):
        mockmt.apply_patch("abc", [[2, 3, "x"], [0, 1, "y"]])  # out of order
    with pytest.raises(DecodeError):
        mockmt.apply_patch("abc", [["0", 1, "x"]])
    with pytest.raises(DecodeError):
        mockmt.apply_patch("abc", [[0, 1]])
    # bool is an int subclass; JSON true is NOT an integer offset
    with pytest.raises(DecodeError):
        mockmt.apply_patch("abc", [[True, True, "x"]])
    with pytest.raises(DecodeError):
        mockmt.apply_patch("abc", [[0, False, "x"]])


def test_apply_patch_refuses_ill_formed_text() -> None:
    """IMP-4: a patch span's text must be valid Unicode, as a tier-3
    literal's is: decode never returns a str that cannot be written."""
    assert mockmt.apply_patch("abc", [[0, 1, "é"]]) == "ébc"
    for text in ("\ud800", "x\udfffy"):
        with pytest.raises(DecodeError, match="tier-2 patch text in key is not valid Unicode"):
            mockmt.apply_patch("abc", [[0, 1, text]])
