#!/usr/bin/env python3
"""Check a built KeyPath wheel and a fresh install of it (docs/07 §9).

    python scripts/check_wheel.py WHEEL [--venv DIR]

**Contents** (always).  The wheel maps tables/ to keypath/_tables/ with
exactly VERSIONS.md, LICENSES.md, every tables/*.tsv and every
tables/editions/*.md, byte-identical to this checkout's.  That set must
include every table listed in VERSIONS.md and in every edition, plus
editions/v1.0.md, and no path in the wheel may have a `raw` component.

**Licenses** (always).  The wheel's .dist-info carries, under licenses/,
this checkout's LICENSE and every LICENSES/*.txt byte-identically, each
named by a `License-File:` line of its METADATA, and a `License-Expression:`
whose every license has its text there: MIT is LICENSE, any other id
LICENSES/<id>.txt (the tables ship under their sources' licenses,
tables/LICENSES.md).

**Install** (with --venv, a fresh venv the wheel is installed in).  Every
command runs from a temporary directory outside the repo, with
KEYPATH_TABLES and PYTHONPATH unset:
- the installed package resolves its tables root to its own
  keypath/_tables/;
- `keypath encode --source-lang zh --out k.json 你好` prints `su3cl3`
  first;
- `keypath encode --source-lang zh --layout zh_cangjie --out k-cj.json 明`
  prints `ab` first (docs/10 §9.6: at v3.0 the wheel job encodes 明 on
  zh_cangjie from outside the repo, so the Unihan-derived table ships);
- for every shipped challenge (puzzles/*/), `keypath decode --key key.json
  --ciphertext-file ciphertext.txt`, both copied into the temp directory,
  prints exactly its plaintext;
- `keypath trace --json` of challenge-01 prints exactly
  tests/golden/trace/challenge-01.json (docs/10 §8.6: `keypath.trace`
  runs from a non-editable install).

Exit 0 when everything holds, else 1 with each problem printed.  Stdlib
only.  It reads this checkout for the expected tables and the challenges,
and needs no network.  CI's `wheel` job and tests/test_packaging.py run it.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from keypath.editions import manifest_files, parse_manifest  # noqa: E402

PACKAGED_PREFIX = "keypath/_tables/"


def expected_packaged_files(tables: Path) -> list[str]:
    """What §9 ships under keypath/_tables/, as root-relative POSIX paths."""
    tsv = sorted(p.name for p in tables.glob("*.tsv") if p.is_file())
    editions = sorted(
        f"editions/{p.name}" for p in (tables / "editions").glob("*.md") if p.is_file()
    )
    return ["VERSIONS.md", "LICENSES.md", *tsv, *editions]


def required_packaged_files(tables: Path) -> set[str]:
    """Every table listed in VERSIONS.md or in any edition, every manifest
    itself, and editions/v1.0.md."""
    required = {"editions/v1.0.md"}
    for name, path in manifest_files(tables):
        required.add(name)
        required.update(parse_manifest(path.read_bytes(), name))
    return required


def _raw_paths(names: list[str]) -> list[str]:
    return [n for n in names if "raw" in PurePosixPath(n).parts]


def wheel_problems(wheel: Path, tables: Path) -> list[str]:
    problems: list[str] = []
    with zipfile.ZipFile(wheel) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        packaged = {n[len(PACKAGED_PREFIX):]: n for n in names if n.startswith(PACKAGED_PREFIX)}
        expected = expected_packaged_files(tables)
        missing = sorted(set(expected) - packaged.keys())
        unexpected = sorted(packaged.keys() - set(expected))
        if missing:
            problems.append(f"missing from {PACKAGED_PREFIX}: {missing}")
        if unexpected:
            problems.append(f"unexpected under {PACKAGED_PREFIX}: {unexpected}")
        absent = sorted(required_packaged_files(tables) - packaged.keys())
        if absent:
            problems.append(f"edition tables/manifests not in the wheel: {absent}")
        for rel in expected:
            if rel in packaged and zf.read(packaged[rel]) != (tables / rel).read_bytes():
                problems.append(f"{PACKAGED_PREFIX}{rel} differs from tables/{rel}")
        raw = _raw_paths(names)
        if raw:
            problems.append(f"raw/ paths in the wheel: {raw[:5]}")
        if "keypath/__init__.py" not in names:
            problems.append("keypath/__init__.py missing from the wheel")
    return problems


def expected_license_files(repo: Path) -> list[str]:
    """The license texts the wheel's .dist-info/licenses/ carries, as
    repo-relative POSIX paths (pyproject.toml `license-files`)."""
    texts = sorted(f"LICENSES/{p.name}" for p in (repo / "LICENSES").glob("*.txt") if p.is_file())
    return ["LICENSE", *texts]


def license_problems(wheel: Path, repo: Path) -> list[str]:
    problems: list[str] = []
    with zipfile.ZipFile(wheel) as zf:
        names = set(zf.namelist())
        dist_infos = sorted({n.split("/", 1)[0] for n in names
                             if n.split("/", 1)[0].endswith(".dist-info")})
        if len(dist_infos) != 1:
            return [f"expected one .dist-info directory in the wheel, found {dist_infos}"]
        info = dist_infos[0]
        expected = expected_license_files(repo)
        for rel in expected:
            name = f"{info}/licenses/{rel}"
            if name not in names:
                problems.append(f"license text {rel} missing from {info}/licenses/")
            elif zf.read(name) != (repo / rel).read_bytes():
                problems.append(f"{name} differs from {rel}")
        if f"{info}/METADATA" not in names:
            return [*problems, f"{info}/METADATA missing from the wheel"]
        metadata = zf.read(f"{info}/METADATA").decode("utf-8").split("\n\n", 1)[0]
        fields = [line.partition(": ") for line in metadata.splitlines()]
        listed = [value for field, _, value in fields if field == "License-File"]
        unlisted = [rel for rel in expected if rel not in listed]
        if unlisted:
            problems.append(f"METADATA has no License-File line for {unlisted}")
        expressions = [value for field, _, value in fields if field == "License-Expression"]
        if len(expressions) != 1:
            return [*problems, f"METADATA has {len(expressions)} License-Expression lines, not 1"]
        for spdx in expressions[0].split(" AND "):
            text = "LICENSE" if spdx == "MIT" else f"LICENSES/{spdx}.txt"
            if text not in expected:
                problems.append(f"License-Expression names {spdx}, whose text {text} is "
                                "not shipped")
    return problems


def sdist_problems(sdist: Path) -> list[str]:
    """No raw/ path in an sdist either (the wheel test builds the wheel
    from its sdist)."""
    with tarfile.open(sdist) as tf:
        names = [m.name for m in tf.getmembers()]
    raw = _raw_paths(names)
    return [f"raw/ paths in the sdist: {raw[:5]}"] if raw else []


def _outside_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("KEYPATH_TABLES", "PYTHONPATH")}
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, cwd=cwd, env=_outside_env(), capture_output=True, check=False)
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def install_problems(venv: Path, repo: Path) -> list[str]:
    problems: list[str] = []
    bindir = venv / "bin"
    python, keypath = bindir / "python", bindir / "keypath"
    with tempfile.TemporaryDirectory(prefix="keypath-wheel-") as tmp:
        work = Path(tmp)

        code = (
            "import keypath, keypath.tables as t; "
            "print(t.tables_dir()); print(keypath.__file__)"
        )
        rc, out, err = _run([str(python), "-c", code], work)
        if rc != 0:
            return [f"importing the installed keypath failed: {err.strip()}"]
        lines = out.splitlines()
        if len(lines) != 2:
            return [f"unexpected output from the installed keypath: {out!r}"]
        root, init = Path(lines[0]), Path(lines[1])
        if root != init.parent / "_tables":
            problems.append(f"installed tables_dir() is {root}, not the packaged _tables/")
        elif repo.resolve() in init.resolve().parents:
            problems.append(f"imported keypath from the checkout ({init}), not the venv")
        else:
            print(f"ok: tables root {root}")

        rc, out, err = _run(
            [str(keypath), "encode", "--source-lang", "zh", "--out", "k.json", "你好"], work
        )
        first = out.splitlines()[0] if out else ""
        if rc != 0 or first != "su3cl3":
            problems.append(f"encode 你好: exit {rc}, first line {first!r}, stderr {err.strip()!r}")
        else:
            print("ok: encode 你好 -> su3cl3")

        rc, out, err = _run(
            [str(keypath), "encode", "--source-lang", "zh", "--layout", "zh_cangjie",
             "--out", "k-cj.json", "明"], work
        )
        first = out.splitlines()[0] if out else ""
        if rc != 0 or first != "ab":
            problems.append(
                f"encode 明 on zh_cangjie: exit {rc}, first line {first!r}, stderr {err.strip()!r}"
            )
        else:
            print("ok: encode 明 on zh_cangjie -> ab")

        challenges = sorted(p.parent for p in repo.glob("puzzles/*/key.json"))
        if not challenges:
            problems.append(f"no shipped challenges under {repo / 'puzzles'}")
        for challenge in challenges:
            dest = work / challenge.name
            dest.mkdir()
            for file in ("key.json", "ciphertext.txt"):
                shutil.copyfile(challenge / file, dest / file)
            plaintext = (challenge / "plaintext.txt").read_text(encoding="utf-8")
            rc, out, err = _run(
                [str(keypath), "decode", "--key", str(dest / "key.json"),
                 "--ciphertext-file", str(dest / "ciphertext.txt")],
                work,
            )
            if rc != 0 or out != plaintext + "\n":
                problems.append(
                    f"decode {challenge.name}: exit {rc}, got {out!r}, want "
                    f"{plaintext + chr(10)!r}, stderr {err.strip()!r}"
                )
            else:
                print(f"ok: decode {challenge.name} -> {plaintext}")

        golden = repo / "tests" / "golden" / "trace" / "challenge-01.json"
        dest = work / "challenge-01"
        if not dest.is_dir():
            problems.append("challenge-01 is not among the shipped challenges")
        else:
            rc, out, err = _run(
                [str(keypath), "trace", "--json", "--key", str(dest / "key.json"),
                 "--ciphertext-file", str(dest / "ciphertext.txt")],
                work,
            )
            if rc != 0 or out != golden.read_text(encoding="utf-8"):
                problems.append(
                    f"trace challenge-01: exit {rc}, stdout differs from {golden.name}: "
                    f"{out[:200]!r}, stderr {err.strip()!r}"
                )
            else:
                print("ok: trace challenge-01 -> tests/golden/trace/challenge-01.json")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--venv", type=Path, help="a fresh venv the wheel is installed in")
    parser.add_argument("--tables-dir", type=Path, default=ROOT / "tables",
                        help="the tables the wheel must carry (default: this checkout's)")
    args = parser.parse_args(argv)

    problems = wheel_problems(args.wheel, args.tables_dir) + license_problems(args.wheel, ROOT)
    with zipfile.ZipFile(args.wheel) as zf:
        count = sum(1 for n in zf.namelist() if n.startswith(PACKAGED_PREFIX))
    print(f"wheel: {args.wheel.name}, {args.wheel.stat().st_size} bytes, "
          f"{count} files under {PACKAGED_PREFIX}")
    if args.venv is not None:
        problems += install_problems(args.venv, ROOT)
    for problem in problems:
        print(f"FAIL: {problem}", file=sys.stderr)
    if not problems:
        print("ok: wheel contents" + (" and installed smoke checks" if args.venv else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
