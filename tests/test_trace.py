"""`keypath trace` and trace/1 (docs/10 §8.6, §1.2; §10 M14 "trace").

- **Goldens** (`tests/golden/trace/<id>.json`, append-only): each file is
  exactly `keypath trace --json` for its key and ciphertext, which the test
  finds through the id (`challenge-NN` → `puzzles/challenge-NN/`,
  `corpus-<case id>` → the frozen v1.0 corpus).  Every file is recomputed.
- **The §8.6 text goldens:** challenge-01's `su3`/`cl3` lines and 7.00 key
  bits; "welcome home" (en→zh on Dàqiān, `cj0u/6ru8`).
- **Key bits** equal docs/09's for challenges 01–06, and on every frozen
  corpus key the trace's choices, residual bytes and spans are
  `scripts/analysis.walk_key`'s.
- **Schema:** the fields and their order, per object kind.
- **The walk is decode's:** the trace fails where decode fails.
- **The keyed-choice rule moved** from scripts/analysis.py to
  keypath/trace.py; the script imports it and keeps no copy.
- **Site parity:** keypath.trace mapped to the site's ids equals every
  site trace fixture (skipped when the site clone is absent).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import math
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator

import pytest

import keypath.trace as trace_module
import site_parity
from ci_gate import skip_or_fail_in_ci
from keypath.cli import main
from keypath.errors import KeypathError
from keypath.keyspec import compute_leakage, dumps_key, loads_key
from keypath.trace import FORMAT, LEGEND, key_bits, render, trace
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden" / "trace"
CORPUS = ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json"
SCRIPT = ROOT / "scripts" / "analysis.py"
DOCS_09 = ROOT / "docs" / "09-analysis.md"

CHALLENGE_IDS = tuple(f"challenge-{n:02d}" for n in range(1, 7))
# docs/10 §10 M14: 10 frozen-corpus keys, ja inline, tier-2, tier-3 and a
# two-hop chain among them (the choice: DECISIONS 2026-09-28).
CORPUS_IDS = (
    "corpus-ja-inline-sentence",
    "corpus-ja-keyed-sentence",
    "corpus-tier2-free-sentence",
    "corpus-zh-punctuation-literals",
    "corpus-pivot-es-en-zh",
    "corpus-pivot-zh-en-ja",
    "corpus-multi-readme-3seg",
    "corpus-multi-en-source",
    "corpus-es-native-punctuation",
    "corpus-zh-all-literal",
)
M14_IDS = CHALLENGE_IDS + CORPUS_IDS


def _corpus() -> dict[str, dict[str, Any]]:
    cases = json.loads(CORPUS.read_text(encoding="utf-8"))["cases"]
    return {case["id"]: case for case in cases}


CASES = _corpus()


def golden_ids() -> list[str]:
    return sorted(p.stem for p in GOLDEN.glob("*.json"))


def source(gid: str) -> tuple[dict[str, Any], str, str]:
    """(key, ciphertext, plaintext) of a golden id."""
    if gid.startswith("challenge-"):
        folder = ROOT / "puzzles" / gid
        key = loads_key((folder / "key.json").read_text(encoding="utf-8"))
        return (key, (folder / "ciphertext.txt").read_text(encoding="utf-8"),
                (folder / "plaintext.txt").read_text(encoding="utf-8"))
    if gid.startswith("corpus-"):
        case = CASES[gid.removeprefix("corpus-")]
        return copy.deepcopy(case["key"]), case["ciphertext"], case["plaintext"]
    raise AssertionError(f"golden id {gid!r} names no key")


def traced(gid: str) -> dict[str, Any]:
    key, ciphertext, _plaintext = source(gid)
    return trace(ciphertext, key)


def cli_trace(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    status = main(["trace", *argv])
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def key_files(gid: str, tmp_path: Path) -> tuple[Path, Path]:
    """The key and ciphertext files the CLI reads for a golden id."""
    if gid.startswith("challenge-"):
        folder = ROOT / "puzzles" / gid
        return folder / "key.json", folder / "ciphertext.txt"
    key, ciphertext, _plaintext = source(gid)
    key_path = tmp_path / "key.json"
    key_path.write_text(dumps_key(key), encoding="utf-8")
    text_path = tmp_path / "ciphertext.txt"
    text_path.write_bytes(ciphertext.encode("utf-8"))
    return key_path, text_path


def all_keys() -> Iterator[tuple[str, dict[str, Any], str, str]]:
    """Every shipped challenge and frozen-corpus key: (id, key, ciphertext, plaintext)."""
    for gid in CHALLENGE_IDS:
        yield (gid, *source(gid))
    for case_id in CASES:
        yield (f"corpus-{case_id}", *source(f"corpus-{case_id}"))


@pytest.fixture(scope="module")
def analysis() -> ModuleType:
    spec = importlib.util.spec_from_file_location("analysis_for_trace", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ================================================================ goldens

def test_the_m14_goldens_are_present_and_every_golden_names_a_key() -> None:
    ids = golden_ids()
    assert set(M14_IDS) <= set(ids)
    for gid in ids:
        source(gid)  # raises for an id that names no key


@pytest.mark.parametrize("gid", golden_ids())
def test_each_golden_is_the_cli_json_output(
    gid: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_path, text_path = key_files(gid, tmp_path)
    status, out, err = cli_trace(
        ["--json", "--key", str(key_path), "--ciphertext-file", str(text_path)], capsys)
    assert (status, err) == (0, "")
    golden = (GOLDEN / f"{gid}.json").read_bytes()
    assert out.encode("utf-8") == golden
    key, ciphertext, plaintext = source(gid)
    obj = trace(ciphertext, key)
    assert json.dumps(obj, ensure_ascii=False, indent=2) + "\n" == out
    assert obj["text"] == plaintext == decode(ciphertext, key)


def test_the_goldens_cover_what_m14_names() -> None:
    """ja inline, tier-2, tier-3, a two-hop chain; also a hint, a keyed ja
    unit left at its kana, an identity unit and a unit-free segment."""
    seen: set[str] = set()
    for gid in M14_IDS:
        obj = json.loads((GOLDEN / f"{gid}.json").read_text(encoding="utf-8"))
        for segment in obj["segments"]:
            if segment["language"] == "ja" and segment["selector"] == "inline":
                seen.add("ja inline")
            if len(segment["hops"]) == 2:
                seen.add("two-hop chain")
            if "hint" in segment:
                seen.add("hint")
            if segment["span"][0] == segment["span"][1]:
                seen.add("no units")
            for word in segment["words"]:
                if "literal" in word:
                    seen.add("tier-3")
                    continue
                if "tier2" in word:
                    seen.add("tier-2")
                for unit in word["units"]:
                    if unit["index"] is None and unit["choice"] is not None:
                        seen.add("kana")
                    if unit["index"] is None and unit["choice"] is None:
                        seen.add("identity")
    assert seen == {"ja inline", "two-hop chain", "hint", "no units", "tier-3", "tier-2",
                    "kana", "identity"}


# ======================================================= the text goldens

def test_challenge_01_text(capsys: pytest.CaptureFixture[str]) -> None:
    folder = ROOT / "puzzles" / "challenge-01"
    status, out, err = cli_trace(
        ["--key", str(folder / "key.json"), "--ciphertext-file", str(folder / "ciphertext.txt")],
        capsys)
    assert (status, err) == (0, "")
    assert out.splitlines() == [
        LEGEND,
        "segment 1 · (zh, zh_daqian) · keyed",
        "  word 1: 你好",
        "    su3 → ㄋㄧˇ / ni3 → #0 of 32 → 你 (5.00 bits)",
        "    cl3 → ㄏㄠˇ / hao3 → #0 of 4 → 好 (2.00 bits)",
        "key bits 7.00 = index 7.00 + residual 0",
    ]
    assert LEGEND == ("(from the ciphertext and the tables: keys, readings, set sizes; "
                      "from the key: unit lengths, #indices, hop records, literals)")


def test_welcome_home_text() -> None:
    result = encode("welcome home", source_language="en", route_language="zh")
    assert result.ciphertext == "cj0u/6ru8"
    lines = render(trace(result.ciphertext, result.key)).splitlines()
    assert lines[1:] == [
        "segment 1 · (zh, zh_daqian) · keyed · hops en>zh",
        "  word 1: welcome",
        "    en>zh: 歡迎 → #1 of 2 → welcome (1.00 bits)",
        "    cj0 → ㄏㄨㄢ / huan1 → #0 of 18 → 歡 (4.17 bits)",
        "    u/6 → ㄧㄥˊ / ying2 → #1 of 46 → 迎 (5.52 bits)",
        "  word 2: home",
        "    en>zh: 家 → #0 of 6 → home (2.58 bits)",
        "    ru8 → ㄐㄧㄚ / jia1 → #0 of 34 → 家 (5.09 bits)",
        "key bits 18.37 = index 18.37 + residual 0",
    ]


def test_the_text_form_of_each_line_kind() -> None:
    """A two-hop chain in decode order, an inline selector, identity and
    kana units, tier-2 and literal lines, and residual bits."""
    text = {gid: render(traced(gid)).splitlines() for gid in CORPUS_IDS}
    readme = text["corpus-multi-readme-3seg"]
    assert readme[1] == "segment 1 · (ja, ja_romaji) · inline · hops es>en en>ja"
    assert readme[2:6] == [
        "  word 1: la",
        "    en>ja: 其の → #1 of 6 → the (2.58 bits)",
        "    es>en: the → #0 of 5 → la (2.32 bits)",
        "    sono3 → その → selector 3 of 6 → 其の (0.00 bits)",
    ]
    assert readme[10:13] == ["segment 2 · (en, en_identity) · keyed · hops es>en",
                             '  literal: " "', "  word 2: y"]
    assert "    and → and → identity → and (0.00 bits)" in readme
    keyed = text["corpus-ja-keyed-sentence"]
    assert "    ha → は → kana of 33 → は (5.09 bits)" in keyed      # log2(33 + 1)
    assert "    jipponn → じっぽん → #0 of 1 → 日本 (1.00 bits)" in keyed  # log2(1 + 1)
    assert "    desu → です → identity → です (0.00 bits)" in keyed
    tier2 = text["corpus-tier2-free-sentence"]
    assert tier2[2:4] == [
        "  word 1: the old man and the sea, again!",
        "    mockmt-1: surname na surname chen han ethnic group and surname na surname hai "
        "again → patch → the old man and the sea, again!",
    ]
    assert tier2[-1] == "key bits 119.03 = index 31.03 + residual 88"
    literals = text["corpus-zh-punctuation-literals"]
    assert literals[5:7] == ['  literal: "，"', "  word 3: 世界"]
    assert text["corpus-zh-all-literal"] == [
        LEGEND, "segment 1 · (zh, zh_daqian) · keyed", '  literal: "ABC"',
        "key bits 24.00 = index 0.00 + residual 24"]


# ============================================================== key bits

def docs_09_challenge_rows() -> dict[str, list[str]]:
    rows = {}
    for line in DOCS_09.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and re.fullmatch(r"challenge-\d\d", cells[0]):
            rows[cells[0]] = cells
    return rows


def test_key_bits_equal_docs_09_for_challenges_01_to_06(analysis: ModuleType) -> None:
    rows = docs_09_challenge_rows()
    assert set(CHALLENGE_IDS) <= set(rows)
    for gid in CHALLENGE_IDS:
        key, ciphertext, _plaintext = source(gid)
        obj = trace(ciphertext, key)
        total, index, residual = key_bits(obj)
        # | challenge | surfaces | chars | keyed choices | index bits | residual bits | key bits | …
        _name, _surfaces, _chars, choices, index_cell, residual_cell, total_cell = rows[gid][:7]
        assert (f"{index:.2f}", str(residual), f"{total:.2f}") == (
            index_cell, residual_cell, total_cell), gid
        assert render(obj).splitlines()[-1] == (
            f"key bits {total_cell} = index {index_cell} + residual {residual_cell}")
        assert len(trace_choices(obj)) == int(choices), gid
        walk = analysis.walk_key(ciphertext, key)
        assert total == walk.key_bits and index == walk.choice_bits, gid
    assert key_bits(traced("challenge-01"))[0] == 7.0


def trace_choices(obj: dict[str, Any]) -> list[tuple[str, int, int]]:
    """(kind, n, index) of every keyed choice, in `walk_key`'s order: per
    word its units, then its hops in decode order."""
    out: list[tuple[str, int, int]] = []
    for segment in obj["segments"]:
        for word in segment["words"]:
            if "literal" in word:
                continue
            for unit in word["units"]:
                if unit["choice"] is not None:
                    index = unit["index"] if unit["index"] is not None else unit["choice"] - 1
                    out.append(("homophone", unit["choice"], index))
            out.extend(("hop", step["count"], step["index"]) for step in reversed(word["chain"]))
    return out


def test_the_trace_is_walk_key_on_every_shipped_key(analysis: ModuleType) -> None:
    """Challenges 01–06 and all 100 frozen v1.0 keys: the same text,
    choices, residual bytes, spans and key size as scripts/analysis.py's
    walk, and the leak is compute_leakage's."""
    count = 0
    for gid, key, ciphertext, plaintext in all_keys():
        obj = trace(ciphertext, key)
        walk = analysis.walk_key(ciphertext, key)
        assert obj["text"] == walk.plaintext == plaintext, gid
        assert trace_choices(obj) == [(c.kind, c.n, c.index) for c in walk.choices], gid
        assert obj["residualBytes"] == walk.residual_bytes, gid
        assert [s["span"] for s in obj["segments"]] == [[s.start, s.end] for s in walk.spans], gid
        assert key_bits(obj) == (walk.key_bits, walk.choice_bits, walk.residual_bits), gid
        leaked, length = obj["leak"]
        assert length == len(plaintext), gid
        assert (leaked / length if length else 0.0) == compute_leakage(key, length), gid
        count += 1
    assert count == 106


