"""README and docs/catalog-entry.md describe v3.0 truthfully
(docs/07 §10 M12, which created this file; docs/10 §10 M19 and §1.9).

- Every command in the README's and the catalog's ```bash blocks is run,
  in order, in one scratch directory per document, through the real CLI.
  The `# ` lines right under a command are exactly what it prints. A
  command shown without output carries a trailing `# gloss` instead:
  every backticked span of the gloss is in the real output, and every
  `rank:candidate` and candidate count it quotes outside backticks too.
  No other line of those blocks is a command, except the README's
  checkout/setup lines, and every command line is shell-safe by docs/10
  §3.3's two checks.
- The README intro, layouts, tools, public-site section, challenge
  ladder and license notes match the live registry, the CLI, the
  puzzles, docs/08 and tables/LICENSES.md.
- The catalog entry's ciphertext alphabet (the union and each layout's
  row) is the registry's, each row's gaps are measured over the units
  the tables define, each recognition telltale is checked against the
  tables, the worked examples are re-derived, and its data-source list
  matches tables/LICENSES.md.
- The README and the catalog link only this repository and the site's.
- The playtest claims match the solve paths.
"""
from __future__ import annotations

import functools
import importlib.util
import io
import re
import shlex
import string
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest

import challenge_checks as cc
from keypath import registry
from keypath.cli import main
from keypath.editions import edition_tables
from keypath.layouts import ko_dubeolsik as ko_layout
from keypath.layouts import zh_daqian as daqian_layout
from keypath.layouts import zh_pinyin as pinyin_layout
from keypath.layouts.ja_romaji import kana_to_romaji
from keypath.tables import (
    es_accent, ko_dubeolsik, ko_hanja, ru_jcuken, skk, tables_sha256, zh_chars, zh_daqian,
)
from keypath.tables import vi_telex as vi_telex_table
from keypath.tables import vi_vni as vi_vni_table
from keypath.tables import zh_eten as zh_eten_table
from keypath.walk import decode, encode

ROOT = cc.ROOT
README = ROOT / "README.md"
CATALOG = ROOT / "docs" / "catalog-entry.md"
LICENSES = ROOT / "tables" / "LICENSES.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def flat(text: str) -> str:
    return " ".join(text.split())


# ================================================ README: every command

SETUP_LINES = (
    "git clone https://github.com/Tz-Ray/keypaths.git",
    "cd keypaths",
    "python3.11 -m venv .venv",
    ".venv/bin/pip install -e . pytest==8.4.1",
    ".venv/bin/pytest -q",
)
PROGRAM = ".venv/bin/keypath "
CATALOG_PROGRAM = "keypath "  # the catalog is public: no checkout paths
HEREDOC = " <<'EOF'"


@dataclass(frozen=True)
class Shown:
    command: str
    argv: tuple[str, ...]
    stdin: str | None
    output: tuple[str, ...] | None  # None: no `# ` lines under the command
    gloss: str


def bash_blocks(doc: str) -> list[list[str]]:
    return [m.group(1).splitlines()
            for m in re.finditer(r"^```bash\n(.*?)^```$", doc, re.MULTILINE | re.DOTALL)]


def shown_commands(doc: str, program: str = PROGRAM,
                   setup: tuple[str, ...] = SETUP_LINES) -> list[Shown]:
    shown: list[Shown] = []
    for lines in bash_blocks(doc):
        i = 0
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            if line.startswith("#"):
                # a heading comment, never output: it follows a blank line
                assert i == 0 or not lines[i - 1].strip(), line
                i += 1
                continue
            if line.split("  #", 1)[0].rstrip() in setup:
                i += 1
                continue
            assert line.startswith(program), f"not a keypath command: {line!r}"
            command = line
            while command.endswith("\\"):
                i += 1
                command = command[:-1].rstrip() + " " + lines[i].strip()
            i += 1
            comment = re.search(r"\s+# ", command)
            code, gloss = (command[: comment.start()], command[comment.end():]) if comment \
                else (command, "")
            stdin = None
            if code.endswith(HEREDOC):
                code = code[: -len(HEREDOC)]
                body = []
                while lines[i] != "EOF":
                    body.append(lines[i])
                    i += 1
                i += 1
                stdin = "".join(f"{b}\n" for b in body)
            output: list[str] = []
            while i < len(lines) and lines[i].startswith("#"):
                output.append(lines[i][2:] if lines[i].startswith("# ") else lines[i][1:])
                i += 1
            argv = tuple(shlex.split(code)[1:])
            shown.append(Shown(command, argv, stdin, tuple(output) if output else None,
                               gloss.strip()))
    return shown


def test_the_readme_block_parser() -> None:
    doc = "\n".join([
        "```bash", "# heading", ".venv/bin/pytest -q          # suite",
        '.venv/bin/keypath encode --out k.json "x y"', "# out", "#", "# more", "",
        ".venv/bin/keypath decode --key k.json --ciphertext-file - <<'EOF'", "a;b", "EOF", "# x",
        ".venv/bin/keypath lookup --layout zh_pinyin \\", "  ni3   # the gloss: 0:你", "```",
    ])
    got = shown_commands(doc)
    assert [s.argv for s in got] == [
        ("encode", "--out", "k.json", "x y"),
        ("decode", "--key", "k.json", "--ciphertext-file", "-"),
        ("lookup", "--layout", "zh_pinyin", "ni3"),
    ]
    assert got[0].output == ("out", "", "more") and got[0].stdin is None
    assert got[1].stdin == "a;b\n" and got[1].output == ("x",)
    assert got[2].output is None and got[2].gloss == "the gloss: 0:你"
    with pytest.raises(AssertionError, match="not a keypath command"):
        shown_commands("```bash\nrm -rf build\n```")
    with pytest.raises(AssertionError):  # a comment right under a non-keypath line
        shown_commands("```bash\n.venv/bin/pytest -q\n# heading\n```")
    # the catalog's commands are bare `keypath …` lines, with no setup lines
    [bare] = shown_commands("```bash\nkeypath layouts zh_quick  # gloss\n```", CATALOG_PROGRAM, ())
    assert bare.argv == ("layouts", "zh_quick") and bare.gloss == "gloss"
    with pytest.raises(AssertionError, match="not a keypath command"):
        shown_commands("```bash\ncd keypath\n```", CATALOG_PROGRAM, ())


