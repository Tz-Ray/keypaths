import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from keypath import cli, walk
from keypath.cli import main
from keypath.errors import DecodeError, EncodeError
from keypath.keycodec import pack
from keypath.keyspec import dumps_key
from keypath.walk import decode, encode


def test_cli_encode_decode_roundtrip(tmp_path, capsys) -> None:
    key_file = tmp_path / "key.json"
    rc = main(["encode", "--source-lang", "zh", "--out", str(key_file), "你好"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "su3cl3" in out
    assert "leakage" in out
    key = json.loads(key_file.read_text(encoding="utf-8"))
    assert key["keypath"] == "1.1"  # docs/07 §2: encode emits key format 1.1

    rc = main(["decode", "--key", str(key_file), "su3cl3"])
    assert rc == 0
    assert capsys.readouterr().out.strip() == "你好"


def test_cli_decode_bad_ciphertext_fails(tmp_path, capsys) -> None:
    key_file = tmp_path / "key.json"
    main(["encode", "--source-lang", "zh", "--out", str(key_file), "你好"])
    capsys.readouterr()
    rc = main(["decode", "--key", str(key_file), "su3cl4x"])
    assert rc != 0


def test_cli_dash_initial_ciphertext(tmp_path, capsys) -> None:
    # 兒子 encodes to -6y3: the ㄦ key is '-', which argparse must not eat.
    key_file = tmp_path / "key.json"
    rc = main(["encode", "--source-lang", "zh", "--out", str(key_file), "兒子"])
    assert rc == 0
    assert capsys.readouterr().out.splitlines()[0] == "-6y3"
    rc = main(["decode", "--key", str(key_file), "-6y3"])
    assert rc == 0
    assert capsys.readouterr().out.strip() == "兒子"


def test_cli_encode_en_route_zh(tmp_path, capsys) -> None:
    key_file = tmp_path / "key.json"
    rc = main(["encode", "--source-lang", "en", "--route", "zh",
               "--out", str(key_file), "hello there"])
    assert rc == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "su3cl3s84xu3"
    rc = main(["decode", "--key", str(key_file), "su3cl3s84xu3"])
    assert rc == 0
    assert capsys.readouterr().out.strip() == "hello there"


def test_cli_surrogate_plaintext_is_typed_error(tmp_path, capsys) -> None:
    # invalid argv bytes arrive as lone surrogates via surrogateescape;
    # must exit with a typed error, not a raw UnicodeEncodeError traceback
    rc = main(["encode", "--source-lang", "zh", "--out", str(tmp_path / "k.json"), "\udcff你好"])
    assert rc == 1
    assert "error:" in capsys.readouterr().err


# ------------------------------------ docs/07 §7: --ciphertext-file

ROOT = Path(__file__).resolve().parent.parent


def _mint(tmp_path: Path, text: str = "兒子") -> tuple[Path, str]:
    """A zh key; 兒子 encodes to the dash-initial -6y3."""
    key_file = tmp_path / "key.json"
    result = encode(text, source_language="zh")
    key_file.write_text(dumps_key(result.key), encoding="utf-8")
    return key_file, result.ciphertext


def _cli(argv: list[str], stdin: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "keypath", *argv],
        input=stdin, capture_output=True, cwd=ROOT, timeout=120,
    )


@pytest.mark.parametrize("ending", ["", "\n", "\r\n"])
def test_decode_ciphertext_file_strips_one_trailing_newline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ending: str
) -> None:
    key_file, ciphertext = _mint(tmp_path)
    assert ciphertext == "-6y3"
    cfile = tmp_path / "c.txt"
    cfile.write_bytes((ciphertext + ending).encode("utf-8"))
    assert cli.main(["decode", "--key", str(key_file), "--ciphertext-file", str(cfile)]) == 0
    assert capsys.readouterr().out == "兒子\n"


