"""The conformance kit (docs/10 §9.4, additive): plain functions that every
registered surface and hop must pass.

`check_surface(s)` and `check_hop(h)` are parametrized over
`registry.SURFACES` and `registry.HOPS` by `test_conformance.py`, so a new
surface needs no new test code.  A new hop needs one line in `HOP_SOURCES`
(the map behind its `edge.forward`); a test holds that map equal to the
registry, so a hop without one fails loudly.  The kit reads the live
registry and tables only and never imports `scripts/analysis.py`.

check_surface(s) runs, in this order:

1. **registration**: `s` is the registry's surface for its (language,
   layout); its route tail is non-empty, has no `translate:` step and
   `validate_key` accepts it for that pair; `keyed` is one of its selector
   modes, all of which walk knows; its alphabet is non-empty single
   characters without a space, with `\\` only on ja_kana (docs/10 §1.5);
   the current edition lists every table it reads; `units` is set.
2. **closure and identity**, exhaustive over `s.units()`: every keys
   string is non-empty and inside the alphabet; `decode_unit(keys)` with
   the unit's index (or none) returns the text; with an index,
   `unit_candidates(keys).candidates[index]` is the text too.
3. **seeded samples** (`SAMPLES` per population, or all of a smaller one)
   through `encode` and `decode`: SKK (reading, index) pairs on a surface
   that reads ja_skk.tsv, and the headwords of the surface language's
   lexicon tables (`lexicon_tables`).  Each sample is encoded natively on
   the surface, in its selector modes in turn; the ciphertext must be
   inside the alphabet (closure of the encoder) and decode, from the key's
   JSON, must return the normalized text.
4. **random chunks**: `RANDOM_CHUNKS` strings of length 1-8 over the
   surface's own alphabet (they reach the parser) and as many over the
   union of every registered alphabet (they exercise rejection).  In each
   selector mode `unit_candidates` returns a non-empty candidate list or
   raises a `KeypathError`, nothing else.

check_hop(h) checks the hop's registration, then encodes `SAMPLES` of its
source words (or all) from the hop's source language onto its target,
rotating through the target's layouts, and decodes them back.  At least
one must cross the hop.

Determinism (§9.4): every population is a list in a fixed order before
sampling: alphabets sorted by code point, SKK (reading, index) pairs and
lexicon headwords in table file order, a hop's source words in the order
of the map behind `edge.forward`.  The random streams are
`random.Random(20260927 + the surface's index in _SURFACE_LIST)` and
`random.Random(20261927 + the hop's index in registry.HOPS)`.  Both orders
are append-only (§1.3).
"""
from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, TypeVar

from keypath import registry, walk
from keypath.editions import current_manifest
from keypath.errors import KeypathError, KeyValidationError
from keypath.keyspec import KEY_VERSION, dumps_key, loads_key, validate_key
from keypath.normalize import normalize
from keypath.surfaces.base import Hop, Surface, UnitCandidates
from keypath.tables import (
    cedict,
    el_en,
    es_en,
    jmdict,
    kengdic,
    ru_en,
    skk,
    table_path,
    tables_sha256,
)

SURFACE_SEED = 20260927
HOP_SEED = 20261927
SAMPLES = 2_000
RANDOM_CHUNKS = 1_000
CHUNK_LENGTHS = (1, 8)
SKK_TABLE = "ja_skk.tsv"
# docs/10 §1.5 (Amendment A): backslash is allowed in this layout only.
BACKSLASH_LAYOUT = "ja_kana"

T = TypeVar("T")

# The source words of each hop: the keys of the map behind its
# `edge.forward`, in that map's order (its "forward-list order", §9.4).
# Every such map is keyed in table file order, first occurrence: a
# headword map by its rows, an English reverse index by the row where its
# English key (a gloss word, or a whole translation for es and ru) first
# appears (never a set's order, which varies with PYTHONHASHSEED;
# test_the_populations_do_not_depend_on_the_hash_seed).
# One line per registered hop, in registry.HOPS order.
HOP_SOURCES: Mapping[tuple[str, str], Callable[[], Iterable[str]]] = {
    ("en", "zh"): lambda: cedict().candidates_by_en,
    ("zh", "en"): lambda: cedict().glosses_by_trad,
    ("en", "ja"): lambda: jmdict().candidates_by_en,
    ("ja", "en"): lambda: jmdict().glosses_by_word,
    ("es", "en"): lambda: es_en().translations_by_es,
    ("en", "es"): lambda: es_en().candidates_by_en,
    ("en", "ko"): lambda: kengdic().candidates_by_en,
    ("ko", "en"): lambda: kengdic().glosses_by_surface,
    ("en", "ru"): lambda: ru_en().candidates_by_en,
    ("ru", "en"): lambda: ru_en().translations_by_ru,
    ("en", "el"): lambda: el_en().candidates_by_en,  # M17 (docs/10 §7.3)
    ("el", "en"): lambda: el_en().translations_by_el,
}


