"""Loaders for the committed tables (all offline, cached), read from the
single root `tables_dir()`: KEYPATH_TABLES, else a wheel's packaged
keypath/_tables/, else the repo's tables/ (docs/07 §1.6, §9).

`tables_sha256()` hashes tables/VERSIONS.md — the current edition, the
value encode embeds in every key.  Decode accepts that or any frozen
edition (keypath.editions, docs/07 §1.3-§1.5).

Caching (docs/07 §1.6): every value derived from a table is cached keyed
by the table's RESOLVED path (`table_path`), never path-blind, so pointing
KEYPATH_TABLES at another root can never serve a stale derivation.
"""
from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Callable, Iterator, Mapping

from keypath.errors import TableMismatchError

_PACKAGE = Path(__file__).resolve().parent
# docs/07 §9: a wheel ships tables/ as keypath/_tables/; a checkout (or an
# editable install) has no such directory and reads the repo's tables/.
_PACKAGED_TABLES = _PACKAGE / "_tables"
_REPO_TABLES = _PACKAGE.parent / "tables"


def tables_dir() -> Path:
    """The single tables root (docs/07 §1.6, §9) for VERSIONS.md, editions/
    and every table: KEYPATH_TABLES when set (non-empty), else the packaged
    keypath/_tables/ iff it contains VERSIONS.md (a wheel install), else the
    repo's tables/ (a checkout or an editable install)."""
    override = os.environ.get("KEYPATH_TABLES")
    if override:
        return Path(override)
    if (_PACKAGED_TABLES / "VERSIONS.md").is_file():
        return _PACKAGED_TABLES
    return _REPO_TABLES


def tables_sha256() -> str:
    return hashlib.sha256((tables_dir() / "VERSIONS.md").read_bytes()).hexdigest()


# The paths table_path resolved inside the innermost pinned_table_paths()
# block (None outside every block).
_PINNED: ContextVar[dict[str, str] | None] = ContextVar("keypath_pinned_table_paths",
                                                        default=None)


@contextmanager
def pinned_table_paths() -> Iterator[None]:
    """Within the block, table_path resolves each name once and returns that
    path again.  encode, decode, trace and analyze run in one (as decorator
    or `with`): they call the table accessors once per unit, and resolving
    the root (an environment lookup, a getcwd and two stats) each time was
    most of a long decode.  One call reads one root, then, which is what 07
    §1.6 asks; a root retargeted between calls is seen by the next call.  A
    nested block shares the outer one's paths."""
    if _PINNED.get() is not None:
        yield
        return
    token = _PINNED.set({})
    try:
        yield
    finally:
        _PINNED.reset(token)


def table_path(name: str) -> str:
    """Resolved absolute path of file `name` under tables_dir() — the cache
    key for everything derived from that table, and the path decode
    verifies (07 §1.6).  Inside pinned_table_paths(), resolved once."""
    pinned = _PINNED.get()
    if pinned is None:
        return _table_path(name)
    path = pinned.get(name)
    if path is None:
        path = pinned[name] = _table_path(name)
    return path


def _table_path(name: str) -> str:
    root = str(tables_dir())
    try:
        cwd = os.getcwd()
    except OSError:  # cwd deleted: a relative KEYPATH_TABLES cannot resolve
        cwd = ""
    try:
        st = os.stat(root)  # follows every symlink on the way to the root
    except OSError:  # no such root: nothing to memoize (reading it will fail)
        return os.path.realpath(Path(root) / name)
    return _resolve(root, cwd, (st.st_dev, st.st_ino, st.st_ctime_ns), name)


@lru_cache(maxsize=None)
def _resolve(root: str, cwd: str, root_id: tuple[int, int, int], name: str) -> str:
    """realpath() costs one lstat per path component, too slow for the
    per-unit accessor calls, so it is memoized on everything that decides
    the resolved path: the root tables_dir() chose (KEYPATH_TABLES, the
    packaged or the repo tables), the working directory (for a relative
    KEYPATH_TABLES), the identity of the directory the root resolves to
    right now, and the file name.

    `root_id` is (st_dev, st_ino, st_ctime_ns) from one os.stat() of the
    root per call (about 1 µs).  Retargeting a symlink anywhere on the way
    to the root (`current -> rel2`) changes the inode; a directory that
    reuses a deleted one's inode, or a table symlink swapped inside the
    root, changes the directory's ctime.  So the memo can never hand out
    the previous target's paths (07 §1.6).  `cwd` and `root_id` are only
    cache-key parts."""
    del cwd, root_id
    return os.path.realpath(Path(root) / name)


