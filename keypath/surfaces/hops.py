"""Directed translation hops (docs/06 §5.2-§5.4; English is the pivot).

forward: from-language word -> to-language candidates (encode side);
backward: to-language word -> from-language candidates (decode side).
Each hop declares every table it reads in either direction (docs/07
§1.5(b)): en<->zh also reads zh_phrases.tsv (the frequency tie-break in
`candidates_by_en`).  Tier-2 `mockmt-1` reads only CC-CEDICT, which en>zh —
the only hop that may carry a tier-2 record — already declares.  en<->ko
(M9, docs/07 §6) reads kengdic alone: its Zipf(ko) is baked into the table.
ru<->en (M10, docs/07 §7) reads FreeDict rus-eng alone: both Zipf orders
are baked into (or derived at load from) ru_en_freedict.tsv.  el<->en (M17,
docs/10 §7.3) reads FreeDict ell-eng alone, the same way: en>el is the
el>en edge reversed, as en>ru is ru>en reversed.
"""
from __future__ import annotations

from keypath.edges.base import ReversedEdge
from keypath.edges.el_en_lexicon import ElEnLexiconEdge
from keypath.edges.en_ja_lexicon import EnJaLexiconEdge
from keypath.edges.en_ko_lexicon import EnKoLexiconEdge
from keypath.edges.en_zh_lexicon import EnZhLexiconEdge
from keypath.edges.es_en_lexicon import EsEnLexiconEdge
from keypath.edges.ru_en_lexicon import RuEnLexiconEdge
from keypath.surfaces.base import Hop

_en_zh = EnZhLexiconEdge()
_en_ja = EnJaLexiconEdge()
_es_en = EsEnLexiconEdge()
_en_ko = EnKoLexiconEdge()
_ru_en = RuEnLexiconEdge()
_el_en = ElEnLexiconEdge()

_CEDICT = ("zh_en_cedict.tsv", "zh_phrases.tsv")
_JMDICT = ("ja_en_jmdict.tsv",)
_FREEDICT_ES = ("es_en_freedict.tsv",)
_KENGDIC = ("ko_en_kengdic.tsv",)
_FREEDICT_RU = ("ru_en_freedict.tsv",)
_FREEDICT_EL = ("el_en_freedict.tsv",)

HOPS: tuple[Hop, ...] = (
    Hop("en", "zh", _en_zh, _CEDICT),
    Hop("zh", "en", ReversedEdge(_en_zh, "translate:zh>en"), _CEDICT),
    Hop("en", "ja", _en_ja, _JMDICT),
    Hop("ja", "en", ReversedEdge(_en_ja, "translate:ja>en"), _JMDICT),
    Hop("es", "en", _es_en, _FREEDICT_ES),
    Hop("en", "es", ReversedEdge(_es_en, "translate:en>es"), _FREEDICT_ES),
    Hop("en", "ko", _en_ko, _KENGDIC),  # M9 (docs/07 §6)
    Hop("ko", "en", ReversedEdge(_en_ko, "translate:ko>en"), _KENGDIC),
    Hop("en", "ru", ReversedEdge(_ru_en, "translate:en>ru"), _FREEDICT_RU),  # M10 (docs/07 §7)
    Hop("ru", "en", _ru_en, _FREEDICT_RU),
    Hop("en", "el", ReversedEdge(_el_en, "translate:en>el"), _FREEDICT_EL),  # M17 (docs/10 §7.3)
    Hop("el", "en", _el_en, _FREEDICT_EL),
)
