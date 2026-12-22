"""Golden triple for puzzles/challenge-03 ("The Key Right of the Space
Bar", ko on ko_dubeolsik): locked, and every fact its solve path states is
recomputed from the tables.

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import challenge_checks as cc
from keypath import registry
from keypath.analyze import analyze
from keypath.editions import known_editions
from keypath.layouts.ko_dubeolsik import VOWELS, unit_for_keys
from keypath.lookup import lookup
from keypath.tables import ko_dubeolsik
from keypath.walk import decode, encode
from v2_snapshot import V2_LAYOUTS

PUZZLE = cc.puzzle_dir("challenge-03")
CIPHERTEXT = "dkssudgktpdygksdudwjsghksgksmsrjfEhRkaQkrgoTdjdyzz"
PLAINTEXT = "안녕하세요 한영 전환하는 걸 또 깜빡했어요 ㅋㅋ"
HINT = "Nobody pressed the key to the right of the space bar."
SEGMENTS = [
    {"length": 26, "route": "ko", "layout": "ko_dubeolsik", "selector_mode": "keyed",
     "hint": HINT},
]
SHA256 = {
    "ciphertext.txt": "784453828f1cd877153708487e1d8f455cc8b53968abf9949fea1e3faffeb2d2",
    "plaintext.txt": "7df7d6fcce8d0eff0067c9fa8f28f7687721f45bada85c31473002f6d6afb267",
    "key.json": "6910f005a67ee2a970cd7849469c5126600b86791e45ee407b4052bdfdb812c2",
}


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat() -> str:
    """The solve path with line breaks folded, for checking its sentences."""
    return " ".join(doc().split())


# ================================================================ the triple

def test_triple_is_locked() -> None:
    assert read("ciphertext.txt") == CIPHERTEXT
    assert read("plaintext.txt") == PLAINTEXT
    assert decode(CIPHERTEXT, cc.load_key(PUZZLE)) == PLAINTEXT
    assert {name: cc.file_sha256(PUZZLE, name) for name in SHA256} == SHA256


def test_encoder_still_produces_the_shipped_triple() -> None:
    """docs/07 §1.9: re-encode from the recorded spec; compare minus
    `keypath`/`tables_sha256`; the shipped edition is accepted."""
    shipped = cc.load_key(PUZZLE)
    result = encode(PLAINTEXT, source_language="ko", segments=SEGMENTS)
    assert result.ciphertext == CIPHERTEXT
    assert cc.without_edition(result.key) == cc.without_edition(shipped)
    assert shipped["keypath"] == "1.1"
    assert shipped["tables_sha256"] in known_editions()
    assert decode(CIPHERTEXT, shipped) == PLAINTEXT


def test_the_recorded_minting_command_is_the_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """solve-path.md records the exact CLI command that minted the key; it
    is SEGMENTS, and running it mints the shipped key (minus edition)."""
    argv = cc.recorded_encode(doc())
    assert cc.option(argv, "--source-lang") == "ko"
    assert json.loads(cc.option(argv, "--segments")) == SEGMENTS
    assert argv[-1] == PLAINTEXT
    out = cc.run_shown(argv, PUZZLE, tmp_path / "mint", capsys, monkeypatch)
    assert out == f"{CIPHERTEXT}\nleakage: 0.000\n"
    minted = json.loads((tmp_path / "mint" / cc.option(argv, "--out")).read_text(encoding="utf-8"))
    assert cc.without_edition(minted) == cc.without_edition(cc.load_key(PUZZLE))


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_commands(doc())
    assert [argv[0] for argv, _ in shown] == ["layouts", "lookup", "analyze", "encode"]
    for i, (argv, output) in enumerate(shown):
        assert cc.run_shown(argv, PUZZLE, tmp_path / f"cmd{i}", capsys, monkeypatch) == output, argv


# ================================================================ leakage

def test_leakage_is_zero_and_stated() -> None:
    """06 §6 / 07 §10: leakage < 0.05; the solve path states the value."""
    result = encode(PLAINTEXT, source_language="ko", segments=SEGMENTS)
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    assert result.leakage == report["leakage"] == 0.0 < 0.05
    leaked, chars = report["leaked_chars"], report["plaintext_chars"]
    assert (leaked, chars) == (0, 26)
    assert f"{leaked}/{chars} = {report['leakage']:.3f}" in cc.section(doc(), "Leakage")


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith("# Challenge #3: The Key Right of the Space Bar\n")
    assert cc.readme_ciphertext(readme) == read("ciphertext.txt")
    assert f"\n> {HINT}\n" in readme
    assert [s["hint"] for s in cc.load_key(PUZZLE)["segments"] if "hint" in s] == [HINT]
    assert cc.PACK_LINE in " ".join(readme.split())
    assert "\nDifficulty: easy." in readme
    assert "`solve-path.md`" in readme and PLAINTEXT not in readme
    listing = cc.section((cc.ROOT / "README.md").read_text(encoding="utf-8"), "Try the sample challenges")
    assert "- [`puzzles/challenge-03/`](puzzles/challenge-03/) — *The Key Right of" in listing


# ============================================ step 1: recognition

def test_the_capitals_are_shift_and_only_dubeolsik_has_capitals() -> None:
    """Step 1: letters only, four capitals; of the seven layouts only
    ko_dubeolsik's alphabet has a capital; the capitals are Shift keys.
    The solve path describes the seven layouts of v2.0 (docs/10 §1.9)."""
    assert len(CIPHERTEXT) == 50 and CIPHERTEXT.isascii() and CIPHERTEXT.isalpha()
    capitals = [c for c in CIPHERTEXT if c.isupper()]
    assert capitals == ["E", "R", "Q", "T"]
    layouts = V2_LAYOUTS
    assert len(layouts) == 7
    with_capitals = [
        layout for layout in layouts
        if any(c.isupper() for s in registry.surfaces_with_layout(layout) for c in s.alphabet)
    ]
    assert with_capitals == ["ko_dubeolsik"]
    jamo_by_keys = {k: j for j, k in ko_dubeolsik().keys_by_jamo.items()}
    shifted = "".join(jamo_by_keys[k] for k in "QWERTOP")
    assert shifted == "ㅃㅉㄸㄲㅆㅒㅖ"
    assert "".join(jamo_by_keys[c] for c in capitals) == "ㄸㄲㅃㅆ"
    text = flat()
    assert "50 keys" in text and "`E`, `R`, `Q` and `T`" in text
    assert "seven layouts" in text and "Shift gives ㅃ ㅉ ㄸ ㄲ ㅆ ㅒ ㅖ" in text
    assert "the four capitals are ㄸ ㄲ ㅃ ㅆ" in text


def test_the_opener_and_the_key_nobody_pressed() -> None:
    words = ["".join(unit_for_keys(c) for c in chunks) for chunks in _word_chunks()]
    assert words == PLAINTEXT.split(" ")
    assert CIPHERTEXT.startswith("dkssudgktpdy") and words[0] == "안녕하세요"
    assert "gksdud" in CIPHERTEXT and words[1] == "한영"
    text = flat()
    assert "`dkssudgktpdy`" in text and "`gksdud` spell 한영" in text


# ============================================ step 2: layout inversion

def test_the_keyboard_halves_and_the_compound_vowel() -> None:
    """Step 2: consonants on the left half, vowels on the right half,
    `hk` = ㅘ — from ko_dubeolsik.tsv."""
    table = ko_dubeolsik().keys_by_jamo
    single = {j: k for j, k in table.items() if len(k) == 1 and k.islower()}
    consonants = {k for j, k in single.items() if j not in VOWELS}
    vowels = {k for j, k in single.items() if j in VOWELS}
    assert consonants == set("qwertasdfgzxcv")
    assert vowels == set("yuiophjklbnm")
    assert table["ㅘ"] == "hk"
    text = flat()
    assert "consonants on the left half (the q–t, a–g and z–v keys)" in text
    assert "vowels on the right half (y–p, h–l, b–m)" in text
    assert "`hk` is the compound vowel ㅘ" in text


def test_the_syllable_split_the_solve_path_prints() -> None:
    split = " · ".join(" ".join(chunks) for chunks in _word_chunks())
    assert split == "dks sud gk tp dy · gks dud · wjs ghks gk sms · rjf · Eh · Rka Qkr goT dj dy · z z"
    assert f"\n    {split}\n" in doc()


# ============================================ step 3: the trap

def test_a_two_set_ime_falls_into_the_trap() -> None:
    """Step 3: a greedy 2-set automaton (built from the public table) reads
    the stream exactly like the plaintext except 요ㅋㅋ -> 욬ㅋ; `dyz` is a
    well-formed unit (욬) — the key's unit lengths [2, 1, 1] decide."""
    typed = cc.two_set_ime(CIPHERTEXT)
    assert typed == "안녕하세요한영전환하는걸또깜빡했어욬ㅋ"
    assert typed[:-2] == PLAINTEXT.replace(" ", "")[:-3]
    entry = lookup(["dyz"], "ko_dubeolsik", language="ko")["chunks"][0]["surfaces"][0]
    assert entry["well_formed"] and entry["reading"] == "욬"
    assert f"\n    {typed}\n" in doc()
    assert "욬ㅋ" in flat() and "`zz` is ㅋㅋ" in flat()


