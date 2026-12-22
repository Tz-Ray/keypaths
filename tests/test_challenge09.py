"""Golden triple for puzzles/challenge-09 ("One Handover", a line typed on
zh_eten, then zh_daqian, with one handover inside a run of identical keys):
locked, and every fact its solve path states is recomputed from the tables
and checked against the rows the public site ships (docs/10 §10 M18).

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import itertools
import json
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
from keypath.layouts import zh_daqian as zh_daqian_keys
from keypath.layouts import zh_eten as eten_keys
from keypath.surfaces.zh import greedy_segment
from keypath.tables import zh_chars
from keypath.walk import decode, encode

PUZZLE = cc.puzzle_dir("challenge-09")
CIPHERTEXT = "gey3f94dr1mzx03x03x03x03g94w94u;6"
PLAINTEXT = "九份的貓往往懶懶曬太陽"
HINT = "The keyboard of #1 has a twin in Taipei. One passed the message to the other, once."
SEGMENTS: list[dict[str, Any]] = [
    {"length": 6, "route": "zh", "layout": "zh_eten", "selector_mode": "keyed",
     "zh_words": ["九份", "的", "貓", "往往"], "hint": HINT},
    {"length": 5, "route": "zh", "layout": "zh_daqian", "selector_mode": "keyed",
     "zh_words": ["懶懶", "曬太陽"]},
]
# The reverse order 懶懶 then 往往, as four segments (three handovers).
REVERSED: list[dict[str, Any]] = [
    {"length": 4, "route": "zh", "layout": "zh_eten", "selector_mode": "keyed",
     "zh_words": ["九份", "的", "貓"]},
    {"length": 2, "route": "zh", "layout": "zh_daqian", "selector_mode": "keyed", "zh_words": ["懶懶"]},
    {"length": 2, "route": "zh", "layout": "zh_eten", "selector_mode": "keyed", "zh_words": ["往往"]},
    {"length": 3, "route": "zh", "layout": "zh_daqian", "selector_mode": "keyed",
     "zh_words": ["曬太陽"]},
]
# The design's kp1 string (docs/design/m18-pack.md, 09's facts).
KP1 = ("kp1.AQEFsjc5NcUAAgwAAlNUaGUga2V5Ym9hcmQgb2YgIzEgaGFzIGEgdHdpbiBpbiBUYWlwZWkuIE9uZSBwYXNzZWQg"
       "dGhlIG1lc3NhZ2UgdG8gdGhlIG90aGVyLCBvbmNlLgQAAgkABwEAAQcBAAEFAAACBwEHAQAAAAIAAgcDBwMAAwcBBwEH"
       "AJxO6Q")
SHA256 = {
    "ciphertext.txt": "bfb4b03d9e77a6758579d56c90bfdff16df160435e5a0213719cf60b4b3a7e1e",
    "plaintext.txt": "7f0a04c2ba58f10ec60abbe8923b67f9320212e9ae62b4471094e82d655f92df",
    "key.json": "ccc6c42d306708205de76813bf350339e71fcdc665b8e3eef3ba9bdab14bd306",
}
# The README's framing line, which the site card's blurb follows; its second
# clause came after the re-test of the hints: two of two blind solvers put the handover at
# the run's edge, and "each keyboard typed one of its doubled words" rules
# both edges out.
FRAMING = ("The line comes from a hillside town near Taipei, and each keyboard typed one of its "
           "doubled words.")
# Rewritten after the M18 playtest: the handover inside the run was clued only by hint 3.
HINTS = [
    "The keyboard of #1 reads the end of this line but not its start, and its Taipei twin ETen "
    "(倚天) the other way round. Compare the two keyboard pictures on the site.",
    "x03 comes four times in a row, and it reads on both keyboards. The one handover falls inside "
    "that run, not at its edge.",
    "Each keyboard keeps two of the four x03. On ETen they make a word meaning 'often'; on "
    "Dàqiān, one meaning 'lazily'.",
]
HEAD, RUN, TAIL = "gey3f94dr1mz", "x03" * 4, "g94w94u;6"
RUN_START, RUN_END = len(HEAD), len(HEAD) + len(RUN)   # key offsets 12 and 24


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat(text: str | None = None) -> str:
    """The solve path (or `text`) with line breaks folded."""
    return " ".join((doc() if text is None else text).split())


def eten(chunk: str) -> tuple[str, ...] | None:
    return cc.unit_list("zh", "zh_eten", chunk)


def daqian(chunk: str) -> tuple[str, ...] | None:
    return cc.unit_list("zh", "zh_daqian", chunk)


def reading(layout: str, chunk: str) -> str:
    surface = registry.surface("zh", layout)
    assert surface is not None
    return str(surface.unit_candidates(chunk, "keyed").reading)


@cache
def reads_as_characters(layout: str, keys: str) -> bool:
    """Whether `keys` cuts into units of the Bopomofo layout that each type a
    character, not only a bare phonetic letter (tests/challenge_checks.py
    `character_cuts`, on either twin); the empty run does."""
    if not keys:
        return True
    for end in range(1, len(keys) + 1):
        found = cc.unit_list("zh", layout, keys[:end])
        if found and any(c not in cc.BOPOMOFO_LETTERS for c in found):
            if reads_as_characters(layout, keys[end:]):
                return True
    return False


def covered_by_words(lists: list[tuple[str, ...]]) -> list[str]:
    """The readings of these units (one candidate each) that zh_phrases words
    of two or more characters cover end to end, as the run's test reads
    "reads as words"."""
    words = [w for w in cc.phrase_words() if 2 <= len(w) <= len(lists)]
    covers: dict[int, list[str]] = {0: [""]}
    for i in range(len(lists)):
        for prefix in covers.get(i, []):
            for word in words:
                if i + len(word) <= len(lists) and all(
                        ch in lists[i + k] for k, ch in enumerate(word)):
                    covers.setdefault(i + len(word), []).append(prefix + word)
    return sorted(set(covers.get(len(lists), [])))


# ================================================================ the triple

def test_triple_is_locked() -> None:
    assert read("ciphertext.txt") == CIPHERTEXT
    assert read("plaintext.txt") == PLAINTEXT
    assert decode(CIPHERTEXT, cc.load_key(PUZZLE)) == PLAINTEXT
    assert {name: cc.file_sha256(PUZZLE, name) for name in SHA256} == SHA256


def test_encoder_still_produces_the_shipped_triple() -> None:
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
    assert greedy_segment("九份的貓往往") == SEGMENTS[0]["zh_words"]
    assert greedy_segment("懶懶曬太陽") == SEGMENTS[1]["zh_words"]
    assert "The `zh_words` equal the greedy split of each segment" in flat()


def test_the_three_hints() -> None:
    assert cc.load_hints(PUZZLE) == HINTS


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_runs(doc())
    assert [argv[0] for argv, _stdin, _out in shown] == [
        "layouts", "lookup", "lookup", "lookup", "lookup", "encode", "encode", "analyze", "encode"]
    # the ciphertext's `;` goes through a quoted heredoc (docs/10 §3.3)
    assert [stdin for _argv, stdin, _out in shown if stdin is not None] == [CIPHERTEXT + "\n"]
    assert cc.run_every_shown(doc(), PUZZLE, tmp_path, capsys, monkeypatch) == len(shown)


# ================================================================ leakage

def test_leakage_is_zero_and_stated() -> None:
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    assert (report["leaked_chars"], report["plaintext_chars"], report["leakage"]) == (0, 11, 0.0)
    assert "0/11 = 0.000." in cc.section(doc(), "Leakage")
    ranks = [(PLAINTEXT[i], unit["homophone_index"]) for i, (_s, _w, unit, _c) in
             enumerate(cc.keyed_units(CIPHERTEXT, cc.load_key(PUZZLE)))]
    assert ranks == [("九", 0), ("份", 1), ("的", 1), ("貓", 0), ("往", 1), ("往", 1),
                     ("懶", 3), ("懶", 3), ("曬", 1), ("太", 1), ("陽", 0)]
    assert "(份 1, 的 1, 往 1 twice, 懶 3 twice, 曬 1, 太 1, the rest 0)" in flat()
    assert ";" in CIPHERTEXT and ";" in cc.HEREDOC_CHARACTERS
    assert "a lookup quotes `'u;6'`" in flat()


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith(f"# Challenge #9: One Handover\n\n> {HINT}\n")
    assert cc.readme_ciphertext(readme) == CIPHERTEXT
    assert f"\n{FRAMING}\n" in readme
    assert cc.spoiler_leaks(FRAMING) == []
    assert f'framing: "{FRAMING}"' in flat()
    assert "\nTwo keyboards.\n" in readme
    assert len({s["layout"] for s in cc.load_key(PUZZLE)["segments"]}) == 2
    assert "\nDifficulty: medium.\n" in readme
    assert cc.readme_problems(PUZZLE) == []
    words = readme.replace(CIPHERTEXT, "")
    for spoiler in ("ETen", "Jiufen", "貓", "往", "懶"):
        assert spoiler not in words, spoiler


# ============================================ step 1: recognition

def test_the_digits_of_the_stream() -> None:
    """Step 1: `3`, `4`, `1` and the final `6` close units as tone keys do
    (tone keys on Dàqiān or on ETen), `9` and `0` sit inside units; no `2`."""
    assert {ch for ch in CIPHERTEXT if ch.isdigit()} == set("013469")
    units = [chunk for _s, _w, _u, chunk in cc.keyed_units(CIPHERTEXT, cc.load_key(PUZZLE))]
    closing = {u[-1] for u in units if u[-1].isdigit()}
    inside = {ch for u in units for ch in u[:-1] if ch.isdigit()}
    assert (closing, inside) == (set("1346"), set("09"))
    daqian_tones = set(zh_daqian_keys.tone_to_key().values())
    eten_tones = set(eten_keys.tone_to_key().values())
    assert all(d in daqian_tones | eten_tones for d in closing)
    assert "Digits that close units the way tone keys do (`3`, `4`, `1` and the final `6`), " \
           "other digits inside units (`9`, `0`) and a `;` mark a Bopomofo stream." in flat()


def test_eten_types_no_5_or_6() -> None:
    eten_alphabet = registry.surface("zh", "zh_eten").alphabet  # type: ignore[union-attr]
    assert not {"5", "6"} & set(eten_alphabet)
    assert reading("zh_daqian", "u;6").endswith("ˊ")
    assert "ETen has no `5` and no `6`, so the final `6` is Dàqiān's (the tone ˊ)." in flat()


# ============================================ step 2: Dàqiān reads the end

def test_daqian_reads_the_end() -> None:
    assert [(reading("zh_daqian", c), daqian(c)) for c in ("g94", "w94", "u;6")] == [
        ("ㄕㄞˋ", daqian("g94")), ("ㄊㄞˋ", daqian("w94")), ("ㄧㄤˊ", daqian("u;6"))]
    ends = [(daqian(c) or ()).index(ch) for c, ch in zip(("g94", "w94", "u;6"), "曬太陽")]
    assert ends == [1, 1, 0]
    assert [len(daqian(c) or ()) for c in ("g94", "w94", "u;6")] == [5, 20, 41]
    for chunk in ("gey3", "mz", "f94", "dr1"):
        assert daqian(chunk) is None, chunk
    assert "`gey3`, `mz`, `f94` and `dr1` are no syllables there." in flat()


def test_the_start_has_no_daqian_cut_into_characters() -> None:
    assert cc.character_cuts(HEAD) == []
    assert not reads_as_characters("zh_daqian", HEAD)
    assert daqian("z") == ("ㄈ",)
    assert ("The first twelve keys, `gey3f94dr1mz`, have no Dàqiān cut into units that each type "
            "a character (only a bare phonetic letter such as ㄈ for `z`, as in #6).") in flat()


def test_the_glosses_are_cedicts_rows() -> None:
    [sun] = cc.cedict_glosses("曬太陽")
    assert sun.split("/")[0] == "to be in the sun (getting warm or sunbathing etc)"
    assert 'CC-CEDICT glosses 曬太陽 as "to be in the sun (getting warm or sunbathing etc)"' in flat()
    [town] = cc.cedict_glosses("九份")
    assert town.startswith("Jiufen (or Jioufen or Chiufen), mountainside town in north Taiwan, ")
    assert ('"Jiufen (or Jioufen or Chiufen), mountainside town in north Taiwan, …"') in flat()
    assert cc.cedict_glosses("往往") == ["usually/in many cases/more often than not"]
    assert 'CC-CEDICT: "usually", "in many cases", "more often than not"' in flat()
    assert cc.cedict_glosses("懶") == ["lazy"] and cc.cedict_glosses("懶懶") == []
    assert 'CC-CEDICT has 懶 "lazy" and no row for 懶懶' in flat()


# ============================================ step 3: ETen reads the start

def test_eten_reads_the_start() -> None:
    chunks = ("gey3", "f94", "dr1", "mz")
    assert [reading("zh_eten", c) for c in chunks] == ["ㄐㄧㄡˇ", "ㄈㄣˋ", "ㄉㄜ˙", "ㄇㄠ"]
    picks = [((eten(c) or ()).index(ch), len(eten(c) or ())) for c, ch in zip(chunks, "九份的貓")]
    assert picks == [(0, 33), (1, 31), (1, 10), (0, 3)]
    assert (eten("f94") or ())[0] == "分"
    assert {"九份", "九分"} <= cc.phrase_words()
    assert "so the second character is 份 (rank 1), not the rank-0 分" in flat()
    for chunk in ("g94", "w94", "u;6"):
        assert eten(chunk) is None, chunk
    # the keys spell a reading, but no syllable of the reading table
    assert (eten_keys.reading_for_keys("g94"), eten_keys.reading_for_keys("w94")) == (
        "ㄐㄣˋ", "ㄝㄣˋ")
    assert not {"ㄐㄣˋ", "ㄝㄣˋ"} & set(zh_chars().valid_readings)
    assert "`g94` is ㄐㄣˋ and `w94` is ㄝㄣˋ, no syllables" in flat()


# ============================== the standard Traditional forms (M18 review)

STANDARD_FORMS = "The answer uses the standard Traditional forms of its characters, not their variants."


def test_the_answer_takes_the_standard_traditional_forms() -> None:
    """Two variants type the same keys at another rank (曬/晒 on Dàqiān
    g94, 貓/猫 on ETen mz), and the site's answer folding only drops
    accents, so the page says which form the answer takes, naming no
    character, and the solve path says which rank that is."""
    assert [(daqian("g94") or ()).index(ch) for ch in "曬晒"] == [1, 2]
    assert [(eten("mz") or ()).index(ch) for ch in "貓猫"] == [0, 2]
    assert "曬" in PLAINTEXT and "貓" in PLAINTEXT and not {"晒", "猫"} & set(PLAINTEXT)
    readme = read("README.md")
    assert f"\n{STANDARD_FORMS}\n" in readme
    assert cc.answer_line_problems(PUZZLE) == [] and cc.spoiler_leaks(STANDARD_FORMS) == []
    assert ("The card asks for the standard Traditional forms, so the first is 曬 (rank 1), "
            "not its variant 晒 (rank 2).") in flat()
    assert "and ㄇㄠ is 貓 (rank 0), not its variant 猫 (rank 2)." in flat()


# ============================================ step 4: the run and the handover

def test_the_run_reads_on_both_twins() -> None:
    assert CIPHERTEXT == HEAD + RUN + TAIL
    assert (reading("zh_eten", "x03"), reading("zh_daqian", "x03")) == ("ㄨㄤˇ", "ㄌㄢˇ")
    assert (eten("x03") or ())[:2] == ("網", "往") and len(eten("x03") or ()) == 22
    assert (daqian("x03") or ())[:4] == ("覽", "纜", "攬", "懶") and len(daqian("x03") or ()) == 25
    assert (reading("zh_eten", "x"), (eten("x") or ())[:2], len(eten("x") or ())) == (
        "ㄨ", ("於", "屋"), 41)
    assert (reading("zh_daqian", "03"), (daqian("03") or ())[:1], len(daqian("03") or ())) == (
        "ㄢˇ", ("俺",), 13)
    assert "ㄨㄤˇ on ETen (網 往 …) and ㄌㄢˇ on Dàqiān (覽 纜 攬 懶 …)" in flat()


def test_one_handover_falls_in_nine_places() -> None:
    """ETen then Dàqiān parses (every unit a character) at exactly nine key
    offsets, all in the run or at its edges; Dàqiān then ETen at none."""
    offsets = range(1, len(CIPHERTEXT))
    eten_first = [k for k in offsets if reads_as_characters("zh_eten", CIPHERTEXT[:k])
                  and reads_as_characters("zh_daqian", CIPHERTEXT[k:])]
    daqian_first = [k for k in offsets if reads_as_characters("zh_daqian", CIPHERTEXT[:k])
                    and reads_as_characters("zh_eten", CIPHERTEXT[k:])]
    assert eten_first == [12, 13, 15, 16, 18, 19, 21, 22, 24]
    assert all(RUN_START <= k <= RUN_END for k in eten_first)
    assert daqian_first == []
    assert "One ETen-to-Dàqiān handover can fall in nine places, all in the run or at its edges" in flat()
    assert "A Dàqiān-to-ETen handover never parses." in flat()


def test_only_k_2_reads_as_words() -> None:
    """Between units: after the first k of the four x03, which readings do
    zh_phrases words of 2+ characters cover?  Inside an x03: none."""
    on_eten, on_daqian = eten("x03") or (), daqian("x03") or ()
    covered = {k: covered_by_words([on_eten] * k + [on_daqian] * (4 - k)) for k in range(5)}
    assert covered == {0: ["懶懶懶懶"], 1: [], 2: ["往往懶懶"], 3: [], 4: ["往往往往"]}
    assert "往往往往" not in cc.phrase_words() and "懶懶懶懶" not in cc.phrase_words()
    for inside in range(4):
        lists = [on_eten] * inside + [eten("x") or (), daqian("03") or ()] + [on_daqian] * (3 - inside)
        assert covered_by_words(lists) == [], inside
    example = "九份的貓於俺懶懶懶曬太陽"
    assert "於" in (eten("x") or ()) and "俺" in (daqian("03") or ()) and "懶" in on_daqian
    assert f"such as {example}, and none of them reads as words" in flat()
    assert "k = 1 and k = 3 read as no words." in flat()
    assert "double a doubled word: 懶懶懶懶, 往往往往." in flat()
    # at either edge one keyboard types the whole run, which the card's
    # framing line rules out
    assert ("One keyboard then types the whole run and the other none of it, so the card's "
            "\"each keyboard typed one of its doubled words\" excludes both.") in flat()


def test_the_reverse_order_needs_three_handovers() -> None:
    result = encode("九份的貓懶懶往往曬太陽", source_language="zh", segments=REVERSED)
    assert result.ciphertext == CIPHERTEXT and result.leakage == 0.0
    layouts = [s["layout"] for s in result.key["segments"]]
    assert sum(a != b for a, b in itertools.pairwise(layouts)) == 3
    assert "types the same 33 keys, but it needs three handovers" in flat()
    assert "Dàqiān), and the card's \"once\" excludes it;" in flat()
    assert len(CIPHERTEXT) == 33


def test_the_twin_readings_of_the_run() -> None:
    """The pun stretch x03x03: well-formed on both named layouts, each
    reading recorded, and the key's picks on each."""
    key = cc.load_key(PUZZLE)
    units = list(cc.keyed_units(CIPHERTEXT, key))
    run = [(seg["layout"], chunk, unit["homophone_index"]) for seg, _w, unit, chunk in units[4:8]]
    assert run == [("zh_eten", "x03", 1)] * 2 + [("zh_daqian", "x03", 3)] * 2
    for layout, pair, word in (("zh_eten", "往往", "往往"), ("zh_daqian", "懶懶", "懶懶")):
        lists = [cc.unit_list("zh", layout, "x03") or ()] * 2
        assert covered_by_words(lists) == [pair], layout
        assert word in cc.phrase_words()
    assert (eten("x03") or ()).index("往") == 1 and (daqian("x03") or ()).index("懶") == 3
    assert ("`x03x03` (and the whole run) is well-formed on `zh_eten`, ㄨㄤˇ ㄨㄤˇ, where 往往 is 往 "
            "(rank 1 of 22) twice, and on `zh_daqian`, ㄌㄢˇ ㄌㄢˇ, where 懶懶 is 懶 (rank 3 of 25) "
            "twice.") in flat()


