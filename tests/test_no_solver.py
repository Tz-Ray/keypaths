"""The no-solver boundary (docs/10 §8.1, docs/07 §8, docs/03 §4): tests
that assert what must be ABSENT.

Every tool answers a question about one hypothesis on a layout the human
named.  Forbidden: layout detection or "which layouts accept this chunk",
lookup or type without a layout, enumerating the splits of a stream,
coherence or n-gram ranking, "try every layout".  So:

- the CLI's subcommands are exactly those shipped so far (v2.0's five plus
  `type` at M13; `trace` and `key` join at M14);
- each subcommand's options are v2.0's plus exactly the ones §8.1 names;
- lookup and type without `--layout`, layouts with three or more names,
  and trace without a key or without a ciphertext, exit 2;
- no public callable of the `keypath` package has a solver's name;
- lookup and type never name a layout other than the one asked for;
- trace (M14) needs a key, reads only the surfaces and hops that key
  names, never names another layout, and lists every candidate set in
  table order: it compares no layouts and orders no alternatives.
"""
from __future__ import annotations

import argparse
import dataclasses
import importlib
import inspect
import json
import pkgutil
import random
import re
import subprocess
import sys
from pathlib import Path

import pytest

import keypath
from keypath import cli, registry
from keypath import trace as trace_module
from keypath.keyspec import loads_key
from keypath.lookup import lookup, render, render_typed, type_text
from keypath.trace import render as render_trace
from keypath.trace import trace

ROOT = Path(__file__).resolve().parent.parent

# v2.0's subcommands and, per subcommand, its options (long flags) and
# positionals (dest names), copied from the v2.0 parser (keypath/cli.py at
# tag v2.0).  Literal, never read from the live parser.
V2_COMMANDS: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    "encode": (frozenset({
        "--source-lang", "--route", "--layout", "--translation-mode", "--selector-mode",
        "--segments", "--out", "--zh-segmentation", "--zh-words", "--hint"}), ("text",)),
    "decode": (frozenset({"--ciphertext-file", "--key"}), ("ciphertext",)),
    "analyze": (frozenset({"--ciphertext-file", "--key"}), ("ciphertext",)),
    "layouts": (frozenset(), ("layout",)),
    "lookup": (frozenset({"--layout", "--language", "--top", "--gloss", "--selector-mode"}),
               ("chunks",)),
}

# docs/10 §8.1: what each milestone adds, and nothing else.
ADDED: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    # M13, §8.3: type --layout L (required) --language X
    # --zh-segmentation greedy|lattice (TEXT | --text-file F)
    "type": (frozenset({"--layout", "--language", "--zh-segmentation", "--text-file"}),
             ("text",)),
    # M14, §8.6: trace (--key PATH | --key-string KP1) (one required)
    # (--ciphertext-file F | CIPHERTEXT) [--json]
    "trace": (frozenset({"--ciphertext-file", "--key", "--key-string", "--json"}),
              ("ciphertext",)),
    # M14, §8.5 (kp1 shipped): key pack FILE [--no-hints] | key unpack
    # STRING --out PATH (KEY_SUBCOMMANDS)
    "key": (frozenset(), ("key_command",)),
}
# M14, §8.1/§8.5 (kp1 shipped): the options v2.0 subcommands gain —
# `decode --key-string` (with `--key`, a required mutually exclusive group)
# and `encode --compact`; `analyze` gains none.
ADDED_TO_V2: dict[str, frozenset[str]] = {
    "encode": frozenset({"--compact"}),
    "decode": frozenset({"--key-string"}),
}
KEY_SUBCOMMANDS: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    "pack": (frozenset({"--no-hints"}), ("file",)),
    "unpack": (frozenset({"--out"}), ("string",)),
}

FORBIDDEN_NAME_PARTS = frozenset(
    {"detect", "guess", "solve", "solver", "rank", "ranked", "accepts"})
FORBIDDEN_SUBSTRING = "try_all"
# Public callables allowed a forbidden name part; each needs a DECISIONS
# entry.  None so far.
ALLOWLIST: frozenset[str] = frozenset()


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "keypath", *argv],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120,
    )


def _subparsers() -> dict[str, argparse.ArgumentParser]:
    _parser, subparsers = cli._build_parser()
    return subparsers


def _options(sub: argparse.ArgumentParser) -> tuple[frozenset[str], tuple[str, ...]]:
    options: set[str] = set()
    positionals: list[str] = []
    for action in sub._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if action.option_strings:
            options.update(action.option_strings)
        else:
            positionals.append(action.dest)
    return frozenset(options), tuple(positionals)


