"""scripts/fetch_raw.py: the sha256-pinned GitHub file ladder (docs/07 §7,
"Data ladders"): raw URL at the commit → the same commit's codeload
tarball (same sha256) → the logged last rung.  Offline: the one download
function is replaced; nothing here touches the network or tables/raw/.
"""
from __future__ import annotations

import hashlib
import http.client
import importlib.util
import io
import subprocess
import sys
import tarfile
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "fetch_raw.py"


@pytest.fixture(scope="module")
def fetch() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fetch_raw_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


GOOD = "hanja data\n".encode("utf-8")
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def _source(fetch: ModuleType) -> object:
    return fetch.PinnedGitHubFile(
        name="demo", repo="owner/repo", commit=COMMIT, path="data/x.txt",
        filename="x.txt", sha256=hashlib.sha256(GOOD).hexdigest(), fallback="LAST RUNG",
    )


def _tarball(member: str, data: bytes) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo(member)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _serve(monkeypatch: pytest.MonkeyPatch, fetch: ModuleType, responses: dict[str, object]) -> list[str]:
    """Replace the download function: bytes are served, exceptions raised."""
    calls: list[str] = []

    def download(url: str) -> bytes:
        calls.append(url)
        answer = responses.get(url, OSError(f"no route to {url}"))
        if isinstance(answer, BaseException):
            raise answer
        assert isinstance(answer, bytes)
        return answer

    monkeypatch.setattr(fetch, "_download", download)
    return calls


RAW_URL = f"https://raw.githubusercontent.com/owner/repo/{COMMIT}/data/x.txt"
TAR_URL = f"https://codeload.github.com/owner/repo/tar.gz/{COMMIT}"
MEMBER = f"repo-{COMMIT}/data/x.txt"


def test_urls_are_commit_pinned(fetch: ModuleType) -> None:
    src = _source(fetch)
    assert src.raw_url == RAW_URL  # type: ignore[attr-defined]
    assert src.tarball_url == TAR_URL  # type: ignore[attr-defined]


