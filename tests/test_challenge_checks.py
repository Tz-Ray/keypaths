"""The shared challenge checks are as strict as the guide's (M11 review).

`run_shown` once discarded the CLI's exit status, so a solve-path block
whose command printed the shown text but failed would still have passed.
It now applies tests/test_setting_guide.py's rule: exit 0, or 1 only for a
lookup that reports an ill-formed chunk ("well-formed: no").
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from types import ModuleType

import pytest

import challenge_checks as cc

PUZZLE = cc.puzzle_dir("challenge-04")


def _fake_main(output: str, status: int):  # type: ignore[no-untyped-def]
    def fake(argv: list[str]) -> int:
        print(output, end="")
        return status
    return fake


@pytest.mark.parametrize(("output", "status", "accepted"), [
    ("ok\n", 0, True),
    ("x · well-formed: no\n", 1, True),
    ("ok\n", 1, False),                      # a failure that printed the shown text
    ("ok\n", 2, False),
    ("x · well-formed: no\n", 0, False),     # an ill-formed lookup must say so
])
def test_run_shown_checks_the_exit_status(
    output: str, status: int, accepted: bool, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cc, "main", _fake_main(output, status))
    if accepted:
        assert cc.run_shown(["lookup"], PUZZLE, tmp_path / "w", capsys, monkeypatch) == output
    else:
        with pytest.raises(AssertionError):
            cc.run_shown(["lookup"], PUZZLE, tmp_path / "w", capsys, monkeypatch)


def test_a_real_ill_formed_lookup_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """04's `lookup --layout ru_jcuken cha2` exits 1 and says why."""
    out = cc.run_shown(["lookup", "--layout", "ru_jcuken", "cha2"], PUZZLE, tmp_path / "w",
                       capsys, monkeypatch)
    assert "well-formed: no" in out


# ================================================ the answer line (playtest)

SCRIPTS = {"03": "HANGUL", "04": "CYRILLIC", "05": "CJK", "06": "CJK"}


@pytest.mark.parametrize("number", sorted(SCRIPTS))
def test_the_answer_line_is_on_the_page_and_true(number: str) -> None:
    """The blind solvers of 03-05 could not tell whether spacing,
    punctuation or the translated word's language counted. Each page now
    says how an answer is checked, and what it says holds for the
    plaintext: one script, no punctuation, no capitals, and a ciphertext
    with no spaces."""
    puzzle = cc.puzzle_dir(f"challenge-{number}")
    readme = " ".join(cc.read(puzzle, "README.md").split())
    assert cc.ANSWER_LINE in readme
    assert readme.index(cc.PACK_LINE) < readme.index(cc.ANSWER_LINE)
    plaintext = cc.read(puzzle, "plaintext.txt")
    assert " " not in cc.read(puzzle, "ciphertext.txt")
    letters = plaintext.replace(" ", "")
    assert not [c for c in letters if unicodedata.category(c).startswith("P")]
    assert letters == letters.lower()
    assert {unicodedata.name(c).split()[0] for c in letters} == {SCRIPTS[number]}


# ================================================ pack II (docs/10 §10 M18)
# The checks every challenge 07–12 must pass (tests/test_pack_two.py runs
# them over the shipped folders), shown here catching what they name on a
# synthetic page built from challenge 06's triple.

SOURCE = cc.puzzle_dir("challenge-06")
HINT = cc.load_key(SOURCE)["segments"][0]["hint"]
CIPHER, PLAIN = cc.read(SOURCE, "ciphertext.txt"), cc.read(SOURCE, "plaintext.txt")


def _page(ciphertext: str = CIPHER, hint: str = HINT, level: str = "easy") -> str:
    return (f"# Challenge #7: A Test Page\n\n> {hint}\n\nCiphertext:\n\n```\n{ciphertext}\n```\n\n"
            f"One line of framing.\n\nDifficulty: {level}.\n\n{cc.PACK_LINE}\n\n"
            "Checking an answer: the message is written in one language, with no\n"
            "punctuation or capital letters, and spaces are ignored, since the\n"
            "ciphertext carries none.\n\n"
            "- Spoilers: `solve-path.md` (intended solve path), `plaintext.txt`,\n"
            "  `key.json` (the author's key).\n")


def _puzzle(tmp_path: Path, readme: str | None = None, plaintext: str | None = None,
            ciphertext: str | None = None) -> Path:
    folder = tmp_path / "puzzles" / "challenge-07"
    folder.mkdir(parents=True)
    for name in cc.TRIPLE:
        (folder / name).write_bytes((SOURCE / name).read_bytes())
    (folder / "README.md").write_text(readme or _page(), encoding="utf-8")
    if plaintext is not None:
        (folder / "plaintext.txt").write_text(plaintext, encoding="utf-8")
    if ciphertext is not None:
        (folder / "ciphertext.txt").write_text(ciphertext, encoding="utf-8")
    return folder