def _rows(path: Path) -> list[list[str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        # A table missing from the root (an older table set has no
        # zh_pinyin.tsv) is a table error naming the file, not a raw Errno.
        raise TableMismatchError(
            f"table {path.name} cannot be read from the tables root: "
            f"{exc.strerror or exc} ({path})"
        ) from None
    out = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        out.append(line.split("\t"))
    return out


@dataclass(frozen=True)
class ZhCharTable:
    """zh_chars.tsv: (char, reading, derived_freq) in word.csv file order."""

    candidates_by_reading: Mapping[str, tuple[str, ...]]  # canonical §5.1 order
    readings_by_char: Mapping[str, tuple[str, ...]]       # file order, deduped
    valid_readings: frozenset[str]


@dataclass(frozen=True)
class ZhPhraseTable:
    """zh_phrases.tsv: (word, freq, readings) in tsi.csv file order."""

    readings_by_word: Mapping[str, tuple[str, ...]]  # highest freq wins, tie: first row
    freq_by_word: Mapping[str, int]
    max_word_len: int


@dataclass(frozen=True)
class ZhDaqianLayoutTable:
    symbol_to_key: Mapping[str, str]  # 37 phonetic symbols
    tone_to_key: Mapping[str, str]    # ˊ ˇ ˋ ˙ (tone 1 emits nothing)


@dataclass(frozen=True)
class ZhPinyinLayoutTable:
    """zh_pinyin.tsv: toneless bopomofo base -> Hanyu Pinyin spelling
    (docs/07 §5), base code point order; the tone digit is the layout's."""

    spelling_by_base: Mapping[str, str]


@dataclass(frozen=True)
class JaRomajiTable:
    kana_to_romaji: Mapping[str, str]


@dataclass(frozen=True)
class EsAccentTable:
    rows: tuple[tuple[str, str, str], ...]  # (base, digit, variant)


@dataclass(frozen=True)
class SkkTable:
    """ja_skk.tsv: reading -> ordered candidates (SKK-JISYO.L file order)."""

    candidates_by_reading: Mapping[str, tuple[str, ...]]
    readings_by_word: Mapping[str, tuple[str, ...]]  # derived, file order
    valid_readings: frozenset[str]
    max_word_len: int


@dataclass(frozen=True)
class JmdictTable:
    """ja_en_jmdict.tsv: word, common flag, kana readings, glosses.

    candidates_by_en ordering (docs/06 §5.3): priority (common flag from
    jmdict-simplified, derived from news/ichi/spec/gai tags) descending,
    then ascending codepoint order of the written form.
    """

    glosses_by_word: Mapping[str, tuple[str, ...]]
    candidates_by_en: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class EsEnTable:
    """es_en_freedict.tsv: es headword, es Zipf (millis), en translations
    (pre-sorted at build by en Zipf desc, tie lexicographic).

    candidates_by_en: derived reverse index, ordered es Zipf desc then
    lexicographic (docs/06 §5.4).
    """

    translations_by_es: Mapping[str, tuple[str, ...]]
    candidates_by_en: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class CedictTable:
    """zh_en_cedict.tsv: (trad, '/'-joined glosses) in cedict file order.

    glosses_by_trad: duplicate-trad entries merged in file order.
    candidates_by_en: docs/06 §5.2 ordering — for an English word, zh
    entries in match-class order (exact gloss, then word-match in first
    gloss, then word-match in any gloss), within a class by libchewing
    frequency desc, tie-break ascending codepoint order of the zh word.
    Gloss lists are normalized (NFC/lowercase) and deduplicated.
    max_trad_len: longest trad entry (for greedy matching in mockmt).
    """

    glosses_by_trad: Mapping[str, tuple[str, ...]]
    candidates_by_en: Mapping[str, tuple[str, ...]]
    max_trad_len: int


@lru_cache(maxsize=None)
def _load_zh_chars(path: str) -> ZhCharTable:
    by_reading: dict[str, list[tuple[int, str]]] = {}
    by_char: dict[str, list[str]] = {}
    for char, reading, freq_s in _rows(Path(path)):
        freq = int(freq_s)
        by_reading.setdefault(reading, [])
        if char not in (c for _, c in by_reading[reading]):
            by_reading[reading].append((freq, char))
        by_char.setdefault(char, [])
        if reading not in by_char[char]:
            by_char[char].append(reading)
    candidates = {
        reading: tuple(c for _, c in sorted(pairs, key=lambda p: (-p[0], p[1])))
        for reading, pairs in by_reading.items()
    }
    return ZhCharTable(
        candidates_by_reading=MappingProxyType(candidates),
        readings_by_char=MappingProxyType({c: tuple(rs) for c, rs in by_char.items()}),
        valid_readings=frozenset(candidates),
    )


@lru_cache(maxsize=None)
def _load_zh_phrases(path: str) -> ZhPhraseTable:
    readings: dict[str, tuple[str, ...]] = {}
    freqs: dict[str, int] = {}
    max_len = 1
    for word, freq_s, readings_s in _rows(Path(path)):
        freq = int(freq_s)
        if word not in freqs or freq > freqs[word]:
            freqs[word] = freq
            readings[word] = tuple(readings_s.split(" "))
        max_len = max(max_len, len(word))
    return ZhPhraseTable(
        readings_by_word=MappingProxyType(readings),
        freq_by_word=MappingProxyType(freqs),
        max_word_len=max_len,
    )


@lru_cache(maxsize=None)
def _load_zh_daqian(path: str) -> ZhDaqianLayoutTable:
    symbols: dict[str, str] = {}
    tones: dict[str, str] = {}
    for symbol, key in _rows(Path(path)):
        if symbol in "ˊˇˋ˙":
            tones[symbol] = key
        else:
            symbols[symbol] = key
    return ZhDaqianLayoutTable(
        symbol_to_key=MappingProxyType(symbols),
        tone_to_key=MappingProxyType(tones),
    )


@lru_cache(maxsize=None)
def _load_zh_pinyin(path: str) -> ZhPinyinLayoutTable:
    return ZhPinyinLayoutTable(
        spelling_by_base=MappingProxyType({base: spelling for base, spelling in _rows(Path(path))})
    )


_EN_WORD = re.compile(r"[a-z]+")


@lru_cache(maxsize=None)
def _load_cedict(path: str, phrases_path: str) -> CedictTable:
    from keypath.normalize import normalize

    entries: list[tuple[str, tuple[str, ...]]] = []
    for trad, joined in _rows(Path(path)):
        entries.append((trad, tuple(joined.split("/"))))

    merged: dict[str, list[str]] = {}
    max_len = 1
    for trad, glosses in entries:
        bucket = merged.setdefault(trad, [])
        for g in glosses:
            g_norm = normalize(g, "en")
            if g_norm not in bucket:
                bucket.append(g_norm)
        max_len = max(max_len, len(trad))

    freqs = _load_zh_phrases(phrases_path).freq_by_word
    # match class per (english word, trad): 0 exact gloss, 1 word in first
    # gloss, 2 word in any other gloss (docs/06 §5.2).  "First gloss" is
    # judged per RAW cedict entry (a trad with several entries gets the
    # best class any of its entries earns), then classes collapse per trad.
    best_class: dict[tuple[str, str], int] = {}
    for trad, glosses in entries:
        for gi, raw_gloss in enumerate(glosses):
            gloss = normalize(raw_gloss, "en")
            words = _EN_WORD.findall(gloss)
            # dict.fromkeys, not set: the words keep first-occurrence order,
            # so candidates_by_en's KEY order is file order in every process
            # (docs/10 §9.4).  Values are unaffected.
            for w in dict.fromkeys(words):
                cls = 0 if gloss == w else (1 if gi == 0 else 2)
                cur = best_class.get((w, trad))
                if cur is None or cls < cur:
                    best_class[(w, trad)] = cls
    by_en: dict[str, list[tuple[int, int, str]]] = {}
    for (w, trad), cls in best_class.items():
        by_en.setdefault(w, []).append((cls, -freqs.get(trad, 0), trad))
    candidates = {
        w: tuple(t for _c, _f, t in sorted(lst))
        for w, lst in by_en.items()
    }
    return CedictTable(
        glosses_by_trad=MappingProxyType({t: tuple(g) for t, g in merged.items()}),
        candidates_by_en=MappingProxyType(candidates),
        max_trad_len=max_len,
    )


def zh_chars() -> ZhCharTable:
    return _load_zh_chars(table_path("zh_chars.tsv"))


def zh_phrases() -> ZhPhraseTable:
    return _load_zh_phrases(table_path("zh_phrases.tsv"))


def zh_daqian() -> ZhDaqianLayoutTable:
    return _load_zh_daqian(table_path("zh_daqian.tsv"))


def zh_pinyin() -> ZhPinyinLayoutTable:
    return _load_zh_pinyin(table_path("zh_pinyin.tsv"))


def zh_eten() -> ZhDaqianLayoutTable:
    """zh_eten.tsv (docs/10 §4.3, M16): the ETen key map, in zh_daqian.tsv's
    format (37 symbol rows, then the four tone marks), so the one path-keyed
    Bopomofo loader reads it."""
    return _load_zh_daqian(table_path("zh_eten.tsv"))


def cedict() -> CedictTable:
    return _load_cedict(table_path("zh_en_cedict.tsv"), table_path("zh_phrases.tsv"))


@lru_cache(maxsize=None)
def _load_ja_romaji(path: str) -> JaRomajiTable:
    return JaRomajiTable(
        kana_to_romaji=MappingProxyType({k: r for k, r in _rows(Path(path))})
    )


@lru_cache(maxsize=None)
def _load_es_accent(path: str) -> EsAccentTable:
    return EsAccentTable(rows=tuple((b, d, v) for b, d, v in _rows(Path(path))))


@lru_cache(maxsize=None)
def _load_skk(path: str) -> SkkTable:
    by_reading: dict[str, tuple[str, ...]] = {}
    by_word: dict[str, list[str]] = {}
    max_word_len = 1
    for reading, joined in _rows(Path(path)):
        candidates = tuple(joined.split("/"))
        if reading in by_reading:  # first entry wins (file order)
            continue
        by_reading[reading] = candidates
        for word in candidates:
            readings = by_word.setdefault(word, [])
            if reading not in readings:
                readings.append(reading)
            max_word_len = max(max_word_len, len(word))
    return SkkTable(
        candidates_by_reading=MappingProxyType(by_reading),
        readings_by_word=MappingProxyType({w: tuple(r) for w, r in by_word.items()}),
        valid_readings=frozenset(by_reading),
        max_word_len=max_word_len,
    )


@lru_cache(maxsize=None)
def _load_jmdict(path: str) -> JmdictTable:
    import json as _json

    from keypath.normalize import normalize

    glosses: dict[str, list[str]] = {}
    common_by_word: dict[str, bool] = {}
    for word, common_s, glosses_json in _rows(Path(path)):
        bucket = glosses.setdefault(word, [])
        for g in _json.loads(glosses_json):
            g_norm = normalize(g, "en")
            if g_norm not in bucket:
                bucket.append(g_norm)
        common_by_word[word] = common_by_word.get(word, False) or common_s == "1"

    best_class: dict[tuple[str, str], int] = {}
    for word, word_glosses in glosses.items():
        for gloss in word_glosses:
            # dict.fromkeys, not set: file-order keys (see _load_cedict).
            for w in dict.fromkeys(_EN_WORD.findall(gloss)):
                cls = 0 if gloss == w else 1
                cur = best_class.get((w, word))
                if cur is None or cls < cur:
                    best_class[(w, word)] = cls
    by_en: dict[str, list[tuple[int, int, str]]] = {}
    for (w, word), cls in best_class.items():
        priority = 1 if common_by_word.get(word) else 0
        by_en.setdefault(w, []).append((cls, -priority, word))
    return JmdictTable(
        glosses_by_word=MappingProxyType({w: tuple(g) for w, g in glosses.items()}),
        candidates_by_en=MappingProxyType(
            {w: tuple(t for _c, _p, t in sorted(lst)) for w, lst in by_en.items()}
        ),
    )


@lru_cache(maxsize=None)
def _load_es_en(path: str) -> EsEnTable:
    translations: dict[str, tuple[str, ...]] = {}
    zipf: dict[str, int] = {}
    reverse: dict[str, list[str]] = {}
    for es_word, zipf_millis, joined in _rows(Path(path)):
        if es_word in translations:  # first entry wins (file order)
            continue
        trans = tuple(joined.split("/"))
        translations[es_word] = trans
        zipf[es_word] = int(zipf_millis)
        for en_word in trans:
            bucket = reverse.setdefault(en_word, [])
            if es_word not in bucket:
                bucket.append(es_word)
    candidates = {
        en: tuple(sorted(es_list, key=lambda w: (-zipf[w], w)))
        for en, es_list in reverse.items()
    }
    return EsEnTable(
        translations_by_es=MappingProxyType(translations),
        candidates_by_en=MappingProxyType(candidates),
    )


# ------------------------------------------------------------ M9: Korean

@dataclass(frozen=True)
class KoDubeolsikLayoutTable:
    """ko_dubeolsik.tsv: the 51 modern compatibility jamo -> their
    Dubeolsik keys (docs/07 §6; shifted keys uppercase, compounds two keys),
    in the spec's listing order."""

    keys_by_jamo: Mapping[str, str]


@dataclass(frozen=True)
class KoHanjaTable:
    """ko_hanja.tsv: the single-character entries of libhangul hanja.txt,
    (hangul syllable, hanja, gloss) in hanja.txt file order (docs/07 §6).

    candidates_by_syllable: a syllable's hanja in file order — position i
      is the candidate a (zh, ko_dubeolsik) unit's `homophone_index` i picks;
    syllables_by_char: a hanja's syllables, in the file order of its entries;
    gloss_by_pair: (syllable, hanja) -> hanja.txt's gloss ('' when none), for
      `keypath lookup --gloss` (docs/07 §8).
    """

    candidates_by_syllable: Mapping[str, tuple[str, ...]]
    syllables_by_char: Mapping[str, tuple[str, ...]]
    gloss_by_pair: Mapping[tuple[str, str], str]


@dataclass(frozen=True)
class KoHanjaReadingTable:
    """ko_hanja_readings.tsv: the baked docs/07 §6 reading choice (encode only).

    primary_by_char: every hanja with a single-character entry -> its primary
      reading (the syllable it is aligned with in the most equal-length
      multi-character hanja.txt entries; ties: lowest candidate index, then
      first in file).
    reading_by_word: the multi-character words whose first aligned hanja.txt
      entry reads differently from the composition of their characters'
      primary readings — exactly those, so `reading()` gives the §6 answer
      for every word.
    """

    primary_by_char: Mapping[str, str]
    reading_by_word: Mapping[str, str]

    def reading(self, word: str) -> str | None:
        """The hangul reading of `word` (one syllable per character), or None
        when some character has no hanja reading.  A one-character word takes
        its primary reading."""
        if not word:
            return None
        if len(word) > 1 and word in self.reading_by_word:
            return self.reading_by_word[word]
        syllables = [self.primary_by_char.get(char) for char in word]
        if any(s is None for s in syllables):
            return None
        return "".join(s for s in syllables if s is not None)


@dataclass(frozen=True)
class KengdicTable:
    """ko_en_kengdic.tsv: kengdic, one line per surface (docs/07 §6).

    glosses_by_surface: the merged, cleaned ko->en list (rows merged in
      ascending kengdic id; indices of a ko>en or en>ko hop point into it);
    zipf_by_surface: Zipf(ko) in hundredths, baked at build;
    candidates_by_en: derived here — for an English word, the surfaces in
      match-class order (0: a piece equals the word; 1: the word is a whole
      word of a piece that is some raw row's first piece; 2: of any other
      piece), then Zipf(ko) desc, then code point.
    """

    glosses_by_surface: Mapping[str, tuple[str, ...]]
    zipf_by_surface: Mapping[str, int]
    candidates_by_en: Mapping[str, tuple[str, ...]]


@lru_cache(maxsize=None)
def _load_ko_dubeolsik(path: str) -> KoDubeolsikLayoutTable:
    return KoDubeolsikLayoutTable(
        keys_by_jamo=MappingProxyType({jamo: keys for jamo, keys in _rows(Path(path))})
    )


@lru_cache(maxsize=None)
def _load_ko_hanja(path: str) -> KoHanjaTable:
    by_syllable: dict[str, list[str]] = {}
    by_char: dict[str, list[str]] = {}
    gloss: dict[tuple[str, str], str] = {}
    for syllable, char, text in _rows(Path(path)):
        by_syllable.setdefault(syllable, []).append(char)
        by_char.setdefault(char, []).append(syllable)
        gloss[(syllable, char)] = text
    return KoHanjaTable(
        candidates_by_syllable=MappingProxyType({s: tuple(c) for s, c in by_syllable.items()}),
        syllables_by_char=MappingProxyType({c: tuple(s) for c, s in by_char.items()}),
        gloss_by_pair=MappingProxyType(gloss),
    )


@lru_cache(maxsize=None)
def _load_ko_hanja_readings(path: str) -> KoHanjaReadingTable:
    primary: dict[str, str] = {}
    words: dict[str, str] = {}
    for hanja, hangul in _rows(Path(path)):
        (primary if len(hanja) == 1 else words)[hanja] = hangul
    return KoHanjaReadingTable(
        primary_by_char=MappingProxyType(primary),
        reading_by_word=MappingProxyType(words),
    )


@lru_cache(maxsize=None)
def _load_kengdic(path: str) -> KengdicTable:
    glosses: dict[str, tuple[str, ...]] = {}
    zipf: dict[str, int] = {}
    best_class: dict[tuple[str, str], int] = {}
    for surface, zipf_s, firsts_s, *pieces in _rows(Path(path)):
        glosses[surface] = tuple(pieces)
        zipf[surface] = int(zipf_s)
        firsts = {int(i) for i in firsts_s.split(",")}
        for i, piece in enumerate(pieces):
            # dict.fromkeys, not set: file-order keys (see _load_cedict).
            for w in dict.fromkeys(_EN_WORD.findall(piece)):
                cls = 0 if piece == w else (1 if i in firsts else 2)
                key = (w, surface)
                if cls < best_class.get(key, 3):
                    best_class[key] = cls
    by_en: dict[str, list[tuple[int, int, str]]] = {}
    for (w, surface), cls in best_class.items():
        by_en.setdefault(w, []).append((cls, -zipf[surface], surface))
    return KengdicTable(
        glosses_by_surface=MappingProxyType(glosses),
        zipf_by_surface=MappingProxyType(zipf),
        candidates_by_en=MappingProxyType(
            {w: tuple(s for _c, _z, s in sorted(lst)) for w, lst in by_en.items()}
        ),
    )


def ko_dubeolsik() -> KoDubeolsikLayoutTable:
    return _load_ko_dubeolsik(table_path("ko_dubeolsik.tsv"))


def ko_hanja() -> KoHanjaTable:
    return _load_ko_hanja(table_path("ko_hanja.tsv"))


def ko_hanja_readings() -> KoHanjaReadingTable:
    return _load_ko_hanja_readings(table_path("ko_hanja_readings.tsv"))


def kengdic() -> KengdicTable:
    return _load_kengdic(table_path("ko_en_kengdic.tsv"))


# ----------------------------------------------------------- M10: Russian

@dataclass(frozen=True)
class RuJcukenLayoutTable:
    """ru_jcuken.tsv: the 33 letters а-я and ё -> their ЙЦУКЕН key (docs/07 §7,
    Windows Russian KLID 00000419 on US key positions), spec listing order."""

    keys_by_letter: Mapping[str, str]


@dataclass(frozen=True)
class RuEnTable:
    """ru_en_freedict.tsv: FreeDict rus-eng, one line per headword (docs/07 §7).

    translations_by_ru: the merged ru->en list, baked at build in en Zipf
      desc order, tie lexicographic (the list an en>ru hop index points into);
    zipf_by_ru: Zipf(ru) in thousandths, baked at build;
    candidates_by_en: derived here — the reverse index: for an English
      translation (a whole list item), the headwords listing it by Zipf(ru)
      desc, then code point (ё, U+0451, after я, U+044F).
    """

    translations_by_ru: Mapping[str, tuple[str, ...]]
    zipf_by_ru: Mapping[str, int]
    candidates_by_en: Mapping[str, tuple[str, ...]]


@lru_cache(maxsize=None)
def _load_ru_jcuken(path: str) -> RuJcukenLayoutTable:
    return RuJcukenLayoutTable(
        keys_by_letter=MappingProxyType({letter: key for letter, key in _rows(Path(path))})
    )


@lru_cache(maxsize=None)
def _load_ru_en(path: str) -> RuEnTable:
    translations: dict[str, tuple[str, ...]] = {}
    zipf: dict[str, int] = {}
    reverse: dict[str, list[str]] = {}
    for ru_word, zipf_millis, joined in _rows(Path(path)):
        if ru_word in translations:  # one row per headword; first wins (file order)
            continue
        trans = tuple(joined.split("/"))
        translations[ru_word] = trans
        zipf[ru_word] = int(zipf_millis)
        for en in trans:
            bucket = reverse.setdefault(en, [])
            if ru_word not in bucket:
                bucket.append(ru_word)
    return RuEnTable(
        translations_by_ru=MappingProxyType(translations),
        zipf_by_ru=MappingProxyType(zipf),
        candidates_by_en=MappingProxyType({
            en: tuple(sorted(words, key=lambda w: (-zipf[w], w)))
            for en, words in reverse.items()
        }),
    )


def ru_jcuken() -> RuJcukenLayoutTable:
    return _load_ru_jcuken(table_path("ru_jcuken.tsv"))


def ru_en() -> RuEnTable:
    return _load_ru_en(table_path("ru_en_freedict.tsv"))


# ------------------------------------------------ M13: Cangjie and Quick

@dataclass(frozen=True)
class ZhCangjieTable:
    """zh_cangjie.tsv: (character, Cangjie code) for each zh_chars.tsv
    character with a Unihan kCangjie value, code lowercased, in the global zh
    candidate order (derived_freq desc, then code point; docs/10 §4.1).

    candidates_by_code: the stable group-by of the rows by code, in file
      order — position i is the candidate a unit's index i picks;
    code_by_char: each character's code.
    """

    candidates_by_code: Mapping[str, tuple[str, ...]]
    code_by_char: Mapping[str, str]


@dataclass(frozen=True)
class ZhQuickTable:
    """Quick (速成) has no table (docs/10 §4.2): its lists are the stable
    group-by of the zh_cangjie.tsv rows by `quick_code(code)`, in file order.

    candidates_by_code: Quick code -> its characters in zh_cangjie.tsv order;
    code_by_char: each character's Quick code.
    """

    candidates_by_code: Mapping[str, tuple[str, ...]]
    code_by_char: Mapping[str, str]


def quick_code(code: str) -> str:
    """docs/10 §4.2: a Cangjie code's Quick code is the code itself if it
    has at most 2 letters, else its first and last letters."""
    return code if len(code) <= 2 else code[0] + code[-1]


def _group_by_code(path: str, code_of: Callable[[str], str]) -> tuple[
    Mapping[str, tuple[str, ...]], Mapping[str, str]
]:
    by_code: dict[str, list[str]] = {}
    code_by_char: dict[str, str] = {}
    for char, code in _rows(Path(path)):
        key = code_of(code)
        by_code.setdefault(key, []).append(char)
        code_by_char[char] = key
    return (
        MappingProxyType({code: tuple(chars) for code, chars in by_code.items()}),
        MappingProxyType(code_by_char),
    )


@lru_cache(maxsize=None)
def _load_zh_cangjie(path: str) -> ZhCangjieTable:
    by_code, code_by_char = _group_by_code(path, lambda code: code)
    return ZhCangjieTable(candidates_by_code=by_code, code_by_char=code_by_char)


@lru_cache(maxsize=None)
def _load_zh_quick(path: str) -> ZhQuickTable:
    by_code, code_by_char = _group_by_code(path, quick_code)
    return ZhQuickTable(candidates_by_code=by_code, code_by_char=code_by_char)


def zh_cangjie() -> ZhCangjieTable:
    return _load_zh_cangjie(table_path("zh_cangjie.tsv"))


def zh_quick() -> ZhQuickTable:
    return _load_zh_quick(table_path("zh_cangjie.tsv"))


# ------------------------------------------------------ M16: Jyutping

@dataclass(frozen=True)
class ZhJyutpingTable:
    """zh_jyutping.tsv: (character, Jyutping reading) for each zh_chars.tsv
    character with a Unihan kCantonese value, the reading as written, in the
    global zh candidate order (derived_freq desc, then code point; docs/10
    §4.4, the §4.1 row order).

    candidates_by_reading: the stable group-by of the rows by reading, in
      file order — position i is the candidate a unit's index i picks;
    reading_by_char: each character's one reading.
    """

    candidates_by_reading: Mapping[str, tuple[str, ...]]
    reading_by_char: Mapping[str, str]


@lru_cache(maxsize=None)
def _load_zh_jyutping(path: str) -> ZhJyutpingTable:
    by_reading, reading_by_char = _group_by_code(path, lambda reading: reading)
    return ZhJyutpingTable(candidates_by_reading=by_reading, reading_by_char=reading_by_char)


def zh_jyutping() -> ZhJyutpingTable:
    return _load_zh_jyutping(table_path("zh_jyutping.tsv"))


# ------------------------------------------------------ M16: JIS kana

@dataclass(frozen=True)
class JaKanaTable:
    """ja_kana.tsv: each kana -> its keys on JIS kana at US key positions
    (docs/10 §5), 77 rows in code point order: the kana of ja_romaji.tsv's
    kana column plus っ.  A one-key row is the key's own kana (the shift
    layer included); a voiced kana is its base key + `[`, a semi-voiced one
    its base key + `]`.

    keys_by_kana: the rows in file order."""

    keys_by_kana: Mapping[str, str]


@lru_cache(maxsize=None)
def _load_ja_kana(path: str) -> JaKanaTable:
    rows = _rows(Path(path))
    bad = [row for row in rows if len(row) != 2 or not row[0] or not row[1]]
    if bad:
        raise TableMismatchError(
            f"table {Path(path).name}: {bad[0]!r} is not a `kana<TAB>keys` row (docs/10 §5)")
    return JaKanaTable(keys_by_kana=MappingProxyType({kana: keys for kana, keys in rows}))


def ja_kana() -> JaKanaTable:
    return _load_ja_kana(table_path("ja_kana.tsv"))


# ------------------------------------------------------------ M17: Greek

@dataclass(frozen=True)
class ElGreekLayoutTable:
    """el_greek.tsv: the 36 Greek letters of docs/10 §3.2 -> their keys on
    Windows Greek (KLID 00000408) at US key positions (docs/10 §7.1), in the
    spec's listing order: the 25 one-key letters, then the 11 accented ones,
    each a dead key (`;` tonos, `:` dialytika, `W` dialytika-tonos) and its
    vowel's key.

    keys_by_letter: the rows in file order."""

    keys_by_letter: Mapping[str, str]


@dataclass(frozen=True)
class ElEnTable:
    """el_en_freedict.tsv: FreeDict ell-eng, one line per headword (docs/10
    §7.3), in ru_en_freedict.tsv's format.

    translations_by_el: the merged el->en list, baked at build in en Zipf
      desc order, tie lexicographic (the list an en>el hop index points into);
    zipf_by_el: Zipf(el) in thousandths, baked at build;
    candidates_by_en: derived here — the reverse index: for an English
      translation (a whole list item), the headwords listing it by Zipf(el)
      desc, then code point.
    """

    translations_by_el: Mapping[str, tuple[str, ...]]
    zipf_by_el: Mapping[str, int]
    candidates_by_en: Mapping[str, tuple[str, ...]]


@lru_cache(maxsize=None)
def _load_el_greek(path: str) -> ElGreekLayoutTable:
    rows = _rows(Path(path))
    bad = [row for row in rows if len(row) != 2 or not row[0] or not row[1]]
    if bad:
        raise TableMismatchError(
            f"table {Path(path).name}: {bad[0]!r} is not a `letter<TAB>keys` row (docs/10 §7.1)")
    return ElGreekLayoutTable(
        keys_by_letter=MappingProxyType({letter: keys for letter, keys in rows}))


@lru_cache(maxsize=None)
def _load_el_en(path: str) -> ElEnTable:
    translations: dict[str, tuple[str, ...]] = {}
    zipf: dict[str, int] = {}
    reverse: dict[str, list[str]] = {}
    for row in _rows(Path(path)):
        if len(row) != 3 or not row[0] or not row[2]:
            raise TableMismatchError(
                f"table {Path(path).name}: {row!r} is not an "
                "`el<TAB>zipf_el_millis<TAB>translations` row (docs/10 §7.3)")
        el_word, zipf_millis, joined = row
        if el_word in translations:  # one row per headword; first wins (file order)
            continue
        trans = tuple(joined.split("/"))
        translations[el_word] = trans
        zipf[el_word] = int(zipf_millis)
        for en in trans:
            bucket = reverse.setdefault(en, [])
            if el_word not in bucket:
                bucket.append(el_word)
    return ElEnTable(
        translations_by_el=MappingProxyType(translations),
        zipf_by_el=MappingProxyType(zipf),
        candidates_by_en=MappingProxyType({
            en: tuple(sorted(words, key=lambda w: (-zipf[w], w)))
            for en, words in reverse.items()
        }),
    )


def el_greek() -> ElGreekLayoutTable:
    return _load_el_greek(table_path("el_greek.tsv"))


def el_en() -> ElEnTable:
    return _load_el_en(table_path("el_en_freedict.tsv"))


# ------------------------------------------------------- M15: Vietnamese

# docs/10 §6.1: the tone rows of a key table are named, and the names map
# to these combining marks (sắc, huyền, hỏi, ngã, nặng, in the table's order).
VI_TONE_MARKS: Mapping[str, str] = MappingProxyType({
    "sắc": "\u0301",
    "huyền": "\u0300",
    "hỏi": "\u0309",
    "ngã": "\u0303",
    "nặng": "\u0323",
})
# docs/10 §6.1: the seven modified letters, in the table's order; a
# modified letter's first key is its base letter, its second the modifier.
VI_MODIFIED_LETTERS: tuple[str, ...] = ("â", "ă", "ê", "ô", "ơ", "ư", "đ")
# docs/10 §6.2: a syllable with a stop coda carries sắc or nặng.
VI_STOP_CODAS: frozenset[str] = frozenset({"c", "ch", "p", "t"})
VI_CHECKED_TONES: frozenset[str] = frozenset({"\u0301", "\u0323"})
_VI_KINDS = ("onset", "nucleus", "coda")


@dataclass(frozen=True)
class ViSyllableTable:
    """vi_syllables.tsv: the syllable grammar G (docs/10 §6.2).

    onsets, nuclei, codas: the rows of each kind, in file order, with `-`
      read as "" (the empty onset or coda);
    grammar: G — every NFC(o + n′ + c) for an onset o, nucleus n and coda
      c, where n′ is n or n with exactly one of its letters carrying one of
      the five tone marks, and n′ carries sắc or nặng when c is a stop coda
      (c ch p t).  111,003 strings for the committed table.
    """

    onsets: tuple[str, ...]
    nuclei: tuple[str, ...]
    codas: tuple[str, ...]
    grammar: frozenset[str]


@dataclass(frozen=True)
class ViKeyTable:
    """A Vietnamese key table, `name<TAB>keys` (vi_telex.tsv, vi_vni.tsv;
    docs/10 §6.1), with its canonical keystrokes E over G (§6.3).

    keys_by_name: the 12 rows in file order: the seven modified letters,
      then the five tones by name;
    letter_keys: each modified letter -> its keys (base letter, modifier);
    tone_keys: each combining tone mark -> its key;
    keys_by_syllable: E over G — every syllable of vi_syllables.tsv, in
      code point order, -> each letter's base, then its modifier key if it
      is modified, then the tone key if it carries the tone.  The key
      string records where the mark sits (hòa `hofa`, hoà `hoaf`).
    """

    keys_by_name: Mapping[str, str]
    letter_keys: Mapping[str, str]
    tone_keys: Mapping[str, str]
    keys_by_syllable: Mapping[str, str]


def vi_grammar(onsets: tuple[str, ...], nuclei: tuple[str, ...],
               codas: tuple[str, ...]) -> frozenset[str]:
    """G of docs/10 §6.2 over the given inventories ("" = empty)."""
    nfc = unicodedata.normalize
    out: set[str] = set()
    for nucleus in nuclei:
        checked: list[str] = []   # n′ carrying sắc or nặng
        other: list[str] = [nucleus]  # n itself and n′ carrying another tone
        for i, letter in enumerate(nucleus):
            for mark in VI_TONE_MARKS.values():
                toned = nfc("NFC", nucleus[:i] + letter + mark + nucleus[i + 1:])
                (checked if mark in VI_CHECKED_TONES else other).append(toned)
        for coda in codas:
            variants = checked if coda in VI_STOP_CODAS else checked + other
            for onset in onsets:
                out.update(nfc("NFC", onset + variant + coda) for variant in variants)
    return frozenset(out)


def vi_keystrokes(syllable: str, letter_keys: Mapping[str, str],
                  tone_keys: Mapping[str, str]) -> str:
    """E of docs/10 §6.3 for one NFC string of vi letters: each letter's
    base letter, then its modifier key if it is modified, then its tone key
    if it carries a tone.  ValueError for a character that is not `a`-`z`
    or one of the seven modified letters, with at most one tone."""
    out: list[str] = []
    for ch in syllable:
        parts = unicodedata.normalize("NFD", ch)
        tones = [mark for mark in parts if mark in tone_keys]
        letter = unicodedata.normalize("NFC", "".join(m for m in parts if m not in tone_keys))
        if letter in letter_keys:
            out.append(letter_keys[letter])
        elif len(letter) == 1 and "a" <= letter <= "z":
            out.append(letter)
        else:
            raise ValueError(f"{ch!r} in {syllable!r} is not a Vietnamese letter")
        if len(tones) > 1:
            raise ValueError(f"{ch!r} in {syllable!r} carries two tones")
        out.extend(tone_keys[mark] for mark in tones)
    return "".join(out)


@lru_cache(maxsize=None)
def _load_vi_syllables(path: str) -> ViSyllableTable:
    kinds: dict[str, list[str]] = {kind: [] for kind in _VI_KINDS}
    for row in _rows(Path(path)):
        if len(row) != 2 or row[0] not in kinds:
            raise TableMismatchError(
                f"table {Path(path).name}: {row!r} is not a `kind<TAB>spelling` row "
                f"(kind: {', '.join(_VI_KINDS)})")
        kinds[row[0]].append("" if row[1] == "-" else row[1])
    onsets, nuclei, codas = (tuple(kinds[kind]) for kind in _VI_KINDS)
    return ViSyllableTable(onsets=onsets, nuclei=nuclei, codas=codas,
                           grammar=vi_grammar(onsets, nuclei, codas))


@lru_cache(maxsize=None)
def _load_vi_keys(path: str, syllables_path: str) -> ViKeyTable:
    rows = _rows(Path(path))
    names = (*VI_MODIFIED_LETTERS, *VI_TONE_MARKS)
    if [row[0] for row in rows] != list(names) or any(len(r) != 2 or not r[1] for r in rows):
        raise TableMismatchError(
            f"table {Path(path).name}: its rows are not `name<TAB>keys` for exactly "
            f"{' '.join(names)}, in that order (docs/10 §6.1)")
    keys_by_name = {name: keys for name, keys in rows}
    letter_keys = {letter: keys_by_name[letter] for letter in VI_MODIFIED_LETTERS}
    tone_keys = {mark: keys_by_name[name] for name, mark in VI_TONE_MARKS.items()}
    grammar = _load_vi_syllables(syllables_path).grammar
    char_keys: dict[str, str] = {}  # E letter by letter (a syllable's E is their join)
    for ch in sorted({ch for syllable in grammar for ch in syllable}):
        char_keys[ch] = vi_keystrokes(ch, letter_keys, tone_keys)
    return ViKeyTable(
        keys_by_name=MappingProxyType(keys_by_name),
        letter_keys=MappingProxyType(letter_keys),
        tone_keys=MappingProxyType(tone_keys),
        keys_by_syllable=MappingProxyType({
            syllable: "".join(char_keys[ch] for ch in syllable) for syllable in sorted(grammar)
        }),
    )


def vi_syllables() -> ViSyllableTable:
    return _load_vi_syllables(table_path("vi_syllables.tsv"))


def vi_telex() -> ViKeyTable:
    return _load_vi_keys(table_path("vi_telex.tsv"), table_path("vi_syllables.tsv"))


def vi_vni() -> ViKeyTable:
    """vi_vni.tsv (docs/10 §6.1, the VNI row) with E over the same G."""
    return _load_vi_keys(table_path("vi_vni.tsv"), table_path("vi_syllables.tsv"))


def ja_romaji() -> JaRomajiTable:
    return _load_ja_romaji(table_path("ja_romaji.tsv"))


def es_accent() -> EsAccentTable:
    return _load_es_accent(table_path("es_accent.tsv"))


def skk() -> SkkTable:
    return _load_skk(table_path("ja_skk.tsv"))


def jmdict() -> JmdictTable:
    return _load_jmdict(table_path("ja_en_jmdict.tsv"))


def es_en() -> EsEnTable:
    return _load_es_en(table_path("es_en_freedict.tsv"))


# Path-level access for modules that cache their own derivations of a
# layout table: they key the cache by `table_path(...)` and load exactly
# that file, so the derivation and its key can never disagree (07 §1.6).
zh_daqian_at = _load_zh_daqian
zh_eten_at = _load_zh_daqian  # the same format (docs/10 §4.3)
zh_pinyin_at = _load_zh_pinyin
zh_phrases_at = _load_zh_phrases
ja_romaji_at = _load_ja_romaji
es_accent_at = _load_es_accent
ko_dubeolsik_at = _load_ko_dubeolsik
ru_jcuken_at = _load_ru_jcuken
vi_syllables_at = _load_vi_syllables
vi_keys_at = _load_vi_keys  # (key table path, vi_syllables.tsv path)
ja_kana_at = _load_ja_kana
el_greek_at = _load_el_greek
