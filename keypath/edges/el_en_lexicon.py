"""el↔en lexicon edge over FreeDict ell-eng (docs/10 §7.3)."""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import el_en


class ElEnLexiconEdge(Edge):
    """forward: Greek headword -> its merged el->en list, baked in en Zipf
    desc order, tie lexicographic (translate:el>en; the list an en>el hop
    index points into);
    backward: English translation -> the headwords listing it, derived at
    load: Zipf(el) desc, then code point (the list an el>en index points
    into).  en>el is this edge reversed, as en>ru is ru>en reversed."""

    name = "translate:el>en"

    def forward(self, value: str) -> tuple[str, ...]:
        return el_en().translations_by_el.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        return el_en().candidates_by_en.get(value, ())
