"""Golden triple for puzzles/challenge-02 — locked; may never silently break."""
import json
from pathlib import Path
from typing import Any

from keypath.edges.zh_homophone import ZhHomophoneEdge
from keypath.editions import known_editions
from keypath.tables import cedict, es_en
from keypath.walk import decode, encode

PUZZLE = Path(__file__).resolve().parent.parent / "puzzles" / "challenge-02"

SEGMENTS = [
    {"length": 29, "route": "es", "hint": "dos teclados, un mensaje"},
    {"length": 13, "route": "zh"},
]


def read(name: str) -> str:
    return (PUZZLE / name).read_text(encoding="utf-8")


def _without_edition(key: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in key.items() if k not in ("keypath", "tables_sha256")}


def test_triple_is_locked() -> None:
    ciphertext = read("ciphertext.txt")
    plaintext = read("plaintext.txt")
    key = json.loads(read("key.json"))
    assert ciphertext == "elpingu4inocantalacancio1n54ji3u.3"
    assert plaintext == "el pingüino canta la canción para mi amigo"
    assert decode(ciphertext, key) == plaintext


def test_encoder_still_produces_the_shipped_triple() -> None:
    """docs/07 §1.9: compare minus `keypath`/`tables_sha256`; the shipped
    key's edition is accepted and the shipped key still decodes."""
    shipped = json.loads(read("key.json"))
    result = encode(read("plaintext.txt"), source_language="es", segments=SEGMENTS)
    assert result.ciphertext == read("ciphertext.txt")
    assert _without_edition(result.key) == _without_edition(shipped)
    assert shipped["tables_sha256"] in known_editions()
    assert decode(read("ciphertext.txt"), shipped) == read("plaintext.txt")


def test_leakage_under_budget() -> None:
    """docs/06 §6: sample challenges must have leakage < 0.05."""
    result = encode(read("plaintext.txt"), source_language="es", segments=SEGMENTS)
    assert result.leakage < 0.05


def test_digit_polysemy_is_present() -> None:
    # the same digit alphabet serves as accent selectors (es half) and
    # tone marks (zh half) — the challenge's signature trick
    ciphertext = read("ciphertext.txt")
    es_half, zh_half = ciphertext[:26], ciphertext[26:]
    assert "u4" in es_half and "o1" in es_half
    assert zh_half == "54ji3u.3"


def test_solve_path_candidate_lists_match_the_tables() -> None:
    """The solve path is a promise to a human solver: every candidate list it
    prints must be what the public table actually contains, in canonical order.
    (It once listed a character that exists in no table at all.)"""
    doc = read("solve-path.md")
    zh = ZhHomophoneEdge()
    for reading, shown in (("ㄓˋ", 5), ("ㄨㄛˇ", 4), ("ㄧㄡˇ", 3)):
        candidates = zh.backward(reading)
        assert f"{reading} → {len(candidates)}" in doc
        assert "/".join(candidates[:shown]) in doc


def test_solve_path_translation_chain_is_walkable() -> None:
    """Step 4's zh → gloss → Spanish chain, and the ranks the fairness
    checklist promises (2nd/1st/2nd candidate), against the live tables."""
    zh = ZhHomophoneEdge()
    ranks = [zh.backward(r).index(c) for r, c in (("ㄓˋ", "至"), ("ㄨㄛˇ", "我"), ("ㄧㄡˇ", "友"))]
    assert ranks == [1, 0, 1]
    # M11 review: this v1.0 solve path counts from 1 and is frozen with its
    # folder (tests/test_release.py); docs/08 counts from 0 and names the
    # exception, so the two cannot silently disagree.
    one_based = "/".join(str(r + 1) for r in ranks)
    assert f"ranks {one_based} of" in " ".join(read("solve-path.md").split())
    guide = " ".join((PUZZLE.parent.parent / "docs" / "08-puzzle-setting-guide.md")
                     .read_text(encoding="utf-8").split())
    zero_based = f"{ranks[0]}, {ranks[1]} and {ranks[2]}"
    assert f"are at ranks {zero_based}" in guide
    assert f'says "ranks {one_based}" for what this guide calls {zero_based}' in guide
    for char, gloss, spanish in (("至", "to", "para"), ("我", "my", "mi"), ("友", "friend", "amigo")):
        assert gloss in cedict().glosses_by_trad[char]
        assert spanish in es_en().candidates_by_en[gloss]