def gloss_problems(gloss: str, out: str) -> list[str]:
    """What a gloss quotes that the real output lacks: each backticked span
    must occur in the output; outside backticks, each `rank:candidate`
    token must, and each count ("of N", "N candidates") must be the
    output's `candidates: N`."""
    problems = [span for span in re.findall(r"`([^`]+)`", gloss) if span not in out]
    bare = re.sub(r"`[^`]+`", "", gloss)
    problems += [token for token in re.findall(r"\d+:[^\s,)]+", bare) if token not in out]
    for count in re.findall(r"(?:of (\d+)|(\d+) candidates?\b)", bare):
        n = count[0] or count[1]
        if not re.search(rf"candidates: {n}\b", out):
            problems.append(f"candidates: {n}")
    return problems


def test_gloss_problems() -> None:
    out = "x\n  candidates: 58\n  0:國 1:局\n41 of 43 keys differ\n"
    assert gloss_problems("0:國 1:局 of 58, ending `41 of 43 keys differ`", out) == []
    assert gloss_problems("ending `40 of 43 keys differ`", out) == ["40 of 43 keys differ"]
    assert gloss_problems("0:國 2:菊 of 59", out) == ["2:菊", "candidates: 59"]


def run_shown_commands(shown: list[Shown], tmp_path: Path, capsys: pytest.CaptureFixture[str],
                       monkeypatch: pytest.MonkeyPatch, program: str) -> None:
    """Run every shown command in order in `tmp_path`: each exits 0 with no
    stderr and prints exactly its `# ` lines, or what its gloss quotes;
    and each command line passes docs/10 §3.3's shell checks."""
    monkeypatch.chdir(tmp_path)
    for s in shown:
        code = re.split(r"\s+# ", s.command, maxsplit=1)[0].removeprefix(program)
        assert cc.shell_problems(code) == [], s.command
        stream = io.TextIOWrapper(io.BytesIO((s.stdin or "").encode("utf-8")), encoding="utf-8")
        monkeypatch.setattr(sys, "stdin", stream)
        capsys.readouterr()
        status = main(list(s.argv))
        captured = capsys.readouterr()
        assert status == 0 and captured.err == "", (s.command, status, captured.err)
        if s.output is not None:
            assert tuple(captured.out.splitlines()) == s.output, s.command
            continue
        assert s.gloss, f"no output and no gloss: {s.command}"
        assert gloss_problems(s.gloss, captured.out) == [], s.command


def test_every_readme_command_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = shown_commands(read(README))
    assert len(shown) >= 40
    run_shown_commands(shown, tmp_path, capsys, monkeypatch, PROGRAM)
    # `key unpack`'s gloss: it writes the packed key's JSON again, byte for byte
    unpack = [s for s in shown if s.argv[:2] == ("key", "unpack")]
    assert unpack and all("byte for byte" in s.gloss for s in unpack)
    for s in unpack:
        packed = next(p for p in shown if p.argv[:2] == ("key", "pack")
                      and p.output == (s.argv[2],))
        assert (tmp_path / s.argv[-1]).read_bytes() == (tmp_path / packed.argv[2]).read_bytes()
        assert f"writes {packed.argv[2]}'s JSON again, byte for byte" in s.gloss


def test_every_catalog_command_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """docs/10 §10 M19: the catalog's commands print what they show."""
    shown = shown_commands(read(CATALOG), CATALOG_PROGRAM, ())
    assert [s.argv[0] for s in shown] == ["encode", "type"]
    run_shown_commands(shown, tmp_path, capsys, monkeypatch, CATALOG_PROGRAM)


# ================================================ README: v3.0 prose

SITE = "https://tz-ray.github.io/keypath/"
REPO = "https://github.com/Tz-Ray/keypaths"
SITE_REPO = "https://github.com/Tz-Ray/keypath"
NUMBER_WORDS = {4: "four", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven",
                12: "twelve", 15: "fifteen", 16: "sixteen", 17: "seventeen"}


def test_readme_intro_describes_v3() -> None:
    """docs/10 §10 M19: the intro states the v3.0 scope from the live
    registry (8 languages, every registered layout) and names kp1, the
    v3 tools, the two packs and the public site."""
    readme = read(README)
    intro = readme[: readme.index("\n## Quickstart")]
    text = flat(intro)
    layouts = registry.registered_layouts()
    languages = list(registry.LANGUAGES)
    assert (len(languages), len(layouts)) == (8, 15)  # docs/10 §3.1 with VNI
    for layout in layouts:
        assert f"`{layout}`" in intro, layout
    assert (f"**v3.0 at a glance.** {NUMBER_WORDS[len(languages)].capitalize()} languages"
            in text)
    assert f"typed on {NUMBER_WORDS[len(layouts)]} keyboard layouts" in text
    for name in ("Chinese", "Japanese", "Korean", "Russian", "Spanish", "English", "Vietnamese",
                 "Greek"):
        assert name in text
    # English is the pivot: every hop has English on one side
    assert all("en" in pair for pair in registry.HOPS)
    assert "Translation goes through English, the pivot" in text
    assert "es → en → ru" in text and registry.hop("es", "en") and registry.hop("en", "ru")
    # docs/10 §1.9: the challenge count follows the pack as shipped (12 at M18)
    challenges = sorted(p.name for p in (ROOT / "puzzles").glob("challenge-*"))
    assert len(challenges) == 12
    assert (f"a pack of {PACK_SIZE_WORDS[len(challenges)]} challenges from entry level to "
            "expert, in two packs") in text
    assert "an offline browser demo that decodes challenges 01–06" in text  # docs/10 §1.6
    assert ("a hunter's toolkit (`keypath lookup`, `keypath type`, `keypath layouts`, "
            "`keypath trace`)") in text
    assert "compact `kp1` keys, one line each" in text
    assert "has a workbench for hand solving and `#walk` links" in text
    assert "[Design & analysis](#design--analysis)" in intro
    assert "[The public site](#the-public-site)" in intro and "\n## The public site\n" in readme
    design = cc.section(readme, "Design & analysis")
    for doc in ("docs/08-puzzle-setting-guide.md", "docs/09-analysis.md",
                "docs/07-extensions-spec.md", "docs/10-v3-spec.md", "docs/catalog-entry.md"):
        assert f"[`{doc}`]({doc})" in design and (ROOT / doc).exists()


