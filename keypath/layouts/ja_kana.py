"""JIS kana layout (docs/10 §5, M16): Japanese typed kana by kana on the
JIS kana keyboard, read at US key positions, as Mozc's macOS kana table.

`tables/ja_kana.tsv` (authored, MIT) gives each of 77 kana its keys: the
kana of ja_romaji.tsv's kana column plus っ.  A one-key row is a key's own
kana, the shift layer included (`V` ゐ, `Z` っ, `+` ゑ, `)` を, `&` ゃ,
`*` ゅ, `(` ょ); a voiced kana is its base key + `[` (が = `t[`), a
semi-voiced one its base key + `]` (ぱ = `f]`).

The layout types exactly the readings ja_romaji types (docs/10 §5):
forward(reading) is defined iff ja_romaji's `kana_to_romaji(reading)` is,
and is then the concatenation of the per-kana keys.  backward(keys)
parses left to right, taking a two-key entry (`base[`, `base]`) before a
one-key entry, and fails on any other key sequence or when the kana it
reads is not typeable by that rule (a lone `[`, ゔ `4[`, a stray small
ゃ, a final っ …).  Digits are kana here, so the layout has no inline
selector: a trailing digit is always a kana key.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from keypath.errors import LayoutError, TableMismatchError
from keypath.layouts import ja_romaji
from keypath.layouts.keyboard import (
    US_KEY_ORDER,
    US_ROWS,
    US_SHIFTED_ROWS,
    LayoutInfo,
    Legends,
    keyboard_grid,
)
from keypath.tables import ja_kana_at, table_path
from keypath.tables import ja_romaji as _romaji_table

LAYOUT_ID = "ja_kana"
TABLE_FILE = "ja_kana.tsv"
# docs/10 §5's INFO string, then what the layout's units choose among
TITLE = "JIS kana on a US keyboard, as Mozc's macOS kana table (SKK kanji candidates)"

# docs/10 §5: the 54 symbols &'()*+,-./ 0-9 ;=VZ[\] ` a-z
ALPHABET = frozenset(
    "&'()*+,-./" + "0123456789" + ";=VZ[\\]" + "`" + "abcdefghijklmnopqrstuvwxyz"
)

# The combining voicing marks a two-key row's second key adds, and the
# spacing marks a key legend shows for them (゛ U+309B, ゜ U+309C).
_SPACING_MARK = {"\u3099": "\u309b", "\u309a": "\u309c"}


@dataclass(frozen=True)
class _KanaMaps:
    keys_by_kana: dict[str, str]
    kana_by_one_key: dict[str, str]
    kana_by_two_keys: dict[str, str]
    mark_by_key: dict[str, str]   # `[` -> ゛, `]` -> ゜ (the two-key rows' second keys)


def _maps() -> _KanaMaps:
    return _maps_at(table_path(TABLE_FILE))


@lru_cache(maxsize=None)
def _maps_at(path: str) -> _KanaMaps:
    """The table and its inverse, keyed by the resolved table path (docs/07
    §1.6).  A table whose rows are not one or two keys each, whose keys
    repeat, or whose two-key rows are not a one-key kana plus one voicing
    key cannot be parsed back one way, so it is refused, naming the table."""
    keys_by_kana = dict(ja_kana_at(path).keys_by_kana)
    one: dict[str, str] = {}
    two: dict[str, str] = {}
    marks: dict[str, str] = {}
    for kana, keys in keys_by_kana.items():
        if len(keys) not in (1, 2):
            raise TableMismatchError(f"{TABLE_FILE}: {kana} has {len(keys)} keys, not 1 or 2")
        target = one if len(keys) == 1 else two
        if keys in target:
            raise TableMismatchError(f"{TABLE_FILE}: the keys {keys!r} are on more than one row")
        target[keys] = kana
    for keys, kana in two.items():
        decomposed = unicodedata.normalize("NFD", kana)
        mark = _SPACING_MARK.get(decomposed[1:])
        if (mark is None or keys_by_kana.get(decomposed[0]) != keys[0]
                or marks.get(keys[1], mark) != mark):
            raise TableMismatchError(
                f"{TABLE_FILE}: {kana} = {keys!r} is not its base kana's key plus one "
                "voicing key")
        marks[keys[1]] = mark
    if set(marks) & set(one):
        raise TableMismatchError(f"{TABLE_FILE}: a voicing key is also a kana key")
    return _KanaMaps(keys_by_kana, one, two, marks)


def _untypeable(reading: str) -> str:
    """Why ja_romaji's rule (docs/06 §4.2, which decides what both ja
    layouts type) cannot type `reading`, said in kana: the first kana at
    which it fails.  Only called once that rule has refused the reading."""
    table = _romaji_table().kana_to_romaji

    def token(i: int) -> str | None:
        return next((reading[i:i + n] for n in (2, 1)
                     if len(reading[i:i + n]) == n and reading[i:i + n] in table), None)

    i = 0
    while i < len(reading):
        if reading[i] == "っ":
            following = token(i + 1)
            if following is None:
                return ("っ must come before the kana it doubles" if i + 1 == len(reading)
                        else f"っ cannot come before {reading[i + 1]}")
            if table[following][0] in "aiueon":
                return f"っ cannot come before {following} (no consonant to double)"
            i += 1
            continue
        found = token(i)
        if found is None:
            return f"{reading[i]} cannot stand here (a small ゃ ゅ ょ follows a kana it combines with)"
        i += len(found)
    return "the reading cannot be typed"


def kana_to_keys(reading: str) -> str:
    """とうきょう -> 's4g(4'.  Defined iff ja_romaji's kana_to_romaji(reading)
    is (docs/10 §5): LayoutError otherwise, or for a kana with no key."""
    try:
        ja_romaji.kana_to_romaji(reading)
    except LayoutError as exc:
        raise LayoutError(f"reading {reading!r} cannot be typed: {_untypeable(reading)}") from exc
    keys = _maps().keys_by_kana
    missing = [ch for ch in reading if ch not in keys]
    if missing:
        raise LayoutError(f"kana {missing[0]!r} in reading {reading!r} has no key on layout "
                          f"{LAYOUT_ID}")
    return "".join(keys[ch] for ch in reading)


def keys_to_kana(keys: str) -> str:
    """'s4g(4' -> とうきょう.  Left to right, a two-key entry (a base key and
    its voicing key) before a one-key entry; LayoutError on any other key
    sequence, and when the kana read cannot be typed (docs/10 §5)."""
    maps = _maps()
    if not keys:
        raise LayoutError("empty keystroke unit")
    out: list[str] = []
    i = 0
    while i < len(keys):
        pair = keys[i:i + 2]
        if len(pair) == 2 and pair in maps.kana_by_two_keys:
            out.append(maps.kana_by_two_keys[pair])
            i += 2
            continue
        key = keys[i]
        if key in maps.kana_by_one_key:
            out.append(maps.kana_by_one_key[key])
            i += 1
            continue
        if key in maps.mark_by_key:
            before = f"after {keys[i - 1]!r} " if i else "at the start "
            raise LayoutError(
                f"key {key!r} ({maps.mark_by_key[key]}) at position {i} of unit {keys!r} "
                f"voices no kana {before}on layout {LAYOUT_ID}")
        raise LayoutError(f"key {key!r} is not on layout {LAYOUT_ID}")
    kana = "".join(out)
    try:
        ja_romaji.kana_to_romaji(kana)
    except LayoutError:
        raise LayoutError(
            f"unit {keys!r} reads {kana!r}, which cannot be typed: {_untypeable(kana)}") from None
    return kana


# ============================================================ keyboard map

def legends() -> dict[str, str]:
    """docs/10 §8.4: each key's kana (ja_kana.tsv's one-key rows, the shift
    layer included).  §8.4's kana override covers only the one-key rows, so
    `[` and `]` (on no one-key row: they only voice the kana before them)
    fall to its default and are their own legends."""
    maps = _maps()
    return {**maps.kana_by_one_key, **{key: key for key in maps.mark_by_key}}


def picture_labels() -> dict[str, str]:
    """What the keyboard picture draws on each key: its legend, except that
    the voicing keys `[` and `]` show the marks ゛ and ゜ they add (derived
    from the two-key rows).  The picture is INFO (docs/10 §5); the legends
    `keypath layouts A B` compares are `legends()`."""
    maps = _maps()
    return {**legends(), **maps.mark_by_key}


def keyboard_map() -> list[str]:
    """The kana picture: the key grid with each unshifted key's kana (and the
    voicing keys' marks), the shift layer, the voicing rule with examples,
    and the unit shape, all derived from ja_kana.tsv."""
    maps = _maps()
    labels = picture_labels()
    grid_keys = set("".join(US_ROWS))
    unshifted = {k: v for k, v in labels.items() if k in grid_keys}
    base_of = dict(zip("".join(US_SHIFTED_ROWS), "".join(US_ROWS)))
    shifted = [f"{k} {labels[k]} (Shift {base_of[k]})" for k in US_KEY_ORDER
               if k in labels and k not in grid_keys]
    voiced = [kana for kana in maps.keys_by_kana
              if len(maps.keys_by_kana[kana]) == 2]
    by_mark: dict[str, list[str]] = {}
    for kana in voiced:
        by_mark.setdefault(maps.keys_by_kana[kana][1], []).append(
            f"{kana} {maps.keys_by_kana[kana]}")
    rule = " · ".join(
        f"base key + {mark_key} ({maps.mark_by_key[mark_key]}): " + " ".join(examples[:3])
        + (f" … ({len(examples)} kana)" if len(examples) > 3 else "")
        for mark_key, examples in sorted(by_mark.items()))
    return [
        f"keyboard ({TABLE_FILE}), each key drawn as `key kana`:",
        *keyboard_grid(unshifted, indent="  "),
        "shift layer: " + " · ".join(shifted),
        f"voiced kana: {rule}",
        "a unit is one word's kana, key by key: the readings, SKK candidates and "
        "indices are ja_romaji's; digits are kana, so there is no inline selector",
    ]


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title=TITLE,
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
