"""Vietnamese Telex layout (docs/10 §6.1, §6.3-§6.5, §8.2): keypath.layouts.vi_telex.

- E (§6.3): each letter of a syllable in order: its base letter, then its
  modifier key if it is modified (`aa aw ee oo ow uw dd`), then its tone
  key (`s f r x j`) if it carries the tone.  The key string records where
  the mark sits: hòa `hofa`, hoà `hoaf`.
- D (§6.4): one pinned left-to-right pass over the chunk's keys: modify
  the last cell if it is unmodified and untoned and (its base, k) is a
  modifier pair; else tone the last cell if its base is a vowel, k is a
  tone key and no cell has a tone yet; else a new cell for a letter; else
  undefined.
- A unit (§6.5) is well-formed iff D(c) is defined, D(c) ∈ G and
  E(D(c)) = c; it reads D(c).  A rejection names the first failed
  condition with §8.2's fixed text, built only from the chunk, D and E.
- The maps are keyed by the resolved table paths (07 §1.6).
"""
from __future__ import annotations

import itertools
import re
import shutil
import time
import unicodedata
from pathlib import Path

import pytest

from keypath.errors import LayoutError, TableMismatchError
from keypath.layouts import vi_keys, vi_telex
from keypath.tables import vi_syllables
from keypath.tables import vi_telex as telex_table

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
LOWER = "abcdefghijklmnopqrstuvwxyz"

# docs/10 §6.6, the Telex column: one syllable per row (the multi-word rows
# are split into their words, each its own unit).
GOLDENS = {
    "việt": "vieejt", "người": "nguwowfi", "đường": "dduwowfng", "quốc": "quoosc",
    "gì": "gif", "hòa": "hofa", "hoà": "hoaf", "thủy": "thury", "thuỷ": "thuyr",
    "tiếng": "tieesng", "được": "dduwowjc", "phở": "phowr", "xin": "xin",
    "chào": "chafo", "cảm": "carm", "ơn": "own", "nam": "nam", "tôi": "tooi",
    "có": "cos", "chúc": "chusc", "mừng": "muwfng", "năm": "nawm", "mới": "mowsi",
}


# ============================================================== registration

def test_the_layout_record() -> None:
    assert vi_telex.LAYOUT_ID == "vi_telex"
    assert vi_telex.TABLE_FILE == "vi_telex.tsv"
    assert vi_keys.SYLLABLES_FILE == "vi_syllables.tsv"
    assert vi_telex.ALPHABET == frozenset(LOWER)  # docs/10 §3.1
    assert vi_telex.INFO.id == "vi_telex"
    assert "Telex" in vi_telex.INFO.title


# ===================================================================== E

@pytest.mark.parametrize(("syllable", "keys"), GOLDENS.items())
def test_e_types_the_s6_6_goldens(syllable: str, keys: str) -> None:
    assert vi_telex.keys_for_syllable(syllable) == keys
    assert vi_telex.syllable_for_keys(keys) == syllable


def test_the_key_string_records_where_the_mark_sits() -> None:
    """§6.3: both placement styles are typeable and distinct."""
    assert (vi_telex.keys_for_syllable("hòa"), vi_telex.keys_for_syllable("hoà")) == (
        "hofa", "hoaf")
    assert (vi_telex.keys_for_syllable("thủy"), vi_telex.keys_for_syllable("thuỷ")) == (
        "thury", "thuyr")


@pytest.mark.parametrize("word", [
    "viêt", "hồc", "cat", "top", "sat", "mat", "it", "not",  # stop coda, no sắc/nặng
    "xoong", "boong", "moóc", "voọc", "coong",               # the oo rhymes (§6.5)
    "is", "of", "with", "you", "đắk", "kitô", "xyz", "",
])
def test_e_is_defined_only_on_g(word: str) -> None:
    assert word not in vi_syllables().grammar
    with pytest.raises(LayoutError, match="not a syllable of G"):
        vi_telex.keys_for_syllable(word)


def test_e_normalizes_nothing() -> None:
    """E takes the NFC syllable as given (normalization is the language's,
    before tokenizing): a decomposed spelling is not in G."""
    decomposed = unicodedata.normalize("NFD", "việt")
    with pytest.raises(LayoutError):
        vi_telex.keys_for_syllable(decomposed)


def test_letter_keys_types_any_string_of_vi_letters() -> None:
    """E letter by letter, off G too (the §8.2 (c) guard reads it)."""
    assert vi_telex.letters_keys("viêtj") == "vieetj"
    assert vi_telex.letters_keys("xông") == "xoong"
    assert vi_telex.letters_keys("áa") == "asa"
    assert vi_telex.letters_keys("") == ""
    with pytest.raises(LayoutError, match="not a Vietnamese letter"):
        vi_telex.letters_keys("ví")


# ===================================================================== D