def test_readme_layout_paragraph_dates_every_layout() -> None:
    """Each layout added after v1.0 is dated by the first edition that
    lists the table it types (zh_quick reads zh_cangjie.tsv)."""
    paragraph = flat(read(README).split("**Layouts**", 1)[1].split("\n\n", 1)[0])
    since = {layout: first_edition(layout) for layout in registry.registered_layouts()}
    assert [layout for layout, tag in since.items() if tag == "v1.0"] == [
        "zh_daqian", "ja_romaji", "es_accent", "en_identity"]
    assert "`zh_pinyin` (Hanyu Pinyin with tone numbers, since v1.2" in paragraph
    assert "`ko_dubeolsik` (the standard Korean keyboard, since v1.3" in paragraph
    assert "`ru_jcuken` (Russian ЙЦУКЕН, the PC layout, since v1.4)" in paragraph
    assert since["zh_cangjie"] == since["zh_quick"] == "v2.1"
    assert "`zh_quick` (Chinese by shape: Cangjie and its two-key short form Quick, 速成, since v2.1)" \
        in paragraph
    assert since["vi_telex"] == since["vi_vni"] == "v2.3"
    assert "`vi_telex` and `vi_vni` (Vietnamese, since v2.3)" in paragraph
    assert since["zh_eten"] == since["zh_jyutping"] == since["ja_kana"] == "v2.4"
    assert "all three since v2.4" in paragraph
    assert since["el_greek"] == "v2.5" and "(Greek, the Windows layout, since v2.5)" in paragraph
    # the shared-index sentence: Dàqiān, ETen and Pinyin read the same table
    shared = {layout: registry.SURFACES[("zh", layout)].route_tail[0]
              for layout in ("zh_daqian", "zh_eten", "zh_pinyin", "zh_jyutping")}
    assert shared == {"zh_daqian": "homophone:zh", "zh_eten": "homophone:zh",
                      "zh_pinyin": "homophone:zh", "zh_jyutping": "homophone:zh_jyutping"}
    assert ("Dàqiān, ETen and Pinyin share the readings and the candidate order, so a key's "
            "`homophone_index` values are the same on any of the three") in paragraph


def test_readme_shows_every_v3_tool() -> None:
    """kp1 (encode --compact, decode --key-string, key pack|unpack),
    `trace`, `type` and `layouts A B` each appear as a run command."""
    argvs = [s.argv for s in shown_commands(read(README))]
    for head in (("trace",), ("type",), ("key", "pack"), ("key", "unpack")):
        assert any(a[: len(head)] == head for a in argvs), head
    assert any(a[0] == "encode" and "--compact" in a for a in argvs)
    assert any(a[0] == "decode" and "--key-string" in a for a in argvs)
    assert any(a[0] == "layouts" and len(a) == 3 for a in argvs)  # `layouts A B`
    shown_layouts = {a[a.index("--layout") + 1] for a in argvs if "--layout" in a}
    defaults = {registry.LANGUAGES[a[a.index("--source-lang") + 1]].default_layout
                for a in argvs if a[0] == "encode" and "--source-lang" in a
                and "--layout" not in a and "--route" not in a and "--segments" not in a}
    assert set(registry.registered_layouts()) - {"en_identity"} <= shown_layouts | defaults
    kp1 = flat(cc.section(read(README), "Compact keys (kp1)"))
    assert "It names the tables edition by the first 6 bytes of its sha256" in kp1
    toolkit = flat(cc.section(read(README), "Hunter's toolkit"))
    assert ("`type` also requires `--layout`, `layouts` compares at most two layouts, both "
            "named by you, and `trace` needs the key.") in toolkit


def test_readme_public_site_section() -> None:
    """docs/10 §9.7 as shipped: the site's URL, the boundary sentence, the
    workbench (every workbench layout: all but the Japanese ones) and
    `#walk` links."""
    readme = read(README)
    site = flat(cc.section(readme, "The public site"))
    assert site.startswith(f"<{SITE}> is KeyPath in the browser")
    assert "It is the public browser engine; this Python package is the reference " \
        "implementation, and the site's parity tests" in site
    assert "**a workbench** for hand solving, on a keyboard the visitor names (every layout " \
        "but the two Japanese ones)" in site
    assert ("its lookup and type print what `keypath lookup` and `keypath type` print, and it "
            "never guesses the keyboard or the unit boundaries") in site
    assert "**`#walk` links**" in site and "**Walk one back**" in site
    assert "**the twelve challenges**, with the hints of 07–12 revealed one per click" in site
    japanese = [layout for layout in registry.registered_layouts()
                if any(s.language == "ja" for s in registry.surfaces_with_layout(layout))]
    assert japanese == ["ja_romaji", "ja_kana"]
    assert f"on any of the {NUMBER_WORDS[len(registry.registered_layouts())]} keyboards" in site


def test_readme_links_this_repository() -> None:
    """The badge, the `pip install git+…` line and the clone line name this
    repository; the only other GitHub link is the site's source."""
    readme = read(README)
    assert readme.splitlines()[2].startswith(f"[![CI]({REPO}/actions/")
    assert f"`pip install git+{REPO}`" in readme
    assert f"\ngit clone {REPO}.git\n" in readme
    links = set(re.findall(r"github\.com/([\w-]+/[\w-]+)", readme))
    assert links == {"Tz-Ray/keypaths", "Tz-Ray/keypath"}
    assert f"[source]({SITE_REPO})" in readme


LADDER = {"entry": "Entry level.", "step up": "A step up.", "easy": "Easy.",
          "medium": "Medium.", "hard": "Hard.", "expert": "Expert.", "meta": "Meta."}
# The pack's size in README's words (docs/10 §1.9: the pack-size assertions
# follow the pack; M18 grows it from six).
PACK_SIZE_WORDS = {6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven",
                   12: "twelve"}


def test_readme_challenge_ladder_matches_the_pack() -> None:
    listing = cc.section(read(README), "Try the sample challenges")
    shipped = sorted(p.name.removeprefix("challenge-") for p in (ROOT / "puzzles").glob("challenge-*"))
    assert shipped == [f"{n:02d}" for n in range(1, 13)]  # M18: the ladder 01–12
    size = PACK_SIZE_WORDS[len(shipped)].capitalize()
    assert f"{size} challenges, a difficulty ladder from entry level to expert:" in flat(listing)
    items = dict(re.findall(r"^- \[`puzzles/challenge-(\d\d)/`\]\S* — (.*?)(?=^- |^\n)",
                            listing, re.MULTILINE | re.DOTALL))
    assert sorted(items) == shipped
    guide = read(ROOT / "docs" / "08-puzzle-setting-guide.md")
    levels = dict(re.findall(r"^\| (\d\d) \| [^|]+ \| ([a-z ]+) \|", guide, re.MULTILINE))
    assert sorted(levels) == sorted(items)
    for number, item in items.items():
        assert flat(item).endswith(" " + LADDER[levels[number]]), number
        page = cc.read(cc.puzzle_dir(f"challenge-{number}"), "README.md")
        difficulty = re.search(r"^Difficulty: (\w+)\.$", page, re.MULTILINE)
        if difficulty:
            assert difficulty.group(1) == levels[number]
        solve = cc.read(cc.puzzle_dir(f"challenge-{number}"), "solve-path.md")
        assert ("\n## Playtest\n" in solve) == (number >= "03"), number
    playtested = [n for n in shipped
                  if "\n## Playtest\n" in cc.read(cc.puzzle_dir(f"challenge-{n}"), "solve-path.md")]
    assert f"{playtested[0]}–{playtested[-1]}" == "03–12"
    # 2026-10-01 outside review (INT-2): the playtest sentence names who the
    # solvers were and what they had, and the labels are called uncalibrated.
    assert (f"{playtested[0]}–{playtested[-1]} also record a playtest by an AI-agent solver of "
            "the same model family as the setter (03–06 with the reference tools, tables and "
            "cipher docs; 07–12 with only the public site's engine" in flat(listing))
    assert ("and 07–12 ship `hints.json`, three hints the public site reveals one per click."
            in flat(listing))
    assert "The difficulty labels are the setter's intent and are **uncalibrated**" in flat(listing)
    assert all(len(cc.load_hints(cc.puzzle_dir(f"challenge-{n}"))) == 3 for n in shipped[6:])


