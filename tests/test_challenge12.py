"""Golden triple for puzzles/challenge-12 ("The Key You Carried", the meta
of pack II: a line typed on zh_quick whose key is the one number word of
each answer of 07–11): locked, and every fact its solve path states is
recomputed from the tables and checked against the rows the public site
ships (docs/10 §10 M18). tests/test_meta.py holds the meta's rule, its
pinned predicate and the four-of-five test.

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import json
import string
from functools import cache
from pathlib import Path
from typing import Any

import pytest

import challenge_checks as cc
import site_parity as sp
import test_meta as meta
from keypath import registry
from keypath.analyze import analyze
from keypath.editions import known_editions
from keypath.keycodec import pack
from keypath.surfaces.zh import greedy_segment
from keypath.tables import zh_cangjie
from keypath.trace import key_bits, trace
from keypath.walk import decode, encode

PUZZLE = cc.puzzle_dir("challenge-12")
CIPHERTEXT = "odvlybjkor"
PLAINTEXT = "他鄉遇故知"
HINT = ("This one came without a key. You have been carrying it: one number from each of #7 "
        "to #11, in order.")
SEGMENTS: list[dict[str, Any]] = [
    {"length": 5, "route": "zh", "layout": "zh_quick", "selector_mode": "keyed",
     "zh_words": ["他鄉遇故知"], "hint": HINT},
]
# The design's kp1 string (docs/design/m18-pack.md, 12's facts).
KP1 = ("kp1.AQEFsjc5NcUAAQkAAmRUaGlzIG9uZSBjYW1lIHdpdGhvdXQgYSBrZXkuIFlvdSBoYXZlIGJlZW4gY2FycnlpbmcgaXQ6"
       "IG9uZSBudW1iZXIgZnJvbSBlYWNoIG9mICM3IHRvICMxMSwgaW4gb3JkZXIuAQAFBQAFAQUJBQIFBcNL5Q")
SHA256 = {
    "ciphertext.txt": "d4014316b5502c44947c300c29021964a17c28d0bedcb8e2425510f1947fcdc1",
    "plaintext.txt": "efe663666de5dfa2c5a05cf9391b19718ad52641a2a3796f179f700a87e9caca",
    "key.json": "57300a5d9ee51621ae3c08a3471795ba95cea52e8f4138290599021bac0308b4",
}
HINTS = [
    "Each answer from #7 to #11 contains exactly one number word, in Chinese, Vietnamese or "
    "English.",
    "A key records, for each character, which candidate to take, counting from zero as the "
    "workbench numbers its lists. #7 told you where to start.",
    "Of #10's two keyboards, it is the one that types at most two keys per character. The line "
    "is one of the four joys of an old Chinese saying.",
]
CODES = ["od", "vl", "yb", "jk", "or"]
RANKS = [0, 1, 9, 2, 5]
SIZES = [39, 33, 73, 24, 74]
# English words the published prose may use although 08 or 11 holds them.
FUNCTION_WORDS = frozenset({"in", "the", "no", "and", "with", "at", "me"})


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat(text: str | None = None) -> str:
    """The solve path (or `text`) with line breaks folded."""
    return " ".join((doc() if text is None else text).split())


def cangjie(chunk: str) -> tuple[str, ...] | None:
    return cc.unit_list("zh", "zh_cangjie", chunk)


def quick(chunk: str) -> tuple[str, ...] | None:
    return cc.unit_list("zh", "zh_quick", chunk)


@cache
def cuts(layout: str, keys: str) -> tuple[tuple[str, ...], ...]:
    """Every cut of `keys` into well-formed units of the layout."""
    if not keys:
        return ((),)
    found: list[tuple[str, ...]] = []
    for end in range(1, len(keys) + 1):
        if cc.unit_list("zh", layout, keys[:end]) is not None:
            found.extend((keys[:end], *rest) for rest in cuts(layout, keys[end:]))
    return tuple(found)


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
    result = encode(PLAINTEXT, source_language="zh", segments=SEGMENTS)
    assert result.ciphertext == CIPHERTEXT
    assert cc.without_edition(result.key) == cc.without_edition(shipped)
    assert shipped["keypath"] == "1.1"
    assert shipped["tables_sha256"] in known_editions()


def test_the_recorded_minting_command_is_the_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = cc.recorded_encode(cc.section(doc(), "How it was minted"))
    assert cc.option(argv, "--source-lang") == "zh"
    assert json.loads(cc.option(argv, "--segments")) == SEGMENTS
    assert argv[-1] == PLAINTEXT
    out = cc.run_shown(argv, PUZZLE, tmp_path / "mint", capsys, monkeypatch)
    assert out == f"{CIPHERTEXT}\nleakage: 0.000\n"
    minted = json.loads((tmp_path / "mint" / cc.option(argv, "--out")).read_text(encoding="utf-8"))
    assert cc.without_edition(minted) == cc.without_edition(cc.load_key(PUZZLE))


def test_the_kp1_line() -> None:
    assert pack(cc.load_key(PUZZLE)) == cc.kp1_line(PUZZLE) == KP1


def test_the_zh_words_are_the_greedy_split() -> None:
    assert greedy_segment(PLAINTEXT) == SEGMENTS[0]["zh_words"] == [PLAINTEXT]
    assert "The `zh_words` equal the greedy split, one word, and are pinned" in flat()


def test_the_three_hints() -> None:
    assert cc.load_hints(PUZZLE) == HINTS


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_commands(doc())
    assert [argv[0] for argv, _ in shown] == [
        "lookup", "lookup", "encode", "type", "trace", "encode"]
    assert cc.run_every_shown(doc(), PUZZLE, tmp_path, capsys, monkeypatch) == len(shown)


# ================================================================ leakage

def test_leakage_is_zero_and_stated() -> None:
    key = cc.load_key(PUZZLE)
    report = analyze(key, CIPHERTEXT)
    assert (report["leaked_chars"], report["plaintext_chars"], report["leakage"]) == (0, 5, 0.0)
    assert not [w for s in key["segments"] for w in s["words"] if "literal" in w]
    assert "0/5 = 0.000." in cc.section(doc(), "Leakage")
    assert not set(CIPHERTEXT) & cc.HEREDOC_CHARACTERS
    assert "none of the shell-set characters" in flat(cc.section(doc(), "Leakage"))


def test_the_ranks_the_key_adds_are_the_feeder_numbers() -> None:
    key = cc.load_key(PUZZLE)
    units = [(unit["len"], unit["homophone_index"])
             for _s, _w, unit, _chunk in cc.keyed_units(CIPHERTEXT, key)]
    assert units == [(2, rank) for rank in RANKS]
    assert [chunk for *_rest, chunk in cc.keyed_units(CIPHERTEXT, key)] == CODES
    assert [len(segment["words"]) for segment in key["segments"]] == [1]
    _words, material = meta.extract()
    assert [int(value) for value in material] == RANKS
    assert ("one rank per unit: 0, 1, 9, 2 and 5, the numbers of #7 to #11."
            in flat(cc.section(doc(), "Leakage")))


def test_analyze_reports_the_set_sizes() -> None:
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    assert [s["unit_candidate_counts"] for s in report["segments"]] == [SIZES]
    assert [s["forced_units"] for s in report["segments"]] == [0]


def test_the_key_walks_back_as_the_design_says() -> None:
    """The design's trace facts: #0 他, #1 鄉, #9 遇, #2 故, #5 知; key
    bits 27.31, all of them index bits."""
    obj = trace(CIPHERTEXT, cc.load_key(PUZZLE))
    indices = [[unit["index"] for word in seg["words"] for unit in word["units"]]
               for seg in obj["segments"]]
    assert indices == [RANKS]
    total, index, residual = key_bits(obj)
    assert (round(total, 2), round(index, 2), residual) == (27.31, 27.31, 0)
    assert "`trace` shows that the key records exactly the five numbers" in flat()


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith(f"# Challenge #12: The Key You Carried\n\n> {HINT}\n")
    assert cc.readme_ciphertext(readme) == CIPHERTEXT
    assert "\nThe meta. Five characters, two keys each, on a keyboard of #10.\n" in readme
    assert "\nOne keyboard.\n" in readme
    assert len({s["layout"] for s in cc.load_key(PUZZLE)["segments"]}) == 1
    assert "\nDifficulty: meta.\n" in readme
    assert cc.readme_problems(PUZZLE) == []
    words = readme.replace(CIPHERTEXT, "")
    for spoiler in ("Cangjie", "Quick", "他", "鄉", "知", "zero"):
        assert spoiler not in words, spoiler


# ============================================ step 1: the numbers you carried

def test_step_one_names_one_number_word_of_each_feeder() -> None:
    words, _material = meta.extract()
    assert words == [("零", 0), ("một", 1), ("九", 9), ("二", 2), ("five", 5)]
    assert ("Take one from each answer, in order: 零 (0) from #7, một (1) from #8, 九 (9) from "
            "#9, 二 (2) from #10 and five (5) from #11. The numbers are 0, 1, 9, 2 and 5.") in flat()


def test_the_published_steps_give_away_one_word_of_each_feeder() -> None:
    """The site shows the published steps once 12 is solved: of 07–11 they
    quote the one number word each and nothing else of the answers: no
    two characters in a row of a Chinese answer, and of 08 and 11 no word
    but the number and the English function words any prose uses."""
    published = cc.published_solve_path(doc())
    for feeder in meta.FEEDERS:
        plaintext = meta.feeder_plaintext(feeder)
        [(number, _value)] = meta.number_words(plaintext)
        if " " not in plaintext:  # Chinese: characters in a row
            pairs = [plaintext[i:i + 2] for i in range(len(plaintext) - 1)]
            assert [p for p in pairs if p in published] == [], feeder
            assert number in published
            continue
        tokens = set(cc.check_spoilers().normalize(published).split())
        stripped = {t.strip("().,:;\"'`*[]") for t in tokens}
        shown = {w for w in plaintext.split() if w in stripped}
        assert number in shown
        assert shown - {number} <= FUNCTION_WORDS, (feeder, shown)


# ============================================ step 2: what a key records

def test_a_key_records_a_zero_based_rank_per_character() -> None:
    key = cc.load_key(PUZZLE)
    for _s, _w, unit, chunk in cc.keyed_units(CIPHERTEXT, key):
        candidates = quick(chunk)
        assert candidates is not None
        assert candidates[unit["homophone_index"]] == PLAINTEXT[CODES.index(chunk)]
    assert "#7's answer says where to start: from zero." in flat()
    assert "零" in meta.feeder_plaintext(7)


# ============================================ step 3: five units, which keyboard

def test_the_stream_is_ten_shape_keys() -> None:
    assert len(CIPHERTEXT) == 10 == 5 * 2
    assert set(CIPHERTEXT) <= set(string.ascii_lowercase) - {"z"}
    assert [CIPHERTEXT[i:i + 2] for i in range(0, 10, 2)] == CODES
    no_z = [layout for layout in registry.registered_layouts()
            if not any("z" in s.alphabet for s in registry.surfaces_with_layout(layout))]
    assert no_z == ["zh_cangjie", "zh_quick"]
    assert {s["layout"] for s in cc.load_key(PUZZLE)["segments"]} == {"zh_quick"}


def test_cangjie_fails() -> None:
    assert [cangjie(code) for code in CODES] == [("休",), ("凵", "妕"), ("迌",), ("丈",), None]
    assert cc.cuts_by_units("zh", "zh_cangjie", CIPHERTEXT) == {6: 2, 7: 6, 8: 7, 9: 4, 10: 1}
    assert all(len(cut) != 5 for cut in cuts("zh_cangjie", CIPHERTEXT))
    assert len(cangjie("yb") or ()) <= RANKS[2] and len(cangjie("jk") or ()) <= RANKS[3]
    assert ("`or` is not a code, so Cangjie has no cut of the ten keys into five characters, "
            "and `yb` (迌) and `jk` (丈) hold one candidate each, too few for ranks 9 and 2") in flat()


def test_quick_types_at_most_two_keys_per_character() -> None:
    codes = zh_cangjie().candidates_by_code
    quick_codes = {code for code in codes if quick(code) is not None}
    assert max(map(len, quick_codes)) == 2
    assert max(map(len, codes)) == 5
    assert "Quick is the one that types at most two keys per character" in flat()


def test_the_quick_cuts() -> None:
    by_units = cc.cuts_by_units("zh", "zh_quick", CIPHERTEXT)
    assert sum(by_units.values()) == 89
    assert (min(by_units), by_units[5]) == (5, 1)
    assert [cut for cut in cuts("zh_quick", CIPHERTEXT) if len(cut) == 5] == [tuple(CODES)]
    assert cc.greedy_cut("zh", "zh_quick", CIPHERTEXT) == CODES
    assert ("On Quick the ten keys have 89 cuts into codes, and only `od vl yb jk or` has "
            "five.") in flat()


# ============================================ step 4: the five ranks on Quick

def test_the_five_ranks_on_quick() -> None:
    lists = [quick(code) or () for code in CODES]
    assert [len(lst) for lst in lists] == SIZES
    assert "".join(lst[rank] for lst, rank in zip(lists, RANKS)) == PLAINTEXT
    assert [lst.index(char) for lst, char in zip(lists, PLAINTEXT)] == RANKS
    assert lists[0][:10] == tuple("他保氣集條休餘仔傑余")
    assert lists[1][:3] == tuple("斷鄉娜")
    assert (lists[2][0], lists[2][9]) == ("市", "遇")
    assert lists[3][:3] == tuple("教較故")
    assert lists[4][:6] == tuple("個合信何館知")
    assert max(RANKS) == 9  # the last of the workbench's default ten
    assert ("take rank 0 of `od`, 1 of `vl`, 9 of `yb`, 2 of `jk` and 5 of `or`") in flat()
    assert "遇 at rank 9, is the last of the ten the workbench lists by default" in flat()


def test_the_gloss_is_cedicts_row() -> None:
    assert cc.cedict_glosses(PLAINTEXT) == ["meeting an old friend in a foreign place (idiom)"]
    assert ('which CC-CEDICT glosses as "meeting an old friend in a foreign place (idiom)"'
            in flat())
    assert PLAINTEXT in cc.phrase_words()


# ============================================ step 5: any four of five

def test_the_solve_path_quotes_the_meta_test() -> None:
    assert meta.report() in cc.fenced_blocks(cc.published_solve_path(doc()))
    assert "`tests/test_meta.py`" in doc()
    assert "Its full output is in step 5." in flat()


def test_the_setter_note_counts_the_combinations() -> None:
    fairness = flat(cc.section(doc(), "Fairness checklist (docs/03 §5), answered"))
    assert "accepts only it over all 166,856,976 combinations of the five lists" in fairness
    assert meta.no_feeder_words() == [PLAINTEXT]
    assert "any two feeders blank still leave one completion" in fairness


# ============================================ step 6 and the site

def test_the_line_types_on_the_playground() -> None:
    result = encode(PLAINTEXT, source_language="zh", layout="zh_quick")
    assert result.ciphertext == CIPHERTEXT
    words = result.key["segments"][0]["words"]
    assert [unit["homophone_index"] for word in words for unit in word["units"]] == RANKS


def test_no_stretch_reads_two_ways() -> None:
    assert cangjie("or") is None
    assert "No stretch reads two ways here" in flat()


def test_every_list_comes_from_rows_the_site_ships() -> None:
    """docs/10 §10 M18: every lookup, type and playground encode of the
    solve path is one the public site answers the same way."""
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    assert cc.site_rows_problems(doc(), PUZZLE) == []
    assert {"zh_cangjie", "zh_quick"} <= set(sp.site_workbench_layouts())
    assert "zh_quick" in set(sp.site_playground_chips("zh"))
    for code in CODES:
        assert sp.site_candidates("zh", "zh_quick", code) == quick(code), code
        assert sp.site_candidates("zh", "zh_cangjie", code) == cangjie(code), code
