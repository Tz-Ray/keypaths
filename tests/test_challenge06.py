"""Golden triple for puzzles/challenge-06 ("Each in Its Own Way", the
capstone: Anna Karenina's first line in Chinese, typed as hanja on
ko_dubeolsik, zh_pinyin, 家庭 on ru_jcuken via zh>en>ru, zh_daqian and
hanja again): locked, and every fact its solve path states is recomputed
from the tables.

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

import challenge_checks as cc
from keypath import registry
from keypath.analyze import analyze
from keypath.editions import known_editions
from keypath.layouts.ko_dubeolsik import SBASE, SLAST, keys_for_unit
from keypath.lookup import lookup
from keypath.surfaces.zh import greedy_segment
from keypath.tables import cedict, kengdic, ko_hanja, ko_hanja_readings, ru_en, ru_jcuken
from keypath.walk import decode, encode

PUZZLE = cc.puzzle_dir("challenge-06")
CIPHERTEXT = "godqhrwjrrkwjdehtltkdtkwjrbu2xing4de5ctvmzek4u.3ek42k7qnfgod"
PLAINTEXT = "幸福的家庭都是相似的不幸的家庭各有各的不幸"
HINT = "…несчастлива по-своему."
SEGMENTS: list[dict[str, Any]] = [
    {"length": 10, "route": "zh", "layout": "ko_dubeolsik", "selector_mode": "keyed",
     "zh_words": ["幸福", "的", "家庭", "都是", "相似", "的"], "hint": HINT},
    {"length": 3, "route": "zh", "layout": "zh_pinyin", "selector_mode": "keyed",
     "zh_words": ["不幸", "的"]},
    {"length": 2, "route": "ru", "layout": "ru_jcuken", "selector_mode": "keyed"},
    {"length": 4, "route": "zh", "layout": "zh_daqian", "selector_mode": "keyed",
     "zh_words": ["各有", "各的"]},
    {"length": 2, "route": "zh", "layout": "ko_dubeolsik", "selector_mode": "keyed",
     "zh_words": ["不幸"]},
]
SHA256 = {
    "ciphertext.txt": "7fc523e4f6fb9739d62cf486a25520ef8668201b0b536e1008751e48d09e0583",
    "plaintext.txt": "b22c11cef8e71403322aa86edf95b8be90b5f99a846056193bff58398e7e961b",
    "key.json": "0655259d76f97d63433ad57764161f1174f093d8e70279e48d4072011b7e6245",
}
# The five segments' keys, as the key's unit lengths cut the ciphertext.
OPENING, PINYIN, RUSSIAN, DAQIAN, CLOSING = (
    "godqhrwjrrkwjdehtltkdtkwjr", "bu2xing4de5", "ctvmz", "ek4u.3ek42k7", "qnfgod")


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat() -> str:
    """The solve path with line breaks folded, for checking its sentences."""
    return " ".join(doc().split())


def first(chunk: str, layout: str, **kwargs: Any) -> dict[str, Any]:
    """lookup's entry for `chunk` on the first surface of `layout`."""
    entry: dict[str, Any] = lookup([chunk], layout, **kwargs)["chunks"][0]["surfaces"][0]
    return entry


def segment_keys() -> list[str]:
    key = cc.load_key(PUZZLE)
    keys = [""] * len(key["segments"])
    for segment, _word, _unit, chunk in cc.keyed_units(CIPHERTEXT, key):
        keys[key["segments"].index(segment)] += chunk
    return keys


def chosen(layout: str) -> list[tuple[str, str, int]]:
    """(character, chunk, homophone_index) for every homophone unit typed on
    `layout`, in order; the plaintext characters come from each segment's
    text (one character per homophone unit)."""
    key = cc.load_key(PUZZLE)
    out: list[tuple[str, str, int]] = []
    pos = 0
    texts = []
    for spec in SEGMENTS:
        texts.append(PLAINTEXT[pos : pos + spec["length"]])
        pos += spec["length"]
    for index, segment in enumerate(key["segments"]):
        if segment["layout"] != layout:
            continue
        chars = iter(texts[index])
        for seg, _word, unit, chunk in cc.keyed_units(CIPHERTEXT, key):
            if seg is segment:
                out.append((next(chars), chunk, unit["homophone_index"]))
    return out


def jcuken(keys: str) -> str:
    letter_by_key = {k: letter for letter, k in ru_jcuken().keys_by_letter.items()}
    return "".join(letter_by_key[k] for k in keys)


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
    assert decode(CIPHERTEXT, shipped) == PLAINTEXT


