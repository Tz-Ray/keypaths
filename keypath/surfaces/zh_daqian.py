"""Surface (zh, zh_daqian): Bopomofo Dàqiān (docs/06 §3, v1.0).

Route tail `homophone:zh`, `keystroke:zh_daqian`.  A unit is one syllable:
initial?+medial?+final?+tone key?, where tones 2/3/4/5 are `6 3 4 7` and
tone 1 emits nothing (the key's `len` disambiguates).
"""
from __future__ import annotations

from keypath.edges.zh_keystroke import ZhKeystrokeEdge
from keypath.surfaces import zh
from keypath.surfaces.base import LOWER

LAYOUT = "zh_daqian"

# docs/07 §4 (= docs/06 §3): a-z 0-9 , . ; / -
ALPHABET = frozenset(LOWER + "0123456789" + ",.;/-")

KEYSTROKE = ZhKeystrokeEdge()

SURFACE = zh.make_surface(
    layout=LAYOUT,
    keystroke=KEYSTROKE,
    alphabet=ALPHABET,
    layout_tables=("zh_daqian.tsv",),
)
