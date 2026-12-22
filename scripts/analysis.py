#!/usr/bin/env python3
"""docs/09-analysis.md, measured from the tables (docs/07 §10 M12).

    python scripts/analysis.py            print the generated blocks
    python scripts/analysis.py --write    rewrite docs/09's generated blocks
    python scripts/analysis.py --check    exit 1 unless docs/09 is current

Every number in docs/09 sits between `<!-- BEGIN GENERATED: name -->` and
`<!-- END GENERATED: name -->` and is written here; tests/test_analysis.py
re-runs this and requires the blocks to be byte-identical, so the document
cannot drift from the tables.  Everything is read through the library's
own loaders, surface registry and `unit_candidates` (the per-unit parse
`analyze`, `lookup` and decode share), never a re-implementation.

What is measured (definitions: DECISIONS 2026-09-24, M12 stage 1):

1. **Candidate-set sizes** of every reading a homophone surface can type
   (each reading typed by its layout, then parsed back by the surface's
   `unit_candidates`), and of every list a translation hop's key index
   can point into (`hop.edge.backward(word)` for every word it is defined
   on).  Bijective surfaces are size 1 by construction: that is checked
   symbol by symbol, not enumerated over their infinite unit space.
2. **Rank of the chosen candidate** on the test corpora: every keyed choice
   of every message, its 0-based index and the size of its set.
3. **Key size in bits** per message (07 §10): Σ log2(n) over every keyed
   choice from a set of size n, plus 8 × the UTF-8 bytes of tier-2/3
   residual text.  A keyed choice is a unit's `homophone_index` (n = its
   unit's candidate count) or a tier-1 translation record's `index` (n =
   the length of the hop list it points into).  On a keyed ja unit the key
   may also leave the index out to mean the kana itself, so there the set
   is the SKK candidates plus the kana (n + 1, the kana last), with or
   without an index.  Inline ja selectors are public (in the ciphertext);
   a kana run with no SKK reading and bijective units have one meaning
   and carry no index: none is a keyed choice.  Residual text is each tier-3
   literal's text and each tier-2 patch span's replacement text.  JSON
   syntax, and the structure the key also records — unit lengths, word
   grouping, segment boundaries, routes, patch span offsets — are not
   choices from a candidate set and are excluded; the unit lengths are
   reported separately as *unit-boundary bits*: log2 of the number of ways
   each segment's keystrokes split into well-formed units of its surface.

docs/10 §10 M19 adds "where the ambiguity lives" (definitions: DECISIONS
2026-09-30, M19 stage 1):

4. **Key bits against unit-boundary bits** per character on the zh corpus,
   and for 歡迎家, on the seven Chinese keyboards: key bits are Σ log2(n)
   over the key's homophone indices (the homophone keyspace `keypath
   analyze` reports, in bits; residual text left out), unit-boundary bits
   log2 of the number of unit parses of the ciphertext.
5. **kp1 length against key-JSON bytes** of every shipped key (07 §1.1):
   one row per line of `tests/golden/kp1.jsonl`, and one summary row for the
   100 frozen v1.0 keys of `tests/golden/keys-v1.0/corpus.json` (not stored
   in kp1.jsonl, 10 §2.2): the kp1 string's characters (ASCII) against the
   UTF-8 bytes of `keyspec.dumps_key(key)`, the canonical JSON.
6. **Telltales**: facts the tables prove, each checked over every unit of
   its surface's domain (`Surface.units()`, the conformance kit's), never
   a sample.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "09-analysis.md"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from keypath import keycodec, mockmt, registry  # noqa: E402
from keypath.errors import KeypathError  # noqa: E402
from keypath.keyspec import dumps_key  # noqa: E402
from keypath.layouts import es_accent as es_layout  # noqa: E402
from keypath.layouts import ko_dubeolsik as ko_layout  # noqa: E402
from keypath.normalize import normalize  # noqa: E402
from keypath.surfaces import (  # noqa: E402
    ja_kana,
    ja_romaji,
    zh_cangjie,
    zh_daqian,
    zh_eten,
    zh_jyutping,
    zh_pinyin,
    zh_quick,
)
from keypath.surfaces.base import Surface, is_spaced  # noqa: E402
from keypath.tables import (  # noqa: E402
    cedict,
    el_en,
    es_en,
    jmdict,
    kengdic,
    ko_hanja,
    ru_en,
    ru_jcuken,
    skk,
    vi_syllables,
    zh_chars,
)
from keypath.tables import el_greek as el_greek_table  # noqa: E402
from keypath.tables import zh_cangjie as zh_cangjie_table  # noqa: E402
from keypath.tables import zh_jyutping as zh_jyutping_table  # noqa: E402
from keypath.tables import zh_quick as zh_quick_table  # noqa: E402
from keypath.walk import _join_segment_parts, _parse_route, decode, encode  # noqa: E402

# docs/10 §8.6: the keyed-choice rule lives in the package (keypath.trace)
# and is imported here, never copied.
from keypath.trace import READING_OPTION, Choice, unit_choice  # noqa: E402,F401

SurfaceKey = tuple[str, str]

# ======================================================= size distributions

# Candidate-set size buckets of the histograms: (low, high), high None = open.
BUCKETS: tuple[tuple[int, int | None], ...] = (
    (1, 1), (2, 4), (5, 9), (10, 31), (32, 99), (100, None),
)


def bucket_label(low: int, high: int | None) -> str:
    if high is None:
        return f"{low}+"
    return str(low) if low == high else f"{low}–{high}"


def nearest_rank(ordered: Sequence[int], percent: float) -> int:
    """The nearest-rank percentile of an ascending, non-empty sequence: the
    ceil(percent/100 × N)-th smallest value (p90 of 1..10 is 9)."""
    if not ordered:
        raise ValueError("percentile of an empty sequence")
    rank = max(1, math.ceil(percent / 100 * len(ordered)))
    return ordered[rank - 1]


@dataclass(frozen=True)
class SizeStats:
    count: int
    singletons: int
    minimum: int
    median: float
    mean: float
    p90: int
    p99: int
    maximum: int
    histogram: tuple[int, ...]  # one count per BUCKETS entry

    @property
    def singleton_share(self) -> float:
        return self.singletons / self.count


def size_stats(sizes: Iterable[int]) -> SizeStats:
    ordered = sorted(sizes)
    if not ordered:
        raise ValueError("no sizes")
    histogram = tuple(
        sum(1 for n in ordered if n >= low and (high is None or n <= high))
        for low, high in BUCKETS
    )
    return SizeStats(
        count=len(ordered),
        singletons=sum(1 for n in ordered if n == 1),
        minimum=ordered[0],
        median=statistics.median(ordered),
        mean=math.fsum(ordered) / len(ordered),
        p90=nearest_rank(ordered, 90),
        p99=nearest_rank(ordered, 99),
        maximum=ordered[-1],
        histogram=histogram,
    )


# docs/10 §10's sampling rule, switched on at M16 (a constant, never a
# per-run choice): with ja_kana's 130,697 readings
# `--check` took over 60 s, so from M16 through v3.0 every HOMOPHONE_DOMAINS
# reading domain and BIJECTIVE symbol domain with more than SAMPLE_SIZE items
# is measured on sorted(random.Random(SAMPLE_SEED).sample(D, SAMPLE_SIZE)),
# D the domain as a list sorted by code point, and its row's source text
# ends in ", sample of 20,000 of N".  Twins share the sample (same domain,
# same seed).  Hop domains and corpora are never sampled.
SAMPLING = True
SAMPLE_SIZE = 20_000
SAMPLE_SEED = 20260927


def measured_items(domain: Iterable[str]) -> tuple[list[str], int]:
    """(the items a domain is measured on, in code point order; the
    domain's size N): all of it, or under the sampling rule a seeded sample
    of SAMPLE_SIZE items when N is larger."""
    items = sorted(domain)
    if SAMPLING and len(items) > SAMPLE_SIZE:
        return sorted(random.Random(SAMPLE_SEED).sample(items, SAMPLE_SIZE)), len(items)
    return items, len(items)


def sample_note(measured: int, total: int) -> str:
    """The source-text suffix of a sampled domain's row ("" when whole)."""
    return "" if measured == total else f", sample of {measured:,} of {total:,}"


@dataclass(frozen=True)
class Domain:
    """Every reading a homophone surface can type: where they come from,
    the readings, and how its layout types one (reading -> unit keys)."""

    source: str
    readings: Callable[[], Iterable[str]]
    typed: Callable[[str], str]


HOMOPHONE_DOMAINS: Mapping[SurfaceKey, Domain] = {
    ("zh", "zh_daqian"): Domain(
        "zh_chars.tsv readings",
        lambda: zh_chars().candidates_by_reading,
        lambda reading: zh_daqian.KEYSTROKE.forward(reading)[0],
    ),
    ("zh", "zh_pinyin"): Domain(
        "zh_chars.tsv readings",
        lambda: zh_chars().candidates_by_reading,
        lambda reading: zh_pinyin.KEYSTROKE.forward(reading)[0],
    ),
    ("ja", "ja_romaji"): Domain(
        "ja_skk.tsv readings",
        lambda: skk().candidates_by_reading,
        lambda reading: ja_romaji.KEYSTROKE.forward(reading)[0],
    ),
    ("zh", "ko_dubeolsik"): Domain(
        "ko_hanja.tsv syllables",
        lambda: ko_hanja().candidates_by_syllable,
        ko_layout.keys_for_unit,
    ),
    # docs/10 §10: the shape surfaces' codes, typed as written (M13)
    ("zh", "zh_cangjie"): Domain(
        "zh_cangjie.tsv codes",
        lambda: zh_cangjie_table().candidates_by_code,
        lambda code: zh_cangjie.KEYSTROKE.forward(code)[0],
    ),
    ("zh", "zh_quick"): Domain(
        "Quick codes of zh_cangjie.tsv",
        lambda: zh_quick_table().candidates_by_code,
        lambda code: zh_quick.KEYSTROKE.forward(code)[0],
    ),
    # docs/10 §10: ETen is Dàqiān's reading domain typed by its own keystroke
    # edge (M16), so its sizes equal zh_daqian's (tests/test_analysis.py)
    ("zh", "zh_eten"): Domain(
        "zh_chars.tsv readings",
        lambda: zh_chars().candidates_by_reading,
        lambda reading: zh_eten.KEYSTROKE.forward(reading)[0],
    ),
    # docs/10 §10: Jyutping's readings, typed as written (M16)
    ("zh", "zh_jyutping"): Domain(
        "zh_jyutping.tsv readings",
        lambda: zh_jyutping_table().candidates_by_reading,
        lambda reading: zh_jyutping.KEYSTROKE.forward(reading)[0],
    ),
    # docs/10 §10: kana is romaji's reading domain typed by its own keystroke
    # edge (M16), so its sizes equal ja_romaji's (tests/test_analysis.py)
    ("ja", "ja_kana"): Domain(
        "ja_skk.tsv readings",
        lambda: skk().candidates_by_reading,
        lambda reading: ja_kana.KEYSTROKE.forward(reading)[0],
    ),
}

# The bijective surfaces and the symbols their units spell: each symbol is
# encoded by the surface and parsed back by `unit_candidates` (size 1).
BIJECTIVE: Mapping[SurfaceKey, tuple[str, Callable[[], Iterable[str]]]] = {
    ("es", "es_accent"): ("es word characters", lambda: es_layout.word_chars()),
    ("en", "en_identity"): (
        "a-z", lambda: registry.SURFACES[("en", "en_identity")].alphabet
    ),
    ("ko", "ko_dubeolsik"): ("syllables and jamo", ko_layout.units),
    ("ru", "ru_jcuken"): ("ru_jcuken.tsv letters", lambda: ru_jcuken().keys_by_letter),
    # docs/10 §10: vi_telex's and vi_vni's symbols are the syllables of G (M15)
    ("vi", "vi_telex"): ("G, the syllables of vi_syllables.tsv", lambda: vi_syllables().grammar),
    ("vi", "vi_vni"): ("G, the syllables of vi_syllables.tsv", lambda: vi_syllables().grammar),
    # docs/10 §10: el_greek's symbols are the 36 letters (M17)
    ("el", "el_greek"): ("el_greek.tsv letters", lambda: el_greek_table().keys_by_letter),
}

# The words each hop's key index is defined on: a tier-1 record of hop
# (a, b) is an index into hop.edge.backward(the b-side word).
HOP_DOMAINS: Mapping[tuple[str, str], tuple[str, Callable[[], Iterable[str]]]] = {
    ("en", "zh"): ("CC-CEDICT headwords → glosses", lambda: cedict().glosses_by_trad),
    ("zh", "en"): ("English words → CC-CEDICT candidates", lambda: cedict().candidates_by_en),
    ("en", "ja"): ("JMdict words → glosses", lambda: jmdict().glosses_by_word),
    ("ja", "en"): ("English words → JMdict candidates", lambda: jmdict().candidates_by_en),
    ("es", "en"): ("English words → Spanish candidates", lambda: es_en().candidates_by_en),
    ("en", "es"): ("Spanish headwords → translations", lambda: es_en().translations_by_es),
    ("en", "ko"): ("kengdic words → glosses", lambda: kengdic().glosses_by_surface),
    ("ko", "en"): ("English words → kengdic candidates", lambda: kengdic().candidates_by_en),
    ("en", "ru"): ("Russian headwords → translations", lambda: ru_en().translations_by_ru),
    ("ru", "en"): ("English words → Russian candidates", lambda: ru_en().candidates_by_en),
    # docs/10 §10 (M17): each word list exactly the domain of edge.backward
    ("en", "el"): ("Greek headwords → translations", lambda: el_en().translations_by_el),
    ("el", "en"): ("English words → Greek candidates", lambda: el_en().candidates_by_en),
}


@dataclass(frozen=True)
class SurfaceSizes:
    surface: Surface
    source: str
    stats: SizeStats


def surface_sizes(key: SurfaceKey) -> SurfaceSizes:
    """Candidate-set sizes over every reading the surface can type, each
    typed by its layout and parsed back by `unit_candidates`."""
    surface = registry.SURFACES[key]
    domain = HOMOPHONE_DOMAINS[key]
    readings, total = measured_items(domain.readings())
    sizes: list[int] = []
    for reading in readings:
        parsed = surface.unit_candidates(domain.typed(reading), "keyed")
        if parsed.reading != reading or parsed.identity:
            raise AssertionError(
                f"{surface.name}: {reading!r} parses back as {parsed.reading!r}"
            )
        sizes.append(len(parsed.candidates))
    return SurfaceSizes(surface, domain.source + sample_note(len(readings), total),
                        size_stats(sizes))


def ja_by_length() -> list[tuple[str, SizeStats]]:
    """SKK candidate-set sizes grouped by reading length in kana (1-6, 7+),
    each reading typed and parsed back as in `surface_sizes`, over the same
    readings (the sampling rule's sample, `ja_sample_note`)."""
    surface = registry.SURFACES[("ja", "ja_romaji")]
    domain = HOMOPHONE_DOMAINS[("ja", "ja_romaji")]
    readings, _total = measured_items(domain.readings())
    groups: dict[int, list[int]] = {}
    for reading in readings:
        parsed = surface.unit_candidates(domain.typed(reading), "keyed")
        groups.setdefault(min(len(reading), 7), []).append(len(parsed.candidates))
    return [("7+" if length == 7 else str(length), size_stats(groups[length]))
            for length in sorted(groups)]


@dataclass(frozen=True)
class Bijection:
    surface: Surface
    source: str
    symbols: int
    distinct_keys: int
    max_candidates: int


def bijection(key: SurfaceKey) -> Bijection:
    """Every symbol of a bijective surface, encoded and parsed back."""
    surface = registry.SURFACES[key]
    source, symbols = BIJECTIVE[key]
    measured, total = measured_items(symbols())
    source += sample_note(len(measured), total)
    typed: dict[str, str] = {}
    largest = 0
    for symbol in measured:
        encoded = surface.encode_word(symbol, "keyed")
        if encoded is None:
            raise AssertionError(f"{surface.name}: {symbol!r} does not encode")
        _units, keys = encoded
        parsed = surface.unit_candidates(keys, "keyed")
        if parsed.candidates != (symbol,):
            raise AssertionError(f"{surface.name}: {keys!r} parses as {parsed.candidates}")
        typed[symbol] = keys
        largest = max(largest, len(parsed.candidates))
    return Bijection(surface, source, len(typed), len(set(typed.values())), largest)


@dataclass(frozen=True)
class HopSizes:
    hop: registry.Hop
    source: str
    stats: SizeStats


def hop_sizes(pair: tuple[str, str]) -> HopSizes:
    """The length of hop.edge.backward(word) for every word it is defined on."""
    hop = registry.HOPS[pair]
    source, words = HOP_DOMAINS[pair]
    sizes = [len(hop.edge.backward(word)) for word in sorted(words())]
    if 0 in sizes:
        raise AssertionError(f"{hop.name}: an empty list in its domain")
    return HopSizes(hop, source, size_stats(sizes))


# ============================================================ keyed choices

@dataclass(frozen=True)
class Span:
    """One segment's stretch of ciphertext and the surface it is typed on."""

    surface: Surface
    selector_mode: str
    start: int
    end: int


@dataclass(frozen=True)
class KeyWalk:
    plaintext: str
    choices: tuple[Choice, ...]
    residual_bytes: int
    spans: tuple[Span, ...]

    @property
    def choice_bits(self) -> float:
        return math.fsum(c.bits for c in self.choices)

    @property
    def residual_bits(self) -> int:
        return 8 * self.residual_bytes

    @property
    def key_bits(self) -> float:
        """docs/07 §10: Σ log2(n) + 8 × residual UTF-8 bytes."""
        return self.choice_bits + self.residual_bits


def _records(word: dict[str, Any]) -> list[dict[str, Any]]:
    if "translations" in word:
        return list(word["translations"])
    if "translation" in word:
        return [word["translation"]]
    return []


def walk_key(ciphertext: str, key: dict[str, Any]) -> KeyWalk:
    """Every keyed choice and residual byte of a key, walked the way
    `keypath.walk.decode` walks it (the rebuilt plaintext is returned so a
    caller can require it to equal decode's)."""
    joiner = " " if is_spaced(key["source_language"]) else ""
    choices: list[Choice] = []
    residual = 0
    spans: list[Span] = []
    out: list[str] = []
    pos = 0
    for si, segment in enumerate(key["segments"]):
        hops, surface = _parse_route(segment, si)
        mode = segment["selector_mode"]
        start = pos
        parts: list[tuple[str, str]] = []
        for word in segment["words"]:
            if "literal" in word:
                text = word["literal"]["text"]
                residual += len(text.encode("utf-8"))
                parts.append(("verbatim", text))
                continue
            units = word["units"]
            at = pos
            for unit in units:
                choice = unit_choice(surface, ciphertext[at : at + unit["len"]], unit, mode)
                if choice is not None:
                    choices.append(choice)
                at += unit["len"]
            current, pos = surface.decode_word(ciphertext, pos, units, mode)
            records = _records(word)
            if records and records[0].get("tier") == 2:
                patch = records[0]["patch"]
                residual += sum(len(span[2].encode("utf-8")) for span in patch)
                back = mockmt.translate_zh_to_en(current)
                parts.append(("verbatim", mockmt.apply_patch(back, patch)))
                continue
            for pair, record in zip(reversed(hops), reversed(records)):
                hop = registry.HOPS[pair]
                candidates = hop.edge.backward(current)
                choices.append(Choice("hop", hop.name, len(candidates), record["index"]))
                current = candidates[record["index"]]
            parts.append(("word", current))
        out.append(_join_segment_parts(parts, joiner))
        spans.append(Span(surface, mode, start, pos))
    return KeyWalk("".join(out), tuple(choices), residual, tuple(spans))


def unit_parses(surface: Surface, keys: str, selector_mode: str) -> int:
    """The number of ways `keys` splits into well-formed units of the
    surface (each piece accepted by its `unit_candidates`)."""
    ways = [0] * (len(keys) + 1)
    ways[0] = 1
    for i in range(len(keys)):
        if not ways[i]:
            continue
        for j in range(i + 1, len(keys) + 1):
            try:
                surface.unit_candidates(keys[i:j], selector_mode)
            except KeypathError:
                continue
            ways[j] += ways[i]
    return ways[len(keys)]


def boundary_bits(ciphertext: str, walk: KeyWalk) -> float:
    """Σ over segments of log2(the segment's unit parses): what the key's
    unit lengths resolve (reported apart from the key size)."""
    return math.fsum(
        math.log2(unit_parses(s.surface, ciphertext[s.start : s.end], s.selector_mode))
        for s in walk.spans
    )


@dataclass(frozen=True)
class RankStats:
    choices: int
    ambiguous: int          # choices from a set of size >= 2
    rank0: int
    ambiguous_rank0: int
    mean_rank: float
    max_rank: int


def rank_stats(choices: Sequence[Choice]) -> RankStats:
    ambiguous = [c for c in choices if c.n >= 2]
    return RankStats(
        choices=len(choices),
        ambiguous=len(ambiguous),
        rank0=sum(1 for c in choices if c.index == 0),
        ambiguous_rank0=sum(1 for c in ambiguous if c.index == 0),
        mean_rank=math.fsum(c.index for c in choices) / len(choices) if choices else 0.0,
        max_rank=max((c.index for c in choices), default=0),
    )


# ================================================================== corpora

@dataclass(frozen=True)
class Message:
    source_language: str
    ciphertext: str
    key: dict[str, Any]
    walk: KeyWalk
    chars: int            # normalized plaintext characters
    boundary: float       # unit-boundary bits


@dataclass(frozen=True)
class Run:
    name: str
    corpus: str      # where the texts come from
    route: str       # how they were encoded
    messages: tuple[Message, ...]


def measure(ciphertext: str, key: dict[str, Any]) -> Message:
    """Walk one key; refuse it unless the walk rebuilds decode's output."""
    walk = walk_key(ciphertext, key)
    decoded = decode(ciphertext, key)
    if walk.plaintext != decoded:
        raise AssertionError(f"walk_key rebuilt {walk.plaintext!r}, decode gives {decoded!r}")
    source = key["source_language"]
    return Message(
        source, ciphertext, key, walk,
        len(normalize(decoded, source)), boundary_bits(ciphertext, walk),
    )


def encoded(texts: Iterable[str], **kwargs: Any) -> tuple[Message, ...]:
    out: list[Message] = []
    for text in texts:
        result = encode(text, **kwargs)
        out.append(measure(result.ciphertext, result.key))
    return tuple(out)


def _test_module(name: str) -> Any:
    """A test module's corpus, imported (never copied) from tests/."""
    tests = str(ROOT / "tests")
    if tests not in sys.path:
        sys.path.insert(0, tests)
    return __import__(name)


def build_runs() -> tuple[Run, ...]:
    """The test corpora, each encoded
    with default settings on every layout its language has, plus the
    translation routes the ko, ru and el tests round-trip, the frozen v1.0
    keys as minted and the shipped challenges."""
    t_zh = _test_module("test_walk_roundtrip_zh")
    t_en = _test_module("test_walk_roundtrip_en")
    t_ja_es = _test_module("test_walk_roundtrip_ja_es")
    t_ko = _test_module("test_ko")
    t_ru = _test_module("test_ru")
    t_vi = _test_module("test_walk_roundtrip_vi")
    t_el = _test_module("test_walk_roundtrip_el")
    t_el_routes = _test_module("test_el")
    t_frozen = _test_module("test_frozen_v1")

    native = (
        ("zh", "zh round-trip", "test_walk_roundtrip_zh: corpus() + OOV_CASES",
         list(t_zh.corpus()) + list(t_zh.OOV_CASES)),
        ("ja", "ja round-trip", "test_walk_roundtrip_ja_es: JA_CORPUS", list(t_ja_es.JA_CORPUS)),
        ("es", "es round-trip", "test_walk_roundtrip_ja_es: ES_CORPUS", list(t_ja_es.ES_CORPUS)),
        ("en", "en round-trip", "test_walk_roundtrip_en: CORPUS", list(t_en.CORPUS)),
        ("ko", "ko vectors", "test_ko: GOLDEN plaintexts", [v["plaintext"] for v in t_ko.GOLDEN]),
        ("ru", "ru vectors", "test_ru: GOLDEN plaintexts", [v["plaintext"] for v in t_ru.GOLDEN]),
        ("vi", "vi round-trip", "test_walk_roundtrip_vi: CORPUS", list(t_vi.CORPUS)),
        ("el", "el round-trip", "test_walk_roundtrip_el: CORPUS", list(t_el.CORPUS)),
    )
    runs: list[Run] = []
    for language, name, corpus, texts in native:
        for layout in registry.layouts_for(language):
            runs.append(Run(
                name, corpus, f"{language} on ({language}, {layout})",
                encoded(texts, source_language=language, layout=layout),
            ))
    for mode in ("lexicon", "free"):
        runs.append(Run(
            "en round-trip", "test_walk_roundtrip_en: CORPUS",
            f"en → zh ({mode}) on (zh, zh_daqian)",
            encoded(t_en.CORPUS, source_language="en", route_language="zh",
                    translation_mode=mode),
        ))
    routes: list[Message] = []
    for source, route, text in t_ko.ROUTES:
        routes.extend(encoded([text], source_language=source, route_language=route))
    runs.append(Run("ko routes", "test_ko: ROUTES", "each row's route, default layout",
                    tuple(routes)))
    routes = []
    for source, route, layout, text in t_ru.ROUTES:
        routes.extend(encoded([text], source_language=source, route_language=route,
                              layout=layout))
    runs.append(Run("ru routes", "test_ru: ROUTES", "each row's route and layout",
                    tuple(routes)))
    routes = []
    for source, route, text in t_el_routes.ROUTES:
        routes.extend(encoded([text], source_language=source, route_language=route))
    runs.append(Run("el routes", "test_el: ROUTES", "each row's route, default layout",
                    tuple(routes)))
    runs.append(Run(
        "frozen v1.0", "tests/golden/keys-v1.0 (test_frozen_v1: CASES)",
        "each key as minted",
        tuple(measure(case["ciphertext"], case["key"]) for case in t_frozen.CASES),
    ))
    runs.append(Run("challenges", "puzzles/challenge-*", "each shipped key",
                    tuple(m for _name, m in challenges())))
    return tuple(runs)


def challenges() -> list[tuple[str, Message]]:
    out: list[tuple[str, Message]] = []
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        ciphertext = (folder / "ciphertext.txt").read_text(encoding="utf-8")
        key = json.loads((folder / "key.json").read_text(encoding="utf-8"))
        message = measure(ciphertext, key)
        plaintext = (folder / "plaintext.txt").read_text(encoding="utf-8")
        if message.walk.plaintext != plaintext:
            raise AssertionError(f"{folder.name}: decodes to {message.walk.plaintext!r}")
        out.append((folder.name, message))
    return out


# ================================================================ rendering

def pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "—"


def num(value: float) -> str:
    """An integer as itself, anything else to two decimals."""
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}"