@pytest.mark.parametrize(("chunk", "text"), [
    ("vieejt", "việt"), ("hofa", "hòa"), ("hoaf", "hoà"), ("dd", "đ"), ("ddd", "đd"),
    ("aaa", "âa"),        # rule 1 only on an unmodified cell
    ("as", "á"), ("ass", "ás"),   # one tone per chunk
    ("asas", "áas"),      # a later vowel takes no second tone
    ("asa", "áa"),        # rule 1 only on an untoned cell
    ("asw", "áw"),
    ("aas", "ấ"), ("aws", "ắ"), ("saj", "sạ"), ("sa", "sa"),
    ("bs", "bs"),         # rule 2 only after a vowel
    ("ts", "ts"), ("dds", "đs"),
    ("xoong", "xông"), ("is", "í"), ("of", "ò"), ("uow", "uơ"), ("w", "w"),
    ("dduwowfng", "đường"), ("xooong", "xôong"), ("tieengs", "tiêngs"),
    ("uwow", "ươ"), ("owa", "ơa"), ("ys", "ý"), ("yr", "ỷ"),
    ("", ""),
])
def test_d_is_the_s6_4_pass(chunk: str, text: str) -> None:
    assert vi_telex.decode_keys(chunk) == text
    assert unicodedata.is_normalized("NFC", text)


@pytest.mark.parametrize("chunk", ["a1", "1", "A", "viêt", " "])
def test_d_is_undefined_off_the_letters(chunk: str) -> None:
    """Rule 4: a key that is no letter (the surface's alphabet check stops
    these before D on Telex)."""
    with pytest.raises(LayoutError, match="cannot follow"):
        vi_telex.decode_keys(chunk)


def test_d_undefined_names_the_key_and_its_position() -> None:
    with pytest.raises(LayoutError) as exc:
        vi_telex.decode_keys("vie6t")
    assert str(exc.value) == (
        "key '6' at position 3 cannot follow 'vie' (Telex types only the letters a-z)")


def _fold_step(chunk: str) -> str | None:
    """D by folding the public `step` over the chunk, None where undefined."""
    maps = vi_telex.SCHEME.maps()
    cells: tuple[vi_keys.Cell, ...] = ()
    for key in chunk:
        after = vi_telex.SCHEME.step(cells, key, maps)
        if after is None:
            return None
        cells = after
    return vi_keys.cells_text(cells)


def test_decode_keys_is_the_fold_of_step() -> None:
    """`decode_keys` folds the same rules as `step` over one list changed in
    place (M15 review): the two agree, undefined included, on every chunk
    of length <= 4 over abdeosfwjxz."""
    maps = vi_telex.SCHEME.maps()
    checked = 0
    for n in range(5):
        for letters in itertools.product('abdeosfwjxz', repeat=n):
            chunk = "".join(letters)
            try:
                got: str | None = vi_telex.decode_keys(chunk, maps)
            except LayoutError:
                got = None
            assert got == _fold_step(chunk), chunk
            checked += 1
    assert checked == 16105


@pytest.mark.parametrize("chunk", ["b" * 50_000, "as" + "b" * 50_000, "aw" * 25_000],
                         ids=["b", "as+b", "aw"])
def test_d_is_linear_in_the_chunk(chunk: str) -> None:
    """M15 review: D rebuilt every cell on every key, so a forged key naming
    a 50,000-key unit stalled decode, trace and lookup for about 50 s.  The
    fold is linear (about 0.01 s here); the bound is loose so that a slow
    runner cannot flake it and a quadratic D cannot pass it."""
    start = time.perf_counter()
    with pytest.raises(LayoutError, match="is not a syllable of G"):
        vi_telex.syllable_for_keys(chunk)
    assert time.perf_counter() - start < 2.0


# ========================================================= well-formedness

def test_the_s8_2_rejection_for_vieetj() -> None:
    """§8.2 (b): D(vieetj) = viêtj is not in G; the example is constant text."""
    with pytest.raises(LayoutError) as exc:
        vi_telex.syllable_for_keys("vieetj")
    assert str(exc.value) == (
        "D(vieetj) = viêtj is not a syllable of G; canonical Telex types a vowel's "
        "tone key right after that vowel and its modifier key (e.g. việt = vieejt)")


def test_the_example_is_e_of_viet() -> None:
    assert vi_telex.SCHEME.example == "vieejt" == vi_telex.keys_for_syllable("việt")


@pytest.mark.parametrize(("chunk", "text"), [
    ("xoong", "xông"), ("xooong", "xôong"), ("tieengs", "tiêngs"), ("w", "w"),
    ("tw", "tw"), ("hoaff", "hoàf"), ("vietej", "vietẹ"), ("cat", "cat"),
    ("lheu", "lheu"),
])
def test_rejections_name_d_of_the_chunk(chunk: str, text: str) -> None:
    """Undo escapes, lone-w = ư, marks typed late and toneless checked
    syllables are not canonical Telex (§6.5), except where D(c) ∈ G:
    `xoong` decodes to xông."""
    if text in vi_syllables().grammar:
        assert vi_telex.syllable_for_keys(chunk) == text
        return
    with pytest.raises(LayoutError) as exc:
        vi_telex.syllable_for_keys(chunk)
    assert str(exc.value).startswith(f"D({chunk}) = {text} is not a syllable of G; ")


