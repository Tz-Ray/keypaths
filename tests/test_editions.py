"""Editions, the manifest grammar and the decoder's table verification
(docs/07 §1.3-§1.6), path-keyed caches (§1.6) and line endings (§1.10).

Every test that alters a table works in a FRESH copy of tables/ (its own
temp root, selected with KEYPATH_TABLES), so no per-process cache from an
earlier test can mask the change: loaders and verification are keyed by
the resolved table path.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from keypath import decode, encode, editions
from keypath.editions import (
    edition_tables,
    known_editions,
    parse_manifest,
    verify_edition,
)
from keypath.errors import EncodeError, KeyValidationError, TableMismatchError
from keypath.layouts import es_accent, ja_romaji, zh_daqian

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
V1_SHA = "2e8c5305ac52868917e1f7b48fc0aae20e2f23a4828eda4945ce8230dd260995"
V1_TABLES = (
    "zh_chars.tsv",
    "zh_phrases.tsv",
    "zh_daqian.tsv",
    "zh_en_cedict.tsv",
    "ja_romaji.tsv",
    "es_accent.tsv",
    "ja_skk.tsv",
    "ja_en_jmdict.tsv",
    "es_en_freedict.tsv",
)
CORPUS = json.loads(
    (ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json").read_text(encoding="utf-8")
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _challenge(n: int) -> tuple[str, dict[str, Any], str]:
    d = ROOT / "puzzles" / f"challenge-{n:02d}"
    return (
        (d / "ciphertext.txt").read_text(encoding="utf-8"),
        json.loads((d / "key.json").read_text(encoding="utf-8")),
        (d / "plaintext.txt").read_text(encoding="utf-8"),
    )


def _corpus_case(case_id: str) -> dict[str, Any]:
    return next(c for c in CORPUS["cases"] if c["id"] == case_id)


@pytest.fixture
def fresh_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A private byte-copy of tables/ (no raw/), selected via KEYPATH_TABLES."""
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    return root


@pytest.fixture
def manifest_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """For tests that alter only manifests: private copies of VERSIONS.md and
    editions/, tables symlinked to the repo's (their resolved paths are the
    repo's, so loaders reuse their caches).  Never write a table here."""
    root = tmp_path / "tables"
    root.mkdir()
    shutil.copy2(TABLES / "VERSIONS.md", root / "VERSIONS.md")
    shutil.copytree(TABLES / "editions", root / "editions")
    for table in TABLES.glob("*.tsv"):
        (root / table.name).symlink_to(table)
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    return root


def _flip_one_byte(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 0x01
    st = path.stat()
    path.write_bytes(bytes(data))
    # Same size by construction; force a new mtime even on coarse clocks.
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))


# ------------------------------------------------ §1.3 the frozen edition

def test_v1_edition_is_the_v1_manifest_byte_identically() -> None:
    data = (TABLES / "editions" / "v1.0.md").read_bytes()
    assert _sha(data) == V1_SHA


def test_committed_editions_are_well_formed() -> None:
    """Everything committed under tables/editions/ is an edition file by
    name, and every edition (and VERSIONS.md) parses under §1.4."""
    for path in sorted((TABLES / "editions").iterdir()):
        assert editions.EDITION_FILE.fullmatch(path.name), path.name
        assert path.is_file()
        parse_manifest(path.read_bytes(), f"editions/{path.name}")
    parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")


def test_known_editions_and_their_tables() -> None:
    known = known_editions()
    assert V1_SHA in known
    assert "editions/v1.0.md" in known[V1_SHA]
    assert edition_tables(V1_SHA) == frozenset(V1_TABLES)


def test_v1_1_edition_is_the_manifest_current_at_v1_1() -> None:
    """§1.3: M7 (tag v1.1) does not change VERSIONS.md, so the v1.1 edition
    has the v1.0 manifest's bytes (stage F; test_release.py ties every
    release tag to its edition once the tag exists)."""
    data = (TABLES / "editions" / "v1.1.md").read_bytes()
    assert _sha(data) == V1_SHA
    assert "editions/v1.1.md" in known_editions()[V1_SHA]


