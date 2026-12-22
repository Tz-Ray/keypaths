"""docs/09-analysis.md is measured from the tables (docs/07 §10 M12).

- The generated blocks in docs/09 are byte-identical to a fresh run of
  scripts/analysis.py (so the document can never drift from the tables),
  and the prose outside them states no measured number.
- Each metric is checked on hand-computed cases: the 07 §10 key-size
  formula (你好 on Dàqiān is log2(32) + log2(4) = 7 bits, read from the
  tables), residual text, hop choices, the unit-boundary parse count, the
  size and rank statistics.
- The analysis covers every registered surface and hop, and reads the
  test corpora from the test modules instead of copying them.
"""
from __future__ import annotations

import importlib.util
import math
import re
import sys
import unicodedata
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import challenge_checks as cc
from keypath import registry
from keypath.errors import KeypathError
from keypath.tables import cedict, es_en, ru_en, skk, zh_chars
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "analysis.py"
DOC = ROOT / "docs" / "09-analysis.md"
LINK = "[`docs/09-analysis.md`](docs/09-analysis.md)"


@pytest.fixture(scope="module")
def analysis() -> ModuleType:
    spec = importlib.util.spec_from_file_location("analysis_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def analysed(analysis: ModuleType) -> Any:
    """One full run of the analysis (the expensive part, done once)."""
    return analysis.analyse()


@pytest.fixture(scope="module")
def fresh(analysis: ModuleType, analysed: Any) -> dict[str, str]:
    return analysis.generate(analysed)


def _walk(analysis: ModuleType, text: str, **kwargs: Any) -> Any:
    result = encode(text, **kwargs)
    walk = analysis.walk_key(result.ciphertext, result.key)
    assert walk.plaintext == decode(result.ciphertext, result.key)
    return walk


# ================================================== the document is current

def test_generated_blocks_are_fresh(analysis: ModuleType, fresh: dict[str, str]) -> None:
    doc = DOC.read_text(encoding="utf-8")
    blocks = analysis.doc_blocks(doc)
    assert list(blocks) == list(fresh), "docs/09 must hold exactly the generated blocks, in order"
    for name, text in fresh.items():
        assert blocks[name] == text, (
            f"docs/09 block {name!r} is stale: run `python scripts/analysis.py --write`"
        )
    assert analysis.rewrite(doc, fresh) == doc  # --write is a no-op on a current doc


def test_the_challenge_blocks_cover_the_pack(analysis: ModuleType) -> None:
    """docs/10 §10 M18: docs/09's regenerated blocks cover challenges 01–12
    (`challenges()` globs every `puzzles/challenge-*`)."""
    twelve = [f"challenge-{n:02d}" for n in range(1, 13)]
    blocks = analysis.doc_blocks(DOC.read_text(encoding="utf-8"))
    assert re.findall(r"^\| (challenge-\d\d) \|", blocks["challenges"], re.MULTILINE) == twelve
    assert "The 12 shipped challenges carry" in blocks["headline"]
    assert re.search(r"^\| challenges \| `puzzles/challenge-\*` \| each shipped key \| 12 \|",
                     blocks["corpora"], re.MULTILINE)


def test_check_and_write_modes(
    analysis: ModuleType, fresh: dict[str, str], tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(analysis, "generate", lambda a=None: fresh)
    assert analysis.main(["--check"]) == 0
    stale = tmp_path / "09.md"
    doc = DOC.read_text(encoding="utf-8")
    first = next(iter(fresh))
    stale.write_text(doc.replace(fresh[first], "stale"), encoding="utf-8")
    monkeypatch.setattr(analysis, "DOC", stale)
    capsys.readouterr()
    assert analysis.main(["--check"]) == 1
    assert f"block {first!r} is stale" in capsys.readouterr().err
    assert analysis.main(["--write"]) == 0
    assert stale.read_text(encoding="utf-8") == doc


def test_the_commands_the_doc_shows_are_the_scripts_modes() -> None:
    commands = [
        line for block in cc.fenced_blocks(DOC.read_text(encoding="utf-8"))
        for line in block.splitlines() if line.strip()
    ]
    assert commands == [
        ".venv/bin/python scripts/analysis.py --check",
        ".venv/bin/python scripts/analysis.py --write",
    ]


# Digits the prose may use: references (docs/NN, §N.N, v1.0, M12, the
# title's 09, section numbers), UTF-8, log2, 2^k, rank 0, tier-2/tier-3.
_ALLOWED_DIGITS = re.compile(
    r"docs/0\d|§\d+(?:\.\d+)?|v\d+\.\d+|\bM\d+\b|^# 09 |^#+ \d+\. |UTF-8|log2|"
    r"2\^\*k\*|[Rr]ank 0|tier-\d(?:/\d)?",
    re.MULTILINE,
)


def test_prose_states_no_measured_number(analysis: ModuleType) -> None:
    doc = DOC.read_text(encoding="utf-8")
    for name in analysis.doc_blocks(doc):
        doc = analysis.block_re(name).sub("", doc)
    doc = re.sub(r"^```.*?^```$", "", doc, flags=re.MULTILINE | re.DOTALL)
    doc = re.sub(r"`[^`\n]+`", "", doc)
    doc = _ALLOWED_DIGITS.sub("", doc)
    assert re.findall(r".{0,30}\d.{0,30}", doc) == []


def test_readme_links_docs_09_under_design_and_analysis() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert LINK in cc.section(readme, "Design & analysis")


# ============================================================ key size

def test_nihao_on_daqian_is_7_bits(analysis: ModuleType) -> None:
    table = zh_chars().candidates_by_reading
    assert len(table["ㄋㄧˇ"]) == 32 and len(table["ㄏㄠˇ"]) == 4  # su3, cl3
    walk = _walk(analysis, "你好", source_language="zh")
    assert [(c.kind, c.where, c.n, c.index) for c in walk.choices] == [
        ("homophone", "(zh, zh_daqian)", 32, 0),
        ("homophone", "(zh, zh_daqian)", 4, 0),
    ]
    assert walk.choice_bits == walk.key_bits == math.log2(32) + math.log2(4) == 7.0
    assert walk.residual_bytes == 0


def test_rank_0_of_32_costs_5_bits(analysis: ModuleType) -> None:
    [choice] = _walk(analysis, "你", source_language="zh").choices
    assert (choice.n, choice.index, choice.bits) == (32, 0, 5.0)
    [choice] = _walk(analysis, "妳", source_language="zh").choices
    assert (choice.n, choice.index, choice.bits) == (32, 1, 5.0)


def test_a_choice_from_a_set_of_one_costs_0_bits(analysis: ModuleType) -> None:
    assert zh_chars().candidates_by_reading["ㄅㄞˊ"] == ("白",)
    walk = _walk(analysis, "白", source_language="zh")
    assert [(c.n, c.index) for c in walk.choices] == [(1, 0)]
    assert walk.key_bits == 0.0


def test_tier_3_literals_cost_8_bits_per_utf8_byte(analysis: ModuleType) -> None:
    ascii_ = _walk(analysis, "你好abc", source_language="zh")
    assert (ascii_.residual_bytes, ascii_.key_bits) == (3, 7.0 + 24)
    circled = _walk(analysis, "你好①", source_language="zh")  # U+2460: 3 UTF-8 bytes
    assert (circled.residual_bytes, circled.key_bits) == (3, 7.0 + 24)
    literal_only = _walk(analysis, "abc", source_language="zh")
    assert (literal_only.choices, literal_only.key_bits) == ((), 24)


def test_tier_2_patch_text_counts_only_its_replacement_bytes(analysis: ModuleType) -> None:
    result = encode("good morning", source_language="en", route_language="zh",
                    translation_mode="free")
    patch = result.key["segments"][0]["words"][0]["translation"]["patch"]
    assert patch == [[0, 2, "g"], [3, 5, "o"], [6, 52, ""]]  # offsets are structure
    walk = analysis.walk_key(result.ciphertext, result.key)
    assert walk.residual_bytes == 2
    assert walk.key_bits == walk.choice_bits + 16
    assert all(c.kind == "homophone" for c in walk.choices)


def test_a_hop_record_is_a_choice_from_its_list(analysis: ModuleType) -> None:
    glosses = cedict().glosses_by_trad["你好"]
    walk = _walk(analysis, "hello", source_language="en", route_language="zh")
    assert [(c.kind, c.where, c.n, c.index) for c in walk.choices] == [
        ("homophone", "(zh, zh_daqian)", 32, 0),
        ("homophone", "(zh, zh_daqian)", 4, 0),
        ("hop", "translate:en>zh", len(glosses), glosses.index("hello")),
    ]
    assert walk.key_bits == 7.0 + math.log2(len(glosses))


def test_bijective_and_inline_units_are_no_keyed_choice(analysis: ModuleType) -> None:
    for text, kwargs in (("привет мир", {"source_language": "ru"}),
                         ("안녕하세요", {"source_language": "ko"}),
                         ("pingüino", {"source_language": "es"}),
                         ("hello", {"source_language": "en"}),
                         ("東京", {"source_language": "ja", "selector_mode": "inline"}),
                         ("ありがとう", {"source_language": "ja", "selector_mode": "inline"}),
                         ("です", {"source_language": "ja"})):  # kana, no SKK reading
        walk = _walk(analysis, text, **kwargs)
        assert (walk.choices, walk.key_bits) == ((), 0.0), text
    [keyed] = _walk(analysis, "東京", source_language="ja").choices
    assert keyed.kind == "homophone" and keyed.where == "(ja, ja_romaji)"


def test_a_keyed_ja_unit_chooses_among_its_candidates_and_its_kana(
    analysis: ModuleType,
) -> None:
    """On a keyed (ja, ja_romaji) unit the key picks one of the kana's SKK
    candidates by index, or the kana itself by leaving the index out: n + 1
    options, the kana last (M12 final review).  A kana with no SKK reading
    has only itself, so there is no choice."""
    table = skk().candidates_by_reading
    assert "です" not in table
    for text, kana, index in (("東京", "とうきょう", 0),        # a candidate
                              ("ありがとう", "ありがとう", 2),  # the kana, set of 3
                              ("きって", "きって", 1),          # the kana, set of 2
                              ("は", "は", len(table["は"]))):
        result = encode(text, source_language="ja")
        walk = analysis.walk_key(result.ciphertext, result.key)
        assert walk.plaintext == decode(result.ciphertext, result.key) == text
        n = len(table[kana]) + 1
        assert [(c.kind, c.n, c.index) for c in walk.choices] == [("homophone", n, index)], text
        assert walk.key_bits == math.log2(n)
    # the kana option is real: the same ciphertext without the index is the kana
    result = encode("東京", source_language="ja")
    result.key["segments"][0]["words"][0]["units"][0].pop("homophone_index")
    assert decode(result.ciphertext, result.key) == "とうきょう"
    # ... and only ja has it: a zh unit without its index does not decode
    result = encode("你", source_language="zh")
    result.key["segments"][0]["words"][0]["units"][0].pop("homophone_index")
    with pytest.raises(KeypathError, match="missing homophone_index"):
        decode(result.ciphertext, result.key)
    # docs/10 §8.6: M16 adds (ja, ja_kana), ja_romaji with another edge
    assert set(analysis.READING_OPTION) == {("ja", "ja_romaji"), ("ja", "ja_kana")}


def test_walk_key_spans_follow_the_segments(analysis: ModuleType) -> None:
    result = encode("la luna y el sol de la ciudad", source_language="es", segments=[
        {"length": 7, "route": "ja", "selector_mode": "inline"},
        {"length": 9, "route": "en"},
        {"length": 13, "route": "zh"},
    ])
    walk = analysis.walk_key(result.ciphertext, result.key)
    assert walk.plaintext == decode(result.ciphertext, result.key)
    assert [s.surface.name for s in walk.spans] == [
        "(ja, ja_romaji)", "(en, en_identity)", "(zh, zh_daqian)"]
    assert walk.spans[0].start == 0 and walk.spans[-1].end == len(result.ciphertext)
    assert all(a.end == b.start for a, b in zip(walk.spans, walk.spans[1:]))


# ====================================================== unit boundaries

def test_unit_parses_by_hand(analysis: ModuleType) -> None:
    daqian = registry.surface("zh", "zh_daqian")
    # s|u3|cl3, su3|cl3, s|u3|c|l3, su3|c|l3: ㄋ and ㄏ are readings of their own
    assert analysis.unit_parses(daqian, "su3cl3", "keyed") == 4
    pinyin = registry.surface("zh", "zh_pinyin")
    assert analysis.unit_parses(pinyin, "ni3hao3", "keyed") == 1  # the tone digit ends a unit
    assert analysis.unit_parses(registry.surface("en", "en_identity"), "abc", "keyed") == 4
    ko = registry.surface("ko", "ko_dubeolsik")
    assert analysis.unit_parses(ko, "rk", "keyed") == 2  # 가, or ㄱ + ㅏ
    assert analysis.unit_parses(daqian, "", "keyed") == 1


def test_boundary_bits_sum_over_segments(analysis: ModuleType) -> None:
    result = encode("你好", source_language="zh")
    walk = analysis.walk_key(result.ciphertext, result.key)
    assert analysis.boundary_bits(result.ciphertext, walk) == 2.0


# ========================================================== statistics

def test_size_stats_by_hand(analysis: ModuleType) -> None:
    s = analysis.size_stats([100, 1, 2, 5, 40, 1])
    assert (s.count, s.singletons, s.minimum, s.median, s.p90, s.p99, s.maximum) == (
        6, 2, 1, 3.5, 100, 100, 100)
    assert s.mean == pytest.approx(149 / 6)
    assert s.histogram == (2, 1, 1, 0, 1, 1)  # 1 | 2-4 | 5-9 | 10-31 | 32-99 | 100+
    assert [analysis.bucket_label(lo, hi) for lo, hi in analysis.BUCKETS] == [
        "1", "2–4", "5–9", "10–31", "32–99", "100+"]
    with pytest.raises(ValueError):
        analysis.size_stats([])


def test_nearest_rank_percentiles(analysis: ModuleType) -> None:
    values = list(range(1, 11))
    assert analysis.nearest_rank(values, 90) == 9
    assert analysis.nearest_rank(values, 99) == 10
    assert analysis.nearest_rank(values, 50) == 5
    assert analysis.nearest_rank([7], 99) == 7


def test_rank_stats_by_hand(analysis: ModuleType) -> None:
    Choice = analysis.Choice
    stats = analysis.rank_stats([
        Choice("homophone", "x", 32, 0), Choice("homophone", "x", 4, 1),
        Choice("homophone", "x", 1, 0), Choice("hop", "y", 3, 2),
    ])
    assert (stats.choices, stats.ambiguous, stats.rank0, stats.ambiguous_rank0,
            stats.max_rank) == (4, 3, 2, 1, 2)
    assert stats.mean_rank == 0.75
    assert analysis.rank_stats([]).choices == 0


def test_formatting(analysis: ModuleType) -> None:
    assert analysis.num(3.0) == "3" and analysis.num(3.5) == "3.50"
    assert analysis.pct(1, 3) == "33.3%" and analysis.pct(0, 0) == "—"


# ============================================================= coverage

def test_every_registered_surface_and_hop_is_measured(analysis: ModuleType) -> None:
    for key, surface in registry.SURFACES.items():
        in_homophone = key in analysis.HOMOPHONE_DOMAINS
        assert in_homophone == surface.homophone_layer, key
        assert in_homophone != (key in analysis.BIJECTIVE), key
    assert set(analysis.HOMOPHONE_DOMAINS) | set(analysis.BIJECTIVE) == set(registry.SURFACES)
    assert set(analysis.HOP_DOMAINS) == set(registry.HOPS)


def test_hop_domains_are_the_lists_the_hops_walk(analysis: ModuleType) -> None:
    """Each hop domain maps a word to exactly hop.edge.backward(word)."""
    for pair, (_source, words) in analysis.HOP_DOMAINS.items():
        mapping = words()
        edge = registry.HOPS[pair].edge
        for word in sorted(mapping)[:200]:
            assert edge.backward(word) == mapping[word], (pair, word)


def test_the_el_hop_domains_are_exactly_their_backward_domains(analysis: ModuleType) -> None:
    """docs/10 §10 (M17): `en>el` (Greek headwords → translations) and
    `el>en` (English words → Greek candidates) enter HOP_DOMAINS, each word
    list exactly the domain of its edge.backward: every word of the list,
    not a sample, maps to its backward list (never empty), and a word of
    the other language, outside the list, has none."""
    from keypath.tables import el_en

    expected = {("en", "el"): ("Greek headwords → translations", el_en().translations_by_el,
                               34_383, "cat"),
                ("el", "en"): ("English words → Greek candidates", el_en().candidates_by_en,
                               35_854, "γάτα")}
    for pair, (source, table, size, outsider) in expected.items():
        name, words = analysis.HOP_DOMAINS[pair]
        mapping = words()
        assert name == source and mapping is table and len(mapping) == size, pair
        edge = registry.HOPS[pair].edge
        for word in mapping:
            assert edge.backward(word) == mapping[word] != (), (pair, word)
        assert outsider not in mapping and edge.backward(outsider) == (), pair
    assert registry.HOPS[("en", "el")].edge.backward("γάτα") == ("queen", "cat")
    assert registry.HOPS[("el", "en")].edge.backward("cat") == ("γάτα", "γάτος", "γατί")


def test_corpora_are_imported_not_copied() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    import test_walk_roundtrip_en
    import test_walk_roundtrip_zh
    for text in ("植物學", "三民主義", "the cat sat on the mat",
                 test_walk_roundtrip_zh.CURATED[5], test_walk_roundtrip_en.CORPUS[3]):
        assert text not in source


def test_the_corpora_prose_names_every_corpus_the_table_lists() -> None:
    """The "Test corpora" paragraph names, in the generated table's order,
    each language whose round-trip corpus, golden vectors or translation
    routes the corpora table lists (M15's vi and M17's el rows once went
    unnamed there)."""
    doc = DOC.read_text(encoding="utf-8")
    block = re.search(r"<!-- BEGIN GENERATED: corpora -->(.*?)<!-- END GENERATED: corpora -->", doc, re.DOTALL)
    assert block is not None
    listed: dict[str, list[str]] = {"round-trip": [], "vectors": [], "routes": []}
    for line in block.group(1).splitlines():
        if not line.startswith("| ") or line.startswith("| corpus "):
            continue
        language, _, kind = line.split("|")[1].strip().partition(" ")
        if kind in listed and language not in listed[kind]:
            listed[kind].append(language)
    assert listed["round-trip"][-1] == "el" and listed["routes"][-1] == "el"
    prose = re.search(r"imported from the test modules and never copied: the ([a-z, ]+?) round-trip corpora, "
                      r"the ([a-z, ]+?) golden vectors, and the translation routes of the ([a-z, ]+?) tests\.",
                      " ".join(doc.split()))
    assert prose is not None
    named = [re.split(r", | and ", group) for group in prose.groups()]
    assert named == [listed["round-trip"], listed["vectors"], listed["routes"]]


# ================================================ M12 final review: prose

def test_headline_compares_hop_choices_with_hop_choices(
    analysis: ModuleType, analysed: Any, fresh: dict[str, str]
) -> None:
    """The frozen control is quoted over its translation-hop choices, like
    the round-trip share it is set against, not over all its choices."""
    frozen = [c for r in analysed.runs if r.name == "frozen v1.0"
              for m in r.messages for c in m.walk.choices]
    hops = analysis.rank_stats([c for c in frozen if c.kind == "hop"])
    everything = analysis.rank_stats(frozen)
    assert hops.choices < everything.choices
    line = [ln for ln in fresh["headline"].splitlines() if "frozen v1.0" in ln][0]
    assert (f"have {analysis.pct(hops.rank0, hops.choices)} of their {hops.choices} "
            "translation-hop choices at rank 0") in line
    assert f" {analysis.pct(everything.rank0, everything.choices)} " not in line


def test_es_and_ru_hops_into_english_are_exact_reverse_indexes() -> None:
    """docs/09 §2: es>en and ru>en list only the headwords whose translation
    list holds the English entry whole (a phrase is its own entry), unlike
    the containment lists of zh>en, ja>en and ko>en."""
    for table, forward in ((es_en(), es_en().translations_by_es),
                           (ru_en(), ru_en().translations_by_ru)):
        for english, words in table.candidates_by_en.items():
            assert all(english in forward[w] for w in words), english
    assert "long-tailed duck" in ru_en().candidates_by_en
    zh = cedict()
    assert any("and" not in zh.glosses_by_trad[w] for w in zh.candidates_by_en["and"])
    assert len(zh.candidates_by_en["and"]) > len(ru_en().candidates_by_en["and"])


def test_residual_text_is_capped_not_absent_in_the_challenges(analysed: Any) -> None:
    """docs/09 §4: the leakage rule caps residual text in shipped challenges
    but does not remove it, and the doc says so."""
    assert any(m.walk.residual_bytes for _name, m in analysed.challenges)
    doc = DOC.read_text(encoding="utf-8")
    assert "keeps it out of shipped challenges" not in doc
    assert "does not forbid it" in doc


def test_eten_is_daqians_domain_typed_by_its_own_edge(analysis: ModuleType, analysed: Any) -> None:
    """docs/10 §10 (M16): zh_eten enters HOMOPHONE_DOMAINS with Dàqiān's
    reading domain typed by its own keystroke edge, and its SurfaceSizes
    equal zh_daqian's (a twin: same readings, same candidate lists)."""
    eten = analysis.HOMOPHONE_DOMAINS[("zh", "zh_eten")]
    daqian = analysis.HOMOPHONE_DOMAINS[("zh", "zh_daqian")]
    assert eten.source == daqian.source
    assert list(eten.readings()) == list(daqian.readings())
    assert eten.typed("ㄋㄧˇ") == "ne3" and daqian.typed("ㄋㄧˇ") == "su3"
    sizes = {(s.surface.language, s.surface.layout): s for s in analysed.surfaces}
    twin, original = sizes[("zh", "zh_eten")], sizes[("zh", "zh_daqian")]
    assert twin.surface is registry.SURFACES[("zh", "zh_eten")]
    assert (twin.source, twin.stats) == (original.source, original.stats)
    assert twin.stats.count == 1_412


def test_jyutping_is_its_readings_typed_as_written(analysis: ModuleType, analysed: Any) -> None:
    """docs/10 §10 (M16): zh_jyutping enters HOMOPHONE_DOMAINS with a working
    domain: its readings, typed as written; its sizes are §4.4's (1,716
    readings, 13.4% singletons, median 7, max 113)."""
    domain = analysis.HOMOPHONE_DOMAINS[("zh", "zh_jyutping")]
    assert domain.source == "zh_jyutping.tsv readings"
    assert domain.typed("nei5") == "nei5"
    sizes = {(s.surface.language, s.surface.layout): s for s in analysed.surfaces}
    jyutping = sizes[("zh", "zh_jyutping")]
    assert jyutping.surface is registry.SURFACES[("zh", "zh_jyutping")]
    assert (jyutping.stats.count, jyutping.stats.median, jyutping.stats.maximum) == (1_716, 7, 113)
    assert round(jyutping.stats.singleton_share, 3) == 0.134


def test_kana_is_romajis_domain_typed_by_its_own_edge(analysis: ModuleType, analysed: Any) -> None:
    """docs/10 §10 (M16): ja_kana enters HOMOPHONE_DOMAINS with ja_romaji's
    reading domain typed by its own keystroke edge, and its SurfaceSizes
    equal ja_romaji's (a twin: same readings, same candidate lists; under
    the sampling rule, the same sample)."""
    kana = analysis.HOMOPHONE_DOMAINS[("ja", "ja_kana")]
    romaji = analysis.HOMOPHONE_DOMAINS[("ja", "ja_romaji")]
    assert kana.source == romaji.source == "ja_skk.tsv readings"
    assert list(kana.readings()) == list(romaji.readings())
    assert kana.typed("とうきょう") == "s4g(4" and romaji.typed("とうきょう") == "toukyou"
    sizes = {(s.surface.language, s.surface.layout): s for s in analysed.surfaces}
    twin, original = sizes[("ja", "ja_kana")], sizes[("ja", "ja_romaji")]
    assert twin.surface is registry.SURFACES[("ja", "ja_kana")]
    assert (twin.source, twin.stats) == (original.source, original.stats)


# ================================== docs/10 §10: the sampling rule (M16)

def test_the_sampling_rule_is_on_in_code(analysis: ModuleType) -> None:
    """Switched on at M16, when `--check` exceeded 60 s: a constant, never a per-run option."""
    assert analysis.SAMPLING is True
    assert (analysis.SAMPLE_SIZE, analysis.SAMPLE_SEED) == (20_000, 20260927)
    source = SCRIPT.read_text(encoding="utf-8")
    assert "--sample" not in source and "SAMPLING = True" in source


def test_measured_items_samples_only_large_domains(analysis: ModuleType) -> None:
    import random

    small = {f"w{i:05d}" for i in range(20_000)}
    assert analysis.measured_items(small) == (sorted(small), 20_000)
    large = {f"w{i:06d}" for i in range(20_001)}
    items, total = analysis.measured_items(large)
    assert total == 20_001 and len(items) == 20_000 and items == sorted(items)
    assert items == sorted(random.Random(20260927).sample(sorted(large), 20_000))
    # a function of the domain alone, not of its iteration order
    assert analysis.measured_items(list(reversed(sorted(large))))[0] == items
    assert analysis.sample_note(20_000, 130_697) == ", sample of 20,000 of 130,697"
    assert analysis.sample_note(1_412, 1_412) == ""


def test_the_sampled_rows_say_so_and_twins_share_the_sample(
    analysis: ModuleType, analysed: Any
) -> None:
    """Domains over 20,000 items: ja_romaji's and ja_kana's 130,697 SKK
    readings, vi_telex's and vi_vni's 111,003 syllables; every other domain,
    the hop domains and the corpora are measured whole."""
    note_ja = ", sample of 20,000 of 130,697"
    note_vi = ", sample of 20,000 of 111,003"
    for s in analysed.surfaces:
        key = (s.surface.language, s.surface.layout)
        if key in (("ja", "ja_romaji"), ("ja", "ja_kana")):
            assert s.source == "ja_skk.tsv readings" + note_ja and s.stats.count == 20_000
        else:
            assert "sample" not in s.source, key
            assert s.stats.count == len(list(analysis.HOMOPHONE_DOMAINS[key].readings())), key
    for b in analysed.bijections:
        key = (b.surface.language, b.surface.layout)
        if key[0] == "vi":
            assert b.source.endswith(note_vi) and b.symbols == b.distinct_keys == 20_000
        else:
            assert "sample" not in b.source, key
    assert sum(stats.count for _length, stats in analysed.ja_lengths) == 20_000
    fresh_blocks = analysis.generate(analysed)
    assert "| reading length (kana) | readings" + note_ja + " |" in fresh_blocks["ja-by-length"]
    for h in analysed.hops:
        _source, words = analysis.HOP_DOMAINS[(h.hop.source, h.hop.target)]
        assert h.stats.count == len(words()), h.hop.name
    ja_corpus = [r for r in analysed.runs if r.name == "ja round-trip"]
    assert [len(r.messages) for r in ja_corpus] == [11, 11]


# ============================ docs/10 §10 M19: where the ambiguity lives

ZH_KEYBOARD_ROWS = [  # docs/10 §10 M19's order and the layout each name means
    ("Dàqiān", ("zh", "zh_daqian")), ("ETen", ("zh", "zh_eten")),
    ("Pinyin", ("zh", "zh_pinyin")), ("hanja", ("zh", "ko_dubeolsik")),
    ("Jyutping", ("zh", "zh_jyutping")), ("Quick", ("zh", "zh_quick")),
    ("Cangjie", ("zh", "zh_cangjie")),
]

# docs/10 §10 M19 "Accept when", verbatim: ciphertext, key bits, unit
# parses and, where the spec prints them, unit-boundary bits (log2 of the
# parses; 0.00 for a single parse).
WELCOME_HOME = {
    "Dàqiān": ("cj0u/6ru8", "14.78", "16", "4.00"),
    "ETen": ("hx8e-2gea", "14.78", "16", "4.00"),
    "Pinyin": ("huan1ying2jia1", "14.78", "1", "0.00"),
    "hanja": ("ghksdudrk", "21.06", "1", "0.00"),
    "Jyutping": ("fun1jing4gaa1", "14.65", "1", "0.00"),
    "Quick": ("toyljo", "15.99", "13", "3.70"),
    "Cangjie": ("tgnoyhvljmso", "1.58", "180", "7.49"),
}


def _table_rows(block: str) -> list[list[str]]:
    """The body rows of the markdown table in a block, as stripped cells."""
    lines = [ln for ln in block.splitlines() if ln.startswith("| ")]
    return [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines[1:]]


def test_the_m19_blocks_follow_the_existing_ones(analysis: ModuleType) -> None:
    names = [name for name, _render in analysis.BLOCKS]
    assert names[-4:] == ["ambiguity-zh", "welcome-home", "kp1-size", "telltales"]
    assert analysis.ZH_KEYBOARDS == tuple((name, key[1]) for name, key in ZH_KEYBOARD_ROWS)
    assert {layout for _name, layout in analysis.ZH_KEYBOARDS} == set(registry.layouts_for("zh"))


def test_welcome_home_on_the_seven_chinese_keyboards(
    analysis: ModuleType, analysed: Any, fresh: dict[str, str]
) -> None:
    """docs/10 §10 M19: the 歡迎家 block shows exactly the spec's values."""
    rows = _table_rows(fresh["welcome-home"])
    assert [(r[0], r[1]) for r in rows] == [
        (name, f"({key[0]}, {key[1]})") for name, key in ZH_KEYBOARD_ROWS]
    for name, layout, ciphertext, bits, parses, boundary in rows:
        assert (ciphertext, bits, parses, boundary) == (
            f"`{WELCOME_HOME[name][0]}`",) + WELCOME_HOME[name][1:], name
    assert "歡迎家" in fresh["welcome-home"].splitlines()[0]
    # the measures are analyze's and the parse count's, recomputed here
    for row in analysed.welcome:
        result = encode("歡迎家", source_language="zh", layout=row.surface.layout)
        assert result.ciphertext == row.ciphertext
        sizes = [len(row.surface.unit_candidates(result.ciphertext[a:b], "keyed").candidates)
                 for a, b in _unit_spans(result.key)]
        assert row.key_bits == math.fsum(math.log2(n) for n in sizes)
        assert row.parses == analysis.unit_parses(row.surface, result.ciphertext, "keyed")
        assert row.boundary_bits == math.log2(row.parses)


def _unit_spans(key: dict[str, Any]) -> list[tuple[int, int]]:
    spans, at = [], 0
    for segment in key["segments"]:
        for word in segment["words"]:
            for unit in word.get("units", []):
                spans.append((at, at + unit["len"]))
                at += unit["len"]
    return spans


def test_key_bits_against_unit_boundary_bits_on_the_zh_corpus(
    analysis: ModuleType, analysed: Any, fresh: dict[str, str]
) -> None:
    """Per layout, over the zh round-trip corpus: Σ log2(n) of the key's
    homophone indices and Σ log2(unit parses) of its ciphertext, both per
    plaintext character (residual text left out)."""
    block = fresh["ambiguity-zh"]
    source = block.splitlines()[0]
    assert "test_walk_roundtrip_zh: corpus() + OOV_CASES" in source
    assert "homophone indices" in source and "unit parses" in source
    rows = {r[0]: r for r in _table_rows(block)}
    assert list(rows) == [name for name, _key in ZH_KEYBOARD_ROWS]
    for name, key in ZH_KEYBOARD_ROWS:
        [run] = [r for r in analysed.runs
                 if r.name == "zh round-trip" and r.route == f"zh on ({key[0]}, {key[1]})"]
        chars = sum(m.chars for m in run.messages)
        choices = [c for m in run.messages for c in m.walk.choices]
        assert all(c.kind == "homophone" for c in choices)
        bits = math.fsum(c.bits for c in choices) / chars
        boundary = math.fsum(m.boundary for m in run.messages) / chars
        assert rows[name][1:5] == [f"({key[0]}, {key[1]})", str(len(choices)),
                                   f"{bits:.2f}", f"{boundary:.2f}"], name
    # what the prose says of the block
    assert rows["Dàqiān"][2:] == rows["ETen"][2:]
    for name in ("Pinyin", "hanja", "Jyutping"):
        assert rows[name][4] == "0.00", name
    assert float(rows["Cangjie"][4]) > float(rows["Cangjie"][3])
    for name in ("Dàqiān", "Pinyin", "hanja", "Jyutping", "Quick"):
        assert float(rows[name][3]) > float(rows[name][4]), name


def test_kp1_length_against_key_json_bytes(
    analysis: ModuleType, analysed: Any, fresh: dict[str, str]
) -> None:
    """Every shipped key (07 §1.1: each kp1.jsonl line -- challenges 01-12
    and the two mixed-message goldens -- then one row summing the 100 frozen
    v1.0 keys, which kp1.jsonl does not store): its kp1 string's length
    against the UTF-8 bytes of its canonical JSON, `keyspec.dumps_key` (what
    `keypath encode` writes and each challenge's key.json holds)."""
    import json as json_

    from keypath import keycodec
    from keypath.keyspec import dumps_key

    lines = [json_.loads(ln) for ln in
             (ROOT / "tests" / "golden" / "kp1.jsonl").read_text(encoding="utf-8").splitlines()]
    sources = [ln["source"] for ln in lines]
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        assert f"puzzles/{folder.name}/key.json" in sources
    rows = _table_rows(fresh["kp1-size"])
    assert [r[0] for r in rows[:-2]] == [
        f"`{ln['source']}`" + (f" {'.'.join(ln['path'])}" if ln["path"] else "") for ln in lines]
    cases = json_.loads((ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json")
                        .read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 100
    # the shipped set test_every_shipped_key_decodes_byte_identically counts: 12 + 2 + 100
    assert len(lines) + len(cases) == 114
    assert rows[-1][0] == "all 114 keys"
    frozen_kp1 = sum(len(keycodec.pack(c["key"])) for c in cases)
    frozen_json = sum(len(dumps_key(c["key"]).encode("utf-8")) for c in cases)
    assert rows[-2] == ["`tests/golden/keys-v1.0/corpus.json` (all 100 keys)",
                        f"{frozen_kp1:,}", f"{frozen_json:,}",
                        analysis.pct(frozen_kp1, frozen_json)]
    assert (frozen_kp1, frozen_json) == (6481, 131767)
    total_kp1, total_json = frozen_kp1, frozen_json
    for row, line in zip(rows, lines):
        obj = json_.loads((ROOT / line["source"]).read_text(encoding="utf-8"))
        for step in line["path"]:
            obj = obj[step]
        text = dumps_key(obj)
        if line["source"].startswith("puzzles/"):
            assert (ROOT / line["source"]).read_text(encoding="utf-8") == text
        assert keycodec.pack(obj) == line["kp1"]
        kp1, size = len(line["kp1"]), len(text.encode("utf-8"))
        assert row[1:] == [f"{kp1:,}", f"{size:,}", analysis.pct(kp1, size)], line["source"]
        total_kp1 += kp1
        total_json += size
    assert rows[-1][1:] == [f"{total_kp1:,}", f"{total_json:,}",
                            analysis.pct(total_kp1, total_json)]
    assert "dumps_key" in fresh["kp1-size"].splitlines()[0]
    assert "100 frozen v1.0 keys" in fresh["kp1-size"].splitlines()[0]


def test_the_telltales_are_what_the_tables_prove(analysed: Any, fresh: dict[str, str]) -> None:
    """docs/10 §10 M19's telltale list, each fact measured over every unit
    of its surface's domain (`Surface.units()`), never a sample."""
    t = analysed.telltales
    a_to_y = frozenset("abcdefghijklmnopqrstuvwxy")
    for layout in ("zh_cangjie", "zh_quick"):
        typed, alone = t.shape[layout]
        assert typed == a_to_y and alone == a_to_y - {"x"}, layout  # only a-y; never x alone
    assert t.bopomofo_absent == {"zh_eten": ("5", "6"), "zh_daqian": ("'", "=")}
    marks = {"[": "゙", "]": "゚"}
    for mark, pairs in t.kana_marks.items():
        assert pairs and all(
            len(unicodedata.normalize("NFC", base + marks[mark])) == 1
            for _key, base in pairs), mark
    assert t.kana_bad == ()
    assert len(t.kana_marks["["]) == 20 and len(t.kana_marks["]"]) == 5
    assert t.backslash == (("ja", "ja_kana"),) and t.backslash_alphabets == (("ja", "ja_kana"),)
    assert t.finals == {"zh_jyutping": tuple("123456"), "zh_pinyin": tuple("12345")}
    assert t.digit_inside == ()
    assert t.greek_q is False
    assert t.dead_followers == {";": tuple("αεηιουω"), ":": ("ι", "υ"), "W": ("ι", "υ")}
    assert t.telex_w == ("a", "o", "u")
    block = fresh["telltales"]
    assert "not corpus observations" in block.splitlines()[0]
    rows = _table_rows(block)
    assert [r[0] for r in rows] == [
        "(zh, zh_cangjie)", "(zh, zh_quick)", "(zh, zh_eten)", "(zh, zh_daqian)",
        "(ja, ja_kana)", "(ja, ja_kana)", "(zh, zh_jyutping)", "(zh, zh_pinyin)",
        "(el, el_greek)", "(vi, vi_telex)"]
    facts = [r[1] for r in rows]
    assert facts[0] == facts[1] == "types only `a`–`y`; `x` is never a unit alone"
    assert facts[2] == "never types `5` `6` (Dàqiān types them)"
    assert facts[3] == "never types `'` `=` (ETen types them)"
    assert facts[4].startswith("`[` follows only the key of a base kana with a voiced form")
    assert facts[5] == "`\\` occurs only here: no other layout types it or has it in its alphabet"
    assert facts[6] == "every unit ends in `1`–`6`, its only digit"
    assert facts[7] == "every unit ends in `1`–`5`, its only digit"
    assert facts[8] == ("never types `q`; `;` `:` `W` type no letter alone and precede only "
                        "vowel keys (`;` α ε η ι ο υ ω; `:` ι υ; `W` ι υ)")
    assert facts[9] == "`w` follows only `a` `o` `u`"
