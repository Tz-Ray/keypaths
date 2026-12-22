"""Golden triple for puzzles/challenge-04 ("Mother Tongue", ru on
ru_jcuken with one word on zh_pinyin via ru>en>zh): locked, and every fact
its solve path states is recomputed from the tables.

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
from keypath.edges.zh_homophone import ZhHomophoneEdge
from keypath.editions import known_editions
from keypath.lookup import describe_layouts, lookup, render_layouts
from keypath.tables import cedict, ru_en, ru_jcuken
from keypath.walk import decode, encode
from v2_snapshot import V2_LAYOUTS

PUZZLE = cc.puzzle_dir("challenge-04")
CIPHERTEXT = "ghbdtnlheutlernt,tbpvjcrdsdctekdtperybuebcha2"
PLAINTEXT = "привет друг еду к тебе из москвы в сеул везу книгу и чай"
HINT = ("Открытка из Москвы, typed on a PC. Every word but one; that one insisted "
        "on being typed in its mother tongue.")
SEGMENTS = [
    {"length": 53, "route": "ru", "layout": "ru_jcuken", "selector_mode": "keyed", "hint": HINT},
    {"length": 3, "route": "zh", "layout": "zh_pinyin", "selector_mode": "keyed"},
]
SHA256 = {
    "ciphertext.txt": "d5f0c583002d605c8997fa5d58ed598f7e0614e63bac4d0ed8a58352843a5d29",
    "plaintext.txt": "bc89285b194b50b081735a0a6601962430545c03fd1d5faa4b481d9c36492cb7",
    "key.json": "aac9ed686e34266a6af8259b9ab51be68dd9ccbff725886fd26c4b763a6bf5fe",
}


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat() -> str:
    """The solve path with line breaks folded, for checking its sentences."""
    return " ".join(doc().split())


def jcuken(keys: str) -> str:
    """What ЙЦУКЕН types for `keys`, from ru_jcuken.tsv."""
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
    result = encode(PLAINTEXT, source_language="ru", segments=SEGMENTS)
    assert result.ciphertext == CIPHERTEXT
    assert cc.without_edition(result.key) == cc.without_edition(shipped)
    assert shipped["keypath"] == "1.1"
    assert shipped["tables_sha256"] in known_editions()
    assert decode(CIPHERTEXT, shipped) == PLAINTEXT


def test_the_recorded_minting_command_is_the_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = cc.recorded_encode(doc())
    assert cc.option(argv, "--source-lang") == "ru"
    assert json.loads(cc.option(argv, "--segments")) == SEGMENTS
    assert argv[-1] == PLAINTEXT
    out = cc.run_shown(argv, PUZZLE, tmp_path / "mint", capsys, monkeypatch)
    assert out == f"{CIPHERTEXT}\nleakage: 0.018\n"
    minted = json.loads((tmp_path / "mint" / cc.option(argv, "--out")).read_text(encoding="utf-8"))
    assert cc.without_edition(minted) == cc.without_edition(cc.load_key(PUZZLE))


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_commands(doc())
    assert [argv[0] for argv, _ in shown] == [
        "layouts", "lookup", "lookup", "lookup", "analyze", "encode"]
    for i, (argv, output) in enumerate(shown):
        assert cc.run_shown(argv, PUZZLE, tmp_path / f"cmd{i}", capsys, monkeypatch) == output, argv


def test_the_route_is_ru_en_zh_onto_pinyin() -> None:
    """[B]: a ru source, route zh on zh_pinyin, resolves through English."""
    key = cc.load_key(PUZZLE)
    assert [s["route"] for s in key["segments"]] == [
        ["keystroke:ru_jcuken"],
        ["translate:ru>en", "translate:en>zh", "homophone:zh", "keystroke:zh_pinyin"],
    ]
    assert registry.hop("ru", "en") is not None and registry.hop("en", "zh") is not None


# ================================================================ leakage

def test_leakage_is_the_one_boundary_space_and_stated() -> None:
    """06 §6 / 07 §10: leakage < 0.05 — 1/56, the space between и and чай,
    which crosses the segment boundary and so is a tier-3 literal."""
    key = cc.load_key(PUZZLE)
    result = encode(PLAINTEXT, source_language="ru", segments=SEGMENTS)
    report = analyze(key, CIPHERTEXT)
    assert result.leakage == report["leakage"] < 0.05
    leaked, chars = report["leaked_chars"], report["plaintext_chars"]
    assert (leaked, chars) == (1, 56)
    literals = [w["literal"] for s in key["segments"] for w in s["words"] if "literal" in w]
    assert literals == [{"tier": 3, "text": " "}]
    assert key["segments"][0]["words"][-1] == {"literal": {"tier": 3, "text": " "}}
    assert f"{leaked}/{chars} = {report['leakage']:.3f}" in cc.section(doc(), "Leakage")


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith("# Challenge #4: Mother Tongue\n")
    assert cc.readme_ciphertext(readme) == read("ciphertext.txt")
    assert f"\n> {HINT}\n" in readme
    assert [s["hint"] for s in cc.load_key(PUZZLE)["segments"] if "hint" in s] == [HINT]
    assert cc.PACK_LINE in " ".join(readme.split())
    assert "\nDifficulty: medium." in readme
    assert "`solve-path.md`" in readme and "чай" not in readme
    listing = cc.section((cc.ROOT / "README.md").read_text(encoding="utf-8"), "Try the sample challenges")
    assert "- [`puzzles/challenge-04/`](puzzles/challenge-04/) — *Mother Tongue.*" in listing


def test_the_ciphertext_needs_no_heredoc() -> None:
    """Shell: no 07 §7 heredoc character; the comma is the only
    punctuation key and the one digit is the Pinyin tone."""
    assert not set(CIPHERTEXT) & cc.HEREDOC_CHARACTERS
    assert {c for c in CIPHERTEXT if not c.isalnum()} == {","}
    assert CIPHERTEXT.count(",") == 1 and [c for c in CIPHERTEXT if c.isdigit()] == ["2"]
    assert "none of the characters docs/07 §7 sends through a heredoc" in flat()


# ============================================ step 1: recognition

def test_the_pc_layout_the_opener_and_the_comma() -> None:
    info = registry.layout_info("ru_jcuken")
    assert info is not None and "PC layout" in info.title
    assert jcuken("ghbdtn") == "привет" and CIPHERTEXT.startswith("ghbdtn")
    assert ru_jcuken().keys_by_letter["б"] == ","
    text = flat()
    assert "`ghbdtn`" in text and "The one comma is a letter: on ЙЦУКЕН, `,` is б." in text


# ============================================ step 2: layout inversion

def test_key_by_key_until_the_digit() -> None:
    assert CIPHERTEXT[-1] == "2"
    reading = jcuken(CIPHERTEXT[:-1])
    assert reading == "приветдругедуктебеизмосквывсеулвезукнигуисрф"
    assert f"Key by key: {reading}, then `2`." in flat()
    surface = registry.surface("ru", "ru_jcuken")
    assert surface is not None and "2" not in surface.alphabet


def test_which_layouts_type_a_digit() -> None:
    """Four of the seven layouts have digits; Pinyin's units end in one.
    The solve path describes the seven layouts of v2.0 (docs/10 §1.9)."""
    with_digit = [
        layout for layout in V2_LAYOUTS
        if any("2" in s.alphabet for s in registry.surfaces_with_layout(layout))
    ]
    assert with_digit == ["zh_daqian", "zh_pinyin", "ja_romaji", "es_accent"]
    assert "every unit ends in a digit" in render_layouts(describe_layouts("zh_pinyin"))
    assert "Four of the seven layouts have a `2`" in flat()


def test_where_the_pinyin_tail_starts() -> None:
    """Read back from the digit: `a2`, `ha2`, `cha2` are syllables, `bcha2`
    is not; the Russian left before each is иср / ис / и."""
    report = lookup(["a2", "ha2", "cha2", "bcha2"], "zh_pinyin")
    formed = [chunk["surfaces"][0]["well_formed"] for chunk in report["chunks"]]
    assert formed == [True, True, True, False]
    assert [jcuken(k) for k in ("bch", "bc", "b")] == ["иср", "ис", "и"]
    assert CIPHERTEXT.endswith("bcha2")
    text = flat()
    for phrase in ("`…книгу иср` + `a2`", "`…книгу ис` + `ha2`", "`…книгу и` + `cha2`"):
        assert phrase in text


def test_the_other_digit_layouts_do_not_give_tea() -> None:
    """Dàqiān rejects `cha2`; ja_romaji reads ちゃ whose public selector 2
    picks 咤 (茶 would be `cha1`); es_accent reads `chà`."""
    daqian = lookup(["cha2"], "zh_daqian")["chunks"][0]["surfaces"][0]
    assert not daqian["well_formed"] and "'ㄏㄘㄇㄉ', which is not a syllable" in daqian["error"]
    ja = lookup(["cha2"], "ja_romaji")["chunks"][0]["surfaces"][0]
    assert ja["reading"] == "ちゃ" and ja["selected"] == 1
    assert [c["candidate"] for c in ja["candidates"]] == ["茶", "咤"]
    es = lookup(["cha2"], "es_accent")["chunks"][0]["surfaces"][0]
    assert es["well_formed"] and es["reading"] == "chà"
    text = flat()
    assert "Dàqiān rejects `cha2` (ㄏㄘㄇㄉ is no syllable)" in text
    assert "`chà`" in text and "`cha1`" in text


# ============================================ steps 3-4: candidates, coherence

def test_the_candidates_and_the_chain_back_to_russian() -> None:
    """cha2 -> 茶 (rank 2 of 23) -> 'tea' (茶's first CC-CEDICT gloss) ->
    чай (the first of the rus-eng headwords listing 'tea'), which is what
    the key records; and the encode side: 'tea' is чай's first
    translation and 茶 is CC-CEDICT's first candidate for 'tea'."""
    candidates = ZhHomophoneEdge().backward("ㄔㄚˊ")
    assert len(candidates) == 23 and candidates[:3] == ("查", "察", "茶")
    assert cedict().glosses_by_trad["茶"] == ("tea", "tea plant")
    assert cedict().candidates_by_en["tea"][0] == "茶"
    table = ru_en()
    assert table.candidates_by_en["tea"] == ("чай", "чаепитие", "чайный")
    assert table.translations_by_ru["чай"] == ("tea", "tea party", "tea plant", "five o'clock tea")
    zipf = [table.zipf_by_ru[w] for w in table.candidates_by_en["tea"]]
    assert zipf == sorted(zipf, reverse=True) and zipf[0] > zipf[1]
    word = cc.load_key(PUZZLE)["segments"][1]["words"][0]
    assert word == {
        "units": [{"len": 4, "homophone_index": 2}],
        "translations": [{"tier": 1, "index": 0}, {"tier": 1, "index": 0}],
    }
    text = flat()
    assert "`cha2` is ㄔㄚˊ (chá), with 23 candidates." in text
    assert "cha2 → 茶 (rank 2 of 23) → 'tea' (茶's first CC-CEDICT gloss) → чай" in text
    assert "(чай, чаепитие, чайный)" in text
    assert "tea, tea party, tea plant, five o'clock tea" in text


def test_analyze_and_lookup_agree_on_every_unit() -> None:
    key = cc.load_key(PUZZLE)
    counts = [c for s in analyze(key, CIPHERTEXT)["segments"] for c in s["unit_candidate_counts"]]
    assert counts == [1] * 12 + [23]
    for (segment, _word, _unit, chunk), count in zip(cc.keyed_units(CIPHERTEXT, key), counts, strict=True):
        entry = lookup([chunk], segment["layout"], language=segment["language"])
        first = entry["chunks"][0]["surfaces"][0]
        assert first["well_formed"] and first["public_size"] == count, chunk


def test_the_crib_for_later() -> None:
    assert jcuken("lheu") == "друг" and "lheu" in CIPHERTEXT
    assert "`lheu` = друг" in flat()


# ============================================ fairness

def test_fairness_cites_exactly_the_tables_the_key_reads() -> None:
    key = cc.load_key(PUZZLE)
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    item3 = re.search(r"^3\. (.*?)(?=^4\. )", fairness, re.MULTILINE | re.DOTALL)
    assert item3
    declared = cc.declared_tables(key)
    assert declared == {"ru_jcuken.tsv", "zh_pinyin.tsv", "zh_chars.tsv", "zh_phrases.tsv",
                        "zh_en_cedict.tsv", "ru_en_freedict.tsv"}
    assert cc.cited_tables(item3.group(1)) == declared
    versions = (cc.ROOT / "tables" / "VERSIONS.md").read_text(encoding="utf-8")
    assert all(f"- {name}: " in versions for name in declared)
    assert "release: 2025.11.23" in versions  # rus-eng: the primary release, no fallback


# ================================================ review + playtest (M11)

def test_no_other_layouts_public_reading_of_cha2_is_tea() -> None:
    """Fairness 2 once said "No other layout with a `2` yields tea", but
    ja_romaji lists 茶 'tea' at rank 0 for cha2; its inline 2 publicly
    selects 咤 (M11 review)."""
    ja = lookup(["cha2"], "ja_romaji", gloss=True)["chunks"][0]["surfaces"][0]
    assert ja["candidates"][0]["candidate"] == "茶" and ja["selected"] == 1
    assert ja["candidates"][1]["candidate"] == "咤"
    text = flat()
    assert "No other layout with a `2` yields tea." not in text
    assert ("No other layout's public reading of `cha2` is tea: ja_romaji lists 茶 at rank 0, "
            "but its inline `2` selects 咤") in text


def test_the_etymology_is_the_ultimate_origin() -> None:
    """чай comes from northern Chinese chá ultimately (often via Mongolian
    or Turkic/Persian), not as a direct borrowing (M11 review)."""
    text = flat()
    assert "Russian чай was borrowed from" not in text
    assert "Russian чай comes, ultimately, from northern Chinese chá, 茶" in text


def test_the_playtest_is_recorded() -> None:
    playtest = " ".join(cc.section(doc(), "Playtest").split())
    assert playtest.startswith("Blind-solved on 2026-09-24 by an independent solver")
    assert "matched `plaintext.txt` exactly" in playtest
    assert "The level, the hint and the key are unchanged." in playtest
