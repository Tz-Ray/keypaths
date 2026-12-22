"""The shipped data as a whole: editions, challenges and goldens (docs/10
§10 M19 "Accept when").

- Every edition v1.0 … (v2.6 at M19, v3.0 once the release freezes it)
  verifies: each committed `tables/editions/*.md`, read on its own, lists
  only tables whose bytes match today, and every shipped key decodes
  through the edition it names.
- Challenges 01–12 and every golden that stores a full key decode
  byte-identically, from the key file and from its `kp1.jsonl` line.

The per-surface goldens (`vectors_*.json`, encode then decode), the trace
goldens and the frozen v1.0 corpus keep their own tests.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from keypath import decode
from keypath import keycodec
from keypath.editions import EDITION_FILE, parse_manifest, verify_table

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
GOLDEN = ROOT / "tests" / "golden"
#: Every release tag up to M19's base has a frozen edition (docs/07 §1.3).
EDITIONS_AT_V2_6 = (
    "v1.0", "v1.1", "v1.2", "v1.3", "v1.4", "v1.5", "v2.0",
    "v2.1", "v2.2", "v2.3", "v2.4", "v2.5", "v2.6",
)
CHALLENGES = tuple(f"challenge-{n:02d}" for n in range(1, 13))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _editions() -> list[Path]:
    return sorted(p for p in (TABLES / "editions").iterdir() if EDITION_FILE.fullmatch(p.name))


def _full_key_records(obj: Any, out: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every object holding a whole key with its plaintext and ciphertext."""
    if isinstance(obj, dict):
        key = obj.get("key")
        if (isinstance(key, dict) and "segments" in key
                and isinstance(obj.get("plaintext"), str)
                and isinstance(obj.get("ciphertext"), str)):
            out.append(obj)
        for value in obj.values():
            _full_key_records(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _full_key_records(value, out)
    return out


def _shipped_keys() -> list[tuple[str, dict[str, Any], str, str]]:
    """(label, key, ciphertext, plaintext) for every challenge and every
    golden that stores a full key."""
    found = []
    for name in CHALLENGES:
        d = ROOT / "puzzles" / name
        found.append((
            f"puzzles/{name}",
            json.loads((d / "key.json").read_text(encoding="utf-8")),
            (d / "ciphertext.txt").read_text(encoding="utf-8"),
            (d / "plaintext.txt").read_text(encoding="utf-8"),
        ))
    for path in sorted(GOLDEN.rglob("*.json")):
        records = _full_key_records(json.loads(path.read_text(encoding="utf-8")), [])
        for i, rec in enumerate(records):
            found.append((f"{path.relative_to(ROOT)}#{i}", rec["key"], rec["ciphertext"],
                          rec["plaintext"]))
    return found


# --------------------------------------------------------------- editions

def test_every_release_up_to_v2_6_has_its_edition() -> None:
    names = [p.name.removesuffix(".md") for p in _editions()]
    assert set(EDITIONS_AT_V2_6) <= set(names)
    # only the v3.0 release may add one (the orchestrator freezes it at the tag)
    assert set(names) - set(EDITIONS_AT_V2_6) <= {"v3.0"}, names
    if "v3.0" in names:
        assert (TABLES / "editions" / "v3.0.md").read_bytes() == (
            TABLES / "VERSIONS.md").read_bytes()


@pytest.mark.parametrize("edition", [p.name for p in _editions()])
def test_every_edition_verifies_on_its_own(edition: str) -> None:
    """Read by name, not by sha (VERSIONS.md would answer for an edition with
    its bytes): every table the edition lists matches today's bytes."""
    data = (TABLES / "editions" / edition).read_bytes()
    tables = parse_manifest(data, f"editions/{edition}")
    assert tables
    for file, expected in tables.items():
        verify_table(file, expected, f"editions/{edition}", TABLES)


def test_every_edition_is_the_one_before_plus_appended_lines() -> None:
    """Tables are append-only: each edition lists every table of the edition
    before it with the same digest."""
    previous: dict[str, str] = {}
    for path in _editions():
        tables = dict(parse_manifest(path.read_bytes(), f"editions/{path.name}"))
        assert {f: tables.get(f) for f in previous} == previous, path.name
        previous = tables
    current = dict(parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md"))
    assert {f: current.get(f) for f in previous} == previous


# ------------------------------------------------------- shipped keys decode

def test_the_shipped_keys_are_challenges_01_to_12_and_the_full_key_goldens() -> None:
    assert sorted(p.name for p in (ROOT / "puzzles").glob("challenge-*")) == list(CHALLENGES)
    labels = [label for label, *_ in _shipped_keys()]
    files = {label.partition("#")[0] for label in labels}
    assert {"tests/golden/keys-v1.0/corpus.json", "tests/golden/ko_mixed_message.json",
            "tests/golden/ru_mixed_message.json"} <= files
    assert sum(label.startswith("tests/golden/keys-v1.0/corpus.json#") for label in labels) == 100


@pytest.mark.parametrize("shipped", _shipped_keys(), ids=lambda s: s[0])
def test_every_shipped_key_decodes_byte_identically(
    shipped: tuple[str, dict[str, Any], str, str],
) -> None:
    label, key, ciphertext, plaintext = shipped
    editions = {_sha(p.read_bytes()) for p in _editions()}
    editions.add(_sha((TABLES / "VERSIONS.md").read_bytes()))
    assert key["tables_sha256"] in editions, label
    assert decode(ciphertext, key).encode("utf-8") == plaintext.encode("utf-8"), label


def test_every_kp1_golden_unpacks_to_its_key_and_decodes() -> None:
    lines = (GOLDEN / "kp1.jsonl").read_text(encoding="utf-8").splitlines()
    sources = []
    for line in lines:
        entry = json.loads(line)
        source = ROOT / entry["source"]
        obj: Any = json.loads(source.read_text(encoding="utf-8"))
        holder = obj
        for step in entry["path"]:
            holder, obj = obj, obj[step]
        if entry["path"]:
            ciphertext, plaintext = holder["ciphertext"], holder["plaintext"]
        else:
            ciphertext = (source.parent / "ciphertext.txt").read_text(encoding="utf-8")
            plaintext = (source.parent / "plaintext.txt").read_text(encoding="utf-8")
        assert keycodec.pack(obj) == entry["kp1"], entry["source"]
        unpacked = keycodec.unpack(entry["kp1"])
        assert decode(ciphertext, unpacked) == plaintext, entry["source"]
        sources.append(entry["source"])
    assert [s for s in sources if s.startswith("puzzles/")] == [
        f"puzzles/{name}/key.json" for name in CHALLENGES]

