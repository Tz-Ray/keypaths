"""el round trip (docs/10 §3.2, §7.1, M17): decode(encode(P)) == P on the el
corpus, typed on every el layout.

`CORPUS` is the el round-trip corpus: `tests/test_type.py::CORPORA` types
it (imported, never copied).  It mixes greetings, every accent (tonos,
dialytika, dialytika-tonos), capitals (a final Σ that lowercases to ς,
`ΚΑΪ́ΚΙ` with its U+0301), Greek punctuation (the question mark U+037E and
the ano teleia U+0387, which NFC folds to `;` and `·`), digits, latin, and
polytonic letters outside the 36 (tier-3).
"""
from __future__ import annotations

import pytest

from keypath import registry
from keypath.keyspec import dumps_key, loads_key
from keypath.normalize import normalize
from keypath.surfaces import el
from keypath.walk import decode, encode

CORPUS = [
    "Καλημέρα, τι κάνεις\u037e",
    "Ευχαριστώ πολύ!",
    "Η θάλασσα είναι ωραία.",
    "Ο σκύλος και η γάτα",
    "ΟΔΟΣ ΣΟΦΟΣ",
    "ΚΑΪ\u0301ΚΙ στο λιμάνι",
    "Ένα προϊόν της Ελλάδας",
    "ψυχή και σώμα\u0387 φίλος",
    "Το 2024 ήταν καλό έτος",
    "Α.Σ. και ΑΣ1",
    "Γεια σου κόσμε, hello world",
    "\u1f08\u03b8\u1fc6\u03bd\u03b1\u03b9 και Αθήνα",
    "Ταΰγετος, αϋπνία, Μαΐου",
]

LAYOUTS = registry.layouts_for("el")


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("text", CORPUS)
def test_round_trip(text: str, layout: str) -> None:
    result = encode(text, source_language="el", layout=layout)
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == normalize(text, "el")
    surface = registry.SURFACES[("el", layout)]
    assert set(result.ciphertext) <= surface.alphabet
    assert "q" not in result.ciphertext


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("text", CORPUS)
def test_every_word_is_one_unit(text: str, layout: str) -> None:
    """§7.1: one unit per word (every word of the 36 letters is typeable),
    no index; every separator but the joiner rides in a tier-3 literal."""
    norm = normalize(text, "el")
    words = [value for kind, value in el.tokenize(norm) if kind == "word"]
    result = encode(text, source_language="el", layout=layout)
    [segment] = result.key["segments"]
    units = [w["units"] for w in segment["words"] if "units" in w]
    assert all(len(u) == 1 and set(u[0]) == {"len"} for u in units)
    assert len(units) == len(words)
    literals = "".join(w["literal"]["text"] for w in segment["words"] if "literal" in w)
    assert not any(ch in el.LETTERS for ch in literals)


def test_the_corpus_has_what_it_claims() -> None:
    norm = [normalize(t, "el") for t in CORPUS]
    words = {v for t in norm for k, v in el.tokenize(t) if k == "word"}
    assert {"οδος", "σοφος", "καΐκι", "προϊόν", "ταΰγετος", "αϋπνία", "μαΐου"} <= words
    assert {"ς", "ΐ", "ΰ", "ϊ", "ϋ"} <= set("".join(words))
    assert any("\u1f00" in t for t in norm)   # polytonic Ἀ lowercases to ἀ, tier-3
    assert any(";" in t for t in norm) and any("\u00b7" in t for t in norm)
    assert any(ch.isdigit() for t in CORPUS for ch in t)
    assert any(ch.isupper() for t in CORPUS for ch in t)
    assert len([w for t in norm for k, w in el.tokenize(t) if k == "word"]) >= 2