@pytest.mark.parametrize("content", ["-6y3\n\n", "-6y3\r\n\r\n", "-6y3\r", " -6y3", "-6y3 \n"])
def test_ciphertext_file_strips_exactly_one_newline_and_nothing_else(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: str
) -> None:
    key_file, _ = _mint(tmp_path)
    cfile = tmp_path / "c.txt"
    cfile.write_bytes(content.encode("utf-8"))
    assert cli.read_ciphertext_file(str(cfile)) != "-6y3"
    assert cli.main(["decode", "--key", str(key_file), "--ciphertext-file", str(cfile)]) == 1
    assert "error:" in capsys.readouterr().err


def test_ciphertext_file_from_stdin(tmp_path: Path) -> None:
    key_file, ciphertext = _mint(tmp_path)
    proc = _cli(["decode", "--key", str(key_file), "--ciphertext-file", "-"],
                stdin=(ciphertext + "\r\n").encode("utf-8"))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.decode("utf-8").strip() == "兒子"
    proc = _cli(["analyze", "--key", str(key_file), "--ciphertext-file=-"],
                stdin=(ciphertext + "\n").encode("utf-8"))
    assert proc.returncode == 0, proc.stderr
    assert "candidate set sizes" in proc.stdout.decode("utf-8")


def test_ciphertext_file_with_shell_metacharacters_via_quoted_heredoc(tmp_path: Path) -> None:
    """The documented pattern (07 §7): a quoted heredoc feeds the file on
    stdin verbatim.  Here a zh ciphertext with ';' and '/' keys (ㄤ, ㄥ)."""
    key_file, ciphertext = _mint(tmp_path, "上升")
    assert ";" in ciphertext and "/" in ciphertext
    script = (
        f"{shlex.quote(sys.executable)} -m keypath decode --key {shlex.quote(str(key_file))} "
        "--ciphertext-file - <<'EOF'\n"
        f"{ciphertext}\nEOF\n"
    )
    proc = subprocess.run(["bash", "-c", script], capture_output=True, cwd=ROOT, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.decode("utf-8") == "上升\n"


def test_analyze_ciphertext_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file, ciphertext = _mint(tmp_path, "你好")
    cfile = tmp_path / "c.txt"
    cfile.write_text(ciphertext + "\n", encoding="utf-8")
    assert cli.main(["analyze", "--key", str(key_file), "--ciphertext-file", str(cfile)]) == 0
    via_file = capsys.readouterr().out
    assert cli.main(["analyze", "--key", str(key_file), ciphertext]) == 0
    assert capsys.readouterr().out == via_file
    assert "[32, 4]" in via_file


@pytest.mark.parametrize("command", ["decode", "analyze"])
def test_ciphertext_and_ciphertext_file_are_exclusive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    key_file, ciphertext = _mint(tmp_path)
    cfile = tmp_path / "c.txt"
    cfile.write_text(ciphertext, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        cli.main([command, "--key", str(key_file), "--ciphertext-file", str(cfile), ciphertext])
    assert exc.value.code == 2
    assert "not both" in capsys.readouterr().err
    proc = _cli([command, "--key", str(key_file), "--ciphertext-file", str(cfile), "su3"])
    assert proc.returncode == 2


def test_decode_needs_a_ciphertext_source(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file, _ = _mint(tmp_path)
    with pytest.raises(SystemExit) as exc:
        cli.main(["decode", "--key", str(key_file)])
    assert exc.value.code == 2
    assert "--ciphertext-file" in capsys.readouterr().err
    assert cli.main(["analyze", "--key", str(key_file)]) == 0  # key-only mode stays valid


def test_ciphertext_file_errors_are_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file, _ = _mint(tmp_path)
    assert cli.main(["decode", "--key", str(key_file), "--ciphertext-file",
                     str(tmp_path / "missing.txt")]) == 1
    assert "error:" in capsys.readouterr().err
    bad = tmp_path / "latin1.txt"
    bad.write_bytes("año".encode("latin-1"))
    assert cli.main(["decode", "--key", str(key_file), "--ciphertext-file", str(bad)]) == 1
    assert "not UTF-8" in capsys.readouterr().err


def test_dash_initial_ciphertext_with_options_after_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_file, ciphertext = _mint(tmp_path)
    assert cli.main(["decode", ciphertext, "--key", str(key_file)]) == 0
    assert capsys.readouterr().out == "兒子\n"
    assert cli.main(["analyze", "--key", str(key_file), ciphertext]) == 0
    assert "candidate set sizes" in capsys.readouterr().out
    # an explicit '--' is respected as given
    assert cli.main(["decode", "--key", str(key_file), "--", ciphertext]) == 0
    assert capsys.readouterr().out == "兒子\n"


def test_escape_leaves_ordinary_argv_untouched() -> None:
    argv = ["decode", "--key", "k.json", "su3cl3"]
    assert cli._escape_dash_positionals(argv) == argv
    assert cli._escape_dash_positionals(
        ["lookup", "-4", "--layout", "zh_daqian", "--gloss", "su3", "--top=3"]
    ) == ["lookup", "--layout", "zh_daqian", "--gloss", "--top=3", "--", "-4", "su3"]


def test_flag_tables_match_the_parser() -> None:
    """_VALUE_FLAGS / _SWITCH_FLAGS drive the dash escape; they must list
    exactly each subcommand's long options (else a new option would be
    swallowed as a positional after a dash-initial ciphertext)."""
    _parser, subparsers = cli._build_parser()
    assert set(subparsers) == set(cli._VALUE_FLAGS) == set(cli._SWITCH_FLAGS)
    for command, sub in subparsers.items():
        values: set[str] = set()
        switches: set[str] = set()
        for action in sub._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            for flag in action.option_strings:
                (switches if action.nargs == 0 else values).add(flag)
        assert values == cli._VALUE_FLAGS[command], command
        assert switches == cli._SWITCH_FLAGS[command], command
    # `keypath key pack|unpack` (docs/10 §8.5): the same, one level down
    [action] = [a for a in subparsers["key"]._actions if isinstance(a, argparse._SubParsersAction)]
    assert set(action.choices) == set(cli._KEY_VALUE_FLAGS) == set(cli._KEY_SWITCH_FLAGS)
    for command, sub in action.choices.items():
        values, switches = set(), set()
        for nested in sub._actions:
            if isinstance(nested, argparse._HelpAction):
                continue
            for flag in nested.option_strings:
                (switches if nested.nargs == 0 else values).add(flag)
        assert values == cli._KEY_VALUE_FLAGS[command], command
        assert switches == cli._KEY_SWITCH_FLAGS[command], command


def test_key_subcommands_take_dash_initial_positionals() -> None:
    assert cli._escape_dash_positionals(["key", "unpack", "-x", "--out", "k.json"]) == [
        "key", "unpack", "--out", "k.json", "--", "-x"]
    assert cli._escape_dash_positionals(["key", "pack", "--no-hints", "-f"]) == [
        "key", "pack", "--no-hints", "--", "-f"]
    for argv in (["key", "unpack", "kp1.x", "--out", "k.json"], ["key"], ["key", "-h"],
                 ["key", "other", "-x"]):
        assert cli._escape_dash_positionals(argv) == argv


# ------------------------------------ malformed input: 'error:', never a traceback

@pytest.mark.parametrize("command", ["decode", "analyze"])
def test_ciphertext_file_dash_without_stdin_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch, command: str,
) -> None:
    key_file, _ = _mint(tmp_path)
    monkeypatch.setattr(sys, "stdin", None)  # what Python sets when fd 0 is closed
    assert cli.main([command, "--key", str(key_file), "--ciphertext-file", "-"]) == 1
    assert "error: stdin is not available" in capsys.readouterr().err


@pytest.mark.skipif(not Path("/bin/sh").exists(), reason="needs /bin/sh to close stdin")
def test_ciphertext_file_dash_with_stdin_closed_subprocess(tmp_path: Path) -> None:
    key_file, _ = _mint(tmp_path)
    cmd = " ".join(shlex.quote(a) for a in [
        sys.executable, "-m", "keypath", "decode", "--key", str(key_file),
        "--ciphertext-file", "-",
    ]) + " <&-"
    proc = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True, cwd=ROOT, timeout=120)
    assert proc.returncode == 1, proc.stderr
    assert b"error: stdin is not available" in proc.stderr
    assert b"Traceback" not in proc.stderr


@pytest.mark.parametrize(("option", "value", "why"), [
    ("--segments", "[1]", "segments must be a list of segment objects"),
    ("--segments", "{}", "segments must be a list of segment objects"),
    ("--segments", '[{"length": "x"}]', "segment length"),
    ("--segments", '[{"length": [2]}]', "segment length"),
    ("--zh-words", "5", "zh_words must be a list of strings"),
    ("--zh-words", '"你好"', "zh_words must be a list of strings"),
    ("--zh-words", '["你", 1]', "zh_words must be a list of strings"),
])
def test_encode_malformed_json_options_are_clean_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], option: str, value: str, why: str
) -> None:
    rc = main(["encode", "你好", "--out", str(tmp_path / "k.json"), option, value])
    err = capsys.readouterr().err
    assert rc == 1, err
    assert err.startswith("error:") and why in err
    assert not (tmp_path / "k.json").exists()


