"""keypath encode | decode | analyze | layouts | lookup | type | trace | key."""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

from keypath import registry
from keypath.errors import KeypathError, KeyValidationError
from keypath.keycodec import ASCII_WHITESPACE, pack, strip_hints, unpack
from keypath.keyspec import dumps_key, loads_key
from keypath.walk import EncodeResult, decode, encode


# Per-subcommand options, used to let positionals start with '-': ciphertext
# legitimately does (the ㄦ key is '-'), which argparse would otherwise
# reject as an unknown option.  _VALUE_FLAGS take a value, _SWITCH_FLAGS do
# not; tests/test_cli.py keeps both in sync with the parser.
_VALUE_FLAGS: dict[str, set[str]] = {
    "encode": {
        "--source-lang", "--out", "--route", "--layout", "--translation-mode",
        "--selector-mode", "--segments", "--zh-segmentation", "--zh-words",
        "--hint",
    },
    "decode": {"--key", "--key-string", "--ciphertext-file"},
    "analyze": {"--key", "--ciphertext-file"},
    "layouts": set(),
    "lookup": {"--layout", "--language", "--top", "--selector-mode"},
    "type": {"--layout", "--language", "--zh-segmentation", "--text-file"},
    "trace": {"--key", "--key-string", "--ciphertext-file"},
    "key": set(),  # only its subcommands take options (_KEY_*_FLAGS)
}
_SWITCH_FLAGS: dict[str, set[str]] = {
    "encode": {"--compact"},
    "decode": set(),
    "analyze": set(),
    "layouts": set(),
    "lookup": {"--gloss"},
    "type": set(),
    "trace": {"--json"},
    "key": set(),
}
# `keypath key pack|unpack` (docs/10 §8.5): the same tables, one level down.
_KEY_VALUE_FLAGS: dict[str, set[str]] = {"pack": set(), "unpack": {"--out"}}
_KEY_SWITCH_FLAGS: dict[str, set[str]] = {"pack": {"--no-hints"}, "unpack": set()}
_HELP_FLAGS = {"-h", "--help"}


@dataclass(frozen=True)
class _Slot:
    """A subcommand's positional, for the tokens argparse would not take as
    one: a lone '-h' / '--help' or a trailing bare '--' is the positional
    (ja_kana types ほ as '-' and く as 'h', so `--`, `-h` and `--help` are
    ciphertexts) once one of `required` has been given — before that it is
    help, as usual — unless one of `sources` supplies the positional
    instead or it already has one (`many`: it takes several)."""

    required: frozenset[str]
    sources: frozenset[str] = frozenset()
    many: bool = False


_KEY_SOURCES = frozenset({"--key", "--key-string"})
_SLOTS: dict[str, _Slot] = {
    "encode": _Slot(frozenset({"--out"})),
    "decode": _Slot(_KEY_SOURCES, frozenset({"--ciphertext-file"})),
    "analyze": _Slot(frozenset({"--key"}), frozenset({"--ciphertext-file"})),
    "trace": _Slot(_KEY_SOURCES, frozenset({"--ciphertext-file"})),
    "lookup": _Slot(frozenset({"--layout"}), many=True),
    "type": _Slot(frozenset({"--layout"}), frozenset({"--text-file"})),
}
# `key unpack STRING --out PATH`; pack's FILE is never '-h'
_KEY_SLOTS: dict[str, _Slot] = {"unpack": _Slot(frozenset({"--out"}))}


def _escape_dash_positionals(argv: list[str]) -> list[str]:
    """When a positional starts with '-', move every recognized option (with
    its value) in front of a '--' and the positionals, in order, after it,
    so `keypath decode --key k.json -6y3` and `keypath lookup --layout
    zh_daqian -4 --gloss` parse without manual escaping.  An explicit '--'
    disables this — except a single '--' that ends argv, which is the
    positional (see _Slot) — and argv without a dash-initial positional is
    untouched.  A lone '-h' / '--help' after a required option is the
    positional too (_Slot).  `keypath key pack|unpack` is escaped one level
    down, after its subcommand."""
    if not argv:
        return argv
    if argv[0] == "key":
        if len(argv) < 2 or argv[1] not in _KEY_VALUE_FLAGS:
            return argv
        return [argv[0], *_escape_command(
            argv[1:], _KEY_VALUE_FLAGS[argv[1]], _KEY_SWITCH_FLAGS[argv[1]],
            _KEY_SLOTS.get(argv[1]))]
    if argv[0] not in _VALUE_FLAGS:
        return argv
    return _escape_command(argv, _VALUE_FLAGS[argv[0]], _SWITCH_FLAGS[argv[0]],
                           _SLOTS.get(argv[0]))


