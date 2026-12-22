"""The conformance kit over every registered surface and hop (docs/10 §9.4).

`test_surface_conforms` and `test_hop_conforms` are parametrized over the
live `registry.SURFACES` and `registry.HOPS`, so a surface registered later
is collected with no new test code.  The rest tests the kit itself: the
source-word map follows the registry, the seeds and populations are the
§9.4 ones, and toy surfaces with a known defect (an alphabet leak, a
decode that is not the inverse, no `units`) fail it while a correct toy
passes.
"""
from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import MappingProxyType

import pytest

from conformance import kit
from keypath import registry
from keypath.surfaces import en
from keypath.surfaces.base import (
    EncodedWord,
    Surface,
    Unit,
    UnitCandidates,
    tokenized_native_encoder,
)

SURFACES = tuple(registry.SURFACES)
HOPS = tuple(registry.HOPS)

# docs/10 §9.4's exhaustive domains: (units, distinct keys strings).  A
# surface registered later adds its line when it lands (the kit runs on it
# either way).
DOMAIN_SIZES: dict[tuple[str, str], tuple[int, int]] = {
    ("zh", "zh_daqian"): (26_097, 1_412),
    ("zh", "zh_pinyin"): (26_097, 1_412),
    ("ja", "ja_romaji"): (130_697, 130_697),
    ("es", "es_accent"): (51, 51),        # a-z and the 25 variants
    ("en", "en_identity"): (26, 26),
    ("ko", "ko_dubeolsik"): (11_223, 11_223),
    ("zh", "ko_dubeolsik"): (28_472, 555),
    ("ru", "ru_jcuken"): (33, 33),
    ("zh", "zh_cangjie"): (18_687, 17_758),   # M13: every (code, index) pair
    ("zh", "zh_quick"): (18_687, 646),
    ("vi", "vi_telex"): (111_003, 111_003),   # M15: every syllable of G
    ("vi", "vi_vni"): (111_003, 111_003),     # M15 stretch: the same G
    ("zh", "zh_eten"): (26_097, 1_412),       # M16: Dàqiān's pairs, ETen keys
    ("zh", "zh_jyutping"): (18_378, 1_716),   # M16: every (reading, index) pair
    ("ja", "ja_kana"): (130_697, 130_697),    # M16: every SKK reading, kana keys
    ("el", "el_greek"): (36, 36),             # M17: the 36 letters
}


def _ids(pairs: tuple[tuple[str, str], ...], sep: str) -> list[str]:
    return [f"{a}{sep}{b}" for a, b in pairs]


# ============================================================ the kit run

@pytest.mark.parametrize("pair", SURFACES, ids=_ids(SURFACES, "-"))
def test_surface_conforms(pair: tuple[str, str]) -> None:
    report = kit.check_surface(registry.SURFACES[pair])
    if pair in DOMAIN_SIZES:
        assert (report.units, report.unit_keys) == DOMAIN_SIZES[pair]


@pytest.mark.parametrize("pair", HOPS, ids=_ids(HOPS, ">"))
def test_hop_conforms(pair: tuple[str, str]) -> None:
    report = kit.check_hop(registry.HOPS[pair])
    words = kit.hop_source_words(registry.HOPS[pair])
    assert report.samples == min(kit.SAMPLES, len(words))
    assert 0 < report.crossed <= report.samples


def test_the_kit_is_collected_for_the_live_registry() -> None:
    """The parametrization is the live registry at collection time."""
    assert SURFACES == tuple(registry.SURFACES)
    assert HOPS == tuple(registry.HOPS)


def test_at_m13_the_kit_covers_ten_surfaces_and_ten_hops() -> None:
    """docs/10 §10 M13: the kit is collected for 10 surfaces (v2.0's eight,
    then Cangjie and Quick) and 10 hops (v2.0's).  Later milestones append
    (§1.3), so this pins the M13 prefix, each with its §9.4 domain size."""
    from v2_snapshot import V2_HOPS, V2_SURFACES

    m13 = (*V2_SURFACES, ("zh", "zh_cangjie"), ("zh", "zh_quick"))
    assert SURFACES[:10] == m13 and len(SURFACES) >= 10
    assert HOPS[:10] == V2_HOPS and len(HOPS) >= 10
    assert set(m13) <= set(DOMAIN_SIZES)


