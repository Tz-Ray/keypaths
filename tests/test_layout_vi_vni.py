"""Vietnamese VNI layout (docs/10 §6.1, §6.3-§6.5, §8.2): keypath.layouts.vi_vni.

- E (§6.3): each letter of a syllable in order: its base letter, then its
  modifier digit if it is modified (`a6 a8 e6 o6 o7 u7 d9`), then its tone
  digit (`1` sắc, `2` huyền, `3` hỏi, `4` ngã, `5` nặng) if it carries the
  tone.  The key string records where the mark sits: hòa `ho2a`, hoà
  `hoa2`.
- D (§6.4): the one pinned left-to-right pass Telex uses, over the VNI
  table: modify the last cell if it is unmodified and untoned and (its
  base, k) is a modifier pair; else tone the last cell if its base is a
  vowel, k is a tone digit and no cell has a tone yet; else a new cell for
  a letter; else undefined (an unconsumed digit).
- A unit (§6.5) is well-formed iff D(c) is defined, D(c) ∈ G and
  E(D(c)) = c; it reads D(c).  A rejection names the first failed
  condition with §8.2's fixed text; on VNI rule (a) fires (`vie55`).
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
from keypath.layouts import vi_keys, vi_telex, vi_vni
from keypath.tables import vi_syllables
from keypath.tables import vi_vni as vni_table

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
LOWER = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "123456789"

# docs/10 §6.6, the VNI column: one syllable per row (the multi-word rows
# are split into their words, each its own unit).
GOLDENS = {
    "việt": "vie65t", "người": "ngu7o72i", "đường": "d9u7o72ng", "quốc": "quo61c",
    "gì": "gi2", "hòa": "ho2a", "hoà": "hoa2", "thủy": "thu3y", "thuỷ": "thuy3",
    "tiếng": "tie61ng", "được": "d9u7o75c", "phở": "pho73", "xin": "xin",
    "chào": "cha2o", "cảm": "ca3m", "ơn": "o7n", "nam": "nam", "tôi": "to6i",
    "có": "co1", "chúc": "chu1c", "mừng": "mu72ng", "năm": "na8m", "mới": "mo71i",
}
# Chunks of length ≤ 4 over the VNI alphabet on which D is defined, of the
# 1,544,760 (35 + 35² + 35³ + 35⁴); measured 2026-09-28.
DEFINED_UP_TO_4 = 554_310


# ============================================================== registration

def test_the_layout_record() -> None:
    assert vi_vni.LAYOUT_ID == "vi_vni"
    assert vi_vni.TABLE_FILE == "vi_vni.tsv"
    assert vi_vni.ALPHABET == frozenset(LOWER + DIGITS)  # docs/10 §3.1: a-z 1-9
    assert vi_vni.INFO.id == "vi_vni"
    assert "VNI" in vi_vni.INFO.title
    assert vi_vni.SCHEME.name == "VNI"


# ===================================================================== E

@pytest.mark.parametrize(("syllable", "keys"), GOLDENS.items())
def test_e_types_the_s6_6_goldens(syllable: str, keys: str) -> None:
    assert vi_vni.keys_for_syllable(syllable) == keys
    assert vi_vni.syllable_for_keys(keys) == syllable


def test_the_key_string_records_where_the_mark_sits() -> None:
    """§6.3: both placement styles are typeable and distinct."""
    assert (vi_vni.keys_for_syllable("hòa"), vi_vni.keys_for_syllable("hoà")) == (
        "ho2a", "hoa2")
    assert (vi_vni.keys_for_syllable("thủy"), vi_vni.keys_for_syllable("thuỷ")) == (
        "thu3y", "thuy3")


def test_vni_and_telex_share_g_and_differ_only_in_the_marks() -> None:
    """One grammar, two key tables: each syllable's VNI keys are its Telex
    keys with each modifier and tone key replaced (§6.1's two rows)."""
    telex = vi_telex.SCHEME.maps().keys_by_syllable
    vni = vi_vni.SCHEME.maps().keys_by_syllable
    assert list(telex) == list(vni) == sorted(vi_syllables().grammar)
    assert vi_vni.keys_for_syllable("xin") == vi_telex.keys_for_syllable("xin") == "xin"


@pytest.mark.parametrize("word", [
    "viêt", "hồc", "cat", "top", "xoong", "voọc", "is", "of", "đắk", "",
])
def test_e_is_defined_only_on_g(word: str) -> None:
    assert word not in vi_syllables().grammar
    with pytest.raises(LayoutError, match="not a syllable of G"):
        vi_vni.keys_for_syllable(word)


def test_letter_keys_types_any_string_of_vi_letters() -> None:
    assert vi_vni.letters_keys("viêtj") == "vie6tj"
    assert vi_vni.letters_keys("xông") == "xo6ng"
    assert vi_vni.letters_keys("ượ") == "u7o75"
    with pytest.raises(LayoutError, match="not a Vietnamese letter"):
        vi_vni.letters_keys("v1")


# ===================================================================== D

@pytest.mark.parametrize(("chunk", "text"), [
    ("vie65t", "việt"), ("ho2a", "hòa"), ("hoa2", "hoà"), ("d9", "đ"), ("d9d", "đd"),
    ("a6a", "âa"), ("a1", "á"), ("a61", "ấ"), ("a81", "ắ"), ("sa5", "sạ"),
    ("u7o7", "ươ"), ("uo7", "uơ"), ("o7a", "ơa"), ("y1", "ý"), ("y3", "ỷ"),
    ("a1a", "áa"),          # a later vowel is a new cell
    ("xo6ng", "xông"), ("i1", "í"), ("o2", "ò"),
    ("d9u7o72ng", "đường"), ("dd", "dd"), ("oo", "oo"), ("aw", "aw"),
    ("", ""),
])
def test_d_is_the_s6_4_pass(chunk: str, text: str) -> None:
    assert vi_vni.decode_keys(chunk) == text
    assert unicodedata.is_normalized("NFC", text)


@pytest.mark.parametrize(("chunk", "key", "at"), [
    ("vie55", "5", 4),      # §8.2 (a)'s golden: a second tone
    ("a66", "6", 2),        # rule 1 only on an unmodified cell
    ("a16", "6", 2),        # a modifier after the tone
    ("a11", "1", 2),        # one tone per chunk
    ("a1e1", "1", 3),       # a later vowel takes no second tone
    ("b1", "1", 1),         # rule 2 only after a vowel
    ("d91", "1", 2),        # đ is no vowel
    ("vie6t5", "5", 5),     # a tone after the consonant
    ("9", "9", 0), ("1", "1", 0), ("e9", "9", 1), ("d6", "6", 1),
])
def test_d_is_undefined_on_an_unconsumed_digit(chunk: str, key: str, at: int) -> None:
    """Rule 4: on VNI a digit that neither modifies nor tones the cell
    before it leaves D undefined."""
    with pytest.raises(LayoutError) as exc:
        vi_vni.decode_keys(chunk)
    assert str(exc.value) == (
        f"key {key!r} at position {at} cannot follow {chunk[:at]!r} "
        "(VNI: a digit must follow the letter it marks)")


def _fold_step(chunk: str) -> str | None:
    """D by folding the public `step` over the chunk, None where undefined."""
    maps = vi_vni.SCHEME.maps()
    cells: tuple[vi_keys.Cell, ...] = ()
    for key in chunk:
        after = vi_vni.SCHEME.step(cells, key, maps)
        if after is None:
            return None
        cells = after
    return vi_keys.cells_text(cells)


def test_decode_keys_is_the_fold_of_step() -> None:
    """`decode_keys` folds the same rules as `step` over one list changed in
    place (M15 review): the two agree, undefined included, on every chunk
    of length <= 4 over abdeou135679."""
    maps = vi_vni.SCHEME.maps()
    checked = 0
    for n in range(5):
        for letters in itertools.product('abdeou135679', repeat=n):
            chunk = "".join(letters)
            try:
                got: str | None = vi_vni.decode_keys(chunk, maps)
            except LayoutError:
                got = None
            assert got == _fold_step(chunk), chunk
            checked += 1
    assert checked == 22621


@pytest.mark.parametrize("chunk", ["b" * 50_000, "a1" + "b" * 50_000, "a6" * 25_000],
                         ids=["b", "a1+b", "a6"])
def test_d_is_linear_in_the_chunk(chunk: str) -> None:
    """M15 review: D rebuilt every cell on every key, so a forged key naming
    a 50,000-key unit stalled decode, trace and lookup for about 50 s.  The
    fold is linear (about 0.01 s here); the bound is loose so that a slow
    runner cannot flake it and a quadratic D cannot pass it."""
    start = time.perf_counter()
    with pytest.raises(LayoutError, match="is not a syllable of G"):
        vi_vni.syllable_for_keys(chunk)
    assert time.perf_counter() - start < 2.0


# ========================================================= well-formedness

def test_the_s8_2_rejection_for_vie55() -> None:
    """§8.2 (a)'s golden, word for word."""
    with pytest.raises(LayoutError) as exc:
        vi_vni.syllable_for_keys("vie55")
    assert str(exc.value) == (
        "key '5' at position 4 cannot follow 'vie5' (VNI: a digit must follow the letter "
        "it marks)")


def test_the_s8_2_b_rejection_on_vni() -> None:
    """§8.2 (b) on VNI: `canonical VNI types … (e.g. việt = vie65t)`."""
    with pytest.raises(LayoutError) as exc:
        vi_vni.syllable_for_keys("vie6t")
    assert str(exc.value) == (
        "D(vie6t) = viêt is not a syllable of G; canonical VNI types a vowel's tone key "
        "right after that vowel and its modifier key (e.g. việt = vie65t)")


def test_the_example_is_e_of_viet() -> None:
    assert vi_vni.SCHEME.example == "vie65t" == vi_vni.keys_for_syllable("việt")


@pytest.mark.parametrize(("chunk", "text"), [
    ("xo6ng", "xông"), ("cat", "cat"), ("oong", "oong"), ("w", "w"), ("lheu", "lheu"),
    ("cha2", "chà"),
])
def test_rejections_name_d_of_the_chunk(chunk: str, text: str) -> None:
    if text in vi_syllables().grammar:
        assert vi_vni.syllable_for_keys(chunk) == text
        return
    with pytest.raises(LayoutError) as exc:
        vi_vni.syllable_for_keys(chunk)
    assert str(exc.value).startswith(f"D({chunk}) = {text} is not a syllable of G; ")


def test_the_c_guard_cannot_fire_on_the_s8_2_chunks() -> None:
    """§8.2 (c): E(D(c)) = c whenever D(c) is defined, on every VNI chunk of
    length ≤ 4 over a-z 1-9 (1,544,760 chunks; D is defined on 554,310),
    through the public D and E (about 2 s)."""
    maps = vi_vni.SCHEME.maps()
    alphabet = sorted(vi_vni.ALPHABET)
    total = defined = 0
    for n in range(1, 5):
        for letters in itertools.product(alphabet, repeat=n):
            chunk = "".join(letters)
            total += 1
            try:
                text = vi_vni.decode_keys(chunk, maps)
            except LayoutError:
                continue
            defined += 1
            if vi_vni.letters_keys(text, maps) != chunk:
                raise AssertionError(f"E(D({chunk})) = {vi_vni.letters_keys(text, maps)}")
    assert total == sum(35**n for n in range(1, 5)) == 1_544_760
    assert defined == DEFINED_UP_TO_4


def test_an_empty_unit_is_malformed() -> None:
    with pytest.raises(LayoutError, match="empty unit for vi_vni"):
        vi_vni.syllable_for_keys("")


# ================================================================ keyboard

def test_keyboard_map_is_the_vni_table() -> None:
    lines = vi_vni.INFO.keyboard_map()
    text = "\n".join(lines)
    assert "vi_vni.tsv" in text and "vi_syllables.tsv" in text
    for name, keys in vni_table().keys_by_name.items():
        assert f"{keys} {name}" in text, name
    assert "111,003 syllables" in text
    assert "hòa = ho2a" in text and "hoà = hoa2" in text and "việt = vie65t" in text
    assert vi_vni.INFO.keyboard_map() == lines  # deterministic


# ============================================================= tables root

def _root(tmp_path: Path, vni: str | None = None) -> Path:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    shutil.copyfile(TABLES / "vi_syllables.tsv", root / "vi_syllables.tsv")
    (root / "vi_vni.tsv").write_text(
        vni if vni is not None else (TABLES / "vi_vni.tsv").read_text(encoding="utf-8"),
        encoding="utf-8")
    return root


def test_layout_follows_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """07 §1.6: the derived maps are keyed by the resolved table paths — a
    root whose table types ngã with `z` is followed, and the repo's comes
    back."""
    committed = (TABLES / "vi_vni.tsv").read_text(encoding="utf-8")
    assert "ngã\t4\n" in committed
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, committed.replace("ngã\t4\n", "ngã\tz\n"))))
    assert vi_vni.keys_for_syllable("mãi") == "mazi"
    assert vi_vni.syllable_for_keys("mazi") == "mãi"
    monkeypatch.delenv("KEYPATH_TABLES")
    assert vi_vni.keys_for_syllable("mãi") == "ma4i"
    assert vi_vni.decode_keys("mazi") == "mazi"


def test_a_missing_table_is_a_table_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _root(tmp_path)
    (root / "vi_vni.tsv").unlink()
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(TableMismatchError, match=re.escape("vi_vni.tsv")):
        vi_vni.syllable_for_keys("vie65t")


def test_a_table_with_a_clashing_modifier_pair_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    committed = (TABLES / "vi_vni.tsv").read_text(encoding="utf-8")
    monkeypatch.setenv("KEYPATH_TABLES", str(_root(tmp_path, committed.replace("ơ\to7\n", "ơ\to6\n"))))
    with pytest.raises(LayoutError, match=r"vi_vni\.tsv.*'o6'"):
        vi_vni.decode_keys("o6")
