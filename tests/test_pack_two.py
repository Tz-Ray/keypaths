"""Pack II (docs/10 §10 M18): every shipped challenge 07–12 passes the
shared checks, whatever its own tests/test_challengeNN.py adds.

- The golden triple: decode gives the plaintext, leakage < 0.05, the key
  names an accepted edition, and `pack(key)` is its `kp1.jsonl` line.
- `hints.json`: exactly three hints (`challenge_checks.hints_problems`),
  none of which leaks a 07–12 answer by `scripts/check_spoilers.py`.
- The public page: docs/08 §10's items and the answer line, true of the
  plaintext (`readme_problems`).
- The site: every list a solve path shows comes from rows the public site
  ships (`site_rows_problems`; skipped without the site clone).
- The solve path: docs/10 §3.3 over every `$ keypath` line, and every
  block run for real (`solve_path_problems`, `run_every_shown`); the part
  the public site copies gives away no other challenge's answer; the
  setter's sections of docs/08 §10, in order, with one encode command
  that re-mints the key, and a fairness answer citing exactly the tables
  the key reads.

Each of those tests walks the folders that exist, so a challenge is
checked from the commit that adds it. The M18 acceptance tests at the end
are about the whole pack: it is 07–12, ending in the meta, minted on the
v2.5 edition; it covers the seven layouts docs/10 names, with a Greek
hop and only en→X hops; every pun stretch its solve paths record
reads on both layouts it names; each Playtest section records its
blind run as it happened; and 09's hints are the ladder its playtest set.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

import challenge_checks as cc
import site_parity as sp
from keypath import registry
from keypath.analyze import analyze
from keypath.editions import known_editions
from keypath.keycodec import pack
from keypath.walk import decode
from v2_snapshot import V2_CHALLENGES

FOLDERS = cc.pack_two_folders()
# docs/10 §10 M18 "Accept when": the layouts the pack must cover
PACK_TWO_LAYOUTS = ("zh_cangjie", "zh_quick", "vi_telex", "zh_eten", "ja_kana", "zh_jyutping",
                    "el_greek")
SETTER_SECTIONS = ("Leakage", "How it was minted", "Fairness checklist (docs/03 §5), answered",
                   "Playtest")


def solve_path(puzzle: Path) -> str:
    return cc.read(puzzle, "solve-path.md")


def test_pack_two_is_numbered_on_from_07() -> None:
    numbers = [int(folder.name.removeprefix("challenge-")) for folder in FOLDERS]
    assert numbers == list(range(7, 7 + len(numbers)))
    # pack I is the v2.0 snapshot the v2.0-era tests read (docs/10 §1.9)
    shipped = sorted(folder.name for folder in (cc.ROOT / "puzzles").glob("challenge-*"))
    assert tuple(shipped[: len(V2_CHALLENGES)]) == V2_CHALLENGES
    assert shipped[len(V2_CHALLENGES):] == [folder.name for folder in FOLDERS]


def test_the_golden_triple() -> None:
    for puzzle in FOLDERS:
        key, ciphertext = cc.load_key(puzzle), cc.read(puzzle, "ciphertext.txt")
        plaintext = cc.read(puzzle, "plaintext.txt")
        assert decode(ciphertext, key) == plaintext, puzzle.name
        assert analyze(key, ciphertext)["leakage"] < 0.05, puzzle.name
        assert key["tables_sha256"] in known_editions(), puzzle.name
        assert pack(key) == cc.kp1_line(puzzle), puzzle.name


def test_three_hints_that_give_nothing_away() -> None:
    for puzzle in FOLDERS:
        hints = cc.load_hints(puzzle)
        assert len(hints) == cc.HINT_COUNT
        for hint in hints:
            assert cc.spoiler_leaks(hint) == [], (puzzle.name, hint)
        # docs/08 §10: the README's spoiler list names the file
        spoilers = cc.read(puzzle, "README.md").split("Spoilers", 1)[-1]
        assert "`hints.json`" in spoilers, puzzle.name


def test_the_public_page() -> None:
    for puzzle in FOLDERS:
        assert cc.readme_problems(puzzle) == [], puzzle.name


def test_every_solve_path_command_is_shell_safe_and_real(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for puzzle in FOLDERS:
        doc = solve_path(puzzle)
        assert cc.solve_path_problems(doc) == [], puzzle.name
        assert cc.run_every_shown(doc, puzzle, tmp_path / puzzle.name, capsys, monkeypatch) >= 1


def test_every_list_a_solve_path_shows_comes_from_rows_the_site_ships() -> None:
    """docs/10 §10 M18: every lookup, type, keyboard picture and playground
    encode a solve path shows is one the public site answers the same way,
    from the rows it ships (tests/site_parity.py; skipped without the site
    clone, as on CI)."""
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    for puzzle in FOLDERS:
        assert cc.site_rows_problems(solve_path(puzzle), puzzle) == [], puzzle.name


def test_the_published_steps_spoil_no_other_challenge() -> None:
    """The site copies a solve path up to its setter's notes and shows it
    once the challenge is solved; it must not give away another answer."""
    spoilers = cc.check_spoilers()
    plaintexts = spoilers.load_plaintexts(cc.ROOT, None)
    allow = spoilers.normalized_allowlist(spoilers.read_allowlist(spoilers.ALLOWLIST))
    for puzzle in FOLDERS:
        others = [p for p in plaintexts if p.label != puzzle.name]
        published = cc.published_solve_path(solve_path(puzzle))
        assert spoilers.find_leaks(published, others, allow) == [], puzzle.name


def test_the_setter_sections(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for puzzle in FOLDERS:
        doc = solve_path(puzzle)
        headings = re.findall(r"^## (.+)$", doc, re.MULTILINE)
        setter = [h for h in headings if h in SETTER_SECTIONS]
        assert setter == list(SETTER_SECTIONS), puzzle.name
        assert headings[-len(SETTER_SECTIONS):] == list(SETTER_SECTIONS), puzzle.name
        # the one encode command that re-mints the key (docs/07 §1.9)
        argv = cc.recorded_encode(cc.section(doc, "How it was minted"))
        work = tmp_path / puzzle.name
        out = cc.run_shown(argv, puzzle, work, capsys, monkeypatch)
        assert out.splitlines()[0] == cc.read(puzzle, "ciphertext.txt"), puzzle.name
        minted = json.loads((work / cc.option(argv, "--out")).read_text(encoding="utf-8"))
        assert cc.without_edition(minted) == cc.without_edition(cc.load_key(puzzle))
        # fairness question 3 cites exactly the tables the key reads
        fairness = cc.section(doc, "Fairness checklist (docs/03 §5), answered")
        item3 = re.search(r"^3\. (.*?)(?=^4\. )", fairness, re.MULTILINE | re.DOTALL)
        assert item3, puzzle.name
        assert cc.cited_tables(item3.group(1)) == cc.declared_tables(cc.load_key(puzzle))


# ================================================ M18 acceptance, pack-wide

def test_the_pack_is_07_to_12_ending_in_the_meta() -> None:
    """docs/10 §10 M18: challenges 07–11 and the meta 12, on the ladder the
    design set (docs/design/m18-pack.md)."""
    assert [folder.name for folder in FOLDERS] == [f"challenge-{n:02d}" for n in range(7, 13)]
    levels = [re.findall(r"^Difficulty: (\w+)\.$", cc.read(folder, "README.md"), re.MULTILINE)
              for folder in FOLDERS]
    assert levels == [["easy"], ["medium"], ["medium"], ["hard"], ["expert"], ["meta"]]


def test_minted_on_the_v2_5_edition() -> None:
    """docs/10 §10 M18: "No new tables (the v2.5 edition)": every key of
    07–12 names the edition frozen at v2.5."""
    edition = hashlib.sha256((cc.ROOT / "tables" / "editions" / "v2.5.md").read_bytes()).hexdigest()
    for puzzle in FOLDERS:
        assert cc.load_key(puzzle)["tables_sha256"] == edition, puzzle.name


def test_the_pack_covers_the_new_layouts_and_a_greek_hop() -> None:
    """docs/10 §10 M18 "Accept when": across the pack the layouts cover
    zh_cangjie, zh_quick, vi_telex, zh_eten, ja_kana, zh_jyutping and
    el_greek with at least one el hop. Every step must be checkable on the
    public site, so no key has a Japanese source or a native Japanese
    segment, and every hop is en→X (the playground's English rows): no
    el→X route, no zh→en or ja→en."""
    segments = [(puzzle.name, key["source_language"], segment)
                for puzzle in FOLDERS for key in [cc.load_key(puzzle)]
                for segment in key["segments"]]
    assert set(PACK_TWO_LAYOUTS) <= {segment["layout"] for _name, _source, segment in segments}
    hops: list[str] = []
    for name, source, segment in segments:
        assert source != "ja", name
        route_hops = [step.removeprefix(registry.HOP_PREFIX)
                      for step in registry.split_route(segment["route"])[0]]
        assert segment["language"] != "ja" or route_hops, (name, "a native Japanese segment")
        assert all(hop.startswith("en>") for hop in route_hops), (name, route_hops)
        hops.extend(route_hops)
    assert "en>el" in hops


def test_every_pun_stretch_reads_on_both_layouts_it_names() -> None:
    """docs/10 §10 M18: "every pun stretch is proven well-formed on both
    named layouts with each reading recorded". Each solve path's aha
    either says that no stretch reads two ways, or lists its puns under
    "Both readings, recorded:", each item naming a stretch of the
    ciphertext first and the two layouts whose readings it records, in
    backticks (an item that names no layout says how the neighbours
    settle it). Every such stretch has a cut into well-formed units on
    both layouts; each challenge's own tests check the readings."""
    registered = set(registry.registered_layouts())
    items = 0
    for puzzle in FOLDERS:
        aha = cc.section(solve_path(puzzle), "The aha")
        ciphertext = cc.read(puzzle, "ciphertext.txt")
        listed = re.search(r"^Both readings, recorded:\n\n(.*?)(?=\n\n(?!  )|\Z)", aha,
                           re.MULTILINE | re.DOTALL)
        if listed is None:
            assert re.search(r"\bNo stretch\b[^.]*\breads two ways", aha), puzzle.name
            continue
        for item in re.split(r"^- ", listed.group(1), flags=re.MULTILINE)[1:]:
            spans = re.findall(r"`([^`]+)`", item)
            layouts = list(dict.fromkeys(span for span in spans if span in registered))
            if not layouts:
                continue
            stretch = spans[0]
            assert len(layouts) == 2 and stretch not in registered, (puzzle.name, item)
            assert stretch in ciphertext, (puzzle.name, stretch)
            for layout in layouts:
                assert any(cc.cuts_by_units(surface.language, layout, stretch)
                           for surface in registry.surfaces_with_layout(layout)), (
                    puzzle.name, stretch, layout)
            items += 1
    assert items >= 8


# ================================================ M18 blind playtests (run 3)

PLAYTEST_OPENING = "Blind playtest on 2026-09-30, completed on the third run that day."
# What every record states (docs/10 §10 M18 "Playtests", the M11 protocol):
# who the solver was and what it had, what it read, the hints it used and
# whether it solved. The records are of the third run, the first to
# complete.
PLAYTEST_FACTS = ("The solver was an AI agent (Opus 5.5, in a fresh session)",
                  "the site's own engine", "no key, no KeyPath CLI, no git and no repository",
                  "The orchestrator compared each answer with `plaintext.txt`",
                  "each only after an answer that was not yet right")
# One sentence on the two earlier runs, both refused by the model service
EARLIER_RUNS = ("The two earlier runs that day were refused by the model service before they "
                "completed.")
SOLVED_NO_HINT = "Solved exactly at the first answer, with no hint."
UNCHANGED = ("Nothing in the run points at a fairness problem, so the hints, the page and the "
             "key are unchanged.")
# What each solver read of the published solutions (12: #11 withheld)
READ = {"challenge-07": "It read the solution of #1 only.",
        "challenge-08": "It read no published solution.",
        "challenge-09": "It read the solution of #1 only.",
        "challenge-10": "It read the opening lines of the solution of #9 only.",
        "challenge-11": "It read the solution of #10 only.",
        "challenge-12": "It read the solutions of #7 to #10 in full, not those of 01–06."}
# 09's hints after the playtest
NINE_HINTS = [
    "The keyboard of #1 reads the end of this line but not its start, and its Taipei twin ETen "
    "(倚天) the other way round. Compare the two keyboard pictures on the site.",
    "x03 comes four times in a row, and it reads on both keyboards. The one handover falls inside "
    "that run, not at its edge.",
    "Each keyboard keeps two of the four x03. On ETen they make a word meaning 'often'; on "
    "Dàqiān, one meaning 'lazily'.",
]


def test_the_playtest_records() -> None:
    """Each 07–12 Playtest section records the third run as it happened:
    five solved at the first answer with no hint, 09 at the second after
    hint 1 (its hints rewritten, re-tested, its framing line changed and a
    second re-test pending); 12 with #11 withheld,
    by the feeders and not by backsolving (docs/design/m18-pack.md). One
    sentence notes the two earlier runs."""
    records: dict[str, str] = {}
    for puzzle in FOLDERS:
        record = " ".join(cc.section(solve_path(puzzle), "Playtest").split())
        assert record.startswith(PLAYTEST_OPENING), puzzle.name
        for fact in PLAYTEST_FACTS:
            assert fact in record, (puzzle.name, fact)
        assert record.count(EARLIER_RUNS) == 1, puzzle.name
        assert READ[puzzle.name] in record, puzzle.name
        # the old records' open item is closed
        assert "not completed" not in record and "still owed" not in record, puzzle.name
        # the solutions it had stop before its own challenge (12: 01–10)
        last = min(int(puzzle.name[-2:]) - 1, 10)
        assert f"the published solutions of 01–{last:02d} " in record, puzzle.name
        # no record quotes its plaintext
        plain = cc.read(cc.puzzle_dir(puzzle.name), "plaintext.txt").strip()
        assert plain not in record, puzzle.name
        records[puzzle.name] = record
    assert sorted(records) == [f"challenge-{n:02d}" for n in range(7, 13)]
    # calibration: five of six with no hint, each with the hints unchanged
    for name, record in records.items():
        if name == "challenge-09":
            continue
        opening = record.removeprefix(PLAYTEST_OPENING).lstrip()
        assert opening.startswith(SOLVED_NO_HINT.removesuffix(".")), name
        assert record.endswith(UNCHANGED), name
    # 10 fell to recognising the couplet, which the record says
    assert "It recognised the couplet from the title, the card's 易經" in records["challenge-10"]
    assert "It never needed the chunk lookups or the deep Quick ranks." in records["challenge-10"]
    # 09: one wrong answer at the run's edge, then hint 1; the hints rewritten
    nine = records["challenge-09"]
    assert "Solved exactly at the second answer, after one wrong answer and hint 1." in nine
    assert "Its first answer gave all four `x03` to Dàqiān, the handover at the run's edge" in nine
    assert "Hint 1 told it nothing it had not found unaided" in nine
    assert "was clued only by hint 3" in nine
    # the re-test after the hint change: the same edge answer first, then
    # exact after "not right yet" and the new hint 1; the page's framing
    # line changed and a second re-test is owed
    assert "Re-test after the hint change: pending." not in nine
    assert ("Re-test after the hint change, on 2026-09-30: a fresh solver (an AI agent, Opus 5.5, "
            "the same harness as above) gave, with no hint, the same wrong first answer: all four "
            "`x03` on Dàqiān, the handover at the run's edge.") in nine
    assert "shown the new hint 1, it answered `plaintext.txt` exactly" in nine
    assert "The new hint 1 did not help; the \"not right\" signal did." in nine
    assert "Two of two blind solvers took the edge reading first" in nine
    # the second re-test after the framing change: solved at the first answer, no hint
    assert "Second re-test after the framing change: pending." not in nine
    assert ("Second re-test after the framing change, on 2026-09-30: a fresh solver "
            "(an AI agent, Opus 5.5, the same harness, the new page) answered "
            "`plaintext.txt` exactly at its first answer, with no hint.") in nine
    assert "because the card says each keyboard typed one of its doubled words." in nine
    # 12: #11 withheld; solved by the feeders, #11's number by solving #11
    twelve = records["challenge-12"]
    assert "Solved exactly at the first answer, with no hint, by the feeders." in twelve
    assert "Feeder #11 was withheld" in twelve
    assert "found the fifth number by solving #11 itself from its page with the tools" in twelve
    assert "it did not open #11's solution" in twelve
    assert "It used the feeders and did not backsolve." in twelve
    for name, record in records.items():
        if name != "challenge-12":
            assert "withheld" not in record and "feeders" not in record, name


def test_the_09_hint_ladder_after_the_playtest() -> None:
    """09's hints are the three the playtest fix set, in order, and what
    they state holds: Dàqiān reads the end but not the start, ETen the
    other way round; x03 reads on both; the handover falls inside the
    run; the two words' meanings are CC-CEDICT's."""
    nine = cc.puzzle_dir("challenge-09")
    assert cc.load_hints(nine) == NINE_HINTS
    ciphertext = cc.read(nine, "ciphertext.txt")
    head, run, tail = ciphertext[:12], ciphertext[12:24], ciphertext[24:]
    assert run == "x03" * 4
    for layout, reads in (("zh_daqian", tail), ("zh_eten", head)):
        assert any(cc.cuts_by_units("zh", layout, reads)), layout
        assert cc.unit_list("zh", layout, "x03"), layout
    # the start has no Dàqiān cut into characters (only bare phonetic
    # letters), and ETen cannot type the end: it has no `6`
    assert cc.character_cuts(head) == []
    assert not any(cc.cuts_by_units("zh", "zh_eten", tail)) and tail.endswith("6")
    units = list(cc.keyed_units(ciphertext, cc.load_key(nine)))
    run_layouts = [seg["layout"] for seg, _w, _u, chunk in units if chunk == "x03"]
    assert run_layouts == ["zh_eten"] * 2 + ["zh_daqian"] * 2
    assert "often" in cc.cedict_glosses("往往")[0] and cc.cedict_glosses("懶") == ["lazy"]
