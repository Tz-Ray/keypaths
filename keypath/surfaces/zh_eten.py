"""Surface (zh, zh_eten): Bopomofo ETen 倚天 (docs/10 §4.3, §3.1, §3.4; M16).

Route tail `homophone:zh`, `keystroke:zh_eten`.  A unit is one syllable in
Dàqiān's shape (initial?+medial?+final?+tone key?), typed on the ETen keys
of `tables/zh_eten.tsv`: tones 2/3/4/neutral are `2 3 4 1`, and tone 1
emits nothing (the key's `len` disambiguates).  Built by `zh.make_surface`
over the same text domain as (zh, zh_daqian), so words, readings and
`homophone_index` values are identical on both surfaces by construction;
only the keystrokes (and so the units' `len`) differ.  As a Bopomofo
layout it accepts the `readings` option (§3.4); it is keyed only, and
free mode (tier 2) stays Dàqiān's alone (07 §2).
"""
from __future__ import annotations

from keypath.edges.zh_eten_keystroke import ZhEtenKeystrokeEdge
from keypath.layouts.zh_eten import TABLE_FILE
from keypath.surfaces import zh
from keypath.surfaces.base import LOWER

LAYOUT = "zh_eten"

# docs/10 §3.1: a-z 0 1 2 3 4 7 8 9 ' , - . / ; =
ALPHABET = frozenset(LOWER + "01234789" + "',-./;=")

KEYSTROKE = ZhEtenKeystrokeEdge()

SURFACE = zh.make_surface(
    layout=LAYOUT,
    keystroke=KEYSTROKE,
    alphabet=ALPHABET,
    layout_tables=(TABLE_FILE,),
)