def _escape_command(
    argv: list[str], values: set[str], switches: set[str], slot: _Slot | None = None
) -> list[str]:
    """_escape_dash_positionals for one command: argv[0] is the command,
    `values` its options that take a value, `switches` those that do not,
    `slot` its positional (None: '-h', '--help' and '--' are never one)."""
    trailing_dashes = argv.count("--") == 1 and argv[-1] == "--"
    if "--" in argv and not (trailing_dashes and slot is not None):
        return argv
    options: list[str] = []
    # (token, is '-h' / '--help' / the trailing '--'), in argv order
    candidates: list[tuple[str, bool]] = []
    given: set[str] = set()
    i = 1
    while i < len(argv):
        token = argv[i]
        i += 1
        if token in _HELP_FLAGS or (token == "--" and i == len(argv)):
            candidates.append((token, True))
        elif token in switches:
            options.append(token)
        elif token.split("=", 1)[0] in values:
            options.append(token)
            given.add(token.split("=", 1)[0])
            if "=" not in token and i < len(argv):
                options.append(argv[i])
                i += 1
        else:
            candidates.append((token, False))
    positionals = [token for token, special in candidates if not special]
    helps = [token for token, special in candidates if special]
    if helps:
        if (slot is not None and given & slot.required and not given & slot.sources
                and (slot.many or len(candidates) == 1)):
            positionals = [token for token, _special in candidates]
        elif "--" in helps:
            return argv  # a '--' that is not the positional: as given
        else:
            options.extend(helps)
    if not any(token.startswith("-") for token in positionals):
        return argv
    return [argv[0], *options, "--", *positionals]


def read_ciphertext_file(path: str) -> str:
    """docs/07 §7: `--ciphertext-file PATH` ('-' = stdin), UTF-8, with
    exactly one trailing '\n' or '\r\n' stripped (nothing else)."""
    return _read_argument_file(path, "--ciphertext-file", "ciphertext file")


def read_text_file(path: str) -> str:
    """`keypath type --text-file PATH` (docs/10 §8.3): read exactly as
    `--ciphertext-file` is ('-' = stdin, UTF-8, one trailing newline
    stripped), so a text saved by an editor types without a stray newline."""
    return _read_argument_file(path, "--text-file", "text file")


def _read_argument_file(path: str, option: str, label: str) -> str:
    if path == "-":
        if sys.stdin is None:  # fd 0 closed (`<&-`): Python sets sys.stdin to None
            raise KeypathError(f"stdin is not available for {option} -")
        stream = getattr(sys.stdin, "buffer", None)
        data = stream.read() if stream is not None else sys.stdin.read().encode("utf-8")
    else:
        data = _read_input(path)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        where = "stdin" if path == "-" else path
        raise KeypathError(
            f"{label} {where} is not UTF-8 ({exc.reason} at byte {exc.start})"
        ) from None
    if text.endswith("\r\n"):
        return text[:-2]
    if text.endswith("\n"):
        return text[:-1]
    return text


def read_key_file(path: str) -> dict[str, Any]:
    """Load and validate a key file: strict UTF-8 (else KeyValidationError),
    then the key schema (keyspec.loads_key)."""
    data = _read_input(path)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise KeyValidationError(
            f"key file {path} is not UTF-8 ({exc.reason} at byte {exc.start})"
        ) from None
    return loads_key(text)


def _read_input(path: str) -> bytes:
    """The bytes of an input file named on the command line; a missing one
    is `error: no such file: PATH`, not the OS's `[Errno 2] ...`."""
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        raise KeypathError(f"no such file: {path}") from None