def table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |",
             "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def stats_row(name: str, source: str, s: SizeStats) -> list[str]:
    return [name, source, f"{s.count:,}", pct(s.singletons, s.count), f"{s.minimum:,}",
            num(s.median), f"{s.mean:.2f}", f"{s.p90:,}", f"{s.p99:,}", f"{s.maximum:,}"]


STATS_HEADER = ["", "domain", "sets", "size 1", "min", "median", "mean", "p90", "p99", "max"]


def histogram_table(rows: Iterable[tuple[str, SizeStats]]) -> str:
    return table(
        [""] + [bucket_label(lo, hi) for lo, hi in BUCKETS],
        ([name] + [f"{n:,}" for n in s.histogram] for name, s in rows),
    )


@dataclass(frozen=True)
class Analysis:
    surfaces: tuple[SurfaceSizes, ...]
    ja_lengths: tuple[tuple[str, SizeStats], ...]
    bijections: tuple[Bijection, ...]
    hops: tuple[HopSizes, ...]
    runs: tuple[Run, ...]
    challenges: tuple[tuple[str, Message], ...]
    welcome: tuple["Welcome", ...]
    kp1: tuple["Kp1Size", ...]
    telltales: "Telltales"


def analyse() -> Analysis:
    homophone = [k for k, s in registry.SURFACES.items() if s.homophone_layer]
    plain = [k for k, s in registry.SURFACES.items() if not s.homophone_layer]
    if set(homophone) != set(HOMOPHONE_DOMAINS) or set(plain) != set(BIJECTIVE):
        raise AssertionError("HOMOPHONE_DOMAINS / BIJECTIVE do not match the registry")
    if set(registry.HOPS) != set(HOP_DOMAINS):
        raise AssertionError("HOP_DOMAINS does not match the registry")
    return Analysis(
        surfaces=tuple(surface_sizes(k) for k in homophone),
        ja_lengths=tuple(ja_by_length()),
        bijections=tuple(bijection(k) for k in plain),
        hops=tuple(hop_sizes(pair) for pair in registry.HOPS),
        runs=build_runs(),
        challenges=tuple(challenges()),
        welcome=welcome_home(),
        kp1=kp1_sizes(),
        telltales=telltales(),
    )


