"""Dubeolsik layout (docs/07 §6): keypath.layouts.ko_dubeolsik.

A ko unit is exactly one precomposed syllable U+AC00-U+D7A3 (decomposed
arithmetically, Unicode §3.12, into L+V(+T), each typed per
ko_dubeolsik.tsv; compound vowels and finals are their table keys) or
exactly one modern compatibility jamo U+3131-U+3163.  The 11,223 units map
to pairwise-distinct key strings; decode is a lookup in the inverse
enumeration, cached per resolved table path (07 §1.6).
"""
from __future__ import annotations

import shutil
import unicodedata
from pathlib import Path

import pytest

from keypath.errors import LayoutError
from keypath.layouts import ko_dubeolsik
from keypath.tables import ko_dubeolsik as ko_table

ROOT = Path(__file__).resolve().parent.parent
KO_ALPHABET = set("abcdefghijklmnopqrstuvwxyz") | set("QWERTOP")
SYLLABLES = [chr(cp) for cp in range(0xAC00, 0xD7A4)]
JAMO = [chr(cp) for cp in range(0x3131, 0x3164)]


# ============================================================ goldens (§6)

@pytest.mark.parametrize(
    ("text", "units"),
    [
        ("안녕하세요", ["dks", "sud", "gk", "tp", "dy"]),
        ("한국어", ["gks", "rnr", "dj"]),
        ("빠르다", ["Qk", "fm", "ek"]),
        ("ㅋㅋㅋ", ["z", "z", "z"]),
    ],
)
def test_s6_goldens_unit_by_unit(text: str, units: list[str]) -> None:
    assert [ko_dubeolsik.keys_for_unit(ch) for ch in text] == units
    assert "".join(ko_dubeolsik.unit_for_keys(k) for k in units) == text


@pytest.mark.parametrize(
    ("unit", "keys"),
    [
        ("가", "rk"),
        ("힣", "glg"),        # the last syllable: ㅎ ㅣ ㅎ
        ("과", "rhk"),        # compound vowel ㅘ = hk
        ("괜", "rhos"),       # ㅙ = ho
        ("뷁", "qnpfr"),      # ㅞ = np, final ㄺ = fr: the longest shape
        ("읽", "dlfr"),
        ("값", "rkqt"),       # final ㅄ = qt
        ("갃", "rkrt"),       # final ㄳ = rt
        ("앉", "dksw"),
        ("않", "dksg"),
        ("까", "Rk"),
        ("밖", "qkR"),        # final ㄲ is the shifted key
        ("있", "dlT"),        # final ㅆ
        ("얘", "dO"),
        ("예", "dP"),
        ("의", "dml"),        # ㅢ = ml
        ("ㅋ", "z"),
        ("ㄳ", "rt"),         # a lone compound final is its two keys
        ("ㅘ", "hk"),
        ("ㅃ", "Q"),
        ("ㅏ", "k"),
        ("ㅣ", "l"),
    ],
)
def test_keys_for_unit_and_back(unit: str, keys: str) -> None:
    assert ko_dubeolsik.keys_for_unit(unit) == keys
    assert ko_dubeolsik.unit_for_keys(keys) == unit


def test_decompose_is_unicode_3_12_arithmetic() -> None:
    assert ko_dubeolsik.decompose("가") == ("ㄱ", "ㅏ", "")
    assert ko_dubeolsik.decompose("힣") == ("ㅎ", "ㅣ", "ㅎ")
    assert ko_dubeolsik.decompose("뷁") == ("ㅂ", "ㅞ", "ㄺ")
    assert (len(ko_dubeolsik.INITIALS), len(ko_dubeolsik.VOWELS), len(ko_dubeolsik.FINALS)) == (
        19, 21, 28)
    assert ko_dubeolsik.FINALS[0] == ""
    for bad in ("ㄱ", "a", "", "가가", "\u1100"):
        with pytest.raises(LayoutError):
            ko_dubeolsik.decompose(bad)


def _compat(conjoining: str) -> str:
    """A conjoining jamo's compatibility letter, by Unicode name."""
    name = unicodedata.name(conjoining)
    for kind in ("CHOSEONG", "JUNGSEONG", "JONGSEONG"):
        name = name.replace(f"HANGUL {kind} ", "HANGUL LETTER ")
    return unicodedata.lookup(name)


