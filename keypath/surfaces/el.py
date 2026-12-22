"""The el language (docs/10 §3.2, M17): its text domain.

- Normalization is keypath.normalize's: NFC, then lowercase (el is a
  lowercased language, like en, es, ru and vi), then NFC again (el alone),
  then space-collapsing.  So `ΚΑΪ́ΚΙ` (capital Ϊ + U+0301, which has no
  precomposed form) becomes the one word `καΐκι`, and `ΟΔΟΣ` becomes
  `οδος` with a final ς (U+03C2, Unicode's Final_Sigma rule).
- A word is a maximal run of the 36 letters `LETTERS`: `α`-`ω`
  (U+03B1-U+03C9, which includes ς U+03C2) and the 11 accented letters
  ά έ ή ί ό ύ ώ ϊ ϋ ΐ ΰ.  Everything else — polytonic letters, capitals
  with no lowercase form, Greek punctuation (the ano teleia, the Greek
  question mark, which NFC folds to `;`), latin, digits, a combining mark
  NFC cannot compose — is a separator, so it rides as a tier-3 literal.
- The same word runs are the source tokenizer of translation chains (el>en
  and the pivots through en, docs/10 §3.2, §7.3).
- el is SPACED (keypath.surfaces.base.SPACED).
"""
from __future__ import annotations

import re

from keypath.surfaces.base import Language, Token, regex_tokens

# docs/10 §3.2's 36 letters, in its order: α-ω (U+03B1-U+03C9, ς included),
# then the accented ones (each one NFC code point).
ACCENTED_LETTERS = "άέήίόύώϊϋΐΰ"
LETTERS: frozenset[str] = frozenset(
    [chr(cp) for cp in range(0x03B1, 0x03CA)] + list(ACCENTED_LETTERS)
)

_WORD = re.compile("[α-ω" + ACCENTED_LETTERS + "]+")


def is_word(text: str) -> bool:
    """True iff `text` (already normalized) is one whole el word."""
    return _WORD.fullmatch(text) is not None


def tokenize(text: str) -> list[Token]:
    return regex_tokens(text, _WORD)


LANGUAGE = Language(code="el", default_layout="el_greek", tokenize=tokenize)
