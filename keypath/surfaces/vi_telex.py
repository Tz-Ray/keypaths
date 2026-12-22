"""Surface (vi, vi_telex): Vietnamese typed in Telex (docs/10 §3.1, §6, M15).

Route tail `keystroke:vi_telex`, reading `vi_syllables.tsv` and
`vi_telex.tsv`; alphabet `a`-`z`; keyed only (docs/10 §2.1).  A word is a
unit iff it is a syllable of G, typed by E (việt = `vieejt`); every other
word is a tier-3 literal.  A chunk is a unit iff D reads it as a syllable
of G that E types back to the same keys.  Built by `vi.make_surface` over
the Telex scheme (keypath.layouts.vi_telex).
"""
from __future__ import annotations

from keypath.layouts import vi_telex as layout
from keypath.surfaces import vi

LAYOUT = layout.LAYOUT_ID

# docs/10 §3.1: a-z
ALPHABET = layout.ALPHABET

SURFACE = vi.make_surface(layout.SCHEME, ALPHABET)
