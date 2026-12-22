"""Golden triple for puzzles/challenge-10 ("Metal and Orchids", a couplet
typed on zh_cangjie, then on its shorthand zh_quick): locked, and every
fact its solve path states is recomputed from the tables and checked
against the rows the public site ships (docs/10 §10 M18).

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import json
import re
import string
from functools import cache
from pathlib import Path
from typing import Any

import pytest

import challenge_checks as cc
import site_parity as sp
from keypath import registry
from keypath.analyze import analyze
from keypath.editions import known_editions
from keypath.keycodec import pack
from keypath.surfaces.zh import greedy_segment
from keypath.tables import vi_telex, vi_vni, zh_cangjie
from keypath.trace import key_bits, trace
from keypath.walk import decode, encode

PUZZLE = cc.puzzle_dir("challenge-10")
CIPHERTEXT = "mmobmrptmmchdlnvihmlcbrpioyrtchkvrtw"
PLAINTEXT = "二人同心其利斷金同心之言其臭如蘭"
LINE1, LINE2 = PLAINTEXT[:8], PLAINTEXT[8:]
HINT = "易經. The second line was typed in a hurry."
SEGMENTS: list[dict[str, Any]] = [
    {"length": 8, "route": "zh", "layout": "zh_cangjie", "selector_mode": "keyed",
     "zh_words": ["二人同心", "其", "利", "斷", "金"], "hint": HINT},
    {"length": 8, "route": "zh", "layout": "zh_quick", "selector_mode": "keyed",
     "zh_words": ["同心", "之", "言", "其", "臭", "如", "蘭"]},
]
# The design's kp1 string (docs/design/m18-pack.md, 10's facts).
KP1 = ("kp1.AQEFsjc5NcUAAggAAi3mmJPntpMuIFRoZSBzZWNvbmQgbGluZSB3YXMgdHlwZWQgaW4gYSBodXJyeS4FAAQFAAMA"
       "BwADAAABCQAAAQkAAAELAAABAwAJAAAHAAIFAAMAAAEFAAABBQQAAQUAAAEFBwABBQAAAQUATOy-")
SHA256 = {
    "ciphertext.txt": "3e577651c33e5f15a067e9b5270b2b4c410da21f66596bf4d4c2bec034ab9c50",
    "plaintext.txt": "d80119bc99f8bf023771bcc18d9861eb424f8f31475f3c9ec65be18ab51fb7ab",
    "key.json": "66dee4c4d6742b61bcb6aa2ac6947c0c95198e0d521d5e2b278460d37eb2a63e",
}
HINTS = [
    "Line one reads on the keyboard of #7 as eight characters, though not by taking the longest "
    "code each time. It is a saying from the 易經 about what two people of one mind can do.",
    "Line two repeats characters of line one with fewer keys. Quick (速成) keeps only the first "
    "and last Cangjie letter of each character; the workbench reads it as zh_quick.",
    "The couplet gave Chinese its word for sworn friendship, 金蘭. Two picks on Quick are deep, "
    "ranks 4 and 7 as the workbench numbers them, but both are inside the ten it lists by default.",
]
KEYS1, KEYS2 = CIPHERTEXT[:21], CIPHERTEXT[21:]
CODES1 = ["mm", "o", "bmr", "p", "tmmc", "hdln", "vihml", "c"]
CODES2 = ["br", "p", "io", "yr", "tc", "hk", "vr", "tw"]
GREEDY = ["mm", "obmr", "pt", "mm", "chd", "ln", "vihml", "cb", "rp", "io", "yr", "tc", "hk",
          "vr", "tw"]
GREEDY1 = ["mm", "obmr", "pt", "mm", "chd", "ln", "vihml", "c"]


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


def first_reading(layout: str, codes: list[str]) -> str:
    """Each code's first candidate, as a solver reads a cut at rank 0."""
    return "".join((cc.unit_list("zh", layout, code) or ("?",))[0] for code in codes)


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


