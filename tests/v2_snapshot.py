"""The registry as of v2.0, as literal tuples (docs/10 §1.9, Amendment C).

Registering a surface (M13 on) makes the live registry grow at the end of
each list (docs/10 §1.3). A test that pins a registry-wide fact *as of
v2.0* — a statement in the frozen solve paths 01–06 (and, until M19
replaced them with v3.0 prose tests, a README, catalog or docs/05 claim)
— reads these constants. A test of a layout's own
behaviour, or of a value docs/10 states normatively, reads the live
registry. These are copied from docs/10 §1.3 and the v2.0 code, never
sliced from the live lists; `tests/test_registry.py` asserts that the
live lists start with them.
"""
from __future__ import annotations

# registry.LANGUAGES at v2.0 (language ordinals 0-5)
V2_LANGUAGES: tuple[str, ...] = ("zh", "ja", "es", "en", "ko", "ru")

# registry.SURFACES at v2.0, (language, layout) in order (surface ordinals 0-7)
V2_SURFACES: tuple[tuple[str, str], ...] = (
    ("zh", "zh_daqian"),
    ("zh", "zh_pinyin"),
    ("ja", "ja_romaji"),
    ("es", "es_accent"),
    ("en", "en_identity"),
    ("ko", "ko_dubeolsik"),
    ("zh", "ko_dubeolsik"),
    ("ru", "ru_jcuken"),
)

# registry.registered_layouts() at v2.0: the seven layouts solve paths 01-06 name
V2_LAYOUTS: tuple[str, ...] = (
    "zh_daqian",
    "zh_pinyin",
    "ja_romaji",
    "es_accent",
    "en_identity",
    "ko_dubeolsik",
    "ru_jcuken",
)

# registry.HOPS at v2.0, (source, target) in order
V2_HOPS: tuple[tuple[str, str], ...] = (
    ("en", "zh"),
    ("zh", "en"),
    ("en", "ja"),
    ("ja", "en"),
    ("es", "en"),
    ("en", "es"),
    ("en", "ko"),
    ("ko", "en"),
    ("en", "ru"),
    ("ru", "en"),
)

# the joiner set (SPACED) and the lowercased languages at v2.0
V2_SPACED: frozenset[str] = frozenset({"en", "es", "ko", "ru"})
V2_LOWERED: frozenset[str] = frozenset({"en", "es", "ru"})

# The challenge pack at v2.0 (docs/10 §1.9: M18 breaks the tests that pin
# the pack at six).  A test of a fact about the keys shipped by v2.0 (the
# 108 keys of §2.2 and §10 M14, the six kp1 strings of §2.2, "no shipped key
# names a surface or language added after v2.0") reads these folders; a test
# of the pack as shipped globs puzzles/challenge-*.
V2_CHALLENGES: tuple[str, ...] = (
    "challenge-01",
    "challenge-02",
    "challenge-03",
    "challenge-04",
    "challenge-05",
    "challenge-06",
)