# ================================================================ schema

TOP = ["format", "source", "text", "ciphertext", "leak", "residualBytes", "segments"]
SEGMENT = ["language", "layout", "selector", "hops", "words", "span"]
UNIT_WORD = ["source", "chain", "units"]
CHAIN = ["lang", "word", "index", "count"]
UNIT = ["keys", "at", "reading", "count", "head", "index", "selected", "out", "choice"]


def test_the_trace_1_fields_and_their_order() -> None:
    for gid in golden_ids():
        obj = json.loads((GOLDEN / f"{gid}.json").read_text(encoding="utf-8"))
        key, ciphertext, _plaintext = source(gid)
        assert list(obj) == TOP and obj["format"] == FORMAT == "trace/1"
        assert (obj["source"], obj["ciphertext"]) == (key["source_language"], ciphertext)
        assert len(obj["segments"]) == len(key["segments"])
        at = 0
        for segment, key_segment in zip(obj["segments"], key["segments"]):
            hint = ["hint"] if "hint" in key_segment else []
            assert list(segment) == SEGMENT + hint, gid
            assert segment.get("hint") == key_segment.get("hint")
            assert segment["selector"] == key_segment["selector_mode"]
            assert segment["hops"] == [s.removeprefix("translate:") for s in key_segment["route"]
                                       if s.startswith("translate:")]
            assert segment["span"][0] == at
            for word in segment["words"]:
                if "literal" in word:
                    assert list(word) == ["literal"]
                    continue
                if "tier2" in word:
                    assert list(word) == UNIT_WORD + ["tier2"]
                    assert list(word["tier2"]) == ["engine", "back", "patch"]
                    assert word["chain"] == []
                else:
                    assert list(word) == UNIT_WORD
                    assert len(word["chain"]) == len(segment["hops"])
                for step, hop in zip(word["chain"], segment["hops"]):
                    assert list(step) == CHAIN and step["lang"] == hop.split(">")[1]
                for unit in word["units"]:
                    assert list(unit) == UNIT
                    assert unit["at"] == at
                    assert ciphertext[at : at + len(unit["keys"])] == unit["keys"]
                    assert len(unit["head"]) == min(4, unit["count"])
                    at += len(unit["keys"])
            assert segment["span"][1] == at
        assert at == len(ciphertext)