def test_the_zh_words_are_each_segments_greedy_split() -> None:
    assert greedy_segment(LINE1) == SEGMENTS[0]["zh_words"]
    assert greedy_segment(LINE2) == SEGMENTS[1]["zh_words"]
    assert "The `zh_words` equal the greedy split of each segment" in flat()


def test_the_three_hints() -> None:
    assert cc.load_hints(PUZZLE) == HINTS


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_commands(doc())
    assert [argv[0] for argv, _ in shown] == [
        "lookup", "type", "lookup", "lookup", "layouts", "type", "lookup", "encode", "encode",
        "analyze", "lookup", "encode"]
    assert cc.run_every_shown(doc(), PUZZLE, tmp_path, capsys, monkeypatch) == len(shown)


# ================================================================ leakage

def test_leakage_is_zero_and_stated() -> None:
    key = cc.load_key(PUZZLE)
    report = analyze(key, CIPHERTEXT)
    assert (report["leaked_chars"], report["plaintext_chars"], report["leakage"]) == (0, 16, 0.0)
    assert not [w for s in key["segments"] for w in s["words"] if "literal" in w]
    assert "0/16 = 0.000." in cc.section(doc(), "Leakage")
    assert not set(CIPHERTEXT) & cc.HEREDOC_CHARACTERS
    assert "none of the shell-set characters" in flat(cc.section(doc(), "Leakage"))


def test_the_ranks_the_key_adds() -> None:
    """Leakage: 'on Cangjie seven units are forced and 利 is 0 of 2; on
    Quick 言 is 4 and 臭 7, the rest 0'."""
    key = cc.load_key(PUZZLE)
    picks = [(seg["layout"], PLAINTEXT[i], unit["homophone_index"],
              len(cc.unit_list("zh", seg["layout"], chunk) or ()))
             for i, (seg, _w, unit, chunk) in enumerate(cc.keyed_units(CIPHERTEXT, key))]
    line1, line2 = picks[:8], picks[8:]
    assert {layout for layout, *_ in line1} == {"zh_cangjie"}
    assert {layout for layout, *_ in line2} == {"zh_quick"}
    assert [p[1:] for p in line1 if p[3] > 1] == [("利", 0, 2)]
    assert sum(1 for p in line1 if p[3] == 1) == 7
    assert [(p[1], p[2]) for p in line2 if p[2]] == [("言", 4), ("臭", 7)]
    assert ("on Cangjie seven units are forced and 利 is 0 of 2; on Quick 言 is 4 and 臭 7, "
            "the rest 0") in flat()


def test_analyze_reports_the_set_sizes() -> None:
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    sizes = [s["unit_candidate_counts"] for s in report["segments"]]
    assert sizes == [[1, 1, 1, 1, 1, 2, 1, 1], [59, 1, 20, 91, 47, 69, 63, 26]]
    assert [s["forced_units"] for s in report["segments"]] == [7, 1]
    assert "eight units on Cangjie, seven of them forced, then eight on Quick" in flat()


def test_the_key_walks_back_as_the_design_says() -> None:
    """The design's trace facts: Cangjie all #0, Quick 0 0 0 4 0 7 0 0,
    key bits 40.05."""
    obj = trace(CIPHERTEXT, cc.load_key(PUZZLE))
    indices = [[unit["index"] for word in seg["words"] for unit in word["units"]]
               for seg in obj["segments"]]
    assert indices == [[0] * 8, [0, 0, 0, 4, 0, 7, 0, 0]]
    total, _index, _residual = key_bits(obj)
    assert round(total, 2) == 40.05


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith(f"# Challenge #10: Metal and Orchids\n\n> {HINT}\n")
    assert cc.readme_ciphertext(readme) == CIPHERTEXT
    assert "\nTwo lines, eight characters each.\n" in readme
    assert "\nTwo keyboards.\n" in readme
    assert len({s["layout"] for s in cc.load_key(PUZZLE)["segments"]}) == 2
    assert "\nDifficulty: hard.\n" in readme
    assert cc.readme_problems(PUZZLE) == []
    words = readme.replace(CIPHERTEXT, "")
    for spoiler in ("Cangjie", "Quick", "二人", "同心", "蘭"):
        assert spoiler not in words, spoiler