def test_at_m16_the_kit_covers_fifteen_surfaces_and_ten_hops() -> None:
    """docs/10 §1.3 appends through M16 (kana did not slip): the kit is
    collected for 15 surfaces (M13's ten, then M15's Telex and VNI, then
    M16's ETen, Jyutping and kana, in landing order) and still the 10 hops
    of v2.0 (M17 adds the first new ones).  Later milestones append, so
    this pins the M16 prefix, each surface with its §9.4 domain size."""
    from v2_snapshot import V2_HOPS, V2_SURFACES

    m16 = (*V2_SURFACES, ("zh", "zh_cangjie"), ("zh", "zh_quick"),
           ("vi", "vi_telex"), ("vi", "vi_vni"),
           ("zh", "zh_eten"), ("zh", "zh_jyutping"), ("ja", "ja_kana"))
    assert len(m16) == 15
    assert SURFACES[:15] == m16 and len(SURFACES) >= 15
    assert HOPS[:10] == V2_HOPS and len(HOPS) >= 10
    assert set(m16) <= set(DOMAIN_SIZES)


def test_at_m17_the_kit_covers_sixteen_surfaces_and_twelve_hops() -> None:
    """docs/10 §1.3 appends at M17: the kit is collected for 16 surfaces
    (M16's fifteen, then (el, el_greek)) and 12 hops (v2.0's ten, then
    en>el and el>en).  Later milestones append, so this pins the M17
    prefix, each surface with its §9.4 domain size (el: 36 letters)."""
    from v2_snapshot import V2_HOPS

    assert SURFACES[15] == ("el", "el_greek") and len(SURFACES) >= 16
    assert HOPS[:12] == (*V2_HOPS, ("en", "el"), ("el", "en")) and len(HOPS) >= 12
    assert set(SURFACES[:16]) <= set(DOMAIN_SIZES)
    assert DOMAIN_SIZES[("el", "el_greek")] == (36, 36)


def test_every_registered_surface_sets_units() -> None:
    """§9.4: every registered surface sets the domain enumeration."""
    missing = [s.name for s in registry.SURFACES.values() if s.units is None]
    assert not missing


def test_hop_sources_follow_the_registry() -> None:
    """One source-word domain per registered hop, in registry order."""
    assert list(kit.HOP_SOURCES) == list(registry.HOPS)


# ============================================== seeds and populations

def test_the_seeds_are_the_registry_ordinals() -> None:
    """§9.4: 20260927 + the surface ordinal, 20261927 + the hop ordinal."""
    surfaces = registry.SURFACES
    assert kit.SURFACE_SEED + kit.surface_ordinal(surfaces[("zh", "zh_daqian")]) == 20260927
    assert kit.SURFACE_SEED + kit.surface_ordinal(surfaces[("ru", "ru_jcuken")]) == 20260934
    assert kit.HOP_SEED + kit.hop_ordinal(registry.HOPS[("en", "zh")]) == 20261927
    assert kit.HOP_SEED + kit.hop_ordinal(registry.HOPS[("ru", "en")]) == 20261936