def block_corpora(a: Analysis) -> str:
    return table(
        ["corpus", "texts from", "encoded as", "messages", "plaintext chars"],
        ([r.name, f"`{r.corpus}`", r.route, str(len(r.messages)), f"{sum(m.chars for m in r.messages):,}"]
         for r in a.runs),
    )


def block_candidate_sets(a: Analysis) -> str:
    return table(STATS_HEADER, (stats_row(s.surface.name, s.source, s.stats) for s in a.surfaces))


def block_candidate_histogram(a: Analysis) -> str:
    return histogram_table((s.surface.name, s.stats) for s in a.surfaces)


def block_ja_by_length(a: Analysis) -> str:
    measured = sum(s.count for _length, s in a.ja_lengths)
    total = len(HOMOPHONE_DOMAINS[("ja", "ja_romaji")].readings())  # type: ignore[arg-type]
    return table(
        ["reading length (kana)", "readings" + sample_note(measured, total), "size 1", "median",
         "mean", "p90", "max"],
        ([length, f"{s.count:,}", pct(s.singletons, s.count), num(s.median),
          f"{s.mean:.2f}", f"{s.p90:,}", f"{s.maximum:,}"] for length, s in a.ja_lengths),
    )


def block_bijective(a: Analysis) -> str:
    return table(
        ["", "symbols checked", "symbols", "distinct keystrokes", "largest candidate set"],
        ([b.surface.name, b.source, f"{b.symbols:,}", f"{b.distinct_keys:,}",
          str(b.max_candidates)] for b in a.bijections),
    )


