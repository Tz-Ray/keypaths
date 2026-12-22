"""The ru language (docs/07 §3, §7): its text domain.

- Normalization is keypath.normalize's: NFC, then lowercase (ru is a
  lowercased language, like en and es), then space-collapsing.  So Ё and
  Е + U+0308 both become ё before any tokenizing.
- A word is a maximal run of `[а-яё]`: U+0430-U+044F and ё U+0451 (which
  lies outside а-я).  Everything else — the other Cyrillic letters (і ў ґ
  ѣ є …), latin, digits, punctuation, whitespace — is a separator, so it
  rides as a tier-3 literal.
- The same word runs are the source tokenizer of translation chains
  (ru>en and the pivots through it).
- ru is SPACED (keypath.surfaces.base.SPACED).
"""
from __future__ import annotations

import re

from keypath.surfaces.base import Language, Token, regex_tokens

# U+0430-U+044F and U+0451
_WORD = re.compile("[а-яё]+")


def tokenize(text: str) -> list[Token]:
    return regex_tokens(text, _WORD)


LANGUAGE = Language(code="ru", default_layout="ru_jcuken", tokenize=tokenize)
