"""scripts/check_spoilers.py: docs/10 §10 M18 "Spoilers".

The check runs before a push over the commit messages about to leave
(`@{u}..HEAD`, in this repository or the site's) and over every
`hints.json` at every commit. Tokens: NFC then `str.casefold`; a CJK run
is a maximal run of Han, kana or Hangul; an alphabetic word a maximal
`[^\\W\\d_]+` run in Latin (Vietnamese included), Cyrillic or Greek. It
fails on a CJK run of ≥ 4 characters, an alphabetic word of ≥ 6 letters
or ≥ 3 consecutive words of any length taken from a 07–12 plaintext,
unless the string is in `scripts/spoiler_allowlist.txt`.

Every rule is tested here on synthetic plaintexts, never on the pack's
own answers, so this file gives nothing away.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_spoilers.py"
HOOK = ROOT / "scripts" / "pre-push-spoilers.sh"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_spoilers_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cs = _load()

# Synthetic answers, one per token kind (none is a pack II plaintext).
HAN = "山高月小水落石出"
KANA = "ひらがなとカタカナのことば"
HANGUL = "한국어로쓴긴문장"
ENGLISH = "meet me under the old clocktower tonight"
VIETNAMESE = "một người bạn hỏi tôi đường"
SYNTHETIC = [cs.Plaintext(f"synthetic-{i}", text)
             for i, text in enumerate((HAN, KANA, HANGUL, ENGLISH, VIETNAMESE))]


def leaks(text: str, allowlist: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    return [(leak.rule, leak.text) for leak in cs.find_leaks(text, SYNTHETIC, allowlist)]


# ================================================================ tokens

def test_tokens_are_nfc_then_casefold() -> None:
    decomposed = "To\u0302i"  # T o + combining circumflex + i
    assert cs.tokens(decomposed) == [cs.Token(cs.WORD, "tôi")]
    assert cs.tokens("STRASSE Straße") == [cs.Token(cs.WORD, "strasse")] * 2
    assert cs.tokens("ΣΟΦΟΣ") == [cs.Token(cs.WORD, "σοφοσ")]  # casefold, not lower


def test_an_alphabetic_word_is_a_letter_run_in_latin_cyrillic_or_greek() -> None:
    assert [t.text for t in cs.tokens("Một người, ĐƯỜNG!")] == ["một", "người", "đường"]
    assert [t.text for t in cs.tokens("Καλημέρα мир")] == ["καλημέρα", "мир"]
    # digits and the underscore end a word: [^\W\d_]+
    assert [t.text for t in cs.tokens("abc_def1ghi")] == ["abc", "def", "ghi"]
    # letters of other scripts are not words; Bopomofo is neither kind
    assert cs.tokens("مرحبا שלום ㄅㄆㄇ 123") == []
    assert all(t.kind == cs.WORD for t in cs.tokens("Một Καλημέρα мир"))


def test_a_cjk_run_is_a_maximal_run_of_han_kana_or_hangul() -> None:
    assert cs.tokens("他鄉，遇故知") == [cs.Token(cs.CJK, "他鄉"), cs.Token(cs.CJK, "遇故知")]
    assert cs.tokens("漢字かなカナ한글") == [cs.Token(cs.CJK, "漢字かなカナ한글")]
    assert cs.tokens("abc漢字def") == [cs.Token(cs.WORD, "abc"), cs.Token(cs.CJK, "漢字"),
                                        cs.Token(cs.WORD, "def")]
    assert cs.tokens("〇々ラーメン𠀀") == [cs.Token(cs.CJK, "〇々ラーメン𠀀")]
    assert cs.tokens("ㄅ漢") == [cs.Token(cs.CJK, "漢")]


# ================================================================ the three rules

def test_a_cjk_run_of_four_from_a_plaintext_fails() -> None:
    assert leaks("水落石出") == [(cs.RULE_CJK, "水落石出")]
    assert leaks("他說水落石出了") == [(cs.RULE_CJK, "水落石出")]
    assert leaks("月小水落石出") == [(cs.RULE_CJK, "月小水落石出")]  # the maximal match
    assert leaks("月小水") == []                  # three characters pass
    assert leaks("山高水落") == []                # not consecutive in the plaintext
    assert leaks("がなとカ") == [(cs.RULE_CJK, "がなとカ")]  # kana
    assert leaks("어로쓴긴") == [(cs.RULE_CJK, "어로쓴긴")]  # Hangul
    assert leaks("水落、石出") == []              # punctuation ends a run


def test_a_word_of_six_letters_from_a_plaintext_fails() -> None:
    assert leaks("see the Clocktower") == [(cs.RULE_WORD, "clocktower")]
    assert leaks("TONIGHT") == [(cs.RULE_WORD, "tonight")]
    assert leaks("under") == []          # five letters alone pass
    assert leaks("clocktowers") == []    # a word is compared whole
    assert leaks("clock tower") == []
    assert leaks("ĐƯỜNG") == []           # five letters
    assert leaks("ngươi") == []           # not the plaintext's word


def test_three_consecutive_plaintext_words_fail() -> None:
    assert leaks("under the old") == [(cs.RULE_SEQUENCE, "under the old")]
    assert leaks("Under, the OLD!") == [(cs.RULE_SEQUENCE, "under the old")]
    assert leaks("and me under the old one") == [(cs.RULE_SEQUENCE, "me under the old")]
    assert leaks("bạn hỏi tôi") == [(cs.RULE_SEQUENCE, "bạn hỏi tôi")]
    assert leaks("the old") == []
    assert leaks("meet the old") == []    # not consecutive in the plaintext
    assert leaks("old the under") == []


def test_the_allowlist_exempts_exactly_its_strings() -> None:
    assert leaks("see the clocktower", frozenset({"clocktower"})) == []
    assert leaks("see the CLOCKTOWER", cs.normalized_allowlist(["Clocktower"])) == []
    assert leaks("水落石出", frozenset({"落石出"})) == [(cs.RULE_CJK, "水落石出")]


def test_one_synthetic_leak_and_one_innocent_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = _spec(tmp_path)
    args = ["--root", str(tmp_path / "empty"), "--spec", str(spec), "text"]
    assert cs.main([*args, "feat: M18 challenge 08"]) == 0
    assert "no leak" in capsys.readouterr().out
    assert cs.main([*args, "fix: the clocktower hint"]) == 1
    out = capsys.readouterr().out
    assert "long-word 'clocktower'" in out and "1 leak" in out


# ================================================================ plaintexts

def _spec(tmp_path: Path) -> Path:
    """A design-spec JSON in the pack spec's shape, with synthetic answers."""
    challenges = [{"n": n, "plaintext": text}
                  for n, text in zip(range(7, 13), (HAN, KANA, HANGUL, ENGLISH, VIETNAMESE,
                                                    "漢字"))]
    challenges.append({"n": 6, "plaintext": "outside the pack"})
    path = tmp_path / "spec.json"
    path.write_text(json.dumps({"challenges": challenges}, ensure_ascii=False), encoding="utf-8")
    return path