# ============================================ step 4: candidates

def test_every_unit_is_forced_and_analyze_agrees_with_lookup() -> None:
    """Step 4: (ko, ko_dubeolsik) is bijective — analyze reports size 1 for
    all 20 units, and lookup (as a hunter runs it) agrees on each."""
    key = cc.load_key(PUZZLE)
    counts = [c for s in analyze(key, CIPHERTEXT)["segments"] for c in s["unit_candidate_counts"]]
    assert counts == [1] * 20
    for segment, _word, unit, chunk in cc.keyed_units(CIPHERTEXT, key):
        assert "homophone_index" not in unit
        entry = lookup([chunk], segment["layout"], language=segment["language"])
        first = entry["chunks"][0]["surfaces"][0]
        assert first["well_formed"] and first["identity"] and first["public_size"] == 1
    assert "20 units" in flat()


# ============================================ fairness

def test_fairness_cites_exactly_the_tables_the_key_reads() -> None:
    """Item 3 names every table a solver needs, all pinned in VERSIONS.md;
    no lexicon is involved."""
    key = cc.load_key(PUZZLE)
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    item3 = re.search(r"^3\. (.*?)(?=^4\. )", fairness, re.MULTILINE | re.DOTALL)
    assert item3
    assert cc.cited_tables(item3.group(1)) == cc.declared_tables(key) == {"ko_dubeolsik.tsv"}
    versions = (cc.ROOT / "tables" / "VERSIONS.md").read_text(encoding="utf-8")
    assert "- ko_dubeolsik.tsv: " in versions
    assert all(not step.startswith("translate:") for s in key["segments"] for step in s["route"])