# The `## Source:` blocks docs/10 §9.2 adds to tables/LICENSES.md (name
# prefix -> the tables derived from that source).
DOCS10_SOURCES: dict[str, frozenset[str]] = {
    "Unihan": frozenset({"zh_cangjie.tsv", "zh_jyutping.tsv"}),
    "FreeDict ell-eng": frozenset({"el_en_freedict.tsv"}),
}


def licensed_sources() -> dict[str, str]:
    """tables/LICENSES.md: `## Source:` name -> the license its first
    `- license:` line names."""
    out: dict[str, str] = {}
    for m in re.finditer(r"^## Source: (.+?) \(.*?\n(.*?)(?=^## |\Z)", read(LICENSES),
                         re.MULTILINE | re.DOTALL):
        lic = re.search(r"^- license: (.+?)(?: \(|\. |\.\n|\n)", m.group(2), re.MULTILINE)
        assert lic, m.group(1)
        out[m.group(1)] = lic.group(1)
    # docs/10 §1.9: the eight v2.0 sources plus each source block docs/10
    # adds, which arrives with the first table derived from it (9 from M13,
    # 10 from M17).
    listed = edition_tables(tables_sha256())
    added = [prefix for prefix, derived in DOCS10_SOURCES.items() if listed & derived]
    present = [prefix for prefix in DOCS10_SOURCES if any(name.startswith(prefix) for name in out)]
    assert present == added
    assert len(out) == 8 + len(added)
    assert "the wordfreq **data** is CC BY-SA 4.0" in read(LICENSES)
    return out


def test_at_m17_ten_sources_with_freedict_ell_eng_named() -> None:
    """docs/10 §1.9, §10 M17: from M17 `licensed_sources()` counts 10 (the
    eight v2.0 sources, Unihan, FreeDict ell-eng), and README's License
    notes and the catalog's References name FreeDict ell-eng, CC BY-SA 3.0."""
    sources = licensed_sources()
    assert len(sources) == 10
    [ell] = [name for name in sources if name.startswith("FreeDict ell-eng")]
    assert sources[ell] == "CC BY-SA 3.0"
    assert "FreeDict ell-eng (CC BY-SA 3.0)" in flat(cc.section(read(README), "License notes"))
    references = flat(cc.section(read(CATALOG), "References"))
    assert re.search(r"FreeDict ell-eng — [^()]*\(CC BY-SA 3\.0\)", references)


def test_readme_license_notes_name_every_source() -> None:
    notes = flat(cc.section(read(README), "License notes"))
    for name, lic in licensed_sources().items():
        assert f"{name.split(' via ')[0]} ({lic})" in notes, name
    assert "wordfreq frequency data (CC BY-SA 4.0)" in notes
    assert "authored keyboard-layout tables: MIT" in notes
    reproducibility = flat(cc.section(read(README), "Reproducibility"))
    for name in ("libchewing-data", "CC-CEDICT", "SKK-JISYO", "JMdict", "FreeDict spa-eng, rus-eng and ell-eng",
                 "libhangul hanja.txt", "kengdic", "wordfreq"):
        assert name in reproducibility, name


# ================================================ catalog: alphabet

LOWER = set(string.ascii_lowercase)


def column(table: str, index: int) -> list[str]:
    rows = []
    for line in read(ROOT / "tables" / table).splitlines():
        if line.strip() and not line.startswith("#"):
            rows.append(line.split("\t")[index])
    return rows


@functools.lru_cache(maxsize=None)
def typed(layout: str) -> frozenset[str]:
    """Every key some unit of the layout types: the keys of
    `Surface.units()` (docs/10 §9.4) over each of its surfaces, every code,
    reading, syllable or letter its tables define."""
    out: set[str] = set()
    for surface in registry.surfaces_with_layout(layout):
        assert surface.units is not None, surface.name
        for keys, _index, _text in surface.units():
            out |= set(keys)
    return frozenset(out)


def first_edition(layout: str) -> str:
    """The first edition listing the table a layout types: its own
    `<layout>.tsv`, else the last table its surfaces read (zh_quick reads
    zh_cangjie.tsv); v1.0 for en_identity, which reads none."""
    own = f"{layout}.tsv"
    if not (ROOT / "tables" / own).exists():
        [tables] = {s.tables for s in registry.surfaces_with_layout(layout)}
        if not tables:
            return "v1.0"
        own = tables[-1]
    editions = sorted((ROOT / "tables" / "editions").glob("v*.md"))
    return next(e.stem for e in editions if f"\n- {own}: " in read(e))


def accepted(layout: str) -> set[str]:
    alphabets = {frozenset(s.alphabet) for s in registry.surfaces_with_layout(layout)}
    assert len(alphabets) == 1, layout
    return set(next(iter(alphabets)))


def code_chars(text: str) -> set[str]:
    """The characters named by the code spans of `text`, ranges expanded."""
    out: set[str] = set()
    for double, single in re.findall(r"`` (.+?) ``|`([^`]+)`", text):
        span = double or single
        if re.fullmatch(r"(.)-(.)", span) and span != "-":
            out |= {chr(c) for c in range(ord(span[0]), ord(span[2]) + 1)}
        else:
            assert len(span) == 1, span
            out.add(span)
    return out


