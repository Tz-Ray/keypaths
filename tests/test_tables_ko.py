"""keypath.tables loaders for the M9 Korean tables (docs/07 §6, §1.6).

Each loader reads one fixed file name under tables_dir() and caches by the
resolved table path.  The en→ko candidate order is derived at load time
(like CC-CEDICT's): match class judged per raw kengdic row (exact /
first piece of some row / any other piece), then Zipf(ko) desc, then code
point.  These tests use tiny synthetic tables in temp roots.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from keypath import tables
from keypath.errors import TableMismatchError


def _root(tmp_path: Path, name: str, text: str) -> Path:
    root = tmp_path / name
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    return root


def _write(root: Path, table: str, text: str) -> None:
    (root / table).write_text(text, encoding="utf-8")


KENGDIC = (
    "# surface\tzipf_ko_x100\tfirst_pieces\tglosses (tab-separated; merged in ascending id order)\n"
    "사과\t491\t0,1\tapology\tapple\tfruit\tapple pie\n"
    "능금\t0\t0\tapple\n"
    "배\t560\t0,1\tpear\tship\tbelly\n"
    "가\t700\t0\tthe edge\tapple of discord\n"
    "나\t700\t0\tred apple\n"
    "다\t0\t0\tto go\n"
)


def test_kengdic_lists_zipf_and_the_en_to_ko_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path, "t", "")
    _write(root, "ko_en_kengdic.tsv", KENGDIC)
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    table = tables.kengdic()
    assert table.glosses_by_surface["사과"] == ("apology", "apple", "fruit", "apple pie")
    assert table.glosses_by_surface["다"] == ("to go",)
    assert table.zipf_by_surface == {"사과": 491, "능금": 0, "배": 560, "가": 700, "나": 700, "다": 0}
    # apple: exact in 사과 (491) and 능금 (0) -> class 0 by Zipf desc; then
    # 나 (first piece 'red apple', class 1); then 가 ('apple of discord' is
    # no row's first piece, class 2).  사과's 'apple pie' does not demote it.
    assert table.candidates_by_en["apple"] == ("사과", "능금", "나", "가")
    # 'belly' is 배's third piece (not first): class 2; 'ship' is a first piece
    assert table.candidates_by_en["ship"] == ("배",)
    assert table.candidates_by_en["to"] == ("다",)
    assert table.candidates_by_en["go"] == ("다",)
    assert "the" in table.candidates_by_en  # the article is only stripped at the start
    assert table.candidates_by_en["edge"] == ("가",)


def test_en_to_ko_ties_break_by_code_point(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path, "t", "")
    _write(root, "ko_en_kengdic.tsv", "# h\n하\t100\t0\tx\n가\t100\t0\tx\n나\t200\t0\tx\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert tables.kengdic().candidates_by_en["x"] == ("나", "가", "하")


def test_hanja_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path, "t", "")
    _write(root, "ko_hanja.tsv", "# h\n배\t北\t달아날\n북\t北\t북녘 북\n북\t卜\t\n시\t十\t\n십\t十\t열 십\n")
    _write(root, "ko_hanja_readings.tsv", "# h\n北\t북\n卜\t북\n十\t십\n十月\t시월\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    hanja = tables.ko_hanja()
    assert hanja.candidates_by_syllable == {"배": ("北",), "북": ("北", "卜"), "시": ("十",),
                                            "십": ("十",)}
    assert hanja.syllables_by_char == {"北": ("배", "북"), "卜": ("북",), "十": ("시", "십")}
    assert hanja.gloss_by_pair[("북", "卜")] == ""
    readings = tables.ko_hanja_readings()
    assert readings.primary_by_char == {"北": "북", "卜": "북", "十": "십"}
    assert readings.reading_by_word == {"十月": "시월"}
    assert readings.reading("十月") == "시월"
    assert readings.reading("十北") == "십북"
    assert readings.reading("北") == "북"
    assert readings.reading("月") is None


def test_dubeolsik_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path, "t", "")
    _write(root, "ko_dubeolsik.tsv", "# jamo\tkeys\nㅂ\tq\nㅘ\thk\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert tables.ko_dubeolsik().keys_by_jamo == {"ㅂ": "q", "ㅘ": "hk"}


def test_committed_dubeolsik_table() -> None:
    keys = tables.ko_dubeolsik().keys_by_jamo
    assert len(keys) == 51
    assert (keys["ㅂ"], keys["ㅃ"], keys["ㅘ"], keys["ㄳ"], keys["ㅖ"]) == ("q", "Q", "hk", "rt", "P")


@pytest.mark.parametrize(
    "loader, table",
    [
        (tables.ko_dubeolsik, "ko_dubeolsik.tsv"),
        (tables.ko_hanja, "ko_hanja.tsv"),
        (tables.ko_hanja_readings, "ko_hanja_readings.tsv"),
        (tables.kengdic, "ko_en_kengdic.tsv"),
    ],
)
def test_loaders_follow_the_root_and_name_a_missing_table(
    loader: object, table: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = _root(tmp_path, "a", "")
    b = _root(tmp_path, "b", "")
    rows = {
        "ko_dubeolsik.tsv": ("ㅂ\tq\n", "ㅂ\tQ\n"),
        "ko_hanja.tsv": ("북\t北\t\n", "배\t北\t\n"),
        "ko_hanja_readings.tsv": ("北\t북\n", "北\t배\n"),
        "ko_en_kengdic.tsv": ("배\t1\t0\tpear\n", "배\t1\t0\tship\n"),
    }[table]
    _write(a, table, "# h\n" + rows[0])
    _write(b, table, "# h\n" + rows[1])
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    first = loader()  # type: ignore[operator]
    monkeypatch.setenv("KEYPATH_TABLES", str(b))
    second = loader()  # type: ignore[operator]
    assert first != second  # path-keyed caches: never a stale derivation (07 §1.6)
    monkeypatch.setenv("KEYPATH_TABLES", str(a))
    assert loader() == first  # type: ignore[operator]
    empty = _root(tmp_path, "empty", "")
    monkeypatch.setenv("KEYPATH_TABLES", str(empty))
    with pytest.raises(TableMismatchError, match=rf"table {table} cannot be read"):
        loader()  # type: ignore[operator]
