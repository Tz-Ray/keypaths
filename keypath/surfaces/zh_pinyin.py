"""Surface (zh, zh_pinyin): Hanyu Pinyin with tone numbers (docs/07 §5, M8).

Route tail `homophone:zh`, `keystroke:zh_pinyin`.  A unit is one syllable:
its pinyin spelling (a-z, zh_pinyin.tsv) plus a tone digit 1-5 (tone 1 is
an explicit `1`, neutral `5`).  Built by `zh.make_surface` over the same
text domain as (zh, zh_daqian), so words, readings and `homophone_index`
values are identical on both surfaces; only the keystrokes (and so the
units' `len`) differ.
"""
from __future__ import annotations

from keypath.edges.zh_pinyin_keystroke import ZhPinyinKeystrokeEdge
from keypath.layouts.zh_pinyin import TABLE_FILE
from keypath.surfaces import zh
from keypath.surfaces.base import LOWER

LAYOUT = "zh_pinyin"

# docs/07 §4: a-z + tone digits 1-5
ALPHABET = frozenset(LOWER + "12345")

KEYSTROKE = ZhPinyinKeystrokeEdge()

SURFACE = zh.make_surface(
    layout=LAYOUT,
    keystroke=KEYSTROKE,
    alphabet=ALPHABET,
    layout_tables=(TABLE_FILE,),
)
