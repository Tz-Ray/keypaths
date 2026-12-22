"""The ja language: source tokenizer for translation chains (greedy
longest match over SKK-JISYO.L words; everything else is sep runs).
ja text has no spaces, so ja is not in SPACED."""
from __future__ import annotations

from keypath.surfaces.base import Language, Token, greedy_tokens
from keypath.tables import skk


def tokenize(text: str) -> list[Token]:
    table = skk()
    return greedy_tokens(text, lambda w: w in table.readings_by_word, table.max_word_len)


LANGUAGE = Language(code="ja", default_layout="ja_romaji", tokenize=tokenize)
