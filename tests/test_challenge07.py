"""Golden triple for puzzles/challenge-07 ("Every Key a Shape", one line on
zh_cangjie): locked, and every fact its solve path states is recomputed
from the tables and checked against the rows the public site ships
(docs/10 §10 M18).

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import json
import re
import string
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
from keypath.walk import decode, encode

PUZZLE = cc.puzzle_dir("challenge-07")
CIPHERTEXT = "hoooomboiianmtvirhbndoiargrmbc"
PLAINTEXT = "從零開始學倉頡"
HINT = "日月金木水火土"
SEGMENTS: list[dict[str, Any]] = [
    {"length": 7, "route": "zh", "layout": "zh_cangjie", "selector_mode": "keyed",
     "zh_words": ["從", "零", "開始", "學", "倉頡"], "hint": HINT},
]
# The design's kp1 string (docs/design/m18-pack.md, 07's facts).
KP1 = "kp1.AQEFsjc5NcUAAQgAAhXml6XmnIjph5HmnKjmsLTngavlnJ8FAAELAAABCwAAAgkABwAAAQkAAAIJAAsADnEd"
SHA256 = {
    "ciphertext.txt": "fbce3c320f15e9f25b180d5b981880ad40a487fae6111051927584badd95e52d",
    "plaintext.txt": "3e73cc67a07268690dd08fee1586019169e59241338d7103ec6357df5fcf8a1b",
    "key.json": "b97fed7a05796435c32ea0e78c81ecd382dd5417387596587b62fd9093e916e7",
}
HINTS = [
    "日月金木水火土 is how a Hong Kong keyboard labels its keys A to G. Open that keyboard's "
    "picture on the site, then read the ciphertext piece by piece on the workbench.",
    "A code is one to five letters, and seven characters use all thirty keys. Take the longest "
    "piece that reads each time, and every cut falls into place.",
    "The last two characters name the keyboard itself. The first four say where every "
    "beginner starts.",
]
CODES = ["hoooo", "mboii", "anmt", "vir", "hbnd", "oiar", "grmbc"]
DECOYS = ["hoo", "hooo", "mb", "mbo", "mboi"]
SHORT_CODES = {"h": ("竹",), "ho": ("八", "彳"), "oo": ("从",)}


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat(text: str | None = None) -> str:
    """The solve path (or `text`) with line breaks folded."""
    return " ".join((doc() if text is None else text).split())


def cangjie(chunk: str) -> tuple[str, ...] | None:
    return cc.unit_list("zh", "zh_cangjie", chunk)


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
    assert greedy_segment(PLAINTEXT) == SEGMENTS[0]["zh_words"]
    assert "The `zh_words` equal the greedy split and are pinned" in flat()


def test_the_three_hints() -> None:
    assert cc.load_hints(PUZZLE) == HINTS


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_commands(doc())
    assert [argv[0] for argv, _ in shown] == [
        "layouts", "lookup", "lookup", "type", "encode", "analyze", "encode"]
    assert cc.run_every_shown(doc(), PUZZLE, tmp_path, capsys, monkeypatch) == len(shown)


# ================================================================ leakage

def test_leakage_is_zero_and_stated() -> None:
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    assert (report["leaked_chars"], report["plaintext_chars"], report["leakage"]) == (0, 7, 0.0)
    assert not [w for s in cc.load_key(PUZZLE)["segments"] for w in s["words"] if "literal" in w]
    assert "0/7 = 0.000." in cc.section(doc(), "Leakage")
    assert not set(CIPHERTEXT) & cc.HEREDOC_CHARACTERS
    assert "none of the shell-set characters" in flat(cc.section(doc(), "Leakage"))


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith("# Challenge #7: Every Key a Shape\n\n> 日月金木水火土\n")
    assert cc.readme_ciphertext(readme) == CIPHERTEXT
    assert "\nSeven characters. Every letter on this keyboard stands for a shape.\n" in readme
    assert "\nOne keyboard.\n" in readme
    assert len({s["layout"] for s in cc.load_key(PUZZLE)["segments"]}) == 1
    assert "\nDifficulty: easy.\n" in readme
    assert cc.readme_problems(PUZZLE) == []
    words = readme.replace(CIPHERTEXT, "")
    for spoiler in ("Cangjie", "倉", "頡", "零", "從"):
        assert spoiler not in words, spoiler


# ============================================ step 1: recognition

def test_the_stream_is_a_to_y_and_only_the_shape_alphabets_lack_z() -> None:
    """Step 1: no `z` fits the shape keyboards, whose alphabets stop at `y`,
    but does not single them out: Telex and VNI list a `z` and never type
    one in a syllable (M18 review), so the card's legends settle it."""
    assert len(CIPHERTEXT) == 30
    assert set(CIPHERTEXT) <= set(string.ascii_lowercase) - {"z"}
    no_z = [layout for layout in registry.registered_layouts()
            if not any("z" in s.alphabet for s in registry.surfaces_with_layout(layout))]
    assert no_z == ["zh_cangjie", "zh_quick"]
    for layout, table in (("vi_telex", vi_telex()), ("vi_vni", vi_vni())):
        assert all("z" in s.alphabet for s in registry.surfaces_with_layout(layout)), layout
        assert len(table.keys_by_syllable) == 111_003, layout
        assert not any("z" in keys for keys in table.keys_by_syllable.values()), layout
    assert cc.unit_list("vi", "vi_telex", "hoooo") is None
    assert ("The stream is 30 keys, all lowercase letters: no digit, no punctuation, and no "
            "`z`. Cangjie and Quick are the only keyboards of the pack whose alphabet stops at "
            "`y` (docs/08 §4, fingerprints). The Vietnamese keyboards list a `z` but never type "
            "one, since no Vietnamese syllable holds it, so the missing `z` does not settle the "
            "keyboard; the card does:") in flat()
    assert "the only keyboards of the pack that never type a `z`" not in flat()


