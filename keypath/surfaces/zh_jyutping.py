"""Surface (zh, zh_jyutping): Chinese typed as Cantonese Jyutping (docs/10
§4.4, M16).

Route tail `homophone:zh_jyutping`, `keystroke:zh_jyutping`.  A unit is one
character's Jyutping reading (Unihan kCantonese, one per character,
zh_jyutping.tsv), typed as written, so units are self-delimiting;
`homophone_index` is the character's position in the reading's list.
Built by `zh_coded.make_surface` over zh's text domain (docs/10 §3.4): a
word containing a character with no reading is one tier-3 literal, the
bopomofo `readings` option and tier-2 free mode raise; keyed only (§2.1).
The reading line is the syllable alone (no romanization, §8.2).
"""
from __future__ import annotations

from typing import Iterator

from keypath.edges.zh_jyutping import ZhJyutpingEdge, ZhJyutpingKeystrokeEdge
from keypath.layouts import zh_jyutping as layout
from keypath.surfaces import zh_coded
from keypath.tables import zh_jyutping as table

LAYOUT = layout.LAYOUT_ID

# docs/10 §3.1: a-z 1-6
ALPHABET = layout.ALPHABET

HOMOPHONE = ZhJyutpingEdge()
KEYSTROKE = ZhJyutpingKeystrokeEdge()


def readings() -> Iterator[tuple[str, tuple[str, ...]]]:
    return iter(table().candidates_by_reading.items())


SURFACE = zh_coded.make_surface(
    layout=LAYOUT,
    code=HOMOPHONE,
    keystroke=KEYSTROKE,
    codes=readings,
    alphabet=ALPHABET,
    layout_tables=(layout.TABLE_FILE,),
    romanize=None,
    unit_noun="Jyutping reading",
)