# ================================================================ the CLI

def test_the_subcommands_are_exactly_those_shipped() -> None:
    parser, subparsers = cli._build_parser()
    [action] = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    assert tuple(action.choices) == (*V2_COMMANDS, *ADDED)
    assert tuple(subparsers) == (*V2_COMMANDS, *ADDED)


def test_each_subcommands_options_are_v2s_plus_the_named_ones() -> None:
    expected = {
        **{command: (options | ADDED_TO_V2.get(command, frozenset()), positionals)
           for command, (options, positionals) in V2_COMMANDS.items()},
        **ADDED,
    }
    assert set(ADDED_TO_V2) <= set(V2_COMMANDS) and "analyze" not in ADDED_TO_V2
    for command, sub in _subparsers().items():
        assert _options(sub) == expected[command], command


def test_the_key_subcommands_are_pack_and_unpack() -> None:
    [action] = [a for a in _subparsers()["key"]._actions
                if isinstance(a, argparse._SubParsersAction)]
    assert action.required
    assert tuple(action.choices) == tuple(KEY_SUBCOMMANDS)
    for name, sub in action.choices.items():
        assert _options(sub) == KEY_SUBCOMMANDS[name], name
    [out] = [a for a in action.choices["unpack"]._actions if "--out" in a.option_strings]
    assert out.required


def test_decode_and_trace_require_exactly_one_key_source() -> None:
    """§8.1: `--key` and `--key-string` form a required mutually exclusive
    group on decode and trace."""
    for command in ("decode", "trace"):
        sub = _subparsers()[command]
        groups = [g for g in sub._mutually_exclusive_groups
                  if {"--key", "--key-string"} <= {f for a in g._group_actions
                                                    for f in a.option_strings}]
        assert len(groups) == 1 and groups[0].required, command
        assert len(groups[0]._group_actions) == 2, command


def test_layout_is_required_on_lookup_and_type() -> None:
    for command in ("lookup", "type"):
        [layout] = [a for a in _subparsers()[command]._actions if "--layout" in a.option_strings]
        assert layout.required, command
    [segmentation] = [a for a in _subparsers()["type"]._actions
                      if "--zh-segmentation" in a.option_strings]
    assert list(segmentation.choices) == ["greedy", "lattice"]