def test_decomposition_agrees_with_nfd_on_every_syllable() -> None:
    """Independent check of the arithmetic: NFD's conjoining jamo, renamed
    to their compatibility letters, are exactly decompose()'s L, V, T."""
    for syllable in SYLLABLES:
        parts = tuple(_compat(c) for c in unicodedata.normalize("NFD", syllable))
        assert ko_dubeolsik.decompose(syllable) == (parts + ("",))[:3], syllable


def test_compose_inverts_decompose_on_every_syllable() -> None:
    """`compose` (used by the hanja surface's initial-sound law, DECISIONS
    2026-09-23 M9 review) is the §3.12 inverse of `decompose`."""
    for cp in range(ko_dubeolsik.SBASE, ko_dubeolsik.SLAST + 1):
        assert ko_dubeolsik.compose(*ko_dubeolsik.decompose(chr(cp))) == chr(cp)
    assert ko_dubeolsik.compose("ㅇ", "ㅕ", "ㄱ") == "역"
    assert ko_dubeolsik.compose("ㄴ", "ㅏ") == "나"
    for bad in (("", "ㅏ", ""), ("ㄱ", "", ""), ("ㄳ", "ㅏ", ""), ("ㄱ", "ㄱ", ""),
                ("ㄱ", "ㅏ", "ㄸ"), ("ㄱㄱ", "ㅏ", ""), ("ㄱ", "ㅏㅏ", "")):
        with pytest.raises(LayoutError):
            ko_dubeolsik.compose(*bad)


# ======================================================= exhaustive (§10)

def test_all_11223_units_round_trip_to_pairwise_distinct_keys() -> None:
    """07 §10 M9: every syllable and every modern compatibility jamo maps
    to keys on the §4 alphabet and back, and no two units share keys."""
    units = SYLLABLES + JAMO
    assert len(SYLLABLES) == 11172 and len(JAMO) == 51 and len(units) == 11223
    table = ko_table().keys_by_jamo
    seen: dict[str, str] = {}
    for unit in units:
        keys = ko_dubeolsik.keys_for_unit(unit)
        assert keys and set(keys) <= KO_ALPHABET, (unit, keys)
        assert ko_dubeolsik.unit_for_keys(keys) == unit
        assert keys not in seen, (unit, seen.get(keys), keys)
        seen[keys] = unit
        if unit in table:
            assert keys == table[unit]
        else:  # a syllable: its components' table keys, in L V T order
            assert keys == "".join(table[j] for j in ko_dubeolsik.decompose(unit) if j)
    assert len(seen) == 11223
    assert ko_dubeolsik.units() == tuple(units[len(SYLLABLES):] + units[: len(SYLLABLES)])


def test_is_unit() -> None:
    assert ko_dubeolsik.is_unit("가") and ko_dubeolsik.is_unit("ㅣ") and ko_dubeolsik.is_unit("ㄳ")
    for other in ("", "가가", "a", "\u3164", "\u3165", "\u318e", "\u110f", "\u11c3",
                  "\ua960", "\ud7b0", "\uffa1", "가\u11a8"):
        assert not ko_dubeolsik.is_unit(other), repr(other)


# ========================================================== rejections

@pytest.mark.parametrize(
    "bad",
    [
        "",        # empty
        "rr",      # two plain initials: ㄲ is R, not rr
        "kr",      # a vowel then a consonant: no unit
        "rkrk",    # two syllables are two units
        "zzz",     # three units
        "rK",      # K is not a key
        "A",
        "Y",       # shift-y types nothing on Dubeolsik
        "rk1",     # a digit
        "r,",      # punctuation
        "rk ",
        "ㄱ",      # a jamo is not a key
        "hkk",     # three vowel keys
        "rkfrt",   # three final keys
        "rkfk",    # 갈 + ㅏ: one unit only
        "su3",     # a Daqian unit
    ],
)
def test_unit_for_keys_rejects_malformed(bad: str) -> None:
    with pytest.raises(LayoutError):
        ko_dubeolsik.unit_for_keys(bad)