def block_hop_lists(a: Analysis) -> str:
    return table(STATS_HEADER, (stats_row(f"`{h.hop.name}`", h.source, h.stats) for h in a.hops))


def block_hop_histogram(a: Analysis) -> str:
    return histogram_table((f"`{h.hop.name}`", h.stats) for h in a.hops)


def _rank_row(first: list[str], s: RankStats) -> list[str]:
    return first + [
        str(s.choices), str(s.ambiguous), pct(s.rank0, s.choices),
        pct(s.ambiguous_rank0, s.ambiguous),
        f"{s.mean_rank:.2f}" if s.choices else "—",
        str(s.max_rank) if s.choices else "—",
    ]


RANK_HEADER = ["keyed choices", "from sets ≥ 2", "rank 0", "rank 0 (sets ≥ 2)",
               "mean rank", "max rank"]


def block_rank0_surfaces(a: Analysis) -> str:
    rows: list[list[str]] = []
    for run in a.runs:
        names: list[str] = []
        for m in run.messages:
            for span in m.walk.spans:
                if span.surface.name not in names:
                    names.append(span.surface.name)
        for name in names:
            chosen = [c for m in run.messages for c in m.walk.choices
                      if c.kind == "homophone" and c.where == name]
            rows.append(_rank_row([run.name, run.route, name], rank_stats(chosen)))
    return table(["corpus", "encoded as", "surface"] + RANK_HEADER, rows)