def test_the_populations_are_lists_in_a_fixed_order() -> None:
    """§9.4 determinism: sorted alphabets, file-order SKK pairs and
    lexicon headwords, forward-list-order hop source words."""
    union = kit.union_alphabet()
    assert union == sorted(set(union))
    assert {s for surface in registry.SURFACES.values() for s in surface.alphabet} == set(union)
    assert {lang: kit.lexicon_tables(lang) for lang in ("zh", "ja", "es", "en", "ko", "ru")} == {
        "zh": ("zh_en_cedict.tsv",),
        "ja": ("ja_en_jmdict.tsv",),
        "es": ("es_en_freedict.tsv",),
        "en": (),
        "ko": ("ko_en_kengdic.tsv",),
        "ru": ("ru_en_freedict.tsv",),
    }
    assert kit.lexicon_headwords("zh")[:3] == ["〇", "ㄏㄤ", "㐄"]
    assert kit.lexicon_headwords("ru")[:2] == ["а", "аангич"]
    pairs = kit.skk_pairs()
    assert pairs[:3] == [("あ", 0), ("あ", 1), ("あ", 2)]
    assert len({reading for reading, _ in pairs}) == 130_697
    en_zh = kit.hop_source_words(registry.HOPS[("en", "zh")])
    assert isinstance(en_zh, list) and len(en_zh) == len(set(en_zh))
    # A reverse index's forward-list order is first occurrence in its table
    # file (〇 "zero", then ㄏㄤ "(Tw) (slang) popular/…"; ヽ "repetition
    # mark in katakana"; 검은고니 "black swan", 경계인 "marginal man").
    assert en_zh[:4] == ["zero", "tw", "slang", "popular"]
    assert kit.hop_source_words(registry.HOPS[("en", "ja")])[:4] == [
        "repetition", "mark", "in", "katakana"
    ]
    assert kit.hop_source_words(registry.HOPS[("en", "ko")])[:4] == [
        "black", "swan", "marginal", "man"
    ]


# Run in a fresh interpreter per hash seed: one JSON object with a digest of
# every kit population and of each hop's drawn sample, plus a canary (a
# set's iteration order) that proves the two processes hash strings
# differently.
_POPULATIONS_SCRIPT = """
import hashlib, json, random
from conformance import kit
from keypath import registry

def digest(obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    return [len(obj), hashlib.sha256(data).hexdigest()]

out = {
    "canary": list({f"w{i}" for i in range(32)}),
    "union alphabet": digest(kit.union_alphabet()),
    "skk pairs": digest(kit.skk_pairs()),
}
for language in registry.LANGUAGES:
    out[f"{language} lexicon headwords"] = digest(kit.lexicon_headwords(language))
for (source, target), hop in registry.HOPS.items():
    words = kit.hop_source_words(hop)
    rng = random.Random(kit.HOP_SEED + kit.hop_ordinal(hop))
    out[f"{source}>{target} source words"] = digest(words)
    out[f"{source}>{target} sample"] = digest(kit._sample(rng, words))
for (language, layout), surface in registry.SURFACES.items():
    out[f"{language}/{layout} alphabet"] = digest(sorted(surface.alphabet))
    out[f"{language}/{layout} units"] = digest([list(u) for u in surface.units()])
print(json.dumps(out, ensure_ascii=False))
"""


def test_the_populations_do_not_depend_on_the_hash_seed() -> None:
    """§9.4 determinism across processes: every population, and so every
    sample a seed draws, is the same under two PYTHONHASHSEED values, so a
    kit failure reported with its seed reproduces in any other process.
    (Regression: en>zh, en>ja and en>ko once took their source words from
    maps whose keys were inserted from a set)"""
    root = Path(__file__).resolve().parents[2]
    procs = []
    for hash_seed in ("0", "1"):
        env = {
            **os.environ,
            "PYTHONHASHSEED": hash_seed,
            "PYTHONPATH": os.pathsep.join([str(root), str(root / "tests")]),
        }
        procs.append(subprocess.Popen(
            [sys.executable, "-c", _POPULATIONS_SCRIPT],
            cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8",
        ))
    runs = []
    for proc in procs:
        stdout, stderr = proc.communicate(timeout=300)
        assert proc.returncode == 0, stderr
        runs.append(json.loads(stdout))
    first, second = runs
    assert first.pop("canary") != second.pop("canary"), "the hash seeds did not take effect"
    assert list(first) == list(second)
    differ = [name for name in first if first[name] != second[name]]
    assert not differ, f"populations that depend on the hash seed: {differ}"


