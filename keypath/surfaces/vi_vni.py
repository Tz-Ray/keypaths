"""Surface (vi, vi_vni): Vietnamese typed in VNI (docs/10 §3.1, §6, M15 stretch).

Route tail `keystroke:vi_vni`, reading `vi_syllables.tsv` and
`vi_vni.tsv`; alphabet `a`-`z` `1`-`9`; keyed only (docs/10 §2.1).  A word
is a unit iff it is a syllable of G, typed by E (việt = `vie65t`); every
other word is a tier-3 literal.  A chunk is a unit iff D reads it as a
syllable of G that E types back to the same keys.  Built by
`vi.make_surface` over the VNI scheme (keypath.layouts.vi_vni).
"""
from __future__ import annotations

from keypath.layouts import vi_vni as layout
from keypath.surfaces import vi

LAYOUT = layout.LAYOUT_ID

# docs/10 §3.1: a-z 1-9
ALPHABET = layout.ALPHABET

SURFACE = vi.make_surface(layout.SCHEME, ALPHABET)
