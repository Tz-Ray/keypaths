"""ja_romaji layout: kana <-> romaji per the pinned table (docs/06 §4.2).

Pinned rules: っ = doubled following consonant (kk, tt, ss, …); ん = nn;
long vowels spelled out kana-wise; し=shi ち=chi つ=tsu ふ=fu じ=ji;
ぢ=di づ=du (keeps romaji -> kana unambiguous).  A single 'n' is never a
token, so 'nn' always reads as ん and doubled consonants always read as っ.

In inline selector mode a ja ciphertext unit is the romaji run plus one
digit 1-9 (the public candidate selector); romaji itself never contains
digits, so the trailing digit is unambiguous.
"""
from __future__ import annotations

import re
from functools import lru_cache

from keypath.errors import LayoutError
from keypath.layouts.keyboard import LayoutInfo, Legends, cell_rows, own_legends
from keypath.tables import ja_romaji_at, table_path

LAYOUT_ID = "ja_romaji"

_ROMAJI_RUN = re.compile(r"[a-z]+")
_VOWELS = frozenset("aiueo")


def _maps() -> tuple[dict[str, str], dict[str, str], int, int]:
    return _maps_at(table_path("ja_romaji.tsv"))


@lru_cache(maxsize=None)
def _maps_at(path: str) -> tuple[dict[str, str], dict[str, str], int, int]:
    """Keyed by the resolved table path (docs/07 §1.6)."""
    kana_to_romaji = dict(ja_romaji_at(path).kana_to_romaji)
    romaji_to_kana = {r: k for k, r in kana_to_romaji.items()}
    max_kana = max(len(k) for k in kana_to_romaji)
    max_romaji = max(len(r) for r in romaji_to_kana)
    return kana_to_romaji, romaji_to_kana, max_kana, max_romaji


def kana_to_romaji(reading: str) -> str:
    """とうきょう -> 'toukyou'; きって -> 'kitte'.  LayoutError if the
    reading contains unsupported kana or an unrepresentable っ."""
    table, _, max_kana, _ = _maps()
    out: list[str] = []
    i = 0
    while i < len(reading):
        if reading[i] == "っ":
            rest = _kana_token(reading, i + 1, table, max_kana)
            if rest is None:
                raise LayoutError(
                    f"っ with no following syllable in reading {reading!r}"
                )
            _, romaji = rest
            if romaji[0] in _VOWELS or romaji[0] == "n":
                raise LayoutError(
                    f"っ before {romaji!r} is not representable in reading {reading!r}"
                )
            out.append(romaji[0])
            i += 1
            continue
        token = _kana_token(reading, i, table, max_kana)
        if token is None:
            raise LayoutError(f"unsupported kana {reading[i]!r} in reading {reading!r}")
        length, romaji = token
        out.append(romaji)
        i += length
    if not out:
        raise LayoutError("empty reading")
    return "".join(out)


def _kana_token(
    reading: str, i: int, table: dict[str, str], max_kana: int
) -> tuple[int, str] | None:
    for length in range(min(max_kana, len(reading) - i), 0, -1):
        chunk = reading[i : i + length]
        if chunk in table:
            return length, table[chunk]
    return None


def romaji_to_kana(keys: str) -> str:
    """'toukyou' -> とうきょう.  Shape validation; raises LayoutError."""
    _, table, _, max_romaji = _maps()
    if not keys or not _ROMAJI_RUN.fullmatch(keys):
        raise LayoutError(f"unit {keys!r} is not a lowercase romaji run")
    out: list[str] = []
    i = 0
    while i < len(keys):
        c = keys[i]
        if (
            c not in _VOWELS
            and i + 1 < len(keys)
            and keys[i + 1] == c
            and keys[i : i + 2] != "nn"
        ):
            out.append("っ")
            i += 1
            continue
        matched = None
        for length in range(min(max_romaji, len(keys) - i), 0, -1):
            chunk = keys[i : i + length]
            if chunk in table:
                matched = (length, table[chunk])
                break
        if matched is None:
            raise LayoutError(f"unparseable romaji at {keys[i:]!r} in unit {keys!r}")
        length, kana = matched
        out.append(kana)
        i += length
    return "".join(out)


# ============================================================ keyboard map

TABLE_FILE = "ja_romaji.tsv"


def keyboard_map() -> list[str]:
    """The romaji picture (docs/07 §8): the pinned kana -> romaji table in
    file order, one gojūon row per line (a line starts at each romaji
    ending in `a`), then the pinned spelling rules with examples computed
    from the table."""
    table, _, _, _ = _maps()
    groups: list[list[str]] = []
    for kana, romaji in table.items():
        if not groups or romaji.endswith("a"):
            groups.append([])
        groups[-1].append(f"{kana} {romaji}")
    return [
        f"kana -> romaji ({TABLE_FILE}):",
        *cell_rows(groups, indent="  "),
        f"っ doubles the next consonant (きって = {kana_to_romaji('きって')}); "
        f"ん is always nn (ほん = {kana_to_romaji('ほん')}); long vowels are "
        f"spelled kana by kana (とうきょう = {kana_to_romaji('とうきょう')})",
        "a unit is one word's romaji run; its kana reading's SKK candidates "
        "are ranked in ja_skk.tsv file order",
        "inline selector mode: one trailing digit 1-9 publicly picks "
        "candidate 1-9 (the key then carries no homophone_index)",
    ]


# docs/06 §4.2, 07 §4: the keys this layout types (romaji a-z, the inline
# selector digits 1-9).
KEYS = "abcdefghijklmnopqrstuvwxyz123456789"


def legends() -> dict[str, str]:
    """docs/10 §8.4: every key is its own legend (romaji letters, and the
    selector digits, which pick a candidate only at the end of a unit)."""
    return own_legends(KEYS)


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Japanese romaji IME (kana <-> romaji, SKK kanji candidates)",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