def test_a_hop_without_a_source_domain_fails_the_kit(monkeypatch: pytest.MonkeyPatch) -> None:
    sources = dict(kit.HOP_SOURCES)
    del sources[("ru", "en")]
    monkeypatch.setattr(kit, "HOP_SOURCES", sources)
    with pytest.raises(AssertionError, match="no source-word domain"):
        kit.check_hop(registry.HOPS[("ru", "en")])


# ======================================================= toy surfaces

LOWER = "abcdefghijklmnopqrstuvwxyz"


def _identity(chunk: str) -> str:
    return chunk


def _next_letter(chunk: str) -> str:
    """A 'decode' that is not the inverse of typing: a -> b, ..., z -> a."""
    return "".join(LOWER[(LOWER.index(ch) + 1) % 26] for ch in chunk)


def _toy(layout: str, alphabet: str, decode: Callable[[str], str]) -> Surface:
    """An en surface that types a-z as themselves and declares `alphabet`;
    its decode is `decode`.  Its units are the 26 letters."""

    def encode_word(word: str, selector_mode: str) -> EncodedWord | None:
        del selector_mode
        if not word or any(ch not in LOWER for ch in word):
            return None
        return [{"len": len(word)}], word

    def decode_unit(chunk: str, unit: Unit, selector_mode: str) -> str:
        del unit, selector_mode
        return decode(chunk)

    def candidates_for(chunk: str, selector_mode: str) -> UnitCandidates:
        del selector_mode
        text = decode(chunk)
        return UnitCandidates(reading=text, candidates=(text,), identity=True)

    return Surface(
        language=en.LANGUAGE.code,
        layout=layout,
        route_tail=(f"keystroke:{layout}",),
        alphabet=frozenset(alphabet),
        tables=(),
        homophone_layer=False,
        selector_modes=("keyed",),
        encode_word=encode_word,
        encode_native=tokenized_native_encoder(en.LANGUAGE, encode_word),
        decode_unit=decode_unit,
        candidates_for=candidates_for,
        units=lambda: ((letter, None, letter) for letter in LOWER),
    )


def _register(monkeypatch: pytest.MonkeyPatch, surface: Surface) -> None:
    surfaces = dict(registry.SURFACES)
    surfaces[(surface.language, surface.layout)] = surface
    monkeypatch.setattr(registry, "SURFACES", MappingProxyType(surfaces))


def test_a_correct_toy_surface_passes_the_kit(monkeypatch: pytest.MonkeyPatch) -> None:
    """The control: the toys below fail only through their defect."""
    toy = _toy("toy_ok", LOWER, _identity)
    _register(monkeypatch, toy)
    report = kit.check_surface(toy)
    assert (report.units, report.unit_keys, report.samples) == (26, 26, 0)
    assert report.parsed_chunks > 0


def test_a_toy_surface_with_an_alphabet_leak_fails_the_kit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It types `z` but declares a-y."""
    toy = _toy("toy_leak", LOWER[:-1], _identity)
    _register(monkeypatch, toy)
    kit.check_registration(toy)  # registered and well declared otherwise
    with pytest.raises(AssertionError, match=r"\['z'\] are outside the toy_leak alphabet"):
        kit.check_surface(toy)


def test_a_toy_surface_whose_decode_is_not_the_inverse_fails_the_kit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    toy = _toy("toy_shift", LOWER, _next_letter)
    _register(monkeypatch, toy)
    kit.check_registration(toy)
    with pytest.raises(AssertionError, match="gives 'b', so decode is not the inverse"):
        kit.check_surface(toy)


def test_a_surface_without_units_fails_the_kit(monkeypatch: pytest.MonkeyPatch) -> None:
    toy = dataclasses.replace(
        _toy("toy_nounits", LOWER, _identity), units=None
    )
    _register(monkeypatch, toy)
    with pytest.raises(AssertionError, match="units .* is not set"):
        kit.check_surface(toy)


def test_an_unregistered_surface_fails_the_kit() -> None:
    with pytest.raises(AssertionError, match="not the registry's surface"):
        kit.check_surface(_toy("toy_unregistered", LOWER, _identity))
