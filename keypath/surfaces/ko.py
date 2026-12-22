"""The ko language (docs/07 §3, §6): its text domain.

- Normalization is keypath.normalize's: NFC and space-collapsing only (ko
  has no case, and NFKC is never used), so halfwidth, archaic and
  conjoining jamo are never mapped through compatibility equivalents.
- A word is a maximal run of precomposed syllables U+AC00-U+D7A3 and
  modern compatibility jamo U+3131-U+3163 (`[가-힣ㄱ-ㅣ]`).  Everything else
  — U+3164 HANGUL FILLER, the archaic jamo U+3165-U+318E, conjoining jamo
  NFC left uncomposed (U+1100-U+11FF, U+A960-U+A97F, U+D7B0-U+D7FF),
  halfwidth jamo U+FFA0-U+FFDC, latin, digits, punctuation — is a
  separator, so it rides as a tier-3 literal.
- The same word runs are the source tokenizer of translation chains
  (ko>en and the pivots through it).
- ko is SPACED (keypath.surfaces.base.SPACED).
"""
from __future__ import annotations

import re

from keypath.surfaces.base import Language, Token, regex_tokens

# U+AC00-U+D7A3 and U+3131-U+3163
_WORD = re.compile("[가-힣ㄱ-ㅣ]+")


def tokenize(text: str) -> list[Token]:
    return regex_tokens(text, _WORD)


LANGUAGE = Language(code="ko", default_layout="ko_dubeolsik", tokenize=tokenize)
