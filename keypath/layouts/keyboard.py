"""Keyboard pictures for `keypath layouts` (docs/07 §8).

A layout's *keyboard map* is the public picture a hint points at: the
pinned table drawn as text.  Every layout module exports a `LayoutInfo`
(`INFO`) whose `keyboard_map()` renders its own table; the registry lists
them (keypath.registry.LAYOUTS).  This module holds the shared drawing
helpers: terminal display width and the US physical key grid every
keystroke layout is typed on.

Each `LayoutInfo` also carries its layout's key *legends* (docs/10 §8.4):
what each key alone means on that layout, derived from the layout's table
at call time (`Legends`).  `keypath layouts A B` compares two of them key
by key, in `US_KEY_ORDER`.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Iterable, Iterator, Mapping, Sequence


class Legends(Mapping[str, str]):
    """A layout's key legends (docs/10 §8.4): key -> what that key alone
    means on the layout (a bopomofo symbol, a jamo, a radical, a tone
    name …, or the key itself).  A layout lacks a key iff the key is not in
    the mapping.  The mapping is derived at every access by `derive`, from
    the layout's table under the current tables root (so it can never
    disagree with the table, and follows KEYPATH_TABLES like every loader).
    """

    def __init__(self, derive: Callable[[], Mapping[str, str]]) -> None:
        self._derive = derive

    def __getitem__(self, key: str) -> str:
        return self._derive()[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._derive())

    def __len__(self) -> int:
        return len(self._derive())

    def __repr__(self) -> str:
        return f"Legends({self._derive.__qualname__})"


def own_legends(keys: Iterable[str]) -> dict[str, str]:
    """docs/10 §8.4's default: every key is its own legend."""
    return {key: key for key in sorted(set(keys))}


@dataclass(frozen=True)
class LayoutInfo:
    """One registered IME layout, as `keypath layouts` shows it.

    id:            the layout id keys name (e.g. "zh_daqian").
    title:         a one-line human name.
    keyboard_map:  the pinned map as text lines, derived from the layout's
                   table at call time (so it can never disagree with it).
    legends:       key -> legend for every key of the layout's alphabet
                   (docs/10 §8.4), usually a `Legends` read from its table.
    """

    id: str
    title: str
    keyboard_map: Callable[[], list[str]]
    legends: Mapping[str, str] = field(compare=False)


# The US physical rows (unshifted), top to bottom, and how far each row
# starts to the right of the one above, in key widths.
US_ROWS: tuple[str, ...] = ("`1234567890-=", "qwertyuiop[]\\", "asdfghjkl;'", "zxcvbnm,./")
# The same keys with Shift, row by row (US keycaps).
US_SHIFTED_ROWS: tuple[str, ...] = ("~!@#$%^&*()_+", "QWERTYUIOP{}|", 'ASDFGHJKL:"', "ZXCVBNM<>?")
# docs/10 §8.4's key order: the four rows, then their shifted keys in the
# same order.
US_KEY_ORDER: str = "".join(US_ROWS) + "".join(US_SHIFTED_ROWS)
_ROW_STAGGER: tuple[float, ...] = (0.0, 1.5, 1.75, 2.25)
_UNMAPPED = "·"


def display_width(text: str) -> int:
    """Terminal columns: East Asian Wide/Fullwidth count 2, combining marks 0."""
    width = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad(text: str, width: int) -> str:
    """Left-align `text` in `width` display columns."""
    return text + " " * max(0, width - display_width(text))


def keyboard_grid(labels: Mapping[str, str], indent: str = "") -> list[str]:
    """The US key grid with each mapped key drawn as `key label`.

    Rows keep their physical stagger.  Unmapped keys at a row's ends are
    trimmed; unmapped keys inside a row are drawn `key ·`; a row with no
    mapped key is omitted.  Every key of `labels` must be on the grid.
    """
    off_grid = sorted(set(labels) - set("".join(US_ROWS)))
    if off_grid:
        raise ValueError(f"keys not on the US grid: {off_grid}")
    cells = {k: f"{k} {label}" for k, label in labels.items()}
    cell_width = max((display_width(c) for c in cells.values()), default=1) + 2
    rows: list[tuple[int, str]] = []
    for row, stagger in zip(US_ROWS, _ROW_STAGGER):
        mapped = [i for i, k in enumerate(row) if k in labels]
        if not mapped:
            continue
        first, last = mapped[0], mapped[-1]
        offset = round(stagger * cell_width) + first * cell_width
        parts = [cells.get(k, f"{k} {_UNMAPPED}") for k in row[first : last + 1]]
        rows.append((offset, "".join(pad(p, cell_width) for p in parts[:-1]) + parts[-1]))
    left = min((offset for offset, _ in rows), default=0)
    return [indent + " " * (offset - left) + body for offset, body in rows]


def cell_rows(
    groups: Iterable[Sequence[str]], indent: str = "", gap: int = 2
) -> list[str]:
    """Rows of cells padded to one common display width (a text table)."""
    rows = [list(g) for g in groups]
    width = max((display_width(c) for r in rows for c in r), default=0) + gap
    return [
        indent + "".join(pad(c, width) for c in r[:-1]) + (r[-1] if r else "")
        for r in rows
    ]


def describe_alphabet(chars: Iterable[str]) -> str:
    """'a-z 0-9 , - . / ;': letter and digit runs as ranges, the rest one
    by one in code point order (a range of punctuation would misread)."""
    remaining = sorted(set(chars))
    parts: list[str] = []
    for lo, hi in (("a", "z"), ("A", "Z"), ("0", "9")):
        run = [c for c in remaining if lo <= c <= hi]
        remaining = [c for c in remaining if not lo <= c <= hi]
        i = 0
        while i < len(run):
            j = i
            while j + 1 < len(run) and ord(run[j + 1]) == ord(run[j]) + 1:
                j += 1
            if j - i >= 2:
                parts.append(f"{run[i]}-{run[j]}")
            else:
                parts.extend(run[i : j + 1])
            i = j + 1
    parts.extend(remaining)
    return " ".join(parts)
