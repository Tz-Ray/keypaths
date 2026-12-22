"""The `ko` builder targets (docs/07 §6, §7 "Data ladders", §1.7-§1.8).

- ko_dubeolsik.tsv: the §6 key map, parsed here straight from the spec's
  own code block, so table, builder and spec cannot drift apart.
- ko_hanja.tsv / ko_hanja_readings.tsv from libhangul hanja.txt: the
  single-character candidates in file order, and the baked §6 reading
  choice (word entry, else each character's primary reading).
- ko_en_kengdic.tsv from kengdic: the §6 row filter, gloss split and
  cleanup, merge order, and Zipf(ko) by exact lookup with the 하다/다
  fallbacks (never `zipf_frequency(…, 'ko')`, which needs MeCab).

Synthetic inputs pin each rule; the pinned raw files (when present under
tables/raw/) pin the committed tables to the derivation.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import importlib.util
import re
import sys
import unicodedata
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
RAW = TABLES / "raw"
HANJA_PIN = "b1004034589f1357daaea3534a6136f6b5ef825afa8779886b20f0b7908bbe3b"
KENGDIC_PIN = "d23236d5676f506514721e605534647ba4735a85bbb76b9e12d1ec067b8cfdb4"


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_ko_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _pinned(name: str, pin: str) -> bool:
    path = RAW / name
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == pin


def _wordfreq_pinned() -> bool:
    try:
        return importlib.metadata.version("wordfreq") == "3.1.1"
    except importlib.metadata.PackageNotFoundError:
        return False


needs_hanja = pytest.mark.skipif(
    not _pinned("hanja.txt", HANJA_PIN), reason="tables/raw/hanja.txt absent or not the pin"
)
needs_kengdic = pytest.mark.skipif(
    not (_pinned("kengdic.tsv", KENGDIC_PIN) and _wordfreq_pinned()),
    reason="tables/raw/kengdic.tsv absent/not the pin, or wordfreq != 3.1.1",
)
needs_wordfreq = pytest.mark.skipif(not _wordfreq_pinned(), reason="wordfreq==3.1.1 absent")


# ------------------------------------------------------------ ko_dubeolsik

def _spec_layout() -> list[tuple[str, str]]:
    """The `X=keys` tokens of the §6 layout code block, in spec order."""
    spec = (ROOT / "docs" / "07-extensions-spec.md").read_text(encoding="utf-8")
    section = spec.split("## 6. Korean", 1)[1]
    block = section.split("```", 2)[1]
    return re.findall(r"(\S)=([A-Za-z]+)", block)


def test_dubeolsik_is_the_s6_code_block_in_order(builder: ModuleType) -> None:
    spec = _spec_layout()
    assert len(spec) == 51
    assert builder.KO_DUBEOLSIK == spec


def test_dubeolsik_covers_exactly_the_51_modern_compatibility_jamo(builder: ModuleType) -> None:
    jamo = [j for j, _k in builder.KO_DUBEOLSIK]
    assert sorted(jamo) == [chr(cp) for cp in range(0x3131, 0x3164)]
    keys = [k for _j, k in builder.KO_DUBEOLSIK]
    assert len(set(keys)) == 51
    assert set("".join(keys)) <= set("abcdefghijklmnopqrstuvwxyzQWERTOP")
    # compounds are their components' keys, one after the other
    by = dict(builder.KO_DUBEOLSIK)
    compounds = {
        "ㅘ": "ㅗㅏ", "ㅙ": "ㅗㅐ", "ㅚ": "ㅗㅣ", "ㅝ": "ㅜㅓ", "ㅞ": "ㅜㅔ", "ㅟ": "ㅜㅣ", "ㅢ": "ㅡㅣ",
        "ㄳ": "ㄱㅅ", "ㄵ": "ㄴㅈ", "ㄶ": "ㄴㅎ", "ㄺ": "ㄹㄱ", "ㄻ": "ㄹㅁ", "ㄼ": "ㄹㅂ", "ㄽ": "ㄹㅅ",
        "ㄾ": "ㄹㅌ", "ㄿ": "ㄹㅍ", "ㅀ": "ㄹㅎ", "ㅄ": "ㅂㅅ",
    }
    for compound, parts in compounds.items():
        assert by[compound] == "".join(by[p] for p in parts), compound
    assert [j for j, k in builder.KO_DUBEOLSIK if len(k) == 2] == list(compounds)


@pytest.mark.parametrize(
    "rows, why",
    [
        ([("ㄱ", "r")], "not exactly the 51"),
        ([("ㄱ", "r"), ("ㄴ", "r")], "not exactly the 51"),
        ("dup", "same keys"),
        ("alphabet", "outside"),
    ],
)
def test_dubeolsik_check_fails_closed(builder: ModuleType, rows: object, why: str) -> None:
    good = list(builder.KO_DUBEOLSIK)
    if rows == "dup":
        rows = [(j, "r" if j == "ㄴ" else k) for j, k in good]
    elif rows == "alphabet":
        rows = [(j, "A" if j == "ㄴ" else k) for j, k in good]
    with pytest.raises(builder.BuildError, match=why):
        builder.check_ko_dubeolsik(rows)


def test_committed_ko_dubeolsik_is_the_derivation(builder: ModuleType) -> None:
    builder.check_ko_dubeolsik(builder.KO_DUBEOLSIK)
    committed = (TABLES / "ko_dubeolsik.tsv").read_text(encoding="utf-8")
    assert committed == builder.ko_dubeolsik_text()
    assert committed.startswith("# jamo\tkeys")
    assert committed.count("\n") == 52


# --------------------------------------------------------------- hanja.txt

_HANJA_SAMPLE = (
    "# Copyright line\n"
    "# \n"
    "\n"
    "ㄱ자집:ㄱ字집:\n"        # hangul key mixes a jamo: not a single entry
    "가:可:옳을 가\n"
    "가:家:집 가\n"
    "가정:家庭:\n"
    "가정:家丁:\n"            # 丁 is no single-character candidate under 정: unaligned
    "강:江:\n"
    "국:國:나라 국\n"
    "국가:國家:\n"
    "국가:國歌:\n"
    "신:莘洞:지명\n"          # len(hangul) != len(hanja): neither single nor aligned
    "정:庭:뜰 정\n"
    "항:行:\n"
    "행:行:다닐 행\n"
    "행가:行家:\n"           # 行 aligned with 행 once (and the first aligned 行家)
    "항가:行家:\n"           # ... and with 항 here and in 行列 (列 has no candidate,
    "항렬:行列:\n"           # but §6 counts every equal-length multi-char entry)
)


def test_parse_hanja_txt_skips_comments_and_blanks(builder: ModuleType) -> None:
    rows = builder.parse_hanja_txt(_HANJA_SAMPLE)
    assert rows[0] == ("ㄱ자집", "ㄱ字집", "")
    assert rows[1] == ("가", "可", "옳을 가")
    assert len(rows) == 16


@pytest.mark.parametrize("line", ["가:可\n", "가:可:x:y\n", "가\n"])
def test_parse_hanja_txt_rejects_a_row_without_three_fields(builder: ModuleType, line: str) -> None:
    with pytest.raises(builder.BuildError, match="line 2"):
        builder.parse_hanja_txt("# c\n" + line)


def test_single_entries_are_hangul_syllable_keys_in_file_order(builder: ModuleType) -> None:
    rows = builder.parse_hanja_txt(_HANJA_SAMPLE)
    assert builder.hanja_single_entries(rows) == [
        ("가", "可", "옳을 가"), ("가", "家", "집 가"), ("강", "江", ""), ("국", "國", "나라 국"),
        ("정", "庭", "뜰 정"), ("항", "行", ""), ("행", "行", "다닐 행"),
    ]
    text = builder.ko_hanja_text(builder.hanja_single_entries(rows))
    assert text.split("\n")[1:3] == ["가\t可\t옳을 가", "가\t家\t집 가"]
    assert text.endswith("행\t行\t다닐 행\n")


def test_word_readings_are_the_first_aligned_multi_character_entry(builder: ModuleType) -> None:
    rows = builder.parse_hanja_txt(_HANJA_SAMPLE)
    words = builder.hanja_word_readings(rows)
    assert words == {"家庭": "가정", "國家": "국가", "行家": "행가"}
    # unaligned: 家丁 (丁 is no candidate), 國歌 (歌), 行列 (列), ㄱ字집 (ㄱ); a later
    # 行家 entry never replaces the first


def test_primary_reading_maximizes_aligned_multi_character_entries(builder: ModuleType) -> None:
    rows = builder.parse_hanja_txt(_HANJA_SAMPLE)
    primary = builder.hanja_primary_readings(rows)
    # 行: 행 in one entry, 항 in two (the second 行家 and 行列) -> 항
    assert primary["行"] == "항"
    assert primary["家"] == "가" and primary["國"] == "국" and primary["江"] == "강"
    assert list(primary) == ["可", "家", "江", "國", "庭", "行"]  # first single entry order


def test_primary_reading_ties_go_to_the_lowest_candidate_index_then_file_order(
    builder: ModuleType,
) -> None:
    # 樂: 락 and 악 each aligned once; index 1 under 락, index 0 under 악 -> 악
    rows = builder.parse_hanja_txt(
        "락:洛:\n락:樂:\n악:樂:\n악:惡:\n낙:樂:\n쾌락:快樂:\n음악:音樂:\n"
    )
    assert builder.hanja_primary_readings(rows)["樂"] == "악"
    # 北: 배 and 북, no aligned entries, both index 0 -> first in file (배)
    rows = builder.parse_hanja_txt("배:北:\n북:北:\n")
    assert builder.hanja_primary_readings(rows)["北"] == "배"


def test_an_entry_counts_once_per_syllable_it_aligns_a_character_with(builder: ModuleType) -> None:
    # 十十: 십 twice in one entry counts once; 시 in two entries wins
    rows = builder.parse_hanja_txt("시:十:\n십:十:\n십십:十十:\n시월:十月:\n시일:十日:\n")
    assert builder.hanja_primary_readings(rows)["十"] == "시"


def test_readings_rows_keep_only_words_that_differ_from_the_primary_composition(
    builder: ModuleType,
) -> None:
    rows = builder.parse_hanja_txt(_HANJA_SAMPLE)
    out = builder.ko_hanja_readings_rows(rows)
    primary = [(c, r) for c, r in out if len(c) == 1]
    words = [(w, r) for w, r in out if len(w) > 1]
    assert primary == list(builder.hanja_primary_readings(rows).items())
    assert words == [("行家", "행가")]  # 行's primary is 항; the others compose
    assert out == primary + words


# ----------------------------------------------- committed hanja tables

def test_committed_hanja_candidates() -> None:
    from keypath.tables import ko_hanja

    table = ko_hanja()
    assert table.candidates_by_syllable["국"][0] == "國"
    assert table.candidates_by_syllable["가"][:2] == ("可", "家")
    assert len(table.candidates_by_syllable["국"]) == 58
    assert table.syllables_by_char["北"] == ("배", "북")
    assert table.gloss_by_pair[("국", "國")] == "나라 국"
    assert table.gloss_by_pair[("시", "十")] == ""
    assert sum(len(c) for c in table.candidates_by_syllable.values()) == 28472


@pytest.mark.parametrize(
    "word, hangul",
    [("十月", "시월"), ("北京", "북경"), ("論文", "논문"), ("討論", "토론"), ("國家", "국가"),
     ("行動", "행동"), ("銀行", "은행"), ("音樂", "음악"), ("樂園", "낙원"), ("行列", "항렬"),
     ("大韓民國", "대한민국")],
)
def test_committed_word_readings(word: str, hangul: str) -> None:
    from keypath.tables import ko_hanja_readings

    assert ko_hanja_readings().reading(word) == hangul


@pytest.mark.parametrize(
    "char, hangul", [("李", "이"), ("金", "금"), ("北", "북"), ("行", "행"), ("十", "십"),
                     ("樂", "악"), ("國", "국"), ("家", "가")],
)
def test_committed_primary_readings(char: str, hangul: str) -> None:
    from keypath.tables import ko_hanja_readings

    readings = ko_hanja_readings()
    assert readings.primary_by_char[char] == hangul
    assert readings.reading(char) == hangul  # a one-character word takes its primary reading


def test_reading_of_a_word_without_an_entry_composes_primaries() -> None:
    from keypath.tables import ko_hanja_readings

    readings = ko_hanja_readings()
    assert readings.reading("十北") == "십북"
    assert readings.reading("北X") is None  # X has no hanja reading
    assert readings.reading("") is None


def test_hanja_coverage_of_zh_chars() -> None:
    """Characters of zh_chars.tsv with a hanja reading."""
    from keypath.tables import ko_hanja_readings, zh_chars

    chars = set(zh_chars().readings_by_char)
    covered = chars & set(ko_hanja_readings().primary_by_char)
    assert (len(covered), len(chars)) == (18597, 18765)


@needs_hanja
def test_committed_hanja_tables_are_the_derivation(builder: ModuleType) -> None:
    rows = builder.parse_hanja_txt((RAW / "hanja.txt").read_text(encoding="utf-8"))
    singles = builder.hanja_single_entries(rows)
    assert (TABLES / "ko_hanja.tsv").read_text(encoding="utf-8") == builder.ko_hanja_text(singles)
    assert (TABLES / "ko_hanja_readings.tsv").read_text(encoding="utf-8") == (
        builder.ko_hanja_readings_text(builder.ko_hanja_readings_rows(rows))
    )
    assert (len(rows), len(singles)) == (303495, 28472)


@needs_hanja
def test_compact_readings_equal_the_full_s6_rule_on_every_aligned_entry(builder: ModuleType) -> None:
    """The table stores only word readings that differ from the primary
    composition; for every aligned multi-character entry the loaded table
    must still give the §6 answer (the first aligned entry's hangul)."""
    from keypath.tables import ko_hanja_readings

    rows = builder.parse_hanja_txt((RAW / "hanja.txt").read_text(encoding="utf-8"))
    full = builder.hanja_word_readings(rows)
    readings = ko_hanja_readings()
    assert len(full) == 233627
    assert sum(1 for w in readings.reading_by_word) == 13330
    mismatches = [w for w, hangul in full.items() if readings.reading(w) != hangul]
    assert mismatches == []
    assert dict(readings.primary_by_char) == builder.hanja_primary_readings(rows)


# --------------------------------------------------------------- kengdic

@pytest.mark.parametrize(
    "gloss, pieces",
    [
        ("capsize, overset, overturn, tip over", ["capsize", " overset", " overturn", " tip over"]),
        ("a (b, c), d; e", ["a (b, c)", " d", " e"]),
        ("x (y (z; w)), v", ["x (y (z; w))", " v"]),
        ("x) y, z", ["x) y", " z"]),       # a stray ')' never drops depth below 0
        ("no separators", ["no separators"]),
        ("a,,b;", ["a", "", "b", ""]),
    ],
)
def test_split_gloss_at_parenthesis_depth_0(builder: ModuleType, gloss: str, pieces: list[str]) -> None:
    assert builder.split_kengdic_gloss(gloss) == pieces


@pytest.mark.parametrize(
    "piece, clean",
    [
        ("An apple", "apple"), ("A  Big   Dog", "big dog"), ("The the end", "the end"),
        ("To love", "to love"), (" an", "an"), ("a", "a"), ("Theory", "theory"),
        ("another one", "another one"), ("  ", ""), ("the", "the"), ("THE END", "end"),
    ],
)
def test_clean_gloss_piece(builder: ModuleType, piece: str, clean: str) -> None:
    assert builder.clean_kengdic_piece(piece) == clean


_FREQS = {"사랑": 10 ** -3.16, "가": 10 ** -2, "하": 10 ** -4.5, "먹": 10 ** -5.004999}


@pytest.mark.parametrize(
    "word, zipf",
    [
        ("사랑", 5.84),            # exact: 9 + log10(F)
        ("사랑하다", 5.84),        # X+하다 -> Zipf(X)
        ("사랑다", 5.84),          # X+다 -> Zipf(X)
        ("하다", 4.5),             # X would be empty for 하다, so X+다 with X = 하
        ("먹다", 4.0),             # 3.995001 rounds to 2 decimals
        ("없다", 0.0), ("다", 0.0), ("사랑하다하다", 5.84),
    ],
)
def test_ko_zipf_exact_lookup_with_the_s6_fallbacks(builder: ModuleType, word: str, zipf: float) -> None:
    assert builder.ko_zipf(word, _FREQS) == pytest.approx(zipf, abs=1e-9)


def test_ko_zipf_hundredths(builder: ModuleType) -> None:
    assert builder.ko_zipf_hundredths("사랑하다", _FREQS) == 584
    assert builder.ko_zipf_hundredths("먹다", _FREQS) == 400
    assert builder.ko_zipf_hundredths("없다", _FREQS) == 0


_KENGDIC_SAMPLE = (
    "id\tsurface\thanja\tgloss\tlevel\tcreated\tsource\n"
    "7\t사과\t沙果\tAn apple, the fruit\tA\tt\ts\n"
    "3\t사과\t謝過\tAn apology\tC\tt\ts\n"
    "4\t전원의  행진\t\tpromenade\t\tt\ts\n"         # a space: not ^[가-힣]+$
    "5\tㅋㅋ\t\tlol\t\tt\ts\n"                        # jamo: not a syllable run
    "6\t" + unicodedata.normalize("NFD", "사랑") + "\t\tlove; affection\t\tt\ts\n"  # NFC'd
    "8\t빈\t\t\t\tt\ts\n"                             # empty gloss
    "9\t사과\t\tapple, pardon (in a letter, e.g.)\t\tt\ts\n"
    "10\tabc\t\tabc\t\tt\ts\n"
)


def test_parse_kengdic_rows(builder: ModuleType) -> None:
    rows = builder.parse_kengdic(_KENGDIC_SAMPLE)
    assert rows[0] == (7, "사과", "An apple, the fruit")
    assert len(rows) == 8
    with pytest.raises(builder.BuildError, match="header"):
        builder.parse_kengdic("id\tsurface\n")
    with pytest.raises(builder.BuildError, match="line 2"):
        builder.parse_kengdic("id\tsurface\thanja\tgloss\tlevel\tcreated\tsource\n1\tx\n")


def test_kengdic_entries_filter_merge_by_id_and_mark_first_pieces(builder: ModuleType) -> None:
    rows = builder.parse_kengdic(_KENGDIC_SAMPLE)
    entries = builder.kengdic_entries(rows, {"사과": 10 ** -4.09, "사랑": 10 ** -3.16})
    assert [e.surface for e in entries] == ["사과", "사랑"]  # first appearance, ascending id
    apple, love = entries
    assert apple.glosses == ("apology", "apple", "fruit", "pardon (in a letter, e.g.)")
    assert apple.firsts == (0, 1)  # 'apology' (id 3), 'apple' (id 7 and id 9)
    assert apple.zipf == 491
    assert love.glosses == ("love", "affection")
    assert love.firsts == (0,)
    assert love.zipf == 584
    text = builder.ko_en_kengdic_text(entries)
    assert text.split("\n")[1] == "사과\t491\t0,1\tapology\tapple\tfruit\tpardon (in a letter, e.g.)"


@pytest.mark.parametrize("wordfreq_state", ["as-installed", "absent"])
def test_kengdic_never_calls_zipf_frequency_for_korean(
    builder: ModuleType, monkeypatch: pytest.MonkeyPatch, wordfreq_state: str
) -> None:
    """§6: Zipf(ko) is an exact lookup in get_frequency_dict('ko', 'best');
    zipf_frequency(…, 'ko') would tokenize with MeCab.

    wordfreq is a build-time tool, which the 07 §9 CI never installs, so
    this check must run without it. An absent wordfreq is replaced by a
    stub module whose zipf_frequency raises."""
    if wordfreq_state == "absent":
        monkeypatch.setitem(sys.modules, "wordfreq", None)  # import raises
    try:
        import wordfreq
    except ModuleNotFoundError:
        wordfreq = ModuleType("wordfreq")
        monkeypatch.setitem(sys.modules, "wordfreq", wordfreq)

    def boom(*_a: object, **_k: object) -> float:
        raise AssertionError("zipf_frequency must not be used for ko")

    monkeypatch.setattr(wordfreq, "zipf_frequency", boom, raising=False)
    rows = builder.parse_kengdic(_KENGDIC_SAMPLE)
    assert builder.kengdic_entries(rows, {"사과": 1e-4})[0].zipf == 500
    calls = [
        node for node in ast.walk(ast.parse(SCRIPT.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) in (
            "zipf_frequency", "get_frequency_dict")
    ]
    args = {(c.func.id, tuple(a.value for a in c.args if isinstance(a, ast.Constant)))  # type: ignore[attr-defined]
            for c in calls}
    assert ("get_frequency_dict", ("ko", "best")) in args
    assert not [a for a in args if a[0] == "zipf_frequency" and "ko" in a[1]]
    assert all(len(c.args) == 2 for c in calls if c.func.id == "zipf_frequency")  # type: ignore[attr-defined]


@needs_wordfreq
def test_real_wordfreq_ko_fallbacks(builder: ModuleType) -> None:
    from wordfreq import get_frequency_dict

    freqs = get_frequency_dict("ko", "best")
    assert "사랑하다" not in freqs and "사랑" in freqs
    assert builder.ko_zipf("사랑하다", freqs) == builder.ko_zipf("사랑", freqs)
    assert builder.ko_zipf_hundredths("사랑하다", freqs) == 584
    assert builder.ko_zipf_hundredths("사과", freqs) == 491


def test_committed_kengdic_table() -> None:
    from keypath.tables import kengdic

    table = kengdic()
    assert len(table.glosses_by_surface) == 67631
    # §6 merges a surface's rows in ascending id order: 사과 is id 58855
    # "An apology" then id 58856 "An apple"
    assert table.glosses_by_surface["사과"] == ("apology", "apple")
    assert table.glosses_by_surface["뒤집히다"] == (
        "turn turtle", "capsize", "overset", "overturn", "tip over",
    )
    assert table.glosses_by_surface["안녕"] == ("how are you", "hello/goodbye")
    assert table.glosses_by_surface["사랑하다"] == ("to love",)
    assert table.zipf_by_surface["사랑하다"] == table.zipf_by_surface["사랑"] == 584
    assert table.zipf_by_surface["사과"] == 491
    assert table.zipf_by_surface["뒤집히다"] == 0
    assert table.candidates_by_en["apple"][0] == "사과"
    assert table.candidates_by_en["love"][:3] == ("사랑", "연애", "연모")
    assert table.candidates_by_en["august"] == ("존귀하다", "팔월")


@needs_kengdic
def test_committed_kengdic_is_the_derivation(builder: ModuleType) -> None:
    from wordfreq import get_frequency_dict

    rows = builder.parse_kengdic((RAW / "kengdic.tsv").read_text(encoding="utf-8"))
    entries = builder.kengdic_entries(rows, get_frequency_dict("ko", "best"))
    assert (TABLES / "ko_en_kengdic.tsv").read_text(encoding="utf-8") == (
        builder.ko_en_kengdic_text(entries)
    )
    assert len(rows) == 133764
    assert builder.kengdic_kept_rows(rows) == 76966


# ------------------------------------------------------------ the targets

def test_ko_targets_and_the_ko_group(builder: ModuleType) -> None:
    assert builder.TARGET_GROUPS["ko"] == ("ko_dubeolsik", "ko_hanja", "ko_en_kengdic")
    t = builder.TARGETS
    assert t["ko_dubeolsik"].outputs == ("ko_dubeolsik.tsv",)
    assert (t["ko_dubeolsik"].raws, t["ko_dubeolsik"].inputs, t["ko_dubeolsik"].tools) == ((), (), ())
    assert t["ko_hanja"].outputs == ("ko_hanja.tsv", "ko_hanja_readings.tsv")
    assert t["ko_hanja"].raws == ("hanja.txt",)
    assert t["ko_en_kengdic"].outputs == ("ko_en_kengdic.tsv",)
    assert (t["ko_en_kengdic"].raws, t["ko_en_kengdic"].tools) == (("kengdic.tsv",), ("wordfreq",))
    assert builder.RAW_PINS["hanja.txt"] == HANJA_PIN
    assert builder.RAW_PINS["kengdic.tsv"] == KENGDIC_PIN
    # right after the nine v1.0 targets and zh_pinyin (M10's ru targets follow)
    assert list(builder.TARGETS)[10:13] == ["ko_dubeolsik", "ko_hanja", "ko_en_kengdic"]


def test_the_ko_group_is_refused_once_built(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import shutil

    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    assert builder.main(["--tables-dir", str(root), "ko"]) == builder.EXIT_REFUSED
    err = capsys.readouterr().err
    for name in ("ko_dubeolsik.tsv", "ko_hanja.tsv", "ko_hanja_readings.tsv", "ko_en_kengdic.tsv"):
        assert f"refusing to write {name}: it is listed in VERSIONS.md" in err


def test_unknown_group_member_is_a_usage_error(builder: ModuleType) -> None:
    with pytest.raises(SystemExit) as info:
        builder.main(["kor"])
    assert info.value.code == 2


# ------------------------------------------------ VERSIONS.md (§1.8)

HANJA_BLOCK = (
    "## Source: libhangul hanja.txt (hangul -> hanja candidates, glosses)\n"
    "\n"
    "- url: https://raw.githubusercontent.com/libhangul/libhangul/"
    "5094421d9586294b2aad09924b9a54e2e6060f06/data/hanja/hanja.txt\n"
    "- commit: 5094421d9586294b2aad09924b9a54e2e6060f06\n"
    "- retrieved: 2026-09-23\n"
    "- license: BSD-3-Clause\n"
    f"- raw sha256 (hanja.txt): {HANJA_PIN}\n"
    "\n"
)
KENGDIC_BLOCK = (
    "## Source: kengdic (ko↔en lexicon)\n"
    "\n"
    "- url: https://raw.githubusercontent.com/garfieldnate/kengdic/"
    "793de2369c9a98b944154eb4695d26854d2de59b/kengdic.tsv\n"
    "- commit: 793de2369c9a98b944154eb4695d26854d2de59b\n"
    "- retrieved: 2026-09-23\n"
    "- license: LGPL-2.0-or-later\n"
    f"- raw sha256 (kengdic.tsv): {KENGDIC_PIN}\n"
    "- ordering: wordfreq==3.1.1 get_frequency_dict('ko', 'best'), exact lookup, "
    "Zipf baked at build\n"
    "\n"
)
KO_NOTES = {
    "ko_dubeolsik.tsv": "(layout pinned by docs/07-extensions-spec.md §6, not derived from raw data)",
    "ko_hanja.tsv": "(single-character entries of libhangul hanja.txt, file order; docs/07 §6)",
    "ko_hanja_readings.tsv": (
        "(the docs/07 §6 reading choice baked from hanja.txt: primary readings, then the "
        "word readings that differ from them)"
    ),
    "ko_en_kengdic.tsv": "(Zipf(ko) x100 baked with wordfreq==3.1.1 get_frequency_dict('ko', 'best'))",
}


def test_versions_md_is_v1_2_plus_the_m9_blocks_and_entries_first() -> None:
    """M9 added exactly two source blocks and four entries (with notes) to
    the v1.2 manifest; later milestones may only add after them."""
    from manifest_additions import additions

    v12 = (TABLES / "editions" / "v1.2.md").read_text(encoding="utf-8")
    current = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    blocks, lines = additions(v12, current)
    assert blocks[:2] == [HANJA_BLOCK, KENGDIC_BLOCK]
    expected: list[str] = []
    for name, note in KO_NOTES.items():
        sha = hashlib.sha256((TABLES / name).read_bytes()).hexdigest()
        expected += [f"- {name}: {sha}", f"  {note}"]
    assert lines[:8] == expected
    for name in KO_NOTES:
        assert b"\r" not in (TABLES / name).read_bytes()


def test_target_notes_and_source_blocks_are_what_versions_md_records(builder: ModuleType) -> None:
    notes = {o: n for t in builder.TARGET_GROUPS["ko"] for o, n in builder.TARGETS[t].notes.items()}
    assert notes == {name: (note,) for name, note in KO_NOTES.items()}
    ctx = None
    assert builder.TARGETS["ko_hanja"].source_block(ctx) + "\n" == HANJA_BLOCK
    assert builder.TARGETS["ko_en_kengdic"].source_block(ctx) + "\n" == KENGDIC_BLOCK
    assert builder.TARGETS["ko_dubeolsik"].source_block is None