def block_rank0_hops(a: Analysis) -> str:
    rows: list[list[str]] = []
    for run in a.runs:
        names: list[str] = []
        for m in run.messages:
            for c in m.walk.choices:
                if c.kind == "hop" and c.where not in names:
                    names.append(c.where)
        for name in names:
            chosen = [c for m in run.messages for c in m.walk.choices if c.where == name]
            rows.append(_rank_row([run.name, run.route, f"`{name}`"], rank_stats(chosen)))
    totals: list[list[str]] = []
    for hop in registry.HOPS.values():
        chosen = [c for r in a.runs for m in r.messages for c in m.walk.choices
                  if c.where == hop.name]
        totals.append(_rank_row(["all corpora", "", f"`{hop.name}`"], rank_stats(chosen)))
    return table(["corpus", "encoded as", "hop"] + RANK_HEADER, rows + totals)


def _bits_row(first: list[str], messages: Sequence[Message]) -> list[str]:
    bits = [m.walk.key_bits for m in messages]
    chars = sum(m.chars for m in messages)
    total = math.fsum(bits)
    residual = sum(m.walk.residual_bits for m in messages)
    boundary = math.fsum(m.boundary for m in messages)
    return first + [
        str(len(messages)), f"{math.fsum(bits) / len(bits):.2f}",
        num(statistics.median(bits)), num(max(bits)),
        f"{total / chars:.2f}", pct(residual, total) if total else "—",
        f"{boundary / chars:.2f}",
    ]


def block_key_size(a: Analysis) -> str:
    rows = []
    for run in a.runs:
        messages = [m for m in run.messages if m.chars]
        rows.append(_bits_row([run.name, run.route], messages))
    return table(
        ["corpus", "encoded as", "messages", "mean bits", "median", "max",
         "bits / char", "from residual text", "unit-boundary bits / char"],
        rows,
    )


def block_challenges(a: Analysis) -> str:
    rows = []
    for name, m in a.challenges:
        layouts: list[str] = []
        for span in m.walk.spans:
            if span.surface.name not in layouts:
                layouts.append(span.surface.name)
        rows.append([
            name, ", ".join(layouts), str(m.chars), str(len(m.walk.choices)),
            f"{m.walk.choice_bits:.2f}", str(m.walk.residual_bits),
            f"{m.walk.key_bits:.2f}", f"{m.boundary:.2f}",
        ])
    return table(
        ["challenge", "surfaces", "chars", "keyed choices", "index bits",
         "residual bits", "key bits", "unit-boundary bits"],
        rows,
    )


def _run(a: Analysis, name: str, route: str) -> Run:
    [run] = [r for r in a.runs if r.name == name and r.route == route]
    return run


def _surface(a: Analysis, key: SurfaceKey) -> SizeStats:
    [s] = [s for s in a.surfaces if (s.surface.language, s.surface.layout) == key]
    return s.stats


