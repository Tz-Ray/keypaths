"""Golden triple for puzzles/challenge-05 ("A Friend from Afar", Analects
1.1 on zh_pinyin, hanja conversion on ko_dubeolsik, and 朋 typed on
ru_jcuken via zh>en>ru): locked, and every fact its solve path states is
recomputed from the tables.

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
from keypath.analyze import analyze
from keypath.edges.zh_homophone import ZhHomophoneEdge
from keypath.editions import known_editions
from keypath.layouts.ko_dubeolsik import keys_for_unit
from keypath.lookup import lookup
from keypath.surfaces.zh import greedy_segment, readings_for_word
from keypath.tables import (
    cedict, es_en, jmdict, kengdic, ko_hanja, ko_hanja_readings, ru_en, ru_jcuken,
    zh_phrases,
)
from keypath.walk import decode, encode
from v2_snapshot import V2_LAYOUTS

PUZZLE = cc.puzzle_dir("challenge-05")
CIPHERTEXT = "zi3yue1xue2er2shi2xi2zhi1bu2yi4shuo1hu1dblheuwkdnjsqkdfobu2yi4le4hu1"
PLAINTEXT = "子曰學而時習之不亦說乎有朋自遠方來不亦樂乎"
HINT = "The Master said it. Seoul recites it. One word came from even farther away."
SEGMENTS: list[dict[str, Any]] = [
    {"length": 11, "route": "zh", "layout": "zh_pinyin", "selector_mode": "keyed",
     "zh_words": ["子曰", "學", "而", "時", "習", "之", "不亦", "說", "乎"], "hint": HINT},
    {"length": 1, "route": "zh", "layout": "ko_dubeolsik", "selector_mode": "keyed",
     "zh_words": ["有"]},
    {"length": 1, "route": "ru", "layout": "ru_jcuken", "selector_mode": "keyed"},
    {"length": 4, "route": "zh", "layout": "ko_dubeolsik", "selector_mode": "keyed",
     "zh_words": ["自", "遠方", "來"]},
    {"length": 4, "route": "zh", "layout": "zh_pinyin", "selector_mode": "keyed",
     "zh_words": ["不亦樂乎"]},
]
SHA256 = {
    "ciphertext.txt": "d557b3f0007325a7a6af388c4383def47b87653cedb477b8de1e5ad5fa0f860e",
    "plaintext.txt": "eb830baea7b2579c5fb013dd5c90c7a42b0f8f50dd51b174a17ddb78b425abbe",
    "key.json": "f41654c8bc9bef445c9bf8e4e549256e487db28cb7819722982a92bcb7c38f1c",
}
MIDDLE = "dblheuwkdnjsqkdfo"   # the digitless run between `hu1` and `bu2`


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


def picks() -> list[tuple[str, dict[str, Any], dict[str, Any], str]]:
    """(plaintext char, segment, unit, chunk): here every unit types one
    character of the plaintext, in order."""
    units = list(cc.keyed_units(CIPHERTEXT, cc.load_key(PUZZLE)))
    return [(char, seg, unit, chunk) for char, (seg, _w, unit, chunk) in
            zip(PLAINTEXT, units, strict=True)]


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
    assert [argv[0] for argv, _ in shown] == ["lookup"] * 6 + ["analyze", "encode"]
    for i, (argv, output) in enumerate(shown):
        assert cc.run_shown(argv, PUZZLE, tmp_path / f"cmd{i}", capsys, monkeypatch) == output, argv


def test_the_zh_words_are_each_segments_greedy_split() -> None:
    """The ladder pins `zh_words` equal to the greedy split, so the split
    cannot drift; the whole line would split differently (有朋自遠方來 is
    one tsi.csv phrase), which is why the segments carry them."""
    pos = 0
    for spec in SEGMENTS:
        text = PLAINTEXT[pos : pos + spec["length"]]
        pos += spec["length"]
        if "zh_words" in spec:
            assert greedy_segment(text) == spec["zh_words"], text
    assert pos == len(PLAINTEXT)
    assert "有朋自遠方來" in greedy_segment(PLAINTEXT)
    assert "The `zh_words` equal the greedy split of each segment" in flat()


def test_the_route_goes_zh_en_ru_onto_jcuken() -> None:
    """[B]: a zh source, route ru on ru_jcuken, composes zh>en + en>ru; the
    hanja surface honours `zh_words`."""
    key = cc.load_key(PUZZLE)
    assert [(s["language"], s["layout"], s["route"]) for s in key["segments"]] == [
        ("zh", "zh_pinyin", ["homophone:zh", "keystroke:zh_pinyin"]),
        ("zh", "ko_dubeolsik", ["homophone:ko_hanja", "keystroke:ko_dubeolsik"]),
        ("ru", "ru_jcuken", ["translate:zh>en", "translate:en>ru", "keystroke:ru_jcuken"]),
        ("zh", "ko_dubeolsik", ["homophone:ko_hanja", "keystroke:ko_dubeolsik"]),
        ("zh", "zh_pinyin", ["homophone:zh", "keystroke:zh_pinyin"]),
    ]
    assert [len(w["units"]) for w in key["segments"][3]["words"]] == [1, 2, 1]  # 自 遠方 來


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
    assert not set(CIPHERTEXT) & cc.HEREDOC_CHARACTERS and CIPHERTEXT.isalnum()
    assert "none of the characters docs/07 §7 sends through a heredoc" in flat()


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith("# Challenge #5: A Friend from Afar\n")
    assert cc.readme_ciphertext(readme) == read("ciphertext.txt")
    assert f"\n> {HINT}\n" in readme
    assert [s["hint"] for s in cc.load_key(PUZZLE)["segments"] if "hint" in s] == [HINT]
    assert "\nHard: three keyboards.\n" in readme
    assert "traveller" not in readme  # the playtest: it all but handed over `lheu` = друг
    assert cc.PACK_LINE in " ".join(readme.split())
    assert "\nDifficulty: hard." in readme
    assert "`solve-path.md`" in readme
    words = readme.replace(CIPHERTEXT, "")
    for spoiler in ("朋", "друг", "Analects", "lheu", "Pinyin", "hanja"):
        assert spoiler not in words, spoiler
    assert len({s["layout"] for s in cc.load_key(PUZZLE)["segments"]}) == 3  # "three keyboards"
    listing = cc.section((cc.ROOT / "README.md").read_text(encoding="utf-8"), "Try the sample challenges")
    assert "- [`puzzles/challenge-05/`](puzzles/challenge-05/) — *A Friend from" in listing


# ============================================ step 1: recognition

def test_the_pinyin_opening_and_tail() -> None:
    """Cut after each digit: the opening 11 syllables and the tail's 4 are
    Pinyin syllables typing the Analects at the ranks the solve path lists."""
    opening = re.findall(r"[a-z]+[1-5]", CIPHERTEXT[: CIPHERTEXT.index(MIDDLE)])
    tail = re.findall(r"[a-z]+[1-5]", CIPHERTEXT[CIPHERTEXT.index(MIDDLE) + len(MIDDLE):])
    assert "".join(opening) + MIDDLE + "".join(tail) == CIPHERTEXT
    assert opening == "zi3 yue1 xue2 er2 shi2 xi2 zhi1 bu2 yi4 shuo1 hu1".split()
    assert tail == "bu2 yi4 le4 hu1".split()
    shown = [argv for argv, _ in cc.shown_commands(doc())][0]
    assert shown[shown.index("--top") + 2:] == opening + ["le4"]
    pinyin = [(char, unit["homophone_index"]) for char, seg, unit, _ in picks()
              if seg["layout"] == "zh_pinyin"]
    for (char, index), chunk in zip(pinyin, opening + tail, strict=True):
        candidates = [c["candidate"] for c in first(chunk, "zh_pinyin", top=300)["candidates"]]
        assert candidates.index(char) == index, (chunk, char)
    ranks = " ".join(f"{c}{i}" for c, i in pinyin[:11]) + ", then " + " ".join(
        f"{c}{i}" for c, i in pinyin[11:])
    assert ranks == "子0 曰1 學0 而0 時1 習0 之0 不0 亦12 說0 乎1, then 不0 亦12 樂0 乎1"
    assert f"The Pinyin: {ranks}." in flat()
    assert "zi3 yue1 xue2 er2 shi2 xi2 zhi1 bu2 yi4 shuo1 hu1 is 子曰學而時習之不亦說乎" in flat()
    assert "bu2 yi4 le4 hu1, 不亦樂乎" in flat()


def test_yi4_is_rank_12_of_215() -> None:
    candidates = ZhHomophoneEdge().backward("ㄧˋ")
    assert len(candidates) == 215 and candidates.index("亦") == 12
    assert "It is rank 12 of 215." in flat()


def test_the_ime_spells_shuo1_and_bu2() -> None:
    """說 is typed by its most frequent phrase-table reading, ㄕㄨㄛ; the
    classical ㄩㄝˋ (yue4) would list it at rank 1 of 64. 不亦 is spelled
    ㄅㄨˊ ㄧˋ in the phrase table (tone sandhi)."""
    rows = [line.split("\t") for line in
            (cc.ROOT / "tables" / "zh_phrases.tsv").read_text(encoding="utf-8").splitlines()]
    shuo = {reading: int(freq) for word, freq, reading in rows if word == "說"}
    assert shuo == {"ㄩㄝˋ": 141, "ㄕㄨㄟˋ": 1613, "ㄕㄨㄛ": 43458}
    assert zh_phrases().readings_by_word["說"] == readings_for_word("說") == ("ㄕㄨㄛ",)
    assert ZhHomophoneEdge().backward("ㄕㄨㄛ")[:1] == ("說",)
    assert len(ZhHomophoneEdge().backward("ㄕㄨㄛ")) == 3
    yue4 = ZhHomophoneEdge().backward("ㄩㄝˋ")
    assert len(yue4) == 64 and yue4.index("說") == 1
    assert readings_for_word("不亦") == ("ㄅㄨˊ", "ㄧˋ")
    assert readings_for_word("不亦樂乎") == ("ㄅㄨˊ", "ㄧˋ", "ㄌㄜˋ", "ㄏㄨ")
    text = flat()
    assert "說 is `shuo1`, rank 0 of 3." in text
    assert "`yue4` would list it at rank 1 of 64" in text
    assert "ranks 說 ㄕㄨㄛ (43,458) far above ㄩㄝˋ (141)" in text
    assert "The phrase table spells 不亦 ㄅㄨˊ ㄧˋ" in text


def test_the_digitless_middle_is_neither_pinyin_nor_daqian() -> None:
    """17 keys, no digit; at the `2` only `bu2` is a Pinyin syllable; on
    Dàqiān `d` types only the bare letter ㄎ, no longer prefix is a
    syllable, and no cut of the run types only characters."""
    start = CIPHERTEXT.index(MIDDLE)
    assert CIPHERTEXT[start - 3 : start] == "hu1" and len(MIDDLE) == 17
    assert not any(c.isdigit() for c in MIDDLE)
    after = CIPHERTEXT[start:]
    two = after.index("2")
    endings = [after[two - n : two + 1] for n in range(1, two + 1)]
    assert [e for e in endings if first(e, "zh_pinyin")["well_formed"]] == ["bu2"]
    assert not first(MIDDLE, "zh_pinyin")["well_formed"]
    assert first("d", "zh_daqian", top=10)["candidates"] == [{"rank": 0, "candidate": "ㄎ"}]
    assert not [n for n in range(2, len(MIDDLE) + 1) if first(MIDDLE[:n], "zh_daqian")["well_formed"]]
    assert cc.character_cuts(MIDDLE) == []
    text = flat()
    assert "17 keys with no digit: `dblheuwkdnjsqkdfo`" in text
    assert "at the `2` only `bu2` is a syllable (`obu2` is not)" in text
    assert "`d` alone types only the bare phonetic letter ㄎ" in text


# ============================================ step 2: the crib

def test_the_recitation_and_its_hole() -> None:
    """유붕자원방래 is the line's primary readings (no word readings), typed
    `db qnd wk dnjs qkd fo`; the ciphertext differs only by `lheu` for
    `qnd`; a 2-set IME prints the recitation with the hole."""
    readings = ko_hanja_readings()
    line = "有朋自遠方來"
    assert "".join(readings.primary_by_char[c] for c in line) == "유붕자원방래"
    assert not [w for w in ("有朋自遠方來", "有朋", "遠方", "自遠方來") if w in readings.reading_by_word]
    assert readings.reading(line) == "유붕자원방래"
    keys = [keys_for_unit(s) for s in "유붕자원방래"]
    assert keys == ["db", "qnd", "wk", "dnjs", "qkd", "fo"]
    assert MIDDLE == "".join(keys).replace("qnd", "lheu")
    assert cc.two_set_ime("".join(keys)) == "유붕자원방래"
    assert cc.two_set_ime(MIDDLE) == "유ㅣㅗ뎌자원방래"
    text = flat()
    assert "that is `db qnd wk dnjs qkd fo`" in text
    assert "The ciphertext has `db lheu wk dnjs qkd fo` instead." in text
    assert "\n    유ㅣㅗ뎌자원방래\n" in doc()


# ============================================ step 3: the word from farther away

def test_lheu_reads_as_a_word_on_one_layout_only() -> None:
    """The solve path describes the seven layouts of v2.0 (docs/10 §1.9)."""
    results = {
        s["surface"]: s for layout in V2_LAYOUTS
        for s in lookup(["lheu"], layout)["chunks"][0]["surfaces"]
    }
    formed = {name: entry["reading"] for name, entry in results.items() if entry["well_formed"]}
    assert formed == {"(es, es_accent)": "lheu", "(en, en_identity)": "lheu",
                      "(ru, ru_jcuken)": "друг"}
    assert "'ㄠㄘㄍㄧ', which is not a syllable" in results["(zh, zh_daqian)"]["error"]
    assert "tone digit" in results["(zh, zh_pinyin)"]["error"]
    assert "unparseable romaji" in results["(ja, ja_romaji)"]["error"]
    assert cc.two_set_ime("lheu") == "ㅣㅗ뎌"
    for table in (cedict(), jmdict(), kengdic(), ru_en(), es_en()):
        assert "lheu" not in table.candidates_by_en
    assert "lheu" not in es_en().translations_by_es
    text = flat()
    assert "Dàqiān reads it as ㄠㄘㄍㄧ, which is not a syllable." in text
    assert "only the lone vowels ㅣ ㅗ and then 뎌" in text
    assert "no dictionary in `tables/` lists `lheu`, in English or in Spanish" in text


def test_the_friend_is_sitting_in_the_jcuken_reading() -> None:
    letter_by_key = {k: letter for letter, k in ru_jcuken().keys_by_letter.items()}
    reading = "".join(letter_by_key[k] for k in MIDDLE)
    assert reading == "видругцлвтоыйлващ" and "друг" in reading
    assert f"sitting in it: {reading}." in flat()
    assert "It is the second word of #4" in flat()
    four = cc.read(cc.puzzle_dir("challenge-04"), "ciphertext.txt")
    assert four.startswith("ghbdtnlheu")


def test_the_friend_chain_and_its_records() -> None:
    """Decode side: друг -> 'friend' (its first rus-eng translation) -> 朋,
    CC-CEDICT candidate 4 of 94; encode side: 'friend' is 朋's only gloss
    and друг the first rus-eng headword for it; hanja.txt: 朋 0 under 붕,
    '벗 붕'."""
    assert cedict().glosses_by_trad["朋"] == ("friend",)
    friends = cedict().candidates_by_en["friend"]
    assert len(friends) == 94 and friends[:5] == ("友", "朋友", "故", "友人", "朋")
    assert ru_en().translations_by_ru["друг"] == ("friend", "mate")
    assert ru_en().candidates_by_en["friend"] == ("друг", "знакомый", "френд", "товарка", "лазарёк")
    word = cc.load_key(PUZZLE)["segments"][2]["words"][0]
    assert word == {"units": [{"len": 4}],
                    "translations": [{"tier": 1, "index": 4}, {"tier": 1, "index": 0}]}
    assert ko_hanja().candidates_by_syllable["붕"].index("朋") == 0
    assert ko_hanja().gloss_by_pair[("붕", "朋")] == "벗 붕"
    text = flat()
    assert "CC-CEDICT glosses 朋 as 'friend', its only gloss." in text
    assert "candidate 4 of CC-CEDICT's 94 for 'friend' (友 朋友 故 友人 朋 …)" in text
    assert "(друг, знакомый, френд, товарка, лазарёк)" in text
    assert "friend and mate" in text and "벗 붕" in text


# ============================================ step 4: candidates

def test_the_hanja_ranks() -> None:
    hanja = ko_hanja().candidates_by_syllable
    got = [(char, chunk, unit["homophone_index"]) for char, seg, unit, chunk in picks()
           if seg["layout"] == "ko_dubeolsik"]
    assert got == [("有", "db", 0), ("自", "wk", 1), ("遠", "dnjs", 2), ("方", "qkd", 0),
                   ("來", "fo", 0)]
    for char, chunk, index in got:
        syllable = first(chunk, "ko_dubeolsik", language="zh")["reading"]
        assert hanja[syllable].index(char) == index
    assert hanja["자"][0] == "子"
    assert [len(hanja[s]) for s in "유자원방래"] == [289, 191, 139, 134, 44]
    assert ("有 is 0 under 유, 自 1 under 자 (0 is 子), 遠 2 under 원, 方 0 under 방, "
            "and 來 0 under 래.") in flat()


def test_lai_is_locked_to_rae() -> None:
    """The ladder's lock: 來 is typed 래 `fo` (its primary reading). hanja.txt
    also lists it under 내 (rank 1 of 39), typed `so`, which would break the
    recitation 유붕자원방래. 來 has no word reading, so South-Korean
    initial-sound orthography (applied to baked word readings) never
    touches it."""
    readings = ko_hanja_readings()
    assert readings.primary_by_char["來"] == "래" and readings.reading("來") == "래"
    assert "來" not in readings.reading_by_word
    hanja = ko_hanja().candidates_by_syllable
    assert hanja["래"].index("來") == 0
    assert hanja["내"].index("來") == 1 and len(hanja["내"]) == 39
    assert keys_for_unit("래") == "fo" and keys_for_unit("내") == "so"
    lai = [(unit, chunk) for char, _seg, unit, chunk in picks() if char == "來"]
    assert lai == [({"len": 2, "homophone_index": 0}, "fo")]
    alone = encode("來", source_language="zh", segments=[
        {"length": 1, "route": "zh", "layout": "ko_dubeolsik", "selector_mode": "keyed"}])
    assert alone.ciphertext == "fo"
    assert "lists it under 내 (rank 1 of 39), which would be typed `so`" in flat()


def test_yuanfang_has_no_word_reading() -> None:
    readings = ko_hanja_readings()
    assert "遠方" not in readings.reading_by_word and readings.reading("遠方") == "원방"
    assert "遠方 has no word reading of its own" in flat()


def test_analyze_and_lookup_agree_on_every_unit() -> None:
    key = cc.load_key(PUZZLE)
    counts = [c for s in analyze(key, CIPHERTEXT)["segments"] for c in s["unit_candidate_counts"]]
    assert counts == [26, 5, 16, 28, 32, 57, 52, 2, 215, 3, 46, 289, 1, 191, 139, 134, 44,
                      2, 215, 31, 46]
    for (segment, _word, _unit, chunk), count in zip(cc.keyed_units(CIPHERTEXT, key), counts, strict=True):
        entry = first(chunk, segment["layout"], language=segment["language"])
        assert entry["well_formed"] and entry["public_size"] == count, chunk
    assert "one forced unit (the Russian word)" in flat()


# ============================================ fairness

def test_fairness_rank_claims() -> None:
    """Every hanja pick is rank 2 or better; every Pinyin pick rank 1 or
    better except 亦 (12 of 215)."""
    hanja = [unit["homophone_index"] for _c, seg, unit, _k in picks() if seg["layout"] == "ko_dubeolsik"]
    assert max(hanja) == 2
    deep = {(c, unit["homophone_index"]) for c, seg, unit, _k in picks()
            if seg["layout"] == "zh_pinyin" and unit["homophone_index"] > 1}
    assert deep == {("亦", 12)}
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    folded = " ".join(fairness.split())
    assert "Every hanja pick is rank 2 or better." in folded
    assert "Every Pinyin pick is rank 1 or better except 亦 (12 of 215)" in folded


def test_fairness_cites_exactly_the_tables_the_key_reads() -> None:
    key = cc.load_key(PUZZLE)
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    item3 = re.search(r"^3\. (.*?)(?=^4\. )", fairness, re.MULTILINE | re.DOTALL)
    assert item3
    declared = cc.declared_tables(key)
    assert declared == {"zh_pinyin.tsv", "zh_chars.tsv", "zh_phrases.tsv", "ko_dubeolsik.tsv",
                        "ko_hanja.tsv", "ko_hanja_readings.tsv", "ru_jcuken.tsv",
                        "zh_en_cedict.tsv", "ru_en_freedict.tsv"}
    assert cc.cited_tables(item3.group(1)) == declared
    versions = (cc.ROOT / "tables" / "VERSIONS.md").read_text(encoding="utf-8")
    assert all(f"- {name}: " in versions for name in declared)
    assert "release: 2025.11.23" in versions  # rus-eng: the primary release, no fallback


# ================================================ playtest (M11)

def test_the_playtest_is_recorded() -> None:
    """The blind solver found the README's pointer to #4 too revealing; it
    was removed, and the fairness answer says `lheu` is now the solver's own
    step, which #4's plaintext (друг) and the hint still support."""
    assert "друг" in cc.read(cc.puzzle_dir("challenge-04"), "plaintext.txt").split()
    playtest = " ".join(cc.section(doc(), "Playtest").split())
    assert playtest.startswith("Blind-solved on 2026-09-24 by an independent solver")
    assert "matched `plaintext.txt` exactly" in playtest
    assert "That line was removed" in playtest and "was not re-minted" in playtest
    assert "The page does not point at #4" in flat()