def test_layouts_takes_zero_to_two_names(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.1/§8.4 (M16): `layouts` gains no option, only a second name: its
    one positional takes 0–2 layout names; two compare those two keyboards,
    and three or more is a usage error (exit 2) before anything is read."""
    [positional] = [a for a in _subparsers()["layouts"]._actions
                    if not a.option_strings and not isinstance(a, argparse._HelpAction)]
    assert (positional.dest, positional.nargs) == ("layout", "*")
    for names in ([], ["zh_eten"], ["zh_daqian", "zh_eten"]):
        assert cli.main(["layouts", *names]) == 0, names
        out = capsys.readouterr().out
        assert out.endswith("41 of 43 keys differ\n") == (len(names) == 2), names
    for names in (["zh_daqian", "zh_eten", "zh_pinyin"],
                  ["zh_pinyin", "zh_jyutping", "ja_romaji", "ja_kana"]):
        with pytest.raises(SystemExit) as exc:
            cli.main(["layouts", *names])
        assert exc.value.code == 2, names
        captured = capsys.readouterr()
        assert captured.out == "" and "at most two layout names" in captured.err, names


@pytest.mark.parametrize("argv", [
    ["lookup", "tgno"],                      # §8.2's golden
    ["lookup", "su3"],
    ["type", "明天"],
    ["type", "--text-file", "-"],
    ["layouts", "zh_daqian", "zh_pinyin", "zh_cangjie"],
    ["layouts", "zh_cangjie", "zh_quick", "zh_cangjie", "zh_quick"],
    ["trace", "su3cl3"],                                   # no key
    ["trace", "--json", "su3cl3"],
    ["trace", "--key", "puzzles/challenge-01/key.json"],   # no ciphertext
    ["trace", "--key", "puzzles/challenge-01/key.json", "--json"],
    ["trace", "--key", "puzzles/challenge-01/key.json", "--ciphertext-file",
     "puzzles/challenge-01/ciphertext.txt", "su3cl3"],     # two ciphertexts
    ["trace", "--key-string", "kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvM"],  # no ciphertext
    ["trace", "--key", "puzzles/challenge-01/key.json", "--key-string",
     "kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvM", "su3cl3"],    # two keys
    ["key", "unpack", "kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvM"],  # no --out
])
def test_the_forbidden_shapes_exit_2(argv: list[str]) -> None:
    proc = _run(argv)
    assert proc.returncode == 2, (argv, proc.stdout, proc.stderr)
    assert proc.stdout == ""
    assert "Traceback" not in proc.stderr


# ======================================================== the package API

def _public_callables() -> list[str]:
    """'module.name' (and 'module.Class.attr') of every public callable the
    keypath package defines: module-level functions and classes, and each
    class's public attributes and dataclass fields (a Surface's callables
    are fields).  `keypath.__main__` runs the CLI on import, so it is read,
    not imported: it defines nothing."""
    names: list[str] = []
    modules = ["keypath"] + sorted(
        m.name for m in pkgutil.walk_packages(keypath.__path__, "keypath.")
        if m.name != "keypath.__main__"
    )
    main_source = (ROOT / "keypath" / "__main__.py").read_text(encoding="utf-8")
    assert not re.search(r"^(def|class) ", main_source, re.MULTILINE)
    for name in modules:
        module = importlib.import_module(name)
        for attr, obj in vars(module).items():
            if attr.startswith("_") or not callable(obj):
                continue
            if getattr(obj, "__module__", None) != name:
                continue  # an import; scanned where it is defined
            names.append(f"{name}.{attr}")
            if inspect.isclass(obj):
                members = [a for a in vars(obj) if not a.startswith("_")]
                if dataclasses.is_dataclass(obj):
                    members += [f.name for f in dataclasses.fields(obj)]
                names.extend(f"{name}.{attr}.{member}" for member in dict.fromkeys(members))
    return names


def _solver_named(qualified: str) -> bool:
    last = qualified.rsplit(".", 1)[-1].lower()
    return bool(FORBIDDEN_NAME_PARTS & set(last.split("_"))) or FORBIDDEN_SUBSTRING in last


def test_no_public_callable_has_a_solvers_name() -> None:
    names = _public_callables()
    assert len(names) > 200
    assert "keypath.lookup.type_text" in names
    assert "keypath.surfaces.base.Surface.candidates_for" in names
    offenders = [n for n in names if _solver_named(n) and n not in ALLOWLIST]
    assert offenders == []


def test_the_name_rule_itself() -> None:
    for bad in ("detect_layout", "guess", "solve", "Solver", "rank_readings", "ranked",
                "accepts", "layouts_that_accepts", "try_all_layouts", "retry_all"):
        assert _solver_named(f"keypath.x.{bad}"), bad
    for good in ("unit_candidates", "lookup", "type_text", "rank0", "ranks", "accept",
                 "candidates_for", "detector_note"):
        assert not _solver_named(f"keypath.x.{good}"), good


# ==================================== lookup and type name one layout only

def _names_another_layout(text: str, layout: str) -> list[str]:
    """Layout ids other than `layout` in `text`, as words (a table file
    name such as zh_cangjie.tsv is not a layout)."""
    return [other for other in registry.registered_layouts() if other != layout
            and re.search(rf"(?<![\w.]){re.escape(other)}(?![\w.])", text)]


def test_lookup_never_names_another_layout() -> None:
    """Well-formed or not, a chunk's report names only its own layout: no
    "try this layout instead", no list of accepting layouts."""
    union = sorted(set().union(*(s.alphabet for s in registry.SURFACES.values())))
    rng = random.Random(20260928)
    fixed = ["su3", "ni3", "rnr", "tgno", "of", "ab", "toukyou", "pingu4ino", "rjn", "hello",
             "lheu", "dkssud", "`;br", "d9tk", "tgn", "zz", "1", "kami2"]
    chunks = fixed + ["".join(rng.choice(union) for _ in range(rng.randint(1, 6)))
                      for _ in range(40)]
    for layout in registry.registered_layouts():
        for chunk in chunks:
            text = render(lookup([chunk], layout, top=3))
            assert not _names_another_layout(text, layout), (layout, chunk, text)


def test_type_never_names_another_layout() -> None:
    for layout in registry.registered_layouts():
        text = render_typed(type_text("你好 hello привет 한국 東京 año", layout))
        assert not _names_another_layout(text, layout), (layout, text)


# ================================== trace compares no layouts (§8.1, M14)

def _shipped_keys() -> list[tuple[str, dict, str]]:
    """(name, key, ciphertext) of every shipped challenge and every
    frozen-corpus key."""
    out = []
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        out.append((folder.name, loads_key((folder / "key.json").read_text(encoding="utf-8")),
                    (folder / "ciphertext.txt").read_text(encoding="utf-8")))
    corpus = json.loads((ROOT / "tests/golden/keys-v1.0/corpus.json").read_text(encoding="utf-8"))
    out.extend((case["id"], case["key"], case["ciphertext"]) for case in corpus["cases"])
    return out


def _key_pairs(key: dict) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """The surfaces and hops a key names."""
    surfaces = {(s["language"], s["layout"]) for s in key["segments"]}
    hops = {tuple(step.removeprefix(registry.HOP_PREFIX).split(">"))
            for s in key["segments"] for step in s["route"] if step.startswith(registry.HOP_PREFIX)}
    return surfaces, hops  # type: ignore[return-value]


def test_trace_reads_only_the_surfaces_and_hops_its_key_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the registry cut down to exactly what the key names, every
    trace (and its text) is unchanged: trace cannot look at another
    layout, so it cannot compare one."""
    from types import MappingProxyType

    full_surfaces, full_hops, full_layouts = registry.SURFACES, registry.HOPS, registry.LAYOUTS
    for name, key, ciphertext in _shipped_keys():
        expected = trace(ciphertext, key)
        expected_text = render_trace(expected)
        surfaces, hops = _key_pairs(key)
        with monkeypatch.context() as patch:
            patch.setattr(registry, "SURFACES", MappingProxyType(
                {pair: s for pair, s in full_surfaces.items() if pair in surfaces}))
            patch.setattr(registry, "HOPS", MappingProxyType(
                {pair: h for pair, h in full_hops.items() if pair in hops}))
            layouts = {layout for _language, layout in surfaces}
            patch.setattr(registry, "LAYOUTS", MappingProxyType(
                {lay: info for lay, info in full_layouts.items() if lay in layouts}))
            # the cut is real: every other surface and hop is gone
            assert set(registry.SURFACES) == surfaces and set(registry.HOPS) == hops, name
            assert registry.surface("zh", "zh_quick") is None or ("zh", "zh_quick") in surfaces
            assert trace(ciphertext, key) == expected, name
            assert render_trace(expected) == expected_text, name