# ================================================================ helpers

def _word_chunks() -> list[list[str]]:
    """The shipped key's words, each as its units' key chunks."""
    words: list[list[str]] = []
    pos = 0
    for segment in cc.load_key(PUZZLE)["segments"]:
        for word in segment["words"]:
            if "units" in word:
                words.append([CIPHERTEXT[pos : (pos := pos + u["len"])] for u in word["units"]])
    assert pos == len(CIPHERTEXT)
    return words


# ================================================ review + playtest (M11)

def test_leakage_names_the_word_grouping_too() -> None:
    """The key adds the unit lengths *and* their grouping into words, which
    is where decode puts the spaces back (M11 review)."""
    key = cc.load_key(PUZZLE)
    groups = [len(w["units"]) for s in key["segments"] for w in s["words"] if "units" in w]
    assert groups == [5, 2, 4, 1, 1, 5, 2] and PLAINTEXT.count(" ") == len(groups) - 1
    leakage = " ".join(cc.section(doc(), "Leakage").split())
    assert "The only information the key adds is the unit lengths: they" not in leakage
    assert ("the unit lengths and their grouping into words, which is where decode puts the "
            "six spaces back") in leakage
    assert "걸, short for 것을, is written apart" in leakage
    assert "answers are compared with spaces ignored" in leakage


def test_the_playtest_is_recorded() -> None:
    playtest = " ".join(cc.section(doc(), "Playtest").split())
    assert playtest.startswith("Blind-solved on 2026-09-24 by an independent solver")
    assert "깜빡했어요ㅋㅋ" in playtest and "The hint and the key are unchanged." in playtest