def test_editions_are_additive() -> None:
    """§1.7: a later manifest never drops or re-hashes a table an earlier
    edition lists (checked across every committed manifest)."""
    manifests: list[tuple[str, dict[str, str]]] = []
    for name, path in editions.manifest_files():
        manifests.append((name, dict(parse_manifest(path.read_bytes(), name))))
    current = dict(parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md"))
    for name, tables in manifests:
        for file, sha in tables.items():
            assert current.get(file) == sha, f"{name} lists {file}; VERSIONS.md differs"


# ------------------------------------------------ §1.4 the manifest grammar

_H = "0123456789abcdef" * 4
_VALID = (
    "# tables/VERSIONS.md\n"
    "\n"
    "## Source: x\n"
    "\n"
    "- license: y\n"
    "- raw sha256 (x.txt): not-verified-at-runtime\n"
    "\n"
    "## Processed tables\n"
    "\n"
    f"- a.tsv: {_H}\n"
    "  (a note: two leading spaces)\n"
    f"- b_c-d.e.tsv: {_H}\n"
    "\n"
    "## Afterword\n"
    "\n"
    "anything goes here - x.tsv: nothing\n"
)


def test_manifest_grammar_accepts_entries_notes_blanks() -> None:
    tables = parse_manifest(_VALID.encode("utf-8"), "t.md")
    assert list(tables.items()) == [("a.tsv", _H), ("b_c-d.e.tsv", _H)]


def test_manifest_section_runs_to_eof() -> None:
    text = "## Processed tables\n" f"- a.tsv: {_H}"  # no trailing newline
    assert dict(parse_manifest(text.encode(), "t.md")) == {"a.tsv": _H}


def test_real_manifest_parses_to_the_v1_tables_then_the_later_ones() -> None:
    tables = parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md")
    assert tuple(tables) == V1_TABLES + (
        "zh_pinyin.tsv",  # M8
        "ko_dubeolsik.tsv", "ko_hanja.tsv", "ko_hanja_readings.tsv", "ko_en_kengdic.tsv",  # M9
        "ru_jcuken.tsv", "ru_en_freedict.tsv",  # M10
        "zh_cangjie.tsv",  # M13
        "vi_syllables.tsv", "vi_telex.tsv",  # M15
        "vi_vni.tsv",  # M15 stretch
        "zh_eten.tsv", "zh_jyutping.tsv", "ja_kana.tsv",  # M16
        "el_greek.tsv", "el_en_freedict.tsv",  # M17
    )
    v1 = parse_manifest((TABLES / "editions" / "v1.0.md").read_bytes(), "editions/v1.0.md")
    assert tuple(v1) == V1_TABLES


_SECTION = "## Processed tables\n"


@pytest.mark.parametrize(
    "text, why",
    [
        ("# no section\n" f"- a.tsv: {_H}\n", "missing"),
        (_SECTION + "\n  only a note\n\n", "no table entries"),
        (_SECTION + "## Next\n" f"- a.tsv: {_H}\n", "no table entries"),
        (_SECTION + f"- a.tsv: {_H}\n- a.tsv: {_H}\n", "duplicate"),
        (_SECTION + f"- a.tsv: {_H.upper()}\n", "line 2"),
        (_SECTION + f"- a.tsv: {_H[:-1]}\n", "line 2"),
        (_SECTION + f"- a.tsv: {_H}0\n", "line 2"),
        (_SECTION + f"- a.tsv: {_H} \n", "line 2"),
        (_SECTION + f"-  a.tsv: {_H}\n", "line 2"),
        (_SECTION + f"* a.tsv: {_H}\n", "line 2"),
        (_SECTION + f"- a.txt: {_H}\n", "line 2"),
        (_SECTION + f"- raw/a.tsv: {_H}\n", "line 2"),
        (_SECTION + f"- a b.tsv: {_H}\n", "line 2"),
        (_SECTION + f"- a.tsv: {_H}\n (one-space note)\n", "line 3"),
        (_SECTION + f"- a.tsv: {_H}\n\t(tab note)\n", "line 3"),
        (_SECTION + f"- a.tsv: {_H}\n \n", "line 3"),
        (_SECTION + f"- a.tsv: {_H}\n### sub heading\n", "line 3"),
        (_SECTION + f"- a.tsv: {_H}\nfree text\n", "line 3"),
        (_SECTION + f"- a.tsv: {_H}\n" + _SECTION + f"- b.tsv: {_H}\n", "more than one"),
        (_SECTION.replace("\n", "\r\n") + f"- a.tsv: {_H}\r\n", "LF"),
        ("## Processed tables \n" f"- a.tsv: {_H}\n", "missing"),
    ],
)
def test_manifest_grammar_rejects(text: str, why: str) -> None:
    with pytest.raises(TableMismatchError, match=r"editions/v9\.9\.md") as info:
        parse_manifest(text.encode("utf-8"), "editions/v9.9.md")
    assert why in str(info.value)


def test_manifest_must_be_utf8() -> None:
    with pytest.raises(TableMismatchError, match="UTF-8"):
        parse_manifest(_SECTION.encode() + b"- \xff.tsv: " + _H.encode() + b"\n", "m")


def test_edition_file_name_pattern() -> None:
    ok = ["v1.0.md", "v1.1.md", "v10.23.md", "v0.0.md"]
    bad = ["v1.md", "V1.0.md", "v1.0.md.bak", "v1.0.MD", "v1.0.1.md", "1.0.md",
           "v1.0.md\n", "README.md", "v1.x.md", ".v1.0.md", "v1.0.md~"]
    for name in ok:
        assert editions.EDITION_FILE.fullmatch(name), name
    for name in bad:
        assert not editions.EDITION_FILE.fullmatch(name), name


# ------------------------------------------- §1.5 the decoder edition check

def test_shipped_challenges_decode_through_the_edition() -> None:
    for n in (1, 2):
        cipher, key, plain = _challenge(n)
        assert key["tables_sha256"] == V1_SHA
        assert decode(cipher, key) == plain


@pytest.mark.parametrize(
    "sha", ["0" * 64, hashlib.sha256(b"not a manifest").hexdigest(), V1_SHA.upper()]
)
def test_unknown_edition_sha_is_rejected(sha: str) -> None:
    cipher, key, _ = _challenge(1)
    with pytest.raises(TableMismatchError, match="not a known edition"):
        decode(cipher, dict(key, tables_sha256=sha))


@pytest.mark.parametrize("table", V1_TABLES)
def test_flipping_one_byte_of_any_table_names_it(table: str, fresh_root: Path) -> None:
    """07 §10 M7: flip one byte of a table in a fresh root; decoding a key of
    that edition fails naming the table (every listed table is verified,
    not only the ones the key reads)."""
    _flip_one_byte(fresh_root / table)
    cipher, key, _ = _challenge(1)
    with pytest.raises(TableMismatchError, match=re.escape(table)):
        decode(cipher, key)
    case = _corpus_case("sweep-skk-deep-keyed")
    with pytest.raises(TableMismatchError, match=re.escape(table)):
        decode(case["ciphertext"], case["key"])


def test_flipped_table_in_a_subprocess() -> None:
    """The same acceptance check in a brand-new interpreter (no caches at
    all), through the public CLI."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "tables"
        shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
        _flip_one_byte(root / "es_en_freedict.tsv")
        env = dict(os.environ, KEYPATH_TABLES=str(root))
        proc = subprocess.run(
            [sys.executable, "-m", "keypath", "decode", "--key",
             str(ROOT / "puzzles" / "challenge-02" / "key.json"),
             (ROOT / "puzzles" / "challenge-02" / "ciphertext.txt").read_text(encoding="utf-8")],
            capture_output=True, text=True, cwd=ROOT, env=env, timeout=120,
        )
    assert proc.returncode != 0
    assert "es_en_freedict.tsv" in proc.stderr


def test_verification_cache_cannot_mask_a_later_change(fresh_root: Path) -> None:
    cipher, key, plain = _challenge(1)
    assert decode(cipher, key) == plain  # warm every cache for this root
    target = fresh_root / "zh_chars.tsv"
    original = target.read_bytes()
    _flip_one_byte(target)
    with pytest.raises(TableMismatchError, match="zh_chars.tsv"):
        decode(cipher, key)
    st = target.stat()
    target.write_bytes(original)
    os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert decode(cipher, key) == plain


def test_missing_table_is_named(fresh_root: Path) -> None:
    (fresh_root / "es_accent.tsv").unlink()
    cipher, key, _ = _challenge(1)
    with pytest.raises(TableMismatchError, match="es_accent.tsv"):
        decode(cipher, key)


def test_edition_keeps_old_keys_when_versions_md_changes(manifest_root: Path) -> None:
    versions = manifest_root / "VERSIONS.md"
    versions.write_bytes(versions.read_bytes() + b"  (a later note)\n")
    assert V1_SHA not in {_sha(versions.read_bytes())}
    cipher, key, plain = _challenge(1)
    assert decode(cipher, key) == plain  # accepted via editions/v1.0.md (and v1.1.md)
    frozen = [p for p in (manifest_root / "editions").iterdir() if _sha(p.read_bytes()) == V1_SHA]
    assert "v1.0.md" in {p.name for p in frozen}
    for path in frozen:  # every frozen copy of those bytes gone: unknown edition
        path.unlink()
    with pytest.raises(TableMismatchError, match="not a known edition"):
        decode(cipher, key)


def test_stray_files_in_editions_are_ignored(manifest_root: Path) -> None:
    ed = manifest_root / "editions"
    variant = (ed / "v1.0.md").read_bytes() + b"  (variant)\n"
    for stray in ("v1.1.md.bak", "v1.md", "V1.1.md", "notes.md", "v1.1.md~"):
        (ed / stray).write_bytes(variant)
    (ed / "README").write_bytes(b"not a manifest at all\r\n")
    # A directory is not an edition file.  Its name is edition-shaped but can
    # never be a real frozen edition, so freezing a release (v2.0.md, ...)
    # never collides with it (M12 final review).
    stray_dir = ed / "v99.99.md"
    assert not stray_dir.exists() and not (TABLES / "editions" / stray_dir.name).exists()
    stray_dir.mkdir()
    known = known_editions()
    assert _sha(variant) not in known
    committed = {"VERSIONS.md"} | {f"editions/{p.name}" for p in (TABLES / "editions").iterdir()}
    assert all(name in committed for names in known.values() for name in names)
    cipher, key, plain = _challenge(1)
    assert decode(cipher, key) == plain
    with pytest.raises(TableMismatchError, match="not a known edition"):
        decode(cipher, dict(key, tables_sha256=_sha(variant)))


def test_malformed_edition_is_rejected_by_name(manifest_root: Path) -> None:
    bad = (manifest_root / "VERSIONS.md").read_bytes() + b"stray line\n"
    (manifest_root / "editions" / "v9.9.md").write_bytes(bad)
    cipher, key, plain = _challenge(1)
    with pytest.raises(TableMismatchError, match=r"editions/v9\.9\.md.*invalid"):
        decode(cipher, dict(key, tables_sha256=_sha(bad)))
    assert decode(cipher, key) == plain  # other editions are unaffected
    with pytest.raises(TableMismatchError, match=r"editions/v9\.9\.md"):
        verify_edition(_sha(bad))


def test_edition_must_list_every_table_the_key_reads(manifest_root: Path) -> None:
    """§1.5(b): an edition that does not list a table the key's surface
    reads is a KeyValidationError naming the surface and the table.  Encode
    applies the same rule to the edition it mints against (M8 review):
    it raises EncodeError, so the key under test is minted before the
    manifest edit and then stamped with the edited manifest's sha256."""
    ja = encode("東京", source_language="ja")
    versions = manifest_root / "VERSIONS.md"
    text = versions.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^- ja_skk\.tsv: [0-9a-f]{64}\n", "", text)
    versions.write_bytes(text.encode("utf-8"))
    key = dict(ja.key, tables_sha256=_sha(versions.read_bytes()))
    with pytest.raises(KeyValidationError, match=r"ja_romaji.*ja_skk\.tsv"):
        decode(ja.ciphertext, key)
    with pytest.raises(EncodeError, match=r"ja_romaji.*ja_skk\.tsv"):
        encode("東京", source_language="ja")
    zh = encode("你好", source_language="zh")
    assert decode(zh.ciphertext, zh.key) == "你好"
    en_zh = encode("hello", source_language="en", route_language="zh")
    assert en_zh.key["segments"][0]["route"][0] == "translate:en>zh"
    assert decode(en_zh.ciphertext, en_zh.key) == "hello"


def test_edition_must_list_every_table_a_hop_reads(manifest_root: Path) -> None:
    result = encode("hola", source_language="es", route_language="en")
    versions = manifest_root / "VERSIONS.md"
    text = versions.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^- es_en_freedict\.tsv: [0-9a-f]{64}\n", "", text)
    versions.write_bytes(text.encode("utf-8"))
    key = dict(result.key, tables_sha256=_sha(versions.read_bytes()))
    with pytest.raises(KeyValidationError, match=r"es>en.*es_en_freedict\.tsv"):
        decode(result.ciphertext, key)
    with pytest.raises(EncodeError, match=r"es>en.*es_en_freedict\.tsv"):
        encode("hola", source_language="es", route_language="en")


# ------------------------------------------------ §1.6 path-keyed caches

def test_no_path_blind_single_slot_caches() -> None:
    for path in sorted((ROOT / "keypath").rglob("*.py")):
        assert "lru_cache(maxsize=1)" not in path.read_text(encoding="utf-8"), path


def test_layout_maps_follow_the_tables_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Warm each layout's derived maps on the repo tables, switch the root to
    a copy with an altered layout table, and the layout must follow."""
    assert zh_daqian.reading_for_keys("su3") == "ㄋㄧˇ"
    assert es_accent.word_for_keys("an1o") == "año"
    assert ja_romaji.romaji_to_kana("toukyou") == "とうきょう"

    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    daqian = (root / "zh_daqian.tsv").read_text(encoding="utf-8")
    (root / "zh_daqian.tsv").write_bytes(
        daqian.replace("ㄋ\ts\n", "ㄋ\tS\n").encode("utf-8")
    )
    accent = (root / "es_accent.tsv").read_text(encoding="utf-8")
    (root / "es_accent.tsv").write_bytes(accent.replace("n\t1\tñ\n", "n\t2\tñ\n").encode())
    romaji = (root / "ja_romaji.tsv").read_text(encoding="utf-8")
    (root / "ja_romaji.tsv").write_bytes(romaji.replace("と\tto\n", "と\ttt\n").encode())

    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert zh_daqian.reading_for_keys("Su3") == "ㄋㄧˇ"
    assert es_accent.word_for_keys("an2o") == "año"
    assert ja_romaji.kana_to_romaji("と") == "tt"

    monkeypatch.delenv("KEYPATH_TABLES")
    assert zh_daqian.reading_for_keys("su3") == "ㄋㄧˇ"
    assert es_accent.word_for_keys("an1o") == "año"
    assert ja_romaji.kana_to_romaji("と") == "to"


def test_table_cache_key_is_the_resolved_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from keypath import tables

    link = tmp_path / "link"
    link.symlink_to(TABLES, target_is_directory=True)
    monkeypatch.setenv("KEYPATH_TABLES", str(link))
    assert tables.table_path("zh_chars.tsv") == str((TABLES / "zh_chars.tsv").resolve())
    assert tables.zh_chars() is tables._load_zh_chars(tables.table_path("zh_chars.tsv"))


def _root_copy(dest: Path) -> Path:
    shutil.copytree(TABLES, dest, ignore=shutil.ignore_patterns("raw"))
    return dest


def test_retargeting_the_root_symlink_is_followed_in_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """§1.6: a root selected through a symlink (`current -> release`) that is
    retargeted mid-process must be verified and read at its NEW target: a
    corrupted new target fails naming the table, never decodes from the old
    files' memoized paths."""
    good = _root_copy(tmp_path / "good")
    bad = _root_copy(tmp_path / "bad")
    _flip_one_byte(bad / "zh_chars.tsv")
    current = tmp_path / "current"
    current.symlink_to("good", target_is_directory=True)
    monkeypatch.setenv("KEYPATH_TABLES", str(current))
    cipher, key, plain = _challenge(1)
    assert decode(cipher, key) == plain
    current.unlink()
    current.symlink_to("bad", target_is_directory=True)
    with pytest.raises(TableMismatchError, match="zh_chars.tsv"):
        decode(cipher, key)
    current.unlink()
    current.symlink_to(good.name, target_is_directory=True)
    assert decode(cipher, key) == plain


def test_atomic_release_swap_then_removing_the_old_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The usual atomic deploy: `current -> rel1`; os.replace a new symlink
    to rel2 over it; delete rel1.  Later decodes read rel2, not rel1's
    (deleted) memoized paths."""
    rel1 = _root_copy(tmp_path / "rel1")
    _root_copy(tmp_path / "rel2")
    current = tmp_path / "current"
    current.symlink_to("rel1", target_is_directory=True)
    monkeypatch.setenv("KEYPATH_TABLES", str(current))
    cipher, key, plain = _challenge(1)
    assert decode(cipher, key) == plain
    staged = tmp_path / "current.new"
    staged.symlink_to("rel2", target_is_directory=True)
    os.replace(staged, current)
    shutil.rmtree(rel1)
    assert decode(cipher, key) == plain
    result = encode("你好")
    assert decode(result.ciphertext, result.key) == "你好"


# ------------------------------------------------------ §1.10 line endings

def test_no_carriage_returns_under_tables() -> None:
    for path in sorted(TABLES.rglob("*")):
        rel = path.relative_to(TABLES)
        if rel.parts[0] == "raw" or not path.is_file():
            continue
        assert b"\r" not in path.read_bytes(), rel


def test_gitattributes_marks_frozen_paths_binary_safe() -> None:
    lines = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    rules = {tuple(line.split()) for line in lines if line and not line.startswith("#")}
    for pattern in ("tables/**", "puzzles/**", "tests/golden/**", "demo/index.html"):
        assert (pattern, "-text") in rules, pattern
