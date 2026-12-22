"""ja↔en lexicon edge over jmdict-simplified (docs/06 §5.3)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import jmdict


class EnJaLexiconEdge(Edge):
    """forward: English word -> ja word candidates (exact-gloss matches
    first, then priority/common flag desc, then codepoint order);
    backward: ja word -> normalized glosses (sense order, deduplicated)."""

    name = "translate:en>ja"

    def forward(self, value: str) -> tuple[str, ...]:
        return jmdict().candidates_by_en.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        return jmdict().glosses_by_word.get(value, ())