@pytest.mark.parametrize("command", ["decode", "analyze"])
def test_non_utf8_key_file_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    key_file = tmp_path / "k.json"
    key_file.write_bytes(b"\xff\xfe{}")
    assert main([command, "su3cl3", "--key", str(key_file)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "not UTF-8" in err


def test_a_malformed_patch_span_is_reported_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A tier-2 patch span must be [start, end, text]: [6, 7, 5] used to
    crash analyze with a TypeError.  decode: 'error:' exit 1; analyze
    reports the decode error like any other undecodable key."""
    corpus = json.loads((ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json")
                        .read_text(encoding="utf-8"))
    case = next(c for c in corpus["cases"] if c["id"] == "multi-en-source")
    key = json.loads(json.dumps(case["key"]))
    spans = [w["translation"]["patch"] for s in key["segments"] for w in s["words"]
             if w.get("translation", {}).get("tier") == 2]
    assert spans and spans[0][0] == [6, 7, "my "]
    spans[0][0] = [6, 7, 5]
    key_file = tmp_path / "k.json"
    key_file.write_text(json.dumps(key, ensure_ascii=False), encoding="utf-8")
    assert main(["decode", case["ciphertext"], "--key", str(key_file)]) == 1
    assert capsys.readouterr().err.startswith("error: malformed patch span [6, 7, 5]")
    assert main(["analyze", case["ciphertext"], "--key", str(key_file)]) == 0
    out = capsys.readouterr().out
    assert "decode error: malformed patch span [6, 7, 5]" in out


def test_main_backstop_turns_value_and_type_errors_into_error_lines(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever malformed input slips past validation reaches the user as an
    'error:' line with exit 1, not a traceback."""
    import keypath.lookup as toolkit

    for exc in (ValueError("bad table row"), TypeError("bad value type")):
        def boom(*_a: object, _exc: Exception = exc, **_k: object) -> None:
            raise _exc
        monkeypatch.setattr(toolkit, "lookup", boom)
        assert main(["lookup", "--layout", "zh_daqian", "su3"]) == 1
        assert capsys.readouterr().err == f"error: {exc}\n"


# ------------------------------------ M12 final review: pathological input

_DEEP = "[" * 100000 + "]" * 100000  # past json's recursion limit on every CPython


@pytest.mark.parametrize("command", ["decode", "analyze"])
def test_a_deeply_nested_key_file_is_a_clean_error(tmp_path: Path, command: str) -> None:
    key_file = tmp_path / "deep.json"
    key_file.write_text(_DEEP, encoding="utf-8")
    proc = _cli([command, "--key", str(key_file), "su3"])
    assert proc.returncode == 1, proc.stderr
    assert proc.stderr.startswith(b"error: key is not valid JSON")
    assert b"Traceback" not in proc.stderr


@pytest.mark.parametrize("option", ["--segments", "--zh-words"])
@pytest.mark.parametrize("value", ["[" * 100000, '{"a":' + "1" * 5000 + "}"],
                         ids=["deep", "long-int"])
def test_pathological_json_options_are_clean_errors(
    tmp_path: Path, option: str, value: str
) -> None:
    out = tmp_path / "k.json"
    proc = _cli(["encode", "--out", str(out), option, value, "你好"])
    assert proc.returncode == 2, proc.stderr
    assert proc.stderr.startswith(f"error: {option} is not valid JSON".encode())
    assert b"Traceback" not in proc.stderr
    assert not out.exists()


def test_a_failed_encode_leaves_an_existing_out_file_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A hint holding a lone surrogate (invalid argv bytes) used to fail
    only while --out was being written, after it had been emptied."""
    out = tmp_path / "keep.json"
    assert main(["encode", "--out", str(out), "你好"]) == 0
    before = out.read_bytes()
    capsys.readouterr()
    assert main(["encode", "--out", str(out), "--hint", "\udcff", "你好"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: hint is not valid Unicode"), err
    assert out.read_bytes() == before


def test_out_is_written_only_once_the_key_serializes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever fails late, the key is serialized to bytes before --out is
    opened, so an existing file is never truncated by a failed encode."""
    out = tmp_path / "keep.json"
    out.write_bytes(b"previous key\n")

    def boom(_key: object) -> str:
        return "\udcff"

    monkeypatch.setattr(cli, "dumps_key", boom)
    assert main(["encode", "--out", str(out), "你好"]) == 1
    assert capsys.readouterr().err.startswith("error:")
    assert out.read_bytes() == b"previous key\n"


# ------------------------------------ encode warnings (UX-1, INT-7)

def test_encode_warns_when_nothing_is_typed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`encode hello` on the default zh source types nothing: an empty
    ciphertext and leakage 1.000 used to pass in silence (exit 0 still)."""
    out = tmp_path / "k.json"
    assert main(["encode", "--out", str(out), "hello"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "\nleakage: 1.000\n"
    assert captured.err == (
        "warning: the ciphertext is empty: nothing was typed, the whole text is in the "
        "key as literal text (leakage 1.000); is the source language right? "
        "(--source-lang defaults to zh)\n")
    assert out.is_file()
    assert main(["encode", "--source-lang", "zh", "--out", str(out), "hello"]) == 0
    assert "is --source-lang zh right?" in capsys.readouterr().err


def test_encode_warns_about_a_mostly_literal_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["encode", "--out", str(tmp_path / "k.json"), "你好abcdefghij"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "su3cl3\nleakage: 0.833\n"
    assert captured.err.startswith("warning: leakage 0.833: most of the text")
    assert cli.LEAKAGE_WARNING == 0.75  # above every documented encode (docs/08: 0.688)


def test_encode_names_chinese_characters_the_tables_lack(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """INT-7: a Simplified text leaks its Simplified-only characters; the
    warning says why (the zh tables are Traditional)."""
    assert main(["encode", "--out", str(tmp_path / "k.json"), "我们说中文"]) == 0
    err = capsys.readouterr().err
    assert err.startswith("warning: 2 Chinese characters not in the zh tables leaked as "
                          "literal text (们 说): the zh tables are Traditional Chinese")
    assert main(["encode", "--out", str(tmp_path / "k.json"), "我們說中文"]) == 0
    assert capsys.readouterr().err == ""


def test_a_typed_text_encodes_without_warnings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["encode", "--out", str(tmp_path / "k.json"), "子曰：學而時習之"]) == 0
    captured = capsys.readouterr()
    assert captured.err == "" and captured.out.endswith("leakage: 0.125\n")


# ------------------------------------ --out - is stdout (UX-2)

def test_encode_out_dash_writes_the_key_to_stdout(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "keypath", "encode", "--out", "-", "--compact", "你好"],
        capture_output=True, cwd=tmp_path, timeout=120,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    assert proc.returncode == 0, proc.stderr
    assert not (tmp_path / "-").exists()
    key = json.loads(proc.stdout.decode("utf-8"))
    assert proc.stdout.decode("utf-8") == dumps_key(key)
    lines = proc.stderr.decode("utf-8").splitlines()
    assert lines[:2] == ["su3cl3", "leakage: 0.000"] and lines[2].startswith("kp1.")
    assert len(lines) == 3


def test_key_unpack_out_dash_writes_the_key_to_stdout(tmp_path: Path) -> None:
    key_file, _ = _mint(tmp_path, "你好")
    kp1 = _cli(["key", "pack", str(key_file)]).stdout.decode("utf-8").strip()
    proc = subprocess.run(
        [sys.executable, "-m", "keypath", "key", "unpack", kp1, "--out", "-"],
        capture_output=True, cwd=tmp_path, timeout=120,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == b"" and not (tmp_path / "-").exists()
    assert proc.stdout == key_file.read_bytes()


# ------------------------------------ --version, bare keypath, missing files (UX-6, IMP-7)

def test_version_prints_the_package_version() -> None:
    import keypath

    proc = _cli(["--version"])
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.decode("utf-8") == f"keypath {keypath.__version__}\n"


def test_bare_keypath_prints_the_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("usage: keypath") and "encode plaintext" in captured.err


def test_a_missing_input_file_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    key_file, _ = _mint(tmp_path)
    monkeypatch.chdir(tmp_path)
    for argv, missing in (
        (["decode", "--key", "nope.json", "su3"], "nope.json"),
        (["analyze", "--key", "nope.json"], "nope.json"),
        (["trace", "--key", "nope.json", "su3"], "nope.json"),
        (["decode", "--key", str(key_file), "--ciphertext-file", "nope.txt"], "nope.txt"),
        (["key", "pack", "nope.json"], "nope.json"),
        (["type", "--layout", "zh_daqian", "--text-file", "nope.txt"], "nope.txt"),
    ):
        assert main(argv) == 1, argv
        assert capsys.readouterr().err == f"error: no such file: {missing}\n", argv


# ------------------------------------ '-h', '--help' and '--' as ciphertexts (IMP-1)

def _mint_kana(tmp_path: Path, text: str) -> tuple[Path, str]:
    """A ja_kana key: ほ types '-', く 'h', い 'e', り 'l', せ 'p'."""
    key_file = tmp_path / f"{text}.json"
    result = encode(text, source_language="ja", layout="ja_kana")
    key_file.write_text(dumps_key(result.key), encoding="utf-8")
    return key_file, result.ciphertext


@pytest.mark.parametrize(("text", "ciphertext"), [
    ("ほく", "-h"), ("ほほくいりせ", "--help"), ("ほほ", "--"),
])
def test_help_and_double_dash_ciphertexts_decode(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str, ciphertext: str
) -> None:
    key_file, minted = _mint_kana(tmp_path, text)
    assert minted == ciphertext
    kp1 = pack(json.loads(key_file.read_text(encoding="utf-8")))
    argvs = [["decode", "--key", str(key_file), ciphertext],
             ["decode", "--key-string", kp1, ciphertext]]
    if ciphertext != "--":  # only a trailing '--' is the ciphertext
        argvs.append(["decode", ciphertext, "--key", str(key_file)])
    for argv in argvs:
        assert main(argv) == 0, argv
        assert capsys.readouterr().out == f"{text}\n", argv
    assert main(["trace", "--json", "--key", str(key_file), ciphertext]) == 0
    assert json.loads(capsys.readouterr().out)["text"] == text
    assert main(["analyze", "--key", str(key_file), ciphertext]) == 0
    assert f"(0/{len(text)} chars)" in capsys.readouterr().out
    assert main(["lookup", "--layout", "ja_kana", ciphertext]) == 0
    assert capsys.readouterr().out.startswith(f"{ciphertext} · (ja, ja_kana)")
    # an explicit '--' before it still works, as given
    assert main(["decode", "--key", str(key_file), "--", ciphertext]) == 0
    assert capsys.readouterr().out == f"{text}\n"


def test_help_is_still_help_until_a_required_option_is_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_file, _ = _mint_kana(tmp_path, "ほく")
    cfile = tmp_path / "c.txt"
    cfile.write_text("-h", encoding="utf-8")
    for argv in (["decode", "-h"], ["decode", "--help"], ["lookup", "-h"],
                 ["type", "--help"], ["encode", "-h"], ["key", "unpack", "-h"],
                 # the positional comes from a file, or is already given
                 ["decode", "--key", str(key_file), "--ciphertext-file", str(cfile), "-h"],
                 ["decode", "--key", str(key_file), "-6y3", "-h"]):
        with pytest.raises(SystemExit) as exc:
            main(argv)
        assert exc.value.code == 0, argv
        assert capsys.readouterr().out.startswith("usage: keypath"), argv


def test_escape_takes_help_tokens_as_the_positional_after_a_required_option() -> None:
    escape = cli._escape_dash_positionals
    assert escape(["decode", "--key", "k.json", "-h"]) == ["decode", "--key", "k.json", "--", "-h"]
    assert escape(["decode", "--help", "--key=k.json"]) == ["decode", "--key=k.json", "--", "--help"]
    assert escape(["decode", "--key", "k.json", "--"]) == ["decode", "--key", "k.json", "--", "--"]
    assert escape(["trace", "--json", "--key-string", "kp1.x", "-h"]) == [
        "trace", "--json", "--key-string", "kp1.x", "--", "-h"]
    assert escape(["lookup", "--layout", "ja_kana", "-h", "su3", "--"]) == [
        "lookup", "--layout", "ja_kana", "--", "-h", "su3", "--"]
    assert escape(["type", "--layout", "ja_kana", "-h"]) == [
        "type", "--layout", "ja_kana", "--", "-h"]
    assert escape(["key", "unpack", "--out", "k.json", "--help"]) == [
        "key", "unpack", "--out", "k.json", "--", "--help"]
    for argv in (["decode", "-h"], ["decode", "--key", "k.json", "--", "-h"],
                 ["decode", "--key", "k.json", "--ciphertext-file", "c", "--"],
                 ["layouts", "--"], ["key", "pack", "-h"]):
        assert escape(argv) == argv, argv  # help, or a '--' as given
    # help stays an option (argparse prints it) when it is not the positional
    assert escape(["decode", "--key", "k.json", "-6y3", "-h"]) == [
        "decode", "--key", "k.json", "-h", "--", "-6y3"]


def test_type_takes_a_help_token_as_its_text(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["type", "--layout", "ja_kana", "-h"]) == 0
    assert capsys.readouterr().out == '(ja, ja_kana)\n(literal: "-h")\n'


# ------------------------------------ --segments refuses what it would drop (IMP-2)

@pytest.mark.parametrize(("extra", "message"), [
    (["--layout", "zh_pinyin"],
     'error: --layout is for single-segment encodes; put "layout" in each --segments '
     "entry instead\n"),
    (["--route", "zh"], 'error: --route is for single-segment encodes; put "route"'),
    (["--hint", "h"], 'error: --hint is for single-segment encodes; put "hint"'),
    (["--selector-mode", "keyed"], "error: --selector-mode is for single-segment"),
    (["--translation-mode", "lexicon"], "error: --translation-mode is for single-segment"),
    (["--zh-words", '["你好"]'], "error: --zh-words is for single-segment"),
    (["--zh-segmentation", "lattice"], "error: --zh-segmentation is for single-segment"),
    (["--route", "zh", "--hint", "h"],
     'error: --route, --hint are for single-segment encodes; put "route", "hint" in each'),
])
def test_segments_refuse_single_segment_options(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str], message: str
) -> None:
    out = tmp_path / "k.json"
    rc = main(["encode", "--out", str(out), "--segments", '[{"length":2,"route":"zh"}]',
               *extra, "你好"])
    assert rc == 2
    assert capsys.readouterr().err.startswith(message)
    assert not out.exists()


@pytest.mark.parametrize(("spec", "why"), [
    ({"length": 1.9, "route": "zh"}, "segment length must be an integer, got 1.9"),
    ({"length": 2.0, "route": "zh"}, "segment length must be an integer, got 2.0"),
    ({"length": "2", "route": "zh"}, "segment length must be an integer, got '2'"),
    ({"length": True, "route": "zh"}, "segment length must be an integer, got True"),
    ({"route": "zh"}, "segment length must be an integer, got None"),
    ({"length": 2, "route": "zh", "layuot": "zh_pinyin"},
     "segment 0: unknown segment field 'layuot'"),
])
def test_segment_specs_are_checked_strictly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], spec: dict[str, Any], why: str
) -> None:
    with pytest.raises(EncodeError, match=re.escape(why)):
        encode("你好", source_language="zh", segments=[spec])
    out = tmp_path / "k.json"
    assert main(["encode", "--out", str(out), "--segments", json.dumps([spec]), "你好"]) == 1
    assert capsys.readouterr().err.startswith(f"error: {why}")
    assert not out.exists()


def test_every_documented_segment_field_is_accepted() -> None:
    spec = {"length": 4, "route": "zh", "layout": "zh_daqian", "selector_mode": "keyed",
            "translation_mode": "lexicon", "zh_segmentation": "lattice",
            "zh_words": ["我們", "你好"], "hint": "h"}
    assert set(spec) == set(walk.SEGMENT_SPEC_KEYS)
    result = encode("我們你好", source_language="zh", segments=[spec])
    assert decode(result.ciphertext, result.key) == "我們你好"


# ------------------------------------ tier-2 patch text must be valid Unicode (IMP-4)

def test_an_ill_formed_patch_text_is_a_decode_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A key whose patch text is a lone surrogate ("\\ud800" in its JSON)
    used to decode to an ill-formed str (API) or a raw codec error (CLI);
    it is refused like an ill-formed tier-3 literal."""
    corpus = json.loads((ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json")
                        .read_text(encoding="utf-8"))
    case = next(c for c in corpus["cases"] if c["id"] == "multi-en-source")
    key = json.loads(json.dumps(case["key"]))
    spans = [w["translation"]["patch"] for s in key["segments"] for w in s["words"]
             if w.get("translation", {}).get("tier") == 2]
    spans[0][0][2] = "\ud800"
    with pytest.raises(DecodeError, match="tier-2 patch text in key is not valid Unicode"):
        decode(case["ciphertext"], key)
    key_file = tmp_path / "k.json"
    key_file.write_text(json.dumps(key), encoding="ascii")  # the "\ud800" escape
    for command in ("decode", "trace"):
        assert main([command, case["ciphertext"], "--key", str(key_file)]) == 1
        assert capsys.readouterr().err.startswith(
            "error: tier-2 patch text in key is not valid Unicode")
