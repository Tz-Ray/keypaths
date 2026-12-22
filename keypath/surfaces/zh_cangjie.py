"""Surface (zh, zh_cangjie): Chinese by shape, Cangjie codes (docs/10 §4.1, M13).

Route tail `shape:zh_cangjie`, `keystroke:zh_cangjie`.  A unit is one
character's Cangjie code (1-5 letters a-y, zh_cangjie.tsv), typed as
written; `homophone_index` is the character's position in the code's
list.  Built by `zh_coded.make_surface` over zh's text domain (docs/10
§3.4); keyed only.
"""
from __future__ import annotations

from typing import Iterator

from keypath.edges.zh_shape import ZhShapeEdge, ZhShapeKeystrokeEdge
from keypath.layouts import zh_cangjie as layout
from keypath.surfaces import zh_coded
from keypath.tables import zh_cangjie as table

LAYOUT = layout.LAYOUT_ID

# docs/10 §3.1: a-y (z is unused)
ALPHABET = frozenset(layout.LETTERS)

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
