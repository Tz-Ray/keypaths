"""The frozen v1.0 key corpus and derived-order fingerprints (docs/07 §1.2).

`tests/golden/keys-v1.0/` was minted ONCE from the untouched v1.0 code by
`scripts/freeze_v1_corpus.py` (provenance inside the files and in the
directory's README).  It is an append-only golden: if a test here fails,
the code is wrong, not the golden.

(a) MANDATORY FOREVER — every corpus key passes schema validation and
    decodes the stored ciphertext to the stored plaintext byte-exactly;
    every keyed choice recorded at mint time still resolves to the same
    candidate in the current tables' ordered lists.
(b) The ENCODER-REPRODUCTION LOCK (docs/07 §1.9) — re-encoding each case's
    plaintext with its `encode_kwargs` reproduces the stored ciphertext and
    the stored key with `keypath` and `tables_sha256` removed from both.
    This locks encoder policy (segmentation, reading choice, candidate
    iteration order) for v1 surfaces.
(c) MANDATORY FOREVER — every derived-order fingerprint (the canonical
    serialization of each candidate map the loaders derive from the v1.0
    tables, and mockmt-1's output on the stored sample) reproduces from the
    current code.  A table's frozen meaning is its bytes plus this
    derivation.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import golden_fingerprint as gf
from keypath import decode, encode, tables
from keypath.keyspec import validate_key

GOLDEN_DIR = Path(__file__).resolve().parent / "golden" / "keys-v1.0"
CORPUS_PATH = GOLDEN_DIR / "corpus.json"
DERIVED_PATH = GOLDEN_DIR / "derived-order.json"

# Pinned at mint time (also recorded in the directory's README.md).  The
# files are never regenerated or edited; a mismatch means someone did.
CORPUS_SHA256 = "a38f870a81f329b57139cd129765efe20af23b715a85b78160f78efd638c7fe6"
DERIVED_SHA256 = "81365ead4ab520c6f97f2fe6fc251a03bc8fb4e048752eb319c9ea5c6cc2bb45"
V1_EDITION_SHA256 = "2e8c5305ac52868917e1f7b48fc0aae20e2f23a4828eda4945ce8230dd260995"

CORPUS: dict[str, Any] = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
DERIVED: dict[str, Any] = json.loads(DERIVED_PATH.read_text(encoding="utf-8"))
CASES: list[dict[str, Any]] = CORPUS["cases"]
IDS = [case["id"] for case in CASES]


# ------------------------------------------------------------ the goldens

def test_golden_files_are_the_minted_bytes() -> None:
    assert hashlib.sha256(CORPUS_PATH.read_bytes()).hexdigest() == CORPUS_SHA256
    assert hashlib.sha256(DERIVED_PATH.read_bytes()).hexdigest() == DERIVED_SHA256


def test_generator_refuses_to_regenerate() -> None:
    """The minting script never overwrites the frozen files: at the minting
    commit it refuses because they exist; after any keypath/ change it
    refuses because the code is no longer v1.0."""
    script = GOLDEN_DIR.parent.parent.parent / "scripts" / "freeze_v1_corpus.py"
    proc = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, timeout=120
    )
    assert proc.returncode != 0
    assert "refusing" in proc.stderr
    test_golden_files_are_the_minted_bytes()


def test_corpus_is_v1_keys_of_the_v1_edition() -> None:
    assert len(IDS) == len(set(IDS)) >= 60
    assert CORPUS["provenance"]["tables_sha256"] == V1_EDITION_SHA256
    for case in CASES:
        assert case["key"]["keypath"] == "1.0", case["id"]
        assert case["key"]["tables_sha256"] == V1_EDITION_SHA256, case["id"]


# --------------------------------------------------- (a) decode, forever

@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_frozen_key_decodes_byte_exactly(case: dict[str, Any]) -> None:
    validate_key(case["key"])
    decoded = decode(case["ciphertext"], case["key"])
    assert decoded.encode("utf-8") == case["plaintext"].encode("utf-8")


# edge -> (current ordered candidate list for the looked-up value)
_CANDIDATES = {
    "homophone:zh": lambda at: tables.zh_chars().candidates_by_reading[at],
    "homophone:ja": lambda at: tables.skk().candidates_by_reading[at],
    "translate:en>zh": lambda at: tables.cedict().glosses_by_trad[at],
    "translate:zh>en": lambda at: tables.cedict().candidates_by_en[at],
    "translate:en>ja": lambda at: tables.jmdict().glosses_by_word[at],
    "translate:ja>en": lambda at: tables.jmdict().candidates_by_en[at],
    "translate:en>es": lambda at: tables.es_en().translations_by_es[at],
    "translate:es>en": lambda at: tables.es_en().candidates_by_en[at],
}


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_recorded_choices_still_resolve(case: dict[str, Any]) -> None:
    """Pinpoint diagnostics: each keyed choice the decoder made at mint time
    (edge, looked-up value, index) still names the same candidate in a list
    of the same size."""
    for choice in case["choices"]:
        candidates = _CANDIDATES[choice["edge"]](choice["at"])
        where = f"{choice['edge']} {choice['at']!r}[{choice['index']}]"
        assert len(candidates) == choice["of"], where
        assert candidates[choice["index"]] == choice["chosen"], where


# ------------------------------------ (b) the encoder-reproduction lock

def _without_edition(key: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in key.items() if k not in ("keypath", "tables_sha256")}


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_encoder_reproduces_frozen_case(case: dict[str, Any]) -> None:
    result = encode(
        case["plaintext"],
        source_language=case["source_language"],
        **case["encode_kwargs"],
    )
    assert result.ciphertext == case["ciphertext"]
    assert _without_edition(result.key) == _without_edition(case["key"])
    assert result.leakage == case["leakage"]


# ------------------------------------------- (c) derived-order, forever

@pytest.mark.parametrize("name", sorted(DERIVED["fingerprints"]))
def test_derived_order_fingerprint_reproduces(name: str) -> None:
    assert name in gf.EXTRACTORS, f"no extractor for frozen fingerprint {name!r}"
    assert gf.fingerprint(name) == DERIVED["fingerprints"][name]


def test_mockmt_sample_reproduces() -> None:
    frozen = DERIVED["mockmt"]
    assert frozen["engine"] == "mockmt-1"
    sample = [zh for zh, _en in frozen["pairs"]]
    pairs = gf.mockmt_pairs(sample)
    for (zh, en), (_zh, frozen_en) in zip(pairs, frozen["pairs"]):
        assert en == frozen_en, f"mockmt-1({zh!r}) changed"
    assert gf.mockmt_digest(pairs) == frozen["sha256"]


def test_canonical_serialization_is_the_documented_one() -> None:
    """Sorted (key, ordered values) pairs, compact separators, raw UTF-8."""
    mapping = {"b": ("z", "a"), "a": ("我",), "c": 3}
    assert gf.canonical_bytes(mapping) == '[["a",["我"]],["b",["z","a"]],["c",3]]'.encode()
    assert gf.canonical_bytes(frozenset({"b", "a"})) == b'["a","b"]'


# ------------------------------------------------- the corpus's coverage

def test_corpus_covers_every_v1_path() -> None:
    """docs/07 §1.2: every v1.0 path, with non-zero and tie-group choices.
    Computed from the stored corpus, so it can never drift."""
    tags = {tag for case in CASES for tag in case["exercises"]}
    routes = {
        tuple(seg["route"]) for case in CASES for seg in case["key"]["segments"]
    }
    hops = {
        tuple(step for step in route if step.startswith("translate:")) for route in routes
    }
    for hop_chain in [
        ("translate:en>zh",), ("translate:zh>en",), ("translate:en>ja",),
        ("translate:ja>en",), ("translate:es>en",), ("translate:en>es",),
        ("translate:es>en", "translate:en>zh"), ("translate:es>en", "translate:en>ja"),
        ("translate:zh>en", "translate:en>es"), ("translate:zh>en", "translate:en>ja"),
        ("translate:ja>en", "translate:en>zh"), ("translate:ja>en", "translate:en>es"),
    ]:
        assert hop_chain in hops, hop_chain
    for layout in ("zh_daqian", "ja_romaji", "es_accent", "en_identity"):
        assert any(route[-1] == f"keystroke:{layout}" and len(route) <= 2 for route in routes)
    for tag in [
        "zh-greedy", "zh-lattice", "zh-explicit-words", "zh-explicit-readings",
        "heteronym", "tone1-boundary", "ja-keyed", "ja-inline", "ja-kana-identity",
        "inline-selector-nonzero", "tier2-mockmt-1", "tier3-literal", "multi-segment",
        "empty", "hint", "es-accent-all-rows", "zh-daqian-all-keys",
    ]:
        assert tag in tags, tag
    for edge in _CANDIDATES:
        assert f"nonzero:{edge}" in tags, edge
    for edge in ("homophone:zh", "translate:zh>en", "translate:es>en", "translate:ja>en"):
        assert f"tie:{edge}" in tags, edge
        assert any(
            c["edge"] == edge and c["tie"] == "last" for case in CASES for c in case["choices"]
        ), edge
