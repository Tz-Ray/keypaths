"""Editions: frozen table manifests and the decoder's table check
(docs/07 §1.3-§1.6).

An *edition* is one manifest.  The current manifest is `VERSIONS.md` (the
one encode mints against); every release's manifest is frozen
byte-identically as `editions/v<major>.<minor>.md`.  Both live under the
single root `tables_dir()`, as do the tables they list.

A key's `tables_sha256` is accepted iff it is the sha256 of `VERSIONS.md`
or of an edition file.  `verify_edition` then checks every table the
manifest lists against its recorded sha256 (§1.5(a)); `require_listed`
lets decode refuse a key whose surfaces/hops read a table that edition
does not list (§1.5(b)).  Encode applies the same listing rule to
`current_manifest()`, the edition it stamps into every new key.

Manifest grammar (§1.4), implemented exactly by `parse_manifest`: UTF-8,
LF line endings; the table list is the lines after the line
`## Processed tables` up to the next line starting `## ` or EOF, where
`- <file>.tsv: <sha256>` is an entry, a line starting with two spaces is a
note, an empty line is ignored, and anything else makes the manifest
invalid (as does a missing section, zero entries or a duplicate file).
"""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Iterable, Mapping

from keypath.errors import KeyValidationError, TableMismatchError
from keypath.tables import table_path, tables_dir

CURRENT_MANIFEST = "VERSIONS.md"
EDITIONS_DIR = "editions"
# Match with .fullmatch(): `$` would also accept a trailing newline.
EDITION_FILE = re.compile(r"v([0-9]+)\.([0-9]+)\.md")
SECTION_HEADING = "## Processed tables"
_ENTRY = re.compile(r"- ([A-Za-z0-9_.-]+\.tsv): ([0-9a-f]{64})")


@dataclass(frozen=True)
class Manifest:
    """One parsed edition manifest."""

    name: str                   # root-relative: "VERSIONS.md" or "editions/v1.0.md"
    sha256: str                 # sha256 of the manifest file's bytes
    tables: Mapping[str, str]   # table file -> recorded sha256, manifest order


def parse_manifest(data: bytes, name: str) -> Mapping[str, str]:
    """Parse a manifest's `## Processed tables` list (§1.4).

    Returns table file -> sha256 in manifest order.  Any violation raises
    TableMismatchError naming the manifest.
    """

    def invalid(why: str) -> TableMismatchError:
        return TableMismatchError(f"manifest {name} is invalid: {why}")

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise invalid(f"not UTF-8 ({exc.reason} at byte {exc.start})") from None
    if "\r" in text:
        raise invalid("line endings must be LF (found a CR)")
    lines = text.split("\n")
    starts = [i for i, line in enumerate(lines) if line == SECTION_HEADING]
    if not starts:
        raise invalid(f"missing the '{SECTION_HEADING}' section")
    if len(starts) > 1:
        raise invalid(f"more than one '{SECTION_HEADING}' section")
    entries: dict[str, str] = {}
    for i in range(starts[0] + 1, len(lines)):
        line = lines[i]
        if line.startswith("## "):
            break
        if line == "" or line.startswith("  "):
            continue  # blank line / note
        match = _ENTRY.fullmatch(line)
        if match is None:
            raise invalid(f"line {i + 1} is not an entry, note or blank line: {line!r}")
        file, sha = match.groups()
        if file in entries:
            raise invalid(f"duplicate entry for {file} (line {i + 1})")
        entries[file] = sha
    if not entries:
        raise invalid(f"no table entries in '{SECTION_HEADING}'")
    return MappingProxyType(entries)


def manifest_files(root: Path | None = None) -> list[tuple[str, Path]]:
    """Every manifest under `root`: VERSIONS.md (if present) first, then the
    edition files in (major, minor) order.  Nothing else in editions/ is an
    edition: not other names, not directories."""
    root = tables_dir() if root is None else root
    out: list[tuple[str, Path]] = []
    current = root / CURRENT_MANIFEST
    if current.is_file():
        out.append((CURRENT_MANIFEST, current))
    ed = root / EDITIONS_DIR
    found: list[tuple[int, int, str]] = []
    if ed.is_dir():
        for entry in ed.iterdir():
            match = EDITION_FILE.fullmatch(entry.name)
            if match and entry.is_file():
                found.append((int(match.group(1)), int(match.group(2)), entry.name))
    for _major, _minor, file in sorted(found):
        out.append((f"{EDITIONS_DIR}/{file}", ed / file))
    return out


