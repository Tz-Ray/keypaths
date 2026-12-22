import json
import re
from pathlib import Path

import pytest

from keypath.errors import KeyValidationError
from keypath.keyspec import compute_leakage, validate_key
from keypath.tables import tables_sha256


def make_key() -> dict:
    return {
        "keypath": "1.0",
        "tables_sha256": tables_sha256(),
        "source_language": "zh",
        "segments": [
            {
                "language": "zh",
                "layout": "zh_daqian",
                "route": ["homophone:zh", "keystroke:zh_daqian"],
                "selector_mode": "keyed",
                "words": [
                    {
                        "units": [
                            {"len": 3, "homophone_index": 0},
                            {"len": 3, "homophone_index": 0},
                        ]
                    }
                ],
            }
        ],
    }


def test_valid_key_passes() -> None:
    validate_key(make_key())


def test_literal_word_passes() -> None:
    key = make_key()
    key["segments"][0]["words"].append({"literal": {"tier": 3, "text": "abc"}})
    validate_key(key)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda k: k.pop("keypath"),
        lambda k: k.pop("tables_sha256"),
        lambda k: k.pop("segments"),
        lambda k: k.update(keypath="2.0"),
        lambda k: k["segments"][0].pop("language"),
        lambda k: k["segments"][0].pop("route"),
        lambda k: k["segments"][0].update(selector_mode="psychic"),
        lambda k: k["segments"][0]["words"][0]["units"][0].update(len=0),
        lambda k: k["segments"][0]["words"][0]["units"][0].update(len="3"),
        lambda k: k["segments"][0]["words"][0]["units"][0].update(homophone_index=-1),
        lambda k: k["segments"][0]["words"][0]["units"][0].pop("len"),
        lambda k: k["segments"][0]["words"].append({}),  # neither units nor literal
        lambda k: k.update(segments="nope"),
        # translation-record malformations (M3, docs/06 §6)
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 1}),
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 2, "patch": []}),
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 2, "engine": "mockmt-1"}),
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 3}),
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 4, "index": 0}),
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": True, "index": 0}),
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 1, "index": True}),
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 1, "index": -1}),
        lambda k: k["segments"][0]["words"][0].update(
            translation={"tier": 2, "engine": "mockmt-1", "patch": [[0, 1]]}
        ),
        lambda k: k["segments"][0]["words"][0]["units"][0].update(len=True),
    ],
)
def test_invalid_keys_rejected(mutate) -> None:
    key = make_key()
    mutate(key)
    with pytest.raises(KeyValidationError):
        validate_key(key)


_BAD_SPANS = [[6, 7, 5], ["0", 1, "x"], [0, 1.0, "x"], [True, 1, "x"], [-1, 1, "x"],
              [0, 1, "x", "y"], [0, 1, None]]


@pytest.mark.parametrize("span", _BAD_SPANS)
def test_malformed_patch_spans_fail_decode_but_not_leakage(span: list) -> None:
    """A patch span is [start, end, replacement] (06 §6).  Decode rejects any
    other span with DecodeError (the v1.0 contract); leakage counting (encode,
    analyze) must not crash on one."""
    from keypath.errors import DecodeError
    from keypath.walk import decode, encode

    result = encode("hello there", source_language="en", route_language="zh",
                    translation_mode="free")
    word = result.key["segments"][0]["words"][0]
    word["translation"]["patch"] = [[0, 0, "ab"], span]
    with pytest.raises(DecodeError):
        decode(result.ciphertext, result.key)
    # only a 3-item span's text is stored plaintext; anything else counts 0
    extra = len(span[2]) if len(span) == 3 and isinstance(span[2], str) else 0
    assert compute_leakage(result.key, normalized_length=4) == pytest.approx((2 + extra) / 4)


def test_leakage_skips_malformed_patch_spans() -> None:
    """compute_leakage never crashes on an unvalidated key: a span that is not
    [start, end, text] contributes nothing."""
    key = make_key()
    key["segments"][0]["words"][0]["translation"] = {
        "tier": 2, "engine": "mockmt-1", "patch": [[0, 1, "ab"], [6, 7, 5], [1], "x"],
    }
    assert compute_leakage(key, normalized_length=4) == pytest.approx(2 / 4)


def test_leakage_computation() -> None:
    key = make_key()
    assert compute_leakage(key, normalized_length=2) == 0.0
    key["segments"][0]["words"].append({"literal": {"tier": 3, "text": "abc"}})
    assert compute_leakage(key, normalized_length=5) == pytest.approx(3 / 5)


def test_leakage_empty_message_is_zero() -> None:
    key = make_key()
    key["segments"] = []
    assert compute_leakage(key, normalized_length=0) == 0.0


# ------------------------------------------------ docs/07 §2 key format 1.1

def _en_key(version: str = "1.1") -> dict:
    return {
        "keypath": version,
        "tables_sha256": tables_sha256(),
        "source_language": "en",
        "segments": [
            {
                "language": "en",
                "layout": "en_identity",
                "route": ["keystroke:en_identity"],
                "selector_mode": "keyed",
                "words": [{"units": [{"len": 5}]}],
            }
        ],
    }