def _write_output(path: str, data: bytes) -> None:
    """Write `data` to `--out PATH`; '-' is stdout (the bytes exactly, as a
    file would get them), never a file named '-'."""
    if path != "-":
        Path(path).write_bytes(data)
        return
    sys.stdout.flush()
    stream = getattr(sys.stdout, "buffer", None)
    if stream is not None:
        stream.write(data)
        stream.flush()
    else:
        sys.stdout.write(data.decode("utf-8"))
        sys.stdout.flush()


def _version() -> str:
    """The installed distribution's version when it is the package running
    (a wheel install: its RECORD and its keypath/), else the package's own
    `__version__` — a checkout, whose keypath.egg-info, or an editable
    install, whose metadata, is as old as the last build or `pip install -e`."""
    from importlib.metadata import PackageNotFoundError, distribution

    import keypath

    try:
        dist = distribution("keypath")
    except PackageNotFoundError:
        return keypath.__version__
    installed = Path(str(dist.locate_file("keypath/__init__.py")))
    if (dist.read_text("RECORD") is not None and installed.is_file()
            and installed.resolve() == Path(keypath.__file__).resolve()):
        return dist.version
    return keypath.__version__


class _VersionAction(argparse.Action):
    """`keypath --version`, read only when asked for (a metadata lookup)."""

    def __init__(self, option_strings: list[str], dest: str, help: str | None = None):
        super().__init__(option_strings, dest, nargs=0, default=argparse.SUPPRESS, help=help)

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace,
                 values: Any, option_string: str | None = None) -> None:
        print(f"keypath {_version()}")
        parser.exit()


def _heredoc_epilog(command: str) -> str:
    """docs/07 §7: the documented way to pass a ciphertext that contains
    shell metacharacters (' " $ \\ ; [ ] or a backtick)."""
    return (
        "Ciphertext often holds shell metacharacters (ЙЦУКЕН types ё as `, ж as ;,\n"
        "х and ъ as [ ], э as '; Dàqiān types ㄤ as ;).  Pass it in a quoted heredoc\n"
        "so the shell leaves it alone (the example starts at column 0, as the\n"
        "closing EOF must), e.g. ёжик on ru_jcuken:\n\n"
        f"keypath {command} --key key.json --ciphertext-file - <<'EOF'\n"
        "`;br\n"
        "EOF\n"
    )


def _add_ciphertext_args(sub: argparse.ArgumentParser, help_text: str) -> None:
    sub.add_argument("ciphertext", nargs="?", default=None, help=help_text)
    sub.add_argument(
        "--ciphertext-file",
        default=None,
        metavar="PATH",
        help="read the ciphertext from PATH instead ('-' = stdin; UTF-8; one "
        "trailing newline stripped) — for ciphertext with shell metacharacters",
    )


