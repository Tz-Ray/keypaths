"""Golden triple for puzzles/challenge-08 ("A Question from Hanoi", one
Vietnamese sentence on vi_telex with an English idiom typed as toneless
syllables): locked, and every fact its solve path states is recomputed
from the tables and checked against the rows the public site ships
(docs/10 §10 M18).

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import itertools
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
from keypath.tables import vi_syllables
from keypath.walk import decode, encode

PUZZLE = cc.puzzle_dir("challenge-08")
CIPHERTEXT = "moojtnguwowfibajnhoritooiinthelongruncosnghixalafgif"
PLAINTEXT = "một người bạn hỏi tôi in the long run có nghĩa là gì"
HINT = "Typed in Hanoi with Telex: a question, and a borrowed phrase."
SEGMENTS: list[dict[str, Any]] = [
    {"length": 52, "route": "vi", "layout": "vi_telex", "selector_mode": "keyed", "hint": HINT},
]
# The design's kp1 string (docs/design/m18-pack.md, 08's facts).
KP1 = ("kp1.AQEFsjc5NcUGAQoAAj1UeXBlZCBpbiBIYW5vaSB3aXRoIFRlbGV4OiBhIHF1ZXN0aW9uLCBhbmQgYSBib3Jyb3dl"
       "ZCBwaHJhc2UuDQABCgABEAABCAABCAABCAABBAABBgABCAABBgABBgABDAABBgABBsxELA")
SHA256 = {
    "ciphertext.txt": "ee2215cbddc8e373e5651ba721fe173a9b5b121175caa8d831969f15e57f2678",
    "plaintext.txt": "27ec737da584f4c16fec23b974c38d98fc00fbd88297a5c2982c1e15deb5e862",
    "key.json": "31d03522c9e782b3fe038cda272dcf98adfa6acf96d972a5647a990018f4a557",
}
HINTS = [
    "Telex types Vietnamese with plain letters: aa is â, ee ê, oo ô, aw ă, ow ơ, uw ư, dd đ, and "
    "a tone letter (s f r x j) comes right after its vowel. The workbench reads any piece you cut "
    "on vi_telex, but here the longest piece is not always the right one.",
    "Four syllables in the middle carry no mark and no tone. Each one is a Vietnamese syllable, "
    "but together they only make sense in English.",
    "A friend wanted an English idiom explained. The last four syllables ask what it means, and "
    "neither cos nor gif is English here.",
]
UNITS = ["moojt", "nguwowfi", "bajn", "hori", "tooi", "in", "the", "long", "run", "cos",
         "nghixa", "laf", "gif"]
GREEDY = ["moojt", "nguwowfi", "bajnh", "ori", "tooi", "in", "the", "long", "run", "cosng",
          "hixa", "laf", "gif"]
# the two forks of the shortest cuts: (keys, syllables) each
FORK_1 = [(("bajn", "hori"), "bạn hỏi"), (("baj", "nhori"), "bạ nhỏi"), (("bajnh", "ori"), "bạnh ỏi")]
FORK_2 = [(("cos", "nghixa"), "có nghĩa"), (("cosn", "ghixa"), "cón ghĩa"),
          (("cosng", "hixa"), "cóng hĩa")]
SEAM = ["in", "the", "long", "run"]
TONE_KEYS = "sfrxj"


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat(text: str | None = None) -> str:
    """The solve path (or `text`) with line breaks folded."""
    return " ".join((doc() if text is None else text).split())


def telex(chunk: str) -> tuple[str, ...] | None:
    return cc.unit_list("vi", "vi_telex", chunk)


def english(chunk: str) -> tuple[str, ...] | None:
    return cc.unit_list("en", "en_identity", chunk)


def syllable(chunk: str) -> str:
    """The one syllable a well-formed Telex unit reads."""
    found = telex(chunk)
    assert found is not None and len(found) == 1, chunk
    return found[0]


# ================================================================ the triple

def test_triple_is_locked() -> None:
    assert read("ciphertext.txt") == CIPHERTEXT
    assert read("plaintext.txt") == PLAINTEXT
    assert decode(CIPHERTEXT, cc.load_key(PUZZLE)) == PLAINTEXT
    assert {name: cc.file_sha256(PUZZLE, name) for name in SHA256} == SHA256


def test_encoder_still_produces_the_shipped_triple() -> None:
    shipped = cc.load_key(PUZZLE)
    result = encode(PLAINTEXT, source_language="vi", segments=SEGMENTS)
    assert result.ciphertext == CIPHERTEXT
    assert cc.without_edition(result.key) == cc.without_edition(shipped)
    assert shipped["keypath"] == "1.1"
    assert shipped["tables_sha256"] in known_editions()


def test_the_recorded_minting_command_is_the_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = cc.recorded_encode(cc.section(doc(), "How it was minted"))
    assert cc.option(argv, "--source-lang") == "vi"
    assert json.loads(cc.option(argv, "--segments")) == SEGMENTS
    assert argv[-1] == PLAINTEXT
    out = cc.run_shown(argv, PUZZLE, tmp_path / "mint", capsys, monkeypatch)
    assert out == f"{CIPHERTEXT}\nleakage: 0.000\n"
    minted = json.loads((tmp_path / "mint" / cc.option(argv, "--out")).read_text(encoding="utf-8"))
    assert cc.without_edition(minted) == cc.without_edition(cc.load_key(PUZZLE))


def test_the_kp1_line() -> None:
    assert pack(cc.load_key(PUZZLE)) == cc.kp1_line(PUZZLE) == KP1


def test_the_three_hints() -> None:
    assert cc.load_hints(PUZZLE) == HINTS


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_commands(doc())
    assert [argv[0] for argv, _ in shown] == [
        "layouts", "lookup", "lookup", "lookup", "encode", "analyze", "encode"]
    assert cc.run_every_shown(doc(), PUZZLE, tmp_path, capsys, monkeypatch) == len(shown)
    lookups = [argv for argv, _ in shown if argv[0] == "lookup"]
    assert lookups[0][3:] == UNITS
    assert lookups[1][3:] == [k for fork in (FORK_1[1:], FORK_2[1:]) for (a, b), _ in fork
                              for k in (a, b)] + ["bajnho", "cosngh"]
    assert lookups[2][1:3] == ["--layout", "en_identity"] and lookups[2][3:] == SEAM + ["cos", "gif"]


# ================================================================ leakage

def test_leakage_is_zero_and_stated() -> None:
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    assert (report["leaked_chars"], report["plaintext_chars"], report["leakage"]) == (0, 52, 0.0)
    assert not [w for s in cc.load_key(PUZZLE)["segments"] for w in s["words"] if "literal" in w]
    assert "0/52 = 0.000." in cc.section(doc(), "Leakage")
    assert "vi" in registry.SPACED  # the joiner puts the spaces back (docs/10 §3.2)
    # every English word is a toneless syllable of G, so none is a literal
    grammar = vi_syllables().grammar
    assert all(word in grammar for word in SEAM)
    assert "Every English word is a toneless syllable of the grammar G" in flat()
    assert not set(CIPHERTEXT) & cc.HEREDOC_CHARACTERS


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith(f"# Challenge #8: A Question from Hanoi\n\n> {HINT}\n")
    assert cc.readme_ciphertext(readme) == CIPHERTEXT
    assert ("One Vietnamese sentence, but not every syllable in it is Vietnamese. Keep the "
            "borrowed phrase as it was typed: it is part of the answer.") in " ".join(readme.split())
    assert "\nOne keyboard.\n" in readme
    assert "\nDifficulty: medium.\n" in readme
    assert cc.readme_problems(PUZZLE) == []
    words = readme.replace(CIPHERTEXT, "")
    for spoiler in ("long run", "idiom", "có", "nghĩa"):
        assert spoiler not in words, spoiler


def test_the_answer_is_the_message_as_typed() -> None:
    """The idiom stays in the answer as typed: one
    script, no punctuation, no capitals; the key's source is vi and no word
    is translated."""
    assert cc.answer_line_problems(PUZZLE) == []
    key = cc.load_key(PUZZLE)
    assert key["source_language"] == "vi"
    assert [s["route"] for s in key["segments"]] == [["keystroke:vi_telex"]]
    assert "The answer keeps the idiom as it was typed, as the card says." in flat()


# ============================================ step 1: recognition

def test_the_stream_is_telex() -> None:
    assert len(CIPHERTEXT) == 52 and set(CIPHERTEXT) <= set(string.ascii_lowercase)
    pieces = re.findall(r"`([a-z]+)`", flat(cc.section(doc(), "Step 1 — Recognition")))
    assert pieces[:5] == ["a", "z", "oo", "uw", "ow"]
    for modified in ("oo", "uw", "ow"):
        assert modified in CIPHERTEXT, modified
    tones = pieces[5:]
    assert tones == ["moojt", "wowf", "baj", "hor", "cos", "hix", "laf", "gif"]
    for piece in tones:
        assert piece in CIPHERTEXT, piece
        # the tone key follows its vowel (and the vowel's modifier key)
        assert re.search(rf"[aeiouy][aeow]?[{TONE_KEYS}]", piece), piece
    assert "the tone letters `s f r x j` straight after vowels" in flat()


# ============================================ step 2: the cut

def test_the_thirteen_units_read_the_sentence() -> None:
    assert "".join(UNITS) == CIPHERTEXT
    assert [telex(unit) for unit in UNITS] == [(word,) for word in PLAINTEXT.split()]
    units = [chunk for _s, _w, _u, chunk in cc.keyed_units(CIPHERTEXT, cc.load_key(PUZZLE))]
    assert units == UNITS


def test_longest_first_misleads_twice() -> None:
    assert cc.greedy_cut("vi", "vi_telex", CIPHERTEXT) == GREEDY
    for chunk in ("bajnho", "bajnhor", "bajnhori", "cosngh"):
        assert telex(chunk) is None, chunk
    assert (telex("bajnh"), telex("ori"), telex("cosng"), telex("hixa")) == (
        ("bạnh",), ("ỏi",), ("cóng",), ("hĩa",))
    assert ("It cuts `bajnh ori` (bạnh ỏi) and `cosng hixa` (cóng hĩa), because `bajnho` and "
            "`cosngh` are not syllables") in flat()


def test_the_cut_counts_and_the_two_forks() -> None:
    by_units = cc.cuts_by_units("vi", "vi_telex", CIPHERTEXT)
    total = sum(by_units.values())
    assert total == 2_592 and min(by_units) == 13 and by_units[13] == 9
    # the 9 shortest cuts are exactly the two forks' 3 x 3 combinations
    head, tail = CIPHERTEXT.index("bajnhori"), CIPHERTEXT.index("cosnghixa")
    cuts = set()
    for (one, read1), (two, read2) in itertools.product(FORK_1, FORK_2):
        assert (" ".join(map(syllable, one)), " ".join(map(syllable, two))) == (read1, read2)
        cut = UNITS[:2] + list(one) + UNITS[4:9] + list(two) + UNITS[11:]
        assert "".join(cut) == CIPHERTEXT and len(cut) == 13
        assert all(telex(unit) is not None for unit in cut)
        cuts.add(tuple(cut))
    assert len(cuts) == 9 and head < tail
    text = flat()
    assert (f"The stream has {total:,} Telex cuts. The {by_units[13]} with the fewest syllables, "
            "13, come from two forks of three") in text
    for fork in (FORK_1, FORK_2):
        for keys, reading in fork:
            assert f"`{' '.join(keys)}` ({reading})" in text, keys


def test_no_vietnamese_glosses_in_the_tables() -> None:
    """vi is native-only: no hop reaches it or leaves it, so the Vietnamese
    glosses are the solver's own dictionary (or the setter's)."""
    assert registry.hop("vi", "en") is None and registry.hop("en", "vi") is None
    assert cc.declared_tables(cc.load_key(PUZZLE)) == {"vi_syllables.tsv", "vi_telex.tsv"}
    assert "KeyPath's tables hold no Vietnamese glosses" in flat()


# ============================================ step 3: the seam, both readings

def test_the_idiom_reads_on_both_layouts() -> None:
    """The pun stretch `inthelongrun`: well-formed on vi_telex as four
    toneless syllables and on en_identity as four English words, each reading
    recorded; it sits in the ciphertext as those four units of the key."""
    stretch = "".join(SEAM)
    assert stretch == "inthelongrun" and stretch in CIPHERTEXT
    readings = {"vi_telex": [telex(w) for w in SEAM], "en_identity": [english(w) for w in SEAM]}
    assert readings == {"vi_telex": [("in",), ("the",), ("long",), ("run",)],
                        "en_identity": [("in",), ("the",), ("long",), ("run",)]}
    assert UNITS[5:9] == SEAM
    assert ("`inthelongrun` reads on `vi_telex` as the four toneless syllables in, the, long and "
            "run, and on `en_identity` as the four English words") in flat()


def test_cos_and_gif_read_two_ways() -> None:
    assert (telex("cos"), english("cos")) == (("có",), ("cos",))
    assert (telex("gif"), english("gif")) == (("gì",), ("gif",))
    assert "`cos` reads có on `vi_telex`" in flat() and "`gif` reads gì on `vi_telex`" in flat()
    assert "the `s` after the `o` of `cos` is a tone key (có), and `gif` is gì" in flat()


# ============================================ step 5 and the site

def test_every_list_comes_from_rows_the_site_ships() -> None:
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    assert cc.site_rows_problems(doc(), PUZZLE) == []
    assert {"vi_telex", "en_identity"} <= set(sp.site_workbench_layouts())
    assert "vi_telex" in sp.site_playground_chips("vi")
    # the site's grammar, built from its own data, is the table's G
    assert sp.site_vi_grammar() == vi_syllables().grammar
    assert len(sp.site_vi_grammar()) == 111_003
    assert all(sp._vi_syllable("vi_telex", unit) == syllable(unit) for unit in UNITS + GREEDY)


def test_the_published_steps_say_nothing_of_the_meta() -> None:
    published = cc.published_solve_path(doc())
    assert "meta" not in published.lower()
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    assert "08's one number word is một = 1, the meta's second value" in flat(fairness)