def block_headline(a: Analysis) -> str:
    """The few numbers the prose leans on, as sentences."""
    daqian = _surface(a, ("zh", "zh_daqian"))
    hanja = _surface(a, ("zh", "ko_dubeolsik"))
    ja = _surface(a, ("ja", "ja_romaji"))
    zh_runs = {
        layout: _run(a, "zh round-trip", f"zh on (zh, {layout})")
        for layout in registry.layouts_for("zh")
    }

    def zh_rank0(layout: str) -> RankStats:
        return rank_stats([c for m in zh_runs[layout].messages for c in m.walk.choices])

    def per_char(run: Run) -> float:
        messages = [m for m in run.messages if m.chars]
        return math.fsum(m.walk.key_bits for m in messages) / sum(m.chars for m in messages)

    def residual_share(run: Run) -> str:
        total = math.fsum(m.walk.key_bits for m in run.messages)
        return f"{100 * sum(m.walk.residual_bits for m in run.messages) / total:.1f}%"

    daqian_rank = zh_rank0("zh_daqian")
    hanja_rank = zh_rank0("ko_dubeolsik")
    ja_rank = rank_stats([c for m in _run(a, "ja round-trip", "ja on (ja, ja_romaji)").messages
                          for c in m.walk.choices])
    hop_choices = [c for r in a.runs if r.name not in ("frozen v1.0", "challenges")
                   for m in r.messages for c in m.walk.choices if c.kind == "hop"]
    hop_rank = rank_stats(hop_choices)
    # like for like: the frozen keys' translation-hop choices only
    frozen = rank_stats([c for m in _run(a, "frozen v1.0", "each key as minted").messages
                         for c in m.walk.choices if c.kind == "hop"])
    free = _run(a, "en round-trip", "en → zh (free) on (zh, zh_daqian)")
    lexicon = _run(a, "en round-trip", "en → zh (lexicon) on (zh, zh_daqian)")
    total_bits = math.fsum(m.walk.key_bits for _n, m in a.challenges)
    largest = max(a.challenges, key=lambda nm: nm[1].walk.key_bits)
    lines = [
        f"- A Chinese reading has a median of {num(daqian.median)} and at most "
        f"{daqian.maximum} candidate characters ({daqian.count:,} readings, "
        f"{pct(daqian.singletons, daqian.count)} of them unambiguous); a Korean "
        f"hanja syllable a median of {num(hanja.median)} and at most {hanja.maximum}; "
        f"a Japanese SKK reading a median of {num(ja.median)} and at most {ja.maximum}.",
        f"- On the zh round-trip corpus, {pct(daqian_rank.rank0, daqian_rank.choices)} of "
        f"the {daqian_rank.choices} Dàqiān (and Pinyin) choices are rank 0 "
        f"({pct(daqian_rank.ambiguous_rank0, daqian_rank.ambiguous)} of the "
        f"{daqian_rank.ambiguous} made from a set of two or more); typed as hanja on "
        f"Dubeolsik, {pct(hanja_rank.rank0, hanja_rank.choices)}. On the ja corpus, "
        f"{pct(ja_rank.rank0, ja_rank.choices)} of the {ja_rank.choices} keyed choices "
        f"are rank 0.",
        f"- Across the round-trip corpora and routes, {pct(hop_rank.rank0, hop_rank.choices)} "
        f"of the {hop_rank.choices} translation-hop choices are rank 0. The frozen v1.0 "
        f"keys, whose texts were picked to select non-zero candidates, have "
        f"{pct(frozen.rank0, frozen.choices)} of their {frozen.choices} translation-hop "
        f"choices at rank 0.",
        f"- A zh message costs {per_char(zh_runs['zh_daqian']):.2f} key bits per character "
        f"on Dàqiān and {per_char(zh_runs['ko_dubeolsik']):.2f} as hanja on Dubeolsik; an "
        f"en message routed to Chinese costs {per_char(lexicon):.2f} per character by "
        f"lexicon and {per_char(free):.2f} in free mode, where {residual_share(free)} of "
        f"the bits are tier-2 patch text.",
        f"- The {len(a.challenges)} shipped challenges carry {total_bits:.2f} key bits "
        f"between them; the "
        f"largest, {largest[0]}, carries {largest[1].walk.key_bits:.2f}.",
    ]
    return "\n".join(lines)


# ================================= docs/10 §10 M19: where the ambiguity lives

# The seven Chinese keyboards in docs/10 §10 M19's order, with the names the
# blocks print.  `zh_keyboards()` requires them to be exactly the layouts
# registered for zh, so a new zh layout makes the analysis fail until it is
# named here (docs/10 §10: analysis.py stays total).
ZH_KEYBOARDS: tuple[tuple[str, str], ...] = (
    ("Dàqiān", "zh_daqian"), ("ETen", "zh_eten"), ("Pinyin", "zh_pinyin"),
    ("hanja", "ko_dubeolsik"), ("Jyutping", "zh_jyutping"), ("Quick", "zh_quick"),
    ("Cangjie", "zh_cangjie"),
)
WELCOME_TEXT = "歡迎家"


def zh_keyboards() -> tuple[tuple[str, str], ...]:
    if {layout for _name, layout in ZH_KEYBOARDS} != set(registry.layouts_for("zh")):
        raise AssertionError("ZH_KEYBOARDS does not match the zh layouts of the registry")
    return ZH_KEYBOARDS


def index_bits(walk: KeyWalk) -> float:
    """Σ log2(n) over the key's homophone indices: the homophone keyspace
    `keypath analyze` reports, in bits (no residual text)."""
    return math.fsum(c.bits for c in walk.choices if c.kind == "homophone")


@dataclass(frozen=True)
class Welcome:
    name: str
    surface: Surface
    ciphertext: str
    key_bits: float
    parses: int

    @property
    def boundary_bits(self) -> float:
        return math.log2(self.parses)


def welcome_home() -> tuple[Welcome, ...]:
    """歡迎家 encoded with default settings on each Chinese keyboard."""
    out: list[Welcome] = []
    for name, layout in zh_keyboards():
        result = encode(WELCOME_TEXT, source_language="zh", layout=layout)
        message = measure(result.ciphertext, result.key)
        surface = registry.SURFACES[("zh", layout)]
        [span] = message.walk.spans
        out.append(Welcome(name, surface, result.ciphertext, index_bits(message.walk),
                           unit_parses(surface, result.ciphertext, span.selector_mode)))
    return tuple(out)


@dataclass(frozen=True)
class Kp1Size:
    label: str
    kp1: int          # characters of the kp1 string (ASCII, so also bytes)
    json_bytes: int   # UTF-8 bytes of keyspec.dumps_key(key)
    keys: int = 1     # keys the row sums (the frozen corpus row: 100)


KP1_GOLDEN = ROOT / "tests" / "golden" / "kp1.jsonl"
FROZEN_CORPUS = ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json"


def kp1_sizes() -> tuple[Kp1Size, ...]:
    """Every shipped key (07 §1.1): each line of kp1.jsonl, its key read
    from `source` at `path` (the line must be `pack` of that key), then one
    row summing the frozen v1.0 corpus's keys, in file order."""
    out: list[Kp1Size] = []
    for line in KP1_GOLDEN.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        key: Any = json.loads((ROOT / entry["source"]).read_text(encoding="utf-8"))
        for step in entry["path"]:
            key = key[step]
        if keycodec.pack(key) != entry["kp1"]:
            raise AssertionError(f"{entry['source']}: kp1.jsonl is not pack(key)")
        label = f"`{entry['source']}`" + (f" {'.'.join(entry['path'])}" if entry["path"] else "")
        out.append(Kp1Size(label, len(entry["kp1"]), len(dumps_key(key).encode("utf-8"))))
    cases = json.loads(FROZEN_CORPUS.read_text(encoding="utf-8"))["cases"]
    out.append(Kp1Size(
        f"`{FROZEN_CORPUS.relative_to(ROOT).as_posix()}` (all {len(cases)} keys)",
        sum(len(keycodec.pack(c["key"])) for c in cases),
        sum(len(dumps_key(c["key"]).encode("utf-8")) for c in cases),
        len(cases)))
    return tuple(out)


GREEK_VOWELS = "αεηιουω"
VOICING = {"[": "゙", "]": "゚"}  # the kana key's combining mark


