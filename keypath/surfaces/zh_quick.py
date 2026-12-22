"""Surface (zh, zh_quick): Quick (速成), the first and last Cangjie letters
(docs/10 §4.2, M13).

Route tail `shape:zh_quick`, `keystroke:zh_quick`.  A unit is one
character's Quick code (1-2 letters a-y), typed as written; the code's
list is the stable group-by of zh_cangjie.tsv's rows by Quick code, in
file order (Quick has no table).  Built by `zh_coded.make_surface` over
zh's text domain (docs/10 §3.4); keyed only.
"""
from __future__ import annotations

from typing import Iterator

from keypath.edges.zh_shape import ZhShapeEdge, ZhShapeKeystrokeEdge
from keypath.layouts import zh_cangjie as cangjie_layout
from keypath.layouts import zh_quick as layout
from keypath.surfaces import zh_coded
from keypath.tables import zh_quick as table

LAYOUT = layout.LAYOUT_ID

# docs/10 §3.1: a-y (z is unused)
ALPHABET = frozenset(cangjie_layout.LETTERS)

SHAPE = ZhShapeEdge(LAYOUT, table)
KEYSTROKE = ZhShapeKeystrokeEdge(LAYOUT, SHAPE, layout.code_for_keys)


def codes() -> Iterator[tuple[str, tuple[str, ...]]]:
    return iter(table().candidates_by_code.items())


SURFACE = zh_coded.make_surface(
    layout=LAYOUT,
    code=SHAPE,
    keystroke=KEYSTROKE,
    codes=codes,
    alphabet=ALPHABET,
    layout_tables=(layout.TABLE_FILE,),
    romanize=layout.radicals,
)