def test_the_catalog_states_the_exact_union() -> None:
    """docs/10 §3.3: the union over the registered layouts is 62 symbols."""
    doc = read(CATALOG)
    bullet = re.search(r"^- \*\*Ciphertext alphabet:\*\*(.*?)(?=^- |^\n)", doc,
                       re.MULTILINE | re.DOTALL)
    assert bullet
    layouts = registry.registered_layouts()
    union = set().union(*(accepted(layout) for layout in layouts))
    stated = bullet.group(1).split("symbols:", 1)
    assert code_chars(stated[1]) == union
    assert flat(stated[0]).endswith(f"The union over the {NUMBER_WORDS[len(layouts)]} layouts "
                                    f"is {len(union)}") and len(union) == 62
    capitals = {c for c in union if c.isupper()}
    marks = {c for c in union if not c.isalnum()}
    assert (len(capitals), len(marks)) == (9, 17)
    assert f"the {NUMBER_WORDS[len(capitals)]} capitals" in flat(stated[1])
    assert f"the {NUMBER_WORDS[len(marks)]} marks" in flat(stated[1])
    assert union == set().union(*(typed(layout) for layout in layouts)) | set("123456789")


def layout_rows() -> dict[str, list[str]]:
    rows = {}
    for line in cc.section(read(CATALOG), "Layouts").splitlines():
        if line.startswith("| `"):
            cells = [c.strip() for c in line.strip("|").split(" | ")]
            rows[cells[0].strip("`")] = cells
    return rows


GAPS = {  # keys a layout accepts that none of its units types
    "ja_romaji": set("lqvx") | set("123456789"),  # the digits are inline selectors (06 §4.2)
    "vi_telex": set("z"),
    "vi_vni": set("fjwz"),
    "zh_jyutping": set("qrvx"),
}


def test_the_catalog_layout_rows() -> None:
    """docs/10 §10 M19: one row per registered layout, in registry order;
    each alphabet cell is the decoder's; each language cell lists the
    layout's surfaces; `since` is the first edition listing its table; the
    gaps sentence is measured over every unit the tables define."""
    rows = layout_rows()
    assert list(rows) == list(registry.registered_layouts())
    for layout, (_id, language, _keyboard, alphabet, since) in rows.items():
        assert code_chars(alphabet) == accepted(layout), layout
        assert typed(layout) <= accepted(layout), layout
        assert accepted(layout) - typed(layout) == GAPS.get(layout, set()), layout
        languages = [s.language for s in registry.surfaces_with_layout(layout)]
        assert [x.split(" ")[0] for x in language.split(", ")] == languages
        assert since == first_edition(layout), layout
    section = flat(cc.section(read(CATALOG), "Layouts"))
    assert section.startswith(f"{NUMBER_WORDS[len(registry.LANGUAGES)].capitalize()} languages "
                              f"on {NUMBER_WORDS[len(rows)]} layouts.")
    assert ("`ja_romaji` never types `l` `q` `v` `x` (its digits `1`–`9` are inline selectors, "
            "typed after a unit), `vi_telex` never types `z`, `vi_vni` never types `f` `j` `w` "
            "`z`, and `zh_jyutping` never types `q` `r` `v` `x`.") in section


def test_the_description_names_both_japanese_layouts() -> None:
    """Review fix (M19): the Description's digit sentence was v2.0's "on
    the Japanese layout"; v3.0 has two, and on ja_kana every digit is a
    one-key kana unit, never a selector (measured over `Surface.units()`)."""
    description = flat(cc.section(read(CATALOG), "Description"))
    assert "the Japanese layout" not in description
    assert ("on Japanese romaji a digit can be an inline candidate selector, and on JIS kana "
            "every digit is a kana;") in description
    assert set("123456789") <= accepted("ja_romaji") - typed("ja_romaji")
    kana = registry.SURFACES[("ja", "ja_kana")]
    assert kana.units is not None
    one_key = {keys for keys, _index, _text in kana.units() if len(keys) == 1}
    assert set("0123456789") <= one_key


# ================================================ catalog: telltales

def recognition() -> str:
    return flat(cc.section(read(CATALOG), "Recognition"))


def owners(char: str) -> list[str]:
    """The registered layouts whose alphabet has `char`."""
    return [layout for layout in registry.registered_layouts() if char in accepted(layout)]


@pytest.fixture(scope="module")
def telltales() -> object:
    """docs/09's telltale measurement (`scripts/analysis.py`), each fact
    over every unit of its surface's domain."""
    script = ROOT / "scripts" / "analysis.py"
    spec = importlib.util.spec_from_file_location("analysis_for_docs", script)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module
    spec.loader.exec_module(module)
    return module.telltales()


def test_daqian_tones_end_syllables() -> None:
    text = recognition()
    assert ("the digits `3 4 6 7` (tones) only ever end a syllable, while `1 2 5 8 9 0` are "
            "phonetic symbols (ㄅ ㄉ ㄓ ㄚ ㄞ ㄢ). `-` is ㄦ and `/` is ㄥ. Dàqiān never types "
            "`'` or `=`.") in text
    table = zh_daqian()
    assert sorted(table.tone_to_key.values()) == ["3", "4", "6", "7"]
    by_key = {k: s for s, k in table.symbol_to_key.items()}
    assert [by_key[d] for d in "125890"] == list("ㄅㄉㄓㄚㄞㄢ")
    assert by_key["-"] == "ㄦ" and by_key["/"] == "ㄥ"
    assert not {"'", "="} & accepted("zh_daqian")
    for reading in zh_chars().valid_readings:
        keys = daqian_layout.keys_for_reading(reading)
        assert not set(keys[:-1]) & set("3467"), reading


def test_eten_keys(telltales: object) -> None:
    text = recognition()
    assert ("**ETen:** Dàqiān's syllables on other keys (你好 is `ne3hz3`, not `su3cl3`). The "
            "tones `1 2 3 4` (˙ ˊ ˇ ˋ) only ever end a syllable, `7 8 9 0` are ㄑ ㄢ ㄣ ㄤ, and "
            "`'` (ㄘ) and `=` (ㄦ) are letters. ETen never types `5` or `6`.") in text
    for layout, keys in (("zh_eten", "ne3hz3"), ("zh_daqian", "su3cl3")):
        assert encode("你好", source_language="zh", layout=layout).ciphertext == keys
    table = zh_eten_table()
    assert [table.tone_to_key[t] for t in "˙ˊˇˋ"] == list("1234")
    by_key = {k: s for s, k in table.symbol_to_key.items()}
    assert [by_key[d] for d in "7890"] == list("ㄑㄢㄣㄤ")
    assert (by_key["'"], by_key["="]) == ("ㄘ", "ㄦ")
    assert not set("1234") & set(by_key)
    assert telltales.bopomofo_absent == {"zh_eten": ("5", "6"), "zh_daqian": ("'", "=")}
    assert not set("56") & accepted("zh_eten")