def test_raw_url_with_the_pinned_sha_is_written(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _serve(monkeypatch, fetch, {RAW_URL: GOOD})
    _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert (tmp_path / "x.txt").read_bytes() == GOOD
    assert calls == [RAW_URL]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.txt"]  # no temp file left


def test_wrong_sha_falls_through_to_the_tarball(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _serve(monkeypatch, fetch, {RAW_URL: b"a newer file\n", TAR_URL: _tarball(MEMBER, GOOD)})
    _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert (tmp_path / "x.txt").read_bytes() == GOOD
    assert calls == [RAW_URL, TAR_URL]


def test_unreachable_raw_url_falls_through_to_the_tarball(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve(monkeypatch, fetch, {TAR_URL: _tarball(MEMBER, GOOD)})
    _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert (tmp_path / "x.txt").read_bytes() == GOOD


@pytest.mark.parametrize(
    "tarball",
    [_tarball(MEMBER, b"tampered\n"), _tarball(f"repo-{COMMIT}/other.txt", GOOD), b"not a tarball"],
    ids=["wrong-sha", "member-missing", "corrupt"],
)
def test_every_rung_failing_names_the_last_rung_and_writes_nothing(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tarball: bytes
) -> None:
    _serve(monkeypatch, fetch, {RAW_URL: b"a newer file\n", TAR_URL: tarball})
    with pytest.raises(fetch.FetchError, match="next rung: LAST RUNG") as info:
        _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert "raw URL: sha256" in str(info.value)
    assert "codeload tarball: " in str(info.value)
    assert list(tmp_path.iterdir()) == []


def test_a_present_pinned_file_is_not_downloaded_again(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "x.txt").write_bytes(GOOD)
    calls = _serve(monkeypatch, fetch, {})
    _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert calls == []


def test_a_present_unpinned_file_is_replaced(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "x.txt").write_bytes(b"stale\n")
    _serve(monkeypatch, fetch, {RAW_URL: GOOD})
    _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert (tmp_path / "x.txt").read_bytes() == GOOD


def test_m9_sources_are_pinned_as_the_spec_says(fetch: ModuleType) -> None:
    hanja = fetch.SOURCES["hanja"]
    assert (hanja.repo, hanja.commit, hanja.path, hanja.filename, hanja.sha256) == (
        "libhangul/libhangul", "5094421d9586294b2aad09924b9a54e2e6060f06",
        "data/hanja/hanja.txt", "hanja.txt",
        "b1004034589f1357daaea3534a6136f6b5ef825afa8779886b20f0b7908bbe3b",
    )
    assert hanja.fallback.startswith("none")  # 07 §7: no fallback, defer and log
    kengdic = fetch.SOURCES["kengdic"]
    assert (kengdic.repo, kengdic.commit, kengdic.path, kengdic.filename, kengdic.sha256) == (
        "garfieldnate/kengdic", "793de2369c9a98b944154eb4695d26854d2de59b",
        "kengdic.tsv", "kengdic.tsv",
        "d23236d5676f506514721e605534647ba4735a85bbb76b9e12d1ec067b8cfdb4",
    )
    assert "coverage: seed" in kengdic.fallback


def test_main_reports_a_failed_source_and_exits_1(
    fetch: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(fetch.SOURCES, "demo", _source(fetch))
    monkeypatch.setattr(fetch, "RAW", Path("/nonexistent-keypath-raw"))

    def fail(self: object, raw: Path | None = None) -> None:
        raise fetch.FetchError("demo: every download rung failed; next rung: LAST RUNG")

    monkeypatch.setattr(fetch.PinnedGitHubFile, "fetch", fail)
    assert fetch.main(["demo"]) == 1
    assert "[FAIL] demo: every download rung failed" in capsys.readouterr().err
    assert fetch.main(["no-such-source"]) == 2


# M9 review: a truncated or garbled HTTP response
# raises http.client.HTTPException (IncompleteRead, BadStatusLine, …), not
# OSError.  It is a failed rung like any other: the ladder moves on to the
# tarball and ends in FetchError, never a traceback.
@pytest.mark.parametrize(
    "broken",
    [
        http.client.IncompleteRead(GOOD[:4], len(GOOD) - 4),
        http.client.BadStatusLine("garbage"),
        http.client.LineTooLong("header line"),
    ],
    ids=["IncompleteRead", "BadStatusLine", "LineTooLong"],
)
def test_a_truncated_raw_download_falls_through_to_the_tarball(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: Exception
) -> None:
    calls = _serve(monkeypatch, fetch, {RAW_URL: broken, TAR_URL: _tarball(MEMBER, GOOD)})
    _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert (tmp_path / "x.txt").read_bytes() == GOOD
    assert calls == [RAW_URL, TAR_URL]


def test_truncated_downloads_on_every_rung_raise_fetch_error(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tarball = _tarball(MEMBER, GOOD)
    _serve(monkeypatch, fetch, {
        RAW_URL: http.client.IncompleteRead(GOOD[:4], len(GOOD) - 4),
        TAR_URL: http.client.IncompleteRead(tarball[:10], len(tarball) - 10),
    })
    with pytest.raises(fetch.FetchError, match="next rung: LAST RUNG") as info:
        _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert "raw URL: IncompleteRead" in str(info.value)
    assert "codeload tarball: IncompleteRead" in str(info.value)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("cut", [12, 40, -9], ids=["header", "deflate-stream", "trailer"])
def test_a_truncated_gzip_tarball_is_a_failed_rung(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cut: int
) -> None:
    """A short gzip body that urllib did not notice (no Content-Length)."""
    tarball = _tarball(MEMBER, GOOD * 200)
    _serve(monkeypatch, fetch, {RAW_URL: b"a newer file\n", TAR_URL: tarball[:cut]})
    with pytest.raises(fetch.FetchError, match="next rung: LAST RUNG"):
        _source(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert list(tmp_path.iterdir()) == []


def test_main_goes_on_to_the_next_source_after_a_truncated_download(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The reviewer's reproducer: with the raw rung truncated, `main` still
    fetches the pinned file through the tarball, and a source after a
    source that fails outright is still attempted."""
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setitem(fetch.SOURCES, "demo", _source(fetch))
    other = fetch.PinnedGitHubFile(
        name="other", repo="owner/other", commit=COMMIT, path="y.txt",
        filename="y.txt", sha256=hashlib.sha256(GOOD).hexdigest(), fallback="LAST RUNG",
    )
    monkeypatch.setitem(fetch.SOURCES, "other", other)
    _serve(monkeypatch, fetch, {
        RAW_URL: http.client.IncompleteRead(GOOD[:4], len(GOOD) - 4),
        TAR_URL: _tarball(MEMBER, GOOD),
        other.raw_url: http.client.IncompleteRead(b"", len(GOOD)),
        other.tarball_url: http.client.IncompleteRead(b"", 100),
    })
    assert fetch.main(["other", "demo"]) == 1
    assert (tmp_path / "x.txt").read_bytes() == GOOD
    assert not (tmp_path / "y.txt").exists()
    assert "[FAIL] other: every download rung failed" in capsys.readouterr().err


# ------------------------------------------------ M10: FreeDict rus-eng
# docs/07 §7 "Data ladders": rus-eng 2025.11.23 → 2024.10.10 (logged) →
# `coverage: seed`.  A release rung downloads the src tarball, checks its
# sha512 against FreeDict's published value (freedict-database.json while
# it lists the release, else the release's own `.sha512` file) and the
# pins, then extracts <dict>/<dict>.tei and checks its sha256 pin.

import json  # noqa: E402  (M10 section)
import lzma  # noqa: E402


def _tei(version: str) -> bytes:
    return f"<TEI><edition>{version}</edition></TEI>\n".encode("utf-8")


def _xz_tarball(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


NEW, OLD = "2025.11.23", "2024.10.10"
NEW_TGZ = _xz_tarball({"demo-eng/COPYING": b"license\n", "demo-eng/demo-eng.tei": _tei(NEW)})
OLD_TGZ = _xz_tarball({"demo-eng/demo-eng.tei": _tei(OLD)})
DB_URL = "https://freedict.org/freedict-database.json"
FD = "https://download.freedict.org/dictionaries/demo-eng"
NEW_URL = f"{FD}/{NEW}/freedict-demo-eng-{NEW}.src.tar.xz"
OLD_URL = f"{FD}/{OLD}/freedict-demo-eng-{OLD}.src.tar.xz"


def _sha512(data: bytes) -> str:
    return hashlib.sha512(data).hexdigest()


def _database(version: str, checksum: str, platform: str = "src") -> bytes:
    """A freedict-database.json like the real one: it lists only each
    dictionary's newest release, one record per platform."""
    return json.dumps([
        {"name": "other-eng", "releases": [{"platform": "src", "version": version,
                                             "checksum": "0" * 128, "URL": "x"}]},
        {"name": "demo-eng", "edition": version, "releases": [
            {"platform": "dictd", "version": version, "checksum": "1" * 128, "URL": "x"},
            {"platform": platform, "version": version, "checksum": checksum, "URL": "x"},
        ]},
        {"software": {"tools": {"version": "0.7.0"}}},
    ]).encode("utf-8")


def _freedict(fetch: ModuleType) -> object:
    return fetch.FreedictSource(
        name="freedict-demo-eng", dictionary="demo-eng", filename="demo-eng.tei",
        releases=(
            fetch.FreedictRelease(NEW, _sha512(NEW_TGZ), hashlib.sha256(NEW_TGZ).hexdigest(),
                                  hashlib.sha256(_tei(NEW)).hexdigest()),
            fetch.FreedictRelease(OLD, _sha512(OLD_TGZ), hashlib.sha256(OLD_TGZ).hexdigest(),
                                  hashlib.sha256(_tei(OLD)).hexdigest()),
        ),
        fallback="SEED RUNG",
    )


def _good_new() -> dict[str, object]:
    return {DB_URL: _database(NEW, _sha512(NEW_TGZ)), NEW_URL: NEW_TGZ}


def _old_rung() -> dict[str, object]:
    """The fallback release, which the database no longer lists: its
    published sha512 is the release's own `.sha512` file."""
    return {OLD_URL: OLD_TGZ, OLD_URL + ".sha512":
            f"{_sha512(OLD_TGZ)}  freedict-demo-eng-{OLD}.src.tar.xz\n".encode()}


def test_freedict_urls(fetch: ModuleType) -> None:
    src = _freedict(fetch)
    assert src.tarball_url(NEW) == NEW_URL  # type: ignore[attr-defined]
    assert src.checksum_url(OLD) == OLD_URL + ".sha512"  # type: ignore[attr-defined]
    assert src.member == "demo-eng/demo-eng.tei"  # type: ignore[attr-defined]
    assert fetch.FREEDICT_DATABASE_URL == DB_URL


def test_freedict_pinned_release_is_verified_and_its_tei_written(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls = _serve(monkeypatch, fetch, _good_new())
    _freedict(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert (tmp_path / "demo-eng.tei").read_bytes() == _tei(NEW)
    assert calls == [DB_URL, NEW_URL]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["demo-eng.tei"]
    out = capsys.readouterr().out
    assert f"release {NEW}" in out and "freedict-database.json" in out


def test_freedict_present_pinned_tei_is_not_downloaded_again(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "demo-eng.tei").write_bytes(_tei(NEW))
    calls = _serve(monkeypatch, fetch, {})
    _freedict(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert calls == []


def test_freedict_database_unreachable_uses_the_release_checksum_file(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _serve(monkeypatch, fetch, {
        NEW_URL: NEW_TGZ, NEW_URL + ".sha512": f"{_sha512(NEW_TGZ)}  x\n".encode(),
    })
    _freedict(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert (tmp_path / "demo-eng.tei").read_bytes() == _tei(NEW)
    assert calls == [DB_URL, NEW_URL + ".sha512", NEW_URL]


def _fell_back(tmp_path: Path, out: str) -> None:
    assert not (tmp_path / "demo-eng.tei").exists()
    assert (tmp_path / f"demo-eng-{OLD}.tei").read_bytes() == _tei(OLD)
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"demo-eng-{OLD}.tei"]
    assert f"fell back to release {OLD}" in out
    assert "VERSIONS.md" in out


@pytest.mark.parametrize(
    "broken",
    [
        {NEW_URL: b"a tampered tarball"},                                   # bad sha512
        {NEW_URL: http.client.IncompleteRead(NEW_TGZ[:20], len(NEW_TGZ) - 20)},
        {NEW_URL: OSError("unreachable")},
        {DB_URL: _database(NEW, "f" * 128)},                                # published != pin
        {DB_URL: _database(NEW, _sha512(NEW_TGZ), platform="dictd")},       # src not listed,
        {DB_URL: b"{not json"},                                             # (no .sha512 file)
    ],
    ids=["bad-sha", "truncated", "unreachable", "published-differs", "unlisted", "garbled-db"],
)
def test_freedict_a_failed_pinned_release_falls_back_and_logs_it(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], broken: dict[str, object],
) -> None:
    _serve(monkeypatch, fetch, {**_good_new(), **broken, **_old_rung()})
    _freedict(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    _fell_back(tmp_path, capsys.readouterr().out)


def test_freedict_bad_tei_sha_falls_back(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A tarball that matches its own pins but carries another TEI can only
    come from wrong pins; the member check still refuses it."""
    other = _xz_tarball({"demo-eng/demo-eng.tei": b"<TEI>edited</TEI>\n"})
    src = _freedict(fetch)
    first = src.releases[0]  # type: ignore[attr-defined]
    src = fetch.FreedictSource(
        name=src.name, dictionary=src.dictionary, filename=src.filename,  # type: ignore[attr-defined]
        releases=(fetch.FreedictRelease(NEW, _sha512(other), hashlib.sha256(other).hexdigest(),
                                        first.tei_sha256), src.releases[1]),  # type: ignore[attr-defined]
        fallback=src.fallback,  # type: ignore[attr-defined]
    )
    _serve(monkeypatch, fetch, {DB_URL: _database(NEW, _sha512(other)), NEW_URL: other,
                                **_old_rung()})
    src.fetch(tmp_path)
    out = capsys.readouterr().out
    _fell_back(tmp_path, out)


@pytest.mark.parametrize("cut", [10, 60, -30], ids=["header", "stream", "trailer"])
def test_freedict_truncated_xz_bodies_on_every_rung_raise_fetch_error(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cut: int
) -> None:
    """Short .tar.xz bodies urllib did not notice: the sha512 check refuses
    them before any extraction, and with every rung failing FetchError names
    the last rung (`coverage: seed`); nothing is written."""
    _serve(monkeypatch, fetch, {**_good_new(), **_old_rung(),
                                NEW_URL: NEW_TGZ[:cut], OLD_URL: OLD_TGZ[:cut]})
    with pytest.raises(fetch.FetchError, match="next rung: SEED RUNG") as info:
        _freedict(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert f"release {NEW}: tarball sha512" in str(info.value)
    assert f"release {OLD}: tarball sha512" in str(info.value)
    assert list(tmp_path.iterdir()) == []


def test_freedict_extraction_errors_are_failed_rungs(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pinned-looking body that is not a readable .tar.xz, or lacks the
    TEI member, fails the rung (never a traceback)."""
    corrupt = b"\xfd7zXZ\x00" + b"\x00" * 64
    missing = _xz_tarball({"demo-eng/README": b""})
    src = fetch.FreedictSource(
        name="freedict-demo-eng", dictionary="demo-eng", filename="demo-eng.tei",
        releases=tuple(
            fetch.FreedictRelease(v, _sha512(body), hashlib.sha256(body).hexdigest(), "0" * 64)
            for v, body in ((NEW, corrupt), (OLD, missing))
        ),
        fallback="SEED RUNG",
    )
    _serve(monkeypatch, fetch, {
        DB_URL: _database(NEW, _sha512(corrupt)), NEW_URL: corrupt,
        OLD_URL: missing, OLD_URL + ".sha512": f"{_sha512(missing)}  x\n".encode(),
    })
    with pytest.raises(fetch.FetchError, match="next rung: SEED RUNG") as info:
        src.fetch(tmp_path)
    assert f"release {NEW}: " in str(info.value) and f"release {OLD}: " in str(info.value)
    assert list(tmp_path.iterdir()) == []
    assert lzma.LZMAError in fetch._RUNG_FAILURES


def test_freedict_every_rung_failing_names_coverage_seed_in_main(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setitem(fetch.SOURCES, "freedict-demo-eng", _freedict(fetch))
    _serve(monkeypatch, fetch, {})
    assert fetch.main(["freedict-demo-eng"]) == 1
    err = capsys.readouterr().err
    assert "[FAIL] freedict-demo-eng: every download rung failed" in err
    assert "next rung: SEED RUNG" in err
    assert list(tmp_path.iterdir()) == []


def test_m10_rus_eng_is_pinned_as_the_spec_says(fetch: ModuleType) -> None:
    src = fetch.SOURCES["freedict-rus-eng"]
    assert (src.dictionary, src.filename) == ("rus-eng", "rus-eng.tei")
    assert src.member == "rus-eng/rus-eng.tei"
    assert [r.version for r in src.releases] == ["2025.11.23", "2024.10.10"]
    new = src.releases[0]
    assert new.sha512 == (
        "9adf7a5eda27ccfa3e496b86b2fd575fc0e4af7ac5626a219d44e4ebfd56280d"
        "eaf67cefd995ab04e9d7ef415e88f8cf0f9cae3252da6221376fd6d0c39012ba"
    )
    assert new.sha256 == "9ab8e1a00c463f631e510899d20d26738b11af7b8cdddf8e44a396ba8349bfd5"
    assert new.tei_sha256 == "294932498ca0e75420565731c8cdfc0737b49c7714e8108f0db61ccdca318d37"
    assert src.tarball_url("2025.11.23") == (
        "https://download.freedict.org/dictionaries/rus-eng/2025.11.23/"
        "freedict-rus-eng-2025.11.23.src.tar.xz"
    )
    assert "coverage: seed" in src.fallback


# ------------------------------------------------ M13: Unihan
# docs/10 §9.1: Unihan 18.0.0 → 17.0.0 (byte-identical field lines) → none
# (the shape and Jyutping surfaces are deferred and logged).  A rung
# downloads Unihan.zip, checks its size and sha256 pins, extracts every
# field's data lines (^U\+[0-9A-F]{4,6}<TAB>field<TAB>, file order, each
# LF-terminated; the header comment line `#<TAB>field` is not one), checks
# their count before their sha256, and only then writes them.

import zipfile  # noqa: E402  (M13 section)

LIKE = (
    "# Unihan_DictionaryLikeData.txt\n#\n#\tkCangjie\n#\tkFenn\n\n"
    "U+4E00\tkCangjie\tM\nU+4E00\tkFenn\t1A\nU+4E00\tkCangjieX\tQ\n"
    "U+20000\tkCangjie\tMVNL\n# EOF"
)
READINGS = "#\tkCantonese\nU+4E00\tkCantonese\tjat1\nU+4E00\tkMandarin\tyī\n"
CJ_LINES = b"U+4E00\tkCangjie\tM\nU+20000\tkCangjie\tMVNL\n"
CT_LINES = b"U+4E00\tkCantonese\tjat1\n"
URL18 = "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
URL17 = "https://www.unicode.org/Public/17.0.0/ucd/Unihan.zip"


def _unihan_zip(members: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buf.getvalue()


GOOD_ZIP = _unihan_zip({"Unihan_DictionaryLikeData.txt": LIKE, "Unihan_Readings.txt": READINGS})
OLD_ZIP = _unihan_zip({"Unihan_Readings.txt": READINGS, "Unihan_DictionaryLikeData.txt": LIKE,
                       "Unihan_Variants.txt": "# older\n"})


def _unihan(fetch: ModuleType, new: bytes = GOOD_ZIP, old: bytes = OLD_ZIP,
            new_size: int | None = None) -> object:
    """A two-rung Unihan source pinned to `new` and `old` (the real one's
    shape), with the field pins of CJ_LINES and CT_LINES."""
    return fetch.UnihanSource(
        name="unihan-demo",
        releases=(
            fetch.UnihanRelease("18.0.0", len(new) if new_size is None else new_size,
                                hashlib.sha256(new).hexdigest()),
            fetch.UnihanRelease("17.0.0", len(old), hashlib.sha256(old).hexdigest()),
        ),
        fields=(
            fetch.UnihanField("kCangjie", "Unihan_DictionaryLikeData.txt", "unihan-kCangjie.txt",
                              2, hashlib.sha256(CJ_LINES).hexdigest()),
            fetch.UnihanField("kCantonese", "Unihan_Readings.txt", "unihan-kCantonese.txt",
                              1, hashlib.sha256(CT_LINES).hexdigest()),
        ),
        fallback="DEFER RUNG",
    )


def _wrote_both(tmp_path: Path) -> None:
    assert sorted(p.name for p in tmp_path.iterdir()) == ["unihan-kCangjie.txt",
                                                         "unihan-kCantonese.txt"]
    assert (tmp_path / "unihan-kCangjie.txt").read_bytes() == CJ_LINES
    assert (tmp_path / "unihan-kCantonese.txt").read_bytes() == CT_LINES


def test_unihan_urls(fetch: ModuleType) -> None:
    assert fetch.UnihanSource.zip_url("18.0.0") == URL18
    assert fetch.UnihanSource.zip_url("17.0.0") == URL17


def test_unihan_extraction_keeps_only_the_fields_data_lines(fetch: ModuleType) -> None:
    """The header comment `#<TAB>kCangjie`, other fields, a longer field
    name, blank and comment lines are not data lines; a data line without a
    final newline still ends in LF."""
    field = _unihan(fetch).fields[0]  # type: ignore[attr-defined]
    assert field.extract(LIKE) == CJ_LINES
    assert field.extract("U+4E00\tkCangjie\tM\nU+20000\tkCangjie\tMVNL") == CJ_LINES
    assert field.extract("#\tkCangjie\n") == b""


def test_unihan_pinned_release_writes_both_field_files(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls = _serve(monkeypatch, fetch, {URL18: GOOD_ZIP})
    _unihan(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    _wrote_both(tmp_path)  # and no zip, no temp file
    assert calls == [URL18]
    assert "Unihan 18.0.0" in capsys.readouterr().out


def test_unihan_present_pinned_files_are_not_downloaded_again(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "unihan-kCangjie.txt").write_bytes(CJ_LINES)
    (tmp_path / "unihan-kCantonese.txt").write_bytes(CT_LINES)
    calls = _serve(monkeypatch, fetch, {})
    _unihan(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert calls == []


@pytest.mark.parametrize("present", [{}, {"unihan-kCangjie.txt": CJ_LINES},
                                     {"unihan-kCangjie.txt": b"stale\n",
                                      "unihan-kCantonese.txt": CT_LINES}],
                         ids=["none", "one-missing", "one-stale"])
def test_unihan_a_missing_or_stale_file_refetches_both(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    present: dict[str, bytes],
) -> None:
    for name, data in present.items():
        (tmp_path / name).write_bytes(data)
    calls = _serve(monkeypatch, fetch, {URL18: GOOD_ZIP})
    _unihan(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    _wrote_both(tmp_path)
    assert calls == [URL18]


EXTRA_LINE = LIKE.replace("# EOF", "U+4E01\tkCangjie\tMN\n")
_BROKEN_18: dict[str, tuple[bytes | BaseException, str]] = {
    "wrong-zip-sha": (GOOD_ZIP[:-1] + bytes([GOOD_ZIP[-1] ^ 1]), "Unihan.zip sha256"),
    "wrong-zip-size": (GOOD_ZIP + b"\x00", f"bytes, not the pinned {len(GOOD_ZIP):,}"),
    "unreachable": (OSError("no route"), "no route"),
    "truncated": (http.client.IncompleteRead(GOOD_ZIP[:30], len(GOOD_ZIP) - 30), "IncompleteRead"),
}
_PINNED_BUT_BAD: dict[str, tuple[bytes, str]] = {
    "corrupt-zip": (b"PK\x03\x04" + b"\x00" * 64, "zip"),
    "missing-member": (_unihan_zip({"Unihan_Readings.txt": READINGS}), "Unihan_DictionaryLikeData"),
    "not-utf8": (_unihan_zip({"Unihan_DictionaryLikeData.txt": LIKE.encode() + b"\xff\n",
                              "Unihan_Readings.txt": READINGS}), "decode"),
    "line-count": (_unihan_zip({"Unihan_DictionaryLikeData.txt": EXTRA_LINE,
                                "Unihan_Readings.txt": READINGS}),
                   "has 3 kCangjie data lines, not the pinned 2"),
    "line-sha": (_unihan_zip({"Unihan_DictionaryLikeData.txt": LIKE.replace("MVNL", "MVNN"),
                              "Unihan_Readings.txt": READINGS}),
                 "the kCangjie lines have sha256"),
}


@pytest.mark.parametrize("case", sorted(_BROKEN_18))
def test_unihan_a_failed_18_download_falls_back_to_17(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], case: str,
) -> None:
    broken, why = _BROKEN_18[case]
    calls = _serve(monkeypatch, fetch, {URL18: broken, URL17: OLD_ZIP})
    _unihan(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    _wrote_both(tmp_path)
    assert calls == [URL18, URL17]
    out = capsys.readouterr().out
    assert "fell back to Unihan 17.0.0" in out and why in out and "commit message" in out


@pytest.mark.parametrize("case", sorted(_PINNED_BUT_BAD))
def test_unihan_a_pinned_zip_with_bad_contents_is_a_failed_rung(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], case: str,
) -> None:
    """The zip matches its (test) pins, but its field lines cannot be the
    pinned ones: the rung fails with the reason, never a traceback, and the
    ladder moves on."""
    zip_bytes, why = _PINNED_BUT_BAD[case]
    _serve(monkeypatch, fetch, {URL18: zip_bytes, URL17: OLD_ZIP})
    _unihan(fetch, new=zip_bytes).fetch(tmp_path)  # type: ignore[attr-defined]
    _wrote_both(tmp_path)
    out = capsys.readouterr().out
    assert "fell back to Unihan 17.0.0" in out and why in out


def test_unihan_size_is_checked(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _serve(monkeypatch, fetch, {URL18: GOOD_ZIP, URL17: OLD_ZIP})
    _unihan(fetch, new_size=len(GOOD_ZIP) + 1).fetch(tmp_path)  # type: ignore[attr-defined]
    assert f"not the pinned {len(GOOD_ZIP) + 1:,}" in capsys.readouterr().out
    _wrote_both(tmp_path)


def test_unihan_every_rung_failing_names_the_last_rung_and_writes_nothing(
    fetch: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _serve(monkeypatch, fetch, {URL18: b"garbage", URL17: GOOD_ZIP[:-5]})
    with pytest.raises(fetch.FetchError, match="next rung: DEFER RUNG") as info:
        _unihan(fetch).fetch(tmp_path)  # type: ignore[attr-defined]
    assert "release 18.0.0: " in str(info.value) and "release 17.0.0: " in str(info.value)
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setitem(fetch.SOURCES, "unihan-demo", _unihan(fetch))
    assert fetch.main(["unihan-demo"]) == 1
    assert "[FAIL] unihan-demo: every download rung failed" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_m13_unihan_is_pinned_as_the_spec_says(fetch: ModuleType) -> None:
    src = fetch.SOURCES["unihan"]
    assert [(r.version, r.size, r.sha256) for r in src.releases] == [
        ("18.0.0", 8_340_649, "4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e"),
        ("17.0.0", 8_518_517, "f7a48b2b545acfaa77b2d607ae28747404ce02baefee16396c5d2d7a8ef34b5e"),
    ]
    assert [(f.field, f.member, f.filename, f.lines, f.sha256) for f in src.fields] == [
        ("kCangjie", "Unihan_DictionaryLikeData.txt", "unihan-kCangjie.txt", 29_189,
         "fccf1261026d081605dd32c3d5b3fb92d46e76b46952dde822824875a02e0b9a"),
        ("kCantonese", "Unihan_Readings.txt", "unihan-kCantonese.txt", 29_936,
         "87513d07ef4cc8c92513937caa8e0b449e03e76f6d40aaa6ce75a8a881a5dfe6"),
    ]
    assert src.fallback.startswith("none: defer the shape and Jyutping surfaces")
    assert "commit message" in src.fallback
    assert src.zip_url(src.releases[0].version) == URL18


def test_m13_unihan_pins_match_the_builders(fetch: ModuleType) -> None:
    """The field lines fetch_raw writes are the raw pins the builder checks
    (sha256 and line count)."""
    spec = importlib.util.spec_from_file_location("build_tables_fetch_test",
                                                  ROOT / "scripts" / "build_tables.py")
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = builder
    spec.loader.exec_module(builder)
    fields = {f.filename: (f.sha256, f.lines) for f in fetch.SOURCES["unihan"].fields}
    assert fields == {name: (builder.RAW_PINS[name], builder.RAW_LINE_COUNTS[name])
                      for name in ("unihan-kCangjie.txt", "unihan-kCantonese.txt")}


# ------------------------------------------------ M16: libchewing et.rs

ET_RS_PIN = "c425bf5a8d432086e29f7c3e7cbb22d962a6a41ba6442c19b586e7a9e154da4d"


def test_m16_et_rs_is_pinned_as_the_spec_says(fetch: ModuleType) -> None:
    """docs/10 §9.1: libchewing@3c4a93aa… src/editor/zhuyin_layout/et.rs,
    sha256-pinned; a cross-check source, so its last rung is no deferral."""
    src = fetch.SOURCES["libchewing-et"]
    assert (src.repo, src.commit, src.path, src.filename, src.sha256) == (
        "chewing/libchewing", "3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf",
        "src/editor/zhuyin_layout/et.rs", "libchewing-et.rs", ET_RS_PIN,
    )
    assert src.raw_url == (
        "https://raw.githubusercontent.com/chewing/libchewing/"
        "3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf/src/editor/zhuyin_layout/et.rs")
    assert "cross-check source only" in src.fallback and "skips" in src.fallback


def test_m16_et_rs_pin_matches_the_builders(fetch: ModuleType) -> None:
    """The file fetch_raw writes is the one the zh_eten cross-check reads,
    at the same pin; it is not a table input (no RAW_PINS entry)."""
    spec = importlib.util.spec_from_file_location("build_tables_fetch_et_test",
                                                  ROOT / "scripts" / "build_tables.py")
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = builder
    spec.loader.exec_module(builder)
    src = fetch.SOURCES["libchewing-et"]
    assert builder.CROSS_CHECK_PINS[src.filename] == src.sha256  # Mozc joins at M16
    assert src.filename not in builder.RAW_PINS
    assert all(src.filename not in target.raws for target in builder.TARGETS.values())


# --------------------------------------------------------- M16: Mozc kana

MOZC_COMMIT = "b9c3fcbd6d76b19649ef572324fa9da2559bc18e"
MOZC_PINS = {
    "mozc-mac-kana": ("src/data/preedit/mac-kana.tsv", "mozc-mac-kana.tsv",
                      "e0a8535aeef495351deaf45f75806e45b02bf8ec6aa5782189b666ae6689b0fe"),
    "mozc-kana": ("src/data/preedit/kana.tsv", "mozc-kana.tsv",
                  "4116a66ff0eecac7f1c9a65e561b5b674828818ac1b304df271e71fcef587892"),
}


@pytest.mark.parametrize("name", sorted(MOZC_PINS))
def test_m16_mozc_is_pinned_as_the_spec_says(fetch: ModuleType, name: str) -> None:
    """docs/10 §9.1: google/mozc@b9c3fcbd… src/data/preedit/{mac-kana,kana}.tsv,
    sha256-pinned; cross-check sources, so the last rung is no deferral."""
    path, filename, sha = MOZC_PINS[name]
    src = fetch.SOURCES[name]
    assert (src.repo, src.commit, src.path, src.filename, src.sha256) == (
        "google/mozc", MOZC_COMMIT, path, filename, sha)
    assert src.raw_url == f"https://raw.githubusercontent.com/google/mozc/{MOZC_COMMIT}/{path}"
    assert "cross-check source only" in src.fallback and "ja_kana Mozc check" in src.fallback


def test_m16_mozc_pins_match_the_builders(fetch: ModuleType) -> None:
    """The files fetch_raw writes are the ones the ja_kana Mozc check reads,
    at the same pins; neither is a table input (no RAW_PINS entry)."""
    spec = importlib.util.spec_from_file_location("build_tables_fetch_mozc_test",
                                                  ROOT / "scripts" / "build_tables.py")
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = builder
    spec.loader.exec_module(builder)
    for name in MOZC_PINS:
        src = fetch.SOURCES[name]
        assert builder.CROSS_CHECK_PINS[src.filename] == src.sha256
        assert src.filename not in builder.RAW_PINS
        assert all(src.filename not in target.raws for target in builder.TARGETS.values())


# ------------------------------------------ M17: FreeDict ell-eng and CLDR

def test_m17_ell_eng_is_pinned_as_the_spec_says(fetch: ModuleType) -> None:
    """docs/10 §9.1: the two ell-eng rows are FreedictRelease pins of
    `freedict-ell-eng`, as for rus-eng (2025.11.23, then the 2024.10.10
    fallback, then `coverage: seed`)."""
    src = fetch.SOURCES["freedict-ell-eng"]
    assert (src.dictionary, src.filename) == ("ell-eng", "ell-eng.tei")
    assert src.member == "ell-eng/ell-eng.tei"
    assert [r.version for r in src.releases] == ["2025.11.23", "2024.10.10"]
    new, old = src.releases
    assert new.sha512 == (
        "61b64a5a89cc32f42ae99d9de14c38b6683fcdacc645aa1693d2f37c5944e49a"
        "b1a221138442c7fda0369f05c586f45567560dc606786a66dc0be15ab2c70300"
    )
    assert new.sha256 == "3a102b1a72b5b7773dcd3669bc14c3e5d0df04616b525dca96c82d0d79ab17ef"
    assert new.tei_sha256 == "c5476f83b7955755dc161a47c91aa4d6a9053b8781c9f3ffa3ec25435676d673"
    assert old.sha512 == (
        "66e3cb3e5fbabc6d77579f20ee750b05820a847aa79d92c8bba764d31aab731e"
        "d474b5d4a7eeacdb67bf7f4c6a0ca0ae925c705cca7db6cdf03834111201ce1e"
    )
    assert old.sha256 == "77e74a01b8af33e1b13966175195ec5f4151aad4dccf41caf0904e7c85f4432d"
    assert old.tei_sha256 == "48d3e51c5e41d2cd4b8f952b29b3bb2cce17644919129ed301be520f684337ab"
    assert src.tarball_url("2025.11.23") == (
        "https://download.freedict.org/dictionaries/ell-eng/2025.11.23/"
        "freedict-ell-eng-2025.11.23.src.tar.xz"
    )
    assert src.dest_name(1) == "ell-eng-2024.10.10.tei"  # the fallback never overwrites the pin
    assert "coverage: seed" in src.fallback


def test_m17_ell_eng_pin_matches_the_builders(fetch: ModuleType) -> None:
    """The TEI fetch_raw writes is the el_en_freedict target's raw input, at
    the same pin, and VERSIONS.md's ell-eng block records the same values."""
    spec = importlib.util.spec_from_file_location("build_tables_fetch_ell_test",
                                                  ROOT / "scripts" / "build_tables.py")
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = builder
    spec.loader.exec_module(builder)
    src = fetch.SOURCES["freedict-ell-eng"]
    pinned = src.releases[0]
    assert builder.RAW_PINS[src.filename] == pinned.tei_sha256
    assert builder.TARGETS["el_en_freedict"].raws == (src.filename,)
    assert (builder.ELL_ENG_RELEASE, builder.ELL_ENG_TARBALL_SHA512,
            builder.ELL_ENG_TARBALL_SHA256) == (pinned.version, pinned.sha512, pinned.sha256)
    assert builder.ELL_ENG_URL == src.tarball_url(pinned.version)


CLDR_COMMIT = "66d15bfc1b4762b38bf1330319534e237d4670a3"
CLDR_PINS = {
    "cldr-el-windows": ("keyboards/windows/el-t-k0-windows.xml", "cldr-el-t-k0-windows.xml",
                        "25399fc0cbffa33732e2e8e3c61ea1db307db1a505cb67b70164e9723e2a1bd5"),
    "cldr-ru-windows": ("keyboards/windows/ru-t-k0-windows.xml", "cldr-ru-t-k0-windows.xml",
                        "102f149d9553606d2d65cbfc0800d00da6fb07220d12915b988bd94db1485999"),
    "cldr-license": ("unicode-license.txt", "cldr-unicode-license.txt",
                     "830ec6dd25a943b70a31d74caa56b08b34c35f5c9679fba664c1658712849271"),
}


@pytest.mark.parametrize("name", sorted(CLDR_PINS))
def test_m17_cldr_is_pinned_as_the_spec_says(fetch: ModuleType, name: str) -> None:
    """docs/10 §9.1: unicode-org/cldr at release-43's commit 66d15bfc… (the
    files 404 at release-44 and main, so the commit is pinned, never the
    tag), sha256-pinned; cross-check sources, so the last rung is no
    deferral."""
    path, filename, sha = CLDR_PINS[name]
    src = fetch.SOURCES[name]
    assert (src.repo, src.commit, src.path, src.filename, src.sha256) == (
        "unicode-org/cldr", CLDR_COMMIT, path, filename, sha)
    assert src.raw_url == f"https://raw.githubusercontent.com/unicode-org/cldr/{CLDR_COMMIT}/{path}"
    assert "none needed" in src.fallback


def test_m17_cldr_pins_match_the_builders(fetch: ModuleType) -> None:
    """The files fetch_raw writes are the ones the el_greek CLDR check reads
    (and the license text LICENSES.md names), at the same pins; none is a
    table input (no RAW_PINS entry, no target's raws)."""
    spec = importlib.util.spec_from_file_location("build_tables_fetch_cldr_test",
                                                  ROOT / "scripts" / "build_tables.py")
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = builder
    spec.loader.exec_module(builder)
    for name in CLDR_PINS:
        src = fetch.SOURCES[name]
        assert builder.CROSS_CHECK_PINS[src.filename] == src.sha256
        assert src.filename not in builder.RAW_PINS
        assert all(src.filename not in target.raws for target in builder.TARGETS.values())
    assert builder.CLDR_COMMIT == CLDR_COMMIT
    assert (builder.CLDR_EL, builder.CLDR_RU, builder.CLDR_LICENSE) == (
        "cldr-el-t-k0-windows.xml", "cldr-ru-t-k0-windows.xml", "cldr-unicode-license.txt")
    assert builder.CLDR_SOURCES == {"cldr-el-t-k0-windows.xml": "cldr-el-windows",
                                    "cldr-ru-t-k0-windows.xml": "cldr-ru-windows"}


def test_help_is_help_not_an_unknown_source(
    fetch: ModuleType, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """UX-7: `fetch_raw.py --help` said "unknown source: --help"."""
    with pytest.raises(SystemExit) as exc:
        fetch.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: fetch_raw.py [-h] [SOURCE ...]")
    assert all(name in out.replace("\n", " ") for name in ("libchewing-data", "cldr-license"))
    proc = subprocess.run([sys.executable, str(SCRIPT), "-h"], capture_output=True,
                          cwd=tmp_path, timeout=60)
    assert proc.returncode == 0 and proc.stdout.startswith(b"usage: fetch_raw.py")
    assert list(tmp_path.iterdir()) == []
