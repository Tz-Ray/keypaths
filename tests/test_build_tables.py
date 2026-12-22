"""The additive builder, scripts/build_tables.py (docs/07 §1.7-§1.8).

- the write guard refuses (non-zero exit) to write any table listed in
  VERSIONS.md or an edition, and fails closed on a bad manifest;
- verify mode rebuilds into a temp dir from pinned raws, compares with the
  recorded sha256, and skips (with a note) whatever it cannot rebuild;
- building a NEW target appends to VERSIONS.md, keeping every existing
  byte.

Every test that writes works in a temp copy of tables/ (never raw/).
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from keypath.editions import parse_manifest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
RAW = TABLES / "raw"
V1_OUTPUTS = {
    "zh_chars": "zh_chars.tsv",
    "zh_phrases": "zh_phrases.tsv",
    "zh_daqian": "zh_daqian.tsv",
    "zh_en_cedict": "zh_en_cedict.tsv",
    "ja_romaji": "ja_romaji.tsv",
    "es_accent": "es_accent.tsv",
    "ja_skk": "ja_skk.tsv",
    "ja_en_jmdict": "ja_en_jmdict.tsv",
    "es_en_freedict": "es_en_freedict.tsv",
}
PINNED_ONLY = ("zh_daqian", "ja_romaji", "es_accent")  # no raw input
# Targets added after v1.0 (docs/07 §1.8), built once and listed since:
# target -> its outputs, in build (= manifest) order.
LATER_TARGETS: dict[str, tuple[str, ...]] = {
    "zh_pinyin": ("zh_pinyin.tsv",),                         # M8: from zh_chars.tsv
    "ko_dubeolsik": ("ko_dubeolsik.tsv",),                   # M9: pinned by 07 §6
    "ko_hanja": ("ko_hanja.tsv", "ko_hanja_readings.tsv"),   # M9: hanja.txt
    "ko_en_kengdic": ("ko_en_kengdic.tsv",),                 # M9: kengdic + wordfreq
    "ru_jcuken": ("ru_jcuken.tsv",),                         # M10: pinned by 07 §7
    "ru_en_freedict": ("ru_en_freedict.tsv",),               # M10: rus-eng + wordfreq
    "zh_cangjie": ("zh_cangjie.tsv",),                       # M13: Unihan kCangjie + zh_chars.tsv
    "vi": ("vi_syllables.tsv", "vi_telex.tsv"),             # M15: authored (docs/10 §6.1-§6.2)
    "vi_vni": ("vi_vni.tsv",),                               # M15 stretch: authored, over vi_syllables.tsv
    "zh_eten": ("zh_eten.tsv",),                             # M16: authored (docs/10 §4.3)
    "zh_jyutping": ("zh_jyutping.tsv",),                     # M16: Unihan kCantonese + zh_chars.tsv
    "ja_kana": ("ja_kana.tsv",),                             # M16: authored (docs/10 §5)
    "el_greek": ("el_greek.tsv",),                           # M17: authored (docs/10 §7.1)
    "el_en_freedict": ("el_en_freedict.tsv",),               # M17: ell-eng + wordfreq
}
LATER_OUTPUTS = [o for outs in LATER_TARGETS.values() for o in outs]
# Later targets verify mode can always rebuild (no raw input).
LATER_ALWAYS = ("zh_pinyin", "ko_dubeolsik", "ru_jcuken", "vi", "vi_vni", "zh_eten", "ja_kana",
                "el_greek")


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def root_copy(tmp_path: Path) -> Path:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    return root


def _snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _run(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    base = {k: v for k, v in os.environ.items() if k != "KEYPATH_TABLES"}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, timeout=600, cwd=ROOT, env={**base, **(env or {})},
    )


# ------------------------------------------------------------ write guard

def test_every_listed_target_is_verify_only(builder: ModuleType) -> None:
    assert {n: t.outputs for n, t in builder.TARGETS.items()} == {
        **{n: (o,) for n, o in V1_OUTPUTS.items()}, **LATER_TARGETS
    }
    assert list(builder.TARGETS) == [*V1_OUTPUTS, *LATER_TARGETS]  # build order
    listed = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")
    assert list(listed) == [*V1_OUTPUTS.values(), *LATER_OUTPUTS]


def test_write_guard_trips_on_a_table_listed_only_in_versions_md(
    builder: ModuleType, root_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _snapshot(root_copy)
    assert builder.main(["--tables-dir", str(root_copy), "zh_pinyin"]) == builder.EXIT_REFUSED
    err = capsys.readouterr().err
    assert "refusing to write zh_pinyin.tsv: it is listed in VERSIONS.md" in err
    assert _snapshot(root_copy) == before


@pytest.mark.parametrize("target", sorted(V1_OUTPUTS))
def test_write_guard_trips_on_every_frozen_table(
    target: str, builder: ModuleType, root_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _snapshot(root_copy)
    assert builder.main(["--tables-dir", str(root_copy), target]) == builder.EXIT_REFUSED
    err = capsys.readouterr().err
    assert f"refusing to write {V1_OUTPUTS[target]}" in err
    assert "editions/v1.0.md" in err
    assert _snapshot(root_copy) == before


def test_write_guard_cli_via_args_and_env(root_copy: Path) -> None:
    before = _snapshot(root_copy)
    proc = _run("--tables-dir", str(root_copy), "zh_chars", "es_en_freedict")
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "refusing to write zh_chars.tsv" in proc.stderr
    assert "refusing to write es_en_freedict.tsv" in proc.stderr
    proc = _run("ja_skk", env={"KEYPATH_TABLES": str(root_copy)})
    assert proc.returncode == 3
    assert "refusing to write ja_skk.tsv" in proc.stderr
    assert _snapshot(root_copy) == before


def test_write_guard_covers_tables_listed_only_in_an_edition(
    builder: ModuleType, root_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    versions = root_copy / "VERSIONS.md"
    text = versions.read_text(encoding="utf-8")
    versions.write_bytes(re.sub(r"(?m)^- es_accent\.tsv: .*\n(  .*\n)*", "", text).encode())
    assert "es_accent" not in versions.read_text(encoding="utf-8").split("## Processed")[1]
    assert builder.main(["--tables-dir", str(root_copy), "es_accent"]) == builder.EXIT_REFUSED
    assert "listed in editions/v1.0.md" in capsys.readouterr().err


def test_write_guard_fails_closed_on_a_bad_manifest(
    builder: ModuleType, root_copy: Path, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _register_demo_target(builder, monkeypatch)
    (root_copy / "editions" / "v9.9.md").write_bytes(b"not a manifest\n")
    before = _snapshot(root_copy)
    assert builder.main(["--tables-dir", str(root_copy), "demo_extra"]) == builder.EXIT_REFUSED
    assert "editions/v9.9.md is invalid" in capsys.readouterr().err
    assert _snapshot(root_copy) == before


def test_table_writer_refuses_non_tables_and_frozen_names(
    builder: ModuleType, tmp_path: Path
) -> None:
    writer = builder.TableWriter(tmp_path, {"a.tsv": ("VERSIONS.md",)})
    for name in ("VERSIONS.md", "LICENSES.md", "editions/v1.0.md", "../x.tsv", "raw/x.tsv", "a.tsv"):
        with pytest.raises(builder.FrozenTableError):
            writer.write(name, "x\n")
    writer.write("b.tsv", "x\n")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["b.tsv"]


def _link(kind: str, link: Path, target: Path) -> None:
    link.unlink(missing_ok=True)
    if kind == "symlink":
        link.symlink_to(target.name if target.parent == link.parent else target)
    else:
        os.link(target, link)


@pytest.mark.parametrize("kind", ["symlink", "hardlink"])
def test_write_guard_does_not_write_through_a_link_to_a_frozen_table(
    kind: str, builder: ModuleType, root_copy: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """§1.8: a NEW target's output name that is a link to a frozen table must
    not become a way to rewrite that table."""
    _register_demo_target(builder, monkeypatch)
    _link(kind, root_copy / "demo_extra.tsv", root_copy / "zh_chars.tsv")
    before = _snapshot(root_copy)
    args = ["--tables-dir", str(root_copy), "--raw-dir", str(tmp_path / "no-raw")]
    assert builder.main([*args, "demo_extra"]) == builder.EXIT_REFUSED
    assert "refusing to write demo_extra.tsv" in capsys.readouterr().err
    assert _snapshot(root_copy) == before  # zh_chars.tsv and VERSIONS.md untouched


@pytest.mark.parametrize("kind", ["symlink", "hardlink"])
def test_versions_md_linked_to_a_frozen_edition_is_refused(
    kind: str, builder: ModuleType, root_copy: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Appending to a VERSIONS.md that is (a link to) a frozen edition would
    rewrite the edition: refused before anything is written."""
    _register_demo_target(builder, monkeypatch)
    versions = root_copy / "VERSIONS.md"
    versions.unlink()
    edition = root_copy / "editions" / "v1.0.md"
    if kind == "symlink":
        versions.symlink_to(Path("editions") / "v1.0.md")
    else:
        os.link(edition, versions)
    before = _snapshot(root_copy)
    args = ["--tables-dir", str(root_copy), "--raw-dir", str(tmp_path / "no-raw")]
    assert builder.main([*args, "demo_extra"]) == builder.EXIT_REFUSED
    assert "refusing to append to VERSIONS.md" in capsys.readouterr().err
    assert _snapshot(root_copy) == before
    assert not (root_copy / "demo_extra.tsv").exists()


