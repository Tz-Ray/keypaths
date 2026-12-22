"""zh Jyutping edges (docs/10 §3.1, §4.4, M16): the route-tail steps of the
(zh, zh_jyutping) surface.

- `homophone:zh_jyutping` (ZhJyutpingEdge): character <-> its Jyutping
  reading.  forward(char) is the character's one reading (Unihan kCantonese,
  zh_jyutping.tsv), or () if it has none; backward(reading) is the
  reading's candidates in table order — position i is the character a
  unit's `homophone_index` i selects (on the Jyutping layer the field means
  "candidate index", docs/10 §2.1).
- `keystroke:zh_jyutping` (ZhJyutpingKeystrokeEdge): reading <-> keys.  A
  reading is typed as written; backward() enforces the layout's shape check
  and then that the reading is a reading of the table: a chunk is
  well-formed iff it is one (§4.4), never a candidate set of size 0.

The table is read at call time through its path-keyed loader (07 §1.6), so
the edges follow the tables root.
"""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.errors import LayoutError
from keypath.layouts import zh_jyutping as layout
from keypath.tables import zh_jyutping as table


class ZhJyutpingEdge(Edge):
    """character <-> Jyutping reading."""

    name = f"homophone:{layout.LAYOUT_ID}"

    def forward(self, value: str) -> tuple[str, ...]:
        """Character -> its one reading, or () for a character with none."""
        reading = table().reading_by_char.get(value)
        return (reading,) if reading is not None else ()

    def backward(self, value: str) -> tuple[str, ...]:
        """Reading -> its candidates in table order; () for a non-reading."""
        return table().candidates_by_reading.get(value, ())


class ZhJyutpingKeystrokeEdge(Edge):
    """Jyutping reading <-> keys (typed as written)."""

    name = f"keystroke:{layout.LAYOUT_ID}"

    def forward(self, value: str) -> tuple[str, ...]:
        return (layout.keys_for_reading(value),)

    def backward(self, value: str) -> tuple[str, ...]:
        reading = layout.reading_for_keys(value)
        if reading not in table().candidates_by_reading:
            raise LayoutError(
                f"unit {value!r} is not a Jyutping reading on layout {layout.LAYOUT_ID}: no "
                f"character of {layout.TABLE_FILE} reads {reading!r}"
            )
        return (reading,)