@dataclass(frozen=True)
class SurfaceReport:
    """What check_surface covered."""

    units: int           # (keys, index, text) triples of units()
    unit_keys: int       # distinct keys strings among them
    samples: int         # encode/decode round trips
    parsed_chunks: int   # random chunks unit_candidates accepted


@dataclass(frozen=True)
class HopReport:
    """What check_hop covered."""

    samples: int         # source words round-tripped over the hop
    crossed: int         # of them, those with a word that crossed it


# ============================================================ populations

def surface_ordinal(surface: Surface) -> int:
    """The surface's index in _SURFACE_LIST (its kp1 ordinal, §1.3)."""
    return list(registry.SURFACES).index((surface.language, surface.layout))


def hop_ordinal(hop: Hop) -> int:
    """The hop's index in registry.HOPS order."""
    return list(registry.HOPS).index((hop.source, hop.target))


def union_alphabet() -> list[str]:
    """Every registered alphabet's symbols, sorted by code point."""
    symbols: set[str] = set()
    for surface in registry.SURFACES.values():
        symbols |= surface.alphabet
    return sorted(symbols)


def lexicon_tables(language: str) -> tuple[str, ...]:
    """The lexicon tables whose headwords are `language` words: every table
    a registered hop reads that is named `<language>_en_*.tsv`, in
    registry.HOPS order (zh_en_cedict.tsv for zh; none for en)."""
    names: dict[str, None] = {}
    for hop in registry.HOPS.values():
        for name in hop.tables:
            if name.startswith(f"{language}_en_"):
                names.setdefault(name, None)
    return tuple(names)


@lru_cache(maxsize=None)
def _headwords_at(path: str) -> tuple[str, ...]:
    """Column 0 of a table's data rows, in file order, first occurrence
    kept.  Keyed by the resolved table path (docs/07 §1.6)."""
    seen: dict[str, None] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            headword = line.rstrip("\n").split("\t")[0]
            if headword:
                seen.setdefault(headword, None)
    return tuple(seen)


def lexicon_headwords(language: str) -> list[str]:
    """The headwords of the language's lexicon tables, table file order."""
    words: dict[str, None] = {}
    for name in lexicon_tables(language):
        for word in _headwords_at(table_path(name)):
            words.setdefault(word, None)
    return list(words)


def skk_pairs() -> list[tuple[str, int]]:
    """Every SKK (reading, index) pair, in table file order."""
    return [
        (reading, index)
        for reading, candidates in skk().candidates_by_reading.items()
        for index in range(len(candidates))
    ]


def hop_source_words(hop: Hop) -> list[str]:
    """The hop's source words in its forward-list order."""
    source = HOP_SOURCES.get((hop.source, hop.target))
    assert source is not None, (
        f"{hop.name}: no source-word domain; add the map behind its "
        "edge.forward to HOP_SOURCES in tests/conformance/kit.py"
    )
    return list(source())


def _sample(rng: random.Random, population: Sequence[T]) -> list[T]:
    """SAMPLES members of a list population, or all of a smaller one."""
    if len(population) <= SAMPLES:
        return list(population)
    return rng.sample(population, SAMPLES)


# ============================================================ round trips

def round_trip(
    text: str,
    source: str,
    *,
    route: str,
    layout: str,
    selector_mode: str,
    where: str,
) -> dict[str, Any]:
    """Encode `text` onto (route, layout), decode it back from the key's
    JSON; returns the key.  The ciphertext must be inside the surface's
    alphabet and the decoded text the normalized input."""
    surface = registry.SURFACES[(route, layout)]
    expected = normalize(text, source)
    try:
        result = walk.encode(
            text,
            source,
            route_language=route,
            layout=layout,
            selector_mode=selector_mode,
        )
        decoded = walk.decode(result.ciphertext, loads_key(dumps_key(result.key)))
    except Exception as exc:
        raise AssertionError(
            f"{where}: {text!r} ({selector_mode}) raised {type(exc).__name__}: {exc}"
        ) from exc
    leak = sorted(set(result.ciphertext) - surface.alphabet)
    assert not leak, (
        f"{where}: encoding {text!r} typed {leak}, outside the {layout} "
        "alphabet (an alphabet leak)"
    )
    assert decoded == expected, (
        f"{where}: {text!r} decodes as {decoded!r}, not {expected!r}"
    )
    return result.key