@dataclass(frozen=True)
class Telltales:
    """What the tables prove, each measured over every unit of a surface's
    domain (`Surface.units()`)."""

    units: Mapping[str, int]                          # layout -> units checked
    shape: Mapping[str, tuple[frozenset[str], frozenset[str]]]  # keys typed, one-key units
    bopomofo_absent: Mapping[str, tuple[str, ...]]    # keys the other twin types, this one never
    kana_marks: Mapping[str, tuple[tuple[str, str], ...]]  # mark -> (key, kana) it follows
    kana_bad: tuple[tuple[str | None, str], ...]      # (preceding key, mark) with no such form
    backslash: tuple[SurfaceKey, ...]                 # surfaces whose units type `\`
    backslash_alphabets: tuple[SurfaceKey, ...]       # surfaces whose alphabet holds `\`
    all_units: int                                    # units of every registered surface
    finals: Mapping[str, tuple[str, ...]]             # layout -> last keys of its units
    digit_inside: tuple[str, ...]                     # units with a digit before their last key
    greek_q: bool                                     # does any el_greek unit type `q`?
    dead_followers: Mapping[str, tuple[str, ...]]     # key typing no letter alone -> letters after
    dead_bad: tuple[str, ...]                         # units where such a key precedes a non-vowel
    telex_w: tuple[str, ...]                          # keys `w` follows on vi_telex


def _unit_keys(key: SurfaceKey) -> list[str]:
    surface = registry.SURFACES[key]
    if surface.units is None:
        raise AssertionError(f"{surface.name} has no units() domain")
    return [keys for keys, _index, _text in surface.units()]


def telltales() -> Telltales:
    keys = {key: _unit_keys(key) for key in registry.SURFACES}
    typed = {key: frozenset("".join(units)) for key, units in keys.items()}
    units = {key[1]: len(u) for key, u in keys.items() if key[0] in ("zh", "ja", "el", "vi")}

    shape = {layout: (typed[("zh", layout)],
                      frozenset(k for k in keys[("zh", layout)] if len(k) == 1))
             for layout in ("zh_cangjie", "zh_quick")}
    either = typed[("zh", "zh_daqian")] | typed[("zh", "zh_eten")]
    absent = {layout: tuple(sorted(either - typed[("zh", layout)]))
              for layout in ("zh_eten", "zh_daqian")}

    marks: dict[str, set[tuple[str, str]]] = {mark: set() for mark in VOICING}
    bad: set[tuple[str | None, str]] = set()
    for unit in keys[("ja", "ja_kana")]:
        for i, key in enumerate(unit):
            if key not in VOICING:
                continue
            before = unit[i - 1] if i else None
            if before is None or before in VOICING:
                bad.add((before, key))
                continue
            base = ja_kana.KEYSTROKE.backward(before)[0]
            if len(unicodedata.normalize("NFC", base + VOICING[key])) != 1:
                bad.add((before, key))
            else:
                marks[key].add((before, base))

    finals = {layout: tuple(sorted({u[-1] for u in keys[("zh", layout)]}))
              for layout in ("zh_jyutping", "zh_pinyin")}
    inside = tuple(sorted(u for layout in finals for u in keys[("zh", layout)]
                          if any(c.isdigit() for c in u[:-1])))

    greek = keys[("el", "el_greek")]
    letters = {u: text for u, _index, text in registry.SURFACES[("el", "el_greek")].units()}
    alone = {u for u in greek if len(u) == 1}
    dead = sorted(typed[("el", "el_greek")] - alone, key=lambda k: "".join(greek).index(k))
    followers: dict[str, set[str]] = {d: set() for d in dead}
    dead_bad: list[str] = []
    for unit in greek:
        for i, key in enumerate(unit):
            if key in followers:
                after = unit[i + 1:i + 2]
                if after in alone and letters[after] in GREEK_VOWELS:
                    followers[key].add(letters[after])
                else:
                    dead_bad.append(unit)

    telex_w = tuple(sorted({u[i - 1] if i else "" for u in keys[("vi", "vi_telex")]
                            for i, key in enumerate(u) if key == "w"}))
    return Telltales(
        units=units, shape=shape, bopomofo_absent=absent,
        kana_marks={m: tuple(sorted(p)) for m, p in marks.items()},
        kana_bad=tuple(sorted(bad, key=str)),
        backslash=tuple(k for k in registry.SURFACES if "\\" in typed[k]),
        backslash_alphabets=tuple(k for k, s in registry.SURFACES.items() if "\\" in s.alphabet),
        all_units=sum(len(u) for u in keys.values()),
        finals=finals, digit_inside=inside,
        greek_q="q" in typed[("el", "el_greek")],
        dead_followers={d: tuple(sorted(f, key=GREEK_VOWELS.index)) for d, f in followers.items()},
        dead_bad=tuple(dead_bad),
        telex_w=telex_w,
    )


def keys_text(keys: Iterable[str]) -> str:
    """Keys as code spans: a run of three or more consecutive letters or
    digits as `first`–`last`, anything else one by one."""
    ordered = sorted(keys)
    if len(ordered) >= 3 and all(k.isalnum() for k in ordered) and all(
            ord(b) - ord(a) == 1 for a, b in zip(ordered, ordered[1:])):
        return f"`{ordered[0]}`–`{ordered[-1]}`"
    return " ".join(f"`{k}`" for k in ordered)


def _surface_name(key: SurfaceKey) -> str:
    return registry.SURFACES[key].name


def block_ambiguity_zh(a: Analysis) -> str:
    [run0] = [r for r in a.runs if r.name == "zh round-trip"][:1]
    chars = sum(m.chars for m in run0.messages)
    rows: list[list[str]] = []
    for name, layout in zh_keyboards():
        run = _run(a, "zh round-trip", f"zh on (zh, {layout})")
        messages = run.messages
        bits = math.fsum(index_bits(m.walk) for m in messages)
        boundary = math.fsum(m.boundary for m in messages)
        choices = sum(1 for m in messages for c in m.walk.choices if c.kind == "homophone")
        rows.append([name, f"(zh, {layout})", str(choices), f"{bits / chars:.2f}",
                     f"{boundary / chars:.2f}", f"{100 * boundary / (bits + boundary):.1f}%"])
    source = (
        f"Source: the zh round-trip corpus (`{run0.corpus}`, {len(run0.messages)} messages, "
        f"{chars:,} characters), encoded with default settings on each keyboard. Key bits: "
        "Σ log2(n) over the key's homophone indices, the homophone keyspace `keypath "
        "analyze` reports, in bits (residual text left out). Unit-boundary bits: Σ over "
        "segments of log2(the number of unit parses of its ciphertext). Both per plaintext "
        "character; boundary share = boundary bits / (key bits + boundary bits)."
    )
    return source + "\n\n" + table(
        ["keyboard", "layout", "keyed choices", "key bits / char",
         "unit-boundary bits / char", "boundary share"], rows)


def block_welcome_home(a: Analysis) -> str:
    source = (
        f"Source: {WELCOME_TEXT} encoded with default settings on each keyboard. Key bits: "
        "Σ log2(n) over its three homophone indices; parses: the number of ways the "
        "ciphertext splits into well-formed units; unit-boundary bits: log2(parses)."
    )
    return source + "\n\n" + table(
        ["keyboard", "layout", "ciphertext", "key bits", "unit parses", "unit-boundary bits"],
        ([w.name, w.surface.name, f"`{w.ciphertext}`", f"{w.key_bits:.2f}", str(w.parses),
          f"{w.boundary_bits:.2f}"] for w in a.welcome),
    )


