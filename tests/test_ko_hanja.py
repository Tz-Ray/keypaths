"""M9 stage 3 (docs/07 §3, §4, §6, §8, §10): hanja conversion — Chinese
typed on a Korean IME, the surface (zh, ko_dubeolsik) with route tail
`homophone:ko_hanja`, `keystroke:ko_dubeolsik`.

- The edge `homophone:ko_hanja`: a hangul syllable <-> its single-character
  hanja.txt candidates in file order (ko_hanja.tsv).
- The surface: zh's text domain and segmentation (greedy / lattice /
  explicit zh_words; the bopomofo `readings` option raises); one unit per
  character = the Dubeolsik keys of its chosen reading (the baked word
  reading, else each character's primary reading; then, for a word of >= 2
  characters, the South-Korean initial-sound law), `homophone_index` = its
  index among that syllable's candidates; a word with a character outside
  zh_chars.tsv or without a single-character entry is one tier-3 literal.
  Decode never depends on the reading choice.
- The §6 goldens (tests/golden/vectors_ko_hanja.json, append-only) and the
  §10 acceptance message as a golden triple
  (tests/golden/ko_mixed_message.json, append-only).
- Routes: zh direct, en->zh, es->en->zh, ko->en->zh onto the surface; free
  mode raises and a tier-2 record does not decode.
- analyze: 58 for `rnr` on (zh, ko_dubeolsik), 1 on (ko, ko_dubeolsik);
  lookup shows both ko_dubeolsik surfaces, --gloss shows hanja.txt meanings.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from keypath import registry
from keypath.analyze import analyze
from keypath.cli import main
from keypath.edges.ko_hanja import KoHanjaEdge
from keypath.editions import known_editions
from keypath.errors import DecodeError, EncodeError, KeyValidationError, LayoutError
from keypath.keyspec import validate_key
from keypath.layouts import ko_dubeolsik
from keypath.lookup import describe_layouts, lookup, render
from keypath.normalize import normalize
from keypath.surfaces import zh_ko_hanja
from keypath.tables import cedict, es_en, kengdic, ko_hanja, ko_hanja_readings, zh_chars
from keypath.walk import decode, encode
from v2_snapshot import V2_LAYOUTS, V2_SURFACES

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "tables"
GOLDEN = json.loads(
    (ROOT / "tests" / "golden" / "vectors_ko_hanja.json").read_text(encoding="utf-8")
)["vectors"]
TRIPLE_FILE = ROOT / "tests" / "golden" / "ko_mixed_message.json"
TAIL = ["homophone:ko_hanja", "keystroke:ko_dubeolsik"]
HANJA_TABLES = ("zh_chars.tsv", "zh_phrases.tsv", "ko_hanja.tsv", "ko_hanja_readings.tsv",
                "ko_dubeolsik.tsv")


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _literals(key: dict[str, Any]) -> list[str]:
    return [w["literal"]["text"] for s in key["segments"] for w in s["words"] if "literal" in w]


def _hanja(text: str, **kwargs: Any) -> Any:
    """Encode zh text on (zh, ko_dubeolsik) and check the round trip."""
    kwargs.setdefault("source_language", "zh")
    if "segments" not in kwargs:
        kwargs.setdefault("layout", "ko_dubeolsik")
    result = encode(text, **kwargs)
    assert decode(result.ciphertext, result.key) == normalize(text, kwargs["source_language"])
    return result


def _keys(syllables: str) -> str:
    return "".join(ko_dubeolsik.keys_for_unit(s) for s in syllables)


def _index(char: str, syllable: str) -> int:
    return ko_hanja().candidates_by_syllable[syllable].index(char)


# ============================================================ the edge

def test_edge_is_syllable_to_candidates_in_file_order() -> None:
    edge = KoHanjaEdge()
    assert edge.name == "homophone:ko_hanja"
    guk = edge.backward("국")
    assert len(guk) == 58 and guk[0] == "國" and guk[:3] == ("國", "局", "菊")
    assert guk == ko_hanja().candidates_by_syllable["국"]
    assert edge.backward("가")[:2] == ("可", "家")
    assert edge.forward("樂") == ("낙", "락", "악", "요")  # its entries' file order
    assert edge.forward("國") == ("국",)
    for no_candidates in ("똠", "ㄱ", "rnr", "", "國"):
        assert edge.backward(no_candidates) == ()
    assert edge.forward("〇") == () and edge.forward("a") == ()


def test_edge_reads_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "t"
    root.mkdir()
    (root / "VERSIONS.md").write_text("# test root\n", encoding="utf-8")
    (root / "ko_hanja.tsv").write_text(
        "# h\n북\t卜\t점 복\n북\t北\t북녘 북\n배\t北\t달아날 배\n", encoding="utf-8")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    edge = KoHanjaEdge()
    assert edge.backward("북") == ("卜", "北")
    assert edge.forward("北") == ("북", "배")
    assert edge.backward("국") == ()


# ============================================================== goldens

@pytest.mark.parametrize("vec", GOLDEN, ids=[v["plaintext"] for v in GOLDEN])
def test_golden_encode_and_decode(vec: dict[str, Any]) -> None:
    result = encode(vec["plaintext"], source_language=vec["source_language"],
                    layout=vec["layout"], **vec["encode_kwargs"])
    assert result.ciphertext == vec["ciphertext"] == "".join(vec["units"])
    [segment] = result.key["segments"]
    assert (segment["language"], segment["layout"], segment["route"]) == (
        "zh", "ko_dubeolsik", TAIL)
    assert segment["words"] == vec["words"]
    units = _units(result.key)
    assert [u["len"] for u in units] == vec["unit_lens"] == [len(u) for u in vec["units"]]
    assert [u["homophone_index"] for u in units] == vec["homophone_indices"]
    assert [ko_dubeolsik.keys_for_unit(s) for s in vec["readings"]] == vec["units"]
    encoded_chars = "".join(
        vec["plaintext"][i] for i in range(len(vec["plaintext"]))
        if not any(vec["plaintext"][i] in lit for lit in _literals(result.key)))
    assert [_index(c, s) for c, s in zip(encoded_chars, vec["readings"], strict=True)] == \
        vec["homophone_indices"]
    assert decode(vec["ciphertext"], result.key) == vec["plaintext"]


def test_golden_file_covers_the_s6_list() -> None:
    """The §6 hanja goldens, with 北京 corrected to what the §6 map types
    (the spec prints `qnrrudd`)."""
    pinned = {v["plaintext"]: v["ciphertext"] for v in GOLDEN if not v["encode_kwargs"]}
    assert {w: pinned[w] for w in ("國家", "十月", "北京", "論文", "討論")} == {
        "國家": "rnrrk", "十月": "tldnjf", "北京": "qnrrud", "論文": "shsans", "討論": "xhfhs",
    }
    assert _keys("북경") == "qnrrud"
    with pytest.raises(LayoutError, match="types no single syllable"):
        ko_dubeolsik.unit_for_keys("rudd")  # the spec's `qnrrudd` cannot be 북 + 경
    assert any(any("〇" in lit["literal"]["text"] for lit in v["words"] if "literal" in lit)
               for v in GOLDEN)


# ============================================== registry (07 §2-§4, §3)

def test_hanja_surface_is_registered_after_zh_pinyin() -> None:
    surface = registry.surface("zh", "ko_dubeolsik")
    assert surface is zh_ko_hanja.SURFACE
    assert surface.route_tail == tuple(TAIL)
    assert surface.alphabet == frozenset("abcdefghijklmnopqrstuvwxyzQWERTOP")
    assert surface.alphabet == registry.surface("ko", "ko_dubeolsik").alphabet
    assert surface.tables == HANJA_TABLES
    assert surface.homophone_layer and surface.selector_modes == ("keyed",)
    assert surface.gloss is not None and surface.romanize is None
    # the v2.0 prefix (docs/10 §1.9): later zh layouts append after it
    assert registry.layouts_for("zh")[:3] == ("zh_daqian", "zh_pinyin", "ko_dubeolsik")
    assert registry.language("zh").default_layout == "zh_daqian"
    assert encode("國家", source_language="zh").key["segments"][0]["layout"] == "zh_daqian"
    assert [s.name for s in registry.surfaces_with_layout("ko_dubeolsik")][:2] == [
        "(ko, ko_dubeolsik)", "(zh, ko_dubeolsik)"]
    # appended after (ko, ko_dubeolsik): the layouts listing keeps its order
    # and the demo's embedded lists only gain entries at the end
    assert tuple(registry.SURFACES)[: len(V2_SURFACES)] == V2_SURFACES
    order = list(V2_SURFACES)
    assert order.index(("zh", "ko_dubeolsik")) > order.index(("ko", "ko_dubeolsik")) > \
        order.index(("zh", "zh_pinyin"))
    assert registry.registered_layouts()[:6] == V2_LAYOUTS[:6] == (
        "zh_daqian", "zh_pinyin", "ja_romaji", "es_accent", "en_identity", "ko_dubeolsik")


def test_the_current_edition_lists_the_hanja_surface_tables() -> None:
    from keypath.editions import edition_tables
    from keypath.tables import tables_sha256

    assert set(HANJA_TABLES) <= edition_tables(tables_sha256())


# ======================================================= encode rules (§6)

def test_word_reading_versus_primary_readings() -> None:
    """十月 is one zh word with an aligned hanja.txt entry: 시월.  Alone, 十
    takes its primary reading 십; split explicitly, 十 + 月 = 십 + 월."""
    assert ko_hanja_readings().reading_by_word["十月"] == "시월"
    assert _hanja("十月").ciphertext == _keys("시월") == "tldnjf"
    assert _hanja("十").ciphertext == _keys("십") == "tlq"
    split = _hanja("十月", zh_words=["十", "月"])
    assert split.ciphertext == _keys("십월") == "tlqdnjf"
    assert [u["homophone_index"] for u in _units(split.key)] == [_index("十", "십"),
                                                                _index("月", "월")]
    # the initial-sound law comes out right through word entries
    assert _hanja("論文").ciphertext == _keys("논문")
    assert _hanja("理論").ciphertext == _keys(zh_ko_hanja.encode_reading("理論") or "")


def test_lattice_and_greedy_segmentation() -> None:
    for text in ("北京大學生", "我愛北京", "國家音樂學校"):
        greedy = _hanja(text)
        lattice = _hanja(text, zh_segmentation="lattice")
        assert _literals(greedy.key) == _literals(lattice.key) == []


def test_explicit_readings_option_raises() -> None:
    with pytest.raises(EncodeError, match=r"readings.*\(zh, ko_dubeolsik\)"):
        encode("國家", source_language="zh", layout="ko_dubeolsik",
               readings=["ㄍㄨㄛˊ", "ㄐㄧㄚ"])
    # the option still works on the bopomofo surfaces
    assert decode(*_ck(encode("國家", source_language="zh", readings=["ㄍㄨㄛˊ", "ㄐㄧㄚ"]))) == "國家"


def _ck(result: Any) -> tuple[str, dict[str, Any]]:
    return result.ciphertext, result.key


def test_inline_selector_mode_is_refused() -> None:
    with pytest.raises(EncodeError, match=r"inline selector mode is not available on surface "
                       r"\(zh, ko_dubeolsik\)"):
        encode("國家", source_language="zh", layout="ko_dubeolsik", selector_mode="inline")


@pytest.mark.parametrize(
    ("text", "kwargs", "literals", "encoded"),
    [
        ("一〇", {}, ["〇"], "一"),                                   # greedy: 〇 alone
        ("二〇二六年", {"zh_words": ["二〇二六", "年"]}, ["二〇二六"], "年"),  # a whole word
        ("乭國", {}, ["乭"], "國"),               # a hanja.txt entry, but not in zh_chars.tsv
        ("國家, OK!", {}, [", OK!"], "國家"),      # latin and punctuation are zh literals
        ("國家 十月", {}, [" "], "國家十月"),       # zh is not SPACED: the space is literal
        ("\U000298fa國", {}, ["\U000298fa"], "國"),  # in zh_chars.tsv, no single-char entry
    ],
)
def test_uncovered_words_are_tier3_literals(
    text: str, kwargs: dict[str, Any], literals: list[str], encoded: str
) -> None:
    result = _hanja(text, **kwargs)
    assert _literals(result.key) == literals
    assert len(_units(result.key)) == len(encoded)


def test_every_zh_char_with_a_hanja_reading_round_trips_as_a_unit() -> None:
    """Over all of zh_chars.tsv: a character with a single-character hanja
    entry is one unit (its primary reading's keys, its index among that
    syllable's candidates) that decodes back; the other 168 are not
    encodable (tier 3)."""
    surface = zh_ko_hanja.SURFACE
    hanja, readings = ko_hanja(), ko_hanja_readings()
    uncovered = 0
    for char in zh_chars().readings_by_char:
        result = surface.encode_word(char, "keyed")
        if char not in hanja.syllables_by_char:
            assert result is None, char
            uncovered += 1
            continue
        assert result is not None, char
        [unit], keys = result
        syllable = readings.primary_by_char[char]
        assert keys == ko_dubeolsik.keys_for_unit(syllable)
        assert unit == {"len": len(keys), "homophone_index": _index(char, syllable)}
        assert surface.decode_unit(keys, unit, "keyed") == char
    assert uncovered == 168


def test_every_baked_reading_lists_its_characters_as_candidates() -> None:
    """Encode can always index a baked reading: each primary reading and
    each word reading puts every character under a syllable that lists it."""
    hanja, readings = ko_hanja(), ko_hanja_readings()
    for char, syllable in readings.primary_by_char.items():
        assert char in hanja.candidates_by_syllable[syllable], (char, syllable)
    for word, reading in readings.reading_by_word.items():
        assert len(word) == len(reading) >= 2, word
        for char, syllable in zip(word, reading):
            assert char in hanja.candidates_by_syllable[syllable], (word, reading)


def test_decode_never_depends_on_the_reading_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    """The syllable is in the ciphertext and the index in the key: 樂 typed
    as any of its four syllables decodes to 樂, and decode never reads the
    baked reading table."""
    for syllable in ko_hanja().syllables_by_char["樂"]:
        key = copy.deepcopy(_hanja("樂").key)
        keys = ko_dubeolsik.keys_for_unit(syllable)
        key["segments"][0]["words"][0]["units"] = [
            {"len": len(keys), "homophone_index": _index("樂", syllable)}]
        assert decode(keys, key) == "樂"
    results = [_hanja(v["plaintext"], **v["encode_kwargs"]) for v in GOLDEN]

    def boom() -> Any:
        raise AssertionError("decode read ko_hanja_readings.tsv")

    monkeypatch.setattr(zh_ko_hanja, "ko_hanja_readings", boom)
    for vec, result in zip(GOLDEN, results):
        assert decode(result.ciphertext, result.key) == vec["plaintext"]


# ================== South-Korean orthography on the reading (M9 review)
#
# DECISIONS 2026-09-23 (M9 review): hanja.txt lists North-Korean and
# variant readings next to the standard ones, and ㄴ/ㄹ sort before ㅇ, so
# "first aligned entry in file order" and the position-blind primary
# readings gave 력사 for 歷史 and 녀자 for 女子.  Encode now applies the
# initial-sound law (한글 맞춤법 제10-12항) to the baked reading of a word of
# >= 2 characters: syllable 0 with ㄹ becomes ㅇ before ㅑ ㅕ ㅖ ㅛ ㅠ ㅣ and ㄴ
# before any other vowel, and ㄴ before ㅑ ㅕ ㅖ ㅛ ㅠ ㅣ becomes ㅇ; later 렬/률
# after a vowel or ㄴ become 열/율.  Each change is made only when the new
# syllable lists the character as a candidate.  Decode is untouched.

def _typed_as(word: str, syllables: str) -> None:
    """Encoding `word` as one word types `syllables`, each unit indexing its
    character."""
    result = _hanja(word, zh_words=[word])
    assert result.ciphertext == _keys(syllables), (word, syllables)
    assert [u["homophone_index"] for u in _units(result.key)] == [
        _index(c, s) for c, s in zip(word, syllables, strict=True)]
    assert zh_ko_hanja.encode_reading(word) == syllables


@pytest.mark.parametrize(
    ("word", "baked", "typed"),
    [
        ("歷史", "력사", "역사"),   # ㄹ + ㅕ -> ㅇ
        ("利用", "리용", "이용"),   # ㄹ + ㅣ -> ㅇ
        ("旅行", "려행", "여행"),   # a baked word reading (hanja.txt 려행 first)
        ("立場", "립장", "입장"),
        ("練習", "련습", "연습"),
        ("聯合", "련합", "연합"),
        ("理解", "리해", "이해"),
        ("女子", "녀자", "여자"),   # ㄴ + ㅕ -> ㅇ
        ("女性", "녀성", "여성"),
        ("女生", "녀생", "여생"),
        ("年金", "년금", "연금"),
        ("來自", "래자", "내자"),   # ㄹ + ㅐ -> ㄴ
        ("尿毒", "뇨독", "요독"),   # ㄴ + ㅛ -> ㅇ
    ],
)
def test_the_initial_sound_law_applies_to_syllable_0(word: str, baked: str, typed: str) -> None:
    assert ko_hanja_readings().reading(word) == baked  # the §6 table is unchanged
    _typed_as(word, typed)


@pytest.mark.parametrize(
    ("word", "baked", "typed"),
    [
        ("比率", "비률", "비율"),   # after a vowel
        ("系列", "계렬", "계열"),
        ("隊列", "대렬", "대열"),
        ("分裂", "분렬", "분열"),   # after ㄴ
        ("行列", "항렬", "항렬"),   # after ㅇ: stays
        ("確率", "확률", "확률"),   # after ㄱ: stays
    ],
)
def test_ryeol_and_ryul_after_a_vowel_or_nieun(word: str, baked: str, typed: str) -> None:
    assert ko_hanja_readings().reading(word) == baked
    _typed_as(word, typed)


@pytest.mark.parametrize(
    ("word", "typed"),
    [
        ("國家", "국가"), ("十月", "시월"), ("北京", "북경"), ("論文", "논문"),
        ("討論", "토론"), ("學校", "학교"), ("樂園", "낙원"), ("音樂", "음악"),
        ("來日", "내일"), ("老人", "노인"), ("勞動", "노동"), ("流行", "유행"),
        ("料理", "요리"), ("理論", "이론"), ("自轉車", "자전거"),
    ],
)
def test_readings_that_already_follow_the_law_are_unchanged(word: str, typed: str) -> None:
    assert ko_hanja_readings().reading(word) == typed
    _typed_as(word, typed)


@pytest.mark.parametrize(("char", "typed"), [("年", "년"), ("女", "녀"), ("禮", "례"), ("里", "리")])
def test_a_one_character_word_keeps_its_primary_reading(char: str, typed: str) -> None:
    """A one-character zh word is often a Korean bound noun (2026年 = 2026년,
    十里 = 십 리), which the law leaves alone; the golden 二〇二六|年 types `sus`."""
    assert ko_hanja_readings().primary_by_char[char] == typed
    _typed_as(char, typed)
    assert _hanja("二〇二六年", zh_words=["二〇二六", "年"]).ciphertext == "sus"


def test_the_reviewers_reproducers_through_the_cli(tmp_path: Path) -> None:
    """`keypath encode --source-lang zh --layout ko_dubeolsik 歷史` typed
    `furtk` (력사); a Korean typist enters 역사 = `durtk`."""
    for word, cipher in (("歷史", "durtk"), ("女子", "duwk"), ("利用", "dldyd"),
                         ("旅行", "dugod"), ("年金", "dusrma"), ("比率", "qldbf"),
                         ("女生", "dutod")):
        key_file = tmp_path / f"{word}.json"
        assert main(["encode", "--source-lang", "zh", "--layout", "ko_dubeolsik",
                     "--out", str(key_file), word]) == 0
        key = json.loads(key_file.read_text(encoding="utf-8"))
        assert decode(cipher, key) == word
        assert _hanja(word).ciphertext == cipher


def test_words_the_zh_segmentation_splits_lose_their_word_reading() -> None:
    """The text domain and words are zh's (§6): tsi.csv has no 確率 or 自轉車,
    so greedy splits them and each piece takes its own reading; explicit
    zh_words keeps the Korean word (README)."""
    assert _hanja("確率").ciphertext == _keys("확율")
    assert _hanja("確率", zh_words=["確率"]).ciphertext == _keys("확률")
    assert _hanja("自轉車").ciphertext == _keys("자전차")
    assert _hanja("自轉車", zh_words=["自轉車"]).ciphertext == _keys("자전거")


def test_the_law_moves_a_character_only_to_a_syllable_that_lists_it() -> None:
    """你 is listed under 니 only, so 你們 keeps 니; the pure rule is checked
    against a candidate predicate."""
    assert ko_hanja().syllables_by_char["你"] == ("니",)
    _typed_as("你們", "니문")
    rule = zh_ko_hanja.south_korean_reading
    nowhere = lambda syllable, char: False  # noqa: E731
    everywhere = lambda syllable, char: True  # noqa: E731
    assert rule("AB", "력사", nowhere) == "력사"
    assert rule("AB", "력사", everywhere) == "역사"
    assert rule("AB", "락원", everywhere) == "낙원"
    assert rule("AB", "뇨독", everywhere) == "요독"
    assert rule("AB", "노인", everywhere) == "노인"   # ㄴ before ㅗ is standard
    assert rule("AB", "냑사", everywhere) == "약사"
    assert rule("ABC", "비률렬", everywhere) == "비율렬"  # 률 after 비; 렬 after ㄹ stays
    assert rule("AB", "분렬", lambda s, c: s != "열") == "분렬"
    assert rule("A", "력", everywhere) == "력"       # one character: untouched
    assert rule("ABC", "토론회", everywhere) == "토론회"


def test_every_encoded_reading_is_the_baked_one_up_to_the_law() -> None:
    """Over every stored word reading and every encodable multi-character
    word of zh_phrases.tsv: the typed reading differs from the §6 table
    only by the law's substitutions, every character stays a candidate of
    its syllable (encode never raises), and the rule is idempotent."""
    hanja, readings = ko_hanja(), ko_hanja_readings()
    in_zh = zh_chars().readings_by_char
    from keypath.tables import zh_phrases

    words = set(readings.reading_by_word) | {
        w for w in zh_phrases().freq_by_word
        if len(w) >= 2 and all(c in in_zh and c in hanja.syllables_by_char for c in w)}
    law = {"ㄹ": {"ㄴ", "ㅇ"}, "ㄴ": {"ㅇ"}}
    changed = 0
    for word in sorted(words):
        baked = readings.reading(word)
        assert baked is not None, word
        typed = zh_ko_hanja.encode_reading(word)
        assert typed is not None and len(typed) == len(word)
        for i, (char, before, after) in enumerate(zip(word, baked, typed, strict=True)):
            assert char in hanja.candidates_by_syllable[after], (word, typed)
            if before == after:
                continue
            b, a = ko_dubeolsik.decompose(before), ko_dubeolsik.decompose(after)
            if i == 0:
                assert a[0] in law[b[0]] and a[1:] == b[1:], (word, baked, typed)
            else:
                assert (before, after) in {("렬", "열"), ("률", "율")}, (word, baked, typed)
                assert ko_dubeolsik.decompose(typed[i - 1])[2] in ("", "ㄴ"), (word, typed)
        assert zh_ko_hanja.south_korean_reading(
            word, typed, lambda s, c: c in hanja.candidates_by_syllable.get(s, ())) == typed
        changed += baked != typed
    # measured; the tables are immutable
    assert (len(words), changed) == (140_557, 3_370)


# ============================================================ decode rules

def _guk_key() -> dict[str, Any]:
    return copy.deepcopy(_hanja("國").key)


def test_decode_requires_an_index_in_range() -> None:
    key = _guk_key()
    unit = key["segments"][0]["words"][0]["units"][0]
    assert decode("rnr", key) == "國"
    unit["homophone_index"] = 57
    assert decode("rnr", key) == ko_hanja().candidates_by_syllable["국"][57]
    unit["homophone_index"] = 58
    with pytest.raises(DecodeError, match="homophone_index 58 out of range"):
        decode("rnr", key)
    del unit["homophone_index"]
    with pytest.raises(DecodeError, match="missing homophone_index"):
        decode("rnr", key)


@pytest.mark.parametrize(
    ("cipher", "match"),
    [
        ("Eha", "'똠' has no hanja candidates"),     # a syllable hanja.txt never reads
        ("rrr", "types no single syllable"),         # in the alphabet, but no unit
        ("r,r", "outside the ko_dubeolsik alphabet"),
        ("su3", "outside the ko_dubeolsik alphabet"),  # a Dàqiān unit
    ],
)
def test_decode_rejects_units_with_no_hanja(cipher: str, match: str) -> None:
    key = _guk_key()
    with pytest.raises(DecodeError, match=match):
        decode(cipher, key)


def test_a_lone_jamo_is_no_hanja_unit() -> None:
    key = _guk_key()
    key["segments"][0]["words"][0]["units"][0]["len"] = 1
    with pytest.raises(DecodeError, match="'ㄱ' has no hanja candidates"):
        decode("r", key)


def test_a_1_0_key_cannot_use_hanja_conversion() -> None:
    key = _guk_key()
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        decode("rnr", dict(key, keypath="1.0"))


def test_route_tail_must_be_the_hanja_tail() -> None:
    key = _guk_key()
    key["segments"][0]["route"] = ["homophone:zh", "keystroke:ko_dubeolsik"]
    with pytest.raises(KeyValidationError, match="not the route tail"):
        decode("rnr", key)


# ============================================================ routes

def _first_typable(en_word: str) -> str:
    """The zh word tier 1 takes onto the hanja surface: the first CC-CEDICT
    candidate whose gloss list holds the English word and that the surface
    can type."""
    table = cedict()
    return next(c for c in table.candidates_by_en[en_word]
                if en_word in table.glosses_by_trad.get(c, ())
                and zh_ko_hanja.SURFACE.encode_word(c, "keyed") is not None)


@pytest.mark.parametrize(
    ("source", "text", "hops"),
    [
        ("en", "i love the music of the world", ["translate:en>zh"]),
        ("en", "school friend book water mountain", ["translate:en>zh"]),
        ("es", "amigo música agua escuela", ["translate:es>en", "translate:en>zh"]),
        ("ko", "친구 학교 음악 세계", ["translate:ko>en", "translate:en>zh"]),
    ],
)
def test_pivot_routes_onto_the_hanja_surface(source: str, text: str, hops: list[str]) -> None:
    result = encode(text, source_language=source, route_language="zh", layout="ko_dubeolsik")
    assert decode(result.ciphertext, result.key) == text
    [segment] = result.key["segments"]
    assert (segment["language"], segment["layout"], segment["route"]) == (
        "zh", "ko_dubeolsik", hops + TAIL)
    translated = [w for w in segment["words"] if "translation" in w or "translations" in w]
    assert len(translated) >= 3
    assert all(isinstance(u.get("homophone_index"), int) for u in _units(result.key))


def test_en_to_zh_record_points_into_the_cedict_gloss_list() -> None:
    result = _hanja("friend", source_language="en", route_language="zh")
    [word] = result.key["segments"][0]["words"]
    zh_word = _first_typable("friend")
    assert word["translation"] == {
        "tier": 1, "index": cedict().glosses_by_trad[zh_word].index("friend")}
    reading = zh_ko_hanja.encode_reading(zh_word) or ""
    assert result.ciphertext == _keys(reading)
    assert [u["homophone_index"] for u in word["units"]] == [
        _index(c, s) for c, s in zip(zh_word, reading)]


def test_es_and_ko_pivots_index_each_hops_list() -> None:
    es = _hanja("amigo", source_language="es", route_language="zh")
    _es_en_record, second = es.key["segments"][0]["words"][0]["translations"]
    assert es_en().translations_by_es["amigo"][0] == "friend"
    zh_word = _first_typable("friend")
    assert second == {"tier": 1, "index": cedict().glosses_by_trad[zh_word].index("friend")}
    ko = _hanja("친구", source_language="ko", route_language="zh")
    ko_first, ko_second = ko.key["segments"][0]["words"][0]["translations"]
    assert kengdic().candidates_by_en["friend"][ko_first["index"]] == "친구"
    assert ko_second == second
    assert ko.ciphertext == es.ciphertext == _keys(zh_ko_hanja.encode_reading(zh_word) or "")


def test_free_mode_on_the_hanja_surface_raises() -> None:
    with pytest.raises(EncodeError, match="free translation"):
        encode("hello there", source_language="en", route_language="zh",
               layout="ko_dubeolsik", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("國家", source_language="zh", layout="ko_dubeolsik", translation_mode="free")
    with pytest.raises(EncodeError, match="free translation"):
        encode("amigo", source_language="es", route_language="zh", layout="ko_dubeolsik",
               translation_mode="free")
    # the same en message is fine in free mode on (zh, zh_daqian)
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    assert decode(free.ciphertext, free.key) == "hello there"


def test_hand_built_tier2_key_on_the_hanja_surface_does_not_decode() -> None:
    free = encode("hello there", source_language="en", route_language="zh",
                  translation_mode="free")
    tier2 = free.key["segments"][0]["words"][0]["translation"]
    lexical = _hanja("hello", source_language="en", route_language="zh")
    key = copy.deepcopy(lexical.key)
    key["segments"][0]["words"][0]["translation"] = tier2
    validate_key(key)  # structurally a fine 1.1 key ...
    with pytest.raises(DecodeError, match="tier-2 translation record is only valid on"):
        decode(lexical.ciphertext, key)  # ... but tier 2 lives on (zh, zh_daqian) only
    native = copy.deepcopy(_guk_key())
    native["segments"][0]["words"][0]["translation"] = dict(tier2)
    with pytest.raises(DecodeError, match=r"tier-2.*no hops"):
        decode("rnr", native)


def test_ko_source_with_hanja_keeps_the_hanja_as_tier3() -> None:
    """On (ko, ko_dubeolsik) hanja are not ko text: they ride as literals."""
    result = encode("國家는 우리", source_language="ko")
    assert decode(result.ciphertext, result.key) == "國家는 우리"
    assert result.key["segments"][0]["words"][0] == {"literal": {"tier": 3, "text": "國家"}}
    assert result.ciphertext == _keys("는우리")
    assert _literals(result.key) == ["國家"]


def test_mixed_daqian_pinyin_and_hanja_segments() -> None:
    """One zh message, three zh surfaces: the same text domain, one
    ciphertext alphabet per segment."""
    text = "國家十月北京"
    result = encode(text, source_language="zh", segments=[
        {"length": 2, "route": "zh", "layout": "ko_dubeolsik"},
        {"length": 2, "route": "zh", "layout": "zh_pinyin"},
        {"length": 2, "route": "zh", "layout": "zh_daqian"},
    ])
    assert decode(result.ciphertext, result.key) == text
    assert result.ciphertext.startswith("rnrrk")
    assert [s["layout"] for s in result.key["segments"]] == [
        "ko_dubeolsik", "zh_pinyin", "zh_daqian"]


# ================================== §10: the acceptance message (golden)

ACCEPTANCE_TEXT = "안녕하세요 한국어 친구 학교 음악 세계"
ACCEPTANCE_SEGMENTS = [
    {"length": len("안녕하세요 한국어 "), "route": "ko"},
    {"length": len("친구 학교 "), "route": "zh", "layout": "ko_dubeolsik"},
    {"length": len("음악 세계"), "route": "en", "layout": "en_identity"},
]


def test_acceptance_message_round_trips() -> None:
    """07 §10 M9: source ko, segments [ko (>= 2 words), ko->en->zh on
    ko_dubeolsik, ko->en]."""
    result = encode(ACCEPTANCE_TEXT, source_language="ko", segments=ACCEPTANCE_SEGMENTS)
    assert decode(result.ciphertext, result.key) == ACCEPTANCE_TEXT
    segs = result.key["segments"]
    assert [(s["language"], s["layout"], s["route"]) for s in segs] == [
        ("ko", "ko_dubeolsik", ["keystroke:ko_dubeolsik"]),
        ("zh", "ko_dubeolsik", ["translate:ko>en", "translate:en>zh", *TAIL]),
        ("en", "en_identity", ["translate:ko>en", "keystroke:en_identity"]),
    ]
    assert len([w for w in segs[0]["words"] if "units" in w]) == 2
    assert all("translations" in w for w in segs[1]["words"] if "units" in w)
    assert len([w for w in segs[1]["words"] if "units" in w]) == 2
    assert all("translation" in w for w in segs[2]["words"] if "units" in w)
    assert _literals(result.key) == [" ", " "]  # the spaces closing segments 0 and 1
    # every character of the whole ciphertext is on the Dubeolsik keyboard
    assert set(result.ciphertext) <= zh_ko_hanja.SURFACE.alphabet


def test_acceptance_message_golden_triple() -> None:
    """07 §1.9 for the pinned triple: re-encoding gives the identical
    ciphertext and the shipped key (minus keypath and tables_sha256); the
    shipped key names an accepted edition and decodes to the plaintext."""
    triple = json.loads(TRIPLE_FILE.read_text(encoding="utf-8"))
    assert triple["plaintext"] == ACCEPTANCE_TEXT
    assert triple["source_language"] == "ko" and triple["segments"] == ACCEPTANCE_SEGMENTS
    shipped = triple["key"]
    assert shipped["tables_sha256"] in known_editions()
    assert decode(triple["ciphertext"], shipped) == triple["plaintext"]
    minted = encode(triple["plaintext"], source_language=triple["source_language"],
                    segments=triple["segments"])
    assert minted.ciphertext == triple["ciphertext"]

    def strip(key: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in key.items() if k not in ("keypath", "tables_sha256")}

    assert strip(minted.key) == strip(shipped)
    assert shipped["keypath"] == "1.1"


# ================================================ analyze, lookup, layouts

def test_analyze_reports_58_for_rnr_on_hanja_and_1_on_ko(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """07 §10 M9: `rnr` is 58 candidates on (zh, ko_dubeolsik), 1 on (ko,
    ko_dubeolsik)."""
    hanja = _hanja("國")
    assert hanja.ciphertext == "rnr"
    [segment] = analyze(hanja.key, "rnr")["segments"]
    assert (segment["language"], segment["layout"]) == ("zh", "ko_dubeolsik")
    assert segment["unit_candidate_counts"] == [58] and segment["unit_errors"] == []
    ko = encode("국", source_language="ko")
    assert ko.ciphertext == "rnr"
    assert analyze(ko.key, "rnr")["segments"][0]["unit_candidate_counts"] == [1]
    key_file = tmp_path / "k.json"
    key_file.write_text(json.dumps(hanja.key, ensure_ascii=False), encoding="utf-8")
    assert main(["analyze", "--key", str(key_file), "rnr"]) == 0
    assert "candidate set sizes: [58]" in capsys.readouterr().out


def test_analyze_reports_a_unit_with_no_hanja_as_an_error() -> None:
    key = _guk_key()
    report = analyze(key, "Eha")
    [segment] = report["segments"]
    assert segment["unit_candidate_counts"] == [None]
    assert "has no hanja candidates" in segment["unit_errors"][0]["error"]


def _golden_messages() -> list[tuple[str, str, dict[str, Any]]]:
    out = []
    for vec in GOLDEN:
        result = encode(vec["plaintext"], source_language="zh", layout="ko_dubeolsik",
                        **vec["encode_kwargs"])
        out.append((vec["plaintext"], result.ciphertext, result.key))
    triple = json.loads(TRIPLE_FILE.read_text(encoding="utf-8"))
    out.append((triple["plaintext"], triple["ciphertext"], triple["key"]))
    return out


def test_analyze_and_lookup_agree_on_every_unit_of_the_new_goldens() -> None:
    checked = 0
    for _plain, ciphertext, key in _golden_messages():
        counts = [c for s in analyze(key, ciphertext)["segments"]
                  for c in s["unit_candidate_counts"]]
        pos = 0
        units = [(s, u) for s in key["segments"] for w in s["words"] for u in w.get("units", [])]
        for (segment, unit), count in zip(units, counts, strict=True):
            chunk = ciphertext[pos : pos + unit["len"]]
            pos += unit["len"]
            entry = lookup([chunk], segment["layout"],
                           language=segment["language"])["chunks"][0]["surfaces"][0]
            assert entry["well_formed"] and entry["public_size"] == count, chunk
            if segment["layout"] == "ko_dubeolsik" and segment["language"] == "zh":
                assert entry["size"] == count == len(
                    ko_hanja().candidates_by_syllable[entry["reading"]])
            checked += 1
        assert pos == len(ciphertext)
    assert checked >= 20


def test_lookup_shows_both_ko_dubeolsik_surfaces(capsys: pytest.CaptureFixture[str]) -> None:
    report = lookup(["rnr"], "ko_dubeolsik")
    ko_entry, zh_entry = report["chunks"][0]["surfaces"]
    assert (ko_entry["surface"], zh_entry["surface"]) == ("(ko, ko_dubeolsik)",
                                                          "(zh, ko_dubeolsik)")
    assert ko_entry["size"] == 1 and ko_entry["identity"]
    assert zh_entry["reading"] == "국" and zh_entry["romanized"] is None
    assert zh_entry["size"] == zh_entry["public_size"] == 58 and not zh_entry["identity"]
    assert zh_entry["candidates"][:3] == [
        {"rank": 0, "candidate": "國"}, {"rank": 1, "candidate": "局"},
        {"rank": 2, "candidate": "菊"}]
    only = lookup(["rnr"], "ko_dubeolsik", language="zh")["chunks"][0]["surfaces"]
    assert [e["surface"] for e in only] == ["(zh, ko_dubeolsik)"]
    assert main(["lookup", "--layout", "ko_dubeolsik", "rnr", "--top", "3"]) == 0
    out = capsys.readouterr().out
    assert "rnr · (ko, ko_dubeolsik) · well-formed: yes" in out
    assert "rnr · (zh, ko_dubeolsik) · well-formed: yes\n  reading: 국\n  candidates: 58\n" \
           "  0:國 1:局 2:菊  (+55 more)" in out
    assert out.index("(ko, ko_dubeolsik)") < out.index("(zh, ko_dubeolsik)")


def test_lookup_a_unit_that_only_ko_reads(capsys: pytest.CaptureFixture[str]) -> None:
    """A lone jamo or a syllable hanja.txt never reads is well-formed on (ko,
    ko_dubeolsik) only; lookup still exits 0 (well-formed on some surface)."""
    for chunk, text in (("r", "ㄱ"), ("Eha", "똠")):
        ko_entry, zh_entry = lookup([chunk], "ko_dubeolsik")["chunks"][0]["surfaces"]
        assert ko_entry["well_formed"] and ko_entry["reading"] == text
        assert not zh_entry["well_formed"]
        assert f"{text!r} has no hanja candidates" in zh_entry["error"]
    assert main(["lookup", "--layout", "ko_dubeolsik", "--language", "zh", "r"]) == 1
    assert "violated rule" in capsys.readouterr().out
    assert main(["lookup", "--layout", "ko_dubeolsik", "r"]) == 0


def test_lookup_gloss_shows_the_hanja_meaning_for_the_reading(
    capsys: pytest.CaptureFixture[str]
) -> None:
    """--gloss on (zh, ko_dubeolsik) is hanja.txt's meaning for the (syllable,
    hanja) pair: 樂 means differently under 락 and 악."""
    guk = lookup(["rnr"], "ko_dubeolsik", language="zh", gloss=True, top=2)
    items = guk["chunks"][0]["surfaces"][0]["candidates"]
    assert items == [{"rank": 0, "candidate": "國", "gloss": ["나라 국"]},
                     {"rank": 1, "candidate": "局", "gloss": ["부분 국, 판 국"]}]
    rak = lookup(["fkr"], "ko_dubeolsik", language="zh", gloss=True)["chunks"][0]["surfaces"][0]
    ak = lookup(["dkr"], "ko_dubeolsik", language="zh", gloss=True)["chunks"][0]["surfaces"][0]
    rak_item = next(i for i in rak["candidates"] if i["candidate"] == "樂")
    ak_item = next(i for i in ak["candidates"] if i["candidate"] == "樂")
    assert rak_item["gloss"] == ["즐거울 락, 즐길 락"] and ak_item["gloss"] == ["풍류 악, 즐길 악"]
    assert zh_ko_hanja.SURFACE.gloss is not None
    assert zh_ko_hanja.SURFACE.gloss("价", "가") == ()  # an entry without a gloss
    assert main(["lookup", "--layout", "ko_dubeolsik", "--gloss", "--top", "1", "rnr"]) == 0
    out = capsys.readouterr().out
    assert "  0:國  나라 국" in out
    assert "(no gloss dictionary for this surface)" in out  # the (ko, ko_dubeolsik) entry
    assert render(guk) == render(lookup(["rnr"], "ko_dubeolsik", language="zh", gloss=True,
                                        top=2))


def test_layouts_lists_both_surfaces_on_ko_dubeolsik() -> None:
    [entry] = describe_layouts("ko_dubeolsik")
    assert entry["surfaces"] == ["(ko, ko_dubeolsik)", "(zh, ko_dubeolsik)"]
    assert entry["alphabet"] == "a-z E O-R T W"


# ===================================================== editions (§1.5(b))

@pytest.mark.parametrize("edition", ["v1.0", "v1.1", "v1.2"])
@pytest.mark.parametrize(
    ("text", "kwargs"),
    [
        ("國家", {"source_language": "zh", "layout": "ko_dubeolsik"}),
        ("friend", {"source_language": "en", "route_language": "zh", "layout": "ko_dubeolsik"}),
    ],
)
def test_a_hanja_key_needs_an_edition_listing_the_hanja_tables(
    edition: str, text: str, kwargs: dict[str, Any]
) -> None:
    result = encode(text, **kwargs)
    sha = hashlib.sha256((TABLES / "editions" / f"{edition}.md").read_bytes()).hexdigest()
    with pytest.raises(KeyValidationError,
                       match=r"surface \(zh, ko_dubeolsik\) reads table ko_hanja\.tsv"):
        decode(result.ciphertext, dict(result.key, tables_sha256=sha))


def test_encode_refuses_a_hanja_key_its_edition_does_not_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    shutil.copyfile(root / "editions" / "v1.2.md", root / "VERSIONS.md")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    with pytest.raises(EncodeError, match=r"^segment 0: surface \(zh, ko_dubeolsik\) reads "
                       r"table ko_hanja\.tsv, which edition VERSIONS\.md does not list"):
        encode("國家", source_language="zh", layout="ko_dubeolsik")
    assert decode(*_ck(encode("國家", source_language="zh"))) == "國家"


# ============================================================= CLI + demo

def test_cli_encode_and_decode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "zh", "--layout", "ko_dubeolsik",
                 "--out", str(key_file), "國家"]) == 0
    assert capsys.readouterr().out.splitlines() == ["rnrrk", "leakage: 0.000"]
    assert main(["decode", "--key", str(key_file), "rnrrk"]) == 0
    assert capsys.readouterr().out.strip() == "國家"


def _readme_encodes() -> list[tuple[list[str], list[str]]]:
    """Every `.venv/bin/keypath encode ...` line of the README's Korean
    example block with the `# ...` output lines under it."""
    lines = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    out = []
    for i, line in enumerate(lines):
        if line.startswith(".venv/bin/keypath encode ") and (
                "--source-lang ko" in line or "ko_dubeolsik" in line):
            shown = []
            for nxt in lines[i + 1 :]:
                if not nxt.startswith("# "):
                    break
                shown.append(nxt[2:])
            out.append((shlex.split(line)[1:], shown))
    return out


def test_readme_korean_examples_are_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    examples = _readme_encodes()
    commands = [" ".join(argv) for argv, _shown in examples]
    assert any("--source-lang ko" in c and "안녕하세요" in c for c in commands)
    assert any("--layout ko_dubeolsik" in c and "國家" in c for c in commands)
    monkeypatch.chdir(tmp_path)
    for argv, shown in examples:
        assert main(argv) == 0, argv
        assert capsys.readouterr().out.splitlines() == shown, argv
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "`ko_dubeolsik`" in readme and "hanja" in readme


def test_readme_reading_rule_examples_are_real_output() -> None:
    """The README's hanja-reading sentence."""
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for word, cipher, syllables in (("歷史", "durtk", "역사"), ("比率", "qldbf", "비율"),
                                    ("年", "sus", "년")):
        assert f"{word} is `{cipher}` ({syllables}" in readme, word
        assert _hanja(word).ciphertext == cipher == _keys(syllables)
    assert "確率 splits into 確 + 率 (확율) unless given as one word (확률)" in readme
    assert _hanja("確率").ciphertext == _keys("확율")
    assert _hanja("確率", zh_words=["確率"]).ciphertext == _keys("확률")