@pytest.mark.parametrize("version", ["1.0", "1.1"])
def test_both_key_versions_validate(version: str) -> None:
    key = make_key()
    key["keypath"] = version
    validate_key(key)
    validate_key(_en_key(version))


@pytest.mark.parametrize("version", ["1.2", "2.0", "1", 1.1, None])
def test_other_key_versions_rejected(version) -> None:
    key = make_key()
    key["keypath"] = version
    with pytest.raises(KeyValidationError, match=r"\$\.keypath"):
        validate_key(key)


@pytest.mark.parametrize("version", ["1.0", "1.1"])
@pytest.mark.parametrize(
    ("mutate", "where"),
    [
        # a layout registered for another language
        (lambda k: k["segments"][0].update(layout="ja_romaji"), "layout"),
        (lambda k: k["segments"][0].update(layout="zh_fake"), "layout"),
        (lambda k: k["segments"][0].update(layout=""), "layout"),
        # unregistered languages
        (lambda k: k.update(source_language="xx"), "source_language"),
        (lambda k: k["segments"][0].update(language="xx"), "language"),
        (lambda k: k["segments"][0].update(language=None), "language"),
        # the route's surface tail must be the one registered for the pair
        (lambda k: k["segments"][0].update(route=["homophone:ja", "keystroke:ja_romaji"]), "route"),
        (lambda k: k["segments"][0].update(route=["keystroke:zh_daqian"]), "route"),
        (lambda k: k["segments"][0].update(
            route=["homophone:zh", "keystroke:zh_daqian", "translate:en>zh"]), "route"),
        (lambda k: k["segments"][0].update(
            route=["homophone:zh", "translate:en>zh", "keystroke:zh_daqian"]), "route"),
    ],
)
def test_surface_rules(version: str, mutate, where: str) -> None:
    key = make_key()
    key["keypath"] = version
    mutate(key)
    with pytest.raises(KeyValidationError, match=re.escape(where)):
        validate_key(key)


def test_zh_pinyin_needs_its_route_tail_and_key_format_1_1() -> None:
    """(zh, zh_pinyin) is registered at M8 (docs/07 §3): a 1.1 key may name
    it with its own route tail; a 1.0 key may not name it at all."""
    key = make_key()
    key["keypath"] = "1.1"
    key["segments"][0]["layout"] = "zh_pinyin"
    with pytest.raises(KeyValidationError, match="route"):
        validate_key(key)  # still the Daqian tail
    key["segments"][0]["route"] = ["homophone:zh", "keystroke:zh_pinyin"]
    validate_key(key)
    key["keypath"] = "1.0"
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        validate_key(key)


def test_route_tail_after_hops_is_checked() -> None:
    key = make_key()
    key["source_language"] = "en"
    key["segments"][0]["route"] = ["translate:en>zh", "homophone:zh", "keystroke:zh_daqian"]
    validate_key(key)  # hops themselves are decode's business
    key["segments"][0]["route"] = ["translate:en>zh", "keystroke:zh_daqian"]
    with pytest.raises(KeyValidationError, match="route tail"):
        validate_key(key)


@pytest.mark.parametrize("version", ["1.0", "1.1"])
def test_identity_surface_units_carry_no_homophone_index(version: str) -> None:
    """docs/07 §2: units on a surface with no homophone layer (en, es) must
    not carry homophone_index — in either version (no shipped key does)."""
    key = _en_key(version)
    key["segments"][0]["words"][0]["units"][0]["homophone_index"] = 0
    with pytest.raises(KeyValidationError, match="no homophone layer"):
        validate_key(key)
    es = _en_key(version)
    es["source_language"] = "es"
    es["segments"][0].update(language="es", layout="es_accent", route=["keystroke:es_accent"])
    validate_key(es)
    es["segments"][0]["words"][0]["units"][0]["homophone_index"] = 1
    with pytest.raises(KeyValidationError, match="no homophone layer"):
        validate_key(es)


def test_no_shipped_or_frozen_key_carries_an_identity_homophone_index() -> None:
    """The rule above is safe for the past: every shipped key validates."""
    root = Path(__file__).resolve().parent.parent
    keys = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(root.glob("puzzles/*/key.json"))]
    corpus = json.loads((root / "tests/golden/keys-v1.0/corpus.json").read_text(encoding="utf-8"))
    keys += [case["key"] for case in corpus["cases"]]
    assert len(keys) >= 100
    for key in keys:
        validate_key(key)


# M12 final review: JSON that json.loads rejects with something other than
# JSONDecodeError is still "not valid JSON", never a RecursionError/ValueError.
@pytest.mark.parametrize("text", [
    "[" * 100000,
    "[" * 100000 + "]" * 100000,
    '{"a":' + "1" * 5000 + "}",  # past the int digit limit
], ids=["deep-open", "deep-closed", "long-int"])
def test_loads_key_rejects_pathological_json_as_key_validation_error(text: str) -> None:
    from keypath.keyspec import loads_key

    with pytest.raises(KeyValidationError, match="key is not valid JSON"):
        loads_key(text)