def test_the_recorded_minting_command_is_the_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = cc.recorded_encode(doc())
    assert cc.option(argv, "--source-lang") == "zh"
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
    assert [argv[0] for argv, _ in shown] == ["lookup"] * 4 + ["analyze", "encode"]
    for i, (argv, output) in enumerate(shown):
        assert cc.run_shown(argv, PUZZLE, tmp_path / f"cmd{i}", capsys, monkeypatch) == output, argv


def test_the_segments_the_zh_words_and_the_routes() -> None:
    """[B]: the five segments cut the ciphertext as the solve path names
    them; each `zh_words` is its segment's greedy split; 家庭 goes
    zh>en>ru; nothing goes through ko (the ladder: 'family' -> 가족 = 家族,
    'misfortune' -> 재난 would break the sentence)."""
    assert segment_keys() == [OPENING, PINYIN, RUSSIAN, DAQIAN, CLOSING]
    pos = 0
    for spec in SEGMENTS:
        text = PLAINTEXT[pos : pos + spec["length"]]
        pos += spec["length"]
        if "zh_words" in spec:
            assert greedy_segment(text) == spec["zh_words"], text
    key = cc.load_key(PUZZLE)
    assert [s["route"] for s in key["segments"]] == [
        ["homophone:ko_hanja", "keystroke:ko_dubeolsik"],
        ["homophone:zh", "keystroke:zh_pinyin"],
        ["translate:zh>en", "translate:en>ru", "keystroke:ru_jcuken"],
        ["homophone:zh", "keystroke:zh_daqian"],
        ["homophone:ko_hanja", "keystroke:ko_dubeolsik"],
    ]
    assert not [step for s in key["segments"] for step in s["route"] if step.endswith(">ko")]
    assert kengdic().candidates_by_en["family"][0] == "가족"
    assert kengdic().candidates_by_en["misfortune"][0] == "재난"
    assert cedict().glosses_by_trad["不幸"][0] == "misfortune"
    assert "The `zh_words` equal the greedy split of each segment" in flat()


# ================================================================ leakage

def test_leakage_is_zero_and_stated() -> None:
    result = encode(PLAINTEXT, source_language="zh", segments=SEGMENTS)
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    assert result.leakage == report["leakage"] == 0.0 < 0.05
    leaked, chars = report["leaked_chars"], report["plaintext_chars"]
    assert (leaked, chars) == (0, 21)
    assert not [w for s in cc.load_key(PUZZLE)["segments"] for w in s["words"] if "literal" in w]
    assert f"{leaked}/{chars} = {report['leakage']:.3f}" in cc.section(doc(), "Leakage")


def test_the_ciphertext_needs_no_heredoc() -> None:
    assert not set(CIPHERTEXT) & cc.HEREDOC_CHARACTERS
    assert {c for c in CIPHERTEXT if not c.isalnum()} == {"."} and CIPHERTEXT.count(".") == 1
    assert first("u.3", "zh_daqian")["reading"] == "ㄧㄡˇ"
    text = flat()
    assert "none of the characters docs/07 §7 sends through a heredoc" in text
    assert "Its one punctuation key, `.`, is ㄡ on Dàqiān." in text


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith("# Challenge #6: Each in Its Own Way\n")
    assert cc.readme_ciphertext(readme) == read("ciphertext.txt")
    assert f"\n> {HINT}\n" in readme
    assert [s["hint"] for s in cc.load_key(PUZZLE)["segments"] if "hint" in s] == [HINT]
    assert "\nExpert. Four keyboards you have met in this pack, one of them used twice.\n" in readme
    assert cc.PACK_LINE in " ".join(readme.split())
    assert "\nDifficulty: expert." in readme
    assert "`solve-path.md`" in readme
    words = readme.replace(CIPHERTEXT, "")
    for spoiler in ("Karenina", "Tolstoy", "Толстой", "семья", "家庭", "hanja", "Pinyin"):
        assert spoiler not in words, spoiler
    listing = cc.section((cc.ROOT / "README.md").read_text(encoding="utf-8"), "Try the sample challenges")
    assert "- [`puzzles/challenge-06/`](puzzles/challenge-06/) — *Each in Its Own" in listing


