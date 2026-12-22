"""zh keystroke edge: reading <-> Hanyu Pinyin tone-number keys (docs/07 §5).

backward() enforces the same rule as the Dàqiān edge: a unit must map to a
syllable that exists in the reading table (zh_chars.tsv), else it is
malformed — a well-spelled unit with a tone the syllable never takes
(`su3` = ㄙㄨˇ) is rejected, never a candidate set of size 0.
"""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.errors import LayoutError
from keypath.layouts import zh_pinyin
from keypath.tables import zh_chars


class ZhPinyinKeystrokeEdge(Edge):
    name = "keystroke:zh_pinyin"

    def forward(self, value: str) -> tuple[str, ...]:
        return (zh_pinyin.keys_for_reading(value),)

    def backward(self, value: str) -> tuple[str, ...]:
        reading = zh_pinyin.reading_for_keys(value)
        if reading not in zh_chars().valid_readings:
            raise LayoutError(
                f"unit {value!r} maps to {reading!r}, which is not a syllable "
                "in the reading table"
            )
        return (reading,)