def test_trace_never_names_another_layout() -> None:
    for name, key, ciphertext in _shipped_keys():
        obj = trace(ciphertext, key)
        own = {s["layout"] for s in key["segments"]}
        for text in (render_trace(obj), json.dumps(obj, ensure_ascii=False)):
            named = [lay for lay in registry.registered_layouts() if lay not in own
                     and re.search(rf"(?<![\w.]){re.escape(lay)}(?![\w.])", text)]
            assert named == [], (name, named)


def test_trace_lists_every_candidate_set_in_table_order() -> None:
    """Each unit's `head` is the first four candidates exactly as the
    surface's parse lists them (the table's order, the order a key's index
    counts in), and each hop's `count` is its backward list's length: the
    trace reports the key's pick, never an order of its own."""
    for name, key, ciphertext in _shipped_keys():
        obj = trace(ciphertext, key)
        for segment in obj["segments"]:
            surface = registry.surface(segment["language"], segment["layout"])
            for word in segment["words"]:
                if "literal" in word:
                    continue
                for unit in word["units"]:
                    parsed = surface.unit_candidates(unit["keys"], segment["selector"])
                    assert unit["head"] == list(parsed.candidates[:4]), name
                    assert unit["count"] == len(parsed.candidates), name
                    if unit["index"] is not None:
                        assert parsed.candidates[unit["index"]] == unit["out"], name
                for step, hop in zip(word["chain"], segment["hops"]):
                    edge = registry.HOPS[tuple(hop.split(">"))].edge
                    assert step["count"] == len(edge.backward(step["word"])), name


def test_the_trace_module_enumerates_no_layouts_and_sorts_nothing() -> None:
    """The source of keypath/trace.py uses none of the registry's
    enumerations and no ordering builtin."""
    source = Path(trace_module.__file__).read_text(encoding="utf-8")
    for banned in ("SURFACES", "LAYOUTS", "LANGUAGES", "layouts_for", "registered_layouts",
                   "surfaces_with_layout", "sorted(", ".sort(", "max(", "min("):
        assert banned not in source, banned
