"""vi round trip (docs/10 §6.5, M15): decode(encode(P)) == P on the vi
corpus, typed on every vi layout.

`CORPUS` is the vi round-trip corpus: `scripts/analysis.py` encodes it on
every layout of vi and `tests/test_type.py::CORPORA` types it (imported,
never copied).  It mixes greetings, both tone placements (hòa / hoà,
thủy / thuỷ), capitals and punctuation, digits, the double-o loans that G
leaves out (xoong, boong, voọc), and English inside a Vietnamese text
(the Telex/English seam, docs/08).
"""
from __future__ import annotations

import pytest

from keypath import registry
from keypath.keyspec import dumps_key, loads_key
from keypath.normalize import normalize
from keypath.surfaces import vi
from keypath.tables import vi_syllables
from keypath.walk import decode, encode

CORPUS = [
    "Xin chào, tôi là người Việt Nam.",
    "Chúc mừng năm mới!",
    "Cảm ơn bạn rất nhiều.",
    "Hôm nay trời đẹp quá.",
    "Tôi có gì để nói?",
    "Hòa bình và hoà hợp",
    "Thủy thủ đi thuyền trên biển; thuỷ triều lên.",
    "Tiếng Việt có sáu thanh điệu",
    "Đường về nhà xa lắm",
    "Phở bò Hà Nội ngon nhất",
    "Được rồi, chúng ta đi thôi.",
    "Năm 2024 là năm con rồng",
    "Chị ấy đang học ở trường đại học Quốc gia.",
    "Một con voọc và một cái xoong trên boong tàu",
    "Tôi yêu Việt Nam",
    "the man can sing",
    "the cat sat on the mat",
    "xoong is of",
]

LAYOUTS = registry.layouts_for("vi")


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("text", CORPUS)
def test_round_trip(text: str, layout: str) -> None:
    result = encode(text, source_language="vi", layout=layout)
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, "vi")
    surface = registry.SURFACES[("vi", layout)]
    assert set(result.ciphertext) <= surface.alphabet


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("text", CORPUS)
def test_a_word_is_a_unit_iff_it_is_in_g(text: str, layout: str) -> None:
    """§6.5: every word of G is one unit (no index); every other word, and
    every separator but the joiner, rides in a tier-3 literal."""
    grammar = vi_syllables().grammar
    norm = normalize(text, "vi")
    words = [value for kind, value in vi.tokenize(norm) if kind == "word"]
    result = encode(text, source_language="vi", layout=layout)
    [segment] = result.key["segments"]
    units = [w["units"] for w in segment["words"] if "units" in w]
    assert all(len(u) == 1 and set(u[0]) == {"len"} for u in units)
    assert len(units) == sum(1 for w in words if w in grammar)
    literals = "".join(w["literal"]["text"] for w in segment["words"] if "literal" in w)
    for word in words:
        if word not in grammar:
            assert word in literals, word


def test_the_corpus_has_what_it_claims() -> None:
    grammar = vi_syllables().grammar
    words = {v for t in CORPUS for k, v in vi.tokenize(normalize(t, "vi")) if k == "word"}
    assert {"hòa", "hoà", "thủy", "thuỷ"} <= words
    assert {"xoong", "boong", "voọc", "cat", "is", "of"} <= words - grammar
    assert {"the", "man", "can", "sing", "on"} <= words & grammar
    assert any(ch.isdigit() for t in CORPUS for ch in t)
    assert any(ch.isupper() for t in CORPUS for ch in t)