def test_xoong_is_is_and_of_read_as_other_syllables() -> None:
    """§6.5: a chunk may be well-formed while the same letters as text are not."""
    assert [vi_telex.syllable_for_keys(c) for c in ("xoong", "is", "of")] == ["xông", "í", "ò"]


def test_the_c_guard_cannot_fire_on_the_s8_2_chunks() -> None:
    """§8.2 (c): E(D(c)) = c whenever D(c) is defined, on every Telex chunk
    of length ≤ 5 (12,356,630 chunks; D is defined on all of them, since
    every key is a letter).

    Up to length 3 through the public D and E.  Then every chunk by a
    depth-first walk that folds D's own `step` over the keys, sharing each
    prefix's cells (`decode_keys` folds the same rules; the two agree, see
    test_decode_keys_is_the_fold_of_step), and types D(c)
    letter by letter with E's own per-letter keys, sharing the keys of the
    letters before the last cell (a cell's letter is one code point, so the
    NFC concatenation of the cells is the concatenation of their letters)."""
    maps = vi_telex.SCHEME.maps()
    for n in range(1, 4):
        for letters in itertools.product(LOWER, repeat=n):
            chunk = "".join(letters)
            text = vi_telex.decode_keys(chunk, maps)
            assert vi_telex.letters_keys(text, maps) == chunk

    step, keys_by_letter = vi_telex.SCHEME.step, maps.keys_by_letter
    cell_keys: dict[vi_keys.Cell, str] = {}

    def keys_of(cell: vi_keys.Cell) -> str:
        keys = cell_keys.get(cell)
        if keys is None:
            letter = vi_keys.cells_text((cell,))
            assert len(letter) == 1, cell
            keys = cell_keys[cell] = keys_by_letter[letter]
        return keys

    def walk(cells: tuple[vi_keys.Cell, ...], chunk: str, head: str, depth: int) -> int:
        """head: E of the letters of every cell but the last."""
        checked = 0
        for key in LOWER:
            after = step(cells, key, maps)
            assert after is not None
            typed = chunk + key
            grown = head + keys_of(cells[-1]) if len(after) > len(cells) and cells else head
            if grown + keys_of(after[-1]) != typed:
                raise AssertionError(f"E(D({typed})) = {grown + keys_of(after[-1])}")
            checked += 1
            if depth < 5:
                checked += walk(after, typed, grown, depth + 1)
        return checked

    assert walk((), "", "", 1) == sum(26**n for n in range(1, 6)) == 12_356_630
    assert len(cell_keys) == 93   # every cell D builds is one of the 93 vi letters


def test_an_empty_unit_is_malformed() -> None:
    with pytest.raises(LayoutError, match="empty unit"):
        vi_telex.syllable_for_keys("")


# ================================================================ keyboard

def test_keyboard_map_is_the_telex_table() -> None:
    lines = vi_telex.INFO.keyboard_map()
    text = "\n".join(lines)
    assert "vi_telex.tsv" in text and "vi_syllables.tsv" in text
    for name, keys in telex_table().keys_by_name.items():
        assert f"{keys} {name}" in text, name
    assert "111,003 syllables" in text
    assert "hòa = hofa" in text and "hoà = hoaf" in text and "việt = vieejt" in text
    assert vi_telex.INFO.keyboard_map() == lines  # deterministic


# ============================================================= tables root

def _root(tmp_path: Path, telex: str | None = None) -> Path:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    shutil.copyfile(TABLES / "vi_syllables.tsv", root / "vi_syllables.tsv")
    (root / "vi_telex.tsv").write_text(
        telex if telex is not None else (TABLES / "vi_telex.tsv").read_text(encoding="utf-8"),
        encoding="utf-8")
    return root


def test_layout_follows_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """07 §1.6: the derived maps are keyed by the resolved table paths — a
    root whose table types ngã with `z` is followed, and the repo's comes back."""
    committed = (TABLES / "vi_telex.tsv").read_text(encoding="utf-8")
    assert "ngã\tx\n" in committed
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, committed.replace("ngã\tx\n", "ngã\tz\n"))))
    assert vi_telex.keys_for_syllable("mãi") == "mazi"
    assert vi_telex.syllable_for_keys("mazi") == "mãi"
    assert vi_telex.decode_keys("maxi") == "maxi"
    monkeypatch.delenv("KEYPATH_TABLES")
    assert vi_telex.keys_for_syllable("mãi") == "maxi"
    assert vi_telex.decode_keys("mazi") == "mazi"


def test_a_missing_table_is_a_table_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path)
    (root / "vi_telex.tsv").unlink()
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=re.escape("vi_telex.tsv")):
        vi_telex.syllable_for_keys("vieejt")


def test_a_table_with_a_clashing_modifier_pair_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two modified letters on one (base, modifier) pair would make D
    ambiguous: the layout refuses the table, naming it."""
    committed = (TABLES / "vi_telex.tsv").read_text(encoding="utf-8")
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, committed.replace("ă\taw\n", "ă\taa\n"))))
    with pytest.raises(LayoutError, match=r"vi_telex\.tsv.*'aa'"):
        vi_telex.decode_keys("aa")