def test_the_json_form_is_indented_by_two_with_one_newline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_path, text_path = key_files("corpus-multi-en-source", tmp_path)
    status, out, _err = cli_trace(["--key", str(key_path), "--json", str(text_path.read_text())],
                                  capsys)
    assert status == 0
    assert out.startswith('{\n  "format": "trace/1",\n  "source": "en",\n')
    assert out.endswith("\n}\n") and not out.endswith("\n\n")
    assert '"word": "中古"' in out and "\\u" not in out  # ensure_ascii=False


# ================================================ the walk is decode's

def _tampered() -> Iterator[tuple[str, dict[str, Any]]]:
    key, ciphertext, _ = source("challenge-02")
    yield ciphertext + "q", key                                    # unconsumed keys
    yield ciphertext[:-1], key                                     # ends mid-unit
    bad = copy.deepcopy(key)
    bad["segments"][1]["words"][0]["units"][0]["homophone_index"] = 10**6
    yield ciphertext, bad                                          # index out of range
    bad = copy.deepcopy(key)
    bad["tables_sha256"] = "0" * 64
    yield ciphertext, bad                                          # unknown edition
    bad = copy.deepcopy(key)
    bad["segments"][1]["route"][0] = "translate:ja>zh"
    yield ciphertext, bad                                          # chain not from the source
    key, ciphertext, _ = source("corpus-tier2-free-sentence")
    bad = copy.deepcopy(key)
    bad["segments"][0]["words"][0]["translation"]["patch"][0][0] = 10**6
    yield ciphertext, bad                                          # a patch span out of range


