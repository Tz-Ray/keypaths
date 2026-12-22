"""en_identity layout: letters are their own keystrokes (docs/06 §2).

Only lowercase a-z are unit characters (normalization lowercases English);
everything else in an English text rides in the key as tier-3 literal.
"""
from __future__ import annotations

import re

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, own_legends

LAYOUT_ID = "en_identity"

_WORD = re.compile(r"[a-z]+")


def keys_for_word(word: str) -> str:
    if not word or not _WORD.fullmatch(word):
        raise LayoutError(f"{word!r} is not a lowercase a-z word")
    return word


def word_for_keys(keys: str) -> str:
    if not keys or not _WORD.fullmatch(keys):
        raise LayoutError(f"unit {keys!r} is not well-formed for {LAYOUT_ID}")
    return keys


def keyboard_map() -> list[str]:
    """The identity picture (docs/07 §8): nothing to look up."""
    return [
        "every key a-z types itself (a = a … z = z): no table, no homophone "
        "layer, one unit per lowercase word",
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4: every key a-z is its own legend."""
    return own_legends("abcdefghijklmnopqrstuvwxyz")


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="English identity (letters are their own keystrokes)",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
