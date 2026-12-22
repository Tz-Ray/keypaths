import json
from pathlib import Path

import pytest

from keypath.analyze import analyze, render
from keypath.walk import decode, encode

PUZZLE = Path(__file__).resolve().parent.parent / "puzzles" / "challenge-01"


def test_analyze_challenge01_candidate_sizes() -> None:
    key = json.loads((PUZZLE / "key.json").read_text(encoding="utf-8"))
    report = analyze(key, "su3cl3")
    seg = report["segments"][0]
    # documented in the solve path: ㄋㄧˇ has 32 candidates, ㄏㄠˇ has 4
    assert seg["unit_candidate_counts"] == [32, 4]
    assert seg["forced_units"] == 0
    assert report["leakage"] == 0.0
    assert report["plaintext_chars"] == 2
    text = render(report)
    assert "32" in text and "keyspace" in text


def test_analyze_key_only_mode() -> None:
    result = encode("你好abc", source_language="zh")
    report = analyze(result.key)
    assert report["leaked_chars"] == 3
    assert "leakage" not in report  # needs ciphertext to know plaintext length
    assert report["segments"][0]["literal_chars"] == 3


def test_analyze_inline_units_are_forced() -> None:
    result = encode("東京", source_language="ja", selector_mode="inline")
    report = analyze(result.key, result.ciphertext)
    seg = report["segments"][0]
    assert seg["unit_candidate_counts"] == [1]  # public digit selects
    assert seg["forced_units"] == 1


def test_analyze_keyed_ja_counts_candidates() -> None:
    result = encode("東京", source_language="ja", selector_mode="keyed")
    report = analyze(result.key, result.ciphertext)
    assert report["segments"][0]["unit_candidate_counts"][0] >= 2


def test_analyze_translated_words_counted() -> None:
    result = encode("hello there", source_language="en", route_language="zh")
    report = analyze(result.key, result.ciphertext)
    assert report["segments"][0]["translated_words"] == 2
    assert report["leakage"] == 0.0


# ------------------------------------ docs/07 §3: analyze via unit_candidates

def test_unparseable_unit_is_an_error_not_a_forced_unit() -> None:
    """Regression: a key claiming a zh_daqian unit 'ni3' (ㄙㄛˇ: well-shaped
    keys, but no syllable) used to count as a candidate set of size 1."""
    key = encode("你", source_language="zh").key
    report = analyze(key, "ni3")
    seg = report["segments"][0]
    assert seg["unit_candidate_counts"] == [None]
    assert seg["forced_units"] == 0
    assert seg["keyspace_log10"] == 0.0
    [err] = seg["unit_errors"]
    assert err["unit"] == 0 and err["chunk"] == "ni3"
    assert "not a syllable" in err["error"]
    assert "decode_error" in report
    text = render(report)
    assert "error" in text and "'ni3'" in text


def test_unit_errors_are_excluded_from_the_keyspace() -> None:
    key = encode("你好", source_language="zh").key
    seg = analyze(key, "ni3cl3")["segments"][0]
    assert seg["unit_candidate_counts"] == [None, 4]
    assert seg["keyspace_log10"] == 0.6  # log10(4) only
    assert seg["forced_units"] == 0
    good = analyze(key, "su3cl3")["segments"][0]
    assert good["unit_candidate_counts"] == [32, 4] and good["unit_errors"] == []


@pytest.mark.parametrize(
    ("text", "source", "cipher", "why"),
    [
        ("你好", "zh", "Qu3cl3", "alphabet"),       # outside the zh_daqian alphabet
        ("hello", "en", "hel3o", "alphabet"),       # outside the en_identity alphabet
        ("año", "es", "1ano", "no base letter"),    # a selector digit first
        ("你好", "zh", "su3cl", "mid-unit"),         # truncated ciphertext
    ],
)
def test_bad_units_are_reported_per_unit(text: str, source: str, cipher: str, why: str) -> None:
    result = encode(text, source_language=source)
    seg = analyze(result.key, cipher)["segments"][0]
    assert None in seg["unit_candidate_counts"]
    assert seg["unit_errors"]
    assert any(why in e["error"] for e in seg["unit_errors"])


