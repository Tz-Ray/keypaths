"""Golden triple for puzzles/challenge-01 — locked; may never silently break.

If this fails after a tables update, the code/data changed out from under
the shipped puzzle: fix the code or record a spec change in docs/.
"""
import json
import math
import re
from pathlib import Path
from typing import Any

from keypath.edges.zh_homophone import ZhHomophoneEdge
from keypath.editions import known_editions
from keypath.tables import zh_daqian
from keypath.walk import decode, encode

PUZZLE = Path(__file__).resolve().parent.parent / "puzzles" / "challenge-01"


def read(name: str) -> str:
    return (PUZZLE / name).read_text(encoding="utf-8")


def _without_edition(key: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in key.items() if k not in ("keypath", "tables_sha256")}


def test_triple_is_locked() -> None:
    ciphertext = read("ciphertext.txt")
    plaintext = read("plaintext.txt")
    key = json.loads(read("key.json"))
    assert ciphertext == "su3cl3"
    assert plaintext == "你好"
    assert decode(ciphertext, key) == plaintext


def test_encoder_still_produces_the_shipped_triple() -> None:
    """docs/07 §1.9: the shipped key is an append-only golden (keypath
    "1.0"); re-encoding mints a "1.1" key of the current edition, so the
    comparison drops `keypath` and `tables_sha256` from both, and the
    shipped key's edition must still be accepted and decode it."""
    shipped = json.loads(read("key.json"))
    result = encode(read("plaintext.txt"), source_language="zh")
    assert result.ciphertext == read("ciphertext.txt")
    assert _without_edition(result.key) == _without_edition(shipped)
    assert shipped["tables_sha256"] in known_editions()
    assert decode(read("ciphertext.txt"), shipped) == read("plaintext.txt")
    assert result.leakage == 0.0


def test_author_key_selects_top_candidates() -> None:
    # documented in solve-path.md: index 0 for both syllables
    key = json.loads(read("key.json"))
    units = [u for s in key["segments"] for w in s["words"] for u in w["units"]]
    assert [u["homophone_index"] for u in units] == [0, 0]


def test_solve_path_facts_match_the_tables() -> None:
    """The solve path is a promise to a human solver: every candidate count
    and candidate list it states, the combination count, and the step-2 key
    table are recomputed from the public tables (as challenge-02 does)."""
    doc = read("solve-path.md")
    zh = ZhHomophoneEdge()
    stated = re.findall(r"^- (\S+) → (\d+) candidates: ([^\n…]+?) ?…?$", doc, re.MULTILINE)
    assert [reading for reading, _, _ in stated] == ["ㄋㄧˇ", "ㄏㄠˇ"]
    sizes = []
    for reading, count, listed in stated:
        candidates = zh.backward(reading)
        assert int(count) == len(candidates), reading
        shown = listed.split()
        assert tuple(shown) == candidates[: len(shown)], reading
        sizes.append(len(candidates))
    product = math.prod(sizes)
    assert f"{sizes[0]} × {sizes[1]} = {product} combinations" in doc
    assert f"of the {product} candidate combinations" in doc
    # step 2: the key-by-key Dàqiān table
    rows = re.findall(r"^\| `(.)` \| (\S)", doc, re.MULTILINE)
    assert "".join(k for k, _ in rows) == read("ciphertext.txt")
    symbols = {**zh_daqian().symbol_to_key, **zh_daqian().tone_to_key}
    assert all(symbols[symbol] == key for key, symbol in rows)


def test_sample_challenge_doc_candidate_counts_match_the_tables() -> None:
    """docs/04 walks the same challenge; it once claimed 63 candidates for
    ㄋㄧˇ (the table has 32)."""
    doc = (PUZZLE.parent.parent / "docs" / "04-sample-challenge.md").read_text(encoding="utf-8")
    flat = " ".join(doc.split())
    zh = ZhHomophoneEdge()
    ni, hao = zh.backward("ㄋㄧˇ"), zh.backward("ㄏㄠˇ")
    assert f"*nǐ* → {{{', '.join(ni[:4])}, …}} ({len(ni)} candidates in the full table)" in flat
    assert f"*hǎo* → {{{', '.join(hao[:2])}, …}} ({len(hao)} candidates)" in flat
    assert "63 candidates" not in flat
