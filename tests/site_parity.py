"""The public site's view of trace/1 (docs/10 §8.6, test-side only).

The site (repo Tz-Ray/keypath, local clone next to this repository) keeps
its own JavaScript and derived data; parity is proven by fixtures, never
by sharing code (docs/10 §1.8).  Its Trace (site SPEC §7.4) is trace/1
minus `format`, `residualBytes`, `span`, `hint`, `tier2` and every unit's
`choice`, plus `surface` (the site id) as each segment's first field.
This module maps one to the other and reads the site's fixtures, read-only.
"""
from __future__ import annotations

import gzip
import json
import os
import unicodedata
from functools import cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
# The site clone; KEYPATH_SITE overrides it.  Tests that need it skip when
# it is absent, except under CI, which checks it out next to this
# repository (tests/test_trace.py fails there without it).
SITE = Path(os.environ.get("KEYPATH_SITE", ROOT.parent / "keypath-site"))
TRACE_FIXTURES = SITE / "tests" / "fixtures" / "traces.jsonl.gz"

# The site's surface ids (its tools/build_data.py SURFACES, site SPEC §7.4):
# the layout name, except hanja conversion on Dubeolsik.
SITE_IDS: dict[tuple[str, str], str] = {
    ("zh", "zh_daqian"): "zh_daqian",
    ("zh", "zh_pinyin"): "zh_pinyin",
    ("zh", "ko_dubeolsik"): "zh_hanja",
    ("ja", "ja_romaji"): "ja_romaji",
    ("ko", "ko_dubeolsik"): "ko_dubeolsik",
    ("ru", "ru_jcuken"): "ru_jcuken",
    ("es", "es_accent"): "es_accent",
    ("en", "en_identity"): "en_identity",
    ("zh", "zh_cangjie"): "zh_cangjie",
    ("zh", "zh_quick"): "zh_quick",
    ("vi", "vi_telex"): "vi_telex",
    ("vi", "vi_vni"): "vi_vni",
    ("zh", "zh_eten"): "zh_eten",
    ("zh", "zh_jyutping"): "zh_jyutping",
    ("ja", "ja_kana"): "ja_kana",
    ("el", "el_greek"): "el_greek",
}

_TOP_DROPPED = ("format", "residualBytes")
_SEGMENT_DROPPED = ("span", "hint")


def site_trace(obj: dict[str, Any]) -> dict[str, Any]:
    """The site's Trace of a trace/1 object, fields in the site's order."""
    out = {k: v for k, v in obj.items() if k not in _TOP_DROPPED and k != "segments"}
    segments = []
    for segment in obj["segments"]:
        mapped: dict[str, Any] = {"surface": site_id(segment["language"], segment["layout"])}
        for field, value in segment.items():
            if field in _SEGMENT_DROPPED:
                continue
            mapped[field] = [_site_word(w) for w in value] if field == "words" else value
        segments.append(mapped)
    out["segments"] = segments
    return out


def site_id(language: str, layout: str) -> str:
    """The site's id of one surface; a surface this table lacks fails with
    what to add, not a bare KeyError."""
    sid = SITE_IDS.get((language, layout))
    if sid is None:
        raise AssertionError(
            f"tests/site_parity.py SITE_IDS has no site id for ({language!r}, {layout!r}); "
            f"append the site's id (its tools/build_data.py SURFACES)")
    return sid


def _site_word(word: dict[str, Any]) -> dict[str, Any]:
    if "literal" in word:
        return dict(word)
    out: dict[str, Any] = {}
    for field, value in word.items():
        if field == "tier2":
            continue
        if field == "units":
            value = [{k: v for k, v in unit.items() if k != "choice"} for unit in value]
        out[field] = value
    return out


