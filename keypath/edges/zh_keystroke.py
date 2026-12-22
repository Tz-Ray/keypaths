"""zh keystroke edge: reading <-> Dàqiān keystrokes (deterministic both ways).

backward() enforces the docs/06 §7 validation rule: a unit must map to a
syllable that exists in the reading table, else it is malformed.
"""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.errors import LayoutError
from keypath.layouts import zh_daqian
from keypath.tables import zh_chars


class ZhKeystrokeEdge(Edge):
    name = "keystroke:zh_daqian"

    def forward(self, value: str) -> tuple[str, ...]:
        return (zh_daqian.keys_for_reading(value),)

    def backward(self, value: str) -> tuple[str, ...]:
        reading = zh_daqian.reading_for_keys(value)
        if reading not in zh_chars().valid_readings:
            raise LayoutError(
                f"unit {value!r} maps to {reading!r}, which is not a syllable "
                "in the reading table"
            )
        return (reading,)