def test_four_keyboards_met_before_one_used_twice() -> None:
    """The README's line and fairness item 4: 06's four layouts, 2-set
    twice; each is taught earlier in the pack (Dàqiān #1, 2-set #3,
    ЙЦУКЕН and Pinyin #4, hanja conversion #5)."""
    layouts = [s["layout"] for s in cc.load_key(PUZZLE)["segments"]]
    assert sorted(set(layouts)) == ["ko_dubeolsik", "ru_jcuken", "zh_daqian", "zh_pinyin"]
    assert [x for x in set(layouts) if layouts.count(x) > 1] == ["ko_dubeolsik"]

    def surfaces(n: int) -> set[tuple[str, str]]:
        key = cc.load_key(cc.puzzle_dir(f"challenge-{n:02d}"))
        return {(s["language"], s["layout"]) for s in key["segments"]}

    assert ("zh", "zh_daqian") in surfaces(1)
    assert ("ko", "ko_dubeolsik") in surfaces(3)
    assert {("ru", "ru_jcuken"), ("zh", "zh_pinyin")} <= surfaces(4)
    assert ("zh", "ko_dubeolsik") in surfaces(5)
    assert ("Dàqiān in #1, 2-set in #3, ЙЦУКЕН and Pinyin in #4, and hanja conversion in #5"
            in flat())


# ============================================ step 1: footholds

def test_the_two_groups_of_digits() -> None:
    assert len(CIPHERTEXT) == 60
    assert [c for c in PINYIN if c.isdigit()] == list("245")
    assert [c for c in DAQIAN if c.isdigit()] == list("43427")
    assert not any(c.isdigit() for c in OPENING + RUSSIAN + CLOSING)
    text = flat()
    assert "The stream is 60 keys." in text
    assert "`2 4 5` in `bu2xing4de5` and `4 3 4 2 7` in `ek4u.3ek42k7`" in text


def test_the_pinyin_foothold() -> None:
    """At the first `2` only `bu2` is a Pinyin syllable; on Dàqiān `2` and
    `5` are phonetic letters; 不0 幸4 的1."""
    two = CIPHERTEXT.index("2")
    endings = [CIPHERTEXT[two - n : two + 1] for n in range(1, two + 1)]
    assert [e for e in endings if first(e, "zh_pinyin")["well_formed"]] == ["bu2"]
    assert not first("u2", "zh_pinyin")["well_formed"] and not first("rbu2", "zh_pinyin")["well_formed"]
    daqian = registry.layout_info("zh_daqian")
    assert daqian is not None
    picture = "\n".join(daqian.keyboard_map())
    assert "digits 1 2 5 8 9 0 are phonetic symbols; 3 4 6 7 are tone keys" in picture
    assert "2 ㄉ" in picture and "5 ㄓ" in picture
    got = chosen("zh_pinyin")
    assert got == [("不", "bu2", 0), ("幸", "xing4", 4), ("的", "de5", 1)]
    for char, chunk, index in got:
        assert [c["candidate"] for c in first(chunk, "zh_pinyin", top=50)["candidates"]].index(char) == index
    text = flat()
    assert "on Dàqiān `2` and `5` are the letters ㄉ and ㄓ, not tones" in text
    assert "`u2` and `rbu2` are not syllables" in text
    assert "不 is rank 0, 幸 rank 4 and 的 rank 1." in text


def test_the_daqian_foothold() -> None:
    """`7` and `.` are not Pinyin; ㄍㄜˋ ㄧㄡˇ ㄍㄜˋ ㄉㄜ˙ = 各1 有0 各1 的1;
    the Dàqiān cannot run on into the closing keys."""
    pinyin = registry.surface("zh", "zh_pinyin")
    assert pinyin is not None and "7" not in pinyin.alphabet and "." not in pinyin.alphabet
    got = chosen("zh_daqian")
    assert got == [("各", "ek4", 1), ("有", "u.3", 0), ("各", "ek4", 1), ("的", "2k7", 1)]
    readings = [first(chunk, "zh_daqian")["reading"] for _c, chunk, _i in got]
    assert readings == ["ㄍㄜˋ", "ㄧㄡˇ", "ㄍㄜˋ", "ㄉㄜ˙"]
    for char, chunk, index in got:
        candidates = [c["candidate"] for c in first(chunk, "zh_daqian", top=50)["candidates"]]
        assert candidates.index(char) == index
    assert first("ek4", "zh_daqian")["candidates"][0]["candidate"] == "個"
    assert cc.character_cuts(DAQIAN)
    assert not [n for n in range(1, len(CLOSING) + 1) if cc.character_cuts(DAQIAN + CLOSING[:n])]
    text = flat()
    assert "ㄍㄜˋ ㄧㄡˇ ㄍㄜˋ ㄉㄜ˙ is 各有各的" in text
    assert "各 is rank 1 (rank 0 is 個), 有 rank 0 and 的 rank 1." in text