def trace_fixtures() -> list[dict[str, Any]]:
    """The site's trace fixtures: {id, ciphertext, keyText, trace} each."""
    with gzip.open(TRACE_FIXTURES, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


# ============================================ the rows the site ships (M18)
#
# docs/10 §10 M18: a pack II solve path may cite only what the public site
# can show, so each challenge's test asserts that every candidate list its
# solve path quotes comes from rows the site ships.  These functions read
# the site clone's data files (read-only) and answer a workbench lookup the
# way the site's own engine does (assets/js/engine/workbench.js and
# layouts.js, docs/10 §9.7), re-derived here from those files only: never
# from this repository's tables or code.

SITE_DATA = SITE / "data"


def site_present() -> bool:
    """Whether the site clone (with its data) is next to this repository."""
    return (SITE_DATA / "registry.json").is_file()


@cache
def _site_json(rel: str) -> Any:
    """A data file of the site clone (cached: callers never modify it)."""
    return json.loads((SITE_DATA / rel).read_text(encoding="utf-8"))


def site_registry() -> dict[str, Any]:
    """The site's data/registry.json."""
    registry: dict[str, Any] = _site_json("registry.json")
    return registry


def site_workbench_layouts() -> list[str]:
    """The layouts the site's workbench offers, in its order."""
    return [entry["layout"] for entry in site_registry()["workbench"]]


def site_playground_chips(language: str) -> list[str]:
    """The site surface ids the playground offers for a source language."""
    chips: list[str] = site_registry()["allowed"].get(language, [])
    return chips


def _bopomofo_reading(layout: str, chunk: str) -> str | None:
    """layouts.js `bopomofo(...).reading`: symbols, then at most one final
    tone key, never a bare tone key; None where it fails."""
    table = _site_json("layouts.json")[layout]
    symbol = {key: s for s, key in table["symbolToKey"].items()}
    tone = {key: t for t, key in table["toneToKey"].items()}
    out = ""
    for i, key in enumerate(chunk):
        if key in symbol:
            if i > 0 and chunk[i - 1] in tone:
                return None
            out += symbol[key]
        elif key in tone:
            if i != len(chunk) - 1 or i == 0:
                return None
            out += tone[key]
        else:
            return None
    return out or None


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


@cache
def site_vi_grammar() -> frozenset[str]:
    """layouts.js `viGrammar`: G from the inventories the site ships
    (data/layouts.json `vi_syllables`), every NFC(onset + nucleus' + coda)
    where nucleus' carries at most one tone and a stop coda takes only the
    checked tones."""
    vi = _site_json("layouts.json")["vi_syllables"]
    marks = dict(vi["tones"])  # tone name -> combining mark
    checked = {marks[name] for name in vi["checkedTones"]}
    grammar: set[str] = set()
    for nucleus in vi["nuclei"]:
        with_checked: list[str] = []
        with_other = [nucleus]
        for i, letter in enumerate(nucleus):
            for mark in marks.values():
                toned = _nfc(nucleus[:i] + letter + mark + nucleus[i + 1:])
                (with_checked if mark in checked else with_other).append(toned)
        for coda in vi["codas"]:
            variants = with_checked if coda in vi["stopCodas"] else with_checked + with_other
            grammar.update(_nfc(onset + v + coda) for onset in vi["onsets"] for v in variants)
    return frozenset(grammar)


def _vi_syllable(layout: str, chunk: str) -> str | None:
    """layouts.js `viSyllable`: D(chunk) over the site's key table, in the
    site's grammar G, whose canonical keys E are the chunk; else None."""
    tables = _site_json("layouts.json")
    vi, scheme = tables["vi_syllables"], tables[layout]
    marks = dict(vi["tones"])  # tone name -> combining mark
    pairs = {keys: letter for letter, keys in scheme["letters"]}
    tones = {key: marks[name] for name, key in scheme["tones"]}
    letter_keys = {ch: ch for ch in "abcdefghijklmnopqrstuvwxyz"}
    letter_keys.update({letter: keys for letter, keys in scheme["letters"]})
    for letter, keys in list(letter_keys.items()):
        if keys[0] in "aeiouy":
            for key, mark in tones.items():
                letter_keys[_nfc(letter + mark)] = keys + key
    cells: list[list[str]] = []  # [base, modified letter, tone mark]
    for key in chunk:
        last = cells[-1] if cells else None
        if last and not last[1] and not last[2] and last[0] + key in pairs:
            last[1] = pairs[last[0] + key]
        elif (last and last[0] in "aeiouy" and key in tones
              and not any(cell[2] for cell in cells)):
            last[2] = tones[key]
        elif "a" <= key <= "z":
            cells.append([key, "", ""])
        else:
            return None
    text = _nfc("".join(_nfc((cell[1] or cell[0]) + cell[2]) for cell in cells))
    if text not in site_vi_grammar() or "".join(letter_keys.get(ch, "\0") for ch in text) != chunk:
        return None
    return text


def _pinyin_reading(chunk: str) -> str | None:
    """layouts.js `pinyinReading`: an a-z spelling data/layouts.json knows,
    then one tone digit 1-5, as the Bopomofo reading; None where it fails."""
    table = _site_json("layouts.json")["zh_pinyin"]
    mark_by_digit = {digit: mark for mark, digit in table["toneDigits"]}
    base_by_spelling = {spelling: base for base, spelling in table["spellingByBase"].items()}
    spelling, digit = chunk[:-1], chunk[-1:]
    if digit not in mark_by_digit or not spelling or not all("a" <= ch <= "z" for ch in spelling):
        return None
    base = base_by_spelling.get(spelling)
    return None if base is None else base + mark_by_digit[digit]


def _jyutping_reading(chunk: str) -> str | None:
    """layouts.js `jyutpingReading`: 1-maxLetters letters a-z, then one tone
    digit, is the reading as written; None where it fails."""
    table = _site_json("layouts.json")["zh_jyutping"]
    letters, digit = chunk[:-1], chunk[-1:]
    if (not digit or digit not in table["toneDigits"] or not letters
            or not all("a" <= ch <= "z" for ch in letters) or len(letters) > table["maxLetters"]):
        return None
    return chunk


def _greek_word(chunk: str) -> str | None:
    """layouts.js `elWord`: the keys read left to right over data/layouts.json's
    36 letters, a dead key taking the vowel after it; None where it fails."""
    letters: list[list[str]] = _site_json("layouts.json")["el_greek"]["letters"]
    by_keys = {keys: letter for letter, keys in letters}
    dead = {keys[0] for _letter, keys in letters if len(keys) == 2}
    out, i = "", 0
    while i < len(chunk):
        if chunk[i] in dead:
            pair = by_keys.get(chunk[i:i + 2]) if i + 1 < len(chunk) else None
            if pair is None:
                return None
            out, i = out + pair, i + 2
        elif chunk[i] in by_keys:
            out, i = out + by_keys[chunk[i]], i + 1
        else:
            return None
    return out or None


def site_candidates(language: str, layout: str, chunk: str) -> tuple[str, ...] | None:
    """The candidate list the site's workbench shows for `chunk` on the
    surface (language, layout), read from the data files the site ships, or
    None where the workbench rejects the chunk.  Surfaces a pack II solve
    path reads: Dàqiān, ETen and Pinyin (data/zh/core.json lists, keyed by
    the reading data/layouts.json spells), Jyutping (data/jyutping.json),
    Cangjie and Quick (data/cangjie/, data/quick.json), Telex and VNI
    (data/layouts.json's grammar and key tables), Greek (data/layouts.json's
    36 letters) and Plain English.  Japanese is not on the workbench."""
    surface = site_registry()["surfaces"][language][layout]
    if not chunk or any(ch not in surface["alphabet"] for ch in chunk):
        return None
    sid = site_id(language, layout)
    if sid in ("zh_daqian", "zh_eten", "zh_pinyin"):
        reading = _pinyin_reading(chunk) if sid == "zh_pinyin" else _bopomofo_reading(layout, chunk)
        lists: dict[str, str] = _site_json("zh/core.json")["lists"]
        return tuple(lists[reading]) if reading in lists else None
    if sid == "zh_jyutping":
        reading = _jyutping_reading(chunk)
        readings: dict[str, str] = _site_json("jyutping.json")
        return tuple(readings[reading]) if reading in readings else None
    if sid == "el_greek":
        word = _greek_word(chunk)
        return None if word is None else (word,)
    if sid in ("zh_cangjie", "zh_quick"):
        if len(chunk) > _site_json("layouts.json")[layout]["maxLetters"]:
            return None
        codes: dict[str, str] = (_site_json("quick.json") if sid == "zh_quick"
                                 else _site_json(f"cangjie/{chunk[0]}.json"))
        return tuple(codes[chunk]) if chunk in codes else None
    if sid in ("vi_telex", "vi_vni"):
        syllable = _vi_syllable(layout, chunk)
        return None if syllable is None else (syllable,)
    if sid == "en_identity":
        return (chunk,)
    raise NotImplementedError(f"site_candidates: no reader for the site surface {sid!r} yet")


# ================================ English words on the playground (M18)
#
# docs/10 §10 M18: every hop candidate list and rank a pack II solve path
# needs is confirmed by encoding the recovered English word on the
# playground, which reads the shipped data/en/<surface>/ rows (the site's
# assets/js/engine/rows.js): [target, hopIndex, hopCount, keys, lens] on a
# bijective surface, then [idx] on a homophone surface, then [count, head]
# on a Japanese one.  A derived surface (data/registry.json derivedRows)
# ships no rows: the page derives them from its base surface's.


@cache
def site_vocabulary() -> frozenset[str]:
    """The 10,000 English words the playground accepts (data/en/vocab/)."""
    words: set[str] = set()
    for path in sorted((SITE_DATA / "en" / "vocab").glob("*.json")):
        words.update(_site_json(f"en/vocab/{path.name}"))
    return frozenset(words)


def _eten_from_daqian(keys: str) -> str:
    """layouts.js `etenFromDaqian`: each Dàqiān key remapped to the ETen key
    of the same Bopomofo symbol or tone mark."""
    tables = _site_json("layouts.json")
    daqian, eten = tables["zh_daqian"], tables["zh_eten"]
    remap = {key: eten["symbolToKey"][symbol] for symbol, key in daqian["symbolToKey"].items()}
    remap.update({key: eten["toneToKey"][mark] for mark, key in daqian["toneToKey"].items()})
    return "".join(remap[key] for key in keys)


def _romaji_to_kana(keys: str) -> str:
    """layouts.js `romajiToKana`: a doubled consonant (not nn) is っ, then the
    longest romaji of data/layouts.json's pairs (the last pair wins)."""
    pairs: list[list[str]] = _site_json("layouts.json")["ja_romaji"]["pairs"]
    kana_by_romaji = {romaji: kana for kana, romaji in pairs}
    longest = max(map(len, kana_by_romaji))
    out, i = "", 0
    while i < len(keys):
        c = keys[i]
        if c not in "aiueo" and keys[i + 1:i + 2] == c and keys[i:i + 2] != "nn":
            out, i = out + "っ", i + 1
            continue
        n = next(n for n in range(min(longest, len(keys) - i), 0, -1) if keys[i:i + n] in kana_by_romaji)
        out, i = out + kana_by_romaji[keys[i:i + n]], i + n
    return out


def site_kana_keys(reading: str) -> str:
    """layouts.js `kanaToKeys`: each kana on its key of the site's JIS kana
    keyboard (data/layouts.json ja_kana)."""
    keys_by_kana = dict(_site_json("layouts.json")["ja_kana"]["keysByKana"])
    return "".join(keys_by_kana[kana] for kana in reading)


def _derived_row(sid: str, row: list[Any]) -> list[Any]:
    """rows.js `etenRow` and `kanaRow` (Quick rows are not needed yet)."""
    if sid == "zh_eten":
        return [*row[:3], _eten_from_daqian(row[3]), *row[4:]]
    if sid == "ja_kana":
        target, hop_index, hop_count, keys, lens, *rest = row
        units, pos = [], 0
        for n in lens:
            units.append(site_kana_keys(_romaji_to_kana(keys[pos:pos + n])))
            pos += n
        return [target, hop_index, hop_count, "".join(units), [len(u) for u in units], *rest]
    raise NotImplementedError(f"site_en_row: no derivation for the site surface {sid!r} yet")


def site_en_row(sid: str, word: str) -> list[Any] | None:
    """The playground's row for the English `word` on the site surface `sid`
    (derived from the base surface's rows where the site derives it), or
    None where the word has no row (it would stay a literal)."""
    derived: dict[str, str] = site_registry()["derivedRows"]
    if sid in derived:
        base = site_en_row(derived[sid], word)
        return None if base is None else _derived_row(sid, base)
    table: dict[str, list[Any]] = _site_json(f"en/{sid}/{word[0]}.json")
    return table.get(word)