# ================================================================ surfaces

def _minimal_key(surface: Surface) -> dict[str, Any]:
    return {
        "keypath": KEY_VERSION,
        "tables_sha256": tables_sha256(),
        "source_language": surface.language,
        "segments": [
            {
                "language": surface.language,
                "layout": surface.layout,
                "route": list(surface.route_tail),
                "selector_mode": "keyed",
                "words": [],
            }
        ],
    }


def check_registration(surface: Surface) -> None:
    """Check 1: the surface is registered and well declared."""
    name = surface.name
    pair = (surface.language, surface.layout)
    assert registry.SURFACES.get(pair) is surface, (
        f"{name}: not the registry's surface for {pair}"
    )
    tail = surface.route_tail
    assert tail and not any(step.startswith(registry.HOP_PREFIX) for step in tail), (
        f"{name}: bad route tail {tail}"
    )
    try:
        validate_key(_minimal_key(surface))
    except KeyValidationError as exc:
        raise AssertionError(f"{name}: route tail {list(tail)} is not registered: {exc}") from None
    assert "keyed" in surface.selector_modes, f"{name}: keyed is not a selector mode"
    unknown = [m for m in surface.selector_modes if m not in walk.SELECTOR_MODES]
    assert not unknown, f"{name}: unknown selector modes {unknown}"
    assert surface.alphabet, f"{name}: empty alphabet"
    assert all(isinstance(ch, str) and len(ch) == 1 for ch in surface.alphabet), (
        f"{name}: an alphabet symbol is not one character"
    )
    assert " " not in surface.alphabet, f"{name}: space in the alphabet"
    assert "\\" not in surface.alphabet or surface.layout == BACKSLASH_LAYOUT, (
        f"{name}: backslash in the alphabet (only {BACKSLASH_LAYOUT} may have it)"
    )
    listed = current_manifest().tables
    unlisted = [t for t in surface.tables if t not in listed]
    assert not unlisted, f"{name}: the current edition does not list {unlisted}"
    assert surface.units is not None, f"{name}: units (the domain enumeration) is not set"


def check_units(surface: Surface) -> tuple[int, int]:
    """Check 2: closure and identity over every unit; returns (units,
    distinct keys strings)."""
    assert surface.units is not None, f"{surface.name}: units is not set"
    count = 0
    keys_seen: set[str] = set()
    for keys, index, text in surface.units():
        where = f"{surface.name}: unit {keys!r} (index {index}) for {text!r}"
        assert isinstance(keys, str) and keys, f"{where}: empty keys"
        leak = sorted(set(keys) - surface.alphabet)
        assert not leak, (
            f"{where}: keys {leak} are outside the {surface.layout} alphabet "
            "(an alphabet leak)"
        )
        assert index is None or (
            isinstance(index, int) and not isinstance(index, bool) and index >= 0
        ), f"{where}: the index is not None or a non-negative integer"
        assert index is None or surface.homophone_layer, (
            f"{where}: an index on a surface without a homophone layer"
        )
        unit: dict[str, Any] = {"len": len(keys)}
        if index is not None:
            unit["homophone_index"] = index
        try:
            decoded = surface.decode_unit(keys, unit, "keyed")
        except KeypathError as exc:
            raise AssertionError(
                f"{where}: decode_unit raised {exc!r}, so decode is not the inverse"
            ) from exc
        assert decoded == text, (
            f"{where}: decode_unit gives {decoded!r}, so decode is not the inverse"
        )
        if index is not None:
            try:
                candidates = surface.unit_candidates(keys, "keyed").candidates
            except KeypathError as exc:
                raise AssertionError(f"{where}: unit_candidates raised {exc!r}") from exc
            assert index < len(candidates) and candidates[index] == text, (
                f"{where}: unit_candidates disagrees with decode_unit"
            )
        count += 1
        keys_seen.add(keys)
    assert count, f"{surface.name}: units() is empty"
    return count, len(keys_seen)


