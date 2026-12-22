"""The en language: words are maximal runs of a-z (after lowercasing);
spaced (docs/07 §3).  English is the translation pivot."""
from __future__ import annotations

import re

from keypath.surfaces.base import Language, Token, regex_tokens

_WORD = re.compile(r"[a-z]+")


def tokenize(text: str) -> list[Token]:
    return regex_tokens(text, _WORD)


LANGUAGE = Language(code="en", default_layout="en_identity", tokenize=tokenize)
