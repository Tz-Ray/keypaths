"""keypath.tables loaders for the M17 Greek tables (docs/10 §7.1, §7.3, §1.6).

Each loader reads one fixed file name under tables_dir() and caches by the
resolved table path.  el_en_freedict.tsv has ru_en_freedict.tsv's format:
each headword's el→en list (already in en-Zipf-desc order) and its baked
Zipf(el); the en→el reverse index is derived at load time: for an English
translation, the headwords listing it by Zipf(el) desc, then code point.
The synthetic tests use tiny tables in temp roots; the committed-table
tests pin docs/10 §7.3's goldens.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from keypath import tables
from keypath.errors import TableMismatchError


def _root(tmp_path: Path, name: str) -> Path:
    root = tmp_path / name
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    return root


def _write(root: Path, table: str, text: str) -> None:
    (root / table).write_bytes(text.encode("utf-8"))


EL_EN = (
    "# el\tzipf_el_millis\ten translations\n"
    "γάτα\t4500\tqueen/cat\n"
    "γάτος\t3520\tcat/tomcat\n"
    "γατί\t3130\tcat/kitten\n"
    "όμως\t3130\tbut/cat\n"
    "ομως\t3130\tcat\n"
    "ακόμα\t0\tcat\n"
)


def test_el_en_lists_zipf_and_the_en_to_el_reverse_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, "t")
    _write(root, "el_en_freedict.tsv", EL_EN)
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    table = tables.el_en()
    assert table.translations_by_el["γάτα"] == ("queen", "cat")
    assert list(table.translations_by_el) == ["γάτα", "γάτος", "γατί", "όμως", "ομως", "ακόμα"]
    assert dict(table.zipf_by_el) == {"γάτα": 4500, "γάτος": 3520, "γατί": 3130, "όμως": 3130,
                                      "ομως": 3130, "ακόμα": 0}
    # Zipf(el) desc; ties by code point: γ (U+03B3) < ο (U+03BF) < ό (U+03CC)
    assert table.candidates_by_en["cat"] == ("γάτα", "γάτος", "γατί", "ομως", "όμως", "ακόμα")
    assert table.candidates_by_en["queen"] == ("γάτα",)
    assert "tom" not in table.candidates_by_en  # keyed by whole translations


def test_el_en_first_row_wins_and_bad_rows_are_table_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, "t")
    _write(root, "el_en_freedict.tsv", "# h\nγάτα\t1\tcat\nγάτα\t2\tqueen\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert dict(tables.el_en().zipf_by_el) == {"γάτα": 1}
    bad = _root(tmp_path, "bad")
    _write(bad, "el_en_freedict.tsv", "# h\nγάτα\t1\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(bad))
    with pytest.raises(TableMismatchError, match="el_en_freedict.tsv.*docs/10 §7.3"):
        tables.el_en()


def test_el_greek_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path, "t")
    _write(root, "el_greek.tsv", "# letter\tkeys\nα\ta\nά\t;a\nΐ\tWi\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    table = tables.el_greek()
    assert list(table.keys_by_letter.items()) == [("α", "a"), ("ά", ";a"), ("ΐ", "Wi")]
    bad = _root(tmp_path, "bad")
    _write(bad, "el_greek.tsv", "# letter\tkeys\nα\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(bad))
    with pytest.raises(TableMismatchError, match="el_greek.tsv.*docs/10 §7.1"):
        tables.el_greek()


@pytest.mark.parametrize(
    "loader, table, rows",
    [
        (tables.el_greek, "el_greek.tsv", ("α\ta\n", "α\tb\n")),
        (tables.el_en, "el_en_freedict.tsv", ("γάτα\t1\tcat\n", "γάτα\t1\tqueen\n")),
    ],
)
def test_loaders_follow_the_root_and_name_a_missing_table(
    loader: object, table: str, rows: tuple[str, str], tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a = _root(tmp_path, "a")
    b = _root(tmp_path, "b")
    _write(a, table, "# h\n" + rows[0])
    _write(b, table, "# h\n" + rows[1])
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    first = loader()  # type: ignore[operator]
    monkeypatch.setenv("KEYPATH_TABLES", str(b))
    second = loader()  # type: ignore[operator]
    assert first != second  # path-keyed caches: never a stale derivation (07 §1.6)
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    assert loader() == first  # type: ignore[operator]
    empty = _root(tmp_path, "empty")
    monkeypatch.setenv("KEYPATH_TABLES", str(empty))
    with pytest.raises(TableMismatchError, match=rf"table {table} cannot be read"):
        loader()  # type: ignore[operator]


def test_el_greek_at_is_the_path_level_loader() -> None:
    assert tables.el_greek_at(tables.table_path("el_greek.tsv")) == tables.el_greek()


# ------------------------------------------------ the committed tables

@pytest.mark.parametrize(
    "word, keys",
    [("καλημέρα", "kalhm;era"), ("ευχαριστώ", "eyxarist;v"), ("θάλασσα", "u;alassa"),
     ("ωραίος", "vra;iow"), ("καΐκι", "kaWiki"), ("ψυχή", "cyx;h"), ("σκύλος", "sk;ylow"),
     ("προϊόν", "pro:i;on"), ("οδος", "odow")],
)
def test_committed_el_greek_types_the_s7_1_goldens(word: str, keys: str) -> None:
    by = tables.el_greek().keys_by_letter
    assert len(by) == 36
    assert "".join(by[ch] for ch in word) == keys


def test_committed_el_en_goldens() -> None:
    """docs/10 §7.3: θάλασσα → [sea]; φίλος → [friend, mate, buddy]; γάτα →
    [queen, cat] (the documented rank-0 quirk); en→el cat → [γάτα, γάτος,
    γατί].  So en `cat` reaches γάτα at index 1 of its 2-item el→en list
    (the list an en>el record points into), `sea` θάλασσα at 0 of 1 and
    `friend` φίλος at 0 of 3."""
    table = tables.el_en()
    assert table.translations_by_el["θάλασσα"] == ("sea",)
    assert table.translations_by_el["φίλος"] == ("friend", "mate", "buddy")
    assert table.translations_by_el["γάτα"] == ("queen", "cat")
    assert table.candidates_by_en["cat"] == ("γάτα", "γάτος", "γατί")
    assert table.translations_by_el["γάτα"].index("cat") == 1
    assert table.candidates_by_en["sea"][0] == "θάλασσα"
    assert table.candidates_by_en["friend"][0] == "φίλος"
    assert (table.zipf_by_el["θάλασσα"], table.zipf_by_el["φίλος"],
            table.zipf_by_el["γάτα"]) == (5120, 4860, 4500)


def test_committed_el_en_facts() -> None:
    table = tables.el_en()
    assert len(table.translations_by_el) == len(table.zipf_by_el) == 34_383
    assert sum(len(t) for t in table.translations_by_el.values()) == 51_205
    assert len(table.candidates_by_en) == 35_854
    # final-ς headwords got a Zipf(el) (zipf_frequency folds ς to σ)
    assert table.zipf_by_el["φίλος"] > 0 and table.zipf_by_el["ωραίος"] > 0
