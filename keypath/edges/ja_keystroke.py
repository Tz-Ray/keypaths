"""ja keystroke edge: kana reading <-> romaji run (deterministic both ways)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.layouts import ja_romaji


class JaKeystrokeEdge(Edge):
    name = "keystroke:ja_romaji"

    def forward(self, value: str) -> tuple[str, ...]:
        return (ja_romaji.kana_to_romaji(value),)

    def backward(self, value: str) -> tuple[str, ...]:
        return (ja_romaji.romaji_to_kana(value),)
