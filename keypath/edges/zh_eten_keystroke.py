"""zh keystroke edge: reading <-> ETen keystrokes (docs/10 §4.3, M16).

Deterministic both ways, as the Dàqiān edge: backward() enforces the docs/06
§7 validation rule, so a unit must map to a syllable that exists in the
reading table (zh_chars.tsv), else it is malformed.
"""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.errors import LayoutError
from keypath.layouts import zh_eten
from keypath.tables import zh_chars


class ZhEtenKeystrokeEdge(Edge):
    name = "keystroke:zh_eten"

    def forward(self, value: str) -> tuple[str, ...]:
        return (zh_eten.keys_for_reading(value),)

    def backward(self, value: str) -> tuple[str, ...]:
        reading = zh_eten.reading_for_keys(value)
        if reading not in zh_chars().valid_readings:
            raise LayoutError(
                f"unit {value!r} maps to {reading!r}, which is not a syllable "
                "in the reading table"
            )
        return (reading,)