@pytest.mark.parametrize(
    "bad",
    ["", "가가", "a", "\u3164", "\u3165", "\u318e", "\u110f", "\u11c3", "\ua960", "\ud7b0",
     "\uffa1", "가\u11a8"],
)
def test_keys_for_unit_rejects_non_units(bad: str) -> None:
    with pytest.raises(LayoutError, match="not a ko unit"):
        ko_dubeolsik.keys_for_unit(bad)


# ======================================================= keyboard picture

def test_keyboard_map_is_derived_from_the_table() -> None:
    lines = ko_dubeolsik.keyboard_map()
    text = "\n".join(lines)
    assert ko_dubeolsik.INFO.id == "ko_dubeolsik"
    assert "ko_dubeolsik.tsv" in text and "11,223" in text
    grid_end = next(i for i, line in enumerate(lines) if line.startswith("shifted"))
    grid = "\n".join(lines[1:grid_end])
    for jamo, keys in ko_table().keys_by_jamo.items():
        if len(keys) == 1 and keys.islower():
            assert f"{keys} {jamo}" in grid, jamo
    shifted = lines[grid_end]
    assert shifted == "shifted (Shift+key): Q ㅃ · W ㅉ · E ㄸ · R ㄲ · T ㅆ · O ㅒ · P ㅖ"
    assert "compound vowels: ㅘ hk · ㅙ ho · ㅚ hl · ㅝ nj · ㅞ np · ㅟ nl · ㅢ ml" in lines
    assert ("compound finals: ㄳ rt · ㄵ sw · ㄶ sg · ㄺ fr · ㄻ fa · ㄼ fq · ㄽ ft · ㄾ fx · "
            "ㄿ fv · ㅀ fg · ㅄ qt") in lines
    assert "한 = gks" in text and "ㅋ = z" in text


# =================================================== table root, injectivity

def _copy_tables(tmp_path: Path) -> Path:
    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw"))
    return root


def _edit_table(root: Path, old: str, new: str) -> None:
    table = root / "ko_dubeolsik.tsv"
    data = table.read_bytes()
    assert old.encode() in data
    table.write_bytes(data.replace(old.encode(), new.encode()))


def test_layout_follows_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """07 §1.6: the enumeration and its inverse are keyed by the resolved
    table path — a root with an altered ko_dubeolsik.tsv is followed."""
    assert ko_dubeolsik.unit_for_keys("rnr") == "국"
    root = _copy_tables(tmp_path)
    # swap two keys: ㄱ <-> ㅋ (r <-> z)
    _edit_table(root, "ㄱ\tr\n", "ㄱ\t#\n")
    _edit_table(root, "ㅋ\tz\n", "ㅋ\tr\n")
    _edit_table(root, "ㄱ\t#\n", "ㄱ\tz\n")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert ko_dubeolsik.unit_for_keys("znz") == "국"
    assert ko_dubeolsik.keys_for_unit("국") == "znz"
    assert ko_dubeolsik.unit_for_keys("rnr") == "쿸"
    monkeypatch.delenv("KEYPATH_TABLES")
    assert ko_dubeolsik.unit_for_keys("rnr") == "국"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("ㅘ\thk\n", "ㅘ\thl\n"),   # ㅘ now types ㅚ's keys
        ("ㄳ\trt\n", "ㄳ\trk\n"),   # the lone jamo ㄳ now types 가
        ("ㅄ\tqt\n", "ㅄ\tQ\n"),    # the lone jamo ㅄ now types ㅃ
    ],
)
def test_a_non_injective_table_is_refused(
    old: str, new: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _copy_tables(tmp_path)
    _edit_table(root, old, new)
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(LayoutError, match="not injective"):
        ko_dubeolsik.unit_for_keys("rk")
    with pytest.raises(LayoutError, match="not injective"):
        ko_dubeolsik.keys_for_unit("가")


def test_an_incomplete_table_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _copy_tables(tmp_path)
    _edit_table(root, "ㅢ\tml\n", "")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(LayoutError, match="ㅢ"):
        ko_dubeolsik.unit_for_keys("rk")
