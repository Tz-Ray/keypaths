"""Vietnamese Telex (docs/10 §6.1-§6.5, M15): letters that are marks and tones.

Every key is a letter `a`-`z`.  A modified letter is its base letter then a
modifier key (`aa` â, `aw` ă, `ee` ê, `oo` ô, `ow` ơ, `uw` ư, `dd` đ), and
a tone is one letter typed right after the vowel that carries it (`s`
sắc, `f` huyền, `r` hỏi, `x` ngã, `j` nặng), from `tables/vi_telex.tsv`.
A unit is one syllable of the grammar G (`tables/vi_syllables.tsv`),
typed by E and read back by the one pinned left-to-right pass D
(keypath.layouts.vi_keys): việt = `vieejt`, hòa = `hofa`, hoà = `hoaf`.
E is injective on G, so the layout is a bijection between G and its key
strings: no homophone layer, no index.

The keyboard picture (`INFO`) is the table: the modifier and tone keys,
and the unit rule with worked examples, all read from the tables.
"""
from __future__ import annotations

from keypath.layouts.keyboard import LayoutInfo, Legends, cell_rows, own_legends
from keypath.layouts.vi_keys import LOWER, SYLLABLES_FILE, KeyScheme
from keypath.tables import VI_MODIFIED_LETTERS, VI_TONE_MARKS

LAYOUT_ID = "vi_telex"
TABLE_FILE = "vi_telex.tsv"

# docs/10 §3.1: a-z
ALPHABET: frozenset[str] = frozenset(LOWER)

SCHEME = KeyScheme(
    layout_id=LAYOUT_ID,
    table_file=TABLE_FILE,
    name="Telex",
    example="vieejt",   # §8.2 (b): constant text, E(việt)
    undefined="Telex types only the letters a-z",
)

keys_for_syllable = SCHEME.keys_for_syllable
letters_keys = SCHEME.letters_keys
decode_keys = SCHEME.decode_keys
syllable_for_keys = SCHEME.syllable_for_keys

_SAMPLES = ("việt", "người", "đường", "quốc", "tiếng")


def keyboard_map() -> list[str]:
    """The Telex picture: the §6.1 rows of vi_telex.tsv, the unit rule and
    E's worked examples (hòa and hoà both, §6.3)."""
    maps = SCHEME.maps()
    by_letter = {letter: maps.keys_by_letter[letter] for letter in VI_MODIFIED_LETTERS}
    by_tone = {name: key for key, mark in maps.tone_by_key.items()
               for name, m in VI_TONE_MARKS.items() if m == mark}
    samples = " · ".join(f"{w} = {keys_for_syllable(w)}" for w in _SAMPLES)
    return [
        f"every key types its own letter; a modifier or tone key right after a "
        f"letter marks it ({TABLE_FILE}):",
        *cell_rows([
            ["modifiers:", *(f"{keys} {letter}" for letter, keys in by_letter.items())],
            ["tones:", *(f"{by_tone[name]} {name}" for name in VI_TONE_MARKS)],
        ], indent="  "),
        f"unit: one syllable of G ({SYLLABLES_FILE}: {len(maps.keys_by_syllable):,} "
        "syllables), each letter typed as its base, then its modifier key, then the "
        "tone key if it carries the tone",
        f"the keys record where the mark sits: hòa = {keys_for_syllable('hòa')}, "
        f"hoà = {keys_for_syllable('hoà')}; one unit per word, no homophone layer",
        "e.g. " + samples,
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4: every key is its own legend (a Telex modifier or tone
    key is a letter, which marks only the letter before it)."""
    return own_legends(ALPHABET)


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Vietnamese Telex (letters that are marks and tones)",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