def _build_parser() -> tuple[argparse.ArgumentParser, dict[str, argparse.ArgumentParser]]:
    """The parser and its subcommand parsers (for per-command usage errors)."""
    parser = argparse.ArgumentParser(
        prog="keypath", description="KeyPath IME-keystroke puzzle cipher"
    )
    parser.add_argument("--version", action=_VersionAction, help="print the version and exit")
    sub = parser.add_subparsers(dest="command", required=True)

    enc = sub.add_parser("encode", help="encode plaintext; write the key JSON")
    enc.add_argument("text", help="plaintext to encode")
    enc.add_argument(
        "--source-lang",
        default=None,
        help=f"source language ({', '.join(registry.LANGUAGES)}; default zh)",
    )
    enc.add_argument(
        "--route",
        default=None,
        help="ciphertext-side language (default: source language)",
    )
    enc.add_argument(
        "--layout",
        default=None,
        help="IME layout of the ciphertext-side language for a single-segment "
        "encode (default: that language's default layout); multi-segment "
        "encodes put \"layout\" in --segments",
    )
    # Single-segment options default to None (their defaults are applied in
    # main) so a conflict with --segments can be told from an omission.
    enc.add_argument(
        "--translation-mode",
        default=None,
        choices=["lexicon", "free"],
        help="translated routes: per-word tier-1 indices (lexicon) or a "
        "segment-level tier-2 patch against mockmt-1 (free)",
    )
    enc.add_argument(
        "--selector-mode",
        default=None,
        choices=["keyed", "inline"],
        help="ja candidate selection: index in the key (keyed) or a public "
        "digit in the ciphertext (inline)",
    )
    enc.add_argument(
        "--segments",
        default=None,
        help="multi-segment spec as JSON, e.g. "
        '\'[{"length":5,"route":"ja","selector_mode":"inline"},'
        '{"length":7,"route":"zh","layout":"zh_daqian"}]\' — lengths cover the '
        "normalized text",
    )
    enc.add_argument(
        "--out", required=True,
        help="path to write the key JSON; '-' writes it to stdout, and the ciphertext, "
        "leakage and --compact lines then go to stderr, so stdout is just the key",
    )

    enc.add_argument(
        "--zh-segmentation",
        default=None,
        choices=["greedy", "lattice"],
        help="zh word split: longest match (greedy) or best path over the "
        "tsi.csv lattice",
    )
    enc.add_argument(
        "--zh-words",
        default=None,
        help='explicit zh segmentation as JSON, e.g. \'["無","所","不能"]\' '
        "(must concatenate to the normalized text)",
    )
    enc.add_argument("--hint", default=None, help="puzzle hint stored on the segment")
    enc.add_argument(
        "--compact",
        action="store_true",
        help="also print the key as a compact kp1 string (docs/10 §2.2), as a "
        "final line after the leakage line",
    )

    dec = sub.add_parser(
        "decode",
        help="decode ciphertext with a key",
        epilog=_heredoc_epilog("decode"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_ciphertext_args(dec, "ciphertext to decode (or --ciphertext-file)")
    _add_key_args(dec)

    ana = sub.add_parser(
        "analyze",
        help="candidate-set sizes + ambiguity/leakage stats",
        epilog=_heredoc_epilog("analyze"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_ciphertext_args(
        ana, "optional ciphertext (enables candidate/keyspace stats)"
    )
    ana.add_argument("--key", required=True, help="path to the key JSON")

    lay = sub.add_parser(
        "layouts",
        help="print the pinned keyboard map of every registered layout, or of one; "
        "with two names, compare what each key means on the two (no solver: at most "
        "two layouts, both named by you)",
    )
    lay.add_argument(
        "layout", nargs="*", metavar="LAYOUT",
        help="none: every layout; one: just this layout; two: their key legends side "
        "by side (docs/10 §8.4)",
    )

    look = sub.add_parser(
        "lookup",
        help="one unit on a layout you chose: well-formed?, reading, ranked "
        "candidates (no solver: --layout is required)",
    )
    look.add_argument("chunks", nargs="+", metavar="CHUNK", help="one unit's keystrokes")
    look.add_argument(
        "--layout",
        required=True,
        help="the layout to read the chunks on (required: lookup never "
        "guesses or reports which layouts accept a chunk)",
    )
    look.add_argument(
        "--language", default=None, help="only the surface of this language"
    )
    look.add_argument(
        "--top", type=int, default=10, metavar="N",
        help="candidates to list (default 10)",
    )
    look.add_argument(
        "--gloss", action="store_true",
        help="add dictionary glosses (CC-CEDICT for zh, JMdict for ja, "
        "hanja.txt meanings for zh on ko_dubeolsik)",
    )
    look.add_argument(
        "--selector-mode", default=None, choices=["keyed", "inline"],
        help="read every chunk in this selector mode (default: from the chunk "
        "— ja: a trailing digit 1-9 is inline, else keyed); pass the segment's "
        "mode, e.g. inline for a digitless kana-identity unit of an inline segment",
    )

    typ = sub.add_parser(
        "type",
        help="what you would type for a text on a layout you chose: each unit's "
        "keys, index and candidate count (no solver: --layout is required)",
    )
    typ.add_argument("text", nargs="?", default=None,
                     help="the text to type (or --text-file)")
    typ.add_argument(
        "--layout",
        required=True,
        help="the layout to type the text on (required: type never tries "
        "other layouts or splits)",
    )
    typ.add_argument(
        "--language", default=None, help="only the surface of this language"
    )
    typ.add_argument(
        "--zh-segmentation",
        default="greedy",
        choices=["greedy", "lattice"],
        help="zh word split, as encode's: longest match (greedy) or best path "
        "over the tsi.csv lattice",
    )
    typ.add_argument(
        "--text-file",
        default=None,
        metavar="PATH",
        help="read the text from PATH instead ('-' = stdin; UTF-8; one trailing "
        "newline stripped)",
    )

    tra = sub.add_parser(
        "trace",
        help="walk one key back as decode does and show every step: keys, "
        "readings and set sizes from the ciphertext and the tables; unit "
        "lengths, indices, hop records and literals from the key; bits per choice",
        epilog=_heredoc_epilog("trace"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_ciphertext_args(tra, "ciphertext to walk (or --ciphertext-file)")
    _add_key_args(tra)
    tra.add_argument(
        "--json", action="store_true",
        help="print the trace/1 JSON object (docs/10 §8.6) instead of the text form",
    )

    key = sub.add_parser(
        "key",
        help="convert a key between its JSON file and its compact kp1 string "
        "(docs/10 §2.2)",
    )
    key_sub = key.add_subparsers(dest="key_command", required=True)
    key_pack = key_sub.add_parser(
        "pack", help="print the kp1 string of a key file (a key with no kp1 form "
        "is an error)")
    key_pack.add_argument("file", metavar="FILE", help="path to the key JSON")
    key_pack.add_argument(
        "--no-hints", action="store_true",
        help="pack the key with every segment's hint removed",
    )
    key_unpack = key_sub.add_parser(
        "unpack", help="write the key JSON a kp1 string carries")
    key_unpack.add_argument("string", metavar="STRING", help="the kp1 string")
    key_unpack.add_argument(
        "--out", required=True, metavar="PATH",
        help="path to write the key JSON ('-' = stdout)")
    return parser, {
        "encode": enc, "decode": dec, "analyze": ana, "layouts": lay, "lookup": look,
        "type": typ, "trace": tra, "key": key,
    }


def _add_key_args(sub: argparse.ArgumentParser) -> None:
    """docs/10 §8.5: `--key PATH` or `--key-string KP1`, exactly one."""
    group = sub.add_mutually_exclusive_group(required=True)
    group.add_argument("--key", default=None, metavar="PATH", help="path to the key JSON")
    group.add_argument(
        "--key-string", default=None, metavar="KP1",
        help="the key as a compact kp1 string (docs/10 §2.2) instead of a file",
    )


def _read_key(args: argparse.Namespace) -> dict[str, Any]:
    """The key of `--key PATH` or `--key-string KP1` (ASCII whitespace
    around the string is trimmed; the codec itself trims nothing)."""
    if args.key_string is not None:
        return unpack(args.key_string.strip(ASCII_WHITESPACE))
    return read_key_file(args.key)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser, subparsers = _build_parser()
    if not argv:  # bare `keypath`: the help, as a usage error
        parser.print_help(sys.stderr)
        return 2
    args = parser.parse_args(_escape_dash_positionals(argv))

    def usage_error(message: str) -> NoReturn:
        """Exit 2 with the subcommand's usage line, as argparse does."""
        subparsers[args.command].error(message)

    if args.command in ("decode", "analyze", "trace"):
        if args.ciphertext is not None and args.ciphertext_file is not None:
            usage_error("give the ciphertext either as an argument or with "
                        "--ciphertext-file, not both")
        if (args.command in ("decode", "trace")
                and args.ciphertext is None and args.ciphertext_file is None):
            usage_error("a ciphertext argument or --ciphertext-file is required")
    if args.command == "type":
        if args.text is not None and args.text_file is not None:
            usage_error("give the text either as an argument or with --text-file, not both")
        if args.text is None and args.text_file is None:
            usage_error("a text argument or --text-file is required")
    try:
        if args.command == "encode":
            segments = None
            # Each segment of --segments carries its own settings: a
            # single-segment option beside it would be silently dropped.
            given = [name for name in _SINGLE_SEGMENT_OPTIONS
                     if getattr(args, name) is not None]
            if args.segments is not None and given:
                flags = ", ".join("--" + name.replace("_", "-") for name in given)
                fields = ", ".join(f'"{name}"' for name in given)
                print(
                    f"error: {flags} {'is' if len(given) == 1 else 'are'} for "
                    f"single-segment encodes; put {fields} in each --segments "
                    "entry instead",
                    file=sys.stderr,
                )
                return 2
            if args.segments is not None:
                try:
                    segments = json.loads(args.segments)
                except (json.JSONDecodeError, RecursionError, ValueError) as exc:
                    print(f"error: --segments is not valid JSON: {exc}", file=sys.stderr)
                    return 2
            zh_words = None
            if args.zh_words is not None:
                try:
                    zh_words = json.loads(args.zh_words)
                except (json.JSONDecodeError, RecursionError, ValueError) as exc:
                    print(f"error: --zh-words is not valid JSON: {exc}", file=sys.stderr)
                    return 2
            source_lang = "zh" if args.source_lang is None else args.source_lang
            result = encode(
                args.text,
                source_language=source_lang,
                route_language=args.route,
                layout=args.layout,
                translation_mode=args.translation_mode or "lexicon",
                selector_mode=args.selector_mode or "keyed",
                segments=segments,
                zh_segmentation=args.zh_segmentation or "greedy",
                zh_words=zh_words,
                hint=args.hint,
            )
            warnings = encode_warnings(result, source_lang,
                                       source_lang_given=args.source_lang is not None)
            # Serialize to bytes before --out is opened: a late failure must
            # never truncate an existing key file.
            data = dumps_key(result.key).encode("utf-8")
            compact = pack(result.key) if args.compact else None
            _write_output(args.out, data)
            # With --out - stdout carries the key alone; the rest goes to stderr.
            info = sys.stderr if args.out == "-" else sys.stdout
            print(result.ciphertext, file=info)
            print(f"leakage: {result.leakage:.3f}", file=info)
            if compact is not None:
                print(compact, file=info)
            for warning in warnings:
                print(f"warning: {warning}", file=sys.stderr)
        elif args.command == "decode":
            key = _read_key(args)
            ciphertext = _ciphertext(args)
            assert ciphertext is not None  # checked above: exactly one source
            print(decode(ciphertext, key))
        elif args.command == "trace":
            from keypath.trace import render as render_trace
            from keypath.trace import trace

            key = _read_key(args)
            ciphertext = _ciphertext(args)
            assert ciphertext is not None  # checked above: exactly one source
            walked = trace(ciphertext, key)
            if args.json:
                print(json.dumps(walked, ensure_ascii=False, indent=2))
            else:
                print(render_trace(walked))
        elif args.command == "key":
            if args.key_command == "pack":
                key = read_key_file(args.file)
                print(pack(strip_hints(key) if args.no_hints else key))
            else:
                # Serialized before --out is opened, as encode's key is.
                data = dumps_key(unpack(args.string.strip(ASCII_WHITESPACE))).encode("utf-8")
                _write_output(args.out, data)
        elif args.command == "analyze":
            from keypath.analyze import analyze, render

            key = read_key_file(args.key)
            print(render(analyze(key, _ciphertext(args))))
        elif args.command == "layouts":
            from keypath.lookup import (
                UsageError,
                compare_layouts,
                describe_layouts,
                render_comparison,
                render_layouts,
            )

            # Only argument problems are usage errors (exit 2); a table that
            # fails to parse is an 'error:' (exit 1) like any other.
            names = args.layout
            if len(names) > 2:
                usage_error(
                    f"layouts takes at most two layout names, got {len(names)}: it "
                    "compares two layouts you name, never more (docs/10 §8.1, §8.4)"
                )
            try:
                if len(names) == 2:  # docs/10 §8.4: two layouts, key by key
                    shown = render_comparison(compare_layouts(names[0], names[1]))
                else:
                    shown = render_layouts(describe_layouts(names[0] if names else None))
            except UsageError as exc:
                usage_error(str(exc))
            print(shown)
        elif args.command == "type":
            from keypath import lookup as toolkit

            try:
                toolkit.lookup_surfaces(args.layout, args.language)  # usage first
                text = args.text if args.text_file is None else read_text_file(args.text_file)
                typed = toolkit.type_text(
                    text,
                    args.layout,
                    language=args.language,
                    zh_segmentation=args.zh_segmentation,
                )
            except toolkit.UsageError as exc:
                usage_error(str(exc))
            print(toolkit.render_typed(typed))
        else:
            from keypath import lookup as toolkit

            try:
                report = toolkit.lookup(
                    args.chunks,
                    args.layout,
                    language=args.language,
                    top=args.top,
                    gloss=args.gloss,
                    selector_mode=args.selector_mode,
                )
            except toolkit.UsageError as exc:
                usage_error(str(exc))
            print(toolkit.render(report))
            return 0 if toolkit.all_well_formed(report) else 1
        return 0
    except (KeypathError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (ValueError, TypeError) as exc:
        # Backstop: malformed input that slipped past validation (a table
        # that does not parse, a JSON value of the wrong shape) is reported,
        # never shown as a traceback.
        print(f"error: {exc}", file=sys.stderr)
        return 1


# encode's single-segment options (argparse dests), refused beside --segments
_SINGLE_SEGMENT_OPTIONS = (
    "route", "layout", "selector_mode", "translation_mode", "zh_segmentation",
    "zh_words", "hint",
)
#: encode warns above this leakage.  Higher than any documented encode
#: (docs/08 shows probes up to 0.688): a warning is for a text that mostly
#: did not type at all, not for a draft over the 0.05 setter's rule.
LEAKAGE_WARNING = 0.75
_CJK_IDEOGRAPH = ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH")


def encode_warnings(result: EncodeResult, source_language: str, *,
                    source_lang_given: bool = True) -> list[str]:
    """What `keypath encode` warns about on stderr (exit status unchanged):
    an empty ciphertext for a non-empty text (nothing typed: everything is
    a tier-3 literal), a leakage above LEAKAGE_WARNING, and for a zh source
    the Chinese characters that leaked because the zh tables lack them
    (they are Traditional: libchewing-data)."""
    warnings: list[str] = []
    if result.key["segments"] and not result.ciphertext:
        question = (f"is --source-lang {source_language} right?" if source_lang_given
                    else f"is the source language right? (--source-lang defaults to "
                    f"{source_language})")
        warnings.append(
            f"the ciphertext is empty: nothing was typed, the whole text is in the key "
            f"as literal text (leakage {result.leakage:.3f}); {question}")
    elif result.leakage > LEAKAGE_WARNING:
        warnings.append(
            f"leakage {result.leakage:.3f}: most of the text is in the key as literal "
            "text, not typed (a challenge stays under 0.05)")
    if source_language == "zh":
        from keypath.tables import zh_chars

        known = zh_chars().readings_by_char
        missing: list[str] = []
        for segment in result.key["segments"]:
            for word in segment["words"]:
                for char in word.get("literal", {}).get("text", ""):
                    if (char not in known and char not in missing
                            and unicodedata.name(char, "").startswith(_CJK_IDEOGRAPH)):
                        missing.append(char)
        if missing:
            shown = " ".join(missing[:10]) + (" …" if len(missing) > 10 else "")
            warnings.append(
                f"{len(missing)} Chinese character{'s' if len(missing) > 1 else ''} not "
                f"in the zh tables leaked as literal text ({shown}): the zh tables are "
                "Traditional Chinese (libchewing-data), so Simplified-only characters "
                "are never typed; convert the text to Traditional first")
    return warnings


def _ciphertext(args: argparse.Namespace) -> str | None:
    if args.ciphertext_file is not None:
        return read_ciphertext_file(args.ciphertext_file)
    return args.ciphertext


if __name__ == "__main__":
    raise SystemExit(main())
