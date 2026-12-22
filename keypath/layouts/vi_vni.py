"""Vietnamese VNI (docs/10 §6.1-§6.5, M15 stretch): digits that are marks and tones.

The letters are `a`-`z`; every mark is a digit typed right after the letter
it marks.  A modified letter is its base letter then a modifier digit
(`a6` â, `a8` ă, `e6` ê, `o6` ô, `o7` ơ, `u7` ư, `d9` đ), and a tone is
one digit right after the vowel that carries it (`1` sắc, `2` huyền, `3`
hỏi, `4` ngã, `5` nặng), from `tables/vi_vni.tsv`.  A unit is one
syllable of the grammar G (`tables/vi_syllables.tsv`, shared with Telex),
typed by E and read back by the one pinned left-to-right pass D
(keypath.layouts.vi_keys): việt = `vie65t`, hòa = `ho2a`, hoà = `hoa2`.
A digit that neither modifies nor tones the cell before it leaves D
undefined (`vie55`).  E is injective on G, so the layout is a bijection
between G and its key strings: no homophone layer, no index.

The keyboard picture (`INFO`) is the table: the modifier and tone digits,
and the unit rule with worked examples, all read from the tables.
"""
from __future__ import annotations

from keypath.layouts.keyboard import LayoutInfo, Legends, cell_rows, own_legends
from keypath.layouts.vi_keys import LOWER, SYLLABLES_FILE, KeyScheme
from keypath.tables import VI_MODIFIED_LETTERS, VI_TONE_MARKS

LAYOUT_ID = "vi_vni"
TABLE_FILE = "vi_vni.tsv"

# docs/10 §3.1: a-z 1-9
ALPHABET: frozenset[str] = frozenset(LOWER + "123456789")

SCHEME = KeyScheme(
    layout_id=LAYOUT_ID,
    table_file=TABLE_FILE,
    name="VNI",
    example="vie65t",   # §8.2 (b): constant text, E(việt)
    undefined="VNI: a digit must follow the letter it marks",   # §8.2 (a)
)

keys_for_syllable = SCHEME.keys_for_syllable
letters_keys = SCHEME.letters_keys
decode_keys = SCHEME.decode_keys
syllable_for_keys = SCHEME.syllable_for_keys

_SAMPLES = ("việt", "người", "đường", "quốc", "tiếng")


def keyboard_map() -> list[str]:
    """The VNI picture: the §6.1 rows of vi_vni.tsv, the unit rule and E's
    worked examples (hòa and hoà both, §6.3)."""
    maps = SCHEME.maps()
    by_letter = {letter: maps.keys_by_letter[letter] for letter in VI_MODIFIED_LETTERS}
    by_tone = {name: key for key, mark in maps.tone_by_key.items()
               for name, m in VI_TONE_MARKS.items() if m == mark}
    samples = " · ".join(f"{w} = {keys_for_syllable(w)}" for w in _SAMPLES)
    return [
        f"every letter key types its own letter; a digit right after a letter marks it "
        f"({TABLE_FILE}):",
        *cell_rows([
            ["modifiers:", *(f"{keys} {letter}" for letter, keys in by_letter.items())],
            ["tones:", *(f"{by_tone[name]} {name}" for name in VI_TONE_MARKS)],
        ], indent="  "),
        f"unit: one syllable of G ({SYLLABLES_FILE}: {len(maps.keys_by_syllable):,} "
        "syllables), each letter typed as its base, then its modifier digit, then the "
        "tone digit if it carries the tone; any other digit is malformed",
        f"the keys record where the mark sits: hòa = {keys_for_syllable('hòa')}, "
        f"hoà = {keys_for_syllable('hoà')}; one unit per word, no homophone layer",
        "e.g. " + samples,
    ]


def legends() -> dict[str, str]:
    """docs/10 §8.4, from vi_vni.tsv: a-z are their own legends; a tone
    digit is its tone's name (`1` sắc … `5` nặng), a modifier digit the
    letters it makes, in table order (`6` âêô, `7` ơư, `8` ă, `9` đ)."""
    maps = SCHEME.maps()
    out = own_legends(LOWER)
    for letter in VI_MODIFIED_LETTERS:
        digit = maps.keys_by_letter[letter][1]
        out[digit] = out.get(digit, "") + letter
    for name, mark in VI_TONE_MARKS.items():
        for key, m in maps.tone_by_key.items():
            if m == mark:
                out[key] = name
    return dict(sorted(out.items()))


INFO = LayoutInfo(
    id=LAYOUT_ID,
    title="Vietnamese VNI (digits that are marks and tones)",
    keyboard_map=keyboard_map,
    legends=Legends(legends),
)
