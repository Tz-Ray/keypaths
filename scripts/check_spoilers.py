#!/usr/bin/env python3
"""Keep the answers of challenges 07–12 out of history (docs/10 §10 M18).

Run it before every push, over the commit messages about to leave and over
every hints file ever committed:

    python scripts/check_spoilers.py commits            # @{u}..HEAD here
    python scripts/check_spoilers.py --repo ../keypath-site commits
    python scripts/check_spoilers.py commits -- NEW --not --remotes=origin
    python scripts/check_spoilers.py hints              # every hints.json
    python scripts/check_spoilers.py text "a draft message"   (or stdin)

`scripts/pre-push-spoilers.sh` runs `commits` and `hints` as a git pre-push
hook; it is not installed automatically.

**Tokens.** A text is put in NFC, then `str.casefold`. A *CJK run* is a
maximal run of Han, kana or Hangul characters (by Unicode block, below); an
*alphabetic word* is a maximal `[^\\W\\d_]+` run of Latin (Vietnamese
included), Cyrillic or Greek letters. Everything else separates tokens.

**Rules.** A text leaks when, taken from one 07–12 plaintext, it holds

- `cjk-run`: 4 or more consecutive characters of a plaintext CJK run;
- `long-word`: an alphabetic word of 6 or more letters that is a word of
  the plaintext (words are compared whole);
- `word-sequence`: 3 or more consecutive tokens (words of any length, a
  CJK run counting as one token) that are consecutive in the plaintext.

Each leak is reported as its maximal match. A leak whose matched string is
a line of `scripts/spoiler_allowlist.txt` (compared after the same
normalization) is exempt; each such line needs a comment
above it that says why.

**Plaintexts.** `puzzles/challenge-07…12/plaintext.txt` under `--root`
(default: this repository), those that exist; with `--spec`, also the
`plaintext` of every challenge 7–12 in a design-spec JSON
(`{"challenges": [{"n": 7, "plaintext": …}, …]}`), for use before the
challenges are minted. With neither, the check refuses to run.

**Modes.** `commits` reads the full message (subject and body) of each
commit `git log REV…` lists, by default `@{u}..HEAD`, in `--repo`
(default: the current directory), so it serves this repository and the
site's alike. `hints` reads every `puzzles/challenge-*/hints.json` blob at
every commit of every ref, and the working-tree copies, each distinct
(path, content) once; a hints file is checked string by string (every
string in its JSON, or the raw text when it is not JSON).

Exit status: 0 no leak, 1 a leak (each printed on stdout), 2 the check
could not run. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterable, NamedTuple

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = ROOT / "scripts" / "spoiler_allowlist.txt"
PACK_TWO = range(7, 13)  # challenges 07–11 and the meta 12
HINTS_PATH = re.compile(r"^puzzles/challenge-\d+/hints\.json$")

CJK = "cjk"
WORD = "word"
RULE_CJK = "cjk-run"
RULE_WORD = "long-word"
RULE_SEQUENCE = "word-sequence"
MIN_CJK = 4
MIN_WORD = 6
MIN_SEQUENCE = 3

# Han, kana and Hangul by Unicode block (inclusive code point ranges).
_CJK_RANGES = (
    (0x1100, 0x11FF),    # Hangul Jamo
    (0x2E80, 0x2FDF),    # CJK Radicals Supplement, Kangxi Radicals
    (0x3005, 0x3005),    # 々 ideographic iteration mark
    (0x3007, 0x3007),    # 〇 ideographic number zero
    (0x3021, 0x3029),    # Hangzhou numerals
    (0x3038, 0x303B),
    (0x3040, 0x30FF),    # Hiragana, Katakana
    (0x3130, 0x318F),    # Hangul Compatibility Jamo
    (0x31F0, 0x31FF),    # Katakana Phonetic Extensions
    (0x3400, 0x4DBF),    # CJK Extension A
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0xA960, 0xA97F),    # Hangul Jamo Extended-A
    (0xAC00, 0xD7FF),    # Hangul Syllables, Jamo Extended-B
    (0xF900, 0xFAFF),    # CJK Compatibility Ideographs
    (0xFF66, 0xFF9F),    # halfwidth katakana
    (0xFFA0, 0xFFDC),    # halfwidth Hangul
    (0x1AFF0, 0x1B16F),  # kana supplements and extensions
    (0x20000, 0x3FFFF),  # CJK Extensions B onwards, compatibility supplement
)
_SCRIPT_WORD = re.compile(r"\b(LATIN|CYRILLIC|GREEK)\b")
_LETTER = re.compile(r"[^\W\d_]")


class Token(NamedTuple):
    kind: str  # CJK or WORD
    text: str


class Plaintext(NamedTuple):
    label: str
    text: str


class Leak(NamedTuple):
    rule: str
    text: str
    source: str  # the plaintext's label


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def is_cjk(ch: str) -> bool:
    code = ord(ch)
    return any(lo <= code <= hi for lo, hi in _CJK_RANGES)


def is_alphabetic(ch: str) -> bool:
    """A letter (`[^\\W\\d_]`) of the Latin, Cyrillic or Greek script."""
    return bool(_LETTER.match(ch)) and bool(_SCRIPT_WORD.search(unicodedata.name(ch, "")))


def tokens(text: str) -> list[Token]:
    out: list[Token] = []
    text = normalize(text)
    i = 0
    while i < len(text):
        for kind, belongs in ((CJK, is_cjk), (WORD, is_alphabetic)):
            if belongs(text[i]):
                j = i + 1
                while j < len(text) and belongs(text[j]):
                    j += 1
                out.append(Token(kind, text[i:j]))
                i = j
                break
        else:
            i += 1
    return out


def _maximal_matches(message: list[Any], source: list[Any], minimum: int) -> list[tuple[int, int]]:
    """(start, length) in `message` of every maximal common run of at least
    `minimum` items with `source` (a run is maximal when neither end can
    grow in both sequences at once)."""
    found: list[tuple[int, int]] = []
    for i in range(len(message)):
        for j in range(len(source)):
            if message[i] != source[j]:
                continue
            if i and j and message[i - 1] == source[j - 1]:
                continue  # not the left end of its run
            n = 0
            while i + n < len(message) and j + n < len(source) and message[i + n] == source[j + n]:
                n += 1
            if n >= minimum:
                found.append((i, n))
    return found


def find_leaks(text: str, plaintexts: Iterable[Plaintext],
               allowlist: frozenset[str] = frozenset()) -> list[Leak]:
    """Every leak of `text` from `plaintexts`, in a stable order, without
    those whose matched string is in `allowlist` (already normalized)."""
    mine = tokens(text)
    leaks: list[Leak] = []
    for plain in plaintexts:
        theirs = tokens(plain.text)
        runs = [t.text for t in theirs if t.kind == CJK]
        for token in mine:
            if token.kind != CJK:
                continue
            for run in runs:
                for start, n in _maximal_matches(list(token.text), list(run), MIN_CJK):
                    leaks.append(Leak(RULE_CJK, token.text[start:start + n], plain.label))
        words = {t.text for t in theirs if t.kind == WORD and len(t.text) >= MIN_WORD}
        leaks.extend(Leak(RULE_WORD, t.text, plain.label)
                     for t in mine if t.kind == WORD and t.text in words)
        for start, n in _maximal_matches(mine, theirs, MIN_SEQUENCE):
            leaks.append(Leak(RULE_SEQUENCE, " ".join(t.text for t in mine[start:start + n]),
                              plain.label))
    unique: list[Leak] = []
    for leak in leaks:
        if leak not in unique and leak.text not in allowlist:
            unique.append(leak)
    return unique


# ------------------------------------------------------------------ inputs

def load_plaintexts(root: Path, spec: Path | None) -> list[Plaintext]:
    """The 07–12 plaintexts under `root`, then those of `spec`; a text
    already loaded is not repeated."""
    found: list[Plaintext] = []
    for n in PACK_TWO:
        path = root / "puzzles" / f"challenge-{n:02d}" / "plaintext.txt"
        if path.is_file():
            found.append(Plaintext(f"challenge-{n:02d}", path.read_text(encoding="utf-8")))
    if spec is not None:
        data = json.loads(spec.read_text(encoding="utf-8"))
        for challenge in data["challenges"]:
            if challenge["n"] in PACK_TWO:
                found.append(Plaintext(f"spec #{challenge['n']:02d}", challenge["plaintext"]))
    unique: list[Plaintext] = []
    for plain in found:
        if plain.text not in [p.text for p in unique]:
            unique.append(plain)
    return unique


def read_allowlist(path: Path) -> list[str]:
    """The allowlist's entries: every line that is neither blank nor a
    `#` comment, stripped."""
    if not path.is_file():
        return []
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def normalized_allowlist(entries: Iterable[str]) -> frozenset[str]:
    return frozenset(normalize(entry) for entry in entries)


class GitError(Exception):
    pass


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: "
                       f"{proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout.decode("utf-8", "replace")


def commit_messages(repo: Path, revs: list[str]) -> list[tuple[str, str]]:
    """(sha, full message) of every commit `git log REVS` lists."""
    out = _git(repo, "log", "--format=%H%x1f%B%x1e", *revs, "--")
    messages: list[tuple[str, str]] = []
    for record in out.split("\x1e"):
        if "\x1f" in record:
            sha, message = record.split("\x1f", 1)
            messages.append((sha.strip(), message))
    return messages


def hints_files(repo: Path) -> list[tuple[str, str]]:
    """(label, content) of every distinct (path, content) of a
    `puzzles/challenge-*/hints.json`: at every commit of every ref, oldest
    first (label `<sha>:<path>`), then in the working tree (label
    `working tree:<path>`)."""
    seen: set[tuple[str, str]] = set()
    files: list[tuple[str, str]] = []

    def add(label: str, path: str, content: str) -> None:
        if (path, content) not in seen:
            seen.add((path, content))
            files.append((f"{label}:{path}", content))

    commits = _git(repo, "rev-list", "--all", "--reverse", "--",
                   "puzzles/challenge-*/hints.json").split()
    blobs: dict[str, str] = {}
    for commit in commits:
        listing = _git(repo, "ls-tree", "-r", "-z", commit, "--", "puzzles").split("\0")
        for entry in listing:
            if "\t" not in entry:
                continue
            meta, path = entry.split("\t", 1)
            if not HINTS_PATH.match(path):
                continue
            blob = meta.split()[2]
            if blob not in blobs:
                blobs[blob] = _git(repo, "cat-file", "blob", blob)
            add(commit[:10], path, blobs[blob])
    toplevel = Path(_git(repo, "rev-parse", "--show-toplevel").strip())
    for path in sorted((toplevel / "puzzles").glob("challenge-*/hints.json")):
        relative = path.relative_to(toplevel).as_posix()
        if HINTS_PATH.match(relative):
            add("working tree", relative, path.read_text(encoding="utf-8", errors="replace"))
    return files


def hint_strings(content: str) -> list[str]:
    """Every string in a hints file's JSON, in document order; the raw text
    when it is not JSON."""
    try:
        data = json.loads(content)
    except ValueError:
        return [content]
    strings: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            strings.append(value)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)

    walk(data)
    return strings


# ------------------------------------------------------------------ CLI

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="check_spoilers.py",
        description="Fail on text that gives away a challenge 07-12 answer (docs/10 §10 M18).")
    parser.add_argument("--repo", type=Path, default=Path("."),
                        help="the git repository to read (default: the current directory)")
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="where puzzles/challenge-07..12/plaintext.txt are read "
                             "(default: this repository)")
    parser.add_argument("--spec", type=Path,
                        help="also read the plaintexts of a design-spec JSON")
    parser.add_argument("--allowlist", type=Path, default=ALLOWLIST)
    modes = parser.add_subparsers(dest="mode", required=True)
    commits = modes.add_parser("commits", help="commit messages (default range @{u}..HEAD)")
    commits.add_argument("revs", nargs="*", default=["@{u}..HEAD"],
                         help="git log revisions; put `--` first for options such as --not")
    modes.add_parser("hints", help="every puzzles/challenge-*/hints.json at every commit")
    text = modes.add_parser("text", help="the given strings (stdin when none)")
    text.add_argument("strings", nargs="*")
    return parser


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    plaintexts = load_plaintexts(args.root, args.spec)
    if not plaintexts:
        print(f"check_spoilers: no plaintext of challenges 07-12 under {args.root}; "
              "pass --spec with the design spec JSON before they are minted", file=sys.stderr)
        return 2
    allow = normalized_allowlist(read_allowlist(args.allowlist))
    texts: list[tuple[str, str]] = []
    try:
        if args.mode == "commits":
            messages = commit_messages(args.repo, args.revs)
            texts = [(f"commit {sha[:10]}", message) for sha, message in messages]
            what = _plural(len(messages), "commit message")
        elif args.mode == "hints":
            files = hints_files(args.repo)
            texts = [(label, s) for label, content in files for s in hint_strings(content)]
            what = _plural(len(files), "hints file")
        else:
            strings = args.strings or [sys.stdin.read()]
            texts = [("text", s) for s in strings]
            what = _plural(len(strings), "text")
    except GitError as exc:
        print(f"check_spoilers: {exc}", file=sys.stderr)
        return 2
    count = 0
    for where, text in texts:
        for leak in find_leaks(text, plaintexts, allow):
            print(f"{where}: {leak.rule} {leak.text!r} (from {leak.source})")
            count += 1
    labels = ", ".join(p.label for p in plaintexts)
    verdict = "no leak" if count == 0 else _plural(count, "leak")
    print(f"check_spoilers: {what} checked against {_plural(len(plaintexts), 'plaintext')} "
          f"({labels}): {verdict}")
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main())