def test_hints_json_is_exactly_three_hints_in_one_form() -> None:
    hints = ["First nudge.", "Second nudge, 日月.", "Third nudge."]
    good = cc.hints_json(hints)
    assert good == '[\n  "First nudge.",\n  "Second nudge, 日月.",\n  "Third nudge."\n]\n'
    assert cc.hints_problems(good) == []
    assert cc.hints_problems(cc.hints_json(hints[:2])) == ["2 hints, not 3"]
    assert cc.hints_problems(cc.hints_json([*hints, "Fourth."])) == ["4 hints, not 3"]
    assert cc.hints_problems(json.dumps(hints)) == ["not in hints_json's serialization"]
    assert cc.hints_problems(good.rstrip("\n")) == ["not in hints_json's serialization"]
    assert cc.hints_problems(cc.hints_json(["a", "a", "b"])) == ["two hints are the same"]
    assert cc.hints_problems(cc.hints_json(["a", " ", "b"])) == ["hint 2 is empty"]
    assert cc.hints_problems(cc.hints_json(["a", "b\nc", "d"])) == [
        "hint 2 has surrounding space or a line break"]
    assert cc.hints_problems(cc.hints_json(["a", "b", "tôi"])) == ["hint 3 is not NFC"]
    assert cc.hints_problems('{"hints": ["a", "b", "c"]}') == ["not a JSON array of strings"]
    assert cc.hints_problems("[1, 2, 3]") == ["not a JSON array of strings"]
    assert cc.hints_problems("")[0].startswith("not JSON")


def test_the_answer_line_rule_for_pack_two(tmp_path: Path) -> None:
    assert cc.answer_line_problems(_puzzle(tmp_path / "good")) == []
    cases = {
        "你好.": ["the plaintext has punctuation ['.']",
                 "the plaintext's scripts are ['CJK', 'FULL'], not CJK alone for zh"],
        "你 好": [],
        "你  好": ["the plaintext has spacing other than single spaces between words"],
        "你好\n": ["the plaintext has spacing other than single spaces between words"],
        "你好x": ["the plaintext's scripts are ['CJK', 'LATIN'], not CJK alone for zh"],
        "你好5": ["the plaintext's scripts are ['CJK', 'DIGIT'], not CJK alone for zh"],
    }
    for i, (plaintext, problems) in enumerate(cases.items()):
        assert cc.answer_line_problems(_puzzle(tmp_path / f"p{i}", plaintext=plaintext)) == \
            problems, plaintext
    latin = _puzzle(tmp_path / "latin", plaintext="Hello")
    assert "the plaintext has capital letters" in cc.answer_line_problems(latin)
    assert cc.answer_line_problems(_puzzle(tmp_path / "nfd", plaintext="你好é"))[0] == \
        "the plaintext is not NFC"
    spaced = CIPHER[:5] + " " + CIPHER[5:]
    assert cc.answer_line_problems(_puzzle(tmp_path / "space", ciphertext=spaced)) == [
        "the ciphertext holds whitespace"]
    no_line = _page().replace("Checking an answer", "Checking")
    assert cc.answer_line_problems(_puzzle(tmp_path / "none", readme=no_line)) == [
        "the page has no answer line"]
    swapped = _page().replace(cc.PACK_LINE, "") + cc.PACK_LINE + "\n"
    assert cc.answer_line_problems(_puzzle(tmp_path / "order", readme=swapped)) == [
        "the pack line does not come before the answer line"]


def test_the_public_page_for_pack_two(tmp_path: Path) -> None:
    assert cc.readme_problems(_puzzle(tmp_path / "good")) == []
    assert cc.readme_problems(_puzzle(tmp_path / "meta", readme=_page(level="meta"))) == []
    wrapped = _page().replace(f"> {HINT}", "> …несчастлива\n> по-своему.")
    assert HINT == "…несчастлива по-своему."
    assert cc.readme_problems(_puzzle(tmp_path / "wrapped", readme=wrapped)) == []
    cases = {
        "heading": (_page().replace("#7:", "#07:"), "no '# Challenge #7: Title' heading"),
        "hint": (_page(hint="Another hint."), "the blockquote ['Another hint.'] is not the "
                 f"key's one hint ['{HINT}']"),
        "cipher": (_page(ciphertext=CIPHER[:-1]),
                   "no 'Ciphertext:' block holding ciphertext.txt"),
        "level": (_page(level="tricky"), "Difficulty lines ['tricky'], not one of "
                  "('easy', 'medium', 'hard', 'expert', 'meta')"),
        "spoilers": (_page().replace("`key.json`", "key.json"),
                     "the spoiler list does not name `key.json`"),
    }
    for name, (readme, problem) in cases.items():
        assert cc.readme_problems(_puzzle(tmp_path / name, readme=readme)) == [problem], name


