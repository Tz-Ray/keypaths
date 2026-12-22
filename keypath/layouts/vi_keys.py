"""Vietnamese key schemes (docs/10 §6.1-§6.5, §8.2): what Telex (and a
later VNI table) share.

A scheme is one key table, `name<TAB>keys` (§6.1): the seven modified
letters â ă ê ô ơ ư đ, each typed as its base letter then a *modifier key*,
and the five tones by name, each one key.  Every syllable is typed over
the one syllable grammar G of `vi_syllables.tsv` (§6.2).

- **E** (§6.3) types each letter of a syllable in order: its base letter,
  then its modifier key if it is modified, then its tone key if it carries
  the tone.  So the key string records where the mark sits (hòa `hofa`,
  hoà `hoaf`); there is no placement heuristic.  `keys_for_syllable` is E
  over G (the loader's `keys_by_syllable`); `letters_keys` is the same
  rule letter by letter over any string of Vietnamese letters.
- **D** (§6.4) is one pinned left-to-right pass.  State: a list of cells
  (base, modified letter or none, tone or none).  For each key k:
  1. if the last cell is unmodified and untoned and (its base, k) is a
     modifier pair of the table, modify it;
  2. else if the last cell's base is one of `a e i o u y`, k is a tone
     key and no cell has a tone yet, give the last cell that tone;
  3. else if k is in `a`-`z`, append a new cell;
  4. else D is undefined.
  D(chunk) is the NFC concatenation of the cells.  `step` is one key of
  that pass; `decode_keys` folds the same rules over a chunk in linear
  time.
- **A unit** (§6.5) is well-formed iff D(c) is defined, D(c) ∈ G and
  E(D(c)) = c; it reads D(c).  `syllable_for_keys` checks the three
  conditions in that order and rejects with §8.2's fixed message for the
  first that fails, built only from the chunk, D and E.  The (c) guard
  cannot fire (each cell's keys are its base, its modifier, its tone,
  which is what E emits); it is kept, and tested, as §8.2 asks.

The derived maps are cached per resolved table paths (07 §1.6).
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from types import MappingProxyType
from typing import Mapping, Sequence

from keypath.errors import LayoutError
from keypath.tables import VI_MODIFIED_LETTERS, VI_TONE_MARKS, table_path, vi_keys_at

SYLLABLES_FILE = "vi_syllables.tsv"
LOWER = "abcdefghijklmnopqrstuvwxyz"
LETTER_KEYS = frozenset(LOWER)      # §6.4 rule 3: a new cell for a letter a-z
VOWEL_BASES = frozenset("aeiouy")   # §6.4 rule 2: a tone lands only on these
# §6.1: a modified letter's first key is its base letter
BASE_OF: Mapping[str, str] = MappingProxyType(
    dict(zip(VI_MODIFIED_LETTERS, "aaeooud", strict=True)))

# One D cell: (base letter, modified letter or "", combining tone mark or "").
Cell = tuple[str, str, str]


@dataclass(frozen=True)
class SchemeMaps:
    """What D and E read, derived from one key table (and G's)."""

    modifier_pairs: Mapping[tuple[str, str], str]  # (base, modifier key) -> letter
    tone_by_key: Mapping[str, str]                 # tone key -> combining mark
    keys_by_letter: Mapping[str, str]              # every vi letter -> its E keys
    keys_by_syllable: Mapping[str, str]            # E over G, code point order


@lru_cache(maxsize=None)
def _maps_at(table_file: str, path: str, syllables_path: str) -> SchemeMaps:
    """The maps of the key table at `path` over the G of `syllables_path`
    (keyed by both resolved paths, 07 §1.6).  Refuses a table on which D
    could not be one function: two letters on one modifier pair, a modifier
    pair or tone key that is not one key after a base letter, a tone key
    shared with another tone."""
    table = vi_keys_at(path, syllables_path)
    pairs: dict[tuple[str, str], str] = {}
    for letter in VI_MODIFIED_LETTERS:
        keys = table.letter_keys[letter]
        base = BASE_OF[letter]
        if len(keys) != 2 or keys[0] != base:
            raise LayoutError(
                f"{table_file}: {letter} must be typed as its base letter {base!r} and one "
                f"modifier key, not {keys!r} (docs/10 §6.1)")
        if (base, keys[1]) in pairs:
            raise LayoutError(
                f"{table_file}: {pairs[(base, keys[1])]} and {letter} are both typed "
                f"{keys!r}, so D could not tell them apart")
        pairs[(base, keys[1])] = letter
    tones: dict[str, str] = {}
    for name, mark in VI_TONE_MARKS.items():
        key = table.tone_keys[mark]
        if len(key) != 1 or key in tones:
            raise LayoutError(
                f"{table_file}: the tone {name} must be one key of its own, not {key!r}")
        tones[key] = mark
    letters: dict[str, str] = {}
    plain = [*LOWER, *VI_MODIFIED_LETTERS]
    for letter in plain:
        letters[letter] = table.letter_keys.get(letter, letter)
    for letter in plain:
        if BASE_OF.get(letter, letter) not in VOWEL_BASES:
            continue
        for key, mark in tones.items():
            letters[unicodedata.normalize("NFC", letter + mark)] = letters[letter] + key
    return SchemeMaps(
        modifier_pairs=MappingProxyType(pairs),
        tone_by_key=MappingProxyType(tones),
        keys_by_letter=MappingProxyType(dict(sorted(letters.items()))),
        keys_by_syllable=table.keys_by_syllable,
    )


@dataclass(frozen=True)
class KeyScheme:
    """One Vietnamese key table and the texts that name it.

    layout_id:  the layout keys name (`vi_telex`).
    table_file: its key table (`vi_telex.tsv`).
    name:       how §8.2's messages name it ("Telex").
    example:    §8.2 (b)'s constant example, E(việt) (`vieejt`).
    undefined:  the note D's rule-4 message ends with.
    """

    layout_id: str
    table_file: str
    name: str
    example: str
    undefined: str

    def maps(self) -> SchemeMaps:
        """The maps of the key table and G under the current tables root.
        Every method takes an optional `maps` so a caller walking many
        units resolves the table paths once."""
        return _maps_at(self.table_file, table_path(self.table_file), table_path(SYLLABLES_FILE))

    # ------------------------------------------------------------------ E

    def keys_for_syllable(self, syllable: str, maps: SchemeMaps | None = None) -> str:
        """E(syllable) for a syllable of G, else LayoutError."""
        keys = (self.maps() if maps is None else maps).keys_by_syllable.get(syllable)
        if keys is None:
            raise LayoutError(
                f"{syllable!r} is not a syllable of G ({SYLLABLES_FILE}), so it is not "
                f"typable on {self.layout_id}")
        return keys

    def letters_keys(self, text: str, maps: SchemeMaps | None = None) -> str:
        """E's rule letter by letter, over any string of Vietnamese letters."""
        keys_by_letter = (self.maps() if maps is None else maps).keys_by_letter
        out: list[str] = []
        for ch in text:
            keys = keys_by_letter.get(ch)
            if keys is None:
                raise LayoutError(f"{ch!r} in {text!r} is not a Vietnamese letter")
            out.append(keys)
        return "".join(out)

    # ------------------------------------------------------------------ D

    @staticmethod
    def _rule(last: Cell | None, toned: bool, key: str, m: SchemeMaps
              ) -> tuple[Cell, bool] | None:
        """D's rules for one key (§6.4), given the last cell (None before
        the first) and whether any cell has a tone yet: (the cell the key
        makes, whether it replaces the last cell rather than being
        appended), or None where D is undefined (rule 4).  A tone once
        given is never taken back (rules 1 and 2 need an untoned cell), so
        `toned` is one flag the fold keeps, not a scan of every cell."""
        if last is not None:
            base, modified, tone = last
            if not modified and not tone:                                       # rule 1
                letter = m.modifier_pairs.get((base, key))
                if letter is not None:
                    return (base, letter, ""), True
            mark = m.tone_by_key.get(key)
            if mark is not None and base in VOWEL_BASES and not toned:          # rule 2
                return (base, modified, mark), True
        if key in LETTER_KEYS:                                                   # rule 3
            return (key, "", ""), False
        return None                                                              # rule 4

    def step(self, cells: Sequence[Cell], key: str, maps: SchemeMaps | None = None
             ) -> tuple[Cell, ...] | None:
        """One key of D's pass (§6.4): the cells after `key`, or None where
        D is undefined (rule 4)."""
        m = self.maps() if maps is None else maps
        # rule 2 reads `toned` only for a tone key
        toned = key in m.tone_by_key and any(cell[2] for cell in cells)
        ruled = self._rule(cells[-1] if cells else None, toned, key, m)
        if ruled is None:
            return None
        cell, replaces = ruled
        return (*cells[:-1], cell) if replaces else (*cells, cell)

    def decode_keys(self, keys: str, maps: SchemeMaps | None = None) -> str:
        """D(keys): the NFC concatenation of the cells; LayoutError naming the
        key where D is undefined.  The same rules as `step`, folded over one
        list of cells changed in place, so D is linear in the chunk's length
        (M15 review: rebuilding the cells on every key made it quadratic)."""
        maps = self.maps() if maps is None else maps
        cells: list[Cell] = []
        toned = False
        for i, key in enumerate(keys):
            ruled = self._rule(cells[-1] if cells else None, toned, key, maps)
            if ruled is None:
                raise LayoutError(
                    f"key {key!r} at position {i} cannot follow {keys[:i]!r} "
                    f"({self.undefined})")
            cell, replaces = ruled
            if replaces:
                cells[-1] = cell
            else:
                cells.append(cell)
            toned = toned or bool(cell[2])
        return cells_text(cells)

    def syllable_for_keys(self, chunk: str, maps: SchemeMaps | None = None) -> str:
        """The unit's syllable, D(chunk), iff D is defined, D(chunk) ∈ G and
        E(D(chunk)) = chunk (§6.5); else §8.2's message for the first
        condition that fails."""
        if not chunk:
            raise LayoutError(f"empty unit for {self.layout_id}")
        maps = self.maps() if maps is None else maps
        text = self.decode_keys(chunk, maps)                            # (a)
        canonical = maps.keys_by_syllable.get(text)
        if canonical is None:                                           # (b)
            raise LayoutError(
                f"D({chunk}) = {text} is not a syllable of G; canonical {self.name} types a "
                f"vowel's tone key right after that vowel and its modifier key "
                f"(e.g. việt = {self.example})")
        if canonical != chunk:                                          # (c)
            raise LayoutError(f"D({chunk}) = {text}, whose canonical keys are {canonical}")
        return text


def cells_text(cells: Sequence[Cell]) -> str:
    """The NFC concatenation of D's cells."""
    return unicodedata.normalize(
        "NFC", "".join((modified or base) + tone for base, modified, tone in cells))
