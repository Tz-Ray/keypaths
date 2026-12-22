#!/usr/bin/env python3
"""Fetch pinned raw data sources into tables/raw/ (gitignored).

Each source is pinned (commit hash / release tag / dated snapshot) so the
processed tables in tables/ are re-derivable byte-for-byte via
scripts/build_tables.py.  Network is used ONLY here; encode/decode and the
test suite run fully offline from the committed tables.

Usage:  python scripts/fetch_raw.py [source ...]   (default: all)
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import json
import lzma
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "tables" / "raw"


@dataclass(frozen=True)
class GitSource:
    name: str
    url: str
    commit: str

    def fetch(self) -> None:
        dest = RAW / self.name
        if dest.exists():
            head = subprocess.run(
                ["git", "-C", str(dest), "rev-parse", "HEAD"],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
            if head == self.commit:
                print(f"[ok] {self.name} already at {self.commit[:12]}")
                return
            print(f"[!] {self.name} at {head[:12]}, want {self.commit[:12]}; refetching")
            subprocess.run(["rm", "-rf", str(dest)], check=True)
        RAW.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", self.url, str(dest)], check=True)
        subprocess.run(["git", "-C", str(dest), "checkout", "--quiet", self.commit], check=True)
        print(f"[ok] {self.name} cloned at {self.commit[:12]}")


@dataclass(frozen=True)
class ZipSource:
    """A dated-snapshot zip (no upstream pinning available).

    CC-CEDICT is regenerated daily upstream; the committed processed table
    plus the sha256 recorded in tables/VERSIONS.md are the pin. Re-running
    this fetch gets a NEWER snapshot — only rebuild tables deliberately.
    """

    name: str
    url: str
    member: str

    def fetch(self) -> None:
        dest = RAW / self.member
        if dest.exists():
            print(f"[ok] {self.name}: {self.member} already present "
                  "(dated snapshot; delete it to force a newer one)")
            return
        RAW.mkdir(parents=True, exist_ok=True)
        zip_path = RAW / f"{self.name}.zip"
        print(f"[..] downloading {self.url}")
        urllib.request.urlretrieve(self.url, zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extract(self.member, RAW)
        print(f"[ok] {self.name} -> {dest}")


@dataclass(frozen=True)
class UrlSource:
    """A single file at a commit-pinned raw URL."""

    name: str
    url: str
    filename: str

    def fetch(self) -> None:
        dest = RAW / self.filename
        if dest.exists():
            print(f"[ok] {self.name}: {self.filename} already present")
            return
        RAW.mkdir(parents=True, exist_ok=True)
        print(f"[..] downloading {self.url}")
        urllib.request.urlretrieve(self.url, dest)
        print(f"[ok] {self.name} -> {dest}")


class FetchError(Exception):
    """Every rung of a pinned source's download ladder failed."""