def test_trace_fails_where_decode_fails() -> None:
    for ciphertext, key in _tampered():
        with pytest.raises(KeypathError) as decoded:
            decode(ciphertext, copy.deepcopy(key))
        with pytest.raises(type(decoded.value), match=re.escape(str(decoded.value))):
            trace(ciphertext, key)


def test_the_cli_reports_a_failed_walk_as_decode_does(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = ROOT / "puzzles" / "challenge-01"
    status, out, err = cli_trace(["--key", str(folder / "key.json"), "su3cl"], capsys)
    assert (status, out) == (1, "")
    assert err == "error: ciphertext ends mid-unit\n"
    capsys.readouterr()
    assert main(["decode", "--key", str(folder / "key.json"), "su3cl"]) == 1
    assert capsys.readouterr().err == err


def test_a_dash_initial_ciphertext_needs_no_escaping(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key, ciphertext, plaintext = source("corpus-zh-er-dash-initial")
    assert ciphertext.startswith("-")
    key_path = tmp_path / "key.json"
    key_path.write_text(dumps_key(key), encoding="utf-8")
    status, out, err = cli_trace(["--key", str(key_path), ciphertext, "--json"], capsys)
    assert (status, err) == (0, "")
    assert json.loads(out)["text"] == plaintext


# ======================================= the keyed-choice rule moved here

def test_the_keyed_choice_rule_lives_in_the_package(analysis: ModuleType) -> None:
    """docs/10 §8.6: READING_OPTION, unit_choice and Choice moved from
    scripts/analysis.py to keypath/trace.py; the script imports them."""
    assert analysis.Choice is trace_module.Choice
    assert analysis.unit_choice is trace_module.unit_choice
    assert analysis.READING_OPTION is trace_module.READING_OPTION
    # docs/10 §8.6: M16 adds (ja, ja_kana), ja_romaji with another edge
    assert trace_module.READING_OPTION == frozenset({("ja", "ja_romaji"), ("ja", "ja_kana")})
    script = SCRIPT.read_text(encoding="utf-8")
    assert not re.search(r"^class Choice\b|^def unit_choice\b|^READING_OPTION\b", script,
                         re.MULTILINE)
    assert "from keypath.trace import READING_OPTION, Choice, unit_choice" in script
    assert math.isclose(trace_module.Choice("hop", "x", 8, 3).bits, 3.0)


# =========================================================== site parity

def test_the_site_mapping_of_a_trace() -> None:
    """trace/1 minus format, residualBytes, span, hint, tier2 and each
    unit's choice, plus the site id first in each segment (§8.6)."""
    obj = traced("corpus-multi-en-source")
    site = site_parity.site_trace(obj)
    assert list(site) == ["source", "text", "ciphertext", "leak", "segments"]
    assert [s["surface"] for s in site["segments"]] == [
        "en_identity", "zh_daqian", "ja_romaji", "es_accent"]
    for segment in site["segments"]:
        assert list(segment) == ["surface", "language", "layout", "selector", "hops", "words"]
        for word in segment["words"]:
            assert "tier2" not in word
            for unit in word.get("units", []):
                assert list(unit) == UNIT[:-1]
    hanja = site_parity.site_trace(traced("challenge-05"))
    assert [s["surface"] for s in hanja["segments"]][:2] == ["zh_pinyin", "zh_hanja"]
    assert obj["segments"][2]["hint"] == "nihongo" and "tier2" in obj["segments"][1]["words"][0]


def test_every_registered_surface_has_a_site_id() -> None:
    """The mapping covers every registered surface (M15 review: the vi
    surfaces were missing, so the fixture parity test failed with a bare
    KeyError once the site shipped Tiếng Việt).  Runs without the site
    clone; the site's id is the layout name except hanja on Dubeolsik."""
    from keypath import registry
    assert sorted(site_parity.SITE_IDS) == sorted(registry.SURFACES)
    for (language, layout), sid in site_parity.SITE_IDS.items():
        assert sid == ("zh_hanja" if (language, layout) == ("zh", "ko_dubeolsik") else layout)
        assert site_parity.site_id(language, layout) == sid
    with pytest.raises(AssertionError, match=r"SITE_IDS has no site id for \('xx', 'xx_none'\)"):
        site_parity.site_id("xx", "xx_none")


@pytest.mark.skipif(not site_parity.TRACE_FIXTURES.is_file(),
                    reason=f"the site clone is absent ({site_parity.TRACE_FIXTURES})")
def test_keypath_trace_equals_every_site_trace_fixture() -> None:
    fixtures = site_parity.trace_fixtures()
    assert len(fixtures) >= 419
    unequal = []
    for fixture in fixtures:
        got = site_parity.site_trace(trace(fixture["ciphertext"], json.loads(fixture["keyText"])))
        if json.dumps(got, ensure_ascii=False) != json.dumps(fixture["trace"], ensure_ascii=False):
            unequal.append(fixture["id"])
    assert unequal == []


def test_the_site_clone_is_present_under_ci() -> None:
    """CI checks the public site out next to this repository
    (.github/workflows/ci.yml), so the site-parity tests — the trace
    fixtures above, the challenge and pack II rows (site_parity.site_present)
    — run there; a missing clone fails under CI instead of skipping them."""
    if not (site_parity.site_present() and site_parity.TRACE_FIXTURES.is_file()):
        skip_or_fail_in_ci(f"the site clone is absent ({site_parity.SITE})")