def test_the_hint_is_cangjies_legends_for_a_to_g() -> None:
    info = registry.layout_info("zh_cangjie")
    assert info is not None
    assert "".join(info.legends[key] for key in "abcdefg") == HINT
    assert "日月金木水火土 are the legends of the keys A to G on the Cangjie keyboard" in flat()


def test_quick_shares_the_legends_but_not_the_length() -> None:
    cangjie_info, quick_info = registry.layout_info("zh_cangjie"), registry.layout_info("zh_quick")
    assert cangjie_info is not None and quick_info is not None
    assert dict(quick_info.legends) == dict(cangjie_info.legends)
    quick_codes = {code for code in zh_cangjie().candidates_by_code
                   if cc.unit_list("zh", "zh_quick", code) is not None}
    assert max(map(len, quick_codes)) == 2
    assert cc.unit_list("zh", "zh_quick", "hoo") is None
    assert 7 * 2 == 14 < len(CIPHERTEXT)
    assert ("Quick has the same legends, but it types a character with one or two letters, so "
            "seven characters would take at most 14 keys, not 30. It is Cangjie.") in flat()


# ============================================ step 2: the radicals

def test_the_radicals_read_off_the_picture() -> None:
    info = registry.layout_info("zh_cangjie")
    assert info is not None
    listed = re.findall(r"`([a-y])` (\S)", flat(cc.section(doc(), "Step 2 — Layout inversion")))
    assert [key for key, _ in listed] == list(dict.fromkeys(CIPHERTEXT))  # each key once, in order
    for key, radical in listed:
        assert info.legends[key] == radical.rstrip(","), key
    assert "".join(info.legends[k] for k in "hoooo") == "竹人人人人"
    assert "".join(info.legends[k] for k in "oiar") == "人戈日口"
    # 從 is 彳 beside 从 over a foot: 竹 is only the slanting stroke atop 彳 (M18 review)
    assert cangjie("hoooo") == ("從",) and "彳" in (cangjie("ho") or ())
    assert ("`hoooo` reads 竹人人人人 and `oiar` 人戈日口. A Cangjie radical need not be a "
            "part you can see: 竹 often stands for a short slanting stroke, such as the one at "
            "the top of 彳.") in flat()
    for wrong in ("over four", "already sees"):
        assert wrong not in flat(), wrong


# ============================================ step 3: the cut

def test_a_code_is_one_to_five_letters() -> None:
    codes = zh_cangjie().candidates_by_code
    assert (min(map(len, codes)), max(map(len, codes))) == (1, 5)
    assert "A Cangjie code is one to five letters, and the card says seven characters" in flat()


def test_the_seven_codes_each_have_one_candidate() -> None:
    assert "".join(CODES) == CIPHERTEXT
    assert [cangjie(code) for code in CODES] == [(char,) for char in PLAINTEXT]
    assert "Each code has one candidate: 從 零 開 始 學 倉 頡." in flat()
    # the key's units are exactly these codes
    units = [chunk for _s, _w, _u, chunk in cc.keyed_units(CIPHERTEXT, cc.load_key(PUZZLE))]
    assert units == CODES


