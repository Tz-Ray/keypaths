"""ru↔en lexicon edge over FreeDict rus-eng (docs/07 §7)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import ru_en


class RuEnLexiconEdge(Edge):
    """forward: Russian headword -> its merged ru->en list, baked in en
    Zipf desc order, tie lexicographic (translate:ru>en; the list an en>ru
    hop index points into);
    backward: English translation -> the headwords listing it, derived at
    load: Zipf(ru) desc, then code point (the list a ru>en index points
    into).  en>ru is this edge reversed, as en>es is es>en reversed."""

    name = "translate:ru>en"

    def forward(self, value: str) -> tuple[str, ...]:
        return ru_en().translations_by_ru.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        return ru_en().candidates_by_en.get(value, ())