def test_the_russian_between_and_where_it_stops() -> None:
    """`ctvmz` is no Pinyin and no Dàqiān Chinese, and on ЙЦУКЕН is семья;
    the Dàqiān can start only at `ek4` or `k4`, leaving семья or семьяу;
    rus-eng lists only семья."""
    assert jcuken(RUSSIAN) == "семья" and jcuken(RUSSIAN + "e") == "семьяу"
    assert jcuken("ctvm") == "семь"
    assert first("c", "zh_daqian")["candidates"] == [{"rank": 0, "candidate": "ㄏ"}]
    assert cc.character_cuts(RUSSIAN) == []
    end = CIPHERTEXT.index(DAQIAN) + len(DAQIAN)
    after_pinyin = CIPHERTEXT.index(PINYIN) + len(PINYIN)
    starts = [CIPHERTEXT[p:end] for p in range(after_pinyin, end) if cc.character_cuts(CIPHERTEXT[p:end])]
    assert starts[:2] == [DAQIAN, DAQIAN[1:]]  # nothing earlier: not from inside `ctvmz`
    assert first("k4", "zh_daqian")["reading"] == "ㄜˋ"
    assert first("z", "zh_daqian")["candidates"] == [{"rank": 0, "candidate": "ㄈ"}]
    assert not first("ze", "zh_daqian")["well_formed"] and not first("zek4", "zh_daqian")["well_formed"]
    words = ru_en().translations_by_ru
    assert "семья" in words and "семьяу" not in words and words["семь"] == ("seven",)
    text = flat()
    assert "`c` alone types only the bare phonetic letter ㄏ" in text
    assert "the Dàqiān could start at `ek4` or at `k4`" in text
    assert "rus-eng lists семья, not семьяу" in text
    assert "`z` alone types only ㄈ, and neither `ze` nor `zek4` is a syllable" in text


def test_some_russian_keys_type_characters_on_daqian_but_no_cut_is_all_characters() -> None:
    """M11 review: `t` types 吃 and `vm` 需 on Dàqiān, so "no cut types
    characters" was false as written. The true claim: no cut types only
    characters, because `c` and `z` belong to no longer unit and alone type
    only ㄏ and ㄈ."""
    assert first("t", "zh_daqian")["candidates"][0]["candidate"] == "吃"
    assert first("vm", "zh_daqian")["candidates"][0]["candidate"] == "需"
    for edge in (0, len(RUSSIAN) - 1):
        covering = [RUSSIAN[i:j] for i in range(edge + 1) for j in range(edge + 1, len(RUSSIAN) + 1)
                    if first(RUSSIAN[i:j], "zh_daqian")["well_formed"]]
        assert covering == [RUSSIAN[edge]], covering
    assert cc.character_cuts(RUSSIAN) == []
    text = flat()
    assert "no Dàqiān cut of the five keys types characters" not in text
    assert "(`t` is 吃, `vm` is 需), but no cut types only characters" in text
    assert "`z` alone only ㄈ, and neither key belongs to any longer Dàqiān unit" in text


def test_semj_ja_is_two_russian_words_not_a_stranded_key() -> None:
    """M11 review: `z` is я on ЙЦУКЕН, so `ctvm` + `z` is семь я, two
    words, not "семь with the `z` stranded"."""
    assert (jcuken("ctvm"), jcuken("z")) == ("семь", "я")
    words = ru_en().translations_by_ru
    assert words["семь"] == ("seven",) and words["я"][0] == "i"
    text = flat()
    assert "stranded" not in text
    assert "`ctvm` семь (\"seven\") and `z` я (\"I\")" in text
    assert "\"seven I\" means nothing between 不幸的 and 各有各的" in text


# ============================================ step 3: the rest is Dubeolsik