def test_plaintexts_come_from_challenges_07_to_12_then_the_spec(tmp_path: Path) -> None:
    for n, text in ((6, "six"), (7, "seven"), (12, "twelve"), (13, "thirteen")):
        folder = tmp_path / "puzzles" / f"challenge-{n:02d}"
        folder.mkdir(parents=True)
        (folder / "plaintext.txt").write_text(text, encoding="utf-8")
    assert cs.load_plaintexts(tmp_path, None) == [
        cs.Plaintext("challenge-07", "seven"), cs.Plaintext("challenge-12", "twelve")]
    from_spec = cs.load_plaintexts(tmp_path / "empty", _spec(tmp_path))
    assert [p.label for p in from_spec] == [f"spec #{n:02d}" for n in range(7, 13)]
    both = cs.load_plaintexts(tmp_path, _spec(tmp_path))
    assert len(both) == 8


def test_no_plaintext_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cs.main(["--root", str(tmp_path), "text", "anything"]) == 2
    assert "no plaintext" in capsys.readouterr().err


# ================================================================ git modes

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True).stdout


def _commit(repo: Path, message: str, files: dict[str, str] | None = None) -> str:
    for name, text in (files or {}).items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        _git(repo, "add", name)
    _git(repo, "commit", "--allow-empty", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD").strip()


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clone with an upstream, isolated from the user's git config."""
    if shutil.which("git") is None:
        pytest.skip("git not available")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name, value in (("NAME", "setter"), ("EMAIL", "setter@example.invalid")):
        monkeypatch.setenv(f"GIT_AUTHOR_{name}", value)
        monkeypatch.setenv(f"GIT_COMMITTER_{name}", value)
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True,
                   capture_output=True)
    _git(work, "symbolic-ref", "HEAD", "refs/heads/main")
    _commit(work, "chore: start")
    _git(work, "push", "-q", "-u", "origin", "main")
    return work


def test_commits_mode_reads_the_unpushed_range(
    clone: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--repo", str(clone), "--root", str(tmp_path / "empty"),
            "--spec", str(_spec(tmp_path))]
    _commit(clone, "feat: M18 challenge 08")
    assert cs.main([*args, "commits"]) == 0
    assert "1 commit message checked" in capsys.readouterr().out
    leaking = _commit(clone, "fix: typo\n\nThe body says under the old one.")
    _commit(clone, "test: more checks")
    assert cs.main([*args, "commits"]) == 1
    out = capsys.readouterr().out
    assert f"commit {leaking[:10]}: word-sequence 'under the old'" in out
    assert "3 commit messages checked" in out
    assert cs.main([*args, "commits", f"{leaking}..HEAD"]) == 0
    capsys.readouterr()
    _git(clone, "push", "-q")
    assert cs.main([*args, "commits"]) == 0  # nothing left to push
    assert "0 commit messages checked" in capsys.readouterr().out