def test_jyutping_tone_digits(telltales: object) -> None:
    assert ("**Jyutping:** every syllable ends in a Cantonese tone digit `1`–`6`, its only digit "
            "(`nei5hou2`), and never contains `q`, `r`, `v` or `x`.") in recognition()
    assert telltales.finals["zh_jyutping"] == tuple("123456")
    assert telltales.digit_inside == ()
    assert accepted("zh_jyutping") - typed("zh_jyutping") == set("qrvx")
    assert encode("你好", source_language="zh", layout="zh_jyutping").ciphertext == "nei5hou2"


def test_shape_keyboards(telltales: object) -> None:
    assert ("**Cangjie and Quick:** only the letters `a`–`y`: no `z`, no digits, no capitals. "
            "Every letter but `x` is a one-key code by itself, and `x` (難) is never a unit "
            "alone. A Cangjie unit is one to five keys, a Quick unit one or two, so the cuts are "
            "hidden.") in recognition()
    letters = frozenset(string.ascii_lowercase[:25])
    for layout in ("zh_cangjie", "zh_quick"):
        keys, one_key = telltales.shape[layout]
        assert keys == letters == accepted(layout), layout
        assert one_key == letters - {"x"}, layout
        lengths = {len(k) for s in registry.surfaces_with_layout(layout) for k, _i, _t in s.units()}
        assert lengths == ({1, 2, 3, 4, 5} if layout == "zh_cangjie" else {1, 2}), layout
    from keypath.layouts import zh_cangjie as cangjie_layout

    assert cangjie_layout.legends()["x"] == "難"


def test_kana_keys(telltales: object) -> None:
    assert ("**Japanese kana:** every key is a kana, digits and punctuation included. `\\` (む) "
            "occurs on no other layout, nor do `&` `(` `)` `*` `+` (ゃ ょ を ゅ ゑ) and the "
            "capitals `V` (ゐ) and `Z` (っ). `[` (゛) follows only a kana that has a voiced form, "
            "`]` (゜) only one that has a semi-voiced form, and neither starts a unit."
            ) in recognition()
    from keypath.layouts import ja_kana as kana_layout

    legends = kana_layout.picture_labels()
    assert [legends[k] for k in "\\&()*+VZ[]"] == list("むゃょをゅゑゐっ゛゜")
    for key in "\\&()*+VZ":
        assert owners(key) == ["ja_kana"], key
    assert telltales.backslash == telltales.backslash_alphabets == (("ja", "ja_kana"),)
    assert telltales.kana_bad == ()
    assert len(telltales.kana_marks["["]) == 20 and len(telltales.kana_marks["]"]) == 5
    assert typed("ja_kana") == accepted("ja_kana")
    assert all(k in legends for k in accepted("ja_kana"))


def test_telex_letters(telltales: object) -> None:
    assert ("**Vietnamese Telex:** plain lowercase letters too, but the marks are letters inside a "
            "syllable (`aa` â, `aw` ă, `ee` ê, `oo` ô, `ow` ơ, `uw` ư, `dd` đ) and so are the tones "
            "(`s f r x j`): tôi có gì is `tooicosgif`. `w` follows only `a`, `o` or `u`, and Telex "
            "never types `z`.") in recognition()
    table = vi_telex_table()
    assert table.letter_keys == {"â": "aa", "ă": "aw", "ê": "ee", "ô": "oo", "ơ": "ow",
                                 "ư": "uw", "đ": "dd"}
    assert [table.tone_keys[m] for m in "\u0301\u0300\u0309\u0303\u0323"] == list("sfrxj")
    assert telltales.telex_w == ("a", "o", "u")
    assert accepted("vi_telex") - typed("vi_telex") == {"z"}
    assert encode("tôi có gì", source_language="vi").ciphertext == "tooicosgif"


def test_vni_digits() -> None:
    assert ("**Vietnamese VNI:** a digit right after a letter: `1`–`5` are the tones, `6` `7` `8` "
            "`9` the marks (â ê ô, ơ ư, ă, đ), as in `to6ico1gi2`. VNI never types `f`, `j`, `w` "
            "or `z`.") in recognition()
    table = vi_vni_table()
    assert [table.tone_keys[m] for m in "\u0301\u0300\u0309\u0303\u0323"] == list("12345")
    by_digit: dict[str, list[str]] = {}
    for letter, keys in table.letter_keys.items():
        by_digit.setdefault(keys[-1], []).append(letter)
    assert by_digit == {"6": ["â", "ê", "ô"], "7": ["ơ", "ư"], "8": ["ă"], "9": ["đ"]}
    assert accepted("vi_vni") - typed("vi_vni") == set("fjwz")
    assert encode("tôi có gì", source_language="vi", layout="vi_vni").ciphertext == "to6ico1gi2"


def test_greek_dead_keys(telltales: object) -> None:
    assert ("**Greek:** never `q`. Three keys type no letter alone and precede only a vowel key: "
            "`;` the tonos (ά έ ή ί ό ύ ώ), `:` the dialytika and Shift-`W` both (ϊ ϋ, ΐ ΰ); `:` "
            "occurs on no other layout.") in recognition()
    assert telltales.greek_q is False and "q" not in accepted("el_greek")
    assert telltales.dead_bad == ()
    assert telltales.dead_followers == {";": tuple("αεηιουω"), ":": tuple("ιυ"), "W": tuple("ιυ")}
    from keypath.layouts import el_greek as greek_layout

    made = {dead: sorted(text for keys, _i, text in registry.SURFACES[("el", "el_greek")].units()
                         if keys[0] == dead)
            for dead in ";:W"}
    assert made == {";": sorted("άέήίόύώ"), ":": sorted("ϊϋ"), "W": sorted("ΐΰ")}
    assert greek_layout.keys_for_word("ΐ") == "Wi"
    assert owners(":") == ["el_greek"]


def test_pinyin_units_end_in_one_tone_digit() -> None:
    assert ("every syllable ends in a tone digit `1`–`5`, so the text cuts after each digit into "
            "pinyin spellings (`ni3hao3`), and a pinyin stretch never has two digits in a row"
            ) in recognition()
    assert all(re.fullmatch(r"[a-z]+", s) for s in column("zh_pinyin.tsv", 1))
    for reading in zh_chars().valid_readings:
        assert re.fullmatch(r"[a-z]+[1-5]", pinyin_layout.keys_for_reading(reading)), reading
    assert encode("你好", source_language="zh", layout="zh_pinyin").ciphertext == "ni3hao3"


