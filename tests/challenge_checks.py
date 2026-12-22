"""Shared checks for the M11 challenges (tests/test_challenge03.py onward).

A challenge folder is a golden triple (ciphertext.txt, plaintext.txt,
key.json) plus two documents written for people: README.md (the public
page) and solve-path.md (the spoiler). The documents make claims, and each
challenge's test recomputes them from the tables with these helpers:

- `shown_commands(doc)`: every fenced block whose first line is
  `$ keypath …`, as (argv, the output the block shows). `run_shown` runs
  one through the real CLI in a scratch copy of the puzzle folder, so a
  test can require every block to be real output. `shown_runs(doc)` also
  gives each block's stdin: a first line ending in ` <<'EOF'` (docs/10
  §3.3's quoted heredoc) is followed by its body and a line `EOF`, and only
  then by the output.
- `readme_ciphertext(readme)`: the fenced block after "Ciphertext:".
- `cited_tables(text)` / `declared_tables(key)`: the `*.tsv` names a
  fairness answer cites, and the tables the key's surfaces and hops
  declare (docs/07 §1.5(b)), i.e. every table a solver needs.
- `keyed_units(ciphertext, key)`: (segment, word, unit, chunk) for every
  keyed unit, in ciphertext order.
- `two_set_ime(keys)`: what a greedy Korean 2-set IME types for `keys`,
  built from `ko_dubeolsik.tsv` alone.
- `character_cuts(run)`: every way to cut a key run into Dàqiān units that
  each can type a character (not only a bare phonetic letter such as ㄎ).

Pack II (challenges 07–12, docs/10 §10 M18) adds, each returning a list
of problems ([] when the check holds) so a test can show what it catches:

- `hints_problems(text)`: `hints.json` is exactly three setter-written
  hints, in `hints_json`'s one serialization; `load_hints` asserts it.
- `answer_line_problems(puzzle)`: the page's answer line, below the pack
  line, and true of the plaintext (one script, no punctuation, no
  capitals, NFC, single spaces) and of the ciphertext (no whitespace).
- `readme_problems(puzzle)`: the public page as docs/08 §10 lists it.
- `solve_path_problems(doc)`: docs/10 §3.3 over every `$ keypath` line of
  a 07–12 solve path; `run_every_shown` then runs every block (a heredoc
  block with its body on stdin) and compares the output.
- `spoiler_leaks(text)`: `scripts/check_spoilers.py`'s rules against the
  shipped 07–12 plaintexts; `published_solve_path(doc)` is the part of a
  solve path the public site copies.
- `kp1_line(puzzle)`: the key's line in `tests/golden/kp1.jsonl`.

and, for the facts a pack II solve path quotes: `unit_list` (a chunk's
candidates on a surface), `cuts_by_units` and `greedy_cut` (split counts
and the longest-first cut), `cedict_glosses` and `phrase_words` (table rows
as the table spells them), and `site_rows_problems` (every list a solve
path shows equals the one the public site derives from its shipped rows;
`playground_rows_problems` and `cli_en_row` for English words routed into
another language on the playground).
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import shlex
import shutil
import sys
import unicodedata
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator

import pytest

from keypath import registry
from keypath.cli import main
from keypath.errors import KeypathError
from keypath.layouts.ko_dubeolsik import FINALS, VOWELS, compose
from keypath.layouts.zh_daqian import keys_for_reading
from keypath.tables import ko_dubeolsik, zh_chars

ROOT = Path(__file__).resolve().parent.parent
PACK_LINE = "All keyboards in this pack are PC layouts; `keypath layouts` prints every one."
# The M11 playtest: a solver cannot recover spaces,
# and asked which language and punctuation an answer is judged in.
ANSWER_LINE = (
    "Checking an answer: the message is written in one language, with no "
    "punctuation or capital letters, and spaces are ignored, since the "
    "ciphertext carries none."
)
# docs/07 §7, amended by docs/10 §3.3 at M16 (the shell set): a decode,
# analyze or trace ciphertext holding any of these goes through
# --ciphertext-file with a quoted heredoc; a lookup or layouts argument
# holding one is single-quoted, or avoided.
HEREDOC_CHARACTERS = frozenset("'\"$\\;[]&()*|`")
TRIPLE = ("ciphertext.txt", "plaintext.txt", "key.json")


def puzzle_dir(name: str) -> Path:
    return ROOT / "puzzles" / name


def read(puzzle: Path, name: str) -> str:
    return (puzzle / name).read_text(encoding="utf-8")


def file_sha256(puzzle: Path, name: str) -> str:
    return hashlib.sha256((puzzle / name).read_bytes()).hexdigest()


def without_edition(key: dict[str, Any]) -> dict[str, Any]:
    """docs/07 §1.9: a re-minted key is compared minus these two fields."""
    return {k: v for k, v in key.items() if k not in ("keypath", "tables_sha256")}


def fenced_blocks(doc: str) -> list[str]:
    return re.findall(r"^```[a-z]*\n(.*?)^```$", doc, re.MULTILINE | re.DOTALL)


# docs/10 §3.3: the quoted heredoc that carries a ciphertext holding a
# shell-set character into `--ciphertext-file -` (M17: docs/08's Greek `;`).
HEREDOC_OPERATOR = " <<'EOF'"


def shown_runs(doc: str) -> list[tuple[list[str], str | None, str]]:
    """(argv after `keypath`, stdin or None, shown output) for each
    `$ keypath` block.  A first line ending in HEREDOC_OPERATOR is the
    documented `--ciphertext-file -` transport: the block's next lines, up
    to a line `EOF`, are the command's stdin (each LF-terminated, as bash
    feeds a heredoc), and the output is what follows that line."""
    shown: list[tuple[list[str], str | None, str]] = []
    for block in fenced_blocks(doc):
        first, _, output = block.partition("\n")
        if not first.startswith("$ keypath "):
            continue
        line, stdin = first[len("$ keypath "):], None
        if line.endswith(HEREDOC_OPERATOR):
            line = line[: -len(HEREDOC_OPERATOR)]
            lines = output.splitlines(keepends=True)
            assert "EOF\n" in lines, f"a heredoc with no closing EOF line: {first}"
            end = lines.index("EOF\n")
            stdin, output = "".join(lines[:end]), "".join(lines[end + 1:])
        argv = shlex.split(line)
        if stdin is not None:
            assert "--ciphertext-file" in argv and option(argv, "--ciphertext-file") == "-", (
                f"a heredoc feeds only `--ciphertext-file -`: {first}")
        shown.append((argv, stdin, output))
    return shown


def shown_commands(doc: str) -> list[tuple[list[str], str]]:
    """(argv after `keypath`, shown output) for each `$ keypath` block."""
    return [(argv, output) for argv, _stdin, output in shown_runs(doc)]


def keypath_lines(doc: str) -> list[str]:
    """`rest` of every line of `doc` starting `$ keypath ` (the text after
    that prefix), in document order (docs/10 §3.3)."""
    return [line[len("$ keypath "):] for line in doc.splitlines()
            if line.startswith("$ keypath ")]


def unquoted_shell_characters(rest: str) -> list[str]:
    """docs/10 §3.3 (i): the shell-set characters left in `rest` once its
    single-quoted spans, and its double-quoted spans free of `$`, `\\` and
    the backtick, are removed (an unmatched quote stays, and is one)."""
    out: list[str] = []
    i = 0
    while i < len(rest):
        ch = rest[i]
        if ch in "'\"":
            end = rest.find(ch, i + 1)
            if end != -1 and (ch == "'" or not set(rest[i + 1:end]) & set("$\\`")):
                i = end + 1
                continue
        if ch in HEREDOC_CHARACTERS:
            out.append(ch)
        i += 1
    return out


def bash_words(rest: str) -> list[str] | None:
    """docs/10 §3.3 (ii): bash's own parse of `rest`, the NUL-separated
    output of `bash -c "set -f; printf '%s\\0' " + rest`; None on a
    non-zero exit."""
    import subprocess

    proc = subprocess.run(["bash", "-c", "set -f; printf '%s\\0' " + rest],
                          capture_output=True, timeout=30)
    if proc.returncode != 0:
        return None
    words = proc.stdout.decode("utf-8").split("\0")
    assert words[-1] == ""
    return words[:-1]


def shell_problems(rest: str) -> list[str]:
    """Why the command line `$ keypath <rest>` is not shell-safe by docs/10
    §3.3's two checks ([] when it is).

    A line ending in HEREDOC_OPERATOR is §3.3's quoted heredoc: the operator
    is a redirection, not an argument, so (ii) compares shlex's words for
    the line without it (the argv the docs tests run) with bash's words for
    the line with it, closed by its `EOF` line.  (i) reads the whole line,
    so an unquoted `<<EOF` (whose body bash would expand) fails (ii)."""
    problems: list[str] = []
    left = unquoted_shell_characters(rest)
    if left:
        problems.append(f"(i) unquoted shell characters {left}")
    heredoc = rest.endswith(HEREDOC_OPERATOR)
    try:
        mine = shlex.split(rest[: -len(HEREDOC_OPERATOR)] if heredoc else rest)
    except ValueError as exc:
        mine = None
        problems.append(f"(ii) shlex cannot split it: {exc}")
    theirs = bash_words(rest + "\nEOF" if heredoc else rest)
    if mine is not None and theirs != mine:
        problems.append(f"(ii) shlex gives {mine}, bash {theirs}")
    return problems


def run_shown(
    argv: list[str],
    puzzle: Path,
    work: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    stdin: str | None = None,
) -> str:
    """Run `keypath <argv>` in `work`, a fresh copy of the puzzle's triple
    (so `--key key.json` reads the shipped key and `encode --out key.json`
    cannot overwrite it); return what it printed, as a block shows it.
    `stdin`, when given, is what the command reads on stdin (a heredoc
    block's body, `shown_runs`).

    The exit status must be 0, or 1 for a lookup that reports an ill-formed
    chunk ("well-formed: no"), the rule tests/test_setting_guide.py applies."""
    work.mkdir()
    for name in TRIPLE:
        shutil.copyfile(puzzle / name, work / name)
    monkeypatch.chdir(work)
    if stdin is not None:
        stream = io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")
        monkeypatch.setattr(sys, "stdin", stream)
    capsys.readouterr()
    status = main(argv)
    captured = capsys.readouterr()
    assert captured.err == "", (argv, captured.err)
    assert status == (1 if "well-formed: no" in captured.out else 0), (argv, status)
    return captured.out


def readme_ciphertext(readme: str) -> str:
    match = re.search(r"^Ciphertext:\n\n```\n(.*?)\n```$", readme, re.MULTILINE | re.DOTALL)
    assert match, "README has no 'Ciphertext:' block"
    return match.group(1)


def section(doc: str, heading: str) -> str:
    """The text under `## <heading>` up to the next `## ` heading."""
    match = re.search(
        rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", doc, re.MULTILINE | re.DOTALL
    )
    assert match, f"no section {heading!r}"
    return match.group(1)


def cited_tables(text: str) -> set[str]:
    return set(re.findall(r"`([a-z0-9_]+\.tsv)`", text))


def declared_tables(key: dict[str, Any]) -> set[str]:
    tables: set[str] = set()
    for segment in key["segments"]:
        surface = registry.surface(segment["language"], segment["layout"])
        assert surface is not None
        tables.update(surface.tables)
        hops, _tail = registry.split_route(segment["route"])
        for step in hops:
            source, target = step.removeprefix(registry.HOP_PREFIX).split(">")
            hop = registry.hop(source, target)
            assert hop is not None, step
            tables.update(hop.tables)
    return tables


def keyed_units(
    ciphertext: str, key: dict[str, Any]
) -> Iterator[tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]]:
    pos = 0
    for segment in key["segments"]:
        for word in segment["words"]:
            for unit in word.get("units", []):
                yield segment, word, unit, ciphertext[pos : pos + unit["len"]]
                pos += unit["len"]
    assert pos == len(ciphertext)


def recorded_encode(doc: str) -> list[str]:
    """The one `$ keypath encode` command the solve path records."""
    encodes = [argv for argv, _out in shown_commands(doc) if argv[0] == "encode"]
    assert len(encodes) == 1, encodes
    return encodes[0]


def option(argv: list[str], name: str) -> str:
    return argv[argv.index(name) + 1]


def load_key(puzzle: Path) -> dict[str, Any]:
    key: dict[str, Any] = json.loads(read(puzzle, "key.json"))
    return key


def two_set_ime(keys: str) -> str:
    """A greedy 2-set IME: a consonant after a vowel is a final (or joins
    the final into a compound) until a vowel claims it for a new syllable;
    vowels join into compounds. Built from ko_dubeolsik.tsv alone."""
    table = ko_dubeolsik().keys_by_jamo
    by_key = {k: j for j, k in table.items() if len(k) == 1}
    pairs = {k: j for j, k in table.items() if len(k) == 2}
    vowel_set, final_set = set(VOWELS), set(FINALS) - {""}
    out: list[str] = []
    initial = vowel = final = ""

    def flush() -> None:
        nonlocal initial, vowel, final
        if initial and vowel:
            out.append(compose(initial, vowel, final))
        elif initial or vowel:
            out.append(initial or vowel)
        initial = vowel = final = ""

    for key in keys:
        jamo = by_key[key]
        if jamo in vowel_set:
            if final:
                split = table[final]
                keep, moved = (by_key[split[0]], by_key[split[1]]) if len(split) == 2 else ("", final)
                final = keep
                flush()
                initial, vowel = moved, jamo
            elif vowel and pairs.get(table[vowel] + key) in vowel_set:
                vowel = pairs[table[vowel] + key]
            elif initial and not vowel:
                vowel = jamo
            else:
                flush()
                vowel = jamo
        elif initial and vowel and not final and jamo in final_set:
            final = jamo
        elif final and pairs.get(table[final] + key) in final_set:
            final = pairs[table[final] + key]
        else:
            flush()
            initial = jamo
    flush()
    return "".join(out)


BOPOMOFO_LETTERS = frozenset(chr(c) for c in range(0x3105, 0x312F + 1))  # ㄅ … ㄯ


def character_cuts(run: str, limit: int = 20) -> list[list[str]]:
    """Up to `limit` ways to cut `run` into (zh, zh_daqian) units whose
    candidates include a character, not only a bare phonetic letter.

    Tone 1 types no key on Dàqiān, so any digitless run might be a string
    of first-tone syllables; and libchewing lists each bopomofo letter as a
    candidate of its own reading (`d` types ㄎ, whose only candidate is ㄎ),
    so every phonetic key alone is a well-formed unit.  A run a solver
    could read as Chinese is one with a cut here."""
    surface = registry.surface("zh", "zh_daqian")
    assert surface is not None
    longest = max(len(keys_for_reading(r)) for r in zh_chars().valid_readings)

    def types_a_character(chunk: str) -> bool:
        try:
            parsed = surface.unit_candidates(chunk, "keyed")
        except KeypathError:
            return False
        return any(c not in BOPOMOFO_LETTERS for c in parsed.candidates)

    cuts: dict[int, list[list[str]]] = {len(run): [[]]}
    for start in range(len(run) - 1, -1, -1):
        found: list[list[str]] = []
        for end in range(start + 1, min(len(run), start + longest) + 1):
            if types_a_character(run[start:end]):
                found.extend([run[start:end], *rest] for rest in cuts[end])
        cuts[start] = found[:limit]
    return cuts[0]



# ============================================ pack II (docs/10 §10 M18)

PACK_TWO = tuple(range(7, 13))  # challenges 07–11 and the meta 12
HINT_COUNT = 3
# The answer line's "one script" for each source language: the first word
# of every letter's Unicode name, as test_challenge_checks.py reads 03–06.
ANSWER_SCRIPTS = {"zh": "CJK", "ko": "HANGUL", "ru": "CYRILLIC", "el": "GREEK",
                  "en": "LATIN", "es": "LATIN", "vi": "LATIN"}
DIFFICULTIES = ("easy", "medium", "hard", "expert", "meta")
# tools/copy_docs.py's SETTER_NOTES in the site repository: the public
# copy of a solve path ends at the first of these headings.
SETTER_NOTES = re.compile(r"^## (Leakage|How it was minted|Fairness checklist|Playtest)\b",
                          re.MULTILINE)
# Command-looking lines a fence may hold only as a `$ keypath` block's
# first line (tests/test_setting_guide.py applies the same rule to docs/08).
_COMMAND_LINE = re.compile(r"^(\.venv/bin/)?(keypath (encode|decode|analyze|layouts|lookup|"
                           r"type|trace|key)\b|python\S* |pytest\b)")


def pack_two_folders() -> list[Path]:
    """The shipped folders of challenges 07–12, in order."""
    folders = [puzzle_dir(f"challenge-{n:02d}") for n in PACK_TWO]
    return [folder for folder in folders if folder.is_dir()]


def hints_json(hints: list[str]) -> str:
    """The one serialization of a `hints.json`: a JSON array of the hints in
    the order the site reveals them, indented by two spaces, UTF-8 as is,
    ending in a line feed."""
    return json.dumps(hints, ensure_ascii=False, indent=2) + "\n"


def hints_problems(text: str) -> list[str]:
    """Why `text` is not a valid `hints.json` ([] when it is): exactly
    HINT_COUNT distinct, non-empty, one-line NFC strings, serialized by
    `hints_json`."""
    try:
        hints = json.loads(text)
    except ValueError as exc:
        return [f"not JSON: {exc}"]
    if not isinstance(hints, list) or not all(isinstance(h, str) for h in hints):
        return ["not a JSON array of strings"]
    problems: list[str] = []
    if len(hints) != HINT_COUNT:
        problems.append(f"{len(hints)} hints, not {HINT_COUNT}")
    for number, hint in enumerate(hints, 1):
        if not hint.strip():
            problems.append(f"hint {number} is empty")
        elif hint != hint.strip() or "\n" in hint:
            problems.append(f"hint {number} has surrounding space or a line break")
        if unicodedata.normalize("NFC", hint) != hint:
            problems.append(f"hint {number} is not NFC")
    if len(set(hints)) != len(hints):
        problems.append("two hints are the same")
    if not problems and text != hints_json(hints):
        problems.append("not in hints_json's serialization")
    return problems


def load_hints(puzzle: Path) -> list[str]:
    text = read(puzzle, "hints.json")
    assert hints_problems(text) == [], (puzzle.name, hints_problems(text))
    hints: list[str] = json.loads(text)
    return hints


def answer_line_problems(puzzle: Path) -> list[str]:
    """The M11 answer line on a pack II page, and
    what it says, checked against the triple: the plaintext is one script
    (ANSWER_SCRIPTS of the key's source language), with no punctuation and
    no capitals, in NFC with single spaces between words; the ciphertext
    holds no whitespace."""
    problems: list[str] = []
    readme = " ".join(read(puzzle, "README.md").split())
    if ANSWER_LINE not in readme:
        problems.append("the page has no answer line")
    elif PACK_LINE not in readme or readme.index(PACK_LINE) > readme.index(ANSWER_LINE):
        problems.append("the pack line does not come before the answer line")
    if any(c.isspace() for c in read(puzzle, "ciphertext.txt")):
        problems.append("the ciphertext holds whitespace")
    plaintext = read(puzzle, "plaintext.txt")
    if unicodedata.normalize("NFC", plaintext) != plaintext:
        problems.append("the plaintext is not NFC")
    if plaintext != " ".join(plaintext.split()):
        problems.append("the plaintext has spacing other than single spaces between words")
    letters = "".join(plaintext.split())
    punctuation = [c for c in letters if unicodedata.category(c).startswith("P")]
    if punctuation:
        problems.append(f"the plaintext has punctuation {punctuation}")
    if letters != letters.lower():
        problems.append("the plaintext has capital letters")
    language = load_key(puzzle)["source_language"]
    scripts = {unicodedata.name(c, "?").split()[0] for c in letters}
    if scripts != {ANSWER_SCRIPTS.get(language)}:
        problems.append(f"the plaintext's scripts are {sorted(scripts)}, "
                        f"not {ANSWER_SCRIPTS.get(language)} alone for {language}")
    return problems


def readme_problems(puzzle: Path) -> list[str]:
    """The public page as docs/08 §10 lists it: a `# Challenge #N: Title`
    heading; the key's one hint as a blockquote; the ciphertext in a fenced
    block after "Ciphertext:"; a `Difficulty: …` line; the pack line and the
    answer line (`answer_line_problems`); the spoiler files; and nothing
    that `spoiler_leaks` flags outside the ciphertext."""
    problems: list[str] = []
    readme = read(puzzle, "README.md")
    number = int(puzzle.name.removeprefix("challenge-"))
    if not re.match(rf"# Challenge #{number}: \S.*\n", readme):
        problems.append(f"no '# Challenge #{number}: Title' heading")
    hints = [s["hint"] for s in load_key(puzzle)["segments"] if "hint" in s]
    quoted = [" ".join(line.removeprefix("> ") for line in block.splitlines())
              for block in re.findall(r"^(> .*(?:\n> .*)*)$", readme, re.MULTILINE)]
    if len(hints) != 1 or quoted != hints:
        problems.append(f"the blockquote {quoted} is not the key's one hint {hints}")
    ciphertext = read(puzzle, "ciphertext.txt")
    match = re.search(r"^Ciphertext:\n\n```\n(.*?)\n```$", readme, re.MULTILINE | re.DOTALL)
    if not match or match.group(1) != ciphertext:
        problems.append("no 'Ciphertext:' block holding ciphertext.txt")
    levels = re.findall(r"^Difficulty: (\w+)\.$", readme, re.MULTILINE)
    if len(levels) != 1 or levels[0] not in DIFFICULTIES:
        problems.append(f"Difficulty lines {levels}, not one of {DIFFICULTIES}")
    problems.extend(answer_line_problems(puzzle))
    spoilers = readme[readme.find("Spoilers"):] if "Spoilers" in readme else ""
    for name in ("solve-path.md", "plaintext.txt", "key.json"):
        if f"`{name}`" not in spoilers:
            problems.append(f"the spoiler list does not name `{name}`")
    for leak in spoiler_leaks(readme.replace(ciphertext, "")):
        problems.append(f"the page leaks {leak.rule} {leak.text!r} ({leak.source})")
    return problems


def solve_path_problems(doc: str) -> list[str]:
    """docs/10 §3.3 over a 07–12 solve path, every argument: each
    `$ keypath` line passes both shell checks (`shell_problems`) and is the
    first line of a fenced block, so `run_every_shown` runs it; a decode,
    analyze or trace ciphertext holding a shell-set character comes through
    `--ciphertext-file` (a quoted heredoc), never as an argument; and no
    other fenced line is a command."""
    problems: list[str] = []
    for rest in keypath_lines(doc):
        problems.extend(f"`$ keypath {rest}`: {p}" for p in shell_problems(rest))
    runs = shown_runs(doc)
    if len(runs) != len(keypath_lines(doc)):
        problems.append(f"{len(keypath_lines(doc))} `$ keypath` lines, but only {len(runs)} "
                        "open a fenced block")
    for block in fenced_blocks(doc):
        lines = block.splitlines()
        body = lines[1:] if lines and lines[0].startswith("$ keypath ") else lines
        problems.extend(f"a command inside a block: {line}" for line in body
                        if line.startswith("$ ") or _COMMAND_LINE.match(line))
    for argv, _stdin, _output in runs:
        if argv[0] in ("decode", "analyze", "trace"):
            for i, arg in enumerate(argv[1:], 1):
                if (not arg.startswith("--") and argv[i - 1] not in ("--key", "--ciphertext-file")
                        and set(arg) & HEREDOC_CHARACTERS):
                    problems.append(f"a shell-set ciphertext as an argument: {argv}")
    return problems


def run_every_shown(
    doc: str,
    puzzle: Path,
    work: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> int:
    """Run every `$ keypath` block of `doc` (`run_shown`, a heredoc block
    with its body on stdin), each in its own copy of the triple under
    `work`, and require the output the block shows; return the count."""
    runs = shown_runs(doc)
    work.mkdir(parents=True, exist_ok=True)
    for i, (argv, stdin, output) in enumerate(runs):
        got = run_shown(argv, puzzle, work / f"cmd{i:02d}", capsys, monkeypatch, stdin=stdin)
        assert got == output, argv
    return len(runs)


@cache
def check_spoilers() -> ModuleType:
    """scripts/check_spoilers.py, loaded as a module."""
    path = ROOT / "scripts" / "check_spoilers.py"
    spec = importlib.util.spec_from_file_location("check_spoilers", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def spoiler_leaks(text: str) -> list[Any]:
    """`scripts/check_spoilers.py`'s leaks of `text` from the shipped 07–12
    plaintexts, less its allowlist (`Leak(rule, text, source)` tuples)."""
    cs = check_spoilers()
    plaintexts = cs.load_plaintexts(ROOT, None)
    allow = cs.normalized_allowlist(cs.read_allowlist(cs.ALLOWLIST))
    leaks: list[Any] = cs.find_leaks(text, plaintexts, allow)
    return leaks


def published_solve_path(doc: str) -> str:
    """The part of a solve path the public site copies: everything before
    the first setter's-notes heading (SETTER_NOTES)."""
    notes = SETTER_NOTES.search(doc)
    assert notes, "a solve path with no setter's notes heading"
    return doc[: notes.start()]


def kp1_line(puzzle: Path) -> str:
    """The kp1 string `tests/golden/kp1.jsonl` records for the puzzle's key."""
    source = f"puzzles/{puzzle.name}/key.json"
    lines = (ROOT / "tests" / "golden" / "kp1.jsonl").read_text(encoding="utf-8").splitlines()
    found = [record["kp1"] for record in map(json.loads, lines)
             if record["source"] == source and record["path"] == []]
    assert len(found) == 1, (source, len(found))
    kp1: str = found[0]
    return kp1


# ============================== pack II: what a solve path quotes, recomputed
#
# docs/10 §10 M18: "a test recomputes every candidate list, rank, split count
# and gloss its solve path quotes from `tables/` and asserts that each list
# comes from rows the site ships".  These helpers read the registry and
# tables/; `site_rows_problems` compares every list a solve path's commands
# show with the site's shipped rows (tests/site_parity.py).


def unit_list(language: str, layout: str, chunk: str) -> tuple[str, ...] | None:
    """The chunk's candidates on the surface (keyed), or None when the chunk
    is not a well-formed unit there."""
    surface = registry.surface(language, layout)
    assert surface is not None, (language, layout)
    try:
        return tuple(surface.unit_candidates(chunk, "keyed").candidates)
    except KeypathError:
        return None


def cuts_by_units(language: str, layout: str, keys: str) -> dict[int, int]:
    """{number of units: number of cuts} over every way to cut `keys` into
    well-formed units of the surface (keyed); the values sum to
    scripts/analysis.py's `unit_parses`."""
    from collections import Counter

    ways: list[Counter[int]] = [Counter() for _ in range(len(keys) + 1)]
    ways[0][0] = 1
    for i in range(len(keys)):
        if not ways[i]:
            continue
        for j in range(i + 1, len(keys) + 1):
            if unit_list(language, layout, keys[i:j]) is not None:
                for units, count in ways[i].items():
                    ways[j][units + 1] += count
    return dict(sorted(ways[len(keys)].items()))


def greedy_cut(language: str, layout: str, keys: str) -> list[str]:
    """Longest-first: at each position the longest well-formed unit (the
    habit a solver of a one-candidate keyboard falls into)."""
    out: list[str] = []
    i = 0
    while i < len(keys):
        j = next((j for j in range(len(keys), i, -1)
                  if unit_list(language, layout, keys[i:j]) is not None), None)
        assert j is not None, f"no unit starts at {keys[i:]!r}"
        out.append(keys[i:j])
        i = j
    return out


def tsv_rows(name: str, key: str) -> list[list[str]]:
    """The rows of tables/<name> whose first field is `key`, in file order."""
    rows: list[list[str]] = []
    for line in (ROOT / "tables" / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line:
            continue
        fields = line.split("\t")
        if fields[0] == key:
            rows.append(fields)
    return rows


def cedict_glosses(word: str) -> list[str]:
    """CC-CEDICT's gloss field for each row of `word` in
    tables/zh_en_cedict.tsv, in file order, exactly as the table spells it
    (keypath.tables.cedict() lowercases them)."""
    return [fields[1] for fields in tsv_rows("zh_en_cedict.tsv", word)]


@cache
def phrase_words() -> frozenset[str]:
    """Every word of tables/zh_phrases.tsv (column 1)."""
    words = set()
    for line in (ROOT / "tables" / "zh_phrases.tsv").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            words.add(line.split("\t")[0])
    return frozenset(words)


def site_rows_problems(doc: str, puzzle: Path) -> list[str]:
    """Where a solve path's commands show something the public site cannot
    (docs/10 §10 M18; [] when every one is checkable there):

    - `lookup --layout L`: L is a workbench layout, and on each surface of
      L every chunk's candidate list (or its rejection) equals the one the
      site's shipped rows give;
    - `type --layout L`: the same, for each unit the command prints;
    - `layouts A [B]`: a keyboard the site draws (data/layouts.json);
    - an `encode` without `--segments` (the playground): the playground
      offers its surface for the source language, and for English routed
      into another language (`playground_rows_problems`) every word is in
      the site's vocabulary and its shipped row is our own encoder's.
    The caller skips when the site clone is absent (site_parity.site_present)."""
    import site_parity as sp

    problems: list[str] = []
    workbench = sp.site_workbench_layouts()
    drawn = set(sp._site_json("layouts.json"))

    def compare(layout: str, chunk: str) -> None:
        for surface in registry.surfaces_with_layout(layout):
            ours = unit_list(surface.language, layout, chunk)
            theirs = sp.site_candidates(surface.language, layout, chunk)
            if ours != theirs:
                problems.append(f"{surface.name} {chunk!r}: CLI {ours}, site {theirs}")

    for argv, stdin, output in shown_runs(doc):
        command = argv[0]
        if command in ("lookup", "type"):
            layout = option(argv, "--layout")
            if layout not in workbench:
                problems.append(f"{command} on {layout}, which the workbench does not offer")
                continue
            if command == "lookup":
                valued = ("--layout", "--language", "--top", "--selector-mode")
                chunks = [a for i, a in enumerate(argv[1:], 1)
                          if not a.startswith("--") and argv[i - 1] not in valued]
            else:
                chunks = [line.split()[1] for line in output.splitlines()[1:] if line.strip()]
            for chunk in chunks:
                compare(layout, chunk)
        elif command == "layouts":
            problems.extend(f"no keyboard picture of {layout}" for layout in argv[1:]
                            if layout not in drawn)
        elif command == "encode" and "--segments" not in argv:
            source = option(argv, "--source-lang")
            route = option(argv, "--route") if "--route" in argv else source
            layout = option(argv, "--layout") if "--layout" in argv else registry.layouts_for(route)[0]
            if sp.site_id(route, layout) not in sp.site_playground_chips(source):
                problems.append(f"the playground offers no {layout} chip for source {source}")
            if source == "en" and route != "en":
                problems.extend(playground_rows_problems(route, layout, argv[-1], output))
    return problems


def cli_en_row(route: str, layout: str, word: str) -> list[Any] | None:
    """The row our own encoder gives the English `word` routed to `route`
    onto `layout`, in the form of the site's playground rows
    (site_parity.site_en_row), or None where the word stays a literal:
    [target, hop index, hop list size, keys, unit lengths], then the
    homophone indices on a homophone surface, then the candidate count and
    head (the first four) on a Japanese one."""
    from keypath.walk import encode

    result = encode(word, source_language="en", route_language=route, layout=layout)
    entry = result.key["segments"][0]["words"][0]
    if "literal" in entry:
        return None
    surface = registry.surface(route, layout)
    hop = registry.hop("en", route)
    assert surface is not None and hop is not None, (route, layout)
    units = entry["units"]
    target, _end = surface.decode_word(result.ciphertext, 0, units, "keyed")
    row: list[Any] = [target, entry["translation"]["index"], len(hop.edge.backward(target)),
                      result.ciphertext, [unit["len"] for unit in units]]
    if surface.homophone_layer:
        row.append([unit["homophone_index"] for unit in units])
    if route == "ja":
        assert len(units) == 1, (word, units)  # a Japanese word is one unit
        parsed = surface.unit_candidates(result.ciphertext, "keyed")
        row += [len(parsed.candidates), list(parsed.candidates[:4])]
    return row


def playground_rows_problems(route: str, layout: str, text: str, output: str) -> list[str]:
    """docs/10 §10 M18: an English text the solve path encodes on the
    playground, routed into `route` onto `layout`, is confirmed there only
    if every word is in the site's vocabulary and its shipped row (hop
    target, rank and list size, keys, unit lengths and picks) is our own
    encoder's; and the rows' keys, in order, are the ciphertext the block
    shows ([] when all holds)."""
    import site_parity as sp

    problems: list[str] = []
    sid = sp.site_id(route, layout)
    keys: list[str] = []
    for word in re.findall(r"[a-z]+", text.lower()):
        if word not in sp.site_vocabulary():
            problems.append(f"{word!r} is not in the site's vocabulary")
            continue
        theirs, ours = sp.site_en_row(sid, word), cli_en_row(route, layout, word)
        if theirs != ours:
            problems.append(f"{word!r} on {sid}: CLI row {ours}, site row {theirs}")
        if theirs is not None:
            keys.append(theirs[3])
    shown = output.splitlines()[0] if output else ""
    if "".join(keys) != shown:
        problems.append(f"the site's rows type {''.join(keys)!r}, the block shows {shown!r}")
    return problems
