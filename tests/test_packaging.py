"""Packaging (docs/07 §9): the tables root and the wheel.

Fast tests (always run) pin the order `tables_dir()` resolves the single
tables root in (§1.6): KEYPATH_TABLES, else the packaged keypath/_tables/
iff it contains VERSIONS.md, else the repo's tables/.  One of them imports
a copy of the package laid out as an install (its own _tables/) from
outside the repo, the way a wheel install runs.

The wheel test builds the sdist and the wheel **offline** from this
checkout (`uv build --offline`, or `python -m build --no-isolation` when
`build` and setuptools>=77 are importable), installs the wheel into a
fresh venv, and runs scripts/check_wheel.py: the exact packaged file set,
every table of every edition, editions/v1.0.md, no raw/ path, and from a
directory outside the repo with KEYPATH_TABLES unset, 你好 -> su3cl3 and
every shipped challenge decoded.  CI's `wheel` job runs the same script.
It skips (never fails) when no offline builder is available, e.g. when
uv's cache holds no setuptools and the network is off.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

import keypath
from keypath import tables

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"


def _load_check_wheel() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_wheel", ROOT / "scripts" / "check_wheel.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_wheel = _load_check_wheel()


# ------------------------------------------------------- tables_dir() order

@pytest.fixture
def packaged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the packaged-tables location at an empty temp dir."""
    pk = tmp_path / "pkg" / "_tables"
    pk.mkdir(parents=True)
    monkeypatch.delenv("KEYPATH_TABLES", raising=False)
    monkeypatch.setattr(tables, "_PACKAGED_TABLES", pk)
    return pk


def test_checkout_resolves_to_the_repo_tables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KEYPATH_TABLES", raising=False)
    assert not (ROOT / "keypath" / "_tables").exists()  # only a wheel has one
    assert tables.tables_dir() == TABLES
    assert tables.table_path("zh_chars.tsv") == os.path.realpath(TABLES / "zh_chars.tsv")


def test_packaged_tables_used_iff_they_contain_versions_md(packaged: Path) -> None:
    assert tables.tables_dir() == TABLES  # empty _tables/: not a tables root
    (packaged / "VERSIONS.md").mkdir()
    assert tables.tables_dir() == TABLES  # a directory named VERSIONS.md is not
    (packaged / "VERSIONS.md").rmdir()
    (packaged / "LICENSES.md").write_bytes(b"x")
    assert tables.tables_dir() == TABLES
    (packaged / "VERSIONS.md").write_bytes((TABLES / "VERSIONS.md").read_bytes())
    assert tables.tables_dir() == packaged


