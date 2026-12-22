"""The es language: words are maximal runs of a-z plus the es_accent
variant letters (docs/06 §4.1); lowercased and spaced (docs/07 §3)."""
from __future__ import annotations

import re

from keypath.layouts import es_accent
from keypath.surfaces.base import Language, Token, regex_tokens


def tokenize(text: str) -> list[Token]:
    chars = "".join(sorted(es_accent.word_chars()))
    return regex_tokens(text, re.compile(f"[{re.escape(chars)}]+"))


LANGUAGE = Language(code="es", default_layout="es_accent", tokenize=tokenize)
