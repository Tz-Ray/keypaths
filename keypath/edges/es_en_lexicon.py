"""es↔en lexicon edge over FreeDict spa-eng (docs/06 §5.4: wordfreq Zipf
ordering desc, tie-break lexicographic — baked into the table at build)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import es_en


class EsEnLexiconEdge(Edge):
    """forward: Spanish word -> English translations (en-Zipf order);
    backward: English word -> Spanish candidates (es-Zipf order)."""

    name = "translate:es>en"

    def forward(self, value: str) -> tuple[str, ...]:
        return es_en().translations_by_es.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        return es_en().candidates_by_en.get(value, ())