def test_keypath_tables_overrides_the_packaged_tables(
    packaged: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (packaged / "VERSIONS.md").write_bytes((TABLES / "VERSIONS.md").read_bytes())
    other = tmp_path / "other"
    monkeypatch.setenv("KEYPATH_TABLES", str(other))
    assert tables.tables_dir() == other
    monkeypatch.setenv("KEYPATH_TABLES", "")  # empty = unset, as before
    assert tables.tables_dir() == packaged


def test_table_path_follows_the_root_decision(packaged: Path) -> None:
    """table_path's memo must not pin a root: the moment the packaged root
    becomes valid, derived-value cache keys (resolved paths) move with it."""
    assert tables.table_path("zh_chars.tsv") == os.path.realpath(TABLES / "zh_chars.tsv")
    (packaged / "VERSIONS.md").write_bytes((TABLES / "VERSIONS.md").read_bytes())
    assert tables.table_path("zh_chars.tsv") == os.path.realpath(packaged / "zh_chars.tsv")


def test_pinned_table_paths_resolve_each_name_once_per_block(packaged: Path) -> None:
    """IMP-5: inside pinned_table_paths() a name resolves once (one call
    reads one root); the next block, or a call outside any, follows the root
    decision again, as test_table_path_follows_the_root_decision asks."""
    repo_path = os.path.realpath(TABLES / "zh_chars.tsv")
    with tables.pinned_table_paths():
        assert tables.table_path("zh_chars.tsv") == repo_path
        (packaged / "VERSIONS.md").write_bytes((TABLES / "VERSIONS.md").read_bytes())
        assert tables.table_path("zh_chars.tsv") == repo_path  # pinned for the block
        with tables.pinned_table_paths():  # a nested block shares the paths
            assert tables.table_path("zh_chars.tsv") == repo_path
    assert tables.table_path("zh_chars.tsv") == os.path.realpath(packaged / "zh_chars.tsv")
    with tables.pinned_table_paths():
        assert tables.table_path("zh_chars.tsv") == os.path.realpath(packaged / "zh_chars.tsv")


def test_decode_resolves_table_paths_once_not_per_unit(monkeypatch: pytest.MonkeyPatch) -> None:
    """IMP-5: encode and decode run in one pinned block, so a long text
    resolves each table path once (resolving per unit was ~73% of a long
    zh decode), and two calls resolve afresh."""
    from keypath.walk import decode, encode

    resolved: list[str] = []
    real = tables._table_path

    def counting(name: str) -> str:
        resolved.append(name)
        return real(name)

    monkeypatch.setattr(tables, "_table_path", counting)
    text = "我們今天去學校讀書" * 50
    result = encode(text, source_language="zh")
    assert len(resolved) == len(set(resolved))
    resolved.clear()
    assert decode(result.ciphertext, result.key) == text
    assert len(resolved) == len(set(resolved))  # each name once, however long the text
    first = list(resolved)
    resolved.clear()
    assert decode(result.ciphertext, result.key) == text
    assert resolved == first


def test_installed_layout_uses_its_own_tables(tmp_path: Path) -> None:
    """A copy of the package with its own _tables/ (what the wheel installs),
    imported from outside the repo with KEYPATH_TABLES unset, reads its own
    tables and encodes 你好 -> su3cl3."""
    site = tmp_path / "site"
    shutil.copytree(
        ROOT / "keypath", site / "keypath",
        ignore=shutil.ignore_patterns("__pycache__", "_tables"),
    )
    for rel in check_wheel.expected_packaged_files(TABLES):
        dest = site / "keypath" / "_tables" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TABLES / rel, dest)
    work = tmp_path / "work"
    work.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("KEYPATH_TABLES", "PYTHONPATH")}
    env["PYTHONPATH"] = str(site)
    env["PYTHONIOENCODING"] = "utf-8"
    code = (
        "import keypath.tables as t\n"
        "from keypath.walk import encode\n"
        "print(t.tables_dir())\n"
        "print(encode('你好', source_language='zh').ciphertext)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=work, env=env, capture_output=True, check=False
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    root, ciphertext = proc.stdout.decode("utf-8").splitlines()
    assert Path(root) == site / "keypath" / "_tables"
    assert ciphertext == "su3cl3"


# ------------------------------------------------------------- project metadata

def test_project_version_is_3_0_1() -> None:
    """docs/10 §9.6: M19 (tag v3.0) shipped as 3.0.0; the 2026-10-01 outside
    review's fixes ship as 3.0.1 (tag v3.0.1; no table or decoded output
    changed)."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == keypath.__version__ == "3.0.1"


def test_project_version_is_not_older_than_the_newest_frozen_edition() -> None:
    """pip upgrades only to a higher version: a release that ships under a
    stale version (1.1.0 through v1.5) never reaches an existing install.
    The package's major.minor is at least the newest frozen edition's
    (tables/editions/v<M>.<m>.md, one per release tag; docs/07 §1.3)."""
    editions = []
    for path in (TABLES / "editions").iterdir():
        name = path.name.removesuffix(".md")
        major, _, minor = name.removeprefix("v").partition(".")
        if path.is_file() and name.startswith("v") and major.isdigit() and minor.isdigit():
            editions.append((int(major), int(minor)))
    assert editions
    major, minor, _patch = (int(part) for part in keypath.__version__.split("."))
    assert (major, minor) >= max(editions)


def test_package_data_is_exactly_the_section_9_globs() -> None:
    """The wheel maps tables/ to keypath/_tables/ with exactly these globs
    (never raw/); include-package-data is off so nothing else can ride in."""
    tool = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]
    st = tool["setuptools"]
    assert st["package-dir"] == {"keypath._tables": "tables"}
    assert "keypath._tables" in st["packages"]
    assert st["include-package-data"] is False
    assert st["package-data"] == {
        "keypath._tables": ["VERSIONS.md", "LICENSES.md", "*.tsv", "editions/*.md"]
    }


def test_expected_packaged_files_cover_every_edition() -> None:
    expected = check_wheel.expected_packaged_files(TABLES)
    assert expected[:2] == ["VERSIONS.md", "LICENSES.md"]
    assert "editions/v1.0.md" in expected
    assert check_wheel.required_packaged_files(TABLES) <= set(expected)
    assert not any("raw" in Path(rel).parts for rel in expected)


def _fake_tables(root: Path) -> None:
    """A tiny tables root: one table listed by VERSIONS.md and v1.0.md."""
    import hashlib

    (root / "editions").mkdir(parents=True)
    (root / "a.tsv").write_bytes(b"x\ty\n")
    sha = hashlib.sha256(b"x\ty\n").hexdigest()
    manifest = f"# t\n\n## Processed tables\n\n- a.tsv: {sha}\n".encode()
    (root / "VERSIONS.md").write_bytes(manifest)
    (root / "editions" / "v1.0.md").write_bytes(manifest)
    (root / "LICENSES.md").write_bytes(b"licenses\n")
    (root / "raw").mkdir()
    (root / "raw" / "b.tsv").write_bytes(b"raw\n")


def _fake_wheel(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("keypath/__init__.py", b"")
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def test_wheel_check_catches_raw_missing_extra_and_changed_files(tmp_path: Path) -> None:
    """scripts/check_wheel.py's contents check, on synthetic wheels (runs
    everywhere, with or without a wheel builder)."""
    root = tmp_path / "tables"
    _fake_tables(root)
    good = {
        f"keypath/_tables/{rel}": (root / rel).read_bytes()
        for rel in check_wheel.expected_packaged_files(root)
    }
    assert sorted(good) == [
        "keypath/_tables/LICENSES.md", "keypath/_tables/VERSIONS.md",
        "keypath/_tables/a.tsv", "keypath/_tables/editions/v1.0.md",
    ]
    assert check_wheel.wheel_problems(_fake_wheel(tmp_path / "ok.whl", good), root) == []

    raw = dict(good, **{"keypath/_tables/raw/b.tsv": b"raw\n"})
    problems = check_wheel.wheel_problems(_fake_wheel(tmp_path / "raw.whl", raw), root)
    assert any("raw/ paths" in p for p in problems)
    assert any("unexpected" in p and "raw/b.tsv" in p for p in problems)

    missing = {k: v for k, v in good.items() if not k.endswith("a.tsv")}
    problems = check_wheel.wheel_problems(_fake_wheel(tmp_path / "miss.whl", missing), root)
    assert any("missing" in p and "a.tsv" in p for p in problems)
    assert any("edition tables" in p and "a.tsv" in p for p in problems)

    changed = dict(good, **{"keypath/_tables/a.tsv": b"x\tz\n"})
    problems = check_wheel.wheel_problems(_fake_wheel(tmp_path / "chg.whl", changed), root)
    assert problems == ["keypath/_tables/a.tsv differs from tables/a.tsv"]


# ------------------------------------------------------------- licenses (DAT-6)

# The license of every table source (tables/LICENSES.md's table) -> its
# full text, shipped in the wheel's .dist-info/licenses/.
TABLE_LICENSE_TEXTS = {
    "LGPL-2.1-or-later": "LICENSES/LGPL-2.1-or-later.txt",
    "CC BY-SA 4.0": "LICENSES/CC-BY-SA-4.0.txt",
    "GPL-2.0-or-later": "LICENSES/GPL-2.0-or-later.txt",
    "MIT": "LICENSE",
    "BSD-3-Clause": "LICENSES/BSD-3-Clause.txt",
    "LGPL-2.0-or-later": "LICENSES/LGPL-2.0-or-later.txt",
    "CC BY-SA 3.0": "LICENSES/CC-BY-SA-3.0.txt",
    "Unicode License V3": "LICENSES/Unicode-3.0.txt",
}


def test_every_table_license_has_its_full_text() -> None:
    """The wheel ships GPL, LGPL and CC BY-SA tables: their license texts
    ship with them, named by pyproject's license-files and in its SPDX
    `license` expression, exactly these."""
    licenses_md = (TABLES / "LICENSES.md").read_text(encoding="utf-8")
    rows = [line for line in licenses_md.splitlines() if line.startswith("| `")]
    named = {name for name in TABLE_LICENSE_TEXTS if any(name in row for row in rows)}
    assert named == set(TABLE_LICENSE_TEXTS)
    for text in TABLE_LICENSE_TEXTS.values():
        assert (ROOT / text).is_file() and (ROOT / text).stat().st_size > 1000, text
    assert check_wheel.expected_license_files(ROOT) == sorted(
        set(TABLE_LICENSE_TEXTS.values()), key=lambda rel: (rel != "LICENSE", rel))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license-files"] == ["LICENSE", "LICENSES/*.txt"]
    spdx = project["license"].split(" AND ")
    assert sorted("LICENSE" if s == "MIT" else f"LICENSES/{s}.txt" for s in spdx) == sorted(
        TABLE_LICENSE_TEXTS.values())
    # the hanja.txt notice is the one tables/LICENSES.md quotes (its condition 2)
    assert (ROOT / "LICENSES" / "BSD-3-Clause.txt").read_text(encoding="utf-8") in licenses_md


def test_wheel_check_catches_missing_and_changed_license_texts(tmp_path: Path) -> None:
    """scripts/check_wheel.py's license check, on synthetic wheels."""
    info = "keypath-0.0.0.dist-info"
    texts = check_wheel.expected_license_files(ROOT)
    metadata = ("Metadata-Version: 2.4\nName: keypath\nLicense-Expression: "
                + project_license() + "\n" + "".join(f"License-File: {t}\n" for t in texts)
                + "\nlong description: License-File: nothing\n")
    good = {f"{info}/licenses/{t}": (ROOT / t).read_bytes() for t in texts}
    good[f"{info}/METADATA"] = metadata.encode("utf-8")
    assert check_wheel.license_problems(_fake_wheel(tmp_path / "ok.whl", good), ROOT) == []

    gpl = "LICENSES/GPL-2.0-or-later.txt"
    missing = {k: v for k, v in good.items() if not k.endswith(gpl)}
    problems = check_wheel.license_problems(_fake_wheel(tmp_path / "miss.whl", missing), ROOT)
    assert problems == [f"license text {gpl} missing from {info}/licenses/"]

    changed = dict(good, **{f"{info}/licenses/LICENSE": b"MIT\n"})
    problems = check_wheel.license_problems(_fake_wheel(tmp_path / "chg.whl", changed), ROOT)
    assert problems == [f"{info}/licenses/LICENSE differs from LICENSE"]

    unlisted = dict(good, **{f"{info}/METADATA": metadata.replace(
        f"License-File: {gpl}\n", "").replace(" AND CC-BY-SA-3.0", " AND GPL-3.0-only")
        .encode("utf-8")})
    problems = check_wheel.license_problems(_fake_wheel(tmp_path / "meta.whl", unlisted), ROOT)
    assert problems == [
        f"METADATA has no License-File line for ['{gpl}']",
        "License-Expression names GPL-3.0-only, whose text LICENSES/GPL-3.0-only.txt is "
        "not shipped",
    ]
    bare = {k: v for k, v in good.items() if not k.endswith("METADATA")}
    assert check_wheel.license_problems(_fake_wheel(tmp_path / "bare.whl", bare), ROOT) == [
        f"{info}/METADATA missing from the wheel"]