def test_solve_path_commands_meet_s3_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    good = ("Step one.\n\n```\n$ keypath decode --key key.json --ciphertext-file - <<'EOF'\n"
            f"{CIPHER}\nEOF\n{PLAIN}\n```\n\n```\n$ keypath lookup --layout zh_daqian 'su3'\n"
            + _lookup_su3() + "```\n")
    assert cc.solve_path_problems(good) == []
    assert cc.run_every_shown(good, SOURCE, tmp_path / "run", capsys, monkeypatch) == 2
    prose = good + "\nThen run\n$ keypath lookup --layout zh_daqian cl3\n"
    assert cc.solve_path_problems(prose) == [
        "3 `$ keypath` lines, but only 2 open a fenced block"]
    inside = "```\n$ keypath lookup --layout zh_daqian su3\nout\n$ keypath lookup x\n```\n"
    assert cc.solve_path_problems(inside) == [
        "2 `$ keypath` lines, but only 1 open a fenced block",
        "a command inside a block: $ keypath lookup x"]
    semicolon = "```\n$ keypath lookup --layout el_greek g;ata\nout\n```\n"
    problems = cc.solve_path_problems(semicolon)
    assert problems[0] == "`$ keypath lookup --layout el_greek g;ata`: (i) unquoted shell " \
                          "characters [';']"
    argument = "```\n$ keypath decode --key key.json 'g;ata'\nout\n```\n"
    assert cc.solve_path_problems(argument) == [
        "a shell-set ciphertext as an argument: ['decode', '--key', 'key.json', 'g;ata']"]
    wrong = good.replace(f"\n{PLAIN}\n", f"\n{PLAIN[:-1]}\n")
    with pytest.raises(AssertionError):
        cc.run_every_shown(wrong, SOURCE, tmp_path / "wrong", capsys, monkeypatch)


def _lookup_su3() -> str:
    from keypath.cli import main
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["lookup", "--layout", "zh_daqian", "su3"]) == 0
    return out.getvalue()


def test_published_solve_path_and_kp1_line() -> None:
    doc = "# Solve\n\nSteps.\n\n## Leakage\n\nNotes.\n\n## Playtest\n\nMore.\n"
    assert cc.published_solve_path(doc) == "# Solve\n\nSteps.\n\n"
    with pytest.raises(AssertionError):
        cc.published_solve_path("# Solve\n\nSteps only.\n")
    from keypath.keycodec import pack
    for number in ("01", "06"):
        puzzle = cc.puzzle_dir(f"challenge-{number}")
        assert cc.kp1_line(puzzle) == pack(cc.load_key(puzzle))


# ============================== the site's rows for pack II (docs/10 §10 M18)

def _site() -> ModuleType:
    import site_parity as sp

    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    return sp


@pytest.mark.parametrize(("language", "layout", "chunks"), [
    # the M16 Jyutping goldens and a rejected unit of each kind
    ("zh", "zh_jyutping", ["nei5", "zung1", "jyu4", "ng5", "seng5", "3dq", "3", "abcdefg1"]),
    ("zh", "zh_pinyin", ["ni3", "hao3", "ng5", "a", "3"]),
    # dead keys: a vowel after them, else a rejection
    ("el", "el_greek", ["kalhm;era", "odow", "kaWiki", "pro:i;on", ";", "a;", "q"]),
])
def test_the_site_reads_the_workbench_chunks_as_the_cli_does(
    language: str, layout: str, chunks: list[str]
) -> None:
    sp = _site()
    for chunk in chunks:
        assert sp.site_candidates(language, layout, chunk) == cc.unit_list(language, layout, chunk), chunk


@pytest.mark.parametrize(("route", "layout", "word"), [
    ("el", "el_greek", "sea"), ("el", "el_greek", "friend"), ("el", "el_greek", "at"),
    ("zh", "zh_jyutping", "tea"), ("zh", "zh_daqian", "evening"), ("zh", "zh_eten", "evening"),
    ("ja", "ja_romaji", "water"), ("ja", "ja_kana", "water"), ("ja", "ja_kana", "tomorrow"),
])
def test_the_playground_rows_are_our_encoders(route: str, layout: str, word: str) -> None:
    """Shipped rows (el_greek, zh_jyutping, zh_daqian, ja_romaji) and the
    rows the page derives (zh_eten from Dàqiān, ja_kana from romaji)."""
    sp = _site()
    ours = cc.cli_en_row(route, layout, word)
    assert ours is not None
    assert sp.site_en_row(sp.site_id(route, layout), word) == ours


def test_playground_rows_problems_catches_what_the_site_cannot_show(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sp = _site()
    sea = cc.cli_en_row("el", "el_greek", "sea")
    assert sea is not None
    assert cc.playground_rows_problems("el", "el_greek", "sea sea", sea[3] * 2 + "\n") == []
    # a word outside the site's vocabulary, and a ciphertext the rows do not type
    outside = cc.playground_rows_problems("el", "el_greek", "sea zyzzyvas", sea[3] + "\n")
    assert outside == ["'zyzzyvas' is not in the site's vocabulary"]
    assert cc.playground_rows_problems("el", "el_greek", "sea", "x" + sea[3] + "\n") == [
        f"the site's rows type {sea[3]!r}, the block shows {'x' + sea[3]!r}"]
    # a site row that disagrees with our encoder (another rank)
    monkeypatch.setattr(sp, "site_en_row", lambda sid, word: [sea[0], 1, *sea[2:]])
    [problem] = cc.playground_rows_problems("el", "el_greek", "sea", sea[3] + "\n")
    assert problem.startswith("'sea' on el_greek: CLI row")