def test_the_rest_is_dubeolsik() -> None:
    """The opening and closing runs: letters only; no Dàqiān Chinese; not
    Russian on ЙЦУКЕН; a 2-set IME assembles whole syllables that are the
    characters' primary Sino-Korean readings."""
    for run in (OPENING, CLOSING):
        assert run.isalpha() and run.islower()
        assert cc.character_cuts(run) == []
    assert first("d", "zh_daqian")["candidates"] == [{"rank": 0, "candidate": "ㄎ"}]
    assert first("q", "zh_daqian")["candidates"] == [{"rank": 0, "candidate": "ㄆ"}]
    assert (jcuken(OPENING), jcuken(CLOSING)) == ("пщвйркцокклцовуределвелцок", "йтапщв")
    assert jcuken(OPENING) not in ru_en().translations_by_ru
    assert jcuken(CLOSING) not in ru_en().translations_by_ru
    # M11 review: the forced bare letters that make every cut fail
    assert first("g", "zh_daqian")["candidates"][0]["candidate"] == "師"  # some keys are characters
    for run, edge, letter in ((OPENING, 2, "ㄎ"), (CLOSING, 0, "ㄆ")):
        covering = [run[i:j] for i in range(edge + 1) for j in range(edge + 1, min(len(run), edge + 6) + 1)
                    if first(run[i:j], "zh_daqian")["well_formed"]]
        assert covering == [run[edge]], covering
        assert first(run[edge], "zh_daqian")["candidates"] == [{"rank": 0, "candidate": letter}]
    assert "No Dàqiān cut of either types only characters: every cut leaves a bare phonetic letter." in flat()
    assert "The third key of the opening, `d`, can only be ㄎ, and the closing run must start with `q`, ㄆ." in flat()
    typed = (cc.two_set_ime(OPENING), cc.two_set_ime(CLOSING))
    assert typed == ("행복적가정도시상사적", "불행")
    assert all(SBASE <= ord(ch) <= SLAST for ch in "".join(typed))
    readings = ko_hanja_readings()
    for words, syllables in ((SEGMENTS[0]["zh_words"], typed[0]), (SEGMENTS[4]["zh_words"], typed[1])):
        assert not [w for w in words if w in readings.reading_by_word]
        assert "".join(readings.primary_by_char[c] for w in words for c in w) == syllables
        assert "".join(keys_for_unit(s) for s in syllables) in (OPENING, CLOSING)
    assert readings.primary_by_char["的"] == "적" and readings.primary_by_char["不"] == "불"
    glosses = kengdic().glosses_by_surface
    # quoted in kengdic's order (M11 review: 가정's 'famly' sense was hidden)
    assert glosses["행복"][:1] == ("happiness",)
    assert glosses["가정"] == ("supposition", "famly", "managing a household")
    assert glosses["도시"][:1] == ("city",)
    assert glosses["상사"][0] == "major" and "similarity" in glosses["상사"][1:]
    assert glosses["불행"] == ("bad(ill) luck", "unhappiness")
    text = flat()
    assert "\n    행복적가정도시상사적 … 불행\n" in doc()
    assert "they read пщвйркцокклцовуределвелцок and йтапщв" in text
    assert ("kengdic glosses 행복 as 'happiness'; 가정 as 'supposition', 'famly' [sic] and "
            "'managing a household'; 도시 as 'city'; 상사 first as 'major' and further down as "
            "'similarity'; and 불행 as 'bad(ill) luck' and 'unhappiness'.") in text
    assert "행복 가정 is already \"happy family\", which agrees with семья." in text
    assert "half make sense" not in text
    assert "幸福的家庭都是相似的 is 행복 적 가정 도시 상사 적" in text


# ============================================ step 4: candidates

def test_the_hanja_ranks() -> None:
    hanja = ko_hanja().candidates_by_syllable
    got = chosen("ko_dubeolsik")
    ranks = " ".join(f"{c}{i}" for c, _k, i in got[:10]) + ", then " + " ".join(
        f"{c}{i}" for c, _k, i in got[10:])
    assert ranks == "幸1 福0 的1 家1 庭5 都5 是9 相1 似19 的1, then 不0 幸1"
    for char, chunk, index in got:
        syllable = first(chunk, "ko_dubeolsik", language="zh")["reading"]
        assert hanja[syllable].index(char) == index < 20  # all within --top 20
    assert (len(hanja["사"]), len(hanja["시"])) == (299, 146)
    shown = [argv for argv, _ in cc.shown_commands(doc()) if "ko_dubeolsik" in argv][0]
    assert shown[shown.index("--top") + 2:] == [chunk for _c, chunk, _i in got]
    text = flat()
    assert f"Each character of the known sentence is there: {ranks}." in text
    assert "(似 19 of 299, 是 9 of 146)" in text