def test_table_writer_replaces_rather_than_writes_through(
    builder: ModuleType, tmp_path: Path
) -> None:
    """Outputs land via a temp file + os.replace (no temp file left behind),
    and an unlisted leftover output is replaced, not written through."""
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_text("keep\n", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    os.link(elsewhere, root / "b.tsv")  # an unprotected hard link: replaced
    writer = builder.TableWriter(root, {})
    writer.write("b.tsv", "x\n")
    assert (root / "b.tsv").read_text(encoding="utf-8") == "x\n"
    assert elsewhere.read_text(encoding="utf-8") == "keep\n"
    assert sorted(p.name for p in root.iterdir()) == ["b.tsv"]
    (root / "c.tsv").symlink_to(elsewhere)
    with pytest.raises(builder.FrozenTableError, match="symlink"):
        writer.write("c.tsv", "x\n")
    assert elsewhere.read_text(encoding="utf-8") == "keep\n"


def test_unknown_target_is_a_usage_error() -> None:
    proc = _run("no_such_table")
    assert proc.returncode == 2
    assert "unknown target" in proc.stderr


def test_raw_pins_match_the_manifests(builder: ModuleType) -> None:
    """Every raw pin is recorded in VERSIONS.md (provenance); the v1.0 pins
    also in the v1.0 edition, and nothing else is pinned."""
    def pin_lines(text: str) -> list[str]:
        return [line for line in text.split("\n") if line.startswith("- raw sha256 (")]

    v1 = pin_lines((TABLES / "editions" / "v1.0.md").read_text(encoding="utf-8"))
    current = pin_lines((TABLES / "VERSIONS.md").read_text(encoding="utf-8"))
    later = {"hanja.txt", "kengdic.tsv", "rus-eng.tei",  # M9, M10
             "unihan-kCangjie.txt", "unihan-kCantonese.txt",  # M13 (docs/10 §9.1)
             "ell-eng.tei"}  # M17 (docs/10 §9.1)
    for rel, sha in builder.RAW_PINS.items():
        base = rel.split("/")[-1]
        for lines in (current, [] if rel in later else v1):
            if lines:
                assert any(line.endswith(f": {sha}") and base in line for line in lines), rel
    assert len(current) == len(builder.RAW_PINS)
    assert len(v1) == len(builder.RAW_PINS) - len(later)
    assert builder.TOOL_PINS == {"wordfreq": "3.1.1"}
    assert "wordfreq==3.1.1" in (ROOT / "requirements.txt").read_text(encoding="utf-8")


def _unguarded_tool_imports(source: str, tools: frozenset[str]) -> list[int]:
    """Lines of `source` importing a build tool (a TOOL_PINS module) where
    the test would crash when the tool is missing. Two guards count: a
    `try` that catches ModuleNotFoundError or ImportError, or a decorator
    on an enclosing function that is `pytest.mark.skipif(... _<tool>_pinned() ...)`.
    The decorator may be written inline or be a module-level name bound
    to such a call."""
    tree = ast.parse(source)
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node

    def is_skip(expr: ast.expr, tool: str, names: set[str]) -> bool:
        if isinstance(expr, ast.Name):
            return expr.id in names
        text = ast.unparse(expr)
        return "skipif(" in text and f"_{tool}_pinned()" in text

    marks = {
        tool: {
            target.id
            for stmt in tree.body if isinstance(stmt, ast.Assign) and is_skip(stmt.value, tool, set())
            for target in stmt.targets if isinstance(target, ast.Name)
        }
        for tool in tools
    }
    catches = {"ModuleNotFoundError", "ImportError"}
    bad: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules = [node.module]
        else:
            continue
        for tool in sorted({m.split(".")[0] for m in modules} & tools):
            guarded = False
            child, parent = node, parents.get(node)
            while parent is not None and not guarded:
                if isinstance(parent, ast.Try) and any(child is stmt for stmt in parent.body):
                    guarded = any(
                        h.type is not None and catches & {
                            n.id for n in ast.walk(h.type) if isinstance(n, ast.Name)}
                        for h in parent.handlers
                    )
                if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    guarded = guarded or any(
                        is_skip(d, tool, marks[tool]) for d in parent.decorator_list)
                child, parent = parent, parents.get(parent)
            if not guarded:
                bad.append(node.lineno)
    return bad


def test_unguarded_tool_import_detector() -> None:
    tools = frozenset({"wordfreq"})
    flagged = [
        "import wordfreq\n",
        "def test_x():\n    import wordfreq\n",  # the M9 regression
        "def test_x():\n    from wordfreq import get_frequency_dict\n",
        "def test_x():\n    try:\n        import wordfreq\n    except ValueError:\n        pass\n",
        "import pytest\n@pytest.mark.skipif(not have_raw(), reason='')\n"
        "def test_x():\n    import wordfreq.tokens\n",
    ]
    for source in flagged:
        assert _unguarded_tool_imports(source, tools), source
    fine = [
        "needs = pytest.mark.skipif(not _wordfreq_pinned(), reason='')\n"
        "@needs\ndef test_x():\n    from wordfreq import get_frequency_dict\n",
        "@pytest.mark.skipif(not (_raw() and _wordfreq_pinned()), reason='')\n"
        "def test_x():\n    import wordfreq\n",
        "def test_x():\n    try:\n        import wordfreq\n"
        "    except ModuleNotFoundError:\n        wordfreq = None\n",
        "def test_x():\n    import wordfreqx\n    import json\n",
    ]
    for source in fine:
        assert _unguarded_tool_imports(source, tools) == [], source


def test_tests_import_build_tools_only_under_a_guard(builder: ModuleType) -> None:
    """The 07 §9 CI installs only `-e . pytest`, and requirements.txt says tests
    never import the build tools. So any test importing one must skip or
    degrade without it. The M9 kengdic test broke this rule and CI went red."""
    tools = frozenset(builder.TOOL_PINS)
    offenders = {
        path.name: lines
        for path in sorted((ROOT / "tests").glob("*.py"))
        if (lines := _unguarded_tool_imports(path.read_text(encoding="utf-8"), tools))
    }
    assert offenders == {}


# ------------------------------------------------------------- verify mode

@pytest.mark.skipif(not RAW.is_dir(), reason="tables/raw absent (scripts/fetch_raw.py)")
def test_verify_mode_passes_on_the_committed_tables(builder: ModuleType) -> None:
    def frozen_files() -> dict[str, str]:
        files = {"VERSIONS.md": TABLES / "VERSIONS.md"}
        files.update({f"editions/{p.name}": p for p in (TABLES / "editions").iterdir()})
        files.update({o: TABLES / o for o in [*V1_OUTPUTS.values(), *LATER_OUTPUTS]})
        return {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in files.items()}

    before = frozen_files()
    proc = _run()
    out = proc.stdout
    assert proc.returncode == 0, out + proc.stderr
    assert "[FAIL]" not in out and " 0 failure(s)" in out
    for name, output in V1_OUTPUTS.items():
        target = builder.TARGETS[name]
        pinned = all(
            (RAW / rel).is_file()
            and hashlib.sha256((RAW / rel).read_bytes()).hexdigest() == builder.RAW_PINS[rel]
            for rel in target.raws
        )
        if pinned:
            assert f"[ok] {output}: rebuilt byte-identically" in out, name
        else:
            assert f"[skip] {name}: " in out, name
    for name, outputs in LATER_TARGETS.items():
        target = builder.TARGETS[name]
        pinned = all(
            (RAW / rel).is_file()
            and hashlib.sha256((RAW / rel).read_bytes()).hexdigest() == builder.RAW_PINS[rel]
            for rel in target.raws
        )
        for output in outputs:
            if pinned or name in LATER_ALWAYS:
                assert f"[ok] {output}: rebuilt byte-identically" in out, output
            else:
                assert f"[skip] {name}: " in out, name
    assert frozen_files() == before


def test_verify_mode_skips_cleanly_without_raws(root_copy: Path, tmp_path: Path) -> None:
    before = _snapshot(root_copy)
    proc = _run("--tables-dir", str(root_copy), "--raw-dir", str(tmp_path / "no-raw"))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    for name in PINNED_ONLY:
        assert f"[ok] {V1_OUTPUTS[name]}: rebuilt byte-identically" in proc.stdout
    for name in set(V1_OUTPUTS) - set(PINNED_ONLY):
        assert re.search(rf"\[skip\] {name}: raw input .* is missing", proc.stdout), name
    # zh_pinyin derives from the committed zh_chars.tsv, ko_dubeolsik,
    # ru_jcuken, vi's two tables, vi_vni.tsv (over the committed
    # vi_syllables.tsv), zh_eten.tsv (checked against the committed
    # zh_daqian.tsv and zh_chars.tsv; its et.rs cross-check is skipped with
    # a note without raws) and ja_kana.tsv (checked against the committed
    # ja_romaji.tsv and ja_skk.tsv; its Mozc check is skipped with a note
    # without raws) and el_greek.tsv (checked against the committed
    # ru_jcuken.tsv by the CLDR derivation, skipped with a note without raws)
    # from the spec: always rebuilt; the hanja, kengdic, rus-eng and ell-eng
    # targets need raws, and so do zh_cangjie and zh_jyutping (the Unihan
    # lines)
    assert "[ok] zh_pinyin.tsv: rebuilt byte-identically" in proc.stdout
    assert "[ok] ko_dubeolsik.tsv: rebuilt byte-identically" in proc.stdout
    assert "[ok] ru_jcuken.tsv: rebuilt byte-identically" in proc.stdout
    assert "[ok] vi_syllables.tsv: rebuilt byte-identically" in proc.stdout
    assert "[ok] vi_telex.tsv: rebuilt byte-identically" in proc.stdout
    assert "[ok] vi_vni.tsv: rebuilt byte-identically" in proc.stdout
    assert "[ok] zh_eten.tsv: rebuilt byte-identically" in proc.stdout
    assert "[note] zh_eten: the et.rs cross-check skipped: libchewing-et.rs is missing" in proc.stdout
    assert "[ok] ja_kana.tsv: rebuilt byte-identically" in proc.stdout
    assert "[note] ja_kana: the Mozc check skipped: mozc-mac-kana.tsv is missing" in proc.stdout
    assert "[ok] el_greek.tsv: rebuilt byte-identically" in proc.stdout
    assert ("[note] el_greek: the CLDR check skipped: cldr-el-t-k0-windows.xml is missing"
            in proc.stdout)
    for name in ("ko_hanja", "ko_en_kengdic", "ru_en_freedict", "zh_cangjie", "zh_jyutping",
                 "el_en_freedict"):
        assert re.search(rf"\[skip\] {name}: raw input .* is missing", proc.stdout), name
    assert "12 rebuilt identical, 12 target(s) skipped, 0 failure(s)" in proc.stdout
    assert _snapshot(root_copy) == before


def test_verify_mode_never_uses_an_unpinned_raw(root_copy: Path, tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "SKK-JISYO.L").write_bytes(b";; a newer snapshot\n")
    (raw / "cedict_ts.u8").write_bytes(b"# a rolling snapshot of another day\n")
    proc = _run("--tables-dir", str(root_copy), "--raw-dir", str(raw))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert re.search(r"\[skip\] ja_skk: raw input SKK-JISYO\.L has sha256 .* not the pin",
                     proc.stdout)
    assert re.search(r"\[skip\] zh_en_cedict: raw input .* (missing|not the pin)", proc.stdout)


def test_verify_mode_fails_when_a_rebuild_differs(root_copy: Path, tmp_path: Path) -> None:
    """A committed table consistent with its (only) manifest, but not what
    the code derives, fails verification by name."""
    shutil.rmtree(root_copy / "editions")
    table = root_copy / "zh_daqian.tsv"
    table.write_bytes(table.read_bytes().replace("ㄋ\ts\n".encode(), "ㄋ\tS\n".encode()))
    new_sha = hashlib.sha256(table.read_bytes()).hexdigest()
    versions = root_copy / "VERSIONS.md"
    versions.write_bytes(re.sub(
        rb"(?m)^- zh_daqian\.tsv: [0-9a-f]{64}$", b"- zh_daqian.tsv: " + new_sha.encode(),
        versions.read_bytes(),
    ))
    proc = _run("--tables-dir", str(root_copy), "--raw-dir", str(tmp_path / "no-raw"))
    assert proc.returncode == 1
    assert "[FAIL] zh_daqian.tsv: rebuilt sha256" in proc.stdout


def test_verify_mode_fails_on_a_tampered_committed_table(root_copy: Path, tmp_path: Path) -> None:
    table = root_copy / "ja_skk.tsv"
    data = bytearray(table.read_bytes())
    data[len(data) // 2] ^= 0x01
    table.write_bytes(bytes(data))
    proc = _run("--tables-dir", str(root_copy), "--raw-dir", str(tmp_path / "no-raw"))
    assert proc.returncode == 1
    assert "[FAIL] committed table ja_skk.tsv does not match VERSIONS.md" in proc.stdout


def test_verify_mode_fails_on_a_rehashed_table(root_copy: Path, tmp_path: Path) -> None:
    versions = root_copy / "VERSIONS.md"
    versions.write_bytes(re.sub(
        rb"(?m)^- es_accent\.tsv: [0-9a-f]{64}$", b"- es_accent.tsv: " + b"0" * 64,
        versions.read_bytes(),
    ))
    proc = _run("--tables-dir", str(root_copy), "--raw-dir", str(tmp_path / "no-raw"))
    assert proc.returncode == 1
    assert "re-hashed table" in proc.stdout


# ------------------------------------------------ additive VERSIONS.md

_H1, _H2 = "ab" * 32, "cd" * 32
_BLOCK = "## Source: Example (test only)\n\n- url: https://example.invalid/\n- license: CC0-1.0\n"


def test_append_keeps_every_existing_byte(builder: ModuleType) -> None:
    old = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    new = builder.append_to_versions(
        old, [_BLOCK], [("new_table.tsv", _H1, ("(a note)",)), ("second.tsv", _H2, ())]
    )
    cut = old.index("## Processed tables")
    assert new.startswith(old[:cut] + _BLOCK + "\n## Processed tables\n")
    assert old[cut:].rstrip("\n") + "\n" in new  # the whole old list, verbatim
    assert new.endswith(f"- new_table.tsv: {_H1}\n  (a note)\n- second.tsv: {_H2}\n")
    old_entries = list(parse_manifest(old.encode(), "old").items())
    new_entries = list(parse_manifest(new.encode(), "new").items())
    assert new_entries == old_entries + [("new_table.tsv", _H1), ("second.tsv", _H2)]


def test_append_keeps_a_trailing_section(builder: ModuleType) -> None:
    old = (
        "# m\n\n## Source: A\n\n- license: MIT\n\n## Processed tables\n\n"
        f"- a.tsv: {_H1}\n  (note)\n\n## Afterword\n\ntext\n"
    )
    new = builder.append_to_versions(old, [], [("b.tsv", _H2, ())])
    assert new == old.replace("  (note)\n", f"  (note)\n- b.tsv: {_H2}\n")


def test_append_refuses_relisting_and_bad_blocks(builder: ModuleType) -> None:
    old = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    with pytest.raises(builder.FrozenTableError):
        builder.append_to_versions(old, [], [("zh_chars.tsv", _H1, ())])
    with pytest.raises(builder.BuildError, match="license"):
        builder.append_to_versions(old, ["## Source: X\n\n- url: y\n"], [])
    dup = old.split("\n")[old.split("\n").index("## Source: SKK-JISYO.L (ja reading -> word candidates)")]
    with pytest.raises(builder.BuildError, match="duplicate"):
        builder.append_to_versions(old, [dup + "\n\n- license: x\n"], [])


def _register_demo_target(builder: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """A test-only NEW target that derives from a committed table."""

    def build_demo(ctx: object) -> None:
        rows = (ctx.tables / "zh_daqian.tsv").read_text(encoding="utf-8").splitlines()[1:]  # type: ignore[attr-defined]
        body = "".join(f"{key}\t{symbol}\n" for symbol, key in (r.split("\t") for r in rows))
        ctx.writer.write("demo_extra.tsv", "# key\tsymbol (test only)\n" + body)  # type: ignore[attr-defined]

    target = builder.Target(
        "demo_extra", ("demo_extra.tsv",), build_demo, inputs=("zh_daqian.tsv",),
        source_block=lambda ctx: _BLOCK, notes={"demo_extra.tsv": ("(test-only table)",)},
    )
    monkeypatch.setitem(builder.TARGETS, "demo_extra", target)


def test_building_a_new_target_appends_and_then_freezes_it(
    builder: ModuleType, root_copy: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    _register_demo_target(builder, monkeypatch)
    before = _snapshot(root_copy)
    old = (root_copy / "VERSIONS.md").read_bytes()
    args = ["--tables-dir", str(root_copy), "--raw-dir", str(tmp_path / "no-raw")]
    assert builder.main([*args, "demo_extra"]) == 0

    after = _snapshot(root_copy)
    assert {k: v for k, v in after.items() if k not in ("VERSIONS.md", "demo_extra.tsv")} == {
        k: v for k, v in before.items() if k != "VERSIONS.md"
    }  # every v1 table and editions/v1.0.md untouched
    new = (root_copy / "VERSIONS.md").read_bytes()
    cut = old.index(b"## Processed tables")
    assert new.startswith(old[:cut] + _BLOCK.encode() + b"\n")
    assert old[cut:] in new
    assert new.endswith(
        f"- demo_extra.tsv: {after['demo_extra.tsv']}\n  (test-only table)\n".encode()
    )

    # Now frozen: a second build is refused, verify mode rebuilds it.
    capsys.readouterr()
    assert builder.main([*args, "demo_extra"]) == builder.EXIT_REFUSED
    assert "refusing to write demo_extra.tsv" in capsys.readouterr().err
    assert builder.main(args) == 0
    assert "[ok] demo_extra.tsv: rebuilt byte-identically" in capsys.readouterr().out

    # Keys of the v1.0 edition still decode under the new current manifest.
    import json

    from keypath import decode

    monkeypatch.setenv("KEYPATH_TABLES", str(root_copy))
    key = json.loads((ROOT / "puzzles" / "challenge-01" / "key.json").read_text(encoding="utf-8"))
    cipher = (ROOT / "puzzles" / "challenge-01" / "ciphertext.txt").read_text(encoding="utf-8")
    assert decode(cipher, key) == "你好"


# ------------------------------------ unique kp1 edition prefixes (docs/10 §1.4)

def _prefix(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def test_a_free_prefix_leaves_the_manifest_alone(builder: ModuleType) -> None:
    text = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    assert builder.unique_edition_prefix(text, set()) == text
    assert builder.unique_edition_prefix(text, {"0" * 12}) == text


def test_a_colliding_prefix_gets_a_note_line_on_the_newest_entry(builder: ModuleType) -> None:
    old = (
        "# m\n\n## Source: A\n\n- license: MIT\n\n## Processed tables\n\n"
        f"- a.tsv: {_H1}\n  (note)\n\n## Afterword\n\ntext\n"
    )
    taken = {_prefix(old.encode())}
    new = builder.unique_edition_prefix(old, taken)
    assert new == old.replace(
        "  (note)\n", "  (note)\n  (edition prefix salt 1: docs/10 §1.4)\n")
    assert _prefix(new.encode()) not in taken
    assert dict(parse_manifest(new.encode(), "new")) == {"a.tsv": _H1}
    # salt 1 taken as well: the next salt is tried
    taken.add(_prefix(new.encode()))
    newer = builder.unique_edition_prefix(old, taken)
    assert "  (edition prefix salt 2: docs/10 §1.4)\n" in newer
    assert _prefix(newer.encode()) not in taken


def test_the_accepted_prefixes_are_every_manifests(builder: ModuleType) -> None:
    expected = {_prefix((TABLES / "VERSIONS.md").read_bytes())} | {
        _prefix(p.read_bytes()) for p in (TABLES / "editions").glob("v*.md")}
    assert builder.accepted_prefixes(TABLES) == expected
    assert {"2e8c5305ac52", "d076af7695e4", "b6007ff8d6ab", "67a40391169b"} <= expected


def test_a_build_never_mints_a_colliding_prefix(
    builder: ModuleType, root_copy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build the test target once to learn the prefix its VERSIONS.md would
    have, then build it again in a fresh root where that prefix is taken:
    the manifest gains the salt note and a free prefix."""
    _register_demo_target(builder, monkeypatch)
    args = ["--raw-dir", str(tmp_path / "no-raw"), "demo_extra"]
    assert builder.main(["--tables-dir", str(root_copy), *args]) == 0
    plain = (root_copy / "VERSIONS.md").read_bytes()
    second = tmp_path / "second"
    shutil.copytree(TABLES, second, ignore=shutil.ignore_patterns("raw"))
    real = builder.accepted_prefixes
    monkeypatch.setattr(builder, "accepted_prefixes",
                        lambda tables: real(tables) | {_prefix(plain)})
    assert builder.main(["--tables-dir", str(second), *args]) == 0
    salted = (second / "VERSIONS.md").read_bytes()
    assert salted == plain + b"  (edition prefix salt 1: docs/10 \xc2\xa71.4)\n"
    assert _prefix(salted) != _prefix(plain)
