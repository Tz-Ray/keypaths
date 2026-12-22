"""ja keystroke edge: kana reading <-> JIS kana keys (docs/10 §5, M16).

Deterministic both ways, as the romaji edge: forward is defined exactly on
the readings ja_romaji types; backward parses a two-key entry before a
one-key entry and refuses a key sequence or a kana reading the layout
cannot type (keypath.layouts.ja_kana).
"""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.layouts import ja_kana


class JaKanaKeystrokeEdge(Edge):
    name = "keystroke:ja_kana"

    def forward(self, value: str) -> tuple[str, ...]:
        return (ja_kana.kana_to_keys(value),)

    def backward(self, value: str) -> tuple[str, ...]:
        return (ja_kana.keys_to_kana(value),)
