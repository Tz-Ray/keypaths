"""Derived-order fingerprints of every table added after v1.0 (docs/10 §1.7).

docs/07 §1.2 froze the derivation of the v1.0 tables
(`tests/golden/keys-v1.0/derived-order.json`, `tests/test_frozen_v1.py`).
docs/10 §1.7 extends the rule to every table added after v1.0: each
candidate, key or layout map the loaders and layout modules derive from
such a table is fingerprinted before any later code change can alter its
derivation, and this file recomputes each one from the current code,
forever.  A mismatch is a bug in the builder or a loader, never a reason
to edit the golden.

`tests/golden/derived-order-v3.jsonl` holds one JSON line per map,
`{"map", "sha256", "size"}` in that field order, each line exactly
`json.dumps(obj, ensure_ascii=False) + "\\n"` (UTF-8, LF; docs/10 §1.2).
It is append-only:

- its first lines are the twenty v1.1–v2.0 maps of docs/10 §1.7, in the
  spec's order, written at M13 from the untouched v2.0 code (`git diff
  v2.0 -- keypath tables` empty);
- a later milestone appends the line of each new map (§1.7 "New maps")
  in the commit that first lists its table, and adds its extractor to
  `EXTRACTORS` below in the same commit (a map without a line, or a line
  without an extractor, fails here).

The serialization is `tests/golden_fingerprint.py`'s: sorted `[key, value]`
pairs, ordered values, compact UTF-8 JSON, sha256.  A layout map is the
public conversion over its full domain, as the v1.0 file's `layout.*`
entries are.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import golden_fingerprint as gf
from keypath import tables
from keypath.layouts import ko_dubeolsik, ru_jcuken, zh_pinyin

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden" / "derived-order-v3.jsonl"
SPEC = ROOT / "docs" / "10-v3-spec.md"
FIELDS = ["map", "sha256", "size"]

# The v1.1-v2.0 maps (docs/10 §1.7, first table), in the order they open
# the golden.  Pinned with the sha256 of exactly those twenty lines, so the
# prefix can never be rewritten, even before a release tag carries it.
V2_MAPS: tuple[str, ...] = (
    "zh_pinyin.spelling_by_base",
    "ko_dubeolsik.keys_by_jamo",
    "ko_hanja.candidates_by_syllable",
    "ko_hanja.syllables_by_char",
    "ko_hanja.gloss_by_pair",
    "ko_hanja_readings.primary_by_char",
    "ko_hanja_readings.reading_by_word",
    "kengdic.glosses_by_surface",
    "kengdic.zipf_by_surface",
    "kengdic.candidates_by_en",
    "ru_jcuken.keys_by_letter",
    "ru_en.translations_by_ru",
    "ru_en.zipf_by_ru",
    "ru_en.candidates_by_en",
    "layout.zh_pinyin.keys_for_reading",
    "layout.zh_pinyin.reading_for_keys",
    "layout.ko_dubeolsik.keys_for_unit",
    "layout.ko_dubeolsik.unit_for_keys",
    "layout.ru_jcuken.keys_for_word",
    "layout.ru_jcuken.word_for_keys",
)
V2_PREFIX_SHA256 = "dc42ca7ce45c44c31e6070d5bc17789bdc7e20b437448f293a61fc04dba05341"


# ------------------------------------------------ layout-level derivations
# Each layout map is the layout module's public conversion over its whole
# domain (docs/10 §1.7), then the inverse over the keys that produced.

def _zh_pinyin_keys_for_reading() -> dict[str, str]:
    """Every zh_chars.tsv reading (1,412) -> its Hanyu Pinyin keys."""
    return {
        reading: zh_pinyin.keys_for_reading(reading)
        for reading in sorted(tables.zh_chars().valid_readings)
    }


def _zh_pinyin_reading_for_keys() -> dict[str, str]:
    return {
        keys: zh_pinyin.reading_for_keys(keys)
        for keys in sorted(_zh_pinyin_keys_for_reading().values())
    }


def _ko_dubeolsik_keys_for_unit() -> dict[str, str]:
    """Every ko unit (51 jamo + 11,172 syllables) -> its Dubeolsik keys."""
    return {unit: ko_dubeolsik.keys_for_unit(unit) for unit in ko_dubeolsik.units()}


def _ko_dubeolsik_unit_for_keys() -> dict[str, str]:
    return {
        keys: ko_dubeolsik.unit_for_keys(keys)
        for keys in sorted(_ko_dubeolsik_keys_for_unit().values())
    }


def _ru_jcuken_keys_for_word() -> dict[str, str]:
    """The 33 letters of ru_jcuken.tsv -> their ЙЦУКЕН keys."""
    return {
        letter: ru_jcuken.keys_for_word(letter)
        for letter in sorted(tables.ru_jcuken().keys_by_letter)
    }


def _ru_jcuken_word_for_keys() -> dict[str, str]:
    return {
        keys: ru_jcuken.word_for_keys(keys)
        for keys in sorted(_ru_jcuken_keys_for_word().values())
    }


# Map name (the golden's "map", the loader attribute or `layout.<id>.<fn>`)
# -> zero-argument extractor returning the derived structure.
EXTRACTORS: dict[str, Callable[[], Any]] = {
    "zh_pinyin.spelling_by_base": lambda: tables.zh_pinyin().spelling_by_base,
    "ko_dubeolsik.keys_by_jamo": lambda: tables.ko_dubeolsik().keys_by_jamo,
    "ko_hanja.candidates_by_syllable": lambda: tables.ko_hanja().candidates_by_syllable,
    "ko_hanja.syllables_by_char": lambda: tables.ko_hanja().syllables_by_char,
    "ko_hanja.gloss_by_pair": lambda: tables.ko_hanja().gloss_by_pair,
    "ko_hanja_readings.primary_by_char": lambda: tables.ko_hanja_readings().primary_by_char,
    "ko_hanja_readings.reading_by_word": lambda: tables.ko_hanja_readings().reading_by_word,
    "kengdic.glosses_by_surface": lambda: tables.kengdic().glosses_by_surface,
    "kengdic.zipf_by_surface": lambda: tables.kengdic().zipf_by_surface,
    "kengdic.candidates_by_en": lambda: tables.kengdic().candidates_by_en,
    "ru_jcuken.keys_by_letter": lambda: tables.ru_jcuken().keys_by_letter,
    "ru_en.translations_by_ru": lambda: tables.ru_en().translations_by_ru,
    "ru_en.zipf_by_ru": lambda: tables.ru_en().zipf_by_ru,
    "ru_en.candidates_by_en": lambda: tables.ru_en().candidates_by_en,
    "layout.zh_pinyin.keys_for_reading": _zh_pinyin_keys_for_reading,
    "layout.zh_pinyin.reading_for_keys": _zh_pinyin_reading_for_keys,
    "layout.ko_dubeolsik.keys_for_unit": _ko_dubeolsik_keys_for_unit,
    "layout.ko_dubeolsik.unit_for_keys": _ko_dubeolsik_unit_for_keys,
    "layout.ru_jcuken.keys_for_word": _ru_jcuken_keys_for_word,
    "layout.ru_jcuken.word_for_keys": _ru_jcuken_word_for_keys,
    # M13: both derive from zh_cangjie.tsv (Quick has no table, docs/10 §4.2),
    # appended in the commit that first lists it.
    "zh_cangjie.candidates_by_code": lambda: tables.zh_cangjie().candidates_by_code,
    "zh_quick.candidates_by_code": lambda: tables.zh_quick().candidates_by_code,
    # M15: G (a frozenset: sorted strings) from vi_syllables.tsv, and Telex's
    # canonical keystrokes E over G from vi_telex.tsv, appended in the commit
    # that first lists both tables (docs/10 §1.7, §6.2-§6.3).
    "vi_syllables.grammar": lambda: tables.vi_syllables().grammar,
    "vi_telex.keys_by_syllable": lambda: tables.vi_telex().keys_by_syllable,
    # M15 stretch: VNI's canonical keystrokes E over the same G, from
    # vi_vni.tsv, appended in the commit that first lists it (docs/10 §1.7,
    # §9.3).
    "vi_vni.keys_by_syllable": lambda: tables.vi_vni().keys_by_syllable,
    # M16: the ETen symbol and tone key maps the loader reads from
    # zh_eten.tsv, appended in the commit that first lists it (docs/10 §1.7,
    # §4.3).
    "zh_eten.symbol_to_key": lambda: tables.zh_eten().symbol_to_key,
    "zh_eten.tone_to_key": lambda: tables.zh_eten().tone_to_key,
    # M16: the Jyutping candidate lists the loader derives from
    # zh_jyutping.tsv (the stable group-by of its rows by reading), appended
    # in the commit that first lists it (docs/10 §1.7, §4.4).
    "zh_jyutping.candidates_by_reading": lambda: tables.zh_jyutping().candidates_by_reading,
    # M16: the JIS kana key map the loader reads from ja_kana.tsv, appended
    # in the commit that first lists it (docs/10 §1.7, §5).
    "ja_kana.keys_by_kana": lambda: tables.ja_kana().keys_by_kana,
    # M17: the Greek key map the loader reads from el_greek.tsv, and the
    # three el_en maps the el_en loader derives from el_en_freedict.tsv (the
    # baked el→en lists and Zipf(el), and the en→el reverse index), appended
    # in the commit that first lists both tables (docs/10 §1.7, §7.1, §7.3).
    "el_greek.keys_by_letter": lambda: tables.el_greek().keys_by_letter,
    "el_en.translations_by_el": lambda: tables.el_en().translations_by_el,
    "el_en.zipf_by_el": lambda: tables.el_en().zipf_by_el,
    "el_en.candidates_by_en": lambda: tables.el_en().candidates_by_en,
}


def fingerprint(name: str) -> dict[str, Any]:
    """{"sha256", "size"} of one map, serialized as golden_fingerprint does."""
    obj = EXTRACTORS[name]()
    return {"sha256": gf.sha256_hex(obj), "size": gf.size_of(obj)}


# ---------------------------------------------------------------- the golden

def golden_lines() -> list[bytes]:
    data = GOLDEN.read_bytes()
    assert data.endswith(b"\n"), "derived-order-v3.jsonl must end in a newline"
    return data.splitlines(keepends=True)


def golden_entries() -> list[dict[str, Any]]:
    return [json.loads(line) for line in golden_lines()]


ENTRIES = golden_entries()


def test_the_golden_is_canonical_jsonl() -> None:
    """docs/10 §1.2: each line is json.dumps(obj, ensure_ascii=False) + LF,
    fields in the order map, sha256, size; UTF-8; one line per map."""
    raw = GOLDEN.read_bytes()
    raw.decode("utf-8")  # strict
    assert b"\r" not in raw
    names = []
    for line in golden_lines():
        entry = json.loads(line)
        assert list(entry) == FIELDS, line
        assert (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8") == line, line
        assert isinstance(entry["map"], str) and entry["map"], line
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), line
        assert entry["size"] is None or (isinstance(entry["size"], int) and entry["size"] >= 0)
        names.append(entry["map"])
    assert len(names) == len(set(names)), "a map is fingerprinted twice"


def test_the_v2_maps_open_the_golden() -> None:
    """The twenty v1.1-v2.0 maps come first, in docs/10 §1.7's order, and
    those lines are the bytes written at M13 from the v2.0 code."""
    lines = golden_lines()
    assert len(lines) >= len(V2_MAPS)
    assert [json.loads(line)["map"] for line in lines[: len(V2_MAPS)]] == list(V2_MAPS)
    prefix = b"".join(lines[: len(V2_MAPS)])
    assert hashlib.sha256(prefix).hexdigest() == V2_PREFIX_SHA256


def _spec_table(after: str) -> list[tuple[str, int, str]]:
    """(map, size, sha256) rows of the first docs/10 §1.7 table after the
    paragraph starting with `after`."""
    text = SPEC.read_text(encoding="utf-8")
    start = text.index(after)
    rows = []
    for line in text[start:].splitlines():
        match = re.match(r"\s*\| `([^`]+)`[^|]*\| ([\d,]+) \| `([0-9a-f]{64})` \|$", line)
        if match:
            rows.append((match.group(1), int(match.group(2).replace(",", "")), match.group(3)))
        elif rows:
            break
    return rows


def test_the_v2_lines_are_the_values_docs_10_prints() -> None:
    """docs/10 §1.7 printed the v2.0 values, measured when the spec was
    written; the golden written from the v2.0 code equals them."""
    spec = _spec_table("**The v1.1–v2.0 tables.**")
    assert [name for name, _size, _sha in spec] == list(V2_MAPS)
    assert [(e["map"], e["size"], e["sha256"]) for e in ENTRIES[: len(V2_MAPS)]] == spec


# el_en's values assume the 2025.11.23 release; on the §9.1 fallback they
# are builder-measured and recorded in DECISIONS (docs/10 §1.7).
_BUILDER_MEASURED_ON_FALLBACK = ("el_en.",)


def test_new_map_lines_are_the_values_docs_10_prints() -> None:
    """Each appended new-map line equals docs/10 §1.7's value ("the builder
    must reproduce them"), except el_en's on the pinned-release fallback."""
    spec = {name: (size, sha) for name, size, sha in _spec_table("**New maps.**")}
    assert len(spec) == 13
    for entry in ENTRIES[len(V2_MAPS):]:
        name = entry["map"]
        assert name in spec, f"{name} is not a docs/10 §1.7 map"
        if name.startswith(_BUILDER_MEASURED_ON_FALLBACK):
            continue
        assert (entry["size"], entry["sha256"]) == spec[name], name


def test_every_extractor_has_a_line_and_every_line_an_extractor() -> None:
    assert sorted(EXTRACTORS) == sorted(e["map"] for e in ENTRIES)


@pytest.mark.parametrize("entry", ENTRIES, ids=[e["map"] for e in ENTRIES])
def test_derived_order_fingerprint_reproduces(entry: dict[str, Any]) -> None:
    """MANDATORY FOREVER: the current code derives each map exactly as the
    code that wrote its line did."""
    name = entry["map"]
    assert name in EXTRACTORS, f"no extractor for frozen fingerprint {name!r}"
    assert fingerprint(name) == {"sha256": entry["sha256"], "size": entry["size"]}