def test_commits_mode_without_an_upstream_is_an_error(
    clone: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(clone, "checkout", "-q", "-b", "topic")
    args = ["--repo", str(clone), "--spec", str(_spec(tmp_path)), "--root", str(tmp_path)]
    assert cs.main([*args, "commits"]) == 2
    assert "git log" in capsys.readouterr().err


def test_hints_mode_reads_every_hints_file_at_every_commit(
    clone: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--repo", str(clone), "--root", str(tmp_path / "empty"),
            "--spec", str(_spec(tmp_path)), "hints"]
    innocent = json.dumps(["One keyboard.", "Two keys.", "Three words."], indent=2) + "\n"
    _commit(clone, "feat: hints", {"puzzles/challenge-07/hints.json": innocent})
    assert cs.main(args) == 0
    assert "1 hints file checked" in capsys.readouterr().out
    leaking = json.dumps(["One keyboard.", "It is 水落石出.", "Three words."],
                         ensure_ascii=False, indent=2) + "\n"
    bad = _commit(clone, "fix: hints", {"puzzles/challenge-08/hints.json": leaking})
    _commit(clone, "fix: hints again", {"puzzles/challenge-08/hints.json": innocent})
    assert cs.main(args) == 1  # history keeps the leak
    out = capsys.readouterr().out
    assert f"{bad[:10]}:puzzles/challenge-08/hints.json: cjk-run '水落石出'" in out
    # an uncommitted leak in the working tree is caught too
    (clone / "puzzles/challenge-07/hints.json").write_text('["see the clocktower"]\n',
                                                             encoding="utf-8")
    assert cs.main(args) == 1
    assert "working tree:puzzles/challenge-07/hints.json: long-word 'clocktower'" in \
        capsys.readouterr().out


def test_a_hints_file_is_read_string_by_string() -> None:
    assert cs.hint_strings('["a b", {"x": ["c"]}, 3]') == ["a b", "c"]
    assert cs.hint_strings("not json, under the old") == ["not json, under the old"]


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_the_pre_push_hook_runs_both_modes(clone: Path, tmp_path: Path) -> None:
    assert os.access(HOOK, os.X_OK)
    zero = "0" * 40
    env = {**os.environ, "KEYPATH_SPOILER_ARGS":
           f"--root {tmp_path / 'empty'} --spec {_spec(tmp_path)}"}

    def push(new: str, old: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", str(HOOK), "origin", "unused"], cwd=clone, env=env,
                              input=f"refs/heads/main {new} refs/heads/main {old}\n",
                              capture_output=True, text=True)

    pushed = _git(clone, "rev-parse", "HEAD").strip()
    innocent = _commit(clone, "feat: M18 challenge 08")
    assert push(innocent, pushed).returncode == 0
    leaking = _commit(clone, "fix: meet me under the old tree")
    result = push(leaking, pushed)
    assert result.returncode == 1 and "word-sequence 'meet me under the old'" in result.stdout
    assert push(innocent, zero).returncode == 0  # a new branch: only commits no remote has
    assert push(zero, pushed).returncode == 0    # a deletion pushes no commit


# ================================================================ this repository

def test_the_allowlist_names_its_checker() -> None:
    header = cs.ALLOWLIST.read_text(encoding="utf-8").splitlines()[0]
    assert header.startswith("# ") and "check_spoilers.py" in header


def test_the_shipped_hints_pass() -> None:
    """Every hints.json of 07–12 in the working tree and at every commit
    (docs/10 §10 M18: the spoiler check passes on all hints)."""
    plaintexts = cs.load_plaintexts(ROOT, None)
    if not plaintexts:
        pytest.skip("no challenge 07-12 is minted yet")
    allow = cs.normalized_allowlist(cs.read_allowlist(cs.ALLOWLIST))
    files = cs.hints_files(ROOT)
    assert {label.split(":", 1)[-1] for label, _text in files} >= {
        f"puzzles/{p.label}/hints.json" for p in plaintexts}
    for label, text in files:
        for hint in cs.hint_strings(text):
            assert cs.find_leaks(hint, plaintexts, allow) == [], label


def test_the_unpushed_commit_messages_pass(capsys: pytest.CaptureFixture[str]) -> None:
    """docs/10 §10 M18: the spoiler check passes on the unpushed range
    (`@{u}..HEAD`) of this repository, the pre-push hook's own check.
    Skipped where HEAD has no upstream (a detached or tag checkout)."""
    if shutil.which("git") is None:
        pytest.skip("git not available")
    upstream = subprocess.run(["git", "rev-parse", "--abbrev-ref", "@{u}"], cwd=ROOT,
                              capture_output=True, timeout=60)
    if upstream.returncode != 0:
        pytest.skip("HEAD has no upstream")
    if not cs.load_plaintexts(ROOT, None):
        pytest.skip("no challenge 07-12 is minted yet")
    assert cs.main(["--repo", str(ROOT), "commits"]) == 0
    assert ": no leak" in capsys.readouterr().out


def test_the_guide_documents_the_pre_push_use() -> None:
    guide = " ".join((ROOT / "docs" / "08-puzzle-setting-guide.md").read_text(
        encoding="utf-8").split())
    for text in ("scripts/check_spoilers.py commits", "scripts/check_spoilers.py hints",
                 "scripts/pre-push-spoilers.sh", "scripts/spoiler_allowlist.txt"):
        assert text in guide, text
    assert re.search(r"not installed (by default|automatically)", guide)