def _download(url: str) -> bytes:
    """GET `url` (the only network access in the project; tests replace it)."""
    with urllib.request.urlopen(url, timeout=300) as response:  # noqa: S310 (pinned https URLs)
        return response.read()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_atomically(dest: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class RungFailed(Exception):
    """One rung's download arrived but failed a check (a sha, a published
    checksum); the ladder moves on to the next rung."""


# What a download rung may fail with: network errors (OSError, URLError), a
# truncated or garbled HTTP response (http.client.HTTPException:
# IncompleteRead, BadStatusLine, LineTooLong, …), a broken tarball
# (TarError, a missing member's KeyError, EOFError, zlib.error for gzip,
# lzma.LZMAError for xz) and a failed check (RungFailed).
_RUNG_FAILURES: tuple[type[BaseException], ...] = (
    OSError, urllib.error.URLError, http.client.HTTPException,
    tarfile.TarError, KeyError, EOFError, zlib.error, lzma.LZMAError, RungFailed,
)


@dataclass(frozen=True)
class PinnedGitHubFile:
    """One file of a GitHub repository at a pinned commit, verified against
    its pinned sha256 before it is written (docs/07 §7, "Data ladders").

    Ladder: the raw URL at the commit, then the same commit's codeload
    tarball (the same file inside it, the same sha256).  A download whose
    sha256 differs from the pin is never written.  When both rungs fail,
    `fetch` raises FetchError naming `fallback`, the ladder's last rung,
    which is a build decision, not a download.
    """

    name: str
    repo: str       # "owner/name"
    commit: str
    path: str       # the file's path inside the repository
    filename: str   # destination under tables/raw/
    sha256: str
    fallback: str

    @property
    def raw_url(self) -> str:
        return f"https://raw.githubusercontent.com/{self.repo}/{self.commit}/{self.path}"

    @property
    def tarball_url(self) -> str:
        return f"https://codeload.github.com/{self.repo}/tar.gz/{self.commit}"

    def _from_raw(self) -> bytes:
        return _download(self.raw_url)

    def _from_tarball(self) -> bytes:
        member = f"{self.repo.split('/')[1]}-{self.commit}/{self.path}"
        with tarfile.open(fileobj=io.BytesIO(_download(self.tarball_url)), mode="r:gz") as tar:
            handle = tar.extractfile(member)  # KeyError if absent
            if handle is None:
                raise tarfile.TarError(f"{member} is not a regular file")
            return handle.read()

    def fetch(self, raw: Path | None = None) -> None:
        raw = RAW if raw is None else raw
        dest = raw / self.filename
        if dest.is_file():
            got = _sha256(dest.read_bytes())
            if got == self.sha256:
                print(f"[ok] {self.name}: {self.filename} already present, sha256 pinned")
                return
            print(f"[!] {self.name}: {self.filename} has sha256 {got[:12]}…, not the pin "
                  f"{self.sha256[:12]}…; refetching")
        raw.mkdir(parents=True, exist_ok=True)
        problems: list[str] = []
        for rung, get in (("raw URL", self._from_raw), ("codeload tarball", self._from_tarball)):
            try:
                data = get()
            except _RUNG_FAILURES as exc:
                problems.append(f"{rung}: {exc}")
                continue
            got = _sha256(data)
            if got != self.sha256:
                problems.append(f"{rung}: sha256 {got[:12]}… is not the pin {self.sha256[:12]}…")
                continue
            _write_atomically(dest, data)
            print(f"[ok] {self.name} -> {dest} (via {rung}, sha256 {got[:12]}…)")
            return
        raise FetchError(
            f"{self.name}: every download rung failed ({'; '.join(problems)}); "
            f"next rung: {self.fallback}"
        )


FREEDICT_DATABASE_URL = "https://freedict.org/freedict-database.json"
_SHA512_HEX = frozenset("0123456789abcdef")


def _sha512(data: bytes) -> str:
    return hashlib.sha512(data).hexdigest()


def _database_sha512(database: object, dictionary: str, version: str) -> str | None:
    """The sha512 freedict-database.json publishes for `dictionary`'s src
    release `version`, or None when it does not list that release (it lists
    only each dictionary's newest release, one record per platform)."""
    if not isinstance(database, list):
        return None
    for record in database:
        if not isinstance(record, dict) or record.get("name") != dictionary:
            continue
        releases = record.get("releases")
        for release in releases if isinstance(releases, list) else ():
            if (
                isinstance(release, dict)
                and release.get("platform") == "src"
                and release.get("version") == version
                and isinstance(release.get("checksum"), str)
            ):
                return release["checksum"]
    return None


@dataclass(frozen=True)
class FreedictRelease:
    """One FreeDict release of a dictionary's TEI source tarball, pinned."""

    version: str      # "2025.11.23"
    sha512: str       # the src tarball's sha512, as FreeDict publishes it
    sha256: str       # the src tarball's sha256
    tei_sha256: str   # the extracted <dict>/<dict>.tei's sha256


@dataclass(frozen=True)
class FreedictSource:
    """A FreeDict dictionary's TEI source, from pinned src releases
    (docs/07 §7, "Data ladders").

    Ladder: each release in `releases`, in order, then `fallback` (the last
    rung, a build decision, not a download).  A
    release rung:
      1. finds the sha512 FreeDict publishes for the src tarball: the value in
         freedict-database.json while it lists the release, else the
         release's own `<tarball>.sha512` file (the database lists only each
         dictionary's newest release), and requires it to equal the pin;
      2. downloads the tarball and checks its sha512 and sha256 pins;
      3. extracts `<dict>/<dict>.tei` and checks its sha256 pin.
    Nothing is written unless every check passes.  The first release's TEI
    is written as `filename` (the file scripts/build_tables.py pins); a later
    release's TEI is written as `<dict>-<version>.tei` and logged loudly: it
    is another edition of the dictionary, which the builder never reads
    until its version and pins are recorded (VERSIONS.md).
    """

    name: str
    dictionary: str                       # "rus-eng"
    filename: str                         # the pinned release's TEI under tables/raw/
    releases: tuple[FreedictRelease, ...]
    fallback: str

    @property
    def member(self) -> str:
        return f"{self.dictionary}/{self.dictionary}.tei"

    def tarball_url(self, version: str) -> str:
        return (
            f"https://download.freedict.org/dictionaries/{self.dictionary}/{version}/"
            f"freedict-{self.dictionary}-{version}.src.tar.xz"
        )

    def checksum_url(self, version: str) -> str:
        return self.tarball_url(version) + ".sha512"

    def dest_name(self, index: int) -> str:
        if index == 0:
            return self.filename
        return f"{self.dictionary}-{self.releases[index].version}.tei"

    def _published_sha512(self, release: FreedictRelease, database: object) -> tuple[str, str]:
        """(sha512, where FreeDict publishes it) for the release's tarball."""
        listed = _database_sha512(database, self.dictionary, release.version)
        if listed is not None:
            return listed, "freedict-database.json"
        text = _download(self.checksum_url(release.version)).decode("utf-8", "replace")
        token = text.split()[0] if text.split() else ""
        if len(token) != 128 or not set(token) <= _SHA512_HEX:
            raise RungFailed(f"{self.checksum_url(release.version)} holds no sha512")
        return token, f"freedict-{self.dictionary}-{release.version}.src.tar.xz.sha512"

    def _from_release(self, release: FreedictRelease, database: object) -> tuple[bytes, str]:
        """The release's verified TEI bytes, and where its sha512 is published."""
        published, where = self._published_sha512(release, database)
        if published != release.sha512:
            raise RungFailed(f"{where} publishes sha512 {published[:12]}…, not the pin "
                             f"{release.sha512[:12]}…")
        tarball = _download(self.tarball_url(release.version))
        got = _sha512(tarball)
        if got != release.sha512:
            raise RungFailed(f"tarball sha512 {got[:12]}… is not the pin {release.sha512[:12]}…")
        got = _sha256(tarball)
        if got != release.sha256:
            raise RungFailed(f"tarball sha256 {got[:12]}… is not the pin {release.sha256[:12]}…")
        with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:xz") as tar:
            handle = tar.extractfile(self.member)  # KeyError if absent
            if handle is None:
                raise tarfile.TarError(f"{self.member} is not a regular file")
            tei = handle.read()
        got = _sha256(tei)
        if got != release.tei_sha256:
            raise RungFailed(f"{self.member} sha256 {got[:12]}… is not the pin "
                             f"{release.tei_sha256[:12]}…")
        return tei, where

    def _database(self) -> object:
        """freedict-database.json, parsed; None when unreachable or garbled
        (then each release's `.sha512` file is the published value)."""
        try:
            return json.loads(_download(FREEDICT_DATABASE_URL))
        except (*_RUNG_FAILURES, ValueError) as exc:
            print(f"[..] {self.name}: freedict-database.json unavailable ({exc}); "
                  "using each release's .sha512 file")
            return None

    def fetch(self, raw: Path | None = None) -> None:
        raw = RAW if raw is None else raw
        dest = raw / self.filename
        pinned = self.releases[0]
        if dest.is_file():
            got = _sha256(dest.read_bytes())
            if got == pinned.tei_sha256:
                print(f"[ok] {self.name}: {self.filename} already present, sha256 pinned "
                      f"(release {pinned.version})")
                return
            print(f"[!] {self.name}: {self.filename} has sha256 {got[:12]}…, not the pin "
                  f"{pinned.tei_sha256[:12]}…; refetching")
        raw.mkdir(parents=True, exist_ok=True)
        database = self._database()
        problems: list[str] = []
        for index, release in enumerate(self.releases):
            try:
                tei, where = self._from_release(release, database)
            except _RUNG_FAILURES as exc:
                problems.append(f"release {release.version}: {exc}")
                continue
            out = raw / self.dest_name(index)
            _write_atomically(out, tei)
            if index == 0:
                print(f"[ok] {self.name} -> {out} (release {release.version}; tarball sha512 "
                      f"as published in {where}; {self.member} sha256 {release.tei_sha256[:12]}…)")
            else:
                print(
                    f"[!] {self.name}: fell back to release {release.version} (the pinned "
                    f"release {pinned.version} failed: {'; '.join(problems)}). Wrote {out}; "
                    f"scripts/build_tables.py reads only {self.filename} (release "
                    f"{pinned.version}), so building from this edition means recording its "
                    "version and pins in VERSIONS.md "
                    "(docs/07 §7, 'Data ladders')."
                )
            return
        raise FetchError(
            f"{self.name}: every download rung failed ({'; '.join(problems)}); "
            f"next rung: {self.fallback}"
        )


UNIHAN_URL = "https://www.unicode.org/Public/{version}/ucd/Unihan.zip"


@dataclass(frozen=True)
class UnihanRelease:
    """One Unihan.zip release, pinned by size and sha256 (docs/10 §9.1)."""

    version: str   # "18.0.0"
    size: int      # bytes
    sha256: str


@dataclass(frozen=True)
class UnihanField:
    """The extracted lines of one Unihan field: every data line of `member`
    that matches ^U\\+[0-9A-F]{4,6}<TAB><field><TAB>, in file order, each
    LF-terminated (the header comment line `#<TAB><field>` is not a data
    line).  Pinned by line count and sha256; written as `filename`."""

    field: str      # "kCangjie"
    member: str     # "Unihan_DictionaryLikeData.txt"
    filename: str   # "unihan-kCangjie.txt" under tables/raw/
    lines: int
    sha256: str

    def extract(self, text: str) -> bytes:
        pattern = re.compile(rf"U\+[0-9A-F]{{4,6}}\t{re.escape(self.field)}\t")
        return "".join(
            line + "\n" for line in text.split("\n") if pattern.match(line)
        ).encode("utf-8")


# A broken zip (a truncated or garbled body that urllib did not notice) or a
# member that is not UTF-8 is a failed rung like any other.
_UNIHAN_FAILURES: tuple[type[BaseException], ...] = (
    *_RUNG_FAILURES, zipfile.BadZipFile, UnicodeDecodeError,
)


@dataclass(frozen=True)
class UnihanSource:
    """Unihan field lines from pinned Unihan.zip releases (docs/10 §9.1).

    Ladder: each release in `releases`, in order (18.0.0, then 17.0.0, whose
    field lines are byte-identical), then `fallback` (the last rung, a build
    decision logged in DECISIONS.md, not a download).  A release rung
    downloads the zip, checks its size and sha256 pins, and extracts every
    field's lines, checking each field's line count before its sha256.
    Nothing is written unless every check of the rung passes; then each
    field's lines are written as its `filename` (the zip itself is not
    kept).  The files are the same bytes whichever rung produced them, so
    the builder reads them the same way; the rung used is logged in
    DECISIONS.md, never in VERSIONS.md.
    """

    name: str
    releases: tuple[UnihanRelease, ...]
    fields: tuple[UnihanField, ...]
    fallback: str

    @staticmethod
    def zip_url(version: str) -> str:
        return UNIHAN_URL.format(version=version)

    def _from_release(self, release: UnihanRelease) -> dict[str, bytes]:
        """filename -> the release's verified field lines."""
        data = _download(self.zip_url(release.version))
        if len(data) != release.size:
            raise RungFailed(f"Unihan.zip is {len(data):,} bytes, not the pinned "
                             f"{release.size:,}")
        got = _sha256(data)
        if got != release.sha256:
            raise RungFailed(f"Unihan.zip sha256 {got[:12]}… is not the pin "
                             f"{release.sha256[:12]}…")
        out: dict[str, bytes] = {}
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for field in self.fields:
                lines = field.extract(archive.read(field.member).decode("utf-8"))  # KeyError if absent
                count = lines.count(b"\n")
                if count != field.lines:  # the count is checked before the hash
                    raise RungFailed(f"{field.member} has {count:,} {field.field} data lines, "
                                     f"not the pinned {field.lines:,}")
                got = _sha256(lines)
                if got != field.sha256:
                    raise RungFailed(f"the {field.field} lines have sha256 {got[:12]}…, not "
                                     f"the pin {field.sha256[:12]}…")
                out[field.filename] = lines
        return out

    def fetch(self, raw: Path | None = None) -> None:
        raw = RAW if raw is None else raw
        present = [
            field for field in self.fields
            if (raw / field.filename).is_file()
            and _sha256((raw / field.filename).read_bytes()) == field.sha256
        ]
        if len(present) == len(self.fields):
            print(f"[ok] {self.name}: {', '.join(f.filename for f in self.fields)} already "
                  "present, sha256 pinned")
            return
        raw.mkdir(parents=True, exist_ok=True)
        pinned = self.releases[0]
        problems: list[str] = []
        for index, release in enumerate(self.releases):
            try:
                files = self._from_release(release)
            except _UNIHAN_FAILURES as exc:
                problems.append(f"release {release.version}: {exc}")
                continue
            for filename, data in files.items():
                _write_atomically(raw / filename, data)
            written = ", ".join(f"{f.filename} ({f.lines:,} lines)" for f in self.fields)
            if index == 0:
                print(f"[ok] {self.name} -> {raw}: {written} (Unihan {release.version}, "
                      f"zip sha256 {release.sha256[:12]}…)")
            else:
                print(
                    f"[!] {self.name}: fell back to Unihan {release.version} (the pinned "
                    f"release {pinned.version} failed: {'; '.join(problems)}). Wrote "
                    f"{written}: the same field lines, so VERSIONS.md and every golden are "
                    "unchanged; note the rung used in the commit message (docs/10 §9.1)."
                )
            return
        raise FetchError(
            f"{self.name}: every download rung failed ({'; '.join(problems)}); "
            f"next rung: {self.fallback}"
        )


SOURCES: dict[
    str, GitSource | ZipSource | UrlSource | PinnedGitHubFile | FreedictSource | UnihanSource
] = {
    "libchewing-data": GitSource(
        name="libchewing-data",
        url="https://github.com/chewing/libchewing-data",
        commit="c44e81aef24b06f1509f19e1be54c99812d0c43f",
    ),
    "cedict": ZipSource(
        name="cedict",
        url="https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip",
        member="cedict_ts.u8",
    ),
    "skk": UrlSource(
        name="skk",
        url=(
            "https://raw.githubusercontent.com/skk-dev/dict/"
            "0a164e6b990c5eb5b59eb7d8789f08865dc2f644/SKK-JISYO.L"
        ),
        filename="SKK-JISYO.L",
    ),
    "jmdict": ZipSource(
        name="jmdict-eng",
        url=(
            "https://github.com/scriptin/jmdict-simplified/releases/download/"
            "3.6.2%2B20260706150322/jmdict-eng-3.6.2%2B20260706150322.json.zip"
        ),
        member="jmdict-eng-3.6.2.json",
    ),
    "freedict-spa-eng": UrlSource(
        name="freedict-spa-eng",
        url=(
            "https://raw.githubusercontent.com/freedict/fd-dictionaries/"
            "5bdceeac8d0dba3298c1bebe734f60d54dad30f7/spa-eng/spa-eng.tei"
        ),
        filename="spa-eng.tei",
    ),
    # M9 (docs/07 §6; ladders in §7): sha256-verified at fetch.
    "hanja": PinnedGitHubFile(
        name="hanja",
        repo="libhangul/libhangul",
        commit="5094421d9586294b2aad09924b9a54e2e6060f06",
        path="data/hanja/hanja.txt",
        filename="hanja.txt",
        sha256="b1004034589f1357daaea3534a6136f6b5ef825afa8779886b20f0b7908bbe3b",
        fallback="none: the ko_hanja goldens depend on this file; defer the hanja "
                 "tables and say so in the commit message",
    ),
    "kengdic": PinnedGitHubFile(
        name="kengdic",
        repo="garfieldnate/kengdic",
        commit="793de2369c9a98b944154eb4695d26854d2de59b",
        path="kengdic.tsv",
        filename="kengdic.tsv",
        sha256="d23236d5676f506514721e605534647ba4735a85bbb76b9e12d1ec067b8cfdb4",
        fallback="`coverage: seed` (docs/06 §8): ship a seed ko<->en lexicon, mark it "
                 "in VERSIONS.md and say so in the commit message",
    ),
    # M10 (docs/07 §7): the TEI source release, sha512 as FreeDict publishes
    # it (freedict-database.json), tarball and TEI sha256 pinned; 2024.10.10
    # is the logged fallback release (its sha512 from its .sha512 file).
    "freedict-rus-eng": FreedictSource(
        name="freedict-rus-eng",
        dictionary="rus-eng",
        filename="rus-eng.tei",
        releases=(
            FreedictRelease(
                version="2025.11.23",
                sha512="9adf7a5eda27ccfa3e496b86b2fd575fc0e4af7ac5626a219d44e4ebfd56280d"
                       "eaf67cefd995ab04e9d7ef415e88f8cf0f9cae3252da6221376fd6d0c39012ba",
                sha256="9ab8e1a00c463f631e510899d20d26738b11af7b8cdddf8e44a396ba8349bfd5",
                tei_sha256="294932498ca0e75420565731c8cdfc0737b49c7714e8108f0db61ccdca318d37",
            ),
            FreedictRelease(
                version="2024.10.10",
                sha512="7420ccd4c417bc277fbe042c7c8b794288b726a58db327a93e6e8e65fe5745a2"
                       "5db289aae1ffabeb3b5ea47f2239aa661f861e5609c75289fed2d271719d25d7",
                sha256="604018a418bde2f6142617c906e2787a3c3acfc74f39cd37108ef5fcd48d65ea",
                tei_sha256="fa20ba6fa9472c54f673f08606d197a8f6a4962a664a07cb12ecf9f0b6757109",
            ),
        ),
        fallback="`coverage: seed` (docs/06 §8): ship a seed ru<->en lexicon, mark it "
                 "in VERSIONS.md and say so in the commit message",
    ),
    # M13 (docs/10 §9.1): kCangjie (zh_cangjie.tsv, M13) and kCantonese
    # (zh_jyutping.tsv, M16).  Never re-derived from `latest`: both fields
    # are Provisional in UAX #38.
    "unihan": UnihanSource(
        name="unihan",
        releases=(
            UnihanRelease(
                version="18.0.0", size=8_340_649,
                sha256="4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e",
            ),
            UnihanRelease(
                version="17.0.0", size=8_518_517,
                sha256="f7a48b2b545acfaa77b2d607ae28747404ce02baefee16396c5d2d7a8ef34b5e",
            ),
        ),
        fields=(
            UnihanField(
                field="kCangjie", member="Unihan_DictionaryLikeData.txt",
                filename="unihan-kCangjie.txt", lines=29_189,
                sha256="fccf1261026d081605dd32c3d5b3fb92d46e76b46952dde822824875a02e0b9a",
            ),
            UnihanField(
                field="kCantonese", member="Unihan_Readings.txt",
                filename="unihan-kCantonese.txt", lines=29_936,
                sha256="87513d07ef4cc8c92513937caa8e0b449e03e76f6d40aaa6ce75a8a881a5dfe6",
            ),
        ),
        fallback="none: defer the shape and Jyutping surfaces (zh_cangjie, zh_quick, "
                 "zh_jyutping) and say so in the commit message (docs/10 §9.1, §10)",
    ),
    # M16 (docs/10 §9.1): libchewing's ETen (ET41) key map, LGPL-2.1-or-later.
    # A cross-check source, never a table input: tables/zh_eten.tsv is
    # authored from docs/10 §4.3, and scripts/build_tables.py compares it
    # with this file only when it is present at its pin (else the check is
    # skipped with a note).  Kept out of git like every raw file.
    "libchewing-et": PinnedGitHubFile(
        name="libchewing-et",
        repo="chewing/libchewing",
        commit="3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf",
        path="src/editor/zhuyin_layout/et.rs",
        filename="libchewing-et.rs",
        sha256="c425bf5a8d432086e29f7c3e7cbb22d962a6a41ba6442c19b586e7a9e154da4d",
        fallback="none needed: a cross-check source only (docs/10 §9.1); without it "
                 "build_tables.py skips the zh_eten et.rs check with a note and the "
                 "authored table stands (note the run in the commit message)",
    ),
    # M16 (docs/10 §5, §9.1): Mozc's macOS JIS kana key table and its
    # dakuten/handakuten compositions, BSD-3-Clause (the repository's
    # LICENSE).  Cross-check sources, never table inputs: tables/ja_kana.tsv
    # is authored from docs/10 §5, and scripts/build_tables.py runs the §5
    # Mozc check only when both files are present at their pins (else it
    # is skipped with a note).  Kept out of git like every raw file.
    "mozc-mac-kana": PinnedGitHubFile(
        name="mozc-mac-kana",
        repo="google/mozc",
        commit="b9c3fcbd6d76b19649ef572324fa9da2559bc18e",
        path="src/data/preedit/mac-kana.tsv",
        filename="mozc-mac-kana.tsv",
        sha256="e0a8535aeef495351deaf45f75806e45b02bf8ec6aa5782189b666ae6689b0fe",
        fallback="none needed: a cross-check source only (docs/10 §9.1); without it "
                 "build_tables.py skips the ja_kana Mozc check with a note and the "
                 "authored table stands (note the run in the commit message)",
    ),
    "mozc-kana": PinnedGitHubFile(
        name="mozc-kana",
        repo="google/mozc",
        commit="b9c3fcbd6d76b19649ef572324fa9da2559bc18e",
        path="src/data/preedit/kana.tsv",
        filename="mozc-kana.tsv",
        sha256="4116a66ff0eecac7f1c9a65e561b5b674828818ac1b304df271e71fcef587892",
        fallback="none needed: a cross-check source only (docs/10 §9.1); without it "
                 "build_tables.py skips the ja_kana Mozc check with a note and the "
                 "authored table stands (note the run in the commit message)",
    ),
    # M17 (docs/10 §7.3, §9.1): the TEI source release, sha512 as FreeDict
    # publishes it (freedict-database.json), tarball and TEI sha256 pinned;
    # 2024.10.10 is the logged fallback release (its sha512 from its .sha512
    # file), as for rus-eng.
    "freedict-ell-eng": FreedictSource(
        name="freedict-ell-eng",
        dictionary="ell-eng",
        filename="ell-eng.tei",
        releases=(
            FreedictRelease(
                version="2025.11.23",
                sha512="61b64a5a89cc32f42ae99d9de14c38b6683fcdacc645aa1693d2f37c5944e49a"
                       "b1a221138442c7fda0369f05c586f45567560dc606786a66dc0be15ab2c70300",
                sha256="3a102b1a72b5b7773dcd3669bc14c3e5d0df04616b525dca96c82d0d79ab17ef",
                tei_sha256="c5476f83b7955755dc161a47c91aa4d6a9053b8781c9f3ffa3ec25435676d673",
            ),
            FreedictRelease(
                version="2024.10.10",
                sha512="66e3cb3e5fbabc6d77579f20ee750b05820a847aa79d92c8bba764d31aab731e"
                       "d474b5d4a7eeacdb67bf7f4c6a0ca0ae925c705cca7db6cdf03834111201ce1e",
                sha256="77e74a01b8af33e1b13966175195ec5f4151aad4dccf41caf0904e7c85f4432d",
                tei_sha256="48d3e51c5e41d2cd4b8f952b29b3bb2cce17644919129ed301be520f684337ab",
            ),
        ),
        fallback="`coverage: seed` (docs/06 §8, docs/10 §9.1): ship a seed el<->en "
                 "lexicon, mark it in VERSIONS.md and say so in the commit message",
    ),
    # M17 (docs/10 §7.2, §9.1): CLDR release-43's Windows Greek and Russian
    # keyboard files and the license text at that commit (the Unicode, Inc.
    # License Agreement – Data Files and Software, the pre-V3 text).  The
    # files 404 at release-44 and main, so the commit is pinned.
    # Cross-check sources, never table inputs: tables/el_greek.tsv is
    # authored from docs/10 §7.1, and scripts/build_tables.py runs the §7.2
    # derivation check only when both keyboard files are present at their
    # pins (else it is skipped with a note).  Kept out of git like every raw
    # file.
    "cldr-el-windows": PinnedGitHubFile(
        name="cldr-el-windows",
        repo="unicode-org/cldr",
        commit="66d15bfc1b4762b38bf1330319534e237d4670a3",
        path="keyboards/windows/el-t-k0-windows.xml",
        filename="cldr-el-t-k0-windows.xml",
        sha256="25399fc0cbffa33732e2e8e3c61ea1db307db1a505cb67b70164e9723e2a1bd5",
        fallback="none needed: a cross-check source only (docs/10 §9.1); without it "
                 "build_tables.py skips the el_greek CLDR check with a note and the "
                 "authored table stands (note the run in the commit message)",
    ),
    "cldr-ru-windows": PinnedGitHubFile(
        name="cldr-ru-windows",
        repo="unicode-org/cldr",
        commit="66d15bfc1b4762b38bf1330319534e237d4670a3",
        path="keyboards/windows/ru-t-k0-windows.xml",
        filename="cldr-ru-t-k0-windows.xml",
        sha256="102f149d9553606d2d65cbfc0800d00da6fb07220d12915b988bd94db1485999",
        fallback="none needed: a cross-check source only (docs/10 §9.1); without it "
                 "build_tables.py skips the el_greek CLDR check with a note and the "
                 "authored table stands (note the run in the commit message)",
    ),
    "cldr-license": PinnedGitHubFile(
        name="cldr-license",
        repo="unicode-org/cldr",
        commit="66d15bfc1b4762b38bf1330319534e237d4670a3",
        path="unicode-license.txt",
        filename="cldr-unicode-license.txt",
        sha256="830ec6dd25a943b70a31d74caa56b08b34c35f5c9679fba664c1658712849271",
        fallback="none needed: the license text of a cross-check source only (docs/10 "
                 "§9.1, §9.2); tables/LICENSES.md names it by its sha256",
    ),
}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="fetch_raw.py",
        description="Fetch the pinned raw data sources into tables/raw/ (the only "
        "step that uses the network).",
        epilog=f"sources: {', '.join(SOURCES)}",
    )
    parser.add_argument("sources", nargs="*", metavar="SOURCE",
                        help="sources to fetch (default: all)")
    names = parser.parse_args(argv).sources or list(SOURCES)
    unknown = [name for name in names if name not in SOURCES]
    if unknown:
        print(f"unknown source: {', '.join(unknown)}; known: {', '.join(SOURCES)}",
              file=sys.stderr)
        return 2
    failed = False
    for name in names:
        try:
            SOURCES[name].fetch()
        except FetchError as exc:
            print(f"[FAIL] {exc}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
