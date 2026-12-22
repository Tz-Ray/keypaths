"""zh↔en lexicon edge over CC-CEDICT (docs/06 §5.2 ordering)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import cedict


class EnZhLexiconEdge(Edge):
    """forward: English word -> ordered zh candidates (translate:en>zh);
    backward: zh word -> ordered normalized glosses (the decode side —
    gloss order as listed in the entry, deduplicated)."""

    name = "translate:en>zh"

    def forward(self, value: str) -> tuple[str, ...]:
        return cedict().candidates_by_en.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        return cedict().glosses_by_trad.get(value, ())
