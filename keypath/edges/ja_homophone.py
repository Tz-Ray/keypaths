"""ja homophone edge: kana reading <-> words (SKK-JISYO.L, docs/06 §5.3:
candidate order = file order of the pinned entry)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import skk


class JaHomophoneEdge(Edge):
    name = "homophone:ja"

    def forward(self, value: str) -> tuple[str, ...]:
        """Word -> its readings (derived reverse index, file order)."""
        return skk().readings_by_word.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        """Reading -> candidate words (SKK file order)."""
        return skk().candidates_by_reading.get(value, ())