# ============================================ step 1: recognition

def test_the_stream_is_a_to_y_and_too_long_for_quick_alone() -> None:
    assert len(CIPHERTEXT) == 36
    assert set(CIPHERTEXT) <= set(string.ascii_lowercase) - {"z"}
    no_z = [layout for layout in registry.registered_layouts()
            if not any("z" in s.alphabet for s in registry.surfaces_with_layout(layout))]
    assert no_z == ["zh_cangjie", "zh_quick"]
    # Telex and VNI list a `z` but no syllable types one (M18 review)
    for layout, table in (("vi_telex", vi_telex()), ("vi_vni", vi_vni())):
        assert all("z" in s.alphabet for s in registry.surfaces_with_layout(layout)), layout
        assert not any("z" in keys for keys in table.keys_by_syllable.values()), layout
    assert ("As in #7, that fits the shape keyboards, Cangjie and Quick, whose alphabets stop at "
            "`y` (the Vietnamese keyboards never type a `z` either, but the card's 易經 points at "
            "Chinese).") in flat()
    assert "the only ones that never type a `z`" not in flat()
    quick_codes = {code for code in zh_cangjie().candidates_by_code if quick(code) is not None}
    assert max(map(len, quick_codes)) == 2
    assert len(PLAINTEXT) == 16 and 16 * 2 == 32 < len(CIPHERTEXT)
    assert ("The stream is 36 keys, all lowercase letters: no digit, no punctuation, and no `z`."
            ) in flat()
    assert ("Quick types a character with one or two keys, so sixteen characters on Quick alone "
            "would take at most 32 keys, not 36: at least the first line is Cangjie") in flat()


# ============================================ step 2: line one on Cangjie

def test_longest_first_over_the_whole_stream() -> None:
    assert cc.greedy_cut("zh", "zh_cangjie", CIPHERTEXT) == GREEDY
    assert len(GREEDY) == 15 == len(PLAINTEXT) - 1
    assert first_reading("zh_cangjie", GREEDY) == "二侗世二鉌鬥斷鈅叱庂占共夭如曲"
    assert (f"cuts the whole stream into fifteen codes, `{' '.join(GREEDY)}`, which read "
            "二侗世二鉌鬥斷鈅叱庂占共夭如曲: one code short of the card's sixteen characters") in flat()