def test_a_keyed_index_on_a_reading_without_candidates_is_an_error() -> None:
    """§3: 'ぬゐ' is a kana-identity unit (no SKK reading).  A key that gives
    it a homophone_index claims a candidate set that does not exist: decode
    rejects it, so analyze must report an error, not a forced size-1 set."""
    from keypath.errors import DecodeError

    result = encode("ぬゐ", source_language="ja")
    assert result.ciphertext == "nuwi"
    assert result.key["segments"][0]["words"] == [{"units": [{"len": 4}]}]
    ok = analyze(result.key, result.ciphertext)["segments"][0]
    assert ok["unit_candidate_counts"] == [1] and ok["unit_errors"] == []  # genuine identity

    key = json.loads(json.dumps(result.key))
    key["segments"][0]["words"][0]["units"][0]["homophone_index"] = 0
    with pytest.raises(DecodeError, match="not in the SKK reading table"):
        decode(result.ciphertext, key)
    report = analyze(key, result.ciphertext)
    seg = report["segments"][0]
    assert seg["unit_candidate_counts"] == [None]
    assert seg["forced_units"] == 0 and seg["keyspace_log10"] == 0.0
    [err] = seg["unit_errors"]
    assert err["chunk"] == "nuwi" and "no candidates" in err["error"]
    assert "decode_error" in report


@pytest.mark.parametrize(
    ("text", "source", "mode", "index", "why"),
    [
        ("你好", "zh", "keyed", 32, "out of range"),       # ㄋㄧˇ has 32 candidates
        ("東京", "ja", "inline", 0, "inline"),               # public digit, no index
        ("año", "es", "keyed", 0, "no candidates"),         # identity surface
        ("hello", "en", "keyed", 0, "no candidates"),       # identity surface
    ],
)
def test_a_key_index_decode_rejects_is_a_unit_error(
    text: str, source: str, mode: str, index: int, why: str
) -> None:
    result = encode(text, source_language=source, selector_mode=mode)
    key = json.loads(json.dumps(result.key))
    key["segments"][0]["words"][0]["units"][0]["homophone_index"] = index
    report = analyze(key, result.ciphertext)
    seg = report["segments"][0]
    assert seg["unit_candidate_counts"][0] is None
    assert why in seg["unit_errors"][0]["error"]
    assert "decode_error" in report


def test_identity_units_count_one_when_well_formed() -> None:
    result = encode("año nuevo", source_language="es")
    seg = analyze(result.key, result.ciphertext)["segments"][0]
    assert seg["unit_candidate_counts"] == [1, 1]
    assert seg["forced_units"] == 2 and seg["unit_errors"] == []


def test_analyze_uses_the_surface_unit_candidates() -> None:
    """analyze's count per unit is exactly the registry surface's
    unit_candidates(...).public_size (the function lookup shares)."""
    from keypath import registry

    for text, source, mode in [("東京は日本の首都です", "ja", "keyed"),
                               ("東京は日本の首都です", "ja", "inline"),
                               ("無所不能", "zh", "keyed")]:
        result = encode(text, source_language=source, selector_mode=mode)
        seg_key = result.key["segments"][0]
        surface = registry.surface(seg_key["language"], seg_key["layout"])
        expected, pos = [], 0
        for word in seg_key["words"]:
            for unit in word.get("units", []):
                chunk = result.ciphertext[pos : pos + unit["len"]]
                expected.append(surface.unit_candidates(chunk, mode).public_size)
                pos += unit["len"]
        seg = analyze(result.key, result.ciphertext)["segments"][0]
        assert seg["unit_candidate_counts"] == expected
        assert seg["unit_errors"] == []


def test_analyze_leakage_divides_by_the_decoded_length() -> None:
    """IMP-3: decode returns the normalized text; normalizing it again can
    shorten it (en: Ϊ́ -> 2 chars -> 1), which reported leakage 2.000.
    analyze now agrees with encode's leakage."""
    result = encode("Ϊ́", source_language="en")
    report = analyze(result.key, result.ciphertext)
    assert report["leaked_chars"] == 2 and report["plaintext_chars"] == 2
    assert report["leakage"] == result.leakage == 1.0
    assert "leakage: 1.000 (2/2 chars)" in render(report)