def project_license() -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    license_expression: str = project["license"]
    return license_expression


# ------------------------------------------------------------- the wheel itself

def _offline_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("KEYPATH_TABLES", "PYTHONPATH")}
    env["UV_OFFLINE"] = "1"
    env["PIP_NO_INDEX"] = "1"
    return env


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, cwd=cwd, env=_offline_env(), capture_output=True, text=True, check=False
    )


def _offline_skip_reason(proc: subprocess.CompletedProcess[str]) -> str | None:
    """uv's message when build requirements are not in its cache offline."""
    text = proc.stdout + proc.stderr
    markers = ("network was disabled", "network connectivity is disabled",
               "not found in the cache")
    if any(m in text.lower() for m in markers):
        return f"offline build requirements unavailable: {text.strip().splitlines()[-1]}"
    return None


def _have_build_no_isolation() -> bool:
    if importlib.util.find_spec("build") is None:
        return False
    try:
        from importlib.metadata import version

        major = int(version("setuptools").split(".")[0])
    except Exception:
        return False
    return major >= 77  # PEP 639 license metadata (pyproject build-system)


def _build(out: Path) -> Path:
    """Build sdist + wheel (wheel from the sdist, so no stale build/ in the
    checkout can leak into it) offline; skip if no offline builder."""
    uv = shutil.which("uv")
    if uv is not None:
        cmd = [uv, "build", "--offline", "--python", sys.executable, "--out-dir", str(out)]
        proc = _run([*cmd, str(ROOT)], ROOT)
    elif _have_build_no_isolation():
        cmd = [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(out)]
        proc = _run([*cmd, str(ROOT)], ROOT)
    else:
        pytest.skip("no offline wheel builder (needs uv, or build + setuptools>=77)")
    if proc.returncode != 0:
        reason = _offline_skip_reason(proc)
        if reason is not None and uv is not None:
            pytest.skip(reason)
        pytest.fail(f"wheel build failed:\n{proc.stdout}\n{proc.stderr}")
    wheels = sorted(out.glob("keypath-*.whl"))
    assert len(wheels) == 1, wheels
    return wheels[0]


