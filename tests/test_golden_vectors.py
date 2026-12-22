"""§9 normative vectors as goldens.  If these fail, the code is wrong."""
import json
from pathlib import Path

import pytest

from keypath.walk import decode, encode

GOLDEN = json.loads(
    (Path(__file__).parent / "golden" / "vectors_zh.json").read_text(encoding="utf-8")
)["vectors"]


@pytest.mark.parametrize("vec", GOLDEN, ids=[v["plaintext"] for v in GOLDEN])
def test_golden_encode(vec: dict) -> None:
    result = encode(vec["plaintext"], source_language="zh")
    assert result.ciphertext == vec["ciphertext"]
    lens = [
        unit["len"]
        for seg in result.key["segments"]
        for word in seg["words"]
        for unit in word.get("units", [])
    ]
    assert lens == vec["unit_lens"]


@pytest.mark.parametrize("vec", GOLDEN, ids=[v["plaintext"] for v in GOLDEN])
def test_golden_decode(vec: dict) -> None:
    result = encode(vec["plaintext"], source_language="zh")
    assert decode(vec["ciphertext"], result.key) == vec["plaintext"]


@pytest.mark.parametrize("vec", GOLDEN, ids=[v["plaintext"] for v in GOLDEN])
def test_golden_readings(vec: dict) -> None:
    from keypath.layouts import zh_daqian

    keys = [zh_daqian.keys_for_reading(r) for r in vec["readings"]]
    assert "".join(keys) == vec["ciphertext"]
    assert [len(k) for k in keys] == vec["unit_lens"]
