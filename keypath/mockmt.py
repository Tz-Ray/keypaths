"""mockmt-1: the pinned deterministic local mock translation engine.

Tier-2 patches are computed against THIS engine's output (docs/06 §6);
its behavior is part of the cipher definition and MUST NOT change without
bumping the engine id and recording the spec change in docs/.

Pinned rules (engine id "mockmt-1", direction zh -> en):
1. Scan the zh text left to right with greedy longest-match against the
   CC-CEDICT traditional entries (tables/zh_en_cedict.tsv, merged by
   trad in file order).
2. A matched word contributes its FIRST gloss, normalized (NFC,
   lowercase — the same normalization the en side uses).
3. An unmatched character contributes itself, verbatim, as one token.
4. The output is all tokens joined by single ASCII spaces.

Patches are [start, end, replacement] spans over the back-translated
string, non-overlapping, sorted ascending, computed with
difflib.SequenceMatcher(autojunk=False) — deterministic for fixed inputs.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from keypath.errors import DecodeError
from keypath.tables import cedict

ENGINE_ID = "mockmt-1"

Patch = list[list]  # [[start, end, replacement], ...]


def translate_zh_to_en(text: str) -> str:
    table = cedict()
    tokens: list[str] = []
    i = 0
    while i < len(text):
        matched = None
        for length in range(min(table.max_trad_len, len(text) - i), 0, -1):
            candidate = text[i : i + length]
            if candidate in table.glosses_by_trad:
                matched = candidate
                break
        if matched is not None:
            tokens.append(table.glosses_by_trad[matched][0])
            i += len(matched)
        else:
            tokens.append(text[i])
            i += 1
    return " ".join(tokens)


def make_patch(back_translation: str, source: str) -> Patch:
    matcher = SequenceMatcher(None, back_translation, source, autojunk=False)
    return [
        [i1, i2, source[j1:j2]]
        for tag, i1, i2, j1, j2 in matcher.get_opcodes()
        if tag != "equal"
    ]


def apply_patch(back_translation: str, patch: Patch) -> str:
    out: list[str] = []
    pos = 0
    for span in patch:
        if (
            not isinstance(span, list)
            or len(span) != 3
            or not isinstance(span[0], int)
            or isinstance(span[0], bool)
            or not isinstance(span[1], int)
            or isinstance(span[1], bool)
            or not isinstance(span[2], str)
        ):
            raise DecodeError(f"malformed patch span {span!r}")
        start, end, replacement = span
        if not 0 <= pos <= start <= end <= len(back_translation):
            raise DecodeError(f"patch span {span!r} out of order or out of range")
        try:  # as a tier-3 literal is: decode never returns an ill-formed str
            replacement.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise DecodeError(f"tier-2 patch text in key is not valid Unicode: {exc}") from exc
        out.append(back_translation[pos:start])
        out.append(replacement)
        pos = end
    out.append(back_translation[pos:])
    return "".join(out)