def test_the_decoys() -> None:
    for decoy in DECOYS:
        assert cangjie(decoy) is None, decoy
    # each leaves more than seven units: the one seven-unit cut is CODES
    # (it is the greedy cut, and there is exactly one), which has none of them
    assert cc.cuts_by_units("zh", "zh_cangjie", CIPHERTEXT)[7] == 1
    assert len(cc.greedy_cut("zh", "zh_cangjie", CIPHERTEXT)) == 7
    for chunk, candidates in SHORT_CODES.items():
        assert cangjie(chunk) == candidates, chunk
        assert chunk in CIPHERTEXT and chunk not in CODES, chunk
    assert ("`hoo`, `hooo`, `mb`, `mbo` and `mboi` are not codes at all. `h` (竹), `ho` (八 or 彳) "
            "and `oo` (从) are codes, but each leaves more than seven units") in flat()


def test_the_cut_counts_and_the_greedy_cut() -> None:
    by_units = cc.cuts_by_units("zh", "zh_cangjie", CIPHERTEXT)
    total = sum(by_units.values())
    assert total == 671_232
    assert min(by_units) == 7 and by_units[7] == 1
    assert (by_units[8], by_units[9], by_units[10]) == (9, 51, 225)
    assert cc.greedy_cut("zh", "zh_cangjie", CIPHERTEXT) == CODES
    assert (f"The stream has {total:,} cuts into Cangjie codes. Exactly one of them has seven "
            f"units ({by_units[8]} have eight, {by_units[9]} nine and {by_units[10]} ten), and "
            "taking the longest code each time finds it.") in flat()


def test_no_stretch_reads_two_ways() -> None:
    """The aha's 'no stretch here reads two ways': every unit of the key has
    one candidate; `oo` (a decoy) is 从, the simplified form of 從."""
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    assert report["segments"][0]["unit_candidate_counts"] == [1] * 7
    assert cangjie("oo") == ("从",)
    assert "`oo` is 从, the simplified form of 從, on Cangjie" in flat()
    assert ("`hoooo` spells 從 as Cangjie sees it: one slanting stroke (竹) and four 人 "
            "shapes.") in flat()
    assert "bamboo over four people" not in flat()


# ============================================ step 4: the crib

def test_the_crib_types_the_last_nine_keys(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    typed = [argv for argv, _ in cc.shown_commands(doc()) if argv[0] == "type"]
    assert typed == [["type", "--layout", "zh_cangjie", "倉頡"]]
    out = cc.run_shown(typed[0], PUZZLE, tmp_path / "type", capsys, monkeypatch)
    keys = "".join(line.split()[1] for line in out.splitlines()[1:])
    assert keys == "oiargrmbc" == CIPHERTEXT[-9:]
    assert "倉頡 types `oiar grmbc`, the last nine keys" in flat()


# ============================================ step 5: coherence

def test_the_glosses_are_cedicts_rows() -> None:
    assert cc.cedict_glosses("從零開始") == ["to start from scratch"]
    [cang_jie] = cc.cedict_glosses("倉頡")
    first, second = cang_jie.split("/")
    assert (first, second) == ("Cang Jie, legendary scribe of the Yellow Emperor and inventor "
                               "of Chinese writing", "(computing) Cangjie input method")
    assert (f'CC-CEDICT glosses 從零開始 as "to start from scratch", and 倉頡 as "{first}" and '
            f'"{second}".') in flat()


# ============================================ step 6 and the site

def test_every_list_comes_from_rows_the_site_ships() -> None:
    """docs/10 §10 M18: every lookup, type, keyboard picture and playground
    encode of the solve path is one the public site answers the same way."""
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    assert cc.site_rows_problems(doc(), PUZZLE) == []
    assert "zh_cangjie" in sp.site_workbench_layouts()
    assert "zh_cangjie" in sp.site_playground_chips("zh")
    radicals = sp._site_json("layouts.json")["zh_cangjie"]["radicals"]
    assert "".join(radicals[key] for key in "abcdefg") == HINT


def test_the_published_steps_say_nothing_of_the_meta() -> None:
    published = cc.published_solve_path(doc())
    assert "meta" not in published.lower()
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    assert "07's one number word is 零 = 0, the meta's first value" in flat(fairness)
