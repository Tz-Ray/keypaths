"""ko↔en lexicon edge over kengdic (docs/07 §6)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import kengdic


class EnKoLexiconEdge(Edge):
    """forward: English word -> ordered ko candidates (translate:en>ko):
    match class (exact piece / whole word of a first piece / of any other
    piece), then Zipf(ko) desc, then code point — derived at load time;
    backward: ko word -> its merged, cleaned kengdic gloss list (rows in
    ascending id, duplicates removed keeping the first) — the list a hop
    index points into."""

    name = "translate:en>ko"

    def forward(self, value: str) -> tuple[str, ...]:
        return kengdic().candidates_by_en.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        return kengdic().glosses_by_surface.get(value, ())
