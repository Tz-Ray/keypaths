"""The single normalization function (docs/06 §5.5, extended by docs/07 §3
and docs/10 §3.2).

Round-trip equality is defined AFTER this normalization:
`decode(encode(normalize(P))) == normalize(P)` byte-for-byte.

Rules (normative): Unicode NFC (never NFKC); lowercase for en/es and, since
M10, ru (docs/07 §3: NFC first, so Ё U+0401 and Е + U+0308 both become ё
U+0451), since M15, vi (docs/10 §3.2: `VIỆT` and a decomposed việt both
become the precomposed việt) and, since M17, el; for el alone a second NFC
after lowercasing (docs/10 §3.2: capital Ϊ́ / Ϋ́, U+03AA / U+03AB + U+0301,
have no precomposed form, lowercase to ϊ / ϋ + U+0301 and compose here to
ΐ / ΰ, so `ΚΑΪ́ΚΙ` becomes the one word `καΐκι`); runs of ASCII spaces
collapsed to a single space.  zh, ja and ko are never case-folded.
Characters outside a language's supported set are never dropped — they
ride through as tier-3 residuals.

`str.lower` applies Unicode's Final_Sigma rule (`ΟΔΟΣ` → `οδος`, final
ς U+03C2).  Final_Sigma reads the Cased / Case_Ignorable properties of the
code points around a Σ, which change between Unicode versions, so its
result is part of the contract only when every code point around a Σ is
assigned in Unicode 14.0 (CI's Python 3.11); other text may lowercase Σ
differently per implementation but still round-trips within one.
"""
from __future__ import annotations

import re
import unicodedata

LOWERCASE_LANGUAGES = frozenset({"en", "es", "ru", "vi", "el"})

# docs/10 §3.2: the languages normalized with NFC again after lowercasing.
RECOMPOSED_LANGUAGES = frozenset({"el"})

_SPACE_RUN = re.compile(r" {2,}")


def normalize(text: str, language: str) -> str:
    out = unicodedata.normalize("NFC", text)
    if language in LOWERCASE_LANGUAGES:
        out = out.lower()
    if language in RECOMPOSED_LANGUAGES:
        out = unicodedata.normalize("NFC", out)
    return _SPACE_RUN.sub(" ", out)
