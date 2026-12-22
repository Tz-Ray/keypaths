"""ko_hanja homophone edge: hangul syllable <-> hanja (docs/07 §6).

The candidates of a syllable are its single-character entries in libhangul
hanja.txt, in file order (ko_hanja.tsv): position i is the hanja a (zh,
ko_dubeolsik) unit's `homophone_index` i selects.  Which syllable a
character is *typed* as (the §6 reading choice) is an encode-only decision
of the surface (keypath.surfaces.zh_ko_hanja); decode reads the syllable
from the ciphertext and walks `backward`.
"""
from __future__ import annotations

from keypath.edges.base import Edge
from keypath.tables import ko_hanja


class KoHanjaEdge(Edge):
    name = "homophone:ko_hanja"

    def forward(self, value: str) -> tuple[str, ...]:
        """Hanja -> the syllables it has a single-character entry under, in
        the file order of those entries (樂 -> 낙 락 악 요)."""
        return ko_hanja().syllables_by_char.get(value, ())

    def backward(self, value: str) -> tuple[str, ...]:
        """Syllable -> its candidate hanja, hanja.txt file order (국 -> 國 局
        菊 …, 58 in all); () for a syllable hanja.txt never reads."""
        return ko_hanja().candidates_by_syllable.get(value, ())