def block_kp1_size(a: Analysis) -> str:
    source = (
        "Source: every shipped key: each line of `tests/golden/kp1.jsonl`, its key read "
        "from `source` at `path`, then the 100 frozen v1.0 keys (which kp1.jsonl does not "
        "store) summed in one row. kp1: the characters of `keycodec.pack(key)` (ASCII, so "
        "also its bytes). Key JSON: the UTF-8 bytes of `keyspec.dumps_key(key)`, the "
        "canonical form `keypath encode` writes and each challenge's `key.json` holds."
    )
    total_kp1 = sum(k.kp1 for k in a.kp1)
    total_json = sum(k.json_bytes for k in a.kp1)
    rows = [[k.label, f"{k.kp1:,}", f"{k.json_bytes:,}", pct(k.kp1, k.json_bytes)]
            for k in a.kp1]
    rows.append([f"all {sum(k.keys for k in a.kp1)} keys", f"{total_kp1:,}", f"{total_json:,}",
                 pct(total_kp1, total_json)])
    return source + "\n\n" + table(["key", "kp1 chars", "key-JSON bytes", "kp1 / JSON"], rows)


def block_telltales(a: Analysis) -> str:
    t = a.telltales
    rows: list[list[str]] = []

    def over(layout: str) -> str:
        return f"{t.units[layout]:,} units"

    for layout in ("zh_cangjie", "zh_quick"):
        typed, alone = t.shape[layout]
        rows.append([f"(zh, {layout})",
                     f"types only {keys_text(typed)}; {keys_text(typed - alone)} "
                     f"{'is' if len(typed - alone) == 1 else 'are'} never a unit alone",
                     over(layout)])
    twin = {"zh_eten": "Dàqiān", "zh_daqian": "ETen"}
    for layout in ("zh_eten", "zh_daqian"):
        rows.append([f"(zh, {layout})",
                     f"never types {keys_text(t.bopomofo_absent[layout])} "
                     f"({twin[layout]} types them)", over(layout)])
    voiced, semi = t.kana_marks["["], t.kana_marks["]"]
    kana_fact = (f"`[` follows only the key of a base kana with a voiced form "
                 f"({len(voiced)} kana), `]` only that of one with a semi-voiced form "
                 f"({len(semi)}); neither starts a unit")
    if t.kana_bad:
        kana_fact += "; except " + ", ".join(f"{b!r} {m}" for b, m in t.kana_bad)
    rows.append(["(ja, ja_kana)", kana_fact, over("ja_kana")])
    if t.backslash == t.backslash_alphabets == (("ja", "ja_kana"),):
        slash = "`\\` occurs only here: no other layout types it or has it in its alphabet"
    else:
        slash = (f"`\\` is typed on {', '.join(map(_surface_name, t.backslash))} and in the "
                 f"alphabet of {', '.join(map(_surface_name, t.backslash_alphabets))}")
    rows.append(["(ja, ja_kana)", slash,
                 f"{t.all_units:,} units of {len(registry.SURFACES)} surfaces"])
    for layout in ("zh_jyutping", "zh_pinyin"):
        rows.append([f"(zh, {layout})",
                     f"every unit ends in {keys_text(t.finals[layout])}"
                     + (", its only digit" if not t.digit_inside else ""), over(layout)])
    dead = "; ".join(f"`{d}` {' '.join(f)}" for d, f in t.dead_followers.items())
    rows.append(["(el, el_greek)",
                 ("types `q`" if t.greek_q else "never types `q`")
                 + f"; {' '.join(f'`{d}`' for d in t.dead_followers)} type no letter alone and precede only "
                 + ("vowel keys" if not t.dead_bad else "these keys") + f" ({dead})",
                 over("el_greek")])
    rows.append(["(vi, vi_telex)", f"`w` follows only {keys_text(t.telex_w)}",
                 over("vi_telex")])
    source = (
        "Source: the tables, not corpus observations. Each fact is checked over every unit "
        "of its surface's domain, `Surface.units()` (every code, reading, syllable or letter "
        "its tables define, typed on its layout), never over a sample; the `\\` row over "
        "every registered surface."
    )
    return source + "\n\n" + table(["layout", "what the tables prove", "checked over"], rows)


BLOCKS: tuple[tuple[str, Callable[[Analysis], str]], ...] = (
    ("headline", block_headline),
    ("corpora", block_corpora),
    ("bijective", block_bijective),
    ("candidate-sets", block_candidate_sets),
    ("candidate-histogram", block_candidate_histogram),
    ("ja-by-length", block_ja_by_length),
    ("hop-lists", block_hop_lists),
    ("hop-histogram", block_hop_histogram),
    ("rank0-surfaces", block_rank0_surfaces),
    ("rank0-hops", block_rank0_hops),
    ("key-size", block_key_size),
    ("challenges", block_challenges),
    # docs/10 §10 M19
    ("ambiguity-zh", block_ambiguity_zh),
    ("welcome-home", block_welcome_home),
    ("kp1-size", block_kp1_size),
    ("telltales", block_telltales),
)


def generate(a: Analysis | None = None) -> dict[str, str]:
    """Every generated block's text, by name, in document order."""
    a = analyse() if a is None else a
    return {name: render(a) for name, render in BLOCKS}


def block_re(name: str) -> re.Pattern[str]:
    return re.compile(
        rf"(<!-- BEGIN GENERATED: {re.escape(name)} -->\n)(.*?)(<!-- END GENERATED: "
        rf"{re.escape(name)} -->)",
        re.DOTALL,
    )


def doc_blocks(doc: str) -> dict[str, str]:
    """The generated blocks a document holds (text between the markers,
    without the newline before the END marker)."""
    names = re.findall(r"<!-- BEGIN GENERATED: ([a-z0-9-]+) -->", doc)
    out: dict[str, str] = {}
    for name in names:
        match = block_re(name).search(doc)
        if match is None:
            raise ValueError(f"block {name!r} has no END marker")
        out[name] = match.group(2).removesuffix("\n")
    return out


def rewrite(doc: str, blocks: Mapping[str, str]) -> str:
    for name, text in blocks.items():
        pattern = block_re(name)
        if pattern.search(doc) is None:
            raise ValueError(f"docs/09 has no generated block {name!r}")
        doc = pattern.sub(lambda m: m.group(1) + text + "\n" + m.group(3), doc)
    return doc


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="rewrite docs/09's blocks")
    group.add_argument("--check", action="store_true", help="exit 1 unless docs/09 is current")
    args = parser.parse_args(argv)
    blocks = generate()
    if args.write:
        DOC.write_text(rewrite(DOC.read_text(encoding="utf-8"), blocks), encoding="utf-8")
        return 0
    if args.check:
        stale = [n for n, text in blocks.items()
                 if doc_blocks(DOC.read_text(encoding="utf-8")).get(n) != text]
        for name in stale:
            print(f"docs/09-analysis.md: block {name!r} is stale", file=sys.stderr)
        return 1 if stale else 0
    for name, text in blocks.items():
        print(f"<!-- BEGIN GENERATED: {name} -->\n{text}\n<!-- END GENERATED: {name} -->\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
