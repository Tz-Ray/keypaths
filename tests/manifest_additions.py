"""Test helper: how a newer manifest extends an older one (docs/07 §1.8).

A new VERSIONS.md copies every existing source block and entry
byte-identically; new `## Source:` blocks go right before `## Processed
tables` and new entries (with two-space notes) at the end of the list.
"""
from __future__ import annotations

import re

_SECTION = "## Processed tables\n"
_SOURCE_BLOCK = re.compile(r"## Source: [^\n]+\n\n(?:- [^:\n]+: [^\n]+\n)+\n")
_ENTRY = re.compile(r"- [A-Za-z0-9_.-]+\.tsv: [0-9a-f]{64}")


def additions(older: str, newer: str) -> tuple[list[str], list[str]]:
    """How `newer` extends the manifest `older` (docs/07 §1.8): returns
    (source blocks inserted right before `## Processed tables`, lines
    appended at the end of the table list).  AssertionError unless `newer`
    is exactly `older` with those two additions — every other byte kept, in
    place — and each block is a whole `## Source:` block with a license
    line, and each appended line is a table entry or a two-space note."""
    cut_old = older.index("\n" + _SECTION) + 1
    cut_new = newer.index("\n" + _SECTION) + 1
    head_old, tail_old = older[:cut_old], older[cut_old:]
    head_new, tail_new = newer[:cut_new], newer[cut_new:]
    assert head_new.startswith(head_old), "text before the table list changed"
    inserted = head_new[len(head_old):]
    blocks = [b for b in re.split(r"(?m)^(?=## )", inserted) if b]
    for block in blocks:
        assert _SOURCE_BLOCK.fullmatch(block), f"not a whole source block: {block!r}"
        assert "\n- license: " in block, f"source block without a license: {block!r}"
    assert tail_new.startswith(tail_old), "the table list changed before its end"
    assert tail_old.endswith("\n")
    appended = tail_new[len(tail_old):]
    lines = appended.split("\n")
    assert lines[-1] == "", "the manifest must end with a newline"
    lines = lines[:-1]
    for line in lines:
        assert _ENTRY.fullmatch(line) or (line.startswith("  ") and line.strip()), (
            f"appended line is neither an entry nor a note: {line!r}"
        )
    assert not lines or _ENTRY.fullmatch(lines[0]), "a note cannot open the additions"
    return blocks, lines


def additions_removed(newer: str, blocks: list[str], lines: list[str]) -> str:
    """`newer` with the given additions taken out again."""
    out = newer.replace("".join(blocks) + _SECTION, _SECTION, 1)
    suffix = "".join(f"{line}\n" for line in lines)
    assert out.endswith(suffix)
    return out[: len(out) - len(suffix)]