def known_editions(root: Path | None = None) -> dict[str, tuple[str, ...]]:
    """sha256 -> the manifest names with those exact bytes."""
    known: dict[str, list[str]] = {}
    for name, path in manifest_files(root):
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        known.setdefault(sha, []).append(name)
    return {sha: tuple(names) for sha, names in known.items()}


def edition_manifest(sha: str, root: Path | None = None) -> Manifest:
    """The manifest whose bytes hash to `sha` (VERSIONS.md preferred when an
    edition file has the same bytes).  Unknown sha -> TableMismatchError."""
    root = tables_dir() if root is None else root
    for name, path in manifest_files(root):
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == sha:
            return Manifest(name=name, sha256=sha, tables=parse_manifest(data, name))
    raise TableMismatchError(
        f"key tables_sha256 {sha[:12]}… is not a known edition: it is neither "
        f"{CURRENT_MANIFEST} nor any {EDITIONS_DIR}/v<major>.<minor>.md under {root}"
    )


def current_manifest(root: Path | None = None) -> Manifest:
    """The edition encode mints against (§1.3): VERSIONS.md, read once.  Its
    sha256 is the `tables_sha256` encode stamps, and encode holds each new
    segment to its table list (§1.5(b)), so it never mints a key that its
    own decoder refuses."""
    root = tables_dir() if root is None else root
    data = (root / CURRENT_MANIFEST).read_bytes()
    return Manifest(
        name=CURRENT_MANIFEST,
        sha256=hashlib.sha256(data).hexdigest(),
        tables=parse_manifest(data, CURRENT_MANIFEST),
    )


def edition_tables(sha: str, root: Path | None = None) -> frozenset[str]:
    """The table files an edition lists (for §1.5(b) declarations)."""
    return frozenset(edition_manifest(sha, root).tables)


# §1.6: verification is cached per process only under
# (resolved path, size, mtime_ns, expected sha256); only successes are cached.
_VERIFIED: set[tuple[str, int, int, str]] = set()


def verify_table(file: str, expected: str, manifest: str, root: Path | None = None) -> None:
    """Check one table's bytes against its recorded sha256; a missing or
    mismatching table raises TableMismatchError naming it."""
    if root is None:
        root = tables_dir()
        resolved = table_path(file)  # the very path the loaders read
    else:
        resolved = os.path.realpath(root / file)
    try:
        with open(resolved, "rb") as fh:
            st = os.fstat(fh.fileno())
            cache_key = (resolved, st.st_size, st.st_mtime_ns, expected)
            if cache_key in _VERIFIED:
                return
            digest = hashlib.sha256()
            for block in iter(lambda: fh.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise TableMismatchError(
            f"table {file} listed in {manifest} is unreadable under {root}: "
            f"{exc.strerror or exc}"
        ) from None
    actual = digest.hexdigest()
    if actual != expected:
        raise TableMismatchError(
            f"table {file} does not match edition {manifest}: sha256 "
            f"{actual[:12]}… != recorded {expected[:12]}…"
        )
    _VERIFIED.add(cache_key)


def verify_edition(sha: str, root: Path | None = None) -> Manifest:
    """§1.5(a): accept `sha` iff it names a known manifest, then verify
    every table that manifest lists.  Returns the manifest."""
    manifest = edition_manifest(sha, root)
    for file, expected in manifest.tables.items():
        verify_table(file, expected, manifest.name, root)
    return manifest


def require_listed(manifest: Manifest, owner: str, files: Iterable[str]) -> None:
    """§1.5(b): every table `owner` (a surface or hop) reads must be listed
    in the key's edition, else KeyValidationError naming both."""
    for file in files:
        if file not in manifest.tables:
            raise KeyValidationError(
                f"{owner} reads table {file}, which edition {manifest.name} "
                "does not list"
            )