def test_the_unit_parses_of_each_segment() -> None:
    """Within each keyboard the cut is forced: 64 cuts of the ETen part, one
    with six units; 32 of the Dàqiān part, one with five."""
    head = cc.cuts_by_units("zh", "zh_eten", CIPHERTEXT[:18])
    tail = cc.cuts_by_units("zh", "zh_daqian", CIPHERTEXT[18:])
    assert (sum(head.values()), min(head), head[6]) == (64, 6, 1)
    assert (sum(tail.values()), min(tail), tail[5]) == (32, 5, 1)


# ============================================ step 6 and the site

def test_every_list_comes_from_rows_the_site_ships() -> None:
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    assert cc.site_rows_problems(doc(), PUZZLE) == []
    assert {"zh_eten", "zh_daqian"} <= set(sp.site_workbench_layouts())
    assert {"zh_eten", "zh_daqian"} <= set(sp.site_playground_chips("zh"))
    # the run's two lists on the site, in full (ranks 1 and 3 among them)
    assert sp.site_candidates("zh", "zh_eten", "x03") == eten("x03")
    assert sp.site_candidates("zh", "zh_daqian", "x03") == daqian("x03")
    assert sp.site_candidates("zh", "zh_eten", "x") == eten("x")
    assert sp.site_candidates("zh", "zh_daqian", "03") == daqian("03")


def test_the_published_steps_say_nothing_of_the_meta() -> None:
    published = cc.published_solve_path(doc())
    assert "meta" not in published.lower()
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    assert "09's one number word is 九 = 9, the meta's third value" in flat(fairness)