def test_romaji_never_types_l_q_v_x() -> None:
    assert "never contain `l`, `q`, `v` or `x`" in recognition()
    assert "inline selector digit `1`–`9` ending a unit" in recognition()
    letters: set[str] = set()
    for reading in skk().candidates_by_reading:
        letters |= set(kana_to_romaji(reading))
    assert not letters & set("lqvx") and letters <= LOWER
    assert accepted("ja_romaji") - LOWER == set("123456789")


def test_spanish_digits_follow_their_bases() -> None:
    assert ("a digit right after `a e i o u n c` (`n1` is ñ); `5` only after `a` or `o`, "
            "`6` only after `a`") in recognition()
    rows = es_accent().rows
    assert {b for b, _d, _v in rows} == set("aeiounc")
    assert {b for b, d, _v in rows if d == "5"} == {"a", "o"}
    assert {b for b, d, _v in rows if d == "6"} == {"a"}
    assert ("n", "1", "ñ") in rows


def test_english_is_plain_letters() -> None:
    assert "**English:** plain lowercase letters, no digits." in recognition()
    assert accepted("en_identity") == LOWER


def test_dubeolsik_capitals_and_alternation() -> None:
    text = recognition()
    assert ("**Dubeolsik:** capitals only on `Q W E R T O P`, the Shift keys (ㅃ ㅉ ㄸ ㄲ ㅆ ㅒ "
            "ㅖ), and `E` `O` `P` `Q` `R` `T` occur on no other layout. No digits.") in text
    assert ("consonants sit on `q w e r t a s d f g z x c v`, vowels on "
            "`y u i o p h j k l b n m`, and every syllable is one consonant key, one or two "
            "vowel keys, then at most two final consonant keys. So vowel keys come in runs of "
            "one or two and consonant keys in runs of at most three, unless lone jamo are typed "
            "(ㅋㅋ is `zz`).") in text
    assert sorted(c for c in accepted("ko_dubeolsik") if c.isupper()) == sorted("QWERTOP")
    for capital in "EOPQRT":
        assert owners(capital) == ["ko_dubeolsik"], capital
    assert owners("W") == ["ko_dubeolsik", "el_greek"]
    assert not accepted("ko_dubeolsik") & set(string.digits)
    keys = ko_dubeolsik().keys_by_jamo
    jamo_by_key = {k: j for j, k in keys.items()}
    assert [jamo_by_key[k] for k in "QWERTOP"] == list("ㅃㅉㄸㄲㅆㅒㅖ")
    for capital in "QWERTOP":  # each is Shift + the lowercase key
        assert jamo_by_key[capital.lower()] in "ㅂㅈㄷㄱㅅㅐㅔ"
    consonant = {k for j, k in keys.items() if len(k) == 1 and "ㄱ" <= j <= "ㅎ"}
    vowel = {k for j, k in keys.items() if len(k) == 1 and "ㅏ" <= j <= "ㅣ"}
    assert {k for k in consonant if k.islower()} == set("qwertasdfgzxcv")
    assert {k for k in vowel if k.islower()} == set("yuiophjklbnm")
    c, v = re.escape("".join(sorted(consonant))), re.escape("".join(sorted(vowel)))
    pattern = re.compile(rf"[{c}][{v}]{{1,2}}[{c}]{{0,2}}")
    syllables = [u for u in ko_layout.units() if ko_layout.is_syllable(u)]
    assert len(syllables) == 11172
    for syllable in syllables:
        assert pattern.fullmatch(ko_layout.keys_for_unit(syllable)), syllable
    assert ko_layout.keys_for_unit("ㅋ") * 2 == "zz"


def test_jcuken_punctuation_letters() -> None:
    text = recognition()
    assert ("**ЙЦУКЕН:** punctuation used as letters, inside words: `` ` `` ё, `[` х, `]` ъ, "
            "`'` э, `,` б, `.` ю, `;` ж. No digits, no capitals.") in text
    keys = ru_jcuken().keys_by_letter
    assert {keys[x] for x in "ёхъэбюж"} == set(accepted("ru_jcuken")) - LOWER
    assert [keys[x] for x in "ёхъэбюж"] == ["`", "[", "]", "'", ",", ".", ";"]
    assert not {c for c in accepted("ru_jcuken") if c.isupper() or c.isdigit()}


# ================================================ catalog: examples

def test_the_daqian_example() -> None:
    examples = flat(cc.section(read(CATALOG), "Examples"))
    assert "Ciphertext `su3cl3` under the Bopomofo Dàqiān layout" in examples
    result = encode("你好", source_language="zh")
    assert result.ciphertext == "su3cl3" and decode("su3cl3", result.key) == "你好"


def test_the_hanja_conversion_example() -> None:
    examples = flat(cc.section(read(CATALOG), "Examples"))
    assert ("Ciphertext `rnrrk` under Dubeolsik (v1.3): `r`→ㄱ `n`→ㅜ `r`→ㄱ | `r`→ㄱ `k`→ㅏ ⇒ "
            "국 가.") in examples
    assert ("국 → {國,局,菊,鞠,…} (58), 가 → {可,家,加,歌,…} (125) ⇒ coherence ⇒ **國家**, "
            "at ranks 0 and 1.") in examples
    jamo_by_key = {k: j for j, k in ko_dubeolsik().keys_by_jamo.items()}
    assert [jamo_by_key[k] for k in "rnrrk"] == list("ㄱㅜㄱㄱㅏ")
    assert ko_layout.keys_for_unit("국") == "rnr" and ko_layout.keys_for_unit("가") == "rk"
    table = ko_hanja().candidates_by_syllable
    assert table["국"][:4] == tuple("國局菊鞠") and len(table["국"]) == 58
    assert table["가"][:4] == tuple("可家加歌") and len(table["가"]) == 125
    hanja = encode("國家", source_language="zh", layout="ko_dubeolsik")
    units = [u for w in hanja.key["segments"][0]["words"] for u in w["units"]]
    assert hanja.ciphertext == "rnrrk" and [u["homophone_index"] for u in units] == [0, 1]
    korean = encode("국가", source_language="ko")
    assert korean.ciphertext == "rnrrk" and "homophone_index" not in str(korean.key)
    assert decode("rnrrk", korean.key) == "국가" and decode("rnrrk", hanja.key) == "國家"