_NODE_DECODE = r"""
const fs = require("fs");
const html = fs.readFileSync(process.argv[1], "utf-8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const m = { exports: {} };
new Function("module", "window", script)(m, undefined);
try { console.log(JSON.stringify({ ok: m.exports.decodeKeypath(process.argv[2], JSON.parse(process.argv[3])) })); }
catch (e) { console.log(JSON.stringify({ error: e.message })); }
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
@pytest.mark.parametrize(
    ("text", "kwargs", "decodes"),
    [
        # 행 up to 1 and 복 0: challenge-06 types both
        ("幸福", {}, True),
        # no shipped challenge types 국, nor walks 'friend' back through en>zh
        ("國家", {}, False),
        ("friend", {"source_language": "en", "route_language": "zh"}, False),
    ],
)
def test_demo_never_misreads_hanja_keys(text: str, kwargs: dict[str, Any], decodes: bool) -> None:
    """M11 (docs/07 §10): the demo's JS decoder reads hanja conversion with
    only the hanja lists the shipped challenges need.  A hanja key decodes
    exactly as here, or is refused naming what the demo lacks; it is never
    misread."""
    result = _hanja(text, **kwargs)
    proc = subprocess.run(
        ["node", "-e", _NODE_DECODE, str(ROOT / "demo" / "index.html"), result.ciphertext,
         json.dumps(result.key, ensure_ascii=False)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    if decodes:
        assert got == {"ok": decode(result.ciphertext, result.key)}
    else:
        assert "not embedded in this demo" in got["error"], got


@pytest.mark.parametrize("reading", ["국가", "", "가"])
def test_an_inconsistent_reading_choice_is_not_encodable_not_an_error(
    monkeypatch: pytest.MonkeyPatch, reading: str
) -> None:
    """IMP-6: the Surface contract is None for "not encodable here" (the
    caller falls back to a literal or the next candidate), never a raise.
    The shipped tables are consistent, so a stubbed reading choice stands in
    for an inconsistent one: two syllables for one character, none, or a
    syllable ko_hanja.tsv does not list 國 under."""
    assert zh_ko_hanja.encode_word("國", "keyed") == ([{"len": 3, "homophone_index": 0}], "rnr")
    monkeypatch.setattr(zh_ko_hanja, "encode_reading", lambda word: reading)
    assert zh_ko_hanja.encode_word("國", "keyed") is None
    result = encode("國", source_language="zh", layout="ko_dubeolsik")
    assert result.ciphertext == ""
    assert result.key["segments"][0]["words"] == [{"literal": {"tier": 3, "text": "國"}}]