def test_the_crib_types_the_first_21_keys(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    typed = [argv for argv, _ in cc.shown_commands(doc()) if argv[0] == "type"]
    assert typed[0] == ["type", "--layout", "zh_cangjie", LINE1]
    out = cc.run_shown(typed[0], PUZZLE, tmp_path / "type", capsys, monkeypatch)
    units = [line.split()[1] for line in out.splitlines()[1:]]
    assert units == CODES1 and "".join(units) == KEYS1 == CIPHERTEXT[:21]
    assert "the saying types the first 21 keys, so line one ends there" in flat()


def test_longest_first_on_line_one_and_its_cuts() -> None:
    assert cc.greedy_cut("zh", "zh_cangjie", KEYS1) == GREEDY1
    assert first_reading("zh_cangjie", GREEDY1) == "二侗世二鉌鬥斷金"
    by_units = cc.cuts_by_units("zh", "zh_cangjie", KEYS1)
    assert sum(by_units.values()) == 23_660
    assert (min(by_units), by_units[7], by_units[8]) == (7, 3, 30)
    eight = [cut for cut in cuts("zh_cangjie", KEYS1) if len(cut) == 8]
    assert len(eight) == 30
    assert sum(cut[-2:] == ("vihml", "c") for cut in eight) == 24
    assert sum(cut[-4:] == ("tmmc", "hdln", "vihml", "c") for cut in eight) == 12
    starting = [cut for cut in eight if first_reading("zh_cangjie", list(cut[:4])) == "二人同心"]
    assert starting == [tuple(CODES1)]
    assert first_reading("zh_cangjie", CODES1) == LINE1
    assert ("It cuts them into eight codes, `mm obmr pt mm chd ln vihml c` = 二侗世二鉌鬥斷金") in flat()
    assert ("The 21 keys have 23,660 cuts into Cangjie codes, and 30 of them have eight units: 24 "
            "end in `vihml c` = 斷金, and 12 in `tmmc hdln vihml c` = 其利斷金") in flat()
    assert ("Exactly one of the 30 starts with 二人同心: `mm o bmr p tmmc hdln vihml c` = "
            "二人同心其利斷金.") in flat()


def test_every_line_one_pick_is_first_and_only_hdln_has_two() -> None:
    lists = [cangjie(code) for code in CODES1]
    assert [lst[0] if lst else None for lst in lists] == list(LINE1)
    assert [len(lst or ()) for lst in lists] == [1, 1, 1, 1, 1, 2, 1, 1]
    assert cangjie("hdln") == ("利", "剁")
    assert "only `hdln` has two (利 剁)" in flat()


# ============================================ step 3: line two, typed in a hurry

def test_line_two_on_cangjie_is_nonsense() -> None:
    assert "".join(CODES2) == KEYS2 == "brpioyrtchkvrtw"
    assert first_reading("zh_cangjie", CODES2) == "冋心庂占共夭如曲"
    assert "`br p io yr tc hk vr tw` = 冋心庂占共夭如曲, each the first of its list" in flat()


def test_quick_keeps_the_first_and_last_letters(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    full = {char: code for char, code in zip(LINE1, CODES1)}
    assert (full["同"], full["心"], full["其"]) == ("bmr", "p", "tmmc")

    def hurried(code: str) -> str:
        return code if len(code) <= 2 else code[0] + code[-1]

    assert [hurried(full[c]) for c in "同心其"] == ["br", "p", "tc"]
    for char, code in zip(LINE2, CODES2):
        assert char in (quick(code) or ()), (char, code)
        codes = [c for c, chars in zh_cangjie().candidates_by_code.items() if char in chars]
        assert code in {hurried(c) for c in codes}, (char, code, codes)
    info_c, info_q = registry.layout_info("zh_cangjie"), registry.layout_info("zh_quick")
    assert info_c is not None and info_q is not None
    assert dict(info_c.legends) == dict(info_q.legends)
    typed = [argv for argv, _ in cc.shown_commands(doc()) if argv[0] == "type"]
    assert typed[1] == ["type", "--layout", "zh_quick", "同心其"]
    out = cc.run_shown(typed[1], PUZZLE, tmp_path / "type", capsys, monkeypatch)
    assert [line.split()[1] for line in out.splitlines()[1:]] == ["br", "p", "tc"]
    assert ("`br p` is 同心 once more, with only the first and last letters of `bmr`, and `tc` "
            "is 其's `tmmc` cut the same way.") in flat()


# ============================================ step 4: line two on Quick

def test_line_two_on_quick() -> None:
    lists = [quick(code) or () for code in CODES2]
    assert [lst.index(char) for lst, char in zip(lists, LINE2)] == [0, 0, 0, 4, 0, 7, 0, 0]
    assert [len(lst) for lst in lists] == [59, 1, 20, 91, 47, 69, 63, 26]
    assert "".join(lst[0] for lst in lists) == "同心之這其微如蘭"
    assert max(lst.index(char) for lst, char in zip(lists, LINE2)) < 10  # the default top 10
    assert "Taking the first of each list reads 同心之這其微如蘭." in flat()
    assert ("asks for 言 at rank 4 of 91 and 臭 at rank 7 of 69, both inside the ten the "
            "workbench lists by default") in flat()


def test_line_two_cuts_on_quick() -> None:
    by_units = cc.cuts_by_units("zh", "zh_quick", KEYS2)
    assert sum(by_units.values()) == 987
    assert (min(by_units), by_units[8]) == (8, 8)
    assert tuple(CODES2) in cuts("zh_quick", KEYS2)
    assert ("The line's 15 keys have 987 cuts into Quick codes, 8 of them with eight units") in flat()


# ============================================ step 5: coherence

def test_the_glosses_are_cedicts_rows() -> None:
    assert cc.cedict_glosses("臭") == [
        "stench/smelly/to smell (bad)/repulsive/loathsome/terrible/bad/severely/ruthlessly/"
        "dud (ammunition)", "sense of smell/smell bad"]
    assert ("CC-CEDICT's first row for 臭 reads \"stench/smelly/to smell (bad)/repulsive/loathsome/"
            "terrible/bad/severely/ruthlessly/dud (ammunition)\" and its second \"sense of "
            "smell/smell bad\"") in flat()
    assert cc.cedict_glosses("金蘭") == ["profound friendship/sworn brotherhood"]
    assert 'CC-CEDICT glosses as "profound friendship/sworn brotherhood"' in flat()


def test_the_halves_type_on_the_playground() -> None:
    line1 = encode(LINE1, source_language="zh", layout="zh_cangjie")
    line2 = encode(LINE2, source_language="zh", layout="zh_quick")
    assert (line1.ciphertext, line2.ciphertext) == (KEYS1, KEYS2)


# ============================================ the aha: both readings

def test_the_pun_stretch_reads_on_both_layouts() -> None:
    """brpioyrtchkvrtw: well-formed on zh_cangjie (each rank 0 reads
    冋心庂占共夭如曲) and on zh_quick (同心之言其臭如蘭 at 0 0 0 4 0 7 0 0);
    coherent only on Quick."""
    assert tuple(CODES2) in cuts("zh_cangjie", KEYS2)
    assert tuple(CODES2) in cuts("zh_quick", KEYS2)
    assert " ".join(first_reading("zh_cangjie", CODES2)) == "冋 心 庂 占 共 夭 如 曲"
    assert ("`brpioyrtchkvrtw` is well-formed on `zh_cangjie`, as `br p io yr tc hk vr tw` = "
            "冋 心 庂 占 共 夭 如 曲, each rank 0, and on `zh_quick`, as 同 心 之 言 其 臭 如 蘭 at "
            "ranks 0 0 0 4 0 7 0 0.") in flat()
    assert cangjie("mm") == ("二",)
    assert (quick("mm") or ())[:4] == ("工", "二", "三", "五")
    assert ("`mm` is 二 on `zh_cangjie`, its only candidate, and on `zh_quick` a list that "
            "starts 0:工 1:二 2:三 3:五.") in flat()


def test_the_couplet_types_its_shared_words_twice() -> None:
    assert (CODES1[2:4], CODES2[:2]) == (["bmr", "p"], ["br", "p"])
    assert (CODES1[4], CODES2[4]) == ("tmmc", "tc")
    assert ("同心 is `bmr p` in line one and `br p` in line two, and 其 is `tmmc` and then "
            "`tc`.") in flat()


# ============================================ step 6 and the site

def test_every_list_comes_from_rows_the_site_ships() -> None:
    """docs/10 §10 M18: every lookup, type, keyboard picture and playground
    encode of the solve path is one the public site answers the same way."""
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    assert cc.site_rows_problems(doc(), PUZZLE) == []
    assert {"zh_cangjie", "zh_quick"} <= set(sp.site_workbench_layouts())
    assert {"zh_cangjie", "zh_quick"} <= set(sp.site_playground_chips("zh"))
    # the two deep lists in full, and the pun's lists
    for code in CODES2 + ["mm"]:
        assert sp.site_candidates("zh", "zh_quick", code) == quick(code), code
        assert sp.site_candidates("zh", "zh_cangjie", code) == cangjie(code), code
    for code in CODES1 + GREEDY:
        assert sp.site_candidates("zh", "zh_cangjie", code) == cangjie(code), code


def test_the_published_steps_say_nothing_of_the_meta() -> None:
    published = cc.published_solve_path(doc())
    assert not re.search(r"\bmeta\b", published, re.IGNORECASE)  # "metal" is the couplet's
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    assert "10's one number word is 二 = 2, the meta's fourth value" in flat(fairness)
