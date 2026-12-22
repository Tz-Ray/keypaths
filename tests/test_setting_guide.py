"""docs/08-puzzle-setting-guide.md stays true (docs/07 §10 M11).

The guide teaches setting a fair puzzle with the tools, using the shipped
challenges as worked examples. Everything it shows or cites is checked
here, the way the README's and the solve paths' commands are:

- Every fenced block whose first line is `$ keypath …` (the marked kind,
  as in `puzzles/*/solve-path.md`) is run, in document order, through the
  real CLI in one scratch directory holding a copy of `puzzles/`. It must
  print exactly what the block shows, with nothing on stderr and exit 0
  (1 only for a lookup that reports an ill-formed chunk). No other fenced
  line is a command, so no command escapes the check.
- Every inline `keypath …` mention names a real subcommand and real flags,
  and every repository path the guide names exists.
- Its tables (the pack at a glance, the surfaces, the fingerprint
  characters, the translated words, the pick depths, the tables each key
  reads) are recomputed from the keys and `tables/`.
- The lexicon rows, ranks and rules its prose quotes are read from the
  tables and the code.
- §11, pack II (M18): its cut counts, leakage, puns and meta facts are
  recomputed from challenges 07–12, the tables, docs/09 and
  `tests/test_meta.py`.
"""
from __future__ import annotations

import ast
import io
import json
import fnmatch
import importlib.util
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import challenge_checks as cc
from keypath import registry
from keypath.analyze import analyze
from keypath.cli import _SWITCH_FLAGS, _VALUE_FLAGS, main
from keypath.layouts.keyboard import describe_alphabet
from keypath.lookup import lookup as lookup_report
from keypath.surfaces.base import SPACED
from keypath.tables import (
    VI_TONE_MARKS,
    es_accent,
    ko_dubeolsik,
    ru_jcuken,
    tables_dir,
    zh_cangjie,
    zh_daqian,
    zh_phrases,
    zh_quick,
)
from keypath.tables import vi_vni as vi_vni_table
from keypath.tables import zh_eten as zh_eten_table
from keypath.tables import zh_jyutping as zh_jyutping_table
from keypath.walk import _parse_route, encode
from v2_snapshot import V2_LAYOUTS