def test_the_family_chain_and_its_records() -> None:
    """Decode side: семья -> 'family' (its only translation) -> 家庭,
    CC-CEDICT candidate 1 of 480 (0 is 家); encode side: 'family' is 家庭's
    first gloss and семья the first rus-eng headword for it."""
    assert ru_en().translations_by_ru["семья"] == ("family",)
    assert ru_en().candidates_by_en["family"][0] == "семья"
    assert cedict().glosses_by_trad["家庭"] == ("family", "household")
    families = cedict().candidates_by_en["family"]
    assert len(families) == 480 and families[:2] == ("家", "家庭")
    word = cc.load_key(PUZZLE)["segments"][2]["words"][0]
    assert word == {"units": [{"len": 5}],
                    "translations": [{"tier": 1, "index": 1}, {"tier": 1, "index": 0}]}
    text = flat()
    assert "семья → 'family' (its only rus-eng translation)" in text
    assert "0:家 1:家庭. The key records 1." in text


# ============================================ step 5: the aha

def test_the_form_mirrors_the_content() -> None:
    """The happy half shares one keyboard; each unhappy word has its own;
    家庭 is typed twice (가정 `rkwjd`, семья `ctvmz`); #4 was bringing a
    book."""
    key = cc.load_key(PUZZLE)
    assert PLAINTEXT[:10] == "幸福的家庭都是相似的" and SEGMENTS[0]["length"] == 10
    unhappy = [s["layout"] for s in key["segments"][1:]]
    assert unhappy == ["zh_pinyin", "ru_jcuken", "zh_daqian", "ko_dubeolsik"]
    assert PLAINTEXT.count("家庭") == 2
    assert "".join(keys_for_unit(s) for s in "가정") == "rkwjd" and "rkwjd" in OPENING
    assert "книгу" in cc.read(cc.puzzle_dir("challenge-04"), "plaintext.txt").split()
    text = flat()
    assert "Pinyin (不幸的), Russian (家庭), Bopomofo (各有各的) and Korean (不幸)" in text
    assert "家庭 is typed twice, as 가정 (`rkwjd`) and as семья (`ctvmz`)." in text


def test_analyze_and_lookup_agree_on_every_unit() -> None:
    key = cc.load_key(PUZZLE)
    counts = [c for s in analyze(key, CIPHERTEXT)["segments"] for c in s["unit_candidate_counts"]]
    assert counts == [33, 92, 116, 125, 249, 202, 146, 134, 299, 116, 2, 17, 10, 1, 12, 30, 12, 10,
                      46, 33]
    for (segment, _word, _unit, chunk), count in zip(cc.keyed_units(CIPHERTEXT, key), counts, strict=True):
        entry = first(chunk, segment["layout"], language=segment["language"])
        assert entry["well_formed"] and entry["public_size"] == count, chunk
    assert "one forced unit (the Russian word)" in flat()


# ============================================ fairness

def test_fairness_cites_exactly_the_tables_the_key_reads() -> None:
    key = cc.load_key(PUZZLE)
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    item3 = re.search(r"^3\. (.*?)(?=^4\. )", fairness, re.MULTILINE | re.DOTALL)
    assert item3
    declared = cc.declared_tables(key)
    assert declared == {"ko_dubeolsik.tsv", "ko_hanja.tsv", "ko_hanja_readings.tsv",
                        "zh_pinyin.tsv", "zh_daqian.tsv", "zh_chars.tsv", "zh_phrases.tsv",
                        "ru_jcuken.tsv", "zh_en_cedict.tsv", "ru_en_freedict.tsv"}
    assert cc.cited_tables(item3.group(1)) == declared
    versions = (cc.ROOT / "tables" / "VERSIONS.md").read_text(encoding="utf-8")
    assert all(f"- {name}: " in versions for name in declared)
    assert "release: 2025.11.23" in versions  # rus-eng: the primary release, no fallback


# ================================================ review + playtest (M11)

def test_fairness_1_says_wholly() -> None:
    fairness = " ".join(cc.section(doc(), "Fairness checklist (docs/03 §5), answered").split())
    assert ("None of the three digitless runs can be read wholly as Chinese on Dàqiān: every cut "
            "leaves a bare phonetic letter.") in fairness
    assert all(cc.character_cuts(run) == [] for run in (OPENING, RUSSIAN, CLOSING))


def test_the_playtest_is_recorded() -> None:
    playtest = " ".join(cc.section(doc(), "Playtest").split())
    assert playtest.startswith("Solved on 2026-09-24 by an independent solver")
    assert "matched `plaintext.txt` exactly" in playtest
    assert "The run was not fully blind" in playtest
    assert "The hint, the key and the level are unchanged." in playtest
