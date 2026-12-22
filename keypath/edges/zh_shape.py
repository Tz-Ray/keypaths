"""zh shape edges (docs/10 §3.1, §4.1-§4.2): the route-tail steps of the
Cangjie and Quick surfaces.

- `shape:<layout>` (ZhShapeEdge): character <-> its code.  forward(char) is
  the character's one code (or () if it has none); backward(code) is the
  code's candidates in zh_cangjie.tsv order — position i is the character
  a unit's `homophone_index` i selects (on a shape layer the field means
  "candidate index", docs/10 §2.1).
- `keystroke:<layout>` (ZhShapeKeystrokeEdge): code <-> keys.  A code is
  typed as written; backward() enforces the layout's shape check and then
  that the code is a code of the table: a chunk is well-formed iff it is
  one (§4.1), never a candidate set of size 0.

The tables are read at call time through their path-keyed loaders
(07 §1.6), so the edges follow the tables root.
"""
from __future__ import annotations

from typing import Callable, Mapping, Protocol

from keypath.edges.base import Edge
from keypath.errors import LayoutError


class CodeTable(Protocol):
    @property
    def candidates_by_code(self) -> Mapping[str, tuple[str, ...]]: ...

    @property
    def code_by_char(self) -> Mapping[str, str]: ...


class ZhShapeEdge(Edge):
    """character <-> code on one shape layout."""

    def __init__(self, layout: str, table: Callable[[], CodeTable]) -> None:
        self.name = f"shape:{layout}"
        self.layout = layout
        self._table = table

    def forward(self, value: str) -> tuple[str, ...]:
        """Character -> its code, or () for a character with none."""
        code = self._table().code_by_char.get(value)
        return (code,) if code is not None else ()

    def backward(self, value: str) -> tuple[str, ...]:
        """Code -> its candidates in table order; () for a non-code."""
        return self._table().candidates_by_code.get(value, ())


class ZhShapeKeystrokeEdge(Edge):
    """code <-> keys on one shape layout (typed as written)."""

    def __init__(
        self, layout: str, shape: ZhShapeEdge, code_for_keys: Callable[[str], str]
    ) -> None:
        self.name = f"keystroke:{layout}"
        self.layout = layout
        self._shape = shape
        self._code_for_keys = code_for_keys

    def forward(self, value: str) -> tuple[str, ...]:
        return (self._code_for_keys(value),)

    def backward(self, value: str) -> tuple[str, ...]:
        code = self._code_for_keys(value)
        if not self._shape.backward(code):
            raise LayoutError(
                f"unit {value!r} is not a code on layout {self.layout}: no character "
                "of zh_cangjie.tsv has it"
            )
        return (code,)