def test_the_quick_example() -> None:
    """The third worked example: 歡迎家 on Quick and Cangjie (docs/10 §4.2
    goldens, and §10 M19's 歡迎家 values: Cangjie 180 parses)."""
    examples = flat(cc.section(read(CATALOG), "Examples"))
    assert ("Ciphertext `toyljo` under Quick (v2.1): each unit is two radicals, `t`→廿 `o`→人 | "
            "`y`→卜 `l`→中 | `j`→十 `o`→人, and each opens a long list: `to` → {歡,欺,蒙,…} (59), "
            "`yl` → {新,部,近,…} (38), `jo` → {家,定,軟,…} (29) ⇒ coherence ⇒ **歡迎家**, at ranks "
            "0, 4 and 0.") in examples
    assert ("On Cangjie the same three characters are `tgnoyhvljmso`, four keys each, and nearly "
            "every Cangjie code names one character, so the key is almost empty there, but the "
            "cuts are hidden: the twelve keys split into units in 180 ways.") in examples
    assert 'Translated from English, 歡迎 is "welcome" and 家 is "home".' in examples
    from keypath.layouts import zh_cangjie as cangjie_layout

    legends = cangjie_layout.legends()
    assert [legends[k] for k in "toylj"] == list("廿人卜中十")
    quick = registry.SURFACES[("zh", "zh_quick")]
    for chunk, head, size in (("to", "歡欺蒙", 59), ("yl", "新部近", 38), ("jo", "家定軟", 29)):
        candidates = quick.unit_candidates(chunk, "keyed").candidates
        assert (candidates[:3], len(candidates)) == (tuple(head), size), chunk
    result = encode("歡迎家", source_language="zh", layout="zh_quick")
    units = [u for w in result.key["segments"][0]["words"] for u in w["units"]]
    assert result.ciphertext == "toyljo" and [u["homophone_index"] for u in units] == [0, 4, 0]
    cangjie = encode("歡迎家", source_language="zh", layout="zh_cangjie")
    assert cangjie.ciphertext == "tgnoyhvljmso"
    assert [u["len"] for w in cangjie.key["segments"][0]["words"] for u in w["units"]] == [4, 4, 4]
    assert sum(cc.cuts_by_units("zh", "zh_cangjie", "tgnoyhvljmso").values()) == 180
    welcome = encode("welcome home", source_language="en", route_language="zh", layout="zh_quick")
    assert welcome.ciphertext == "toyljo"


# ================================================ catalog: data sources

# docs/10 §9.2: the tables authored in this repository (MIT); zh_cangjie.tsv
# and zh_jyutping.tsv are Unihan-derived and zh_pinyin.tsv LGPL (docs/07 §5).
NOT_AUTHORED = {"zh_pinyin.tsv", "zh_cangjie.tsv", "zh_jyutping.tsv"}


def test_the_catalog_lists_every_data_source() -> None:
    references = cc.section(read(CATALOG), "References")
    bullets = [flat(b) for b in re.findall(r"^  - (.*?)(?=^  - |\Z)", references,
                                           re.MULTILINE | re.DOTALL)]
    sources = licensed_sources()
    for name, lic in sources.items():
        match = [b for b in bullets if b.split(" — ")[0].endswith(name)]
        assert len(match) == 1 and match[0].endswith(f"({lic})"), name
    assert any(b.startswith("wordfreq 3.1.1 — ") and b.endswith("(data CC BY-SA 4.0)")
               for b in bullets)
    layouts = [b for b in bullets if b.startswith("the layout tables ")]
    assert len(layouts) == 1 and len(bullets) == len(sources) + 2
    # docs/10 §1.9 (M19): every registered layout's table, plus the
    # syllable grammar both Vietnamese layouts type (vi_syllables.tsv)
    named = set(re.findall(r"`(\w+\.tsv)`", layouts[0]))
    tables = {f"{layout}.tsv" for layout in registry.registered_layouts()
              if (ROOT / "tables" / f"{layout}.tsv").exists()}
    assert "zh_quick.tsv" not in tables and "`zh_quick` reads `zh_cangjie.tsv`" in layouts[0]
    vietnamese = {t for layout in ("vi_telex", "vi_vni")
                  for t in registry.SURFACES[("vi", layout)].tables}
    assert vietnamese == {"vi_syllables.tsv", "vi_telex.tsv", "vi_vni.tsv"}
    assert named == tables | vietnamese
    licenses = read(LICENSES)
    for table in sorted(named):
        row = next(r for r in licenses.splitlines() if r.startswith("|") and f"`{table}`" in r)
        authored = "authored here" in row and "MIT" in row
        assert authored == (table not in NOT_AUTHORED), table
    authored_list = layouts[0].split(" — authored in the repository (MIT)")[0]
    assert set(re.findall(r"`(\w+\.tsv)`", authored_list)) == named - NOT_AUTHORED
    assert "`zh_pinyin.tsv` spells libchewing-data's syllables by pinned rules " \
           "(LGPL-2.1-or-later)" in layouts[0]
    assert "`zh_cangjie.tsv` and `zh_jyutping.tsv` are Unihan-derived (above)" in layouts[0]
    for table in ("zh_cangjie.tsv", "zh_jyutping.tsv"):
        row = next(r for r in licenses.splitlines() if r.startswith("|") and f"`{table}`" in r)
        assert "Unihan" in row, table
    [unihan] = [b for b in bullets if b.startswith("Unihan — ")]
    assert "in `zh_cangjie.tsv` and `zh_jyutping.tsv`" in unihan


def test_the_catalog_links_the_site_and_this_repository() -> None:
    catalog = read(CATALOG)
    urls = re.findall(r"https?://[^\s)>]+", catalog)
    assert set(urls) == {SITE, REPO}
    references = flat(cc.section(catalog, "References"))
    assert references.startswith(
        f"- Public site: {SITE} (browser engine) - Reference implementation: {REPO} (Python)")
    encode_decode = flat(cc.section(catalog, "Encode / decode"))
    assert encode_decode.startswith(f"The public browser engine is the site, <{SITE}>")
    assert f"The reference implementation, in Python, is at <{REPO}>" in encode_decode
    assert "a single-file offline web decoder that decodes challenges 01–06." in encode_decode


# ================================================ playtests

def test_the_playtest_claim_matches_the_solve_paths() -> None:
    blind, other = [], []
    for number in ("03", "04", "05", "06"):
        playtest = flat(cc.section(cc.read(cc.puzzle_dir(f"challenge-{number}"), "solve-path.md"),
                                   "Playtest"))
        (blind if playtest.startswith("Blind-solved") else other).append(number)
    assert blind == ["03", "04", "05"] and other == ["06"]
    six = flat(cc.section(cc.read(cc.puzzle_dir("challenge-06"), "solve-path.md"), "Playtest"))
    assert "The run was not fully blind" in six and "commit message" in six