ROOT = cc.ROOT
GUIDE = ROOT / "docs" / "08-puzzle-setting-guide.md"
LINK = "[`docs/08-puzzle-setting-guide.md`](docs/08-puzzle-setting-guide.md)"
FENCE = re.compile(r"^```[a-z]*\n.*?^```$", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
REPO_PATH = re.compile(
    r"(?<![\w/.-])((?:docs|puzzles|tests|scripts|tables|demo)/[\w./-]*?"
    r"(?:\.(?:md|py|tsv|json|txt|html)|/))(?![\w.-])"
)


def guide() -> str:
    return GUIDE.read_text(encoding="utf-8")


def flat() -> str:
    """The guide with line breaks folded, for checking its sentences."""
    return " ".join(guide().split())


def prose() -> str:
    """The guide without its fenced blocks."""
    return FENCE.sub("", guide())


def under(heading: str) -> str:
    """The text under a heading of any level, up to the next heading."""
    match = re.search(
        rf"^#+ {re.escape(heading)}\n(.*?)(?=^#+ |\Z)", guide(), re.MULTILINE | re.DOTALL
    )
    assert match, f"no heading {heading!r}"
    return match.group(1)


def table(heading: str) -> list[list[str]]:
    """The body rows (cells stripped) of the first table under `heading`."""
    lines = [line for line in under(heading).splitlines() if line.startswith("|")]
    assert len(lines) >= 3, f"no table under {heading!r}"
    assert set(lines[1]) <= set("|-: "), lines[1]
    return [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines[2:]]


def rows_by_first_cell(heading: str) -> dict[str, list[str]]:
    rows = table(heading)
    by_first = {row[0]: row for row in rows}
    assert len(by_first) == len(rows), f"duplicate first cells under {heading!r}"
    return by_first


def code(text: str) -> str:
    """`text` as a Markdown code span (doubled fence around a backtick)."""
    return f"`` {text} ``" if "`" in text else f"`{text}`"


def challenges() -> list[tuple[str, Path]]:
    folders = sorted((ROOT / "puzzles").glob("challenge-*"))
    return [(folder.name.removeprefix("challenge-"), folder) for folder in folders]


def hop_chain(segment: dict[str, Any]) -> str:
    """'es>en>zh' for a translated segment, '' for a native one."""
    hops, _tail = registry.split_route(segment["route"])
    languages = [step.removeprefix(registry.HOP_PREFIX).split(">") for step in hops]
    return ">".join([languages[0][0], *(target for _source, target in languages)]) if hops else ""


def surface_label(segment: dict[str, Any]) -> str:
    label = f"`{segment['layout']}`"
    if (segment["language"], segment["layout"]) == ("zh", "ko_dubeolsik"):
        label += " (hanja)"
    chain = hop_chain(segment)
    return f"{label} via {chain}" if chain else label


def picks(folder: Path) -> list[tuple[str, int, int]]:
    """(candidate, rank, list size) of every homophone pick, in ciphertext order."""
    key, cipher = cc.load_key(folder), cc.read(folder, "ciphertext.txt")
    out = []
    for segment, _word, unit, chunk in cc.keyed_units(cipher, key):
        if "homophone_index" in unit:
            surface = registry.surface(segment["language"], segment["layout"])
            assert surface is not None
            parsed = surface.unit_candidates(chunk, segment["selector_mode"])
            index = unit["homophone_index"]
            out.append((parsed.candidates[index], index, len(parsed.candidates)))
    return out


def translated_words(folder: Path) -> list[list[str]]:
    """[word, route, typed, walking back] for each translated word, walked
    back through the hops exactly as decode walks them."""
    key, cipher = cc.load_key(folder), cc.read(folder, "ciphertext.txt")
    rows = []
    pos = 0
    for si, segment in enumerate(key["segments"]):
        hops, surface = _parse_route(segment, si)
        for word in segment["words"]:
            if "literal" in word:
                continue
            start = pos
            text, pos = surface.decode_word(cipher, pos, word["units"], segment["selector_mode"])
            records = word.get("translations") or ([word["translation"]] if "translation" in word else [])
            if not records:
                continue
            walk, current = text, text
            for (a, b), record in zip(reversed(hops), reversed(records)):
                candidates = registry.HOPS[(a, b)].edge.backward(current)
                current = candidates[record["index"]]
                shown = f"'{current}'" if a == "en" else current
                walk += f" → {shown} ({record['index']} of {len(candidates)})"
            rows.append([
                current,
                f"{hop_chain(segment)} onto `{segment['layout']}`",
                f"`{cipher[start:pos]}` = {text}",
                walk,
            ])
    return rows


def demo_js_layouts() -> tuple[str, ...]:
    """scripts/build_demo.py's JS_LAYOUTS, read without running the script."""
    source = (ROOT / "scripts" / "build_demo.py").read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and [t.id for t in node.targets if isinstance(t, ast.Name)] == ["JS_LAYOUTS"]:
            value: tuple[str, ...] = ast.literal_eval(node.value)
            return value
    raise AssertionError("no JS_LAYOUTS in scripts/build_demo.py")


def lexicon_row(table_name: str, headword: str) -> list[str]:
    for line in (tables_dir() / table_name).read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if fields[0] == headword:
            return fields
    raise AssertionError(f"{headword} not in {table_name}")


# ======================================================== the document

def test_the_guide_exists_and_the_readme_links_it() -> None:
    assert guide().startswith("# 08 — ")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    design = cc.section(readme, "Design & analysis")
    assert f"- {LINK}" in design


def test_every_fence_starts_at_column_zero() -> None:
    """So the block extractor sees every block (an indented fence would hide
    its commands from the run below)."""
    for line in guide().splitlines():
        assert not re.match(r"^\s+```", line), line


# ================================================= commands: real output

def test_every_keypath_block_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run in order in one directory, so a block can read a draft an earlier
    block wrote. The copy of puzzles/ lets blocks read shipped keys by the
    same paths as from the repository root, and must come out unchanged.
    A heredoc block (docs/10 §3.3) runs with its body on stdin."""
    work = tmp_path / "checkout"
    shutil.copytree(ROOT / "puzzles", work / "puzzles")
    monkeypatch.chdir(work)
    shown = cc.shown_runs(guide())
    assert len(shown) >= 20
    assert {argv[0] for argv, _stdin, _out in shown} == {
        "encode", "decode", "analyze", "lookup", "layouts", "type", "trace"}
    assert sum(stdin is not None for _argv, stdin, _out in shown) >= 2  # M17's Greek
    for argv, stdin, output in shown:
        if "--out" in argv:
            assert "/" not in cc.option(argv, "--out"), argv  # drafts stay in the scratch dir
        stream = io.TextIOWrapper(io.BytesIO((stdin or "").encode("utf-8")), encoding="utf-8")
        monkeypatch.setattr(sys, "stdin", stream)
        capsys.readouterr()
        status = main(argv)
        captured = capsys.readouterr()
        assert captured.err == "", (argv, captured.err)
        assert captured.out == output, argv
        assert status == (1 if "well-formed: no" in output else 0), argv
    for original in (ROOT / "puzzles").rglob("*"):
        if original.is_file():
            copy = work / original.relative_to(ROOT)
            assert copy.read_bytes() == original.read_bytes(), copy


def test_no_fenced_command_goes_unrun() -> None:
    """A command may appear in a fence only as the first line of a
    `$ keypath` block, one command per block."""
    for block in cc.fenced_blocks(guide()):
        lines = block.splitlines()
        rest = lines[1:] if lines and lines[0].startswith("$ keypath ") else lines
        for line in rest:
            assert not line.startswith("$ "), line
            assert not re.match(r"^(\.venv/bin/)?(keypath (encode|decode|analyze|layouts|lookup|type|trace)\b"
                                r"|python\S* |pytest\b)", line), line


def test_ciphertexts_with_shell_metacharacters_go_through_a_file() -> None:
    """docs/07 §7: never a heredoc character in a ciphertext argument
    (docs/10 §3.3: nor in a trace ciphertext)."""
    for argv, _out in cc.shown_commands(guide()):
        if argv[0] in ("decode", "analyze", "trace"):
            positional = [a for i, a in enumerate(argv[1:], 1)
                          if not a.startswith("--") and argv[i - 1] not in ("--key", "--ciphertext-file")]
            for arg in positional:
                assert not set(arg) & cc.HEREDOC_CHARACTERS, argv


def test_inline_keypath_mentions_are_real_commands() -> None:
    mentions = [m for m in INLINE_CODE.findall(prose())
                if re.match(r"^(\.venv/bin/)?keypath\b", m)]
    assert len(mentions) >= 5
    for mention in mentions:
        argv = shlex.split(mention)[1:]
        if not argv:
            continue
        assert argv[0] in _VALUE_FLAGS, mention
        known = _VALUE_FLAGS[argv[0]] | _SWITCH_FLAGS[argv[0]]
        for token in argv[1:]:
            if token.startswith("--"):
                assert token.split("=", 1)[0] in known, mention


def test_every_repository_path_named_exists() -> None:
    named = set(REPO_PATH.findall(guide()))
    assert {"tests/challenge_checks.py", "scripts/build_demo.py", "tests/test_demo.py",
            "tests/test_setting_guide.py", "tables/VERSIONS.md"} <= named
    for path in named:
        if "NN" in path:
            continue  # the new challenge's placeholder, challenge-NN
        assert (ROOT / path).exists(), path


# ================================================ tables: recomputed

def test_the_pack_at_a_glance() -> None:
    rows = rows_by_first_cell("The pack at a glance")
    assert sorted(rows) == [number for number, _folder in challenges()]
    for number, folder in challenges():
        key, cipher = cc.load_key(folder), cc.read(folder, "ciphertext.txt")
        report = analyze(key, cipher)
        units = sum(s["units"] for s in report["segments"])
        forced = sum(s["forced_units"] for s in report["segments"])
        expected = [
            key["source_language"],
            " · ".join(surface_label(s) for s in key["segments"]),
            f"{units} ({forced})",
            f"10^{report['total_keyspace_log10']}",
            f"{report['leaked_chars']}/{report['plaintext_chars']} = {report['leakage']:.3f}",
        ]
        assert rows[number][3:] == expected, number
        assert report["leakage"] < 0.05
        difficulty = re.search(r"^Difficulty: (\w+)\.$", cc.read(folder, "README.md"), re.MULTILINE)
        if difficulty:
            assert rows[number][2] == difficulty.group(1), number


def test_the_surfaces_table() -> None:
    """The live registry (docs/10 §1.9): each milestone that registers a
    layout updates the table in the same commit.  Shape layers (Cangjie,
    Quick: route tail `shape:…`) list the characters that share a code."""
    rows = rows_by_first_cell("The fifteen layouts")
    assert len(registry.registered_layouts()) == 15  # el_greek joins at M17
    assert "Fifteen layouts carry sixteen surfaces." in flat()
    shipped: dict[tuple[str, str], list[str]] = {}
    for number, folder in challenges():
        for segment in cc.load_key(folder)["segments"]:
            names = shipped.setdefault((segment["language"], segment["layout"]), [])
            if number not in names:
                names.append(number)
    assert len(rows) == len(registry.SURFACES) == 16
    for (language, layout), surface in registry.SURFACES.items():
        row = rows[f"`({language}, {layout})`"]
        assert row[1] == code(describe_alphabet(surface.alphabet)), row
        shape = surface.route_tail[0].startswith("shape:")
        assert row[3] == ("same code" if shape else "homophones" if surface.homophone_layer
                          else "1"), row
        assert row[4] == (", ".join(shipped.get((language, layout), [])) or "—"), row


def test_the_fingerprint_characters() -> None:
    """Every character outside a-z, grouped by the layouts whose alphabet has it."""
    layouts = registry.registered_layouts()
    alphabets = {layout: set().union(*(s.alphabet for s in registry.surfaces_with_layout(layout)))
                 for layout in layouts}
    groups: dict[tuple[str, ...], list[str]] = {}
    for char in sorted(set().union(*alphabets.values())):
        if "a" <= char <= "z":
            lacking = [layout for layout in layouts if char not in alphabets[layout]]
            # Cangjie and Quick lack `z`; Greek lacks `q` (the Greek question
            # mark, no letter: docs/10 §7.1)
            assert lacking == (["zh_cangjie", "zh_quick"] if char == "z"
                               else ["el_greek"] if char == "q" else []), char
            continue
        owners = tuple(layout for layout in layouts if char in alphabets[layout])
        groups.setdefault(owners, []).append(char)
    expected = {(" ".join(code(c) for c in chars), ", ".join(f"`{o}`" for o in owners))
                for owners, chars in groups.items()}
    assert {(row[0], row[1]) for row in table("Fingerprints in the alphabet")} == expected
    # Telex and VNI have a `z` key that no syllable types (M18 review)
    from keypath.tables import vi_telex, vi_vni
    for layout, keys in (("vi_telex", vi_telex()), ("vi_vni", vi_vni())):
        assert "z" in alphabets[layout], layout
        assert not any("z" in typed for typed in keys.keys_by_syllable.values()), layout
    # the letter keys no unit types, measured over every unit the tables define
    # (`Surface.units()`); docs/catalog-entry.md's Layouts sentence lists the same
    # gaps (test_v2_docs.GAPS), so the two documents cannot drift apart (M19 review)
    gaps: dict[str, str] = {}
    for layout in layouts:
        typed: set[str] = set()
        for surface in registry.surfaces_with_layout(layout):
            assert surface.units is not None, surface.name
            for keys, _index, _text in surface.units():
                typed |= set(keys)
        missing = "".join(sorted({c for c in alphabets[layout] if "a" <= c <= "z"} - typed))
        if missing:
            gaps[layout] = missing
    assert gaps == {"ja_romaji": "lqvx", "vi_telex": "z", "vi_vni": "fjwz", "zh_jyutping": "qrvx"}
    catalog = " ".join((ROOT / "docs" / "catalog-entry.md").read_text(encoding="utf-8").split())
    stated = {layout: "".join(re.findall(r"`([a-z])`", keys)) for layout, keys in
              re.findall(r"`([a-z_]+)` never types ((?:`[a-z]` ?)+)", catalog)}
    assert stated == gaps
    listed = ", ".join(f"`{layout}` never types " + " ".join(f"`{c}`" for c in letters)
                       for layout, letters in sorted(gaps.items()))
    listed = listed.replace(", `zh_jyutping`", ", and `zh_jyutping`")
    assert ("All but Greek's hold `q`, and all but Cangjie's and Quick's hold `z`, so a `q` "
            "rules Greek out and a `z` rules those two out. Some layouts have a letter key that "
            "no unit types, because no syllable or reading on them holds it: " + listed + ". "
            "Such a letter inside a unit rules that layout out too, and a stream without it "
            "rules nothing out.") in flat()
    assert "all but Cangjie and Quick type `z`" not in flat()
    assert "All fifteen layouts type" not in flat()


def test_the_shape_layouts_section() -> None:
    """§3 "Shape keyboards: Cangjie and Quick" (docs/10 §10 ritual): the
    facts its prose states."""
    section = under("Shape keyboards: Cangjie and Quick")
    for command in ("encode --source-lang zh --layout zh_cangjie", "lookup --layout zh_cangjie",
                    "type --layout zh_cangjie", "type --layout zh_quick", "analyze --key"):
        assert f"\n$ keypath {command}" in section, command  # worked examples, run above
    text = flat()
    assert ("Every layout's alphabet holds `a`–`p` and `r`–`y`. All but Greek's hold `q`, and "
            "all but Cangjie's and Quick's hold `z`, so a `q` rules Greek out and a `z` rules "
            "those two out.") in text
    cangjie, quick = zh_cangjie().candidates_by_code, zh_quick().candidates_by_code
    assert {len(c) for c in cangjie} == {1, 2, 3, 4, 5} and {len(c) for c in quick} == {1, 2}
    # "almost always names one character"; Quick's codes gather "dozens"
    assert sum(1 for chars in cangjie.values() if len(chars) == 1) / len(cangjie) > 0.95
    sizes = sorted(len(chars) for chars in quick.values())
    assert 12 <= sizes[len(sizes) // 2] <= 99
    # "most prefixes of a code are codes too"
    prefixes = [c[:k] for c in cangjie for k in range(1, len(c))]
    assert sum(1 for p in prefixes if p in cangjie) / len(prefixes) > 0.5
    # Quick keeps the code's first and last letters
    assert all(zh_cangjie().code_by_char[ch][0] + zh_cangjie().code_by_char[ch][-1] == code
               for code, chars in quick.items() if len(code) == 2 for ch in chars
               if len(zh_cangjie().code_by_char[ch]) > 2)
    # uncoded characters: a bopomofo letter, 〇, rare ideographs
    for char in ("ㄅ", "〇", "\U00022536"):
        assert char not in zh_cangjie().code_by_char
    assert "Neither layout accepts the bopomofo `readings` option" in text
    # the cut budget: the unit-boundary parse counts of docs/10 §4.2's goldens
    golden = json.loads((ROOT / "tests" / "golden" / "vectors_zh_cangjie.json")
                        .read_text(encoding="utf-8"))
    parses = {row["plaintext"]: row for row in golden["unit_parses"]}
    keys = {t: len(encode(t, source_language="zh", layout="zh_cangjie").ciphertext)
            for t in ("歡迎家", "學而時習之")}
    assert keys == {"歡迎家": 12, "學而時習之": 19}
    assert (parses["歡迎家"]["zh_cangjie"], parses["學而時習之"]["zh_cangjie"]) == (180, 3366)
    assert (parses["歡迎家"]["zh_quick"], parses["學而時習之"]["zh_quick"]) == (13, 89)
    assert ("The twelve keys of 歡迎家 cut into Cangjie codes 180 ways, and the nineteen "
            "of 學而時習之 3,366 ways; on Quick they cut 13 and 89 ways.") in text
    # the x flag: the one x code of 我與你 is 與's
    codes = [zh_cangjie().code_by_char[ch] for ch in "我與你"]
    assert [c for c in codes if "x" in c] == ["hxyc"]
    assert "so `keypath analyze` flags every unit whose code contains one" in text


def test_the_telex_seam_section() -> None:
    """§3 "The Telex/English seam" (docs/10 §6.5, §10 M15): the facts its
    prose states, read from the tables and the code."""
    from keypath.layouts import vi_telex
    from keypath.surfaces import vi
    from keypath.tables import vi_syllables
    from keypath.tables import vi_telex as telex_table

    section = under("The Telex/English seam")
    for command in ("type --layout vi_telex", "encode --source-lang vi",
                    "lookup --layout vi_telex"):
        assert f"\n$ keypath {command}" in section, command  # worked examples, run above
    text = " ".join(section.split())
    grammar = vi_syllables().grammar
    # the modifier and tone keys, as the table has them
    for name, keys in telex_table().keys_by_name.items():
        assert f"`{keys}` {name}" in text, name
    # every English word the prose calls a unit is a syllable; the others are not
    units = "`the`, `to`, `a`, `in`, `on`, `be`, `he`, `my`, `so`, `can`, `man`, `long`, `thing`, `sing`"
    assert units in text
    assert all(w.strip("`") in grammar for w in units.split(", "))
    for word in ("is", "of", "with", "you", "cat", "it", "top", "not", "sat", "mat",
                 "xoong", "boong", "moóc", "voọc", "xooong"):
        assert word not in grammar, word
    assert not any(n.startswith("oo") or "oo" in n for n in vi_syllables().nuclei)
    assert vi_telex.decode_keys("xoong") == "xông" == vi_telex.syllable_for_keys("xoong")
    assert vi_telex.keys_for_syllable("việt") == "vieejt"
    result = encode("the cat sat on the mat", source_language="vi")
    assert (round(result.leakage * 22), result.leakage) == (13, 13 / 22)
    assert "ride in the key: 13 of the 22 characters" in text
    assert [w for k, w in vi.tokenize("the cat sat on the mat") if k == "word" and w not in grammar] == [
        "cat", "sat", "mat"]
    assert "no hop leaves or reaches it" in text
    assert not [pair for pair in registry.HOPS if "vi" in pair]


def test_the_vni_section() -> None:
    """§3 "VNI: the same syllables, marked by digits" (docs/10 §6, §8.2, §10
    ritual): the facts its prose states, read from the tables and the code."""
    from keypath.layouts import vi_telex, vi_vni
    from keypath.tables import vi_syllables

    section = under("VNI: the same syllables, marked by digits")
    for command in ("type --layout vi_vni", "encode --source-lang vi --out draft-vi.json --segments",
                    "lookup --layout vi_vni"):
        assert f"\n$ keypath {command}" in section, command  # worked examples, run above
    text = " ".join(section.split())
    for name, keys in vi_vni_table().keys_by_name.items():
        assert f"`{keys}` {name}" in text, name
    assert registry.LANGUAGES["vi"].default_layout == "vi_telex"
    assert "Telex stays vi's default layout." in text
    # "a toneless syllable in a-z types the same keys on both schemes"
    grammar = vi_syllables().grammar
    ascii_syllables = [t for t in grammar if t.isascii()]
    assert ascii_syllables and all(
        vi_vni.keys_for_syllable(t) == vi_telex.keys_for_syllable(t) == t for t in ascii_syllables)
    # "the switch costs the space at the boundary"
    result = encode("hòa bình hoà hợp", source_language="vi", segments=[
        {"length": 9, "route": "vi", "layout": "vi_telex"},
        {"length": 7, "route": "vi", "layout": "vi_vni"}])
    assert result.leakage == 1 / 16
    assert "the switch costs the space at the boundary (§5)" in text


def test_the_keyboard_twins_section() -> None:
    """§3 "Keyboard twins and puns" (docs/10 §4.3, §8.4, §10 M16): the ETen /
    Dàqiān worked example (run above as blocks), and the facts its prose
    states, read from the tables and the code."""
    from keypath.layouts import zh_daqian as daqian_layout
    from keypath.layouts import zh_eten as eten_layout
    from keypath.lookup import compare_layouts

    section = under("Keyboard twins and puns")
    for command in ("type --layout zh_daqian 檔案", "type --layout zh_eten 檔案",
                    "layouts zh_daqian zh_eten", "lookup --layout zh_eten --top 3 d03 84",
                    "lookup --layout zh_daqian --top 3 d03 84",
                    "encode --source-lang zh --layout zh_eten --out draft.json 貪慾",
                    "encode --source-lang zh --out draft.json 差異"):
        assert f"\n$ keypath {command}\n" in section, command  # worked examples, run above
    text = " ".join(section.split())
    # twins: same readings, same candidate lists, so the same ranks
    for word in ("檔案", "明天見", "植物學"):
        daqian = encode(word, source_language="zh").key
        eten = encode(word, source_language="zh", layout="zh_eten").key
        ranks = [[u["homophone_index"] for w in k["segments"][0]["words"] for u in w["units"]]
                 for k in (daqian, eten)]
        assert ranks[0] == ranks[1], word
    assert "a key's ranks are the same on both (docs/10 §4.3)" in text
    # "Only `3` and `4` agree: they are the tones ˇ and ˋ on both"
    report = compare_layouts("zh_daqian", "zh_eten")
    assert [row["legends"] for row in report["rows"] if not row["differs"]] == [
        ["ˇ", "ˇ"], ["ˋ", "ˋ"]]
    assert "Only `3` and `4` agree: they are the tones ˇ and ˋ on both." in text
    eten_keys = {*zh_eten_table().symbol_to_key.values(), *zh_eten_table().tone_to_key.values()}
    daqian_keys = {*zh_daqian().symbol_to_key.values(), *zh_daqian().tone_to_key.values()}
    assert {"5", "6"} <= daqian_keys - eten_keys and {"'", "="} <= eten_keys - daqian_keys
    assert "ETen never types `5` or `6`, and Dàqiān never types `'` or `=`." in text
    # the one-sided pun: 檔案 on ETen is d0384 = d03 84, and both chunks read
    # on both keyboards, but ㄎㄢˇ ㄚˋ is no word
    assert encode("檔案", source_language="zh", layout="zh_eten").ciphertext == "d0384"
    # "two cuts on each keyboard": the tone keys fix the boundaries after `3`
    # and `4` only; `d 03 84` parses too, its `d` a bare phonetic letter
    # (measured with scripts/analysis.py's unit_parses; M16 review)
    spec = importlib.util.spec_from_file_location("analysis_for_twins", ROOT / "scripts" / "analysis.py")
    assert spec is not None and spec.loader is not None
    analysis = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = analysis  # dataclasses resolve their module
    spec.loader.exec_module(analysis)
    for layout, bare in (("zh_eten", "ㄉ"), ("zh_daqian", "ㄎ")):
        surface = registry.surface("zh", layout)
        assert analysis.unit_parses(surface, "d0384", "keyed") == 2, layout
        assert all(lookup_report([c], layout)["chunks"][0]["surfaces"][0]["well_formed"]
                   for c in ("d", "03", "84")), layout
        assert (eten_layout if layout == "zh_eten" else daqian_layout).reading_for_keys("d") == bare
    assert ("That leaves two cuts on each keyboard: `d03 84`, and `d 03 84`, whose `d` types "
            "only a bare phonetic letter (ㄉ on ETen, ㄎ on Dàqiān).") in text
    for chunk, on_eten, on_daqian in (("d03", "ㄉㄤˇ", "ㄎㄢˇ"), ("84", "ㄢˋ", "ㄚˋ")):
        assert eten_layout.reading_for_keys(chunk) == on_eten
        assert daqian_layout.reading_for_keys(chunk) == on_daqian
    assert not [w for w, r in zh_phrases().readings_by_word.items() if tuple(r) == ("ㄎㄢˇ", "ㄚˋ")]
    assert "no word in `tables/zh_phrases.tsv` reads ㄎㄢˇ ㄚˋ" in text
    assert "ETen types 檔案 (\"a file\") as `d0384`" in text
    assert lexicon_row("zh_en_cedict.tsv", "檔案")[1].split("/")[0] == "file"
    # the two-sided pun: 貪慾 (ETen) and 差異 (Dàqiān), as CC-CEDICT glosses them
    assert lexicon_row("zh_en_cedict.tsv", "貪慾")[1].split("/")[0] == "greed"
    assert lexicon_row("zh_en_cedict.tsv", "差異")[1].split("/")[0] == "difference"
    assert "貪慾 (\"greed\") on ETen and 差異 (\"difference\") on Dàqiān" in text


def test_the_pinyin_jyutping_pun() -> None:
    """§3 "Keyboard twins and puns", extended at M16 (docs/10 §4.4, §8.4):
    the Pinyin/Jyutping `hou2` pun, worked with the tools (run above as
    blocks), and the facts its prose states, read from the tables."""
    from keypath.lookup import compare_layouts

    section = under("Keyboard twins and puns")
    for command in ("layouts zh_pinyin zh_jyutping", "type --layout zh_jyutping 你好",
                    "lookup --layout zh_jyutping --top 3 nei5 hou2",
                    "lookup --layout zh_pinyin --top 3 nei5 hou2",
                    "lookup --layout zh_jyutping --top 8 si1"):
        assert f"\n$ keypath {command}\n" in section, command  # worked examples, run above
    text = " ".join(section.split())
    # "Only the digits differ ... only Jyutping has a `6`"
    report = compare_layouts("zh_pinyin", "zh_jyutping")
    assert [row["key"] for row in report["rows"] if row["differs"]] == list("123456")
    assert [row["legends"] for row in report["rows"] if row["key"] == "6"] == [[None, "6"]]
    assert "Only the digits differ: Pinyin marks its tones with them, Jyutping types them as " \
           "numbers, and only Jyutping has a `6`." in text
    # the pun: well-formed on both, index 0 is 好 of 2 / 侯 of 21
    assert encode("你好", source_language="zh", layout="zh_jyutping").ciphertext == "nei5hou2"
    tops = {}
    for layout in ("zh_jyutping", "zh_pinyin"):
        [nei5, hou2] = [c["surfaces"][0] for c in lookup_report(["nei5", "hou2"], layout)["chunks"]]
        assert hou2["well_formed"]
        tops[layout] = (hou2["candidates"][0]["candidate"], hou2["size"], nei5["well_formed"])
    assert tops == {"zh_jyutping": ("好", 2, True), "zh_pinyin": ("侯", 21, False)}
    assert "index 0 reads 好 of 2 on Jyutping but 侯 of 21 on Pinyin" in text
    assert "`nei5` settles it (check 3): it is no Pinyin syllable" in text
    # "Not every chunk that reads on both keyboards is a pun": si1 / shi1
    si1 = {layout: lookup_report(["si1"], layout, top=100)["chunks"][0]["surfaces"][0]
           for layout in ("zh_jyutping", "zh_pinyin")}
    assert {layout: e["candidates"][0]["candidate"] for layout, e in si1.items()} == {
        "zh_jyutping": "司", "zh_pinyin": "司"}
    assert [c["candidate"] for c in si1["zh_jyutping"]["candidates"]].index("詩") == 7
    assert "詩" not in [c["candidate"] for c in si1["zh_pinyin"]["candidates"]]
    [shi1] = lookup_report(["shi1"], "zh_pinyin", top=100)["chunks"][0]["surfaces"]
    assert ([c["candidate"] for c in shi1["candidates"]].index("詩"), shi1["size"]) == (3, 39)
    from keypath.tables import cedict

    assert "poem" in cedict().glosses_by_trad["詩"]  # 詩 ("poem"), CC-CEDICT
    assert "`si1` is 司 at rank 0 on both" in text
    assert "on Pinyin it is `shi1`, rank 3 of 39" in text
    # the fingerprint bullet: Jyutping ends every unit in a digit 1-6, Pinyin
    # has no 6, and `nei5` is a Jyutping unit and no Pinyin one
    pinyin_alphabet = registry.SURFACES[("zh", "zh_pinyin")].alphabet
    jyutping_alphabet = registry.SURFACES[("zh", "zh_jyutping")].alphabet
    assert "6" in jyutping_alphabet - pinyin_alphabet
    assert all(r[-1] in "123456" for r in zh_jyutping_table().candidates_by_reading)
    fingerprints = " ".join(under("Fingerprints in the alphabet").split())
    assert ("Jyutping does too, but its tones run from `1` to `6`, and Pinyin has no `6`. "
            "Their spellings differ as well: `nei5` is a Jyutping unit and no Pinyin one") in (
        fingerprints)
    layouts = registry.registered_layouts()
    owners = {d: [lay for lay in layouts
                  if any(d in s.alphabet for s in registry.surfaces_with_layout(lay))]
              for d in "1456"}
    assert (len(owners["1"]), len(owners["5"]), len(owners["6"])) == (8, 7, 6)
    assert ("A digit alone is weak evidence, because eight layouts type `1`–`4` (seven type "
            "`5`, and six type `6`).") in fingerprints


def test_the_kana_section() -> None:
    """§3 "JIS kana: Japanese on the kana keys" (docs/10 §5, §3.3, §10 M16):
    its worked example (run above as blocks, and shell-safe by §3.3), and
    the facts its prose states, read from the tables and the code."""
    from keypath.layouts import ja_kana as kana_layout
    from keypath.tables import ja_kana as kana_table

    section = under("JIS kana: Japanese on the kana keys")
    for command in ("layouts ja_kana", "type --layout ja_kana むずかしい日本語",
                    "type --layout ja_romaji むずかしい日本語",
                    "encode --source-lang ja --layout ja_kana --out draft-kana.json 紙",
                    "analyze --key draft-kana.json tn",
                    "lookup --layout ja_kana --top 3 '\\r[tde' 's4g(4' '4['"):
        assert f"\n$ keypath {command}\n" in section, command  # worked examples, run above
    text = " ".join(section.split())
    rows = kana_table().keys_by_kana
    assert (rows["が"], rows["ぱ"]) == ("t[", "f]")
    assert "a voiced kana is its base key followed by `[` (が is `t[`)" in text
    shifted = [k for k in kana_layout.legends() if not k.islower() and k not in "0123456789"
               and k not in "`-=[]\\;',./"]
    assert sorted(shifted) == sorted("&()*+VZ") and "Shift gives seven more" in text
    assert (kana_layout.legends()["1"], kana_layout.legends()["3"]) == ("ぬ", "あ")
    assert "Its digits are kana (`1` is ぬ, `3` is あ)" in text
    # the same words and ranks as ja_romaji; keyed only
    for word in ("紙", "日本語", "東京"):
        kana = encode(word, source_language="ja", layout="ja_kana").key
        romaji = encode(word, source_language="ja", layout="ja_romaji").key
        ranks = [[u.get("homophone_index") for w in k["segments"][0]["words"] for u in w["units"]]
                 for k in (kana, romaji)]
        assert ranks[0] == ranks[1], word
    assert registry.SURFACES[("ja", "ja_kana")].selector_modes == ("keyed",)
    assert "`--selector-mode inline` is an error on `ja_kana`" in text
    # the shell set: every one of these kana keys is a shell character
    for key in ("\\", "[", "]", "&", "*", "(", ")"):
        assert key in cc.HEREDOC_CHARACTERS and key in kana_layout.ALPHABET, key
    assert (kana_layout.legends()["\\"], kana_layout.legends()["&"]) == ("む", "ゃ")
    assert "(`' \" $ \\ ; [ ] & ( ) * |` and the backtick)" in text
    assert "Unquoted, the shell would drop the backslash of `\\r[tde` and stop at the `(` of " \
           "`s4g(4`." in text
    assert shlex.split("lookup \\r[tde")[-1] == "r[tde"
    assert encode("ゔ", source_language="ja", layout="ja_kana").ciphertext == ""  # a literal
    assert "ゔ" not in rows


def test_the_romaji_kana_pun() -> None:
    """§3 "Keyboard twins and puns", extended at M16 (docs/10 §5): romaji and
    kana are twins; kana's 力 `ato` reads あと (後) on romaji."""
    from keypath.layouts import ja_kana as kana_layout

    section = under("Keyboard twins and puns")
    for command in ("type --layout ja_kana 力", "lookup --layout ja_kana --top 3 ato",
                    "lookup --layout ja_romaji --top 3 ato", "lookup --layout ja_romaji 's4g(4'"):
        assert f"\n$ keypath {command}\n" in section, command  # worked examples, run above
    text = " ".join(section.split())
    assert "Romaji and kana are twins too (docs/10 §5)" in text
    legends = kana_layout.legends()
    assert all(c in legends for c in "abcdefghijklmnopqrstuvwxyz")
    assert "Every lowercase letter is a kana key" in text
    assert encode("力", source_language="ja", layout="ja_kana").ciphertext == "ato"
    [kana] = lookup_report(["ato"], "ja_kana")["chunks"][0]["surfaces"]
    [romaji] = lookup_report(["ato"], "ja_romaji")["chunks"][0]["surfaces"]
    assert (kana["reading"], kana["candidates"][0]["candidate"]) == ("ちから", "力")
    assert (romaji["reading"], romaji["candidates"][0]["candidate"]) == ("あと", "後")
    from keypath.tables import jmdict

    assert jmdict().glosses_by_word["力"][0] == "force" and "strength" in jmdict().glosses_by_word["力"]
    assert "after" in jmdict().glosses_by_word["後"]
    assert "Kana types 力 (\"strength\") as `ato`" in text
    assert "whose rank 0 is 後 (\"after\")" in text
    romaji_alphabet = registry.SURFACES[("ja", "ja_romaji")].alphabet
    assert "(" not in romaji_alphabet and not any(c.isupper() for c in romaji_alphabet)


def test_the_greek_section() -> None:
    """§3 "Greek: the accent before the letter" (docs/10 §7.1, §3.2, §3.3,
    §7.3, §10 M17): its worked examples (run above as blocks, shell-safe by
    §3.3, the `;` ciphertexts through a quoted heredoc) and the facts its
    prose states, read from the tables and the code."""
    from keypath.layouts import el_greek as greek_layout
    from keypath.layouts import ja_kana as kana_layout
    from keypath.layouts import ru_jcuken as jcuken_layout
    from keypath.layouts import zh_daqian as daqian_layout
    from keypath.layouts import zh_eten as eten_layout
    from keypath.normalize import normalize
    from keypath.tables import el_en as el_en_table
    from keypath.tables import el_greek as el_greek_table

    section = under("Greek: the accent before the letter")
    for command in (
        "layouts el_greek",
        'type --layout el_greek "Καλημέρα ΟΔΟΣ προϊόν ΚΑΪ\u0301ΚΙ"',
        "lookup --layout el_greek 'u;alassa' 'kal;b' lheu",
        "encode --source-lang en --out draft-el.json --segments "
        "'[{\"length\":6,\"route\":\"zh\",\"layout\":\"zh_daqian\"},"
        "{\"length\":3,\"route\":\"el\"}]' \"light sun\"",
        "decode --key draft-el.json --ciphertext-file - <<'EOF'\nej;;hliow\nEOF",
        "encode --source-lang el --route en --out probe.json γάτα",
        "encode --source-lang en --route el --out draft-el.json cat",
        "trace --key draft-el.json --ciphertext-file - <<'EOF'\ng;ata\nEOF",
        'encode --source-lang en --route el --out draft-el.json "sea friend"',
    ):
        assert f"\n$ keypath {command}\n" in section, command  # worked examples, run above
    text = " ".join(section.split())
    rows = el_greek_table().keys_by_letter
    # the letters and the dead keys
    one_key = [letter for letter, keys in rows.items() if len(keys) == 1]
    assert len(one_key) == 25 and "ς" in one_key
    assert "Each of the 25 unaccented letters has a key of its own, final ς included" in text
    assert [rows[c] for c in "αθψς"] == ["a", "u", "c", "w"]
    assert "α is `a`, θ is `u`, ψ is `c` and ς is `w`" in text
    assert (rows["ά"], rows["ϊ"], rows["ΐ"]) == (";a", ":i", "Wi")
    assert "The tonos is `;` (ά is `;a`), the dialytika is `:`, Shift-`;` (ϊ is `:i`), " \
           "and both together are `W`, Shift-`w` (ΐ is `Wi`)." in text
    alphabet = registry.SURFACES[("el", "el_greek")].alphabet
    assert "q" not in alphabet and "q" not in greek_layout.legends()
    assert "`q` types the Greek question mark, which is no letter, so it never occurs" in text
    assert greek_layout.dead_keys() == {";": tuple("aehioyv"), ":": ("i", "y"), "W": ("i", "y")}
    assert "Each is followed by a vowel key it accents, `;` by `a e h i o y v`, `:` and `W` " \
           "by `i y`." in text
    # bijective, lowercased, Final_Sigma, the second NFC
    surface = registry.SURFACES[("el", "el_greek")]
    assert not surface.homophone_layer and surface.selector_modes == ("keyed",)
    assert "The layout is bijective, like ЙЦУКЕН: one unit per word, one candidate, no index." \
           in text
    assert normalize("ΟΔΟΣ", "el") == "οδος" and normalize("ΚΑΪ\u0301ΚΙ", "el") == "καΐκι"
    assert normalize("ΚΑΪ\u0301ΚΙ".lower(), "el") == "καΐκι" != "ΚΑΪ\u0301ΚΙ".lower()
    assert "ΚΑΪ\u0301ΚΙ becomes καΐκι, one word, and no stray accent rides in the key" in text
    # every run of a-z without q reads, as on en_identity
    assert all(len(rows[greek_layout.word_for_keys(c)]) == 1 for c in "abcdefghijklmnoprstuvwxyz")
    assert "Every run of lowercase letters other than `q` reads on Greek" in text
    assert greek_layout.word_for_keys("lheu") == "ληεθ"
    assert "ληεθ" not in el_en_table().translations_by_el
    # `;` on the other layouts, and the `;;` message
    assert [m.legends()[";"] for m in (daqian_layout, jcuken_layout, eten_layout, kana_layout)] \
        == ["ㄤ", "ж", "ㄗ", "れ"]
    assert "Dàqiān, ЙЦУКЕН, ETen and kana type `;` too, as ㄤ, ж, ㄗ and れ." in text
    result = encode("light sun", source_language="en", segments=[
        {"length": 6, "route": "zh", "layout": "zh_daqian"}, {"length": 3, "route": "el"}])
    assert result.ciphertext == "ej;;hliow" == (
        encode("光", source_language="zh").ciphertext + greek_layout.keys_for_word("ήλιος"))
    assert encode("light", source_language="en", route_language="zh").ciphertext == "ej;"
    assert encode("sun", source_language="en", route_language="el").ciphertext == ";hliow"
    assert daqian_layout.legends()[";"] == "ㄤ" and greek_layout.legends()[";"] == "΄"
    assert "(光, which ends in ㄤ) and its second in Greek (ήλιος, which starts with the tonos)" \
        in text
    # the hop's rank-0 quirks (docs/10 §7.3)
    el_en = el_en_table()
    assert lexicon_row("el_en_freedict.tsv", "γάτα")[2] == "queen/cat"
    assert "`tables/el_en_freedict.tsv` translates γάτα (\"cat\") as queen/cat" in text
    assert el_en.candidates_by_en["cat"] == ("γάτα", "γάτος", "γατί")
    assert "cat's Greek list is γάτα/γάτος/γατί" in text
    cat = encode("cat", source_language="en", route_language="el")
    [cat_word] = cat.key["segments"][0]["words"]
    assert cat.ciphertext == greek_layout.keys_for_word("γάτα") == "g;ata"
    assert cat_word["translation"] == {"tier": 1, "index": 1}
    assert el_en.translations_by_el["γάτα"].index("cat") == 1
    assert len(el_en.translations_by_el["γάτα"]) == 2
    assert "index 1 of 2" in text
    assert el_en.candidates_by_en["queen"][0] == "βασίλισσα"
    assert "its Greek list starts with βασίλισσα" in text
    assert el_en.translations_by_el["θάλασσα"] == ("sea",)
    assert lexicon_row("el_en_freedict.tsv", "φίλος")[2] == "friend/mate/buddy"
    assert "θάλασσα's only translation is sea, and φίλος reads friend/mate/buddy" in text
    sea_friend = encode("sea friend", source_language="en", route_language="el")
    assert sea_friend.ciphertext == "".join(map(greek_layout.keys_for_word, ("θάλασσα", "φίλος")))
    records = [w["translation"] for w in sea_friend.key["segments"][0]["words"]]
    assert records == [{"tier": 1, "index": 0}, {"tier": 1, "index": 0}]
    assert [len(el_en.translations_by_el[w]) for w in ("θάλασσα", "φίλος")] == [1, 3]
    assert "Its key records sea at index 0 of 1 and friend at index 0 of 3." in text
    # docs/10 §10 M18: no el→X route, and no hop whose list the site does
    # not ship (es, ru and zh reach Greek only through their hops into English)
    assert "The public site ships the en→el lists only, so a challenge that must be checkable there " \
           "types Greek from English alone: never from es, ru or zh through English, whose hops into " \
           "English the site does not ship, and never from Greek into another language (docs/10 §10 M18)." in text
    assert "or from es, ru or zh through English" not in text


def test_the_lowercased_and_bijective_languages() -> None:
    """§2 names the lowercased languages and §3 the bijective surfaces'
    languages, live (el joins both at M17, docs/10 §3.2)."""
    from keypath.normalize import LOWERCASE_LANGUAGES

    assert sorted(LOWERCASE_LANGUAGES) == ["el", "en", "es", "ru", "vi"]
    assert "(docs/06 §5: NFC, lowercase for en, es, ru, vi and el, spaces collapsed)" in flat()
    bijective = {language for (language, _layout), surface in registry.SURFACES.items()
                 if not surface.homophone_layer}
    assert bijective == {"ko", "ru", "es", "en", "vi", "el"}
    assert "The ko, ru, es, en, vi and el surfaces are bijective" in flat()


def test_the_registered_hops_sentence() -> None:
    """§6 names every registered hop pair once (el↔en from M17)."""
    pairs = {tuple(sorted((a, b))) for a, b in registry.HOPS}
    assert all((b, a) in registry.HOPS for a, b in registry.HOPS)
    named = ", ".join(f"{a}↔{b}" for a, b in [
        ("es", "en"), ("zh", "en"), ("ja", "en"), ("ko", "en"), ("ru", "en"), ("el", "en")])
    assert {tuple(sorted(p.split("↔"))) for p in named.split(", ")} == pairs
    assert "The registered hops are es↔en, zh↔en, ja↔en, ko↔en, ru↔en and el↔en." in flat()


def test_the_translated_words() -> None:
    rows = table("How the encoder picks")
    expected = [[number, *row] for number, folder in challenges() for row in translated_words(folder)]
    assert rows == expected
    # docs/10 §1.9: the table follows the pack as shipped; M18's 11 adds fourteen
    pack_one = [row for row in rows if row[0] <= "06"]
    assert (len(pack_one), len(rows) - len(pack_one)) == (6, 14)
    assert "These are the pack's translated words, six in 02–06 and fourteen in 11:" in flat()
    eleven = {row[1]: row[4] for row in rows if row[0] == "11"}
    assert [word for word, walk in eleven.items() if "(0 of " not in walk] == ["me", "at"]
    assert "(1 of μου's 3) and 'at' (4 of σε's 6)" in flat()


def test_the_pick_depths() -> None:
    rows = rows_by_first_cell("7. Candidate depth")
    assert sorted(rows) == [number for number, _folder in challenges()]
    for number, folder in challenges():
        found = picks(folder)
        deepest: list[tuple[str, int, int]] = []
        for pick in sorted(found, key=lambda p: -p[1]):
            if pick not in deepest:
                deepest.append(pick)
        shown = ", ".join(f"{c} {rank}/{size}" for c, rank, size in deepest[:2]) or "—"
        assert rows[number][1:4] == [str(len(found)), str(sum(1 for p in found if p[1] == 0)), shown], number


def test_the_tables_each_key_reads() -> None:
    rows = rows_by_first_cell("Question 3: the tables each key reads")
    assert sorted(rows) == [number for number, _folder in challenges()]
    versions = (ROOT / "tables" / "VERSIONS.md").read_text(encoding="utf-8")
    for number, folder in challenges():
        declared = sorted(cc.declared_tables(cc.load_key(folder)))
        assert rows[number][1] == ", ".join(f"`{name}`" for name in declared), number
        assert all(f"- {name}: " in versions for name in declared)


# ================================================ prose: the facts cited

def test_the_joiner_languages() -> None:
    # vi joins at M15, el at M17 (docs/10 §3.2)
    assert sorted(SPACED) == ["el", "en", "es", "ko", "ru", "vi"]
    assert "source language (en, es, ko, ru, vi or el)" in flat()


def test_every_phonetic_key_alone_is_a_daqian_unit() -> None:
    surface = registry.surface("zh", "zh_daqian")
    assert surface is not None
    symbols = zh_daqian().symbol_to_key
    assert len(symbols) == 37
    for symbol, key in symbols.items():
        # well-formed alone, and the letter is a candidate of its own reading
        assert symbol in surface.unit_candidates(key, "keyed").candidates, key
    assert surface.unit_candidates("d", "keyed").candidates == ("ㄎ",)
    assert "every phonetic key alone is a well-formed Dàqiān unit" in flat()


def test_same_text_different_depth() -> None:
    text = "都是相似的"

    def ranks(layout: str) -> list[int]:
        key = encode(text, source_language="zh", layout=layout).key
        return [u["homophone_index"] for w in key["segments"][0]["words"] for u in w["units"]]

    assert ranks("zh_pinyin") == [0, 0, 0, 3, 1]
    assert ranks("ko_dubeolsik") == [5, 9, 1, 19, 1]
    assert "The Pinyin key picks ranks 0, 0, 0, 3 and 1; the hanja key picks 5, 9, 1, 19 and 1." in flat()
    pinyin = registry.surface("zh", "zh_pinyin")
    hanja = registry.surface("zh", "ko_dubeolsik")
    assert pinyin is not None and hanja is not None
    yi4 = pinyin.unit_candidates("yi4", "keyed").candidates
    yeok = hanja.unit_candidates("dur", "keyed")
    assert (yi4.index("亦"), len(yi4)) == (12, 215)
    assert (yeok.reading, yeok.candidates.index("亦"), len(yeok.candidates)) == ("역", 1, 83)
    assert "亦 is rank 12 of 215 under Pinyin `yi4` but rank 1 of 83 under hanja 역 (`dur`)" in flat()


def test_the_lexicon_rows_quoted() -> None:
    text = flat()
    assert lexicon_row("es_en_freedict.tsv", "gato")[2] == "jack/cat"
    assert "translates gato as jack/cat" in text
    assert lexicon_row("ru_en_freedict.tsv", "собака")[2] == "at/dog/commercial at/at symbol/hound/watchdog timer"
    assert "translates собака as at/dog/commercial at/at symbol/hound/watchdog timer" in text
    assert lexicon_row("zh_en_cedict.tsv", "插孔")[1] == "jack/socket"
    assert "插孔, which CC-CEDICT glosses jack/socket" in text
    assert lexicon_row("ru_en_freedict.tsv", "вода")[2] == "drink/waters/spa/ade/dihydrogen monoxide"
    assert "вода's translations (drink/waters/spa/ade/dihydrogen monoxide)" in text
    assert lexicon_row("ru_en_freedict.tsv", "водный")[2] == "water/aqueous"


def test_gato_and_sobaka_walk_back() -> None:
    """The probe keys' chains: gato's es>zh key picks 插 and 孔 at rank 1 with
    translation indices 0; собака is deep in the Russian list for 'at'."""
    result = encode("gato", source_language="es", route_language="zh")
    word = result.key["segments"][0]["words"][0]
    assert [u["homophone_index"] for u in word["units"]] == [1, 1]
    assert [r["index"] for r in word["translations"]] == [0, 0]
    at = registry.HOPS[("ru", "en")].edge.backward("at")
    assert (at.index("собака"), len(at)) == (7, 9)
    assert "собака is rank 7 of the 9 Russian words for 'at'" in flat()


def test_go_has_no_exact_gloss() -> None:
    glosses = [line.split("\t")[1].split("/") for line in
               (tables_dir() / "zh_en_cedict.tsv").read_text(encoding="utf-8").splitlines()[1:]]
    assert not any("go" in entry for entry in glosses)
    assert lexicon_row("zh_en_cedict.tsv", "去")[1].split("/")[0] == "to go"
    assert registry.HOPS[("ko", "en")].edge.forward("가다") == ("to go",)
    assert "no CC-CEDICT entry has the gloss go" in flat()


def test_rank_zero_both_ways() -> None:
    ru_en = registry.HOPS[("ru", "en")].edge
    for russian, english in (("чай", "tea"), ("друг", "friend"), ("семья", "family")):
        assert ru_en.forward(russian)[0] == english
        assert ru_en.backward(english)[0] == russian
        assert f"{russian} → {english} and {english} → {russian}" in flat()
    en_zh = registry.HOPS[("en", "zh")].edge
    assert (en_zh.forward("friend").index("朋"), len(en_zh.forward("friend"))) == (4, 94)


def test_the_readings_the_encoder_types() -> None:
    """說 is typed shuo1 and 不 bu2 in the Analects line; 來 is 래 as hanja."""
    pinyin = encode("不亦說乎", source_language="zh", layout="zh_pinyin").ciphertext
    assert pinyin == "bu2yi4shuo1hu1"
    assert encode("來", source_language="zh", layout="ko_dubeolsik").ciphertext == "fo"
    assert encode("歷史", source_language="zh", layout="ko_dubeolsik").ciphertext == "durtk"
    text = flat()
    assert "說 in 不亦說乎 is typed `shuo1`, not yue4" in text
    assert "不 before a fourth tone is `bu2`" in text


def test_the_pack_line_and_the_heredoc_characters() -> None:
    """docs/10 §3.3 (M16): the shell set is docs/07 §7's heredoc list plus
    `& ( ) * |`."""
    assert f"> {cc.PACK_LINE}" in guide()
    assert "(`' \" $ \\ ; [ ] & ( ) * |` and the backtick; docs/07 §7's heredoc list, " \
           "extended by docs/10 §3.3)" in flat()
    assert cc.HEREDOC_CHARACTERS == frozenset("'\"$\\;[]&()*|`")


def _documents_with_keypath_lines() -> list[tuple[str, str]]:
    """docs/08 and the solve paths of challenges 07–12 (docs/10 §3.3; the
    frozen solve paths 01–06 keep their v2.0 tests)."""
    docs = [("docs/08", guide())]
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        number = int(folder.name.removeprefix("challenge-"))
        if 7 <= number <= 12 and (folder / "solve-path.md").is_file():
            docs.append((folder.name, (folder / "solve-path.md").read_text(encoding="utf-8")))
    return docs


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_every_keypath_line_is_shell_safe() -> None:
    """docs/10 §3.3: every `$ keypath` line (every argument, not only the
    ciphertexts) passes (i) — no shell-set character outside its quoted
    spans — and (ii) — shlex.split equals bash's own parse."""
    checked = 0
    for name, doc in _documents_with_keypath_lines():
        for rest in cc.keypath_lines(doc):
            assert cc.shell_problems(rest) == [], (name, rest)
            checked += 1
    assert checked >= 57


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_the_shell_checks_catch_what_s3_3_names() -> None:
    """(i) catches `\\r[tde`, whose backslash both parsers silently drop;
    (ii) catches the `;` split of `kalhm;era` and the `(` syntax error of
    `s4g(4`; single quotes make each safe."""
    rest = "lookup --layout ja_kana \\r[tde"
    assert shlex.split(rest)[-1] == cc.bash_words(rest)[-1] == "r[tde"  # type: ignore[index]
    assert cc.shell_problems(rest) == ["(i) unquoted shell characters ['\\\\', '[']"]
    semicolon = cc.shell_problems("lookup --layout el_greek kalhm;era")
    assert semicolon[0] == "(i) unquoted shell characters [';']"
    assert semicolon[1].startswith("(ii) shlex gives ['lookup', '--layout', 'el_greek', "
                                   "'kalhm;era'], bash ")
    assert cc.bash_words("lookup --layout ja_kana s4g(4") is None  # a bash syntax error
    assert len(cc.shell_problems("lookup --layout ja_kana s4g(4")) == 2
    for quoted in ("lookup --layout ja_kana '\\r[tde'", "lookup --layout ja_kana 's4g(4'",
                   'type --layout vi_vni "hòa hoà"'):
        assert cc.shell_problems(quoted) == [], quoted
    assert cc.unquoted_shell_characters('lookup "a$b"') == ['"', "$", '"']
    assert cc.unquoted_shell_characters("lookup 'open") == ["'"]
    # M17: the quoted heredoc (§3.3's transport for a `;` ciphertext) is a
    # redirection, not an argument; an unquoted one fails (ii)
    heredoc = "decode --key draft-el.json --ciphertext-file - <<'EOF'"
    assert cc.shell_problems(heredoc) == []
    assert cc.bash_words(heredoc + "\nEOF") == shlex.split(heredoc)[:-1]
    unquoted = cc.shell_problems("decode --key draft-el.json --ciphertext-file - <<EOF")
    assert len(unquoted) == 1 and unquoted[0].startswith("(ii) shlex gives [")


def test_the_heredoc_block_parser() -> None:
    """cc.shown_runs: a `$ keypath` line ending in ` <<'EOF'` takes the
    block's lines up to `EOF` as stdin (LF-terminated) and the rest as its
    output; the heredoc feeds only `--ciphertext-file -`."""
    doc = ("```\n$ keypath decode --key k.json --ciphertext-file - <<'EOF'\nej;;hliow\nEOF\n"
           "light sun\n```\n\n```\n$ keypath lookup --layout el_greek 'g;ata'\nout\n```\n")
    assert cc.shown_runs(doc) == [
        (["decode", "--key", "k.json", "--ciphertext-file", "-"], "ej;;hliow\n", "light sun\n"),
        (["lookup", "--layout", "el_greek", "g;ata"], None, "out\n"),
    ]
    assert cc.shown_commands(doc) == [(argv, out) for argv, _stdin, out in cc.shown_runs(doc)]
    with pytest.raises(AssertionError, match="no closing EOF"):
        cc.shown_runs("```\n$ keypath decode --key k.json --ciphertext-file - <<'EOF'\nx\n```\n")
    with pytest.raises(AssertionError, match="feeds only"):
        cc.shown_runs("```\n$ keypath decode --key k.json <<'EOF'\nx\nEOF\nx\n```\n")
    assert "A block whose first line ends in `<<'EOF'` runs with the lines up to `EOF` on " \
           "stdin, as in the Greek section (§3)." in flat()
    # every docs/08 heredoc carries a ciphertext holding a shell character
    runs = [(argv, stdin) for argv, stdin, _out in cc.shown_runs(guide()) if stdin is not None]
    assert [argv[0] for argv, _stdin in runs] == ["decode", "trace"]
    assert all(set(stdin) & cc.HEREDOC_CHARACTERS for _argv, stdin in runs)


def test_the_demo_facts() -> None:
    layouts = demo_js_layouts()
    assert layouts == ("zh_daqian", "zh_pinyin", "es_accent", "ko_dubeolsik", "ru_jcuken")
    listed = ", ".join(f"`{layout}`" for layout in layouts[:-1]) + f" and `{layouts[-1]}`"
    assert f"The page's JS reads {listed}" in flat()
    # docs/10 §1.6, §1.9: the demo is frozen at challenges 01-06, which
    # name the seven v2.0 layouts; later layouts are the public site's
    unread = [layout for layout in V2_LAYOUTS if layout not in layouts]
    assert unread == ["ja_romaji", "en_identity"]
    for n in range(1, 7):  # the demo's challenges, docs/10 §1.6
        segments = cc.load_key(cc.puzzle_dir(f"challenge-{n:02d}"))["segments"]
        assert not {segment["layout"] for segment in segments} & set(unread), n
        records = [r for segment in segments for word in segment["words"]
                   for r in [word.get("translation"), *word.get("translations", [])] if r]
        assert all(r["tier"] != 2 for r in records), n
    assert "no challenge among 01–06 uses `ja_romaji`, `en_identity` or a tier-2 record" in flat()
    assert ("`demo/index.html` decodes challenges 01–06 only (docs/10 §1.6); "
            "later challenges are checked on the public site") in flat()
    assert "the offline demo, frozen at challenges 01–06, reads neither (§10)" in flat()


def test_the_v2_solve_path_erratum() -> None:
    """docs/10 §1.9: solve paths 01–06 describe the seven v2.0 layouts; their
    tests evaluate those statements over V2_LAYOUTS."""
    assert len(V2_LAYOUTS) == 7
    erratum = " ".join(under("Erratum: the solve paths describe v2.0").split())
    assert "Solve paths 01–06 describe the seven layouts of v2.0 (tag v2.0)." in erratum
    # each later layout that falsifies a statement is listed (docs/10 §1.9):
    # v2.3's vi_vni types a `2`, and reads 04's `cha2` as chà; v2.4's
    # zh_eten types a `2` (ˊ), but does not read `cha2`
    later_with_2 = [layout for layout in registry.registered_layouts()
                    if layout not in V2_LAYOUTS
                    and any("2" in s.alphabet for s in registry.surfaces_with_layout(layout))]
    assert later_with_2 == ["vi_vni", "zh_eten", "zh_jyutping", "ja_kana"]
    assert ('v2.3, `vi_vni`: 04 says "Four of the seven layouts have a `2`". VNI types a `2` '
            "too (the huyền tone), so five layouts do, and `cha2` is well-formed there, as the "
            "Vietnamese syllable chà.") in erratum
    assert ("v2.4, `zh_eten`: ETen types a `2` too (the tone ˊ), so six layouts have one. "
            "`cha2` is not well-formed there: it reads ㄒㄏㄚˊ, which is no syllable.") in erratum
    [eten] = lookup_report(["cha2"], "zh_eten")["chunks"][0]["surfaces"]
    assert not eten["well_formed"] and "'ㄒㄏㄚˊ', which is not a syllable" in eten["error"]
    assert zh_eten_table().tone_to_key["ˊ"] == "2"
    # v2.4's zh_jyutping types a `2` (Cantonese tone 2) and does not read
    # `cha2` either: no reading is spelled `cha`, and 茶 is caa4
    assert ("v2.4, `zh_jyutping`: Jyutping types a `2` too (Cantonese tone 2), so seven "
            "layouts have one. `cha2` is not well-formed there: no Jyutping reading is "
            "spelled `cha` (茶 is `caa4`).") in erratum
    [jyutping] = lookup_report(["cha2"], "zh_jyutping")["chunks"][0]["surfaces"]
    assert not jyutping["well_formed"] and "is not a Jyutping reading" in jyutping["error"]
    assert not [r for r in zh_jyutping_table().candidates_by_reading if r[:-1] == "cha"]
    assert zh_jyutping_table().reading_by_char["茶"] == "caa4"
    # Jyutping falsifies none of 01-06's other statements: no capital (03),
    # and 05's `lheu` is no Jyutping unit (it has no tone digit)
    for layout in ("zh_eten", "zh_jyutping"):
        assert not any(c.isupper() for s in registry.surfaces_with_layout(layout)
                       for c in s.alphabet), layout
        assert not lookup_report(["lheu"], layout)["chunks"][0]["surfaces"][0]["well_formed"]
    # ETen falsifies none of 01-06's other statements: no capital (03), and
    # 05's `lheu` is no ETen unit
    assert not any(c.isupper() for s in registry.surfaces_with_layout("zh_eten") for c in s.alphabet)
    assert not lookup_report(["lheu"], "zh_eten")["chunks"][0]["surfaces"][0]["well_formed"]
    # v2.4's ja_kana (docs/10 §1.9): kana types capitals V Z, a `2` (ふ),
    # reads `cha2` as そくちふ and `lheu` as りくいな, neither a word
    assert ("v2.4, `ja_kana`: 03 says `ko_dubeolsik` is the only layout whose alphabet has "
            "capitals. Kana types `V` (ゐ) and `Z` (っ) with Shift, so two layouts do, though "
            "03's `E`, `R`, `Q` and `T` are still Dubeolsik's alone. Kana types a `2` too (ふ), "
            "so eight layouts have one, and `cha2` is well-formed there, as the kana そくちふ, "
            "which is no word. 05 says `lheu` reads as a word on one layout only; it also "
            "parses on `ja_kana`, as the kana りくいな, which is no word either.") in erratum
    from keypath.layouts import ja_kana as kana_layout
    from keypath.tables import skk

    capital_layouts = [layout for layout in registry.registered_layouts()
                       if any(c.isupper() for s in registry.surfaces_with_layout(layout)
                              for c in s.alphabet)]
    assert capital_layouts == ["ko_dubeolsik", "ja_kana", "el_greek"]
    kana_capitals = sorted(c for c in registry.SURFACES[("ja", "ja_kana")].alphabet if c.isupper())
    assert kana_capitals == ["V", "Z"]
    assert [kana_layout.legends()[c] for c in kana_capitals] == ["ゐ", "っ"]
    assert not set("ERQT") & set(kana_capitals)
    assert kana_layout.legends()["2"] == "ふ"
    for chunk, kana in (("cha2", "そくちふ"), ("lheu", "りくいな")):
        [entry] = lookup_report([chunk], "ja_kana")["chunks"][0]["surfaces"]
        assert (entry["well_formed"], entry["reading"], entry["identity"]) == (True, kana, True)
        assert kana not in skk().valid_readings and kana not in skk().readings_by_word
    # v2.5's el_greek (docs/10 §1.9): Greek types the capital W (ΐ is `Wi`),
    # no `2`, and reads `lheu` as ληεθ, no word
    assert ("v2.5, `el_greek`: Greek types `W` (the dialytika-tonos, ΐ is `Wi`) with Shift, "
            "so three layouts have capitals, though 03's `E`, `R`, `Q` and `T` are still "
            "Dubeolsik's alone. Greek types no `2`. `lheu` also parses on `el_greek`, as ληεθ, "
            "which is no word.") in erratum
    from keypath.layouts import el_greek as greek_layout
    from keypath.tables import el_en as el_en_table

    greek_capitals = sorted(c for c in registry.SURFACES[("el", "el_greek")].alphabet
                            if c.isupper())
    assert greek_capitals == ["W"] and greek_layout.keys_for_word("ΐ") == "Wi"
    assert not set("ERQT") & set(greek_capitals)
    assert "2" not in registry.SURFACES[("el", "el_greek")].alphabet
    [entry] = lookup_report(["lheu"], "el_greek")["chunks"][0]["surfaces"]
    assert (entry["well_formed"], entry["reading"], entry["identity"]) == (True, "ληεθ", True)
    assert "ληεθ" not in el_en_table().translations_by_el
    [entry] = lookup_report(["cha2"], "el_greek")["chunks"][0]["surfaces"]
    assert not entry["well_formed"]
    assert "Four of the seven layouts have a `2`" in cc.read(
        cc.puzzle_dir("challenge-04"), "solve-path.md").replace("\n", " ")
    [entry] = lookup_report(["cha2"], "vi_vni")["chunks"][0]["surfaces"]
    assert (entry["well_formed"], entry["reading"]) == (True, "chà")
    assert vi_vni_table().tone_keys["\u0300"] == "2"   # huyền


def test_the_erratum_lists_every_later_layout_that_falsifies_a_statement() -> None:
    """docs/10 §1.9: each milestone that falsifies a v2.0 solve-path statement
    adds it to the erratum.  The three statements 01–06 make about the set
    of layouts (03: only Dubeolsik types capitals; 04: four layouts type a
    `2`; 05: `lheu` parses as a word on one layout only), evaluated on every
    layout registered after v2.0: a layout that falsifies one has an
    erratum entry naming it that says so, and a layout with no entry
    falsifies none (checked through M17's el_greek)."""
    erratum = " ".join(under("Erratum: the solve paths describe v2.0").split())
    entries = {m.group(1): m.group(0) for m in re.finditer(
        r"v\d+\.\d+, `(\w+)`: .*?(?= - v\d+\.\d+, `|$)", erratum)}
    later = [layout for layout in registry.registered_layouts() if layout not in V2_LAYOUTS]
    assert later[:8] == ["zh_cangjie", "zh_quick", "vi_telex", "vi_vni", "zh_eten",
                         "zh_jyutping", "ja_kana", "el_greek"]
    falsified: dict[str, list[str]] = {}
    for layout in later:
        alphabet = {c for s in registry.surfaces_with_layout(layout) for c in s.alphabet}
        facts = []
        if any(c.isupper() for c in alphabet):
            facts.append("capitals")
        if "2" in alphabet:
            facts.append("`2`")
        if any(entry["well_formed"]
               for entry in lookup_report(["lheu"], layout)["chunks"][0]["surfaces"]):
            facts.append("`lheu`")
        if facts:
            falsified[layout] = facts
    assert falsified == {"vi_vni": ["`2`"], "zh_eten": ["`2`"], "zh_jyutping": ["`2`"],
                         "ja_kana": ["capitals", "`2`", "`lheu`"],
                         "el_greek": ["capitals", "`lheu`"]}
    assert list(entries) == list(falsified)
    for layout, facts in falsified.items():
        for fact in facts:
            assert fact in entries[layout], (layout, fact)


def test_what_the_fingerprint_characters_type() -> None:
    """The table's third column, read back from the keyboard tables."""
    rows = {row[0]: row[2] for row in table("Fingerprints in the alphabet")}
    jamo_by_key = {k: j for j, k in ko_dubeolsik().keys_by_jamo.items()}
    letter_by_key = {k: letter for letter, k in ru_jcuken().keys_by_letter.items()}
    daqian = zh_daqian()
    symbol_by_key = {k: s for s, k in daqian.symbol_to_key.items()}
    capitals = "EOPQRT"
    eten = zh_eten_table()
    eten_by_key = {k: s for s, k in [*eten.symbol_to_key.items(), *eten.tone_to_key.items()]}
    # JIS kana (M16): each key's kana (ja_kana.tsv's one-key rows); `[` `]`
    # type the voicing marks the keyboard picture shows (their §8.4 legends
    # are the keys themselves)
    from keypath.layouts import ja_kana as kana_layout

    kana_by_key = kana_layout.picture_labels()
    assert rows[" ".join(f"`{c}`" for c in capitals)] == "Shift: " + " ".join(jamo_by_key[c] for c in capitals)
    # Greek (M17): the letters' keys are a-p r-z; `;` `:` `W` are dead keys
    # whose legends are their accents (docs/10 §8.4)
    from keypath.layouts import el_greek as greek_layout

    greek = greek_layout.legends()
    assert rows["`W`"] == (f"Shift: {jamo_by_key['W']} on Dubeolsik; Shift: {greek['W']} on "
                           "Greek (a dead key)")
    assert rows["`:`"] == f"Shift: {greek[':']} (a dead key)"
    assert set(greek_layout.dead_keys()) == {";", ":", "W"}
    kana_only = "&()*+VZ"
    assert rows[" ".join(f"`{c}`" for c in kana_only + chr(92))] == (
        "Shift: " + " ".join(kana_by_key[c] for c in kana_only) + f"; {kana_by_key[chr(92)]}")
    assert all(not c.islower() for c in kana_only)
    assert rows["`[` `]` `` ` ``"] == (" ".join(letter_by_key[c] for c in "[]`") + " on ЙЦУКЕН; "
                                        + " ".join(kana_by_key[c] for c in "[]`") + " on kana")
    assert rows["`'`"] == (f"{letter_by_key[chr(39)]} on ЙЦУКЕН; {eten_by_key[chr(39)]} on ETen; "
                           f"{kana_by_key[chr(39)]} on kana")
    assert rows["`=`"] == f"{eten_by_key['=']} on ETen; {kana_by_key['=']} on kana"
    assert rows["`-` `/` `0`"] == (" ".join(symbol_by_key[c] for c in "-/0") + " on Dàqiān; "
                                   + " ".join(eten_by_key[c] for c in "-/0") + " on ETen; "
                                   + " ".join(kana_by_key[c] for c in "-/0") + " on kana")
    assert rows["`,` `.`"] == (" ".join(symbol_by_key[c] for c in ",.") + " on Dàqiān; "
                               + " ".join(letter_by_key[c] for c in ",.") + " on ЙЦУКЕН; "
                               + " ".join(eten_by_key[c] for c in ",.") + " on ETen; "
                               + " ".join(kana_by_key[c] for c in ",.") + " on kana")
    assert rows["`;`"] == (f"{symbol_by_key[';']} on Dàqiān; {letter_by_key[';']} on ЙЦУКЕН; "
                           f"{eten_by_key[';']} on ETen; {kana_by_key[';']} on kana; "
                           f"{greek[';']} on Greek (a dead key)")
    assert {k: t for t, k in daqian.tone_to_key.items()}["6"] == "ˊ"
    assert {k: t for t, k in daqian.tone_to_key.items()}["7"] == "˙"
    six = [(base, variant) for base, digit, variant in es_accent().rows if digit == "6"]
    assert six == [("a", "å")]
    # VNI (M15): a modifier digit changes the letter before it, a tone digit
    # tones the vowel before it (vi_vni.tsv)
    vni = vi_vni_table()
    by_modifier: dict[str, str] = {}
    for letter, keys in vni.letter_keys.items():
        by_modifier[keys[1]] = by_modifier.get(keys[1], "") + letter
    tone_names = {key: name for (name, mark) in VI_TONE_MARKS.items()
                  for m, key in vni.tone_keys.items() if m == mark}
    assert by_modifier == {"6": "âêô", "7": "ơư", "8": "ă", "9": "đ"}
    # Dàqiān's 1 2 are phonetic keys, 3 4 tones; ETen's 1 2 3 4 are tones (M16)
    assert [symbol_by_key.get(d, "tone") for d in "1234"] == ["ㄅ", "ㄉ", "tone", "tone"]
    # Jyutping's digits are Cantonese tone numbers 1-6 (M16)
    from keypath.layouts import zh_jyutping as jyutping_layout

    assert jyutping_layout.TONE_DIGITS == "123456"
    assert rows["`1` `2` `3` `4`"] == (
        "tone or phonetic keys; tones; selectors; accents; tones "
        + " ".join(tone_names[d] for d in "1234") + "; tones "
        + " ".join(eten_by_key[d] for d in "1234") + "; Cantonese tones 1–4; "
        + " ".join(kana_by_key[d] for d in "1234"))
    fives = [variant for _base, digit, variant in es_accent().rows if digit == "5"]
    assert len(fives) > 1  # "accents"
    assert rows["`5`"] == (f"{symbol_by_key['5']}; neutral tone; selector; accents; "
                           f"tone {tone_names['5']}; Cantonese tone 5; {kana_by_key['5']}")
    assert rows["`6`"] == ("tone 2; selector; accent (å); " + " ".join(by_modifier["6"])
                           + f"; Cantonese tone 6; {kana_by_key['6']}")
    assert rows["`7` `8` `9`"] == (
        "neutral tone, " + ", ".join(symbol_by_key[c] for c in "89") + "; selectors; "
        + ", ".join(" ".join(by_modifier[d]) for d in "789") + "; "
        + ", ".join(eten_by_key[d] for d in "789") + "; "
        + ", ".join(kana_by_key[d] for d in "789"))


def test_small_facts_about_the_shipped_ciphertexts() -> None:
    c02 = cc.read(cc.puzzle_dir("challenge-02"), "ciphertext.txt")
    assert c02.index("54") - c02.index("u4") == 20
    assert "in 02, `u4` is ü, and twenty keys later `54` is ㄓˋ" in flat()
    ja = registry.surface("ja", "ja_romaji")
    assert ja is not None and ja.unit_candidates("kami2", "inline").selected == 1
    assert "(digit n picks rank n − 1)" in flat()
    c06 = cc.read(cc.puzzle_dir("challenge-06"), "ciphertext.txt")
    assert "ek4u.3ek42k7" in c06 and "bu2xing4de5" in c06
    pinyin = registry.surface("zh", "zh_pinyin")
    assert pinyin is not None and not {"7", "."} & pinyin.alphabet


def test_the_levels_of_01_and_02() -> None:
    rows = rows_by_first_cell("The pack at a glance")
    assert (rows["01"][2], rows["02"][2]) == ("entry", "step up")
    solve01 = " ".join(cc.read(cc.puzzle_dir("challenge-01"), "solve-path.md").split())
    solve02 = " ".join(cc.read(cc.puzzle_dir("challenge-02"), "solve-path.md").split())
    assert "this is the introductory challenge" in solve01
    assert "meant as the step up from #1" in solve02
    for number in ("01", "02"):
        assert not re.search(r"^Difficulty:", cc.read(cc.puzzle_dir(f"challenge-{number}"), "README.md"), re.MULTILINE)


def test_the_names_in_the_pack_table() -> None:
    """03-06 by their README titles; 01 and 02, which have none, by their hints."""
    rows = rows_by_first_cell("The pack at a glance")
    for number, folder in challenges():
        readme = cc.read(folder, "README.md")
        title = re.match(r"# Challenge #\d+: (.+)\n", readme)
        if title:
            assert rows[number][1] == title.group(1), number
        else:
            hint = re.search(r"^> (.+)$", readme, re.MULTILINE)
            assert hint and rows[number][1].startswith("*") and rows[number][1].endswith("*")
            assert hint.group(1).startswith(rows[number][1].strip("*")), number


# ================================================ M11 review and playtest

def test_the_drafts_the_guide_writes_are_ignored_at_the_root() -> None:
    """A setter following along from the repository root must not be left
    with untracked keys: every `--out` name is ignored there, and only
    there (M11 review)."""
    names = {cc.option(argv, "--out") for argv, _out in cc.shown_commands(guide()) if "--out" in argv}
    assert {"draft.json", "draft-hanja.json", "probe.json"} <= names
    rules = [line for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
             if line.startswith("/") and line.endswith(".json")]
    assert rules == ["/draft*.json", "/probe.json"]
    for name in names:
        assert any(fnmatch.fnmatch(name, rule[1:]) for rule in rules), name
    assert "`.gitignore` ignores these names at the repository root" in flat()


def test_prose_lines_are_wrapped() -> None:
    """Outside fenced blocks and table rows, no line runs past 80 columns
    (the §7 paragraph once had a 103-column line)."""
    for number, line in enumerate(prose().splitlines(), 1):
        if not line.startswith("|"):
            assert len(line) <= 80, (number, line)


def test_no_daqian_cut_types_only_characters() -> None:
    """§3 once said no cut of a digitless run "types Chinese characters",
    but single keys do (`t` 吃, `vm` 需). What holds is that no cut types
    only characters (M11 review)."""
    surface = registry.surface("zh", "zh_daqian")
    assert surface is not None
    assert surface.unit_candidates("t", "keyed").candidates[0] == "吃"
    assert surface.unit_candidates("vm", "keyed").candidates[0] == "需"
    for run in ("ctvmz", "dblheuwkdnjsqkdfo"):
        assert cc.character_cuts(run) == []
    text = flat()
    assert "no cut of the run types Chinese characters" not in text
    assert ("What rules Dàqiān out is that no cut of the run types only characters: every cut "
            "leaves some key typing a bare phonetic letter.") in text
    assert "in 06's `ctvmz`, `t` is 吃 and `vm` is 需" in text


def test_the_initial_sound_law_needs_two_characters() -> None:
    """§7: the law applies to words of two or more characters (docs/07 §6
    as amended), so 來 alone stays 래 and 歷 alone stays 력 (M11 review)."""
    typed = {w: encode(w, source_language="zh", layout="ko_dubeolsik").ciphertext
             for w in ("來", "歷", "歷史")}
    assert typed == {"來": "fo", "歷": "fur", "歷史": "durtk"}
    text = flat()
    assert ("for a word of two or more characters, the South-Korean initial-sound law applies "
            "(docs/07 §6), so 歷史 is 역사.") in text
    assert "歷 alone is 력, and 來 alone is 래." in text
    assert "≥ 2 characters" in (ROOT / "docs" / "07-extensions-spec.md").read_text(encoding="utf-8")


def test_the_word_grouping_and_the_answer_line() -> None:
    """§5: the key adds unit lengths *and* their grouping into words (where
    the spaces go); the READMEs' answer line is quoted exactly."""
    text = flat()
    assert ("The rest of the boundary information is the key's unit lengths (`len`) and their "
            "grouping into words") in text
    quoted = " ".join(guide().replace("\n> ", "\n").split())
    assert cc.ANSWER_LINE in quoted
    for number in ("03", "04", "05", "06"):
        readme = cc.read(cc.puzzle_dir(f"challenge-{number}"), "README.md")
        assert cc.ANSWER_LINE in " ".join(readme.split()), number


def test_the_checklist_asks_for_the_playtest_record() -> None:
    checklist = " ".join(under("10. Pre-flight checklist").split())
    assert "a `## Playtest` section: who solved it blind" in checklist
    assert ("From challenge 07 on, give the solver only the public site and the earlier "
            "challenges, plus their own knowledge of languages and a general bilingual "
            "dictionary: never KeyPath's CLI, its tables or this repository (docs/10 §10 M18).") in checklist
    assert ("Record in the solve path's `## Playtest` what they used, whether they are a person "
            "or an agent, and what happened.") in checklist
    assert ("Challenges 03–06 were playtested under the older protocol, with the docs and the "
            "tables too (docs/07 §10 M11).") in checklist
    assert "the earlier challenges, the docs and the tables. They solve it" not in checklist
    assert "Keep the repository's history out of their view" in checklist
    for number in ("03", "04", "05", "06"):
        doc = cc.read(cc.puzzle_dir(f"challenge-{number}"), "solve-path.md")
        assert "solved on 2026-09-24 by an independent solver" in cc.section(doc, "Playtest").lower()


# ================================================ M18: the pack of twelve

PACK_TWO = "11. Pack II: budgets, seams, puns and a meta"
TWELVE = [f"{n:02d}" for n in range(1, 13)]


def pack_two() -> str:
    """§11 with its subsections, up to the next `## ` heading."""
    text = guide()
    start = text.index(f"\n## {PACK_TWO}\n")
    end = text.find("\n## ", start + 1)
    return text[start:] if end == -1 else text[start:end]


def ciphertext(number: str) -> str:
    return cc.read(cc.puzzle_dir(f"challenge-{number}"), "ciphertext.txt")


def solve_path_flat(number: str) -> str:
    return " ".join(cc.read(cc.puzzle_dir(f"challenge-{number}"), "solve-path.md").split())


def test_the_pack_is_twelve_challenges() -> None:
    """docs/10 §10 M18 and §1.9: docs/08's pack tables cover challenges
    01–12, and the guide counts twelve where it counts the pack."""
    assert [number for number, _folder in challenges()] == TWELVE
    for heading in ("The pack at a glance", "7. Candidate depth",
                    "Questions 1, 2 and 4 in the pack", "Question 3: the tables each key reads"):
        assert sorted(rows_by_first_cell(heading)) == TWELVE, heading
    text = flat()
    assert "The twelve shipped challenges in `puzzles/` are the worked examples." in text
    assert "This guide discusses the solutions of all twelve challenges." in text
    assert "six shipped challenges" not in text and "all six challenges" not in text


def test_the_hint_ladders() -> None:
    """§4 "Hints nudge" and the §10 checklist: from 07 on, a challenge ships
    `hints.json`, three hints the site reveals one per click (docs/10 §10
    M18), and its README names the file."""
    nudge = " ".join(under("Hints nudge").split())
    assert ("From 07 on, each challenge also ships `hints.json`: three more hints, which the "
            "public site reveals one per click.") in nudge
    assert "none names an answer: `scripts/check_spoilers.py hints` checks them (§10)" in nudge
    checklist = " ".join(under("10. Pre-flight checklist").split())
    assert ("**Three hints, from 07 on.** `hints.json` is a JSON list of exactly three "
            "setter-written hints, in the order the site reveals them") in checklist
    for number, folder in challenges():
        assert (folder / "hints.json").is_file() == (number >= "07"), number
        if number >= "07":
            assert len(cc.load_hints(folder)) == cc.HINT_COUNT == 3
            assert "`hints.json`" in cc.read(folder, "README.md"), number


def test_the_pack_two_section() -> None:
    """§11 "Pack II" (docs/10 §10 M18; docs/design/v3-roadmap.md: "metas,
    puns, the Telex/English seam, and Cangjie boundary budgets"): its
    commands run above as blocks, and every fact its prose states is
    recomputed here from the shipped challenges, the tables and docs/09."""
    import math

    import test_meta as meta
    from keypath.tables import vi_syllables

    section = pack_two()
    for command in (
        "analyze --key puzzles/challenge-07/key.json hoooomboiianmtvirhbndoiargrmbc",
        "lookup --layout zh_cangjie obmr chd", "type --layout zh_cangjie 二人同心",
        "encode --source-lang vi --out draft-vi.json", "type --layout vi_telex \"có gì ok\"",
        "lookup --layout zh_eten --top 2 x03", "lookup --layout zh_daqian --top 4 x03",
        "type --layout zh_cangjie 同心其", "type --layout zh_quick 同心其",
        "lookup --layout zh_eten 3dq", "type --layout zh_quick 他鄉遇故知",
    ):
        assert f"\n$ keypath {command}" in section, command  # worked examples, run above
    text = " ".join(section.split())
    keys = {number: cc.load_key(folder) for number, folder in challenges() if number >= "07"}
    segments = [s for key in keys.values() for s in key["segments"]]

    # the pack's layouts: every one added since v2.0 but VNI; Greek by a hop
    # from English; no Japanese source, no route out of Greek, every hop en→X
    added = [layout for layout in registry.registered_layouts() if layout not in V2_LAYOUTS]
    used = {s["layout"] for s in segments}
    assert sorted(set(added) - used) == ["vi_vni"]
    assert all(key["source_language"] != "ja" for key in keys.values())
    hops = [h for s in segments for h in registry.split_route(s["route"])[0]]
    assert hops and all(h.startswith(registry.HOP_PREFIX + "en>") for h in hops)
    assert registry.HOP_PREFIX + "en>el" in hops
    assert ("put the layouts added since v2.0 to work, all but VNI: Cangjie and Quick, Telex, "
            "ETen, Jyutping, kana and Greek, the last reached by a hop from English") in text
    assert ("none of them has a Japanese source, routes out of Greek, or takes a hop whose list "
            "the site does not ship") in text

    # budgets: 07's and 12's counts on the card; docs/09's bits are log2 of them
    c07, c10, c12 = ciphertext("07"), ciphertext("10"), ciphertext("12")
    cuts07 = cc.cuts_by_units("zh", "zh_cangjie", c07)
    assert (len(c07), sum(cuts07.values()), min(cuts07), cuts07[7]) == (30, 671_232, 7, 1)
    assert ("Its 30 keys cut into Cangjie codes 671,232 ways, and exactly one of the cuts has "
            "seven units.") in text
    assert "Seven characters." in cc.read(cc.puzzle_dir("challenge-07"), "README.md")
    cuts12 = cc.cuts_by_units("zh", "zh_quick", c12)
    assert (sum(cuts12.values()), min(cuts12), cuts12[5]) == (89, 5, 1)
    assert "Five characters, two keys each" in cc.read(cc.puzzle_dir("challenge-12"), "README.md")
    assert ("12's card does the same on Quick: \"Five characters, two keys each\" leaves one of "
            "the 89 Quick cuts of its ten keys.") in text
    nine = (ROOT / "docs" / "09-analysis.md").read_text(encoding="utf-8")
    bits = dict(re.findall(r"^\| (challenge-\d\d) \|.*\| ([\d.]+) \|$", nine, re.MULTILINE))
    assert bits["challenge-07"] == f"{math.log2(671_232):.2f}" == "19.36"
    assert bits["challenge-12"] == f"{math.log2(89):.2f}" == "6.48"
    assert "unit-boundary bits, its log₂: 19.36 for 07 (671,232 cuts) and 6.48 for 12 (89)" in text
    line_one = c10[:21]
    cuts10 = cc.cuts_by_units("zh", "zh_cangjie", line_one)
    greedy = cc.greedy_cut("zh", "zh_cangjie", line_one)
    assert (sum(cuts10.values()), cuts10[8], len(greedy)) == (23_660, 30, 8)
    assert "".join((cc.unit_list("zh", "zh_cangjie", c) or ("?",))[0] for c in greedy) == "二侗世二鉌鬥斷金"
    assert ("10's first line has 21 keys and 23,660 Cangjie cuts, 30 of them with the card's "
            "eight units. Longest-first gives one of the 30, `mm obmr pt mm chd ln vihml c`, "
            "which reads 二侗世二鉌鬥斷金.") in text
    crib = "".join(zh_cangjie().code_by_char[ch] for ch in "二人同心")
    assert line_one.startswith(crib) and greedy[:3] == ["mm", "obmr", "pt"]
    assert cc.cuts_by_units("zh", "zh_cangjie", line_one[len(crib):]).get(4) == 1
    assert "Exactly one of the 30 eight-unit cuts starts with 二人同心." in text

    # the seam: 08's idiom is four syllables; one tier-3 word breaks the bound
    c08 = ciphertext("08")
    p08 = cc.read(cc.puzzle_dir("challenge-08"), "plaintext.txt")
    grammar = vi_syllables().grammar
    assert all(word in grammar for word in ("in", "the", "long", "run")) and "ok" not in grammar
    with_ok = encode(p08 + " ok", source_language="vi")
    assert (with_ok.ciphertext, with_ok.leakage, len(p08) + 3) == (c08, 3 / 55, 55)
    assert "`ok` and the space before it ride in the key, 3 of 55 characters" in text
    assert c08.index("inthelongrun") < c08.index("cos") < c08.index("gif")
    cuts08 = cc.cuts_by_units("vi", "vi_telex", c08)
    assert (len(c08), sum(cuts08.values()), min(cuts08), cuts08[13]) == (52, 2_592, 13, 9)
    assert "The 52 keys have 2,592 Telex cuts. The 9 with the fewest syllables" in text
    assert "Only bạn hỏi … có nghĩa reads as Vietnamese words" in solve_path_flat("08")
    assert ("Keep the borrowed phrase as it was typed: it is part of the answer."
            in " ".join(cc.read(cc.puzzle_dir("challenge-08"), "README.md").split()))
    assert "the longest piece is not always the right one" in cc.load_hints(cc.puzzle_dir("challenge-08"))[0]
    assert "The pinned line says the message \"is written in one language\" (§5)." in text
    assert "the message is written in one language" in cc.ANSWER_LINE

    # puns: 09's handover, 10's shorthand, 11's digits
    c09 = ciphertext("09")
    assert len(c09) == 33 and "x03" * 4 in c09 and "x03" * 5 not in c09
    assert keys["09"]["segments"][0]["hint"].endswith("to the other, once.")
    assert "One ETen-to-Dàqiān handover can fall in nine places" in solve_path_flat("09")
    assert "The reverse order, 懶懶 then 往往, types the same 33 keys" in solve_path_flat("09")
    assert "懶懶 then 往往 types the same 33 keys with three handovers" in text
    assert (c10[:21].count("bmrp"), c10[21:].startswith("brp"), "tmmc" in c10[:21], "tc" in c10[21:]) == (
        1, True, True, True)
    line_two = ["br", "p", "io", "yr", "tc", "hk", "vr", "tw"]
    assert "".join(line_two) == c10[21:]
    assert "".join((cc.unit_list("zh", "zh_cangjie", c) or ("?",))[0] for c in line_two) == "冋心庂占共夭如曲"
    assert "10's second line reads 冋心庂占共夭如曲 on Cangjie, every pick at rank 0" in text
    c11 = ciphertext("11")
    assert c11[-10:] == "53dqx83/04" and c11[-12:-7] == "ng53d"
    assert cc.unit_list("zh", "zh_jyutping", "ng5") and cc.unit_list("ja", "ja_kana", "3dq")
    assert cc.unit_list("zh", "zh_eten", "x83") and cc.unit_list("zh", "zh_eten", "/04")
    for language, layout, chunk in (("zh", "zh_eten", "3dq"), ("zh", "zh_jyutping", "3dq"),
                                    ("zh", "zh_jyutping", "seng5"), ("zh", "zh_daqian", "/04")):
        assert cc.unit_list(language, layout, chunk) is None, (layout, chunk)
    assert ("In 11's last ten keys, `53dqx83/04`, the `5` is a Cantonese tone (`ng5` on "
            "Jyutping), the first `3` is the kana あ (`3dq` on kana), and `8` and `0` are "
            "Bopomofo letters (`x83/04` on ETen), whose `3` and `4` are tones.") in text
    assert cc.unit_list("zh", "zh_eten", "ng5") is None
    # kana reads the other chunks as identity kana, no word (M18 review)
    for chunk, kana in (("ng5", "みきえ"), ("x83/04", "さゆあめわう")):
        assert cc.unit_list("ja", "ja_kana", chunk) == (kana,), chunk
    assert len(cc.unit_list("ja", "ja_kana", "3dq") or ()) > 1
    assert ("That is not a pun, since each chunk fails on the other Chinese keyboards: `3dq` "
            "on ETen and Jyutping, `ng5` on ETen (which has no `5`) and `/04` on Dàqiān; a cut "
            "that takes the last Greek letters into the Jyutping unit fails there too "
            "(`seng5`). Kana is the exception. It reads almost any run of keys as identity kana "
            "(`ng5` is みきえ there, and `x83/04` is さゆあめわう), which spell no word, so the "
            "kana boundary is settled by the kana word and by hint 2, not by a broken rule.") in text
    assert "each chunk fails on the other keyboards" not in text
    assert ("`tests/test_pack_two.py` checks that each such stretch is well-formed on both "
            "layouts it names.") in text

    # the meta: one number word per feeder, the ranks of 12's key
    words, material = meta.extract()
    assert [word for word, _value in words] == ["零", "một", "九", "二", "five"]
    assert "Each answer of 07–11 holds exactly one number word, 零, một, 九, 二 and five" in text
    assert max(int(value) for value in material) == 9 < 10
    assert "遇, at 9, is the last of them." in text
    assert f"column 1 of `tables/{meta.PREDICATE_TABLE}`, whose sha256 `tests/test_meta.py` pins" in text
    assert math.prod(len(c) for _chunk, c in meta.meta_units()) == 166_856_976
    assert meta.no_feeder_words() == [cc.read(cc.puzzle_dir("challenge-12"), "plaintext.txt")]
    assert "the five Quick lists (166,856,976 picks) still hold only one word of the table" in text
    assert "can backsolve it" in solve_path_flat("12")
    assert "(`.venv/bin/python tests/test_meta.py`), it prints the report that 12's solve path quotes" in text
    assert meta.report() in cc.read(cc.puzzle_dir("challenge-12"), "solve-path.md")
    script = subprocess.run([sys.executable, "tests/test_meta.py"], cwd=ROOT, capture_output=True,
                            text=True, encoding="utf-8", timeout=300)
    assert (script.returncode, script.stdout) == (0, meta.report()), script.stderr
    assert "12's quote only the one number word of each" in text
    # each feeder's note on its number sits with the setter's sections
    for number in ("07", "08", "09", "10", "11"):
        doc = cc.read(cc.puzzle_dir(f"challenge-{number}"), "solve-path.md")
        fairness = cc.section(doc, "Fairness checklist (docs/03 §5), answered")
        assert f"{number}'s one number word is" in " ".join(fairness.split()), number
        assert "number word" not in " ".join(cc.published_solve_path(doc).split()), number
    assert ("each feeder's note on its number sits under its fairness checklist, among the "
            "setter's sections the public site does not copy") in text


# ================================================ M18 review: stale sentences

def test_which_shipped_challenges_use_japanese() -> None:
    """§3 "Keyed and inline Japanese" says which challenge uses Japanese:
    11 alone, one keyed word on ja_kana reached by en>ja; none uses
    ja_romaji, and the demo (01–06) reads neither."""
    japanese = [(number, s) for number, folder in challenges()
                for s in cc.load_key(folder)["segments"] if s["language"] == "ja"]
    assert [(number, s["layout"], s["route"][0]) for number, s in japanese] == [
        ("11", "ja_kana", "translate:en>ja")]
    [(_number, segment)] = japanese
    assert sum("units" in word for word in segment["words"]) == 1
    assert not {"ja_kana", "ja_romaji"} & set(demo_js_layouts())
    assert ("Only challenge 11 uses Japanese: one keyed word on `ja_kana`, reached by a hop "
            "from English. No shipped challenge uses `ja_romaji`, and the offline demo, frozen "
            "at challenges 01–06, reads neither (§10).") in flat()
    assert "No shipped challenge uses Japanese yet" not in flat()


def test_the_pack_table_rows_of_06_and_11() -> None:
    rows = rows_by_first_cell("Questions 1, 2 and 4 in the pack")
    assert rows["06"][3].endswith("placed last in pack I, after the challenges that teach each keyboard")
    assert max(rows) == "12"
    assert rows["11"][1] == ("The card says Greek first; `;` before vowels and one final `w`; the "
                             "Jyutping and Bopomofo keyboards fail visibly on each other's units, "
                             "and kana, which reads almost anything, is settled by its word")


def test_the_spoiler_commands_the_checklist_gives_parse() -> None:
    """The §10 item gives each command whole: `--repo` goes before the mode
    (`check_spoilers.py commits --repo DIR` is a usage error)."""
    import importlib.util as iu

    spec = iu.spec_from_file_location("check_spoilers_for_guide", ROOT / "scripts" / "check_spoilers.py")
    assert spec is not None and spec.loader is not None
    check = iu.module_from_spec(spec)
    spec.loader.exec_module(check)
    checklist = " ".join(under("10. Pre-flight checklist").split())
    commands = re.findall(r"`\.venv/bin/python scripts/check_spoilers\.py ([^`]*)`", checklist)
    assert commands == ["commits", "hints", "--repo ../keypath-site commits",
                        "--repo ../keypath-site hints"]
    for command in commands:
        args = check._parser().parse_args(shlex.split(command))
        assert args.mode in ("commits", "hints"), command
    with pytest.raises(SystemExit):
        check._parser().parse_args(["commits", "--repo", "../keypath-site"])
