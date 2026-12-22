"""zh homophone edge: reading <-> characters (docs/06 §5.1 ordering)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import zh_chars


class ZhHomophoneEdge(Edge):
    name = "homophone:zh"

    def forward(self, value: str) -> tuple[str, ...]:
        """Character -> its readings, word.csv file order (primary first)."""
        return zh_chars().readings_by_char.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        """Reading -> candidate characters in canonical order: derived
        frequency descending, tie-break ascending codepoint."""
        return zh_chars().candidates_by_reading.get(value, ())
