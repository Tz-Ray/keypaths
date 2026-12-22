"""Derived-order fingerprints for the frozen v1.0 tables (docs/07 §1.2).

"A table's frozen meaning is its bytes plus the derivation from bytes to
ordered candidates."  Table bytes are pinned by sha256 in the edition
manifest; this module pins the *derivation*: every candidate map the v1.0
loaders build from the v1.0 tables, the keystroke layouts' public
conversions over their full domains, and mockmt-1's output on a fixed
sample.  `tests/golden/keys-v1.0/derived-order.json` stores the digests
minted from the untouched v1.0 code; `tests/test_frozen_v1.py` recomputes
them from the current code, forever.

Canonical serialization (the thing that is hashed):

* a mapping becomes the list of ``[key, value]`` pairs sorted by key
  (Python ``str`` order = Unicode code point order); tuple/list values
  become lists in their stored order (ORDER IS THE POINT); a frozenset
  becomes a sorted list; scalars stay scalars;
* ``json.dumps(..., ensure_ascii=False, separators=(",", ":"))``,
  encoded as UTF-8; the fingerprint is the sha256 hex digest of that.

This module lives under tests/ (not keypath/) so runtime code stays
untouched.  If a later milestone moves one of the accessors used below,
repoint the extractor — never the stored digest.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from keypath import mockmt, tables
from keypath.layouts import es_accent, ja_romaji, zh_daqian


def _plain(value: Any) -> Any:
    """Convert a derived structure to plain JSON values, preserving order."""
    if isinstance(value, Mapping):
        return canonical_pairs(value)
    if isinstance(value, (frozenset, set)):
        return sorted(_plain(v) for v in value)
    if isinstance(value, (tuple, list)):
        return [_plain(v) for v in value]
    return value


def canonical_pairs(mapping: Mapping[str, Any]) -> list[list[Any]]:
    """Sorted (key, ordered value) pairs — the canonical form of a map."""
    return [[key, _plain(mapping[key])] for key in sorted(mapping)]


def canonical_bytes(obj: Any) -> bytes:
    return json.dumps(
        _plain(obj), ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def sha256_hex(obj: Any) -> str:
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def size_of(obj: Any) -> int | None:
    if isinstance(obj, (Mapping, tuple, list, frozenset, set)):
        return len(obj)
    return None


# ------------------------------------------------ layout-level derivations
# The keystroke layers are bijections derived from pinned tables; their
# inverse maps are what decode walks, so they are fingerprinted over their
# whole practical domain through the public layout functions.

def _zh_daqian_keys_for_reading() -> dict[str, str]:
    return {
        r: zh_daqian.keys_for_reading(r)
        for r in sorted(tables.zh_chars().valid_readings)
    }


def _zh_daqian_reading_for_keys() -> dict[str, str]:
    return {
        k: zh_daqian.reading_for_keys(k)
        for k in sorted(_zh_daqian_keys_for_reading().values())
    }


def _ja_romaji_domain() -> list[str]:
    kana = set(tables.skk().valid_readings)
    kana.update(tables.ja_romaji().kana_to_romaji)
    return sorted(kana)


def _ja_romaji_kana_to_romaji() -> dict[str, str]:
    return {k: ja_romaji.kana_to_romaji(k) for k in _ja_romaji_domain()}


def _ja_romaji_romaji_to_kana() -> dict[str, str]:
    return {
        r: ja_romaji.romaji_to_kana(r)
        for r in sorted(_ja_romaji_kana_to_romaji().values())
    }


_ES_PLAIN = "abcdefghijklmnopqrstuvwxyz"


def _es_accent_keys_for_word() -> dict[str, str]:
    variants = [v for _b, _d, v in tables.es_accent().rows]
    return {w: es_accent.keys_for_word(w) for w in sorted(set(_ES_PLAIN) | set(variants))}


def _es_accent_word_for_keys() -> dict[str, str]:
    return {
        k: es_accent.word_for_keys(k)
        for k in sorted(_es_accent_keys_for_word().values())
    }


# Name -> zero-argument extractor returning the derived structure.  The
# names are the keys of derived-order.json's "fingerprints" object.
EXTRACTORS: dict[str, Callable[[], Any]] = {
    "zh_chars.candidates_by_reading": lambda: tables.zh_chars().candidates_by_reading,
    "zh_chars.readings_by_char": lambda: tables.zh_chars().readings_by_char,
    "zh_chars.valid_readings": lambda: tables.zh_chars().valid_readings,
    "zh_phrases.readings_by_word": lambda: tables.zh_phrases().readings_by_word,
    "zh_phrases.freq_by_word": lambda: tables.zh_phrases().freq_by_word,
    "zh_phrases.max_word_len": lambda: tables.zh_phrases().max_word_len,
    "zh_daqian.symbol_to_key": lambda: tables.zh_daqian().symbol_to_key,
    "zh_daqian.tone_to_key": lambda: tables.zh_daqian().tone_to_key,
    "cedict.glosses_by_trad": lambda: tables.cedict().glosses_by_trad,
    "cedict.candidates_by_en": lambda: tables.cedict().candidates_by_en,
    "cedict.max_trad_len": lambda: tables.cedict().max_trad_len,
    "skk.candidates_by_reading": lambda: tables.skk().candidates_by_reading,
    "skk.readings_by_word": lambda: tables.skk().readings_by_word,
    "skk.valid_readings": lambda: tables.skk().valid_readings,
    "skk.max_word_len": lambda: tables.skk().max_word_len,
    "jmdict.glosses_by_word": lambda: tables.jmdict().glosses_by_word,
    "jmdict.candidates_by_en": lambda: tables.jmdict().candidates_by_en,
    "es_en.translations_by_es": lambda: tables.es_en().translations_by_es,
    "es_en.candidates_by_en": lambda: tables.es_en().candidates_by_en,
    "ja_romaji.kana_to_romaji": lambda: tables.ja_romaji().kana_to_romaji,
    "es_accent.rows": lambda: tables.es_accent().rows,
    "layout.zh_daqian.keys_for_reading": _zh_daqian_keys_for_reading,
    "layout.zh_daqian.reading_for_keys": _zh_daqian_reading_for_keys,
    "layout.ja_romaji.kana_to_romaji": _ja_romaji_kana_to_romaji,
    "layout.ja_romaji.romaji_to_kana": _ja_romaji_romaji_to_kana,
    "layout.es_accent.keys_for_word": _es_accent_keys_for_word,
    "layout.es_accent.word_for_keys": _es_accent_word_for_keys,
    "layout.es_accent.word_chars": es_accent.word_chars,
}


def fingerprint(name: str) -> dict[str, Any]:
    """{"sha256": digest, "size": len or None} for one extractor."""
    obj = EXTRACTORS[name]()
    return {"sha256": sha256_hex(obj), "size": size_of(obj)}


def mockmt_pairs(sample: Sequence[str]) -> list[list[str]]:
    """[[zh, mockmt-1(zh)], ...] in sample order."""
    return [[zh, mockmt.translate_zh_to_en(zh)] for zh in sample]


def mockmt_digest(pairs: Sequence[Sequence[str]]) -> str:
    """sha256 of the canonical serialization of the ordered pair list."""
    return sha256_hex([list(p) for p in pairs])