def _install(wheel: Path, venv: Path) -> None:
    uv = shutil.which("uv")
    if uv is not None:
        steps = [
            [uv, "venv", "--offline", "--python", sys.executable, str(venv)],
            [uv, "pip", "install", "--offline", "--no-deps",
             "--python", str(venv / "bin" / "python"), str(wheel)],
        ]
    else:
        steps = [
            [sys.executable, "-m", "venv", str(venv)],
            [str(venv / "bin" / "python"), "-m", "pip", "install", "--no-index",
             "--no-deps", str(wheel)],
        ]
    for cmd in steps:
        proc = _run(cmd, venv.parent)
        assert proc.returncode == 0, f"{cmd}:\n{proc.stdout}\n{proc.stderr}"


@pytest.mark.skipif(os.name == "nt", reason="venv layout checks are POSIX-only")
def test_wheel_contents_and_installed_smoke(tmp_path_factory: pytest.TempPathFactory) -> None:
    work = tmp_path_factory.mktemp("wheel")
    wheel = _build(work / "dist")
    sdists = sorted((work / "dist").glob("keypath-*.tar.gz"))
    assert len(sdists) == 1
    assert check_wheel.sdist_problems(sdists[0]) == []
    assert check_wheel.wheel_problems(wheel, TABLES) == []
    assert check_wheel.license_problems(wheel, ROOT) == []
    venv = work / "venv"
    _install(wheel, venv)
    assert check_wheel.install_problems(venv, ROOT) == []