def check_samples(surface: Surface, rng: random.Random, seed: int) -> int:
    """Check 3: seeded samples through encode/decode; returns how many."""
    modes = surface.selector_modes
    populations: list[tuple[str, list[str]]] = []
    if SKK_TABLE in surface.tables:
        pairs = _sample(rng, skk_pairs())
        table = skk().candidates_by_reading
        populations.append(
            ("SKK (reading, index) pair", [table[reading][index] for reading, index in pairs])
        )
    headwords = lexicon_headwords(surface.language)
    if headwords:
        populations.append((f"{surface.language} lexicon headword", _sample(rng, headwords)))
    done = 0
    for label, texts in populations:
        for i, text in enumerate(texts):
            round_trip(
                text,
                surface.language,
                route=surface.language,
                layout=surface.layout,
                selector_mode=modes[i % len(modes)],
                where=f"{surface.name} {label} sample {i} (seed {seed})",
            )
            done += 1
    return done


def check_random_chunks(surface: Surface, rng: random.Random, seed: int) -> int:
    """Check 4: random chunks parse or raise a KeypathError; returns how
    many parsed."""
    parsed = 0
    for pool_name, pool in (("own", sorted(surface.alphabet)), ("union", union_alphabet())):
        for n in range(RANDOM_CHUNKS):
            chunk = "".join(rng.choice(pool) for _ in range(rng.randint(*CHUNK_LENGTHS)))
            for mode in surface.selector_modes:
                where = (
                    f"{surface.name}: {pool_name}-alphabet chunk {n} {chunk!r} "
                    f"({mode}, seed {seed})"
                )
                try:
                    result = surface.unit_candidates(chunk, mode)
                except KeypathError:
                    continue
                except Exception as exc:
                    raise AssertionError(
                        f"{where}: unit_candidates raised {type(exc).__name__}: {exc}, "
                        "not a KeypathError"
                    ) from exc
                assert isinstance(result, UnitCandidates) and result.candidates, (
                    f"{where}: unit_candidates returned {result!r}"
                )
                assert result.selected is None or 0 <= result.selected < len(
                    result.candidates
                ), f"{where}: selector {result.selected} out of range"
                parsed += 1
    return parsed


def check_surface(surface: Surface) -> SurfaceReport:
    """The whole kit for one surface (docs/10 §9.4)."""
    check_registration(surface)
    seed = SURFACE_SEED + surface_ordinal(surface)
    rng = random.Random(seed)
    units, unit_keys = check_units(surface)
    samples = check_samples(surface, rng, seed)
    parsed = check_random_chunks(surface, rng, seed)
    return SurfaceReport(units, unit_keys, samples, parsed)


# ==================================================================== hops

def check_hop_registration(hop: Hop) -> None:
    pair = (hop.source, hop.target)
    assert registry.HOPS.get(pair) is hop, f"{hop.name}: not the registry's hop for {pair}"
    assert hop.source != hop.target, f"{hop.name}: a hop to its own language"
    for code in pair:
        assert code in registry.LANGUAGES, f"{hop.name}: {code!r} is not registered"
    assert hop.edge.name == hop.name, f"{hop.name}: its edge is named {hop.edge.name!r}"
    assert hop.tables, f"{hop.name}: declares no tables"
    listed = current_manifest().tables
    unlisted = [t for t in hop.tables if t not in listed]
    assert not unlisted, f"{hop.name}: the current edition does not list {unlisted}"


def check_hop(hop: Hop) -> HopReport:
    """The whole kit for one hop (docs/10 §9.4)."""
    check_hop_registration(hop)
    seed = HOP_SEED + hop_ordinal(hop)
    rng = random.Random(seed)
    words = hop_source_words(hop)
    assert words, f"{hop.name}: no source words"
    layouts = registry.layouts_for(hop.target)
    crossed = 0
    sample = _sample(rng, words)
    for i, word in enumerate(sample):
        where = f"{hop.name} source word {i} (seed {seed})"
        assert hop.edge.forward(word), f"{where}: {word!r} is not in the forward domain"
        layout = layouts[i % len(layouts)]
        key = round_trip(
            word,
            hop.source,
            route=hop.target,
            layout=layout,
            selector_mode="keyed",
            where=f"{where} onto {layout}",
        )
        for segment in key["segments"]:
            assert segment["route"][:1] == [hop.name], (
                f"{where}: route {segment['route']} does not start with the hop"
            )
        crossed += any("units" in entry for s in key["segments"] for entry in s["words"])
    assert crossed, f"{hop.name}: no sampled source word crossed the hop"
    return HopReport(len(sample), crossed)
