#!/usr/bin/env python3
"""The additive table builder (docs/07 §1.7-§1.8).

    python scripts/build_tables.py                  # verify mode
    python scripts/build_tables.py TARGET [TARGET…] # build NEW tables
    python scripts/build_tables.py ko               # a group: its targets together
    python scripts/build_tables.py ru               # (groups: ko, ru, el)

Options: `--tables-dir DIR` (default: KEYPATH_TABLES, else the repo's
tables/) and `--raw-dir DIR` (default: <tables-dir>/raw, where
scripts/fetch_raw.py puts the pinned raw sources).

**Verify mode** (no target).  Every table listed in `VERSIONS.md` or any
`editions/v*.md` is checked two ways.  First, the committed file must
match its recorded sha256.  Second, its target is rebuilt into a temporary
directory, but only when the target's raw inputs are present with their
pinned sha256 (and its build tool at its pinned version). The rebuilt
bytes must hash to the recorded sha256. A target whose raw input is
missing, or differs from its pin, is skipped with a note. A raw re-fetch
with another sha256 is never used to build or check anything (CC-CEDICT
is a rolling snapshot). Nothing under --tables-dir is written.
Exit 0 = no failures.

**Target mode.**  Builds the named targets and appends their tables to
`VERSIONS.md`. Every existing source block and entry is copied
byte-identically; new source blocks go after the existing ones and new
entries after the existing entries. The write guard refuses, exit 3, to
write any file listed in `VERSIONS.md` or in an edition: tables are
immutable (§1.7). So the v1.0 targets below are verify-only. The guard
also fails closed when a manifest cannot be parsed. New tables derive
from the committed tables where possible (§1.8). kp1 names an edition by
the first 6 bytes of its sha256 (docs/10 §1.4), so a new `VERSIONS.md`
whose prefix would collide with an accepted edition's gets a note line
on its newest entry until the prefix is unique.

Exit codes: 0 ok · 1 verify/build failure · 2 usage · 3 refused by the
write guard.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterator, Mapping, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from keypath.editions import (  # noqa: E402  (after the sys.path fix-up)
    CURRENT_MANIFEST,
    EDITIONS_DIR,
    SECTION_HEADING,
    manifest_files,
    parse_manifest,
)
from keypath.errors import TableMismatchError  # noqa: E402
from keypath.tables import tables_dir  # noqa: E402

EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3

# sha256 pins of the raw inputs (also recorded in tables/VERSIONS.md as
# provenance; a test keeps the two in sync).  Paths are relative to --raw-dir.
RAW_PINS: dict[str, str] = {
    "libchewing-data/dict/chewing/word.csv":
        "da55b8e599c1389bc486453554f3410cf9c621d0ffff0ce38855698d26b3892a",
    "libchewing-data/dict/chewing/tsi.csv":
        "c889a1ac3ae1901b3f8f62748bc41b958f010bf995f7f88dbaf9e3494f341428",
    "cedict_ts.u8":
        "30d83001458fb039cf2ab985ea834b729e2c2f12ce2cf3103e1814ee72ad2207",
    "SKK-JISYO.L":
        "c791f578d1b4040fce282db29bc22b2cc7ea46f83e269fab2e0fa779e2967e40",
    "jmdict-eng-3.6.2.json":
        "3142064a4d0e6cb57e1a991db53597643e76de3633196f66072324d80d4a7ade",
    "spa-eng.tei":
        "d1a48cd5b1fb5111d36243a9ee4a226d2e29b70f0f8a8262b9f334b2b8f6c47c",
    # M9 (docs/07 §6), sha256-verified by scripts/fetch_raw.py as well
    "hanja.txt":
        "b1004034589f1357daaea3534a6136f6b5ef825afa8779886b20f0b7908bbe3b",
    "kengdic.tsv":
        "d23236d5676f506514721e605534647ba4735a85bbb76b9e12d1ec067b8cfdb4",
    # M10 (docs/07 §7): rus-eng/rus-eng.tei of the FreeDict rus-eng 2025.11.23
    # src tarball, whose sha512 scripts/fetch_raw.py checks as published
    "rus-eng.tei":
        "294932498ca0e75420565731c8cdfc0737b49c7714e8108f0db61ccdca318d37",
    # M13 (docs/10 §9.1): the extracted Unihan field lines scripts/fetch_raw.py
    # writes (from the 18.0.0 zip, or the 17.0.0 zip: byte-identical lines)
    "unihan-kCangjie.txt":
        "fccf1261026d081605dd32c3d5b3fb92d46e76b46952dde822824875a02e0b9a",
    "unihan-kCantonese.txt":
        "87513d07ef4cc8c92513937caa8e0b449e03e76f6d40aaa6ce75a8a881a5dfe6",
    # M17 (docs/10 §7.3, §9.1): ell-eng/ell-eng.tei of the FreeDict ell-eng
    # 2025.11.23 src tarball, whose sha512 scripts/fetch_raw.py checks as
    # published
    "ell-eng.tei":
        "c5476f83b7955755dc161a47c91aa4d6a9053b8781c9f3ffa3ec25435676d673",
}

# Raw inputs whose line count is pinned too, and checked before the sha256
# (docs/10 §9.1: "The builder asserts the line count before hashing").
RAW_LINE_COUNTS: dict[str, int] = {
    "unihan-kCangjie.txt": 29_189,
    "unihan-kCantonese.txt": 29_936,
}

TONE_MARKS = set("ˊˇˋ˙")

WORDFREQ_VERSION = "3.1.1"

# Pinned Hepburn-based kana -> romaji table (docs/06 §4.2).  Pinned
# overrides: し=shi ち=chi つ=tsu ふ=fu じ=ji; ぢ=di づ=du (IME-style, keeps
# romaji->kana unambiguous); ん=nn; っ is algorithmic (doubles the next
# consonant).  Youon digraphs are their own rows.
JA_ROMAJI: list[tuple[str, str]] = [
    ("あ", "a"), ("い", "i"), ("う", "u"), ("え", "e"), ("お", "o"),
    ("か", "ka"), ("き", "ki"), ("く", "ku"), ("け", "ke"), ("こ", "ko"),
    ("が", "ga"), ("ぎ", "gi"), ("ぐ", "gu"), ("げ", "ge"), ("ご", "go"),
    ("さ", "sa"), ("し", "shi"), ("す", "su"), ("せ", "se"), ("そ", "so"),
    ("ざ", "za"), ("じ", "ji"), ("ず", "zu"), ("ぜ", "ze"), ("ぞ", "zo"),
    ("た", "ta"), ("ち", "chi"), ("つ", "tsu"), ("て", "te"), ("と", "to"),
    ("だ", "da"), ("ぢ", "di"), ("づ", "du"), ("で", "de"), ("ど", "do"),
    ("な", "na"), ("に", "ni"), ("ぬ", "nu"), ("ね", "ne"), ("の", "no"),
    ("は", "ha"), ("ひ", "hi"), ("ふ", "fu"), ("へ", "he"), ("ほ", "ho"),
    ("ば", "ba"), ("び", "bi"), ("ぶ", "bu"), ("べ", "be"), ("ぼ", "bo"),
    ("ぱ", "pa"), ("ぴ", "pi"), ("ぷ", "pu"), ("ぺ", "pe"), ("ぽ", "po"),
    ("ま", "ma"), ("み", "mi"), ("む", "mu"), ("め", "me"), ("も", "mo"),
    ("や", "ya"), ("ゆ", "yu"), ("よ", "yo"),
    ("ら", "ra"), ("り", "ri"), ("る", "ru"), ("れ", "re"), ("ろ", "ro"),
    ("わ", "wa"), ("ゐ", "wi"), ("ゑ", "we"), ("を", "wo"),
    ("ん", "nn"),
    ("きゃ", "kya"), ("きゅ", "kyu"), ("きょ", "kyo"),
    ("ぎゃ", "gya"), ("ぎゅ", "gyu"), ("ぎょ", "gyo"),
    ("しゃ", "sha"), ("しゅ", "shu"), ("しょ", "sho"),
    ("じゃ", "ja"), ("じゅ", "ju"), ("じょ", "jo"),
    ("ちゃ", "cha"), ("ちゅ", "chu"), ("ちょ", "cho"),
    ("ぢゃ", "dya"), ("ぢゅ", "dyu"), ("ぢょ", "dyo"),
    ("にゃ", "nya"), ("にゅ", "nyu"), ("にょ", "nyo"),
    ("ひゃ", "hya"), ("ひゅ", "hyu"), ("ひょ", "hyo"),
    ("びゃ", "bya"), ("びゅ", "byu"), ("びょ", "byo"),
    ("ぴゃ", "pya"), ("ぴゅ", "pyu"), ("ぴょ", "pyo"),
    ("みゃ", "mya"), ("みゅ", "myu"), ("みょ", "myo"),
    ("りゃ", "rya"), ("りゅ", "ryu"), ("りょ", "ryo"),
]

# Pinned es_accent variant table (docs/06 §4.1, 1-based digit selectors).
ES_ACCENT: list[tuple[str, str, str]] = [
    ("a", "1", "á"), ("a", "2", "à"), ("a", "3", "â"), ("a", "4", "ä"),
    ("a", "5", "ã"), ("a", "6", "å"),
    ("e", "1", "é"), ("e", "2", "è"), ("e", "3", "ê"), ("e", "4", "ë"),
    ("i", "1", "í"), ("i", "2", "ì"), ("i", "3", "î"), ("i", "4", "ï"),
    ("o", "1", "ó"), ("o", "2", "ò"), ("o", "3", "ô"), ("o", "4", "ö"),
    ("o", "5", "õ"),
    ("u", "1", "ú"), ("u", "2", "ù"), ("u", "3", "û"), ("u", "4", "ü"),
    ("n", "1", "ñ"),
    ("c", "1", "ç"),
]

# Canonical Bopomofo Dàqiān layout, pinned by docs/06-build-spec.md §3.
# 37 phonetic symbols + 4 tone marks; tone 1 has no key (emits nothing).
ZH_DAQIAN: list[tuple[str, str]] = [
    ("ㄅ", "1"), ("ㄆ", "q"), ("ㄇ", "a"), ("ㄈ", "z"),
    ("ㄉ", "2"), ("ㄊ", "w"), ("ㄋ", "s"), ("ㄌ", "x"),
    ("ㄍ", "e"), ("ㄎ", "d"), ("ㄏ", "c"),
    ("ㄐ", "r"), ("ㄑ", "f"), ("ㄒ", "v"),
    ("ㄓ", "5"), ("ㄔ", "t"), ("ㄕ", "g"), ("ㄖ", "b"),
    ("ㄗ", "y"), ("ㄘ", "h"), ("ㄙ", "n"),
    ("ㄧ", "u"), ("ㄨ", "j"), ("ㄩ", "m"),
    ("ㄚ", "8"), ("ㄛ", "i"), ("ㄜ", "k"), ("ㄝ", ","),
    ("ㄞ", "9"), ("ㄟ", "o"), ("ㄠ", "l"), ("ㄡ", "."),
    ("ㄢ", "0"), ("ㄣ", "p"), ("ㄤ", ";"), ("ㄥ", "/"), ("ㄦ", "-"),
    ("ˊ", "6"), ("ˇ", "3"), ("ˋ", "4"), ("˙", "7"),
]

# ---------------------------------------------------------------- zh_pinyin
# Hanyu Pinyin spelling of a toneless bopomofo base syllable, pinned by
# docs/07-extensions-spec.md §5 (the tone digit 1-5 is the layout's job).
# `pinyin_spelling` applies exactly these cases, in this order:
#   1. a zero-initial syllable starting with a medial: ZH_PINYIN_ZERO_INITIAL
#      (the §5 list: yi ya … weng, yu yue yuan yun yong);
#   2. a bare final: ZH_PINYIN_BARE_FINALS (ㄝ alone = eh);
#   3. a bare initial: ㄓㄔㄕㄖㄗㄘㄙ + i, every other initial by its letter;
#   4. initial + ㄩ-final: ㄩ ㄩㄝ ㄩㄢ ㄩㄣ with ü = v after ㄌ/ㄋ and u after
#      ㄐㄑㄒ; ㄩㄥ = iong after ㄐㄑㄒ;
#   5. initial + ZH_PINYIN_AFTER_INITIAL (abbreviated iu ui un, and ong,
#      only here — after an initial).
# Standard Hanyu Pinyin phonotactics bound cases 4-5: ㄐㄑㄒ take only ㄧ/ㄩ
# finals and ㄓㄔㄕㄖㄗㄘㄙ never take ㄧ (else ㄐㄨ would be `ju` like ㄐㄩ, and
# ㄓㄧ `zhi` like ㄓ).  Anything else is not spellable, and the build fails
# (check (a), total).
ZH_PINYIN_INITIALS: dict[str, str] = {
    "ㄅ": "b", "ㄆ": "p", "ㄇ": "m", "ㄈ": "f", "ㄉ": "d", "ㄊ": "t", "ㄋ": "n", "ㄌ": "l",
    "ㄍ": "g", "ㄎ": "k", "ㄏ": "h", "ㄐ": "j", "ㄑ": "q", "ㄒ": "x",
    "ㄓ": "zh", "ㄔ": "ch", "ㄕ": "sh", "ㄖ": "r", "ㄗ": "z", "ㄘ": "c", "ㄙ": "s",
}
ZH_PINYIN_SIBILANTS = "ㄓㄔㄕㄖㄗㄘㄙ"  # alone: zhi chi shi ri zi ci si
ZH_PINYIN_BARE_FINALS: dict[str, str] = {
    "ㄚ": "a", "ㄛ": "o", "ㄜ": "e", "ㄝ": "eh", "ㄞ": "ai", "ㄟ": "ei", "ㄠ": "ao",
    "ㄡ": "ou", "ㄢ": "an", "ㄣ": "en", "ㄤ": "ang", "ㄥ": "eng", "ㄦ": "er",
}
ZH_PINYIN_ZERO_INITIAL: dict[str, str] = {
    "ㄧ": "yi", "ㄧㄚ": "ya", "ㄧㄛ": "yo", "ㄧㄝ": "ye", "ㄧㄞ": "yai", "ㄧㄠ": "yao",
    "ㄧㄡ": "you", "ㄧㄢ": "yan", "ㄧㄣ": "yin", "ㄧㄤ": "yang", "ㄧㄥ": "ying",
    "ㄨ": "wu", "ㄨㄚ": "wa", "ㄨㄛ": "wo", "ㄨㄞ": "wai", "ㄨㄟ": "wei", "ㄨㄢ": "wan",
    "ㄨㄣ": "wen", "ㄨㄤ": "wang", "ㄨㄥ": "weng",
    "ㄩ": "yu", "ㄩㄝ": "yue", "ㄩㄢ": "yuan", "ㄩㄣ": "yun", "ㄩㄥ": "yong",
}
ZH_PINYIN_AFTER_INITIAL: dict[str, str] = {
    "ㄚ": "a", "ㄛ": "o", "ㄜ": "e", "ㄞ": "ai", "ㄟ": "ei", "ㄠ": "ao", "ㄡ": "ou",
    "ㄢ": "an", "ㄣ": "en", "ㄤ": "ang", "ㄥ": "eng",
    "ㄧ": "i", "ㄧㄚ": "ia", "ㄧㄝ": "ie", "ㄧㄠ": "iao", "ㄧㄡ": "iu", "ㄧㄢ": "ian",
    "ㄧㄣ": "in", "ㄧㄤ": "iang", "ㄧㄥ": "ing",
    "ㄨ": "u", "ㄨㄚ": "ua", "ㄨㄛ": "uo", "ㄨㄞ": "uai", "ㄨㄟ": "ui", "ㄨㄢ": "uan",
    "ㄨㄣ": "un", "ㄨㄤ": "uang", "ㄨㄥ": "ong",
}
ZH_PINYIN_PALATALS = "ㄐㄑㄒ"  # only before ㄧ/ㄩ finals
ZH_PINYIN_U_FINALS: dict[str, str] = {"ㄩ": "", "ㄩㄝ": "e", "ㄩㄢ": "an", "ㄩㄣ": "n"}
ZH_PINYIN_U_LETTER: dict[str, str] = {"ㄌ": "v", "ㄋ": "v", "ㄐ": "u", "ㄑ": "u", "ㄒ": "u"}

# Check (b): every zh_pinyin spelling that is no CC-CEDICT syllable, with
# its reason (also recorded in DECISIONS.md, 2026-09-23).  Must equal the
# measured set exactly: a missing entry fails the build, and so does a
# stale one (a listed spelling CC-CEDICT does have).
_BARE_INITIAL = (
    "a bare initial: the bopomofo letter used as a character (and real "
    "characters such as 胠 ㄑ, 啐 ㄑ˙); no Hanyu Pinyin syllable is a lone "
    "initial, so CC-CEDICT has none"
)
ZH_PINYIN_ALLOWLIST: dict[str, str] = {
    **{letter: _BARE_INITIAL for letter in "bpfdtnlgkhjqx"},
    "eh": "ㄝ alone (ê, e.g. 誒 ㄝˋ); §5 spells it eh, CC-CEDICT writes these characters ei",
    "fong": "ㄈㄨㄥ (甮 ㄈㄨㄥˋ, a Guoyu reading): ㄨㄥ after an initial is ong; "
            "CC-CEDICT reads 甮 beng2/feng4",
    "lvan": "ㄌㄩㄢ (攣 孿 臠 …, Guoyu lüán): ü after ㄌ is v; mainland CC-CEDICT "
            "reads these luan",
    "nia": "ㄋㄧㄚ (娘 孃 ㄋㄧㄚˊ, a Guoyu colloquial reading); CC-CEDICT has niang only",
    "yai": "ㄧㄞ (崖 厓 睚 …, Guoyu yái); CC-CEDICT reads ya2 and notes 'Taiwan pr. "
           "[yai2]' only in a gloss",
}
ZH_PINYIN_MIN_AGREEMENT = 0.95  # check (c)
ZH_PINYIN_NOTE = "(layout pinned by docs/07-extensions-spec.md §5; derived from zh_chars.tsv)"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_word_csv(path: Path) -> list[tuple[str, int, str]]:
    """word.csv rows: char,freq,bopomofo.  One row per (char, reading)."""
    rows: list[tuple[str, int, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split(",")
        if len(parts) != 3:
            continue
        char, freq_s, reading = (p.strip() for p in parts)
        if not char or not reading:
            continue
        # Meta rows whose "reading" is only tone marks are not syllables.
        if all(c in TONE_MARKS for c in reading):
            continue
        rows.append((char, int(freq_s), reading))
    return rows


def parse_tsi_csv(path: Path) -> list[tuple[str, int, tuple[str, ...]]]:
    """tsi.csv rows: word,freq,space-separated readings."""
    rows: list[tuple[str, int, tuple[str, ...]]] = []
    skipped = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split(",")
        if len(parts) != 3:
            continue
        word, freq_s, readings_s = (p.strip() for p in parts)
        if not word or all(c in TONE_MARKS for c in word):
            continue
        readings = tuple(readings_s.split())
        if len(readings) != len(word):
            skipped += 1  # erhua-style contractions etc.; not usable 1:1
            continue
        rows.append((word, int(freq_s), readings))
    if skipped:
        print(f"[note] tsi.csv: skipped {skipped} rows with reading/char count mismatch")
    return rows


def parse_cedict(path: Path, encodable: set[str]) -> tuple[list[tuple[str, list[str]]], dict[str, str]]:
    """cedict_ts.u8 lines: TRAD SIMP [pinyin] /gloss/gloss/…/

    Returns (entries, header_meta).  Entries keep file order; only entries
    whose traditional form is fully encodable (every char has a reading)
    are kept — others can never appear on a decode path.
    """
    entries: list[tuple[str, list[str]]] = []
    meta: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if line.startswith("#!") and "=" in line:
                k, _, v = line[2:].strip().partition("=")
                meta[k] = v
            continue
        head, _, gloss_part = line.partition("/")
        parts = head.split(" ", 2)
        if len(parts) < 3 or not gloss_part:
            continue
        trad = parts[0]
        if not trad or any(c not in encodable for c in trad):
            continue
        # Slots split on '/', then '; '-separated synonyms within a slot
        # ("hello; hi") become separate glosses; classifier metadata
        # ("CL:家[jia1],…") is not a translation and is dropped.
        glosses = [
            sub.strip()
            for slot in gloss_part.rstrip("/").split("/")
            for sub in slot.split("; ")
            if sub.strip() and not sub.startswith("CL:")
        ]
        if glosses:
            entries.append((trad, glosses))
    return entries, meta




# Build-time tools whose version is part of a table's derivation.
TOOL_PINS: dict[str, str] = {"wordfreq": WORDFREQ_VERSION}

_TABLE_NAME = re.compile(r"[A-Za-z0-9_.-]+\.tsv")  # the manifest grammar's file names


class BuildError(Exception):
    """The builder cannot proceed (bad manifest, bad inputs, …)."""


class FrozenTableError(BuildError):
    """The write guard refused to write a frozen table."""


# ------------------------------------------------------------ the write guard

def _file_id(path: Path) -> tuple[int, int] | None:
    """(st_dev, st_ino) of the file `path` resolves to; None if absent."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_dev, st.st_ino


def protected_files(root: Path, frozen: Mapping[str, Sequence[str]]) -> dict[tuple[int, int], str]:
    """(st_dev, st_ino) -> name of every file under `root` a write must never
    reach: each frozen (listed) table and every manifest (VERSIONS.md and
    each edition).  Comparing inodes catches symlinks AND hard links."""
    out: dict[tuple[int, int], str] = {}
    for name in frozen:
        file_id = _file_id(root / name)
        if file_id is not None:
            out.setdefault(file_id, name)
    for name, path in manifest_files(root):
        file_id = _file_id(path)
        if file_id is not None:
            out.setdefault(file_id, name)
    return out


def atomic_write(path: Path, data: bytes) -> None:
    """Write `data` to a temp file beside `path`, then os.replace() it into
    place: that replaces a link instead of writing through it (so a symlink
    or hard link can never carry the write to another file) and never
    leaves a half-written file.  Mode 0644, like the committed tables."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class TableWriter:
    """Writes processed tables into one directory, and nothing else.

    Refuses any name that is not a table file name (so it can never touch
    VERSIONS.md, LICENSES.md or editions/), any table listed in a manifest
    (`frozen`: file -> the manifests listing it), a name that is a symlink,
    and a name that is the same file (inode) as a frozen table or a
    manifest.  Writes go through `atomic_write`.  Output is UTF-8 with LF
    line endings exactly as given (07 §1.10).
    """

    def __init__(self, root: Path, frozen: Mapping[str, Sequence[str]]) -> None:
        self.root = root
        self.frozen = frozen

    def write(self, name: str, text: str) -> None:
        self.write_bytes(name, text.encode("utf-8"))

    def check(self, name: str) -> None:
        """Raise FrozenTableError unless writing `name` is allowed."""
        if not _TABLE_NAME.fullmatch(name):
            raise FrozenTableError(f"refusing to write {name!r}: not a table file name")
        if name in self.frozen:
            raise FrozenTableError(
                f"refusing to write {name}: it is listed in "
                f"{', '.join(self.frozen[name])} and tables are immutable "
                "(docs/07 §1.7-§1.8)"
            )
        path = self.root / name
        if path.is_symlink():
            raise FrozenTableError(
                f"refusing to write {name}: it is a symlink (to {os.readlink(path)}); "
                "a table is a regular file (docs/07 §1.8)"
            )
        same = protected_files(self.root, self.frozen).get(_file_id(path) or (-1, -1))
        if same is not None:
            raise FrozenTableError(
                f"refusing to write {name}: it is the same file as {same}, which is "
                "frozen (docs/07 §1.7-§1.8)"
            )

    def write_bytes(self, name: str, data: bytes) -> None:
        self.check(name)
        atomic_write(self.root / name, data)


def check_versions_writable(tables: Path) -> None:
    """Appending to VERSIONS.md must not rewrite a frozen edition: refuse a
    VERSIONS.md that is a symlink or the same file (inode) as an edition."""
    versions = tables / CURRENT_MANIFEST
    if versions.is_symlink():
        raise FrozenTableError(
            f"refusing to append to {CURRENT_MANIFEST}: it is a symlink (to "
            f"{os.readlink(versions)}); it must be a regular file (docs/07 §1.3)"
        )
    versions_id = _file_id(versions)
    for name, path in manifest_files(tables):
        if name != CURRENT_MANIFEST and _file_id(path) == versions_id:
            raise FrozenTableError(
                f"refusing to append to {CURRENT_MANIFEST}: it is the same file as "
                f"the frozen edition {name} (docs/07 §1.3)"
            )


def listed_tables(tables: Path) -> dict[str, tuple[str, tuple[str, ...]]]:
    """Every table listed in VERSIONS.md or an edition under `tables`:
    file -> (sha256, manifests listing it).  Raises BuildError on an
    unparsable manifest, a missing VERSIONS.md, or two manifests that
    disagree about a file's sha256 (a re-hash, forbidden by §1.7)."""
    if not (tables / CURRENT_MANIFEST).is_file():
        raise BuildError(f"{tables / CURRENT_MANIFEST} is missing")
    out: dict[str, tuple[str, list[str]]] = {}
    for name, path in manifest_files(tables):
        try:
            entries = parse_manifest(path.read_bytes(), name)
        except TableMismatchError as exc:
            raise BuildError(str(exc)) from None
        for file, sha in entries.items():
            if file in out and out[file][0] != sha:
                raise BuildError(
                    f"{file} is listed with sha256 {out[file][0][:12]}… in "
                    f"{out[file][1][0]} but {sha[:12]}… in {name} (re-hashed table)"
                )
            out.setdefault(file, (sha, []))[1].append(name)
    return {file: (sha, tuple(names)) for file, (sha, names) in out.items()}


# ------------------------------------------------------------- targets

@dataclass(frozen=True)
class Ctx:
    raw: Path            # pinned raw inputs
    tables: Path         # committed tables a target may derive from
    writer: TableWriter  # where outputs go


@dataclass(frozen=True)
class Target:
    name: str
    outputs: tuple[str, ...]
    build: Callable[[Ctx], None]
    raws: tuple[str, ...] = ()     # RAW_PINS keys
    inputs: tuple[str, ...] = ()   # committed tables read from ctx.tables
    tools: tuple[str, ...] = ()    # TOOL_PINS keys
    # A new target (never a v1.0 one) may add a '## Source:' block and
    # per-output note lines to VERSIONS.md when it is built.
    source_block: Callable[[Ctx], str] | None = None
    notes: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@lru_cache(maxsize=None)
def _libchewing(raw: str) -> tuple[list[tuple[str, int, str]], list[tuple[str, int, tuple[str, ...]]]]:
    src = Path(raw) / "libchewing-data" / "dict" / "chewing"
    return parse_word_csv(src / "word.csv"), parse_tsi_csv(src / "tsi.csv")


@contextmanager
def _keypath_tables(root: Path) -> Iterator[None]:
    """Point keypath's loaders at `root` for the duration (its caches are
    keyed by the resolved table path, docs/07 §1.6)."""
    old = os.environ.get("KEYPATH_TABLES")
    os.environ["KEYPATH_TABLES"] = str(root)
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("KEYPATH_TABLES", None)
        else:
            os.environ["KEYPATH_TABLES"] = old


def build_zh_chars(ctx: Ctx) -> None:
    """zh_chars.tsv: char, reading, derived char freq (word.csv file order).

    Derived char frequency, per docs/06 §5.1: for char c, the sum of tsi.csv
    freq over all rows whose word contains c (each row counted once), plus
    the sum of c's word.csv freq across its rows."""
    word_rows, tsi_rows = _libchewing(str(ctx.raw))
    char_freq: dict[str, int] = defaultdict(int)
    for char, freq, _reading in word_rows:
        char_freq[char] += freq
    for word, freq, _readings in tsi_rows:
        for c in set(word):
            char_freq[c] += freq
    lines = ["# char\treading\tderived_freq"]
    for char, _freq, reading in word_rows:
        lines.append(f"{char}\t{reading}\t{char_freq[char]}")
    ctx.writer.write("zh_chars.tsv", "\n".join(lines) + "\n")


def build_zh_phrases(ctx: Ctx) -> None:
    """zh_phrases.tsv: word, freq, readings (tsi.csv file order)."""
    _word_rows, tsi_rows = _libchewing(str(ctx.raw))
    lines = ["# word\tfreq\treadings"]
    for word, freq, readings in tsi_rows:
        lines.append(f"{word}\t{freq}\t{' '.join(readings)}")
    ctx.writer.write("zh_phrases.tsv", "\n".join(lines) + "\n")


def build_zh_daqian(ctx: Ctx) -> None:
    """zh_daqian.tsv: symbol, key (pinned by spec, emitted for demo/tooling)."""
    lines = ["# symbol\tkey  (Bopomofo Dàqiān, docs/06 §3; tone 1 emits nothing)"]
    for symbol, key in ZH_DAQIAN:
        lines.append(f"{symbol}\t{key}")
    ctx.writer.write("zh_daqian.tsv", "\n".join(lines) + "\n")


def build_zh_en_cedict(ctx: Ctx) -> None:
    """zh_en_cedict.tsv: trad, glosses '/'-joined (CC-CEDICT file order;
    '/' cannot occur inside a gloss — it is cedict's own delimiter)."""
    word_rows, _tsi_rows = _libchewing(str(ctx.raw))
    encodable = {char for char, _f, _r in word_rows}
    cedict_entries, _meta = parse_cedict(ctx.raw / "cedict_ts.u8", encodable)
    lines = ["# trad\tglosses (joined by '/'; entry+gloss order = cedict file order)"]
    for trad, glosses in cedict_entries:
        joined = "/".join(glosses).replace("\t", " ")
        lines.append(f"{trad}\t{joined}")
    ctx.writer.write("zh_en_cedict.tsv", "\n".join(lines) + "\n")


def build_ja_romaji(ctx: Ctx) -> None:
    """ja_romaji.tsv: the pinned layout table (docs/06 §4.2)."""
    lines = ["# kana\tromaji  (pinned, docs/06 §4.2; っ doubles the next consonant)"]
    for kana, romaji in JA_ROMAJI:
        lines.append(f"{kana}\t{romaji}")
    ctx.writer.write("ja_romaji.tsv", "\n".join(lines) + "\n")


def build_es_accent(ctx: Ctx) -> None:
    """es_accent.tsv: the pinned variant table (docs/06 §4.1)."""
    lines = ["# base\tdigit\tvariant  (pinned, docs/06 §4.1)"]
    for base, digit, variant in ES_ACCENT:
        lines.append(f"{base}\t{digit}\t{variant}")
    ctx.writer.write("es_accent.tsv", "\n".join(lines) + "\n")


def build_ja_skk(ctx: Ctx) -> None:
    """SKK-JISYO.L okuri-nasi entries -> ja_skk.tsv (candidate order =
    file order, docs/06 §5.3).  Readings are kept only when they survive a
    kana->romaji->kana round-trip with the committed ja_romaji table, so
    every committed reading is decodable."""
    from keypath.errors import LayoutError
    from keypath.layouts.ja_romaji import kana_to_romaji, romaji_to_kana

    text = (ctx.raw / "SKK-JISYO.L").read_bytes().decode("euc_jisx0213")
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if "okuri-nasi entries" in l) + 1
    rows: list[str] = ["# reading\tcandidates ('/'-joined; SKK-JISYO.L file order)"]
    kept = dropped_reading = 0
    with _keypath_tables(ctx.tables):
        for line in lines[start:]:
            if not line or line.startswith(";"):
                continue
            reading, _, rest = line.partition(" ")
            candidates = []
            for cand in rest.strip().strip("/").split("/"):
                cand = cand.split(";", 1)[0]  # strip annotations
                if not cand or cand.startswith("(") or "\t" in cand:
                    continue  # elisp concat-expressions / malformed
                candidates.append(cand)
            if not candidates:
                continue
            try:
                if romaji_to_kana(kana_to_romaji(reading)) != reading:
                    dropped_reading += 1
                    continue
            except LayoutError:
                dropped_reading += 1
                continue
            rows.append(f"{reading}\t{'/'.join(candidates)}")
            kept += 1
    ctx.writer.write("ja_skk.tsv", "\n".join(rows) + "\n")
    print(f"[..] ja_skk: kept {kept} readings, dropped {dropped_reading}")


def build_ja_en_jmdict(ctx: Ctx) -> None:
    """jmdict-simplified -> ja_en_jmdict.tsv: word, common flag, glosses.
    Written form = first kanji text (else first kana); 'common' is that
    form's flag (jmdict-simplified derives it from news/ichi/spec/gai
    priority tags, docs/06 §5.3)."""
    import json

    data = json.loads((ctx.raw / "jmdict-eng-3.6.2.json").read_text(encoding="utf-8"))
    rows = ["# word\tcommon\tglosses (JSON array; jmdict file order)"]
    for word in data["words"]:
        forms = word.get("kanji") or word.get("kana") or []
        if not forms:
            continue
        written = forms[0].get("text", "")
        if not written or "\t" in written:
            continue
        glosses = [
            g["text"]
            for sense in word.get("sense", [])
            for g in sense.get("gloss", [])
            if g.get("lang") == "eng" and g.get("text")
        ]
        if not glosses:
            continue
        common = "1" if forms[0].get("common") else "0"
        rows.append(f"{written}\t{common}\t{json.dumps(glosses, ensure_ascii=False)}")
    ctx.writer.write("ja_en_jmdict.tsv", "\n".join(rows) + "\n")


def build_es_en_freedict(ctx: Ctx) -> None:
    """FreeDict spa-eng.tei -> es_en_freedict.tsv: es headword, es Zipf
    (millis), en translations pre-sorted by en Zipf desc / lexicographic
    (docs/06 §5.4; wordfreq is a build-time dependency only)."""
    import unicodedata
    import xml.etree.ElementTree as ET

    from wordfreq import zipf_frequency

    def norm(text: str, lang: str) -> str:
        out = unicodedata.normalize("NFC", text).lower()
        return " ".join(out.split())

    tree = ET.parse(ctx.raw / "spa-eng.tei")
    root = tree.getroot()
    # Element.iter() has no {*} wildcard support; use the doc's namespace.
    ns = root.tag.partition("}")[0] + "}" if root.tag.startswith("{") else ""
    rows = ["# es\tzipf_es_millis\ten translations ('/'-joined, en-Zipf-desc order)"]
    seen: set[str] = set()
    for entry in root.iter(f"{ns}entry"):
        orth = entry.find(".//{*}form/{*}orth")
        if orth is None or not orth.text:
            continue
        es_word = norm(orth.text, "es")
        if not es_word or es_word in seen or "\t" in es_word or "/" in es_word:
            continue
        translations: list[str] = []
        for quote in entry.findall(".//{*}cit[@type='trans']/{*}quote"):
            if not quote.text:
                continue
            en = norm(quote.text, "en")
            if en and "/" not in en and "\t" not in en and en not in translations:
                translations.append(en)
        if not translations:
            continue
        translations.sort(key=lambda w: (-round(zipf_frequency(w, "en") * 1000), w))
        zipf_es = round(zipf_frequency(es_word, "es") * 1000)
        rows.append(f"{es_word}\t{zipf_es}\t{'/'.join(translations)}")
        seen.add(es_word)
    ctx.writer.write("es_en_freedict.tsv", "\n".join(rows) + "\n")


# ----------------------------------------------------------- zh_pinyin (M8)

_TONE_DIGIT = {"": "1", "ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "5"}


def pinyin_spelling(base: str) -> str:
    """The docs/07 §5 spelling of one toneless bopomofo base syllable
    (the cases in the ZH_PINYIN_* comment).  BuildError if no case applies."""
    if base in ZH_PINYIN_ZERO_INITIAL:
        return ZH_PINYIN_ZERO_INITIAL[base]
    if base in ZH_PINYIN_BARE_FINALS:
        return ZH_PINYIN_BARE_FINALS[base]
    initial, rest = base[:1], base[1:]
    if initial not in ZH_PINYIN_INITIALS:
        raise BuildError(f"{base!r}: no §5 spelling (not an initial, a bare final or a "
                         "listed zero-initial form)")
    letters = ZH_PINYIN_INITIALS[initial]
    if not rest:
        return letters + ("i" if initial in ZH_PINYIN_SIBILANTS else "")
    if rest == "ㄩㄥ" and initial in ZH_PINYIN_PALATALS:
        return letters + "iong"
    if rest in ZH_PINYIN_U_FINALS and initial in ZH_PINYIN_U_LETTER:
        return letters + ZH_PINYIN_U_LETTER[initial] + ZH_PINYIN_U_FINALS[rest]
    medial = rest[:1]
    allowed = (
        rest in ZH_PINYIN_AFTER_INITIAL
        and medial != "ㄩ"
        and (initial not in ZH_PINYIN_PALATALS or medial == "ㄧ")
        and (initial not in ZH_PINYIN_SIBILANTS or medial != "ㄧ")
    )
    if not allowed:
        raise BuildError(f"{base!r}: no §5 spelling for the final {rest!r} after {initial}")
    return letters + ZH_PINYIN_AFTER_INITIAL[rest]


def _split_tone(reading: str) -> tuple[str, str]:
    """ㄋㄧˇ -> (ㄋㄧ, ˇ); tone 1 has no mark.  A mark anywhere else is an error."""
    mark = reading[-1:] if reading[-1:] in TONE_MARKS else ""
    base = reading[: len(reading) - len(mark)]
    if not base or any(ch in TONE_MARKS for ch in base):
        raise BuildError(f"{reading!r}: a tone mark may only end a reading")
    return base, mark


def _zh_chars_readings(zh_chars_text: str) -> list[tuple[str, str]]:
    """(char, reading) rows of zh_chars.tsv text, file order."""
    rows: list[tuple[str, str]] = []
    for line in zh_chars_text.split("\n"):
        if not line or line.startswith("#"):
            continue
        char, reading, _freq = line.split("\t")
        rows.append((char, reading))
    return rows


def zh_pinyin_rows(zh_chars_text: str) -> list[tuple[str, str]]:
    """(base, spelling) for every toneless base syllable of zh_chars.tsv,
    in code point order of the base (= bopomofo order: ㄅㄆㄇㄈ…).

    Check (a): the spelling must be total over those bases and injective;
    otherwise BuildError naming every offending base."""
    bases: set[str] = set()
    problems: list[str] = []
    for _char, reading in _zh_chars_readings(zh_chars_text):
        try:
            bases.add(_split_tone(reading)[0])
        except BuildError as exc:
            problems.append(str(exc))
    rows: list[tuple[str, str]] = []
    for base in sorted(bases):
        try:
            rows.append((base, pinyin_spelling(base)))
        except BuildError as exc:
            problems.append(str(exc))
    if problems:
        raise BuildError("zh_pinyin spelling is not total: " + "; ".join(problems))
    by_spelling: dict[str, list[str]] = defaultdict(list)
    for base, spelling in rows:
        by_spelling[spelling].append(base)
    clashes = [f"{s!r} <- {' '.join(bs)}" for s, bs in by_spelling.items() if len(bs) > 1]
    if clashes:
        raise BuildError("zh_pinyin spelling is not injective: " + "; ".join(clashes))
    return rows


def zh_pinyin_text(rows: Sequence[tuple[str, str]]) -> str:
    lines = ["# bopomofo\tpinyin  (toneless base syllable -> Hanyu Pinyin, docs/07 §5; "
             "a unit appends the tone digit 1-5)"]
    lines += [f"{base}\t{spelling}" for base, spelling in rows]
    return "\n".join(lines) + "\n"


_CEDICT_LINE = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /")
_CEDICT_SYLLABLE = re.compile(r"([a-z:]+)([1-5])")


@dataclass(frozen=True)
class CedictPinyin:
    """What checks (b) and (c) read from cedict_ts.u8.

    syllables: every toneless syllable of every entry's pinyin, after
      lowercasing and u: -> v.  A syllable is a token with a tone digit
      (`[a-z:]+[1-5]`); toneless Latin letters (卡拉OK's `O K`) and
      punctuation tokens are not syllables.
    single: per single-character traditional headword, each entry as
      (normalized toneless spelling, tone digit or "" unless the entry is
      exactly one syllable, the raw pinyin field), file order.
    """

    syllables: frozenset[str]
    single: Mapping[str, tuple[tuple[str, str, str], ...]]


def _normalize_pinyin(token: str) -> str:
    return token.lower().replace("u:", "v")


def parse_cedict_pinyin(path: Path) -> CedictPinyin:
    syllables: set[str] = set()
    single: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _CEDICT_LINE.match(line)
        if line.startswith("#") or match is None:
            continue
        trad, _simp, pinyin = match.groups()
        tokens = [_normalize_pinyin(t) for t in pinyin.split()]
        for token in tokens:
            syllable = _CEDICT_SYLLABLE.fullmatch(token)
            if syllable:
                syllables.add(syllable.group(1))
        if len(trad) == 1:
            spelling = "".join(re.sub(r"[1-5]", "", t) for t in tokens)
            one = _CEDICT_SYLLABLE.fullmatch(tokens[0]) if len(tokens) == 1 else None
            single[trad].append((spelling, one.group(2) if one else "", pinyin))
    return CedictPinyin(
        syllables=frozenset(syllables),
        single={c: tuple(entries) for c, entries in single.items()},
    )


@dataclass(frozen=True)
class Disagreement:
    cls: str                 # "lexical" (a reading-source difference) | "other"
    char: str
    reading: str             # the libchewing reading
    rule: str                # its zh_pinyin unit (spelling + tone digit)
    cedict: tuple[str, ...]  # the raw pinyin of every single-char entry


@dataclass(frozen=True)
class CrossCheck:
    population: int
    agree: int
    tone_differs: int
    disagreements: tuple[Disagreement, ...]
    tone_examples: tuple[tuple[str, str, tuple[str, ...]], ...]  # (char, rule, cedict)

    @property
    def rate(self) -> float:
        return self.agree / self.population if self.population else 0.0


def cedict_cross_check(
    zh_chars_text: str, spelling: Mapping[str, str], cedict: CedictPinyin
) -> CrossCheck:
    """Check (c), docs/07 §5.  Population: characters with exactly one
    libchewing reading and at least one single-character CC-CEDICT entry
    (traditional headword).  A character agrees iff some entry's toneless
    normalized spelling equals the rule's.  An agreeing character none of
    whose entries also has the rule's tone counts as tone-differs.  A
    disagreement is "lexical" (the two sources record different syllables)
    iff some entry's spelling is the zh_pinyin spelling of another bopomofo
    syllable, else "other"."""
    readings: dict[str, list[str]] = {}
    for char, reading in _zh_chars_readings(zh_chars_text):
        seen = readings.setdefault(char, [])
        if reading not in seen:
            seen.append(reading)
    image = set(spelling.values())
    population = agree = tone_differs = 0
    disagreements: list[Disagreement] = []
    tone_examples: list[tuple[str, str, tuple[str, ...]]] = []
    for char, rs in readings.items():
        entries = cedict.single.get(char)
        if len(rs) != 1 or not entries:
            continue
        population += 1
        base, mark = _split_tone(rs[0])
        spelled, tone = spelling[base], _TONE_DIGIT[mark]
        raw = tuple(p for _s, _t, p in entries)
        if any(s == spelled for s, _t, _p in entries):
            agree += 1
            if not any(s == spelled and t == tone for s, t, _p in entries):
                tone_differs += 1
                tone_examples.append((char, spelled + tone, raw))
            continue
        cls = "lexical" if any(s in image for s, _t, _p in entries) else "other"
        disagreements.append(Disagreement(cls, char, rs[0], spelled + tone, raw))
    return CrossCheck(population, agree, tone_differs, tuple(disagreements), tuple(tone_examples))


def require_agreement(result: CrossCheck) -> None:
    if result.rate < ZH_PINYIN_MIN_AGREEMENT:
        raise BuildError(
            f"zh_pinyin CC-CEDICT agreement {result.rate:.2%} < "
            f"{ZH_PINYIN_MIN_AGREEMENT:.0%} ({result.agree}/{result.population})"
        )


def check_allowlist(rows: Sequence[tuple[str, str]], cedict: CedictPinyin) -> None:
    """Check (b): the spellings CC-CEDICT lacks are exactly the allowlist."""
    absent = {s for _b, s in rows if s not in cedict.syllables}
    missing = sorted(absent - set(ZH_PINYIN_ALLOWLIST))
    stale = sorted(set(ZH_PINYIN_ALLOWLIST) - absent)
    if missing:
        raise BuildError("zh_pinyin spellings absent from CC-CEDICT and not on the "
                         f"allowlist: {', '.join(missing)}")
    if stale:
        raise BuildError("zh_pinyin allowlist entries that are not (or no longer) "
                         f"absent from CC-CEDICT: {', '.join(stale)}")


def build_zh_pinyin(ctx: Ctx) -> None:
    """zh_pinyin.tsv: toneless bopomofo base -> Hanyu Pinyin (docs/07 §5),
    derived from the committed zh_chars.tsv.  Check (a) always runs; checks
    (b) and (c) run only against the v1.0-pinned CC-CEDICT raw snapshot."""
    zh_chars_text = (ctx.tables / "zh_chars.tsv").read_text(encoding="utf-8")
    rows = zh_pinyin_rows(zh_chars_text)
    ctx.writer.write("zh_pinyin.tsv", zh_pinyin_text(rows))
    print(f"[..] zh_pinyin: (a) {len(rows)} base syllables, total and injective")
    cedict_path = ctx.raw / "cedict_ts.u8"
    pin = RAW_PINS["cedict_ts.u8"]
    if not cedict_path.is_file() or sha256_file(cedict_path) != pin:
        why = "missing" if not cedict_path.is_file() else f"not the v1.0 pin {pin[:12]}…"
        print(f"[note] zh_pinyin: CC-CEDICT checks (b)-(c) skipped: raw cedict_ts.u8 is "
              f"{why}; the recorded result stands")
        return
    cedict = parse_cedict_pinyin(cedict_path)
    check_allowlist(rows, cedict)
    print(f"[..] zh_pinyin: (b) {len(ZH_PINYIN_ALLOWLIST)} spellings absent from "
          "CC-CEDICT, all allowlisted")
    result = cedict_cross_check(zh_chars_text, dict(rows), cedict)
    classes = defaultdict(int)
    for d in result.disagreements:
        classes[d.cls] += 1
    print(f"[..] zh_pinyin: (c) agreement {result.agree}/{result.population} = "
          f"{result.rate:.2%}; disagreements: {classes['lexical']} lexical, "
          f"{classes['other']} other; tone differs: {result.tone_differs}")
    require_agreement(result)


# ------------------------------------------------------------ Korean (M9)
# docs/07 §6.  Four tables, three targets and the group `ko`:
#   ko_dubeolsik   ko_dubeolsik.tsv                     pinned by §6 (no raw input)
#   ko_hanja       ko_hanja.tsv, ko_hanja_readings.tsv  libhangul hanja.txt
#   ko_en_kengdic  ko_en_kengdic.tsv                    kengdic + wordfreq (ko)

# Dubeolsik (KS X 5002), pinned by docs/07 §6, in the spec's listing order:
# the three letter rows, the shifted keys, the compound vowels, the compound
# finals.  Shifted keys are uppercase; a compound is its components' keys.
KO_DUBEOLSIK: list[tuple[str, str]] = [
    ("ㅂ", "q"), ("ㅈ", "w"), ("ㄷ", "e"), ("ㄱ", "r"), ("ㅅ", "t"),
    ("ㅛ", "y"), ("ㅕ", "u"), ("ㅑ", "i"), ("ㅐ", "o"), ("ㅔ", "p"),
    ("ㅁ", "a"), ("ㄴ", "s"), ("ㅇ", "d"), ("ㄹ", "f"), ("ㅎ", "g"),
    ("ㅗ", "h"), ("ㅓ", "j"), ("ㅏ", "k"), ("ㅣ", "l"),
    ("ㅋ", "z"), ("ㅌ", "x"), ("ㅊ", "c"), ("ㅍ", "v"), ("ㅠ", "b"), ("ㅜ", "n"), ("ㅡ", "m"),
    ("ㅃ", "Q"), ("ㅉ", "W"), ("ㄸ", "E"), ("ㄲ", "R"), ("ㅆ", "T"), ("ㅒ", "O"), ("ㅖ", "P"),
    ("ㅘ", "hk"), ("ㅙ", "ho"), ("ㅚ", "hl"), ("ㅝ", "nj"), ("ㅞ", "np"), ("ㅟ", "nl"), ("ㅢ", "ml"),
    ("ㄳ", "rt"), ("ㄵ", "sw"), ("ㄶ", "sg"), ("ㄺ", "fr"), ("ㄻ", "fa"), ("ㄼ", "fq"),
    ("ㄽ", "ft"), ("ㄾ", "fx"), ("ㄿ", "fv"), ("ㅀ", "fg"), ("ㅄ", "qt"),
]
KO_DUBEOLSIK_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyzQWERTOP")  # docs/07 §4
KO_COMPAT_JAMO = tuple(chr(cp) for cp in range(0x3131, 0x3164))  # the 51 modern ones
KO_DUBEOLSIK_NOTE = "(layout pinned by docs/07-extensions-spec.md §6, not derived from raw data)"
KO_HANJA_NOTE = "(single-character entries of libhangul hanja.txt, file order; docs/07 §6)"
KO_HANJA_READINGS_NOTE = (
    "(the docs/07 §6 reading choice baked from hanja.txt: primary readings, then the "
    "word readings that differ from them)"
)
KO_KENGDIC_NOTE = "(Zipf(ko) x100 baked with wordfreq==3.1.1 get_frequency_dict('ko', 'best'))"
KO_RETRIEVED = "2026-09-23"

_HANGUL_SYLLABLE = re.compile(r"[가-힣]")
_HANGUL_WORD = re.compile(r"[가-힣]+")
# Characters str.splitlines() ends a line at: none may occur inside a table
# field (keypath.tables reads with splitlines), and no tab either.
_LINE_BREAKS = frozenset("\n\r\x0b\x0c\x1c\x1d\x1e\x85  ")


def _tsv_row(*fields: str) -> str:
    for value in fields:
        if "\t" in value or any(ch in _LINE_BREAKS for ch in value):
            raise BuildError(f"table field {value!r} contains a tab or a line break")
    return "\t".join(fields)


def check_ko_dubeolsik(rows: Sequence[tuple[str, str]]) -> None:
    """The §6 map covers exactly the 51 modern compatibility jamo
    (U+3131-U+3163), types each on the §4 alphabet, and gives no two the
    same keys.  BuildError otherwise."""
    jamo = [j for j, _k in rows]
    if sorted(jamo) != list(KO_COMPAT_JAMO):
        raise BuildError("ko_dubeolsik rows are not exactly the 51 compatibility jamo "
                         "U+3131-U+3163 (each once)")
    for j, keys in rows:
        if not keys or not set(keys) <= KO_DUBEOLSIK_ALPHABET:
            raise BuildError(f"ko_dubeolsik: {j} = {keys!r} is outside the §4 alphabet")
    seen: dict[str, str] = {}
    for j, keys in rows:
        if keys in seen:
            raise BuildError(f"ko_dubeolsik: {seen[keys]} and {j} have the same keys {keys!r}")
        seen[keys] = j


def ko_dubeolsik_text() -> str:
    lines = ["# jamo\tkeys  (Dubeolsik KS X 5002, docs/07 §6; shifted keys uppercase, "
             "compounds are two keys)"]
    lines += [_tsv_row(j, k) for j, k in KO_DUBEOLSIK]
    return "\n".join(lines) + "\n"


def build_ko_dubeolsik(ctx: Ctx) -> None:
    """ko_dubeolsik.tsv: the pinned §6 key map (no raw input)."""
    check_ko_dubeolsik(KO_DUBEOLSIK)
    ctx.writer.write("ko_dubeolsik.tsv", ko_dubeolsik_text())
    print(f"[..] ko_dubeolsik: {len(KO_DUBEOLSIK)} jamo")


HanjaRow = tuple[str, str, str]  # (hangul, hanja, gloss)


def parse_hanja_txt(text: str) -> list[HanjaRow]:
    """hanja.txt rows `hangul:hanja:gloss` in file order (docs/07 §6):
    '#' comments and blank lines are skipped; a row that does not split on
    ':' into exactly three fields is a BuildError naming its line.  No field
    is normalized (the pinned file is NFC in every single-character entry)."""
    rows: list[HanjaRow] = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line or line.startswith("#"):
            continue
        fields = line.split(":")
        if len(fields) != 3:
            raise BuildError(f"hanja.txt line {number}: {len(fields)} ':'-fields, not 3: {line!r}")
        rows.append((fields[0], fields[1], fields[2]))
    return rows


def hanja_single_entries(rows: Sequence[HanjaRow]) -> list[HanjaRow]:
    """The single-character entries, file order: one hanja character under
    one precomposed hangul syllable (a key with jamo or anything else is
    not a syllable, so never a candidate list)."""
    return [
        (hangul, hanja, gloss)
        for hangul, hanja, gloss in rows
        if len(hanja) == 1 and _HANGUL_SYLLABLE.fullmatch(hangul)
    ]


def _hanja_candidates(rows: Sequence[HanjaRow]) -> tuple[
    dict[str, list[str]], dict[tuple[str, str], int]
]:
    """(syllable -> candidates in file order, (syllable, hanja) -> the row
    number of that single-character entry)."""
    candidates: dict[str, list[str]] = defaultdict(list)
    position: dict[tuple[str, str], int] = {}
    for i, (hangul, hanja, _gloss) in enumerate(rows):
        if len(hanja) == 1 and _HANGUL_SYLLABLE.fullmatch(hangul):
            if (hangul, hanja) in position:
                raise BuildError(f"hanja.txt lists {hanja} under {hangul} twice")
            position[(hangul, hanja)] = i
            candidates[hangul].append(hanja)
    return candidates, position


def _multi_character(rows: Sequence[HanjaRow]) -> Iterator[HanjaRow]:
    """The multi-character entries whose hangul has the hanja's length."""
    for hangul, hanja, gloss in rows:
        if len(hanja) >= 2 and len(hangul) == len(hanja):
            yield hangul, hanja, gloss


def hanja_primary_readings(rows: Sequence[HanjaRow]) -> dict[str, str]:
    """Each hanja with a single-character entry -> its §6 primary reading:
    the syllable s maximizing the number of multi-character entries with
    len(hangul) = len(hanja) in which the character is aligned with s (an
    entry counts once per (character, syllable) pair it aligns); ties ->
    lowest candidate index -> first in file.  Keys in the file order of each
    character's first single-character entry."""
    candidates, position = _hanja_candidates(rows)
    count: dict[tuple[str, str], int] = defaultdict(int)
    for hangul, hanja, _gloss in _multi_character(rows):
        for pair in set(zip(hangul, hanja)):
            count[pair] += 1
    syllables: dict[str, list[str]] = {}
    for (syllable, char), _i in sorted(position.items(), key=lambda item: item[1]):
        syllables.setdefault(char, []).append(syllable)
    return {
        char: min(
            options,
            key=lambda s: (-count[(s, char)], candidates[s].index(char), position[(s, char)]),
        )
        for char, options in syllables.items()
    }


def hanja_word_readings(rows: Sequence[HanjaRow]) -> dict[str, str]:
    """Every multi-character word -> the hangul of its first *aligned*
    hanja.txt entry in file order (docs/07 §6): len(hangul) = len(hanja)
    and each character a single-character candidate under its syllable.
    One-character words are not here: they take the primary reading."""
    _candidates, position = _hanja_candidates(rows)
    words: dict[str, str] = {}
    for hangul, hanja, _gloss in _multi_character(rows):
        if hanja not in words and all(pair in position for pair in zip(hangul, hanja)):
            words[hanja] = hangul
    return words


def ko_hanja_readings_rows(rows: Sequence[HanjaRow]) -> list[tuple[str, str]]:
    """The baked reading table: every primary reading (first single-entry
    order), then the word readings, in file order of the entry that gives
    them, that differ from their characters' primary readings — a word
    missing here reads as that composition, which is then the §6 answer."""
    primary = hanja_primary_readings(rows)
    out = list(primary.items())
    for word, hangul in hanja_word_readings(rows).items():
        if hangul != "".join(primary[char] for char in word):
            out.append((word, hangul))
    return out


def ko_hanja_text(singles: Sequence[HanjaRow]) -> str:
    lines = ["# hangul\thanja\tgloss  (single-character entries of libhangul hanja.txt, "
             "file order = candidate order; docs/07 §6)"]
    lines += [_tsv_row(hangul, hanja, gloss) for hangul, hanja, gloss in singles]
    return "\n".join(lines) + "\n"


def ko_hanja_readings_text(rows: Sequence[tuple[str, str]]) -> str:
    lines = ["# hanja\thangul  (docs/07 §6 reading choice: one-character rows are primary "
             "readings; longer rows are word readings that differ from their characters' "
             "primary readings)"]
    lines += [_tsv_row(hanja, hangul) for hanja, hangul in rows]
    return "\n".join(lines) + "\n"


def build_ko_hanja(ctx: Ctx) -> None:
    """ko_hanja.tsv and ko_hanja_readings.tsv from the pinned hanja.txt."""
    rows = parse_hanja_txt((ctx.raw / "hanja.txt").read_text(encoding="utf-8"))
    singles = hanja_single_entries(rows)
    readings = ko_hanja_readings_rows(rows)
    ctx.writer.write("ko_hanja.tsv", ko_hanja_text(singles))
    ctx.writer.write("ko_hanja_readings.tsv", ko_hanja_readings_text(readings))
    primary = sum(1 for hanja, _h in readings if len(hanja) == 1)
    print(f"[..] ko_hanja: {len(rows)} hanja.txt rows, {len(singles)} single-character "
          f"entries under {len({h for h, _c, _g in singles})} syllables; {primary} primary "
          f"readings, {len(readings) - primary} word readings kept of "
          f"{len(hanja_word_readings(rows))} aligned words")


KENGDIC_HEADER = "id\tsurface\thanja\tgloss\tlevel\tcreated\tsource"
_ARTICLES = ("a ", "an ", "the ")


@dataclass(frozen=True)
class KengdicEntry:
    surface: str
    zipf: int                    # Zipf(ko) in hundredths
    firsts: tuple[int, ...]      # indices of glosses that are some raw row's first piece
    glosses: tuple[str, ...]     # the merged ko->en list


def parse_kengdic(text: str) -> list[tuple[int, str, str]]:
    """kengdic.tsv rows as (id, surface, gloss), file order.  The file is
    split on tabs only (never CSV-quoted: some glosses contain '"'); the
    header must be exactly KENGDIC_HEADER and every row has 7 fields."""
    lines = text.split("\n")
    if lines[0] != KENGDIC_HEADER:
        raise BuildError(f"kengdic.tsv header is {lines[0]!r}, not {KENGDIC_HEADER!r}")
    rows: list[tuple[int, str, str]] = []
    for number, line in enumerate(lines[1:], 2):
        if not line:
            continue
        fields = line.split("\t")
        if len(fields) != 7:
            raise BuildError(f"kengdic.tsv line {number}: {len(fields)} fields, not 7")
        rows.append((int(fields[0]), fields[1], fields[3]))
    return rows


def split_kengdic_gloss(gloss: str) -> list[str]:
    """Split on ',' and ';' at parenthesis depth 0 (docs/07 §6); a stray ')'
    never takes the depth below 0."""
    pieces: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in gloss:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch in ",;" and depth == 0:
            pieces.append("".join(current))
            current = []
        else:
            current.append(ch)
    pieces.append("".join(current))
    return pieces


def clean_kengdic_piece(piece: str) -> str:
    """en-normalize (06 §5.5), strip, then drop at most one leading 'a ',
    'an ' or 'the ' (kengdic-specific; a leading 'to ' stays)."""
    from keypath.normalize import normalize

    out = normalize(piece, "en").strip()
    for article in _ARTICLES:
        if out.startswith(article):
            return out[len(article):]
    return out


def _zipf_unrounded(word: str, freqs: Mapping[str, float]) -> float:
    if word in freqs:
        return 9 + math.log10(freqs[word])
    if word.endswith("하다") and len(word) > 2:
        return _zipf_unrounded(word[:-2], freqs)
    if word.endswith("다") and len(word) > 1:
        return _zipf_unrounded(word[:-1], freqs)
    return 0.0


def ko_zipf(word: str, freqs: Mapping[str, float]) -> float:
    """Zipf(ko) per docs/07 §6, rounded to 2 decimals: 9 + log10(F[w]) if w
    is in F (exact lookup, no tokenizer); else Zipf(X) for w = X+하다 with X
    non-empty; else Zipf(X) for w = X+다 with X non-empty; else 0."""
    return float(ko_zipf_hundredths(word, freqs)) / 100


def ko_zipf_hundredths(word: str, freqs: Mapping[str, float]) -> int:
    """Zipf(ko) rounded to 2 decimals (the float's exact decimal value, half
    to even — Python's round(z, 2)), as an integer number of hundredths."""
    exact = Decimal(_zipf_unrounded(word, freqs))
    return int(exact.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN) * 100)


def kengdic_kept_rows(rows: Sequence[tuple[int, str, str]]) -> int:
    """How many raw rows pass the §6 row filter."""
    return sum(1 for _i, surface, gloss in rows if _kengdic_keeps(surface, gloss))


def _kengdic_keeps(surface: str, gloss: str) -> bool:
    return bool(gloss) and _HANGUL_WORD.fullmatch(unicodedata.normalize("NFC", surface)) is not None


def kengdic_entries(
    rows: Sequence[tuple[int, str, str]], freqs: Mapping[str, float]
) -> list[KengdicEntry]:
    """docs/07 §6: keep a row iff its NFC surface fully matches ^[가-힣]+$
    and its gloss is non-empty; merge a surface's rows in ascending id
    order; split, clean, drop empties, dedupe keeping the first.  A surface
    whose merged list is empty is dropped.  Entries in the order surfaces
    first appear in ascending id order."""
    merged: dict[str, list[str]] = {}
    firsts: dict[str, set[str]] = defaultdict(set)
    for _id, surface, gloss in sorted(rows, key=lambda row: row[0]):
        if not _kengdic_keeps(surface, gloss):
            continue
        surface = unicodedata.normalize("NFC", surface)
        pieces = [p for p in (clean_kengdic_piece(x) for x in split_kengdic_gloss(gloss)) if p]
        glosses = merged.setdefault(surface, [])
        if pieces:
            firsts[surface].add(pieces[0])
        for piece in pieces:
            if piece not in glosses:
                glosses.append(piece)
    return [
        KengdicEntry(
            surface=surface,
            zipf=ko_zipf_hundredths(surface, freqs),
            firsts=tuple(i for i, g in enumerate(glosses) if g in firsts[surface]),
            glosses=tuple(glosses),
        )
        for surface, glosses in merged.items()
        if glosses
    ]


def ko_en_kengdic_text(entries: Sequence[KengdicEntry]) -> str:
    lines = ["# surface\tzipf_ko_x100\tfirst_pieces\tglosses...  (kengdic, docs/07 §6: rows "
             "merged in ascending id; first_pieces = indices of glosses that are some raw "
             "row's first piece; one tab-separated gloss per column)"]
    lines += [
        _tsv_row(e.surface, str(e.zipf), ",".join(map(str, e.firsts)), *e.glosses)
        for e in entries
    ]
    return "\n".join(lines) + "\n"


def build_ko_en_kengdic(ctx: Ctx) -> None:
    """ko_en_kengdic.tsv from the pinned kengdic.tsv; Zipf(ko) by exact
    lookup in wordfreq's 'best' ko list (never zipf_frequency(…, 'ko'),
    which needs MeCab)."""
    from wordfreq import get_frequency_dict

    rows = parse_kengdic((ctx.raw / "kengdic.tsv").read_text(encoding="utf-8"))
    entries = kengdic_entries(rows, get_frequency_dict("ko", "best"))
    ctx.writer.write("ko_en_kengdic.tsv", ko_en_kengdic_text(entries))
    print(f"[..] ko_en_kengdic: {len(rows)} kengdic rows, {kengdic_kept_rows(rows)} kept, "
          f"{len(entries)} surfaces ({sum(1 for e in entries if e.zipf == 0)} with Zipf 0)")


def _ko_hanja_source(ctx: Ctx) -> str:
    return (
        "## Source: libhangul hanja.txt (hangul -> hanja candidates, glosses)\n"
        "\n"
        "- url: https://raw.githubusercontent.com/libhangul/libhangul/"
        "5094421d9586294b2aad09924b9a54e2e6060f06/data/hanja/hanja.txt\n"
        "- commit: 5094421d9586294b2aad09924b9a54e2e6060f06\n"
        f"- retrieved: {KO_RETRIEVED}\n"
        "- license: BSD-3-Clause\n"
        f"- raw sha256 (hanja.txt): {RAW_PINS['hanja.txt']}\n"
    )


def _ko_kengdic_source(ctx: Ctx) -> str:
    return (
        "## Source: kengdic (ko↔en lexicon)\n"
        "\n"
        "- url: https://raw.githubusercontent.com/garfieldnate/kengdic/"
        "793de2369c9a98b944154eb4695d26854d2de59b/kengdic.tsv\n"
        "- commit: 793de2369c9a98b944154eb4695d26854d2de59b\n"
        f"- retrieved: {KO_RETRIEVED}\n"
        "- license: LGPL-2.0-or-later\n"
        f"- raw sha256 (kengdic.tsv): {RAW_PINS['kengdic.tsv']}\n"
        "- ordering: wordfreq==3.1.1 get_frequency_dict('ko', 'best'), exact lookup, "
        "Zipf baked at build\n"
    )


# ------------------------------------------------------------ Russian (M10)
# docs/07 §7.  Two tables, two targets and the group `ru`:
#   ru_jcuken       ru_jcuken.tsv       pinned by §7 (no raw input)
#   ru_en_freedict  ru_en_freedict.tsv  FreeDict rus-eng 2025.11.23 + wordfreq

# ЙЦУКЕН (Windows "Russian", KLID 00000419, on US key positions), pinned by
# docs/07 §7, in the spec's listing order: the three letter rows, then ё.
RU_JCUKEN: list[tuple[str, str]] = [
    ("й", "q"), ("ц", "w"), ("у", "e"), ("к", "r"), ("е", "t"), ("н", "y"),
    ("г", "u"), ("ш", "i"), ("щ", "o"), ("з", "p"), ("х", "["), ("ъ", "]"),
    ("ф", "a"), ("ы", "s"), ("в", "d"), ("а", "f"), ("п", "g"), ("р", "h"),
    ("о", "j"), ("л", "k"), ("д", "l"), ("ж", ";"), ("э", "'"),
    ("я", "z"), ("ч", "x"), ("с", "c"), ("м", "v"), ("и", "b"), ("т", "n"),
    ("ь", "m"), ("б", ","), ("ю", "."), ("ё", "`"),
]
RU_JCUKEN_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz[];',.`")  # docs/07 §4
RU_LETTERS = tuple(chr(cp) for cp in range(0x0430, 0x0450)) + ("ё",)  # а-я, then ё
RU_JCUKEN_NOTE = (
    "(layout pinned by docs/07-extensions-spec.md §7 (Windows Russian KLID 00000419), "
    "not derived from raw data)"
)
RU_EN_FREEDICT_NOTE = (
    "(Zipf(ru) millis and the ru→en order baked with wordfreq==3.1.1; the en→ru "
    "order is derived at load)"
)
RU_RETRIEVED = "2026-09-23"
RUS_ENG_RELEASE = "2025.11.23"
RUS_ENG_URL = (
    "https://download.freedict.org/dictionaries/rus-eng/2025.11.23/"
    "freedict-rus-eng-2025.11.23.src.tar.xz"
)
RUS_ENG_TARBALL_SHA512 = (
    "9adf7a5eda27ccfa3e496b86b2fd575fc0e4af7ac5626a219d44e4ebfd56280d"
    "eaf67cefd995ab04e9d7ef415e88f8cf0f9cae3252da6221376fd6d0c39012ba"
)
RUS_ENG_TARBALL_SHA256 = "9ab8e1a00c463f631e510899d20d26738b11af7b8cdddf8e44a396ba8349bfd5"

# §7 headwords: the whole NFC orth is lowercase Russian letters (ё is
# outside а-я); capitalized proper nouns, hyphenated and multiword entries
# fail, and ё is never folded to е.
_RU_HEADWORD = re.compile(r"[а-яё]+")
# Escaped HTML/wiki tags inside a quote's text (`&lt;u&gt;Au&lt;/u&gt;gust`,
# <i>, <sup>, <small>, <nowiki>, a stray comment): §7's "markup removed".
_MARKUP_TAG = re.compile(r"<[^<>]*>")
# The Unicode Cyrillic blocks, as fixed code point ranges (not
# unicodedata.name(): Python 3.11 and 3.12 ship different Unicode versions,
# and Cyrillic Extended-D is new in 15.0).
RU_CYRILLIC_RANGES: tuple[tuple[int, int], ...] = (
    (0x0400, 0x04FF),    # Cyrillic
    (0x0500, 0x052F),    # Cyrillic Supplement
    (0x1C80, 0x1C8F),    # Cyrillic Extended-C
    (0x2DE0, 0x2DFF),    # Cyrillic Extended-A
    (0xA640, 0xA69F),    # Cyrillic Extended-B
    (0x1E030, 0x1E08F),  # Cyrillic Extended-D
)


def check_ru_jcuken(rows: Sequence[tuple[str, str]]) -> None:
    """The §7 map covers exactly the 33 letters а-я and ё, types each with
    one key of the §4 alphabet, and gives no two the same key.  BuildError
    otherwise."""
    letters = [letter for letter, _k in rows]
    if sorted(letters) != sorted(RU_LETTERS):
        raise BuildError("ru_jcuken rows are not exactly the 33 letters а-я and ё (each once)")
    for letter, key in rows:
        if len(key) != 1 or key not in RU_JCUKEN_ALPHABET:
            raise BuildError(f"ru_jcuken: {letter} = {key!r} is outside the §4 alphabet "
                             "(one unshifted key)")
    seen: dict[str, str] = {}
    for letter, key in rows:
        if key in seen:
            raise BuildError(f"ru_jcuken: {seen[key]} and {letter} have the same key {key!r}")
        seen[key] = letter


def ru_jcuken_text() -> str:
    lines = ["# letter\tkey  (ЙЦУКЕН, Windows Russian KLID 00000419 on US key positions, "
             "docs/07 §7)"]
    lines += [_tsv_row(letter, key) for letter, key in RU_JCUKEN]
    return "\n".join(lines) + "\n"


def build_ru_jcuken(ctx: Ctx) -> None:
    """ru_jcuken.tsv: the pinned §7 key map (no raw input)."""
    check_ru_jcuken(RU_JCUKEN)
    ctx.writer.write("ru_jcuken.tsv", ru_jcuken_text())
    print(f"[..] ru_jcuken: {len(RU_JCUKEN)} letters")


def parse_rus_eng_tei(data: bytes, name: str = "rus-eng.tei") -> list[tuple[str, list[str]]]:
    """(form/orth text, [cit[@type='trans']/quote texts]) per TEI `entry`, in
    document order.  Text is the element's whole text content (XML markup
    inside it removed); nothing is normalized here.  An entry without
    exactly one form/orth is a BuildError naming it (1-based) and the file
    (`name`; M17 reads ell-eng.tei with the same parse, docs/10 §7.3)."""
    import xml.etree.ElementTree as ET

    root = ET.fromstring(data)
    ns = root.tag.partition("}")[0] + "}" if root.tag.startswith("{") else ""
    out: list[tuple[str, list[str]]] = []
    for number, entry in enumerate(root.iter(f"{ns}entry"), 1):
        orths = entry.findall(f"{ns}form/{ns}orth")
        if len(orths) != 1:
            raise BuildError(f"{name} entry {number}: {len(orths)} form/orth elements, not 1")
        quotes = [
            "".join(quote.itertext())
            for cit in entry.iter(f"{ns}cit")
            if cit.get("type") == "trans"
            for quote in cit.findall(f"{ns}quote")
        ]
        out.append(("".join(orths[0].itertext()), quotes))
    return out


def contains_cyrillic(text: str) -> bool:
    return any(lo <= ord(ch) <= hi for ch in text for lo, hi in RU_CYRILLIC_RANGES)


def keeps_rus_eng_headword(orth: str) -> bool:
    """§7: keep an entry iff its NFC form/orth fully matches ^[а-яё]+$."""
    return _RU_HEADWORD.fullmatch(unicodedata.normalize("NFC", orth)) is not None


def clean_rus_eng_translation(text: str) -> str | None:
    """One §7 translation: escaped markup tags removed, en-normalized (06
    §5.5: NFC, lowercase, runs of spaces collapsed), then the spaces a
    removed tag can leave at either end trimmed (`kilt <small> </small>`).
    None (dropped) if the result is empty or contains Cyrillic, '/' or a
    tab."""
    from keypath.normalize import normalize

    out = normalize(_MARKUP_TAG.sub("", text), "en").strip(" ")
    if not out or contains_cyrillic(out) or "/" in out or "\t" in out:
        return None
    return out


def rus_eng_lexicon(
    entries: Sequence[tuple[str, Sequence[str]]],
    keeps: Callable[[str], bool] = keeps_rus_eng_headword,
    clean_translation: Callable[[str], str | None] = clean_rus_eng_translation,
) -> dict[str, list[str]]:
    """§7: the kept entries' cleaned translations, entries sharing a (NFC)
    headword merged in file order, duplicates removed keeping the first;
    headwords left with none are dropped.  Headwords in the order they
    first appear.  `keeps` and `clean_translation` are §7's rus-eng rules
    unless given (M17's ell-eng passes its own, docs/10 §7.3)."""
    merged: dict[str, list[str]] = {}
    for orth, quotes in entries:
        if not keeps(orth):
            continue
        bucket = merged.setdefault(unicodedata.normalize("NFC", orth), [])
        for quote in quotes:
            clean = clean_translation(quote)
            if clean is not None and clean not in bucket:
                bucket.append(clean)
    return {word: translations for word, translations in merged.items() if translations}


def rus_eng_stats(
    entries: Sequence[tuple[str, Sequence[str]]],
    keeps: Callable[[str], bool] = keeps_rus_eng_headword,
    clean_translation: Callable[[str], str | None] = clean_rus_eng_translation,
) -> dict[str, int]:
    """Counts recorded in DECISIONS.md: TEI entries, entries passing the
    headword filter, distinct headwords, and headwords with translations
    (under §7's rus-eng rules unless others are given, as rus_eng_lexicon)."""
    kept = [unicodedata.normalize("NFC", o) for o, _q in entries if keeps(o)]
    return {
        "entries": len(entries),
        "kept_entries": len(kept),
        "headwords": len(set(kept)),
        "with_translations": len(rus_eng_lexicon(entries, keeps, clean_translation)),
    }


def en_zipf_millis(word: str) -> int:
    """wordfreq 3.1.1 Zipf(en) in thousandths, as es_en_freedict bakes it."""
    from wordfreq import zipf_frequency

    return round(zipf_frequency(word, "en") * 1000)


def ru_zipf_millis(word: str) -> int:
    """wordfreq 3.1.1 Zipf(ru) in thousandths (Russian needs no extras)."""
    from wordfreq import zipf_frequency

    return round(zipf_frequency(word, "ru") * 1000)


RuEnRow = tuple[str, int, tuple[str, ...]]  # (headword, Zipf(ru) millis, ru→en list)


def ru_en_freedict_rows(
    lexicon: Mapping[str, Sequence[str]],
    en_zipf: Callable[[str], int],
    ru_zipf: Callable[[str], int],
) -> list[RuEnRow]:
    """One row per headword (lexicon order): its Zipf(ru) and its ru→en
    list ordered by en Zipf desc, tie lexicographic (docs/07 §7, as
    es_en_freedict)."""
    return [
        (word, ru_zipf(word), tuple(sorted(translations, key=lambda t: (-en_zipf(t), t))))
        for word, translations in lexicon.items()
    ]


def ru_en_freedict_text(rows: Sequence[RuEnRow]) -> str:
    lines = ["# ru\tzipf_ru_millis\ten translations ('/'-joined; FreeDict rus-eng "
             f"{RUS_ENG_RELEASE}, docs/07 §7: en Zipf desc, tie lexicographic)"]
    lines += [_tsv_row(word, str(zipf), "/".join(translations)) for word, zipf, translations in rows]
    return "\n".join(lines) + "\n"


def build_ru_en_freedict(ctx: Ctx) -> None:
    """ru_en_freedict.tsv from the pinned rus-eng.tei (docs/07 §7)."""
    entries = parse_rus_eng_tei((ctx.raw / "rus-eng.tei").read_bytes())
    lexicon = rus_eng_lexicon(entries)
    rows = ru_en_freedict_rows(lexicon, en_zipf_millis, ru_zipf_millis)
    ctx.writer.write("ru_en_freedict.tsv", ru_en_freedict_text(rows))
    stats = rus_eng_stats(entries)
    print(f"[..] ru_en_freedict: {stats['entries']} TEI entries, {stats['kept_entries']} kept "
          f"over {stats['headwords']} headwords, {stats['with_translations']} with translations "
          f"({sum(len(t) for _w, _z, t in rows)} translations; "
          f"{sum(1 for _w, z, _t in rows if z == 0)} headwords with Zipf(ru) 0)")


def _ru_freedict_source(ctx: Ctx | None) -> str:
    return (
        "## Source: FreeDict rus-eng (ru↔en; en→ru derived as reverse index)\n"
        "\n"
        f"- url: {RUS_ENG_URL}\n"
        f"- release: {RUS_ENG_RELEASE} (TEI source; WikDict, from Wiktionary via DBnary)\n"
        f"- retrieved: {RU_RETRIEVED}\n"
        "- license: CC BY-SA 3.0\n"
        f"- tarball sha512 (as published in freedict-database.json): {RUS_ENG_TARBALL_SHA512}\n"
        f"- tarball sha256: {RUS_ENG_TARBALL_SHA256}\n"
        f"- raw sha256 (rus-eng.tei): {RAW_PINS['rus-eng.tei']}\n"
        "- ordering: wordfreq==3.1.1 zipf_frequency, en for the ru→en order and ru for the "
        "en→ru order, Zipf baked at build\n"
    )


# ------------------------------------------------------------ Cangjie (M13)
# docs/10 §4.1, §9.1-§9.3.  One target, `zh_cangjie`: tables/zh_cangjie.tsv,
# the pinned Unihan kCangjie field lines over the committed zh_chars.tsv.
# Quick (§4.2) has no table (its lists are a group-by of these rows), so the
# fingerprint of its lists is asserted here too, before the table is written.

UNIHAN_RELEASE = "18.0.0"
UNIHAN_URL = "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
UNIHAN_ZIP_SIZE = 8_340_649
UNIHAN_ZIP_SHA256 = "4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e"
UNIHAN_FALLBACK_URL = "https://www.unicode.org/Public/17.0.0/ucd/Unihan.zip"
UNIHAN_FALLBACK_SHA256 = "f7a48b2b545acfaa77b2d607ae28747404ce02baefee16396c5d2d7a8ef34b5e"
UNICODE_LICENSE_URL = "https://www.unicode.org/license.txt"
# The Unicode License V3 notice text as fetched on 2026-09-27 (docs/10 §9.2),
# quoted verbatim in tables/LICENSES.md.
UNICODE_LICENSE_V3_SHA256 = "e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96"
ZH_CANGJIE_NOTE = (
    "(Unihan 18.0.0 kCangjie, lowercased, for each zh_chars.tsv character that has one; "
    "docs/10 §4.1 order: derived_freq desc, then code point)"
)

_UNIHAN_LINE = re.compile(r"U\+([0-9A-F]{4,6})\t([A-Za-z0-9_]+)\t([^\t\r]*)")
_CANGJIE_CODE = re.compile(r"[A-Y]{1,5}")  # a domain code, as Unihan writes it
_BOPOMOFO_BLOCK = range(0x3100, 0x3130)

# The §4.1 builder assertions, as measured facts (zh_cangjie_facts): the
# build fails unless every one holds.  The two fingerprints are docs/10 §1.7's
# (map -> (size, sha256)), serialized as tests/golden_fingerprint.py does.
ZH_CANGJIE_FACTS: dict[str, object] = {
    "rows": 18_687,
    "codes": 17_758,
    "largest sets": {"ykhaf": "鵁鷟鳼鸆鴍鵺"},
    "uncovered": 78,
    "uncovered bopomofo letters": 37,
    "uncovered supplementary-plane characters": 40,
    "uncovered others": "〇",
    "uncovered with derived_freq > 3": 0,
    "rows out of order": 0,
    "zh_cangjie.candidates_by_code": (
        17_758, "815a2051263015a06648604dff7778332d1a8bafd20cdf279e5562e21e5fd803"),
    "zh_quick.candidates_by_code": (
        646, "da401ee71a28d48883af45fbd7faba1533580e88a0615ac1c1498af8955f2702"),
}


def parse_unihan_field(text: str, field: str) -> dict[str, str]:
    """An extracted Unihan field file (docs/10 §9.1: its data lines only,
    each LF-terminated) -> {character: value}, in file order.  BuildError on
    any other line (a header comment, another field, a missing final LF) or a
    character listed twice."""
    lines = text.split("\n")
    if lines[-1] != "":
        raise BuildError(f"the {field} lines do not end with a newline")
    values: dict[str, str] = {}
    for number, line in enumerate(lines[:-1], 1):
        match = _UNIHAN_LINE.fullmatch(line)
        if match is None or match.group(2) != field:
            raise BuildError(f"{field} line {number} is not a {field} data line: {line!r}")
        char = chr(int(match.group(1), 16))
        if char in values:
            raise BuildError(f"{field} line {number}: U+{match.group(1)} is listed twice")
        values[char] = match.group(3)
    return values


def require_single_valued(values: Mapping[str, str], field: str) -> None:
    """§4.1/§4.4: every value is one token (Unihan separates multiple values
    by spaces).  BuildError naming the first few that are not."""
    multi = [f"U+{ord(c):04X} {v!r}" for c, v in values.items() if not v or " " in v]
    if multi:
        raise BuildError(f"{field} is not single-valued: {len(multi)} values, e.g. "
                         + ", ".join(multi[:5]))


def zh_chars_freqs(zh_chars_text: str) -> dict[str, int]:
    """Each zh_chars.tsv character -> its derived_freq, in first-row order.
    BuildError unless derived_freq is single-valued per character (a
    character has one row per reading, 06 §5.1)."""
    freqs: dict[str, int] = {}
    problems: list[str] = []
    for line in zh_chars_text.split("\n"):
        if not line or line.startswith("#"):
            continue
        char, _reading, freq_s = line.split("\t")
        freq = int(freq_s)
        if freqs.setdefault(char, freq) != freq:
            problems.append(f"{char} ({freqs[char]} and {freq})")
    if problems:
        raise BuildError("derived_freq is not single-valued per character: "
                         + ", ".join(problems[:5]))
    return freqs


def zh_cangjie_rows(freqs: Mapping[str, int], cangjie: Mapping[str, str]) -> list[tuple[str, str]]:
    """(character, code lowercased) for every character of `freqs` (the
    zh_chars.tsv domain; no NFC filter, so the compatibility ideographs stay)
    that has a kCangjie value, in the global zh candidate order of 06 §5.1:
    derived_freq desc, then code point.  BuildError naming every domain code
    outside ^[A-Y]{1,5}$ (codes of characters outside the domain are not
    checked: they never reach the table)."""
    bad = [f"U+{ord(c):04X} {cangjie[c]!r}" for c in freqs
           if c in cangjie and not _CANGJIE_CODE.fullmatch(cangjie[c])]
    if bad:
        raise BuildError("kCangjie codes outside ^[A-Y]{1,5}$: " + ", ".join(bad[:5]))
    chars = sorted((c for c in freqs if c in cangjie), key=lambda c: (-freqs[c], ord(c)))
    return [(c, cangjie[c].lower()) for c in chars]


def group_candidates(
    rows: Sequence[tuple[str, str]], key: Callable[[str], str] = lambda code: code
) -> dict[str, tuple[str, ...]]:
    """The stable group-by of (character, code) rows by key(code): each
    list in row (file) order.  Keys in order of first appearance."""
    groups: dict[str, list[str]] = {}
    for char, code in rows:
        groups.setdefault(key(code), []).append(char)
    return {k: tuple(chars) for k, chars in groups.items()}


def quick_code(code: str) -> str:
    """docs/10 §4.2: a Quick code is the Cangjie code if it has at most 2
    letters, else its first and last letters."""
    return code if len(code) <= 2 else code[0] + code[-1]


def candidate_fingerprint(mapping: Mapping[str, Sequence[str]]) -> str:
    """docs/10 §1.7's fingerprint of a candidate map: sorted [key, [values in
    order]] pairs as compact UTF-8 JSON, sha256 (tests/golden_fingerprint.py)."""
    pairs = [[k, list(mapping[k])] for k in sorted(mapping)]
    data = json.dumps(pairs, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def zh_cangjie_facts(freqs: Mapping[str, int], rows: Sequence[tuple[str, str]]) -> dict[str, object]:
    """The measured value of every ZH_CANGJIE_FACTS assertion."""
    by_code = group_candidates(rows)
    by_quick = group_candidates(rows, quick_code)
    largest = max(len(chars) for chars in by_code.values()) if by_code else 0
    covered = {c for c, _code in rows}
    uncovered = [c for c in freqs if c not in covered]
    order = [(-freqs[c], ord(c)) for c, _code in rows]
    return {
        "rows": len(rows),
        "codes": len(by_code),
        "largest sets": {k: "".join(v) for k, v in by_code.items() if len(v) == largest},
        "uncovered": len(uncovered),
        "uncovered bopomofo letters": sum(ord(c) in _BOPOMOFO_BLOCK for c in uncovered),
        "uncovered supplementary-plane characters": sum(ord(c) > 0xFFFF for c in uncovered),
        "uncovered others": "".join(
            c for c in uncovered if ord(c) not in _BOPOMOFO_BLOCK and ord(c) <= 0xFFFF),
        "uncovered with derived_freq > 3": sum(freqs[c] > 3 for c in uncovered),
        "rows out of order": sum(a >= b for a, b in zip(order, order[1:])),
        "zh_cangjie.candidates_by_code": (len(by_code), candidate_fingerprint(by_code)),
        "zh_quick.candidates_by_code": (len(by_quick), candidate_fingerprint(by_quick)),
    }


def check_zh_cangjie_facts(facts: Mapping[str, object],
                           expected: Mapping[str, object] = ZH_CANGJIE_FACTS) -> None:
    """BuildError naming every docs/10 §4.1 assertion that does not hold."""
    wrong = [f"{name} is {facts.get(name)!r}, not {want!r}"
             for name, want in expected.items() if facts.get(name) != want]
    if wrong:
        raise BuildError("zh_cangjie assertions failed: " + "; ".join(wrong))


def zh_cangjie_text(rows: Sequence[tuple[str, str]]) -> str:
    lines = ["# char\tcode  (Unihan 18.0.0 kCangjie, lowercased, docs/10 §4.1: one row per "
             "zh_chars.tsv character with a code, derived_freq desc then code point; a "
             "code's candidates are its rows in file order)"]
    lines += [_tsv_row(char, code) for char, code in rows]
    return "\n".join(lines) + "\n"


def build_zh_cangjie(ctx: Ctx) -> None:
    """zh_cangjie.tsv from the pinned kCangjie lines and the committed
    zh_chars.tsv; every §4.1 assertion holds before anything is written."""
    rel = "unihan-kCangjie.txt"
    cangjie = parse_unihan_field((ctx.raw / rel).read_text(encoding="utf-8"), "kCangjie")
    if len(cangjie) != RAW_LINE_COUNTS[rel]:
        raise BuildError(f"{rel}: {len(cangjie):,} kCangjie lines, not {RAW_LINE_COUNTS[rel]:,}")
    require_single_valued(cangjie, "kCangjie")
    freqs = zh_chars_freqs((ctx.tables / "zh_chars.tsv").read_text(encoding="utf-8"))
    rows = zh_cangjie_rows(freqs, cangjie)
    facts = zh_cangjie_facts(freqs, rows)
    check_zh_cangjie_facts(facts)
    ctx.writer.write("zh_cangjie.tsv", zh_cangjie_text(rows))
    print(f"[..] zh_cangjie: {len(cangjie):,} kCangjie values, all single-valued; "
          f"{facts['rows']:,} rows over {facts['codes']:,} codes (largest set "
          f"{', '.join(f'{k} {v}' for k, v in facts['largest sets'].items())}); "  # type: ignore[union-attr]
          f"{facts['uncovered']} zh_chars characters uncovered; both fingerprints hold")


def _unihan_source(ctx: Ctx | None) -> str:
    """The VERSIONS.md block (docs/10 §9.1): constant text, whichever rung
    scripts/fetch_raw.py used (the field lines are the same bytes)."""
    return (
        "## Source: Unihan (Cangjie codes, Cantonese readings)\n"
        "\n"
        f"- url: {UNIHAN_URL}\n"
        f"- release: {UNIHAN_RELEASE}\n"
        f"- license: Unicode License V3 (notice text {UNICODE_LICENSE_URL}, sha256 "
        f"{UNICODE_LICENSE_V3_SHA256})\n"
        f"- zip sha256 (Unihan.zip, {UNIHAN_ZIP_SIZE:,} bytes): {UNIHAN_ZIP_SHA256}\n"
        f"- fallback accepted: {UNIHAN_FALLBACK_URL}, sha256 {UNIHAN_FALLBACK_SHA256} "
        "(byte-identical field lines)\n"
        f"- raw sha256 (unihan-kCangjie.txt, the {RAW_LINE_COUNTS['unihan-kCangjie.txt']:,} "
        "kCangjie data lines of Unihan_DictionaryLikeData.txt): "
        f"{RAW_PINS['unihan-kCangjie.txt']}\n"
        f"- raw sha256 (unihan-kCantonese.txt, the "
        f"{RAW_LINE_COUNTS['unihan-kCantonese.txt']:,} kCantonese data lines of "
        f"Unihan_Readings.txt): {RAW_PINS['unihan-kCantonese.txt']}\n"
    )


# ------------------------------------------------------------ Vietnamese (M15)
# docs/10 §6.1-§6.2, §6.7, §9.2-§9.3.  One target, `vi`: tables/vi_syllables.tsv
# (the inventories of the syllable grammar G) and tables/vi_telex.tsv (the
# Telex key table), both authored here (MIT) and emitted from the constants
# below; no raw input.  Before anything is written the builder re-derives G,
# the canonical keystrokes E and the decode function D from those constants,
# on its own (keypath.tables derives the same maps at load, and the tests
# hold the two to docs/10 §1.7's fingerprints), and asserts VI_FACTS.  The
# §6.7 coverage check needs wordfreq==3.1.1 (build-only); without it the
# check is skipped with a note (docs/10 §6.7, as for M8's CC-CEDICT checks).
# vi_vni.tsv is its own target, `vi_vni` (§9.3): its committed input is the
# listed vi_syllables.tsv, so it runs in a later builder invocation than
# `vi`; it re-derives G from that file and asserts VI_VNI_FACTS.

# docs/10 §6.2, in the spec's order; `-` is the empty onset or coda.
VI_ONSETS: tuple[str, ...] = tuple(
    "- b c ch d đ g gh gi h k kh l m n ng ngh nh p ph qu r s t th tr v x".split())
VI_NUCLEI: tuple[str, ...] = tuple(
    "a ă â e ê i o ô ơ u ư y ai ao au ay âu ây eo êu ia iê iu oa oă oe oi ôi ơi ua uâ "
    "uê ui uô uơ uy ưa ưi ươ ưu yê iêu oai oay oeo uây uôi uya uyê uyu ươi ươu yêu oao "
    "uơi".split())
VI_CODAS: tuple[str, ...] = tuple("- c ch m n ng nh p t".split())
VI_STOP_CODAS: tuple[str, ...] = ("c", "ch", "p", "t")
# docs/10 §6.1: the tone names and their combining marks, in the table's order.
VI_TONES: tuple[tuple[str, str], ...] = (
    ("sắc", "\u0301"), ("huyền", "\u0300"), ("hỏi", "\u0309"), ("ngã", "\u0303"),
    ("nặng", "\u0323"),
)
VI_CHECKED_TONES: tuple[str, ...] = ("sắc", "nặng")  # the tones a stop coda allows
# docs/10 §6.1: the seven modified letters and their base letters.
VI_MODIFIED: tuple[tuple[str, str], ...] = (
    ("â", "a"), ("ă", "a"), ("ê", "e"), ("ô", "o"), ("ơ", "o"), ("ư", "u"), ("đ", "d"),
)
VI_TONE_BEARERS = "aeiouy"  # docs/10 §6.4 rule 2: the bases a tone key may follow
# docs/10 §6.1, the Telex row: `name<TAB>keys`, 12 rows.
VI_TELEX: tuple[tuple[str, str], ...] = (
    ("â", "aa"), ("ă", "aw"), ("ê", "ee"), ("ô", "oo"), ("ơ", "ow"), ("ư", "uw"), ("đ", "dd"),
    ("sắc", "s"), ("huyền", "f"), ("hỏi", "r"), ("ngã", "x"), ("nặng", "j"),
)
VI_TELEX_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz")  # docs/10 §3.1
# docs/10 §6.1, the VNI row: `name<TAB>keys`, 12 rows.
VI_VNI: tuple[tuple[str, str], ...] = (
    ("â", "a6"), ("ă", "a8"), ("ê", "e6"), ("ô", "o6"), ("ơ", "o7"), ("ư", "u7"), ("đ", "d9"),
    ("sắc", "1"), ("huyền", "2"), ("hỏi", "3"), ("ngã", "4"), ("nặng", "5"),
)
VI_VNI_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz123456789")  # docs/10 §3.1
VI_SYLLABLES_NOTE = (
    "(authored here: the Vietnamese syllable grammar G pinned by docs/10-v3-spec.md §6.2, "
    "28 onsets, 55 nuclei, 9 codas; |G| = 111,003)"
)
VI_TELEX_NOTE = "(layout pinned by docs/10-v3-spec.md §6.1 (Telex), not derived from raw data)"
VI_VNI_NOTE = (
    "(layout pinned by docs/10-v3-spec.md §6.1 (VNI), not derived from raw data; "
    "E over the G of the listed vi_syllables.tsv)"
)

# The §6.2-§6.4 builder assertions, as measured facts (vi_facts): the build
# fails unless every one holds.  The two fingerprints are docs/10 §1.7's
# (map -> (size, sha256)), serialized as tests/golden_fingerprint.py does.
VI_FACTS: dict[str, object] = {
    "onsets": 28,
    "nuclei": 55,
    "codas": 9,
    "non-stop triples": 7_700,
    "toneless strings": 7_680,
    "strings the stop-coda rule removes": 43_716,
    "syllables": 111_003,
    "strings whose ending leaves the coda open": 0,
    "removed examples in G": [],
    "vi_syllables.grammar": (
        111_003, "0d81f5c95a7e13e247096e6e74c6d451266e96142e12aa3dc0a025f9bd5ccbe0"),
    "vi_telex.keys_by_syllable": (
        111_003, "73fd49b2ed5d7365428fde3587832c8240dac1e947d98bee9c8f8c34669d8116"),
    "vi_telex: distinct key strings": 111_003,
    "vi_telex: syllables D does not invert": [],
}
VI_REMOVED_EXAMPLES = ("viêt", "hồc", "cat", "top")  # docs/10 §6.2's examples
# The `vi_vni` target's assertions (docs/10 §1.7, §6.4): the G it reads back
# from the committed vi_syllables.tsv is the listed one, and VNI's E over it
# is injective, inverted by D and fingerprinted as §1.7 prints.
VI_VNI_FACTS: dict[str, object] = {
    "vi_syllables.grammar": VI_FACTS["vi_syllables.grammar"],
    "vi_vni.keys_by_syllable": (
        111_003, "89e1053249ff638cf12f4b9c57800fbdb556179181712b9d250631f9d6076c48"),
    "vi_vni: distinct key strings": 111_003,
    "vi_vni: syllables D does not invert": [],
}

# docs/10 §6.7: the frequency-weighted share of T not in G must not exceed this.
VI_COVERAGE_BOUND = 0.001
VI_COVERAGE_TOP_N = 50_000


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _canonical(value: object) -> object:
    """tests/golden_fingerprint.py's serialization: a mapping as sorted [key,
    value] pairs, a set as a sorted list, sequences in order."""
    if isinstance(value, Mapping):
        return [[key, _canonical(value[key])] for key in sorted(value)]
    if isinstance(value, (set, frozenset)):
        return sorted(_canonical(v) for v in value)  # type: ignore[type-var]
    if isinstance(value, (tuple, list)):
        return [_canonical(v) for v in value]
    return value


def map_fingerprint(value: Mapping[str, object] | frozenset[str]) -> tuple[int, str]:
    """(size, sha256) of a map or set, as docs/10 §1.7 fingerprints it."""
    data = json.dumps(_canonical(value), ensure_ascii=False, separators=(",", ":"))
    return len(value), hashlib.sha256(data.encode("utf-8")).hexdigest()


def check_vi_inventories(onsets: Sequence[str], nuclei: Sequence[str],
                         codas: Sequence[str]) -> None:
    """The §6.2 inventories: each spelling once per kind, NFC, untoned
    letters only; `-` (empty) exactly as the first onset and the first coda,
    never a nucleus.  BuildError otherwise."""
    untoned = set("abcdefghijklmnopqrstuvwxyz") | {letter for letter, _base in VI_MODIFIED}
    for kind, spellings in (("onset", onsets), ("nucleus", nuclei), ("coda", codas)):
        twice = [s for i, s in enumerate(spellings) if s in spellings[:i]]
        if twice:
            raise BuildError(f"vi_syllables: {kind} {twice[0]!r} is listed twice")
        for i, spelling in enumerate(spellings):
            if spelling == "-":
                if kind == "nucleus" or i != 0:
                    raise BuildError("vi_syllables: `-` (empty) is only the first onset and coda")
                continue
            if _nfc(spelling) != spelling or not spelling or not set(spelling) <= untoned:
                raise BuildError(f"vi_syllables: {kind} {spelling!r} is not NFC untoned "
                                 "Vietnamese letters")
    if tuple(onsets[:1]) != ("-",) or tuple(codas[:1]) != ("-",):
        raise BuildError("vi_syllables: the first onset and the first coda must be `-`")


def check_vi_key_table(rows: Sequence[tuple[str, str]], alphabet: frozenset[str],
                       layout: str) -> None:
    """docs/10 §6.1: 12 rows, the seven modified letters then the five tone
    names in order; a modified letter's keys are its base letter then one
    modifier key; a tone is one key; every key in the layout's alphabet; no
    two modifier pairs or tone keys alike.  BuildError otherwise."""
    names = [letter for letter, _base in VI_MODIFIED] + [name for name, _mark in VI_TONES]
    if [name for name, _keys in rows] != names:
        raise BuildError(f"{layout}: the rows are not {' '.join(names)}, in that order")
    base = dict(VI_MODIFIED)
    for name, keys in rows:
        if not keys or not set(keys) <= alphabet:
            raise BuildError(f"{layout}: {name} = {keys!r} is outside the alphabet")
        if name in base and (len(keys) != 2 or keys[0] != base[name]):
            raise BuildError(f"{layout}: {name} = {keys!r} is not its base letter "
                             f"{base[name]!r} then one modifier key")
        if name not in base and len(keys) != 1:
            raise BuildError(f"{layout}: the tone {name} = {keys!r} is not one key")
    for group in (rows[:7], rows[7:]):
        seen = [keys for _name, keys in group]
        if len(set(seen)) != len(seen):
            raise BuildError(f"{layout}: two rows have the same keys")


def vi_grammar_facts(onsets: Sequence[str], nuclei: Sequence[str],
                     codas: Sequence[str]) -> tuple[frozenset[str], set[str], dict[str, object]]:
    """(G, the strings the stop-coda rule removes, the §6.2 facts), by the
    rule of docs/10 §6.2 enumerated triple by triple."""
    marks = dict(VI_TONES)
    checked = {marks[name] for name in VI_CHECKED_TONES}
    empty = lambda s: "" if s == "-" else s  # noqa: E731
    grammar: set[str] = set()
    removed: set[str] = set()
    toneless: set[str] = set()
    codas_of: dict[str, set[str]] = defaultdict(set)
    for o in onsets:
        for n in nuclei:
            variants: list[tuple[str, str | None]] = [(n, None)]
            variants += [(_nfc(n[:i] + n[i] + mark + n[i + 1:]), mark)
                         for i in range(len(n)) for _name, mark in VI_TONES]
            for c in codas:
                for n_prime, mark in variants:
                    t = _nfc(empty(o) + n_prime + empty(c))
                    codas_of[t].add(c)  # every string generated, kept or removed
                    if c in VI_STOP_CODAS and mark not in checked:
                        removed.add(t)
                        continue
                    grammar.add(t)
                    if mark is None:
                        toneless.add(t)
    G = frozenset(grammar)
    facts: dict[str, object] = {
        "onsets": len(onsets),
        "nuclei": len(nuclei),
        "codas": len(codas),
        "non-stop triples": len(onsets) * len(nuclei) * sum(c not in VI_STOP_CODAS for c in codas),
        "toneless strings": len(toneless),
        "strings the stop-coda rule removes": len(removed - G),
        "syllables": len(G),
        "strings whose ending leaves the coda open": sum(len(cs) > 1 for cs in codas_of.values()),
        "removed examples in G": [t for t in VI_REMOVED_EXAMPLES if t in G],
        "vi_syllables.grammar": map_fingerprint(G),
    }
    return G, removed, facts


def _vi_letter_keys(rows: Sequence[tuple[str, str]]) -> dict[str, str]:
    """Every toned or untoned vi letter (NFC) -> its keys on the table: the
    letter's own key or its two table keys, then the tone key."""
    keys = dict(rows)
    letters = {ch: ch for ch in "abcdefghijklmnopqrstuvwxyz"}
    letters.update({letter: keys[letter] for letter, _base in VI_MODIFIED})
    out = dict(letters)
    for letter, typed in letters.items():
        for name, mark in VI_TONES:
            out[_nfc(letter + mark)] = typed + keys[name]
    return out


def vi_decode(chunk: str, rows: Sequence[tuple[str, str]]) -> str | None:
    """D of docs/10 §6.4 (one left-to-right pass over the chunk's keys), or
    None where D is undefined."""
    modify = {keys: letter for letter, keys in rows[:7]}   # (base, modifier) -> letter
    tone_of = {keys: dict(VI_TONES)[name] for name, keys in rows[7:]}
    cells: list[list[str]] = []   # [base, modified letter or "", tone mark or ""]
    for k in chunk:
        last = cells[-1] if cells else None
        if last is not None and not last[1] and not last[2] and last[0] + k in modify:
            last[1] = modify[last[0] + k]
        elif (last is not None and last[0] in VI_TONE_BEARERS and k in tone_of
              and not any(cell[2] for cell in cells)):
            last[2] = tone_of[k]
        elif "a" <= k <= "z":
            cells.append([k, "", ""])
        else:
            return None
    return _nfc("".join((cell[1] or cell[0]) + cell[2] for cell in cells))


def vi_scheme_facts(layout: str, rows: Sequence[tuple[str, str]],
                    grammar: frozenset[str]) -> dict[str, object]:
    """E over G for one key table (docs/10 §6.3) and the §6.4 check that E
    is injective on G and D inverts it."""
    letter_keys = _vi_letter_keys(rows)
    keys_by_syllable = {t: "".join(letter_keys[ch] for ch in t) for t in sorted(grammar)}
    return {
        f"{layout}.keys_by_syllable": map_fingerprint(keys_by_syllable),
        f"{layout}: distinct key strings": len(set(keys_by_syllable.values())),
        f"{layout}: syllables D does not invert": [
            t for t, keys in keys_by_syllable.items() if vi_decode(keys, rows) != t][:5],
    }


def check_vi_facts(facts: Mapping[str, object],
                   expected: Mapping[str, object] = VI_FACTS) -> None:
    """BuildError naming every docs/10 §6 assertion that does not hold."""
    wrong = [f"{name} is {facts.get(name)!r}, not {want!r}"
             for name, want in expected.items() if facts.get(name) != want]
    if wrong:
        raise BuildError("vi assertions failed: " + "; ".join(wrong))


def vi_coverage(tokens: Sequence[str], frequency: Callable[[str], float],
                grammar: frozenset[str], removed: set[str] | frozenset[str]) -> dict[str, object]:
    """docs/10 §6.7 over a frequency list: T = the tokens whose NFC lowercase
    (normalize(·, "vi")) is one vi word (§3.2) with at least one non-ASCII
    letter; the share of T's frequency whose normalized form is not in G."""
    from keypath.normalize import normalize
    from keypath.surfaces.vi import NON_ASCII_LETTERS, is_word

    non_ascii = frozenset(NON_ASCII_LETTERS)
    form = {w: normalize(w, "vi") for w in tokens}
    in_class = [w for w in tokens if is_word(form[w])]
    t_tokens = [w for w in in_class if not non_ascii.isdisjoint(form[w])]
    missing = [w for w in t_tokens if form[w] not in grammar]
    class_missing = [w for w in in_class if form[w] not in grammar]

    def share(part: Sequence[str], whole: Sequence[str]) -> float:
        total = sum(frequency(w) for w in whole)
        return sum(frequency(w) for w in part) / total if total else 0.0

    return {
        "tokens": len(tokens),
        "class-matching tokens": len(in_class),
        "T": len(t_tokens),
        "T not in G": len(missing),
        "T not in G that the stop-coda rule removes": [w for w in missing if form[w] in removed],
        "share of T not in G": share(missing, t_tokens),
        "class-matching share not in G": share(class_missing, in_class),
        "ASCII tokens in G": sum(form[w].isascii() and form[w] in grammar for w in in_class),
        "first tokens of T not in G": missing[:5],
    }


def check_vi_coverage(coverage: Mapping[str, object]) -> None:
    share = coverage["share of T not in G"]
    assert isinstance(share, float)
    if share > VI_COVERAGE_BOUND:
        raise BuildError(
            f"vi coverage (docs/10 §6.7): {share:.3%} of T's frequency is not in G "
            f"({coverage['T not in G']} of {coverage['T']} tokens), above "
            f"{VI_COVERAGE_BOUND:.1%}")


def _vi_wordfreq() -> tuple[list[str], Callable[[str], float]] | str:
    """wordfreq's vi list and frequency function, or why they are
    unavailable (wordfreq==3.1.1 is build-only and optional here)."""
    try:
        have = importlib.metadata.version("wordfreq")
    except importlib.metadata.PackageNotFoundError:
        return "wordfreq is not installed"
    if have != WORDFREQ_VERSION:
        return f"wordfreq {have} is installed, not {WORDFREQ_VERSION}"
    import wordfreq

    return (list(wordfreq.top_n_list("vi", VI_COVERAGE_TOP_N)),
            lambda w: float(wordfreq.word_frequency(w, "vi")))


def vi_syllables_text() -> str:
    lines = ["# kind\tspelling  (the Vietnamese syllable grammar G, docs/10 §6.2: its onsets, "
             "nuclei and codas in the spec's order, - = empty; G is every NFC(onset + nucleus + "
             "coda) with no tone or one tone mark on one nucleus letter, a stop coda (c ch p t) "
             "taking only sắc or nặng)"]
    for kind, spellings in (("onset", VI_ONSETS), ("nucleus", VI_NUCLEI), ("coda", VI_CODAS)):
        lines += [_tsv_row(kind, spelling) for spelling in spellings]
    return "\n".join(lines) + "\n"


def vi_key_table_text(name: str, rows: Sequence[tuple[str, str]]) -> str:
    lines = [f"# name\tkeys  ({name}, docs/10 §6.1: the seven modified letters, typed as base "
             "letter then modifier key, then the tones sắc huyền hỏi ngã nặng = combining "
             "U+0301 U+0300 U+0309 U+0303 U+0323)"]
    lines += [_tsv_row(n, keys) for n, keys in rows]
    return "\n".join(lines) + "\n"


def build_vi(ctx: Ctx) -> None:
    """vi_syllables.tsv and vi_telex.tsv from the §6.1-§6.2 constants; every
    §6.2-§6.4 assertion and, with wordfreq==3.1.1, the §6.7 coverage bound
    hold before anything is written."""
    check_vi_inventories(VI_ONSETS, VI_NUCLEI, VI_CODAS)
    check_vi_key_table(VI_TELEX, VI_TELEX_ALPHABET, "vi_telex")
    grammar, removed, facts = vi_grammar_facts(VI_ONSETS, VI_NUCLEI, VI_CODAS)
    facts.update(vi_scheme_facts("vi_telex", VI_TELEX, grammar))
    check_vi_facts(facts)
    wordfreq = _vi_wordfreq()
    coverage = None
    if not isinstance(wordfreq, str):
        coverage = vi_coverage(wordfreq[0], wordfreq[1], grammar, removed)
        check_vi_coverage(coverage)
    ctx.writer.write("vi_syllables.tsv", vi_syllables_text())
    ctx.writer.write("vi_telex.tsv", vi_key_table_text("Telex", VI_TELEX))
    print(f"[..] vi: {facts['syllables']:,} syllables in G ({facts['toneless strings']:,} "
          f"toneless; the stop-coda rule removes {facts['strings the stop-coda rule removes']:,}); "
          "Telex E is injective on G and D inverts it; both fingerprints hold")
    if coverage is None:
        print(f"[note] vi: the docs/10 §6.7 coverage check skipped: {wordfreq}; the recorded "
              "result stands")
    else:
        print(f"[..] vi: coverage (docs/10 §6.7): {coverage['T not in G']} of {coverage['T']:,} "
              f"tokens of T not in G, frequency-weighted share "
              f"{coverage['share of T not in G']:.3%} (bound {VI_COVERAGE_BOUND:.1%})")


def read_vi_syllables(text: str) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """(onsets, nuclei, codas) of a vi_syllables.tsv text, in file order,
    `-` kept as written (the builder's constants' form).  BuildError on a
    row that is not `kind<TAB>spelling`."""
    kinds: dict[str, list[str]] = {"onset": [], "nucleus": [], "coda": []}
    for line in text.split("\n"):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 2 or fields[0] not in kinds:
            raise BuildError(f"vi_syllables.tsv: {line!r} is not a `kind<TAB>spelling` row")
        kinds[fields[0]].append(fields[1])
    return tuple(kinds["onset"]), tuple(kinds["nucleus"]), tuple(kinds["coda"])


def build_vi_vni(ctx: Ctx) -> None:
    """vi_vni.tsv from the §6.1 VNI row, over the G of the committed input
    vi_syllables.tsv (docs/10 §9.3); every VI_VNI_FACTS assertion holds
    before anything is written."""
    check_vi_key_table(VI_VNI, VI_VNI_ALPHABET, "vi_vni")
    onsets, nuclei, codas = read_vi_syllables(
        (ctx.tables / "vi_syllables.tsv").read_text(encoding="utf-8"))
    check_vi_inventories(onsets, nuclei, codas)
    grammar, _removed, grammar_facts = vi_grammar_facts(onsets, nuclei, codas)
    facts: dict[str, object] = {"vi_syllables.grammar": grammar_facts["vi_syllables.grammar"]}
    facts.update(vi_scheme_facts("vi_vni", VI_VNI, grammar))
    check_vi_facts(facts, VI_VNI_FACTS)
    ctx.writer.write("vi_vni.tsv", vi_key_table_text("VNI", VI_VNI))
    print(f"[..] vi_vni: {len(grammar):,} syllables of the listed G; VNI E is injective on G "
          "and D inverts it; the fingerprint holds")


# ------------------------------------------------------------- ETen (M16)
# docs/10 §4.3: tables/zh_eten.tsv is authored here (MIT), in zh_daqian.tsv's
# format: its 37 symbol rows in zh_daqian.tsv's order, then ˊ ˇ ˋ ˙.  Tone 1
# types nothing, as on Dàqiān.  libchewing's et.rs (docs/10 §9.1) is a
# cross-check source, never a table input: the build compares the table with
# it when the raw file is present at its pin, and otherwise skips that check
# with a note (the authored table stands).
ZH_ETEN_KEYS: dict[str, str] = {
    "ㄅ": "b", "ㄆ": "p", "ㄇ": "m", "ㄈ": "f", "ㄉ": "d", "ㄊ": "t", "ㄋ": "n", "ㄌ": "l",
    "ㄍ": "v", "ㄎ": "k", "ㄏ": "h", "ㄐ": "g", "ㄑ": "7", "ㄒ": "c",
    "ㄓ": ",", "ㄔ": ".", "ㄕ": "/", "ㄖ": "j", "ㄗ": ";", "ㄘ": "'", "ㄙ": "s",
    "ㄧ": "e", "ㄨ": "x", "ㄩ": "u",
    "ㄚ": "a", "ㄛ": "o", "ㄜ": "r", "ㄝ": "w", "ㄞ": "i", "ㄟ": "q", "ㄠ": "z", "ㄡ": "y",
    "ㄢ": "8", "ㄣ": "9", "ㄤ": "0", "ㄥ": "-", "ㄦ": "=",
    "ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "1",
}
# The rows in the file's order: zh_daqian.tsv's 37 symbols, then the tones.
ZH_ETEN: tuple[tuple[str, str], ...] = tuple(
    (symbol, ZH_ETEN_KEYS[symbol]) for symbol, _key in ZH_DAQIAN
)
# docs/10 §3.1: a-z 0 1 2 3 4 7 8 9 ' , - . / ; =
ZH_ETEN_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyz01234789',-./;=")
ZH_ETEN_TONE_MARKS = ("ˊ", "ˇ", "ˋ", "˙")

# The cross-check source (docs/10 §9.1): its path under --raw-dir and pin.
ET_RS = "libchewing-et.rs"
ET_RS_COMMIT = "3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf"
ET_RS_PATH = "src/editor/zhuyin_layout/et.rs"
# Raw files that are never table inputs: a target compares its output with
# them when present at the pin, else skips the comparison with a note.  (Not
# RAW_PINS, which lists only table inputs, each with a VERSIONS.md pin line.)
CROSS_CHECK_PINS: dict[str, str] = {
    ET_RS: "c425bf5a8d432086e29f7c3e7cbb22d962a6a41ba6442c19b586e7a9e154da4d",
    # M16 kana (docs/10 §5, §9.1): Mozc's macOS kana table and its
    # compositions, both read by the ja_kana Mozc check
    "mozc-mac-kana.tsv": "e0a8535aeef495351deaf45f75806e45b02bf8ec6aa5782189b666ae6689b0fe",
    "mozc-kana.tsv": "4116a66ff0eecac7f1c9a65e561b5b674828818ac1b304df271e71fcef587892",
    # M17 Greek (docs/10 §7.2, §9.1): CLDR release-43 (commit 66d15bfc…)
    # keyboards/windows/el-t-k0-windows.xml and ru-t-k0-windows.xml, read by
    # the el_greek CLDR derivation check, and that commit's
    # unicode-license.txt (the license text tables/LICENSES.md names)
    "cldr-el-t-k0-windows.xml":
        "25399fc0cbffa33732e2e8e3c61ea1db307db1a505cb67b70164e9723e2a1bd5",
    "cldr-ru-t-k0-windows.xml":
        "102f149d9553606d2d65cbfc0800d00da6fb07220d12915b988bd94db1485999",
    "cldr-unicode-license.txt":
        "830ec6dd25a943b70a31d74caa56b08b34c35f5c9679fba664c1658712849271",
}
ZH_ETEN_NOTE = (
    "(layout pinned by docs/10-v3-spec.md §4.3 (ETen), not derived from raw data; "
    f"cross-checked at build time against libchewing {ET_RS_PATH} @ {ET_RS_COMMIT}, "
    f"sha256 {CROSS_CHECK_PINS[ET_RS]}, LGPL-2.1-or-later, not a table input)"
)

# The §4.3 builder assertions, as measured facts: the build fails unless every
# one holds.  The two fingerprints are docs/10 §1.7's.
ZH_ETEN_FACTS: dict[str, object] = {
    "rows": 41,
    "symbols in zh_daqian.tsv's order, then ˊ ˇ ˋ ˙": True,
    "distinct keys": 41,
    "keys outside the alphabet": [],
    "alphabet keys no row types": [],
    "readings": 1_412,
    "distinct key strings": 1_412,
    "readings that do not parse back": [],
    "rows sharing a key with Dàqiān": [["ˇ", "3"], ["ˋ", "4"]],
    "zh_eten.symbol_to_key": (
        37, "b0f51b9f0fab88550592ccd9a20e1e70b1b00307fed1575c69386e49390e831f"),
    "zh_eten.tone_to_key": (
        4, "d69181ea5a0c0a5cc7412a08e73899cd0196ce0e208793e4e17fca217d7ef1d3"),
}

# libchewing's names (crate::zhuyin::Bopomofo) -> the symbol; TONE1 (Space)
# is tone 1, which types nothing here, so it has no row.
LIBCHEWING_BOPOMOFO: dict[str, str] = {
    "B": "ㄅ", "P": "ㄆ", "M": "ㄇ", "F": "ㄈ", "D": "ㄉ", "T": "ㄊ", "N": "ㄋ", "L": "ㄌ",
    "G": "ㄍ", "K": "ㄎ", "H": "ㄏ", "J": "ㄐ", "Q": "ㄑ", "X": "ㄒ",
    "ZH": "ㄓ", "CH": "ㄔ", "SH": "ㄕ", "R": "ㄖ", "Z": "ㄗ", "C": "ㄘ", "S": "ㄙ",
    "I": "ㄧ", "U": "ㄨ", "IU": "ㄩ",
    "A": "ㄚ", "O": "ㄛ", "E": "ㄜ", "EH": "ㄝ", "AI": "ㄞ", "EI": "ㄟ", "AU": "ㄠ", "OU": "ㄡ",
    "AN": "ㄢ", "EN": "ㄣ", "ANG": "ㄤ", "ENG": "ㄥ", "ER": "ㄦ",
    "TONE2": "ˊ", "TONE3": "ˇ", "TONE4": "ˋ", "TONE5": "˙",
}
LIBCHEWING_TONE1 = "TONE1"
# libchewing's key codes (crate::input::keycode) -> the US key they name.
LIBCHEWING_KEYS: dict[str, str] = {
    **{f"KEY_{c.upper()}": c for c in "abcdefghijklmnopqrstuvwxyz0123456789"},
    "KEY_MINUS": "-", "KEY_EQUAL": "=", "KEY_SEMICOLON": ";", "KEY_APOSTROPHE": "'",
    "KEY_COMMA": ",", "KEY_DOT": ".", "KEY_SLASH": "/", "KEY_GRAVE": "`",
    "KEY_LEFTBRACE": "[", "KEY_RIGHTBRACE": "]", "KEY_BACKSLASH": "\\", "KEY_SPACE": " ",
}
_ET_RS_ARM = re.compile(r"^\s*(KEY_[A-Z0-9_]+)\s*=>\s*Bopomofo::([A-Z0-9_]+),\s*$")


def parse_et_rs(text: str) -> dict[str, str]:
    """symbol -> key of the match arms `KEY_x => Bopomofo::Y,` in et.rs's
    `key_press` (docs/10 §9.1), with `Bopomofo::TONE1` (Space) left out:
    tone 1 types nothing on this table.  BuildError on an arm naming an
    unknown key code or symbol, a key or symbol mapped twice, or no arms."""
    out: dict[str, str] = {}
    keys_seen: set[str] = set()
    for line in text.split("\n"):
        match = _ET_RS_ARM.match(line)
        if match is None:
            continue
        code, name = match.groups()
        if code not in LIBCHEWING_KEYS:
            raise BuildError(f"{ET_RS}: unknown key code {code}")
        if name == LIBCHEWING_TONE1:
            continue
        if name not in LIBCHEWING_BOPOMOFO:
            raise BuildError(f"{ET_RS}: unknown Bopomofo::{name}")
        symbol, key = LIBCHEWING_BOPOMOFO[name], LIBCHEWING_KEYS[code]
        if symbol in out or key in keys_seen:
            raise BuildError(f"{ET_RS}: {code} => Bopomofo::{name} maps a key or symbol twice")
        out[symbol] = key
        keys_seen.add(key)
    if not out:
        raise BuildError(f"{ET_RS}: no `KEY_… => Bopomofo::…` arms found")
    return out


def read_bopomofo_table(text: str, name: str) -> list[tuple[str, str]]:
    """(symbol, key) rows of a zh_daqian.tsv-format text, file order.
    BuildError on a row that is not `symbol<TAB>key`."""
    rows: list[tuple[str, str]] = []
    for line in text.split("\n"):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 2 or not fields[0] or not fields[1]:
            raise BuildError(f"{name}: {line!r} is not a `symbol<TAB>key` row")
        rows.append((fields[0], fields[1]))
    return rows


def bopomofo_keys(reading: str, rows: Sequence[tuple[str, str]]) -> str:
    """A reading typed on a Bopomofo table: its symbols' keys, then its tone
    mark's key (tone 1 has no mark and types nothing)."""
    keys = dict(rows)
    base, mark = _split_tone(reading)
    return "".join(keys[ch] for ch in base) + (keys[mark] if mark else "")


def bopomofo_reading(typed: str, rows: Sequence[tuple[str, str]]) -> str | None:
    """The docs/06 §3/§7 parse on a Bopomofo table: symbol keys, then at
    most one final tone key, never a bare tone key; None if `typed` is not
    of that shape."""
    by_key = {key: symbol for symbol, key in rows}
    out: list[str] = []
    for i, key in enumerate(typed):
        symbol = by_key.get(key)
        if symbol is None:
            return None
        if symbol in TONE_MARKS and (i != len(typed) - 1 or i == 0):
            return None
        out.append(symbol)
    return "".join(out) or None


def zh_eten_facts(rows: Sequence[tuple[str, str]], daqian: Sequence[tuple[str, str]],
                  readings: Sequence[str]) -> dict[str, object]:
    """The docs/10 §4.3 facts of an ETen table, against the committed
    zh_daqian.tsv rows and the zh_chars.tsv readings (each counted once)."""
    symbols = [symbol for symbol, _key in daqian if symbol not in TONE_MARKS]
    keys = [key for _symbol, key in rows]
    typed = {reading: bopomofo_keys(reading, rows) for reading in sorted(set(readings))}
    shared = [[symbol, key] for symbol, key in rows if dict(daqian).get(symbol) == key]
    return {
        "rows": len(rows),
        "symbols in zh_daqian.tsv's order, then ˊ ˇ ˋ ˙": (
            [symbol for symbol, _key in rows] == [*symbols, *ZH_ETEN_TONE_MARKS]),
        "distinct keys": len(set(keys)),
        "keys outside the alphabet": sorted(set(keys) - ZH_ETEN_ALPHABET),
        "alphabet keys no row types": sorted(ZH_ETEN_ALPHABET - set(keys)),
        "readings": len(typed),
        "distinct key strings": len(set(typed.values())),
        "readings that do not parse back": [
            r for r, k in typed.items() if bopomofo_reading(k, rows) != r][:5],
        "rows sharing a key with Dàqiān": shared,
        "zh_eten.symbol_to_key": map_fingerprint(
            {s: k for s, k in rows if s not in TONE_MARKS}),
        "zh_eten.tone_to_key": map_fingerprint({s: k for s, k in rows if s in TONE_MARKS}),
    }


def check_zh_eten_facts(facts: Mapping[str, object]) -> None:
    """BuildError naming every docs/10 §4.3 assertion that does not hold."""
    wrong = [f"{name} is {facts.get(name)!r}, not {want!r}"
             for name, want in ZH_ETEN_FACTS.items() if facts.get(name) != want]
    if wrong:
        raise BuildError("zh_eten assertions failed: " + "; ".join(wrong))


def et_rs_check(raw: Path, rows: Sequence[tuple[str, str]]) -> str:
    """docs/10 §4.3, §9.1: the table equals libchewing's et.rs when the raw
    file is present at its pin.  Returns the line to print (the result, or
    why the check was skipped); BuildError when the pinned file disagrees."""
    path = raw / ET_RS
    pin = CROSS_CHECK_PINS[ET_RS]
    if not path.is_file():
        return (f"[note] zh_eten: the et.rs cross-check skipped: {ET_RS} is missing (see "
                "scripts/fetch_raw.py libchewing-et); the authored table (docs/10 §4.3) stands")
    got = sha256_file(path)
    if got != pin:
        return (f"[note] zh_eten: the et.rs cross-check skipped: {ET_RS} has sha256 "
                f"{got[:12]}…, not the pin {pin[:12]}… (never used to check); the authored "
                "table (docs/10 §4.3) stands")
    upstream = parse_et_rs(path.read_text(encoding="utf-8"))
    table = dict(rows)
    if upstream != table:
        diff = [f"{s}: table {table.get(s)!r}, et.rs {upstream.get(s)!r}"
                for s in sorted(set(table) | set(upstream)) if table.get(s) != upstream.get(s)]
        raise BuildError("zh_eten differs from libchewing et.rs: " + "; ".join(diff))
    return (f"[..] zh_eten: equal to libchewing et.rs @ {ET_RS_COMMIT[:8]} (sha256 "
            f"{pin[:12]}…): {len(upstream)} rows, tone 1 (Space) types nothing")


def zh_eten_text(rows: Sequence[tuple[str, str]]) -> str:
    lines = ["# symbol\tkey  (Bopomofo ETen 倚天, docs/10 §4.3; tone 1 emits nothing)"]
    lines += [_tsv_row(symbol, key) for symbol, key in rows]
    return "\n".join(lines) + "\n"


def build_zh_eten(ctx: Ctx) -> None:
    """zh_eten.tsv from the §4.3 constant; every §4.3 assertion holds against
    the committed zh_daqian.tsv and zh_chars.tsv, and the table equals et.rs
    when that raw is present at its pin, before anything is written."""
    daqian = read_bopomofo_table(
        (ctx.tables / "zh_daqian.tsv").read_text(encoding="utf-8"), "zh_daqian.tsv")
    readings = [reading for _char, reading in _zh_chars_readings(
        (ctx.tables / "zh_chars.tsv").read_text(encoding="utf-8"))]
    facts = zh_eten_facts(ZH_ETEN, daqian, readings)
    check_zh_eten_facts(facts)
    cross_check = et_rs_check(ctx.raw, ZH_ETEN)
    ctx.writer.write("zh_eten.tsv", zh_eten_text(ZH_ETEN))
    print(f"[..] zh_eten: {facts['rows']} rows, zh_daqian.tsv's symbols, injective; "
          f"{facts['readings']:,} readings type to {facts['distinct key strings']:,} distinct "
          "key strings that parse back; both fingerprints hold")
    print(cross_check)


# ------------------------------------------------------------ Jyutping (M16)
# docs/10 §4.4, §9.1-§9.3.  One target, `zh_jyutping`: tables/zh_jyutping.tsv,
# the pinned Unihan kCantonese field lines over the committed zh_chars.tsv.
# M13's Unihan source block already pins those lines (its second raw sha256),
# so this target adds no source block: only its table entry.

ZH_JYUTPING_NOTE = (
    "(Unihan 18.0.0 kCantonese, as written, for each zh_chars.tsv character that has one; "
    "docs/10 §4.4 order: derived_freq desc, then code point)"
)
_JYUTPING_READING = re.compile(r"[a-z]{1,6}[1-6]")  # every kCantonese value (§4.4)

# The §4.4 builder assertions, as measured facts (zh_jyutping_facts): the build
# fails unless every one holds.  The fingerprint is docs/10 §1.7's.
ZH_JYUTPING_FACTS: dict[str, object] = {
    "values": 29_936,
    "values outside ^[a-z]{1,6}[1-6]$": 0,
    "rows": 18_378,
    "readings": 1_716,
    "largest set": ("jyu4", 113),
    "uncovered": 387,
    "rows out of order": 0,
    "zh_jyutping.candidates_by_reading": (
        1_716, "c4c5d96cd6251fbf209a5b3db3c0c45955449931ab6e4e73f8ee3c275ec1fd36"),
}


def zh_jyutping_rows(freqs: Mapping[str, int], cantonese: Mapping[str, str]) -> list[tuple[str, str]]:
    """(character, reading as written) for every character of `freqs` (the
    zh_chars.tsv domain, no NFC filter) that has a kCantonese value, in the
    §4.1 row order: derived_freq desc, then code point.  BuildError naming
    every value (of any character: §4.4 says every value) outside
    ^[a-z]{1,6}[1-6]$."""
    bad = [f"U+{ord(c):04X} {v!r}" for c, v in cantonese.items()
           if not _JYUTPING_READING.fullmatch(v)]
    if bad:
        raise BuildError(f"{len(bad)} kCantonese values outside ^[a-z]{{1,6}}[1-6]$, e.g. "
                         + ", ".join(bad[:5]))
    chars = sorted((c for c in freqs if c in cantonese), key=lambda c: (-freqs[c], ord(c)))
    return [(c, cantonese[c]) for c in chars]


def zh_jyutping_facts(cantonese: Mapping[str, str], freqs: Mapping[str, int],
                      rows: Sequence[tuple[str, str]]) -> dict[str, object]:
    """The measured value of every ZH_JYUTPING_FACTS assertion."""
    by_reading = group_candidates(rows)
    largest = max(by_reading.items(), key=lambda kv: len(kv[1]), default=("", ()))
    covered = {c for c, _reading in rows}
    order = [(-freqs[c], ord(c)) for c, _reading in rows]
    return {
        "values": len(cantonese),
        "values outside ^[a-z]{1,6}[1-6]$": sum(
            not _JYUTPING_READING.fullmatch(v) for v in cantonese.values()),
        "rows": len(rows),
        "readings": len(by_reading),
        "largest set": (largest[0], len(largest[1])),
        "uncovered": sum(c not in covered for c in freqs),
        "rows out of order": sum(a >= b for a, b in zip(order, order[1:])),
        "zh_jyutping.candidates_by_reading": (len(by_reading), candidate_fingerprint(by_reading)),
    }


def check_zh_jyutping_facts(facts: Mapping[str, object],
                            expected: Mapping[str, object] = ZH_JYUTPING_FACTS) -> None:
    """BuildError naming every docs/10 §4.4 assertion that does not hold."""
    wrong = [f"{name} is {facts.get(name)!r}, not {want!r}"
             for name, want in expected.items() if facts.get(name) != want]
    if wrong:
        raise BuildError("zh_jyutping assertions failed: " + "; ".join(wrong))


def zh_jyutping_text(rows: Sequence[tuple[str, str]]) -> str:
    lines = ["# char\treading  (Unihan 18.0.0 kCantonese, as written, docs/10 §4.4: one row "
             "per zh_chars.tsv character with a reading, derived_freq desc then code point; a "
             "reading's candidates are its rows in file order)"]
    lines += [_tsv_row(char, reading) for char, reading in rows]
    return "\n".join(lines) + "\n"


def build_zh_jyutping(ctx: Ctx) -> None:
    """zh_jyutping.tsv from the pinned kCantonese lines and the committed
    zh_chars.tsv; every §4.4 assertion holds before anything is written."""
    rel = "unihan-kCantonese.txt"
    cantonese = parse_unihan_field((ctx.raw / rel).read_text(encoding="utf-8"), "kCantonese")
    if len(cantonese) != RAW_LINE_COUNTS[rel]:
        raise BuildError(
            f"{rel}: {len(cantonese):,} kCantonese lines, not {RAW_LINE_COUNTS[rel]:,}")
    require_single_valued(cantonese, "kCantonese")
    freqs = zh_chars_freqs((ctx.tables / "zh_chars.tsv").read_text(encoding="utf-8"))
    rows = zh_jyutping_rows(freqs, cantonese)
    facts = zh_jyutping_facts(cantonese, freqs, rows)
    check_zh_jyutping_facts(facts)
    ctx.writer.write("zh_jyutping.tsv", zh_jyutping_text(rows))
    reading, size = facts["largest set"]  # type: ignore[misc]
    print(f"[..] zh_jyutping: {len(cantonese):,} kCantonese values, all single-valued and "
          f"^[a-z]{{1,6}}[1-6]$; {facts['rows']:,} rows over {facts['readings']:,} readings "
          f"(largest set {reading}, {size}); {facts['uncovered']} zh_chars characters "
          "uncovered; the fingerprint holds")


# ------------------------------------------------------------ JIS kana (M16)
# docs/10 §5, §9.1-§9.3.  One target, `ja_kana`: tables/ja_kana.tsv, authored
# here (MIT) from §5's map, checked against the committed ja_romaji.tsv (its
# kana column plus っ is the table's domain) and ja_skk.tsv (every reading
# types and parses back).  Mozc's macOS kana table and its compositions are
# cross-check sources (CROSS_CHECK_PINS), never table inputs: the §5 Mozc
# check runs when both are present at their pins, else it is skipped with a
# note (the authored table stands).

# §5's one-key rows: JIS kana on US key positions (the shifted keys
# `V + ) & * ( Z` are the shift layer).
JA_KANA_ONE_KEY: dict[str, str] = {
    "あ": "3", "い": "e", "う": "4", "え": "5", "お": "6",
    "か": "t", "き": "g", "く": "h", "け": "'", "こ": "b",
    "さ": "x", "し": "d", "す": "r", "せ": "p", "そ": "c",
    "た": "q", "ち": "a", "つ": "z", "て": "w", "と": "s",
    "な": "u", "に": "i", "ぬ": "1", "ね": ",", "の": "k",
    "は": "f", "ひ": "v", "ふ": "2", "へ": "=", "ほ": "-",
    "ま": "j", "み": "n", "む": "\\", "め": "/", "も": "m",
    "や": "7", "ゆ": "8", "よ": "9",
    "ら": "o", "り": "l", "る": ".", "れ": ";", "ろ": "`",
    "わ": "0", "ゐ": "V", "ゑ": "+", "を": ")", "ん": "y",
    "ゃ": "&", "ゅ": "*", "ょ": "(", "っ": "Z",
}
# §5: a voiced kana is its base key + `[`, a semi-voiced one + `]`.
VOICED_KEY, SEMI_VOICED_KEY = "[", "]"
JA_KANA_VOICED = "がぎぐげござじずぜぞだぢづでどばびぶべぼ"
JA_KANA_SEMI_VOICED = "ぱぴぷぺぽ"
_VOICING_MARK = {"\u3099": VOICED_KEY, "\u309a": SEMI_VOICED_KEY}  # combining ゛ ゜


def kana_base(kana: str) -> tuple[str, str]:
    """(base kana, voicing key) of a voiced or semi-voiced kana: が -> (か, '[')."""
    decomposed = unicodedata.normalize("NFD", kana)
    if len(decomposed) != 2 or decomposed[1] not in _VOICING_MARK:
        raise BuildError(f"{kana!r} is not a voiced or semi-voiced kana")
    return decomposed[0], _VOICING_MARK[decomposed[1]]


def _ja_kana_rows() -> tuple[tuple[str, str], ...]:
    keys = dict(JA_KANA_ONE_KEY)
    for kana in JA_KANA_VOICED + JA_KANA_SEMI_VOICED:
        base, mark = kana_base(kana)
        keys[kana] = JA_KANA_ONE_KEY[base] + mark
    return tuple(sorted(keys.items()))  # code point order (§5)


# The 77 rows `kana<TAB>keys`, in code point order.
JA_KANA: tuple[tuple[str, str], ...] = _ja_kana_rows()
# docs/10 §5: the 54 symbols &'()*+,-./ 0-9 ;=VZ[\] ` a-z
JA_KANA_ALPHABET = frozenset("&'()*+,-./" + "0123456789" + ";=VZ[\\]" + "`"
                             + "abcdefghijklmnopqrstuvwxyz")

MOZC_COMMIT = "b9c3fcbd6d76b19649ef572324fa9da2559bc18e"
MOZC_MAC_KANA = "mozc-mac-kana.tsv"   # src/data/preedit/mac-kana.tsv
MOZC_KANA = "mozc-kana.tsv"           # src/data/preedit/kana.tsv
JA_KANA_NOTE = (
    "(layout pinned by docs/10-v3-spec.md §5 (JIS kana on US key positions), not derived "
    "from raw data; cross-checked at build time against Mozc src/data/preedit/mac-kana.tsv "
    f"(sha256 {CROSS_CHECK_PINS[MOZC_MAC_KANA]}) and src/data/preedit/kana.tsv (sha256 "
    f"{CROSS_CHECK_PINS[MOZC_KANA]}) @ {MOZC_COMMIT}, BSD-3-Clause, not table inputs)"
)

# The §5 builder assertions, as measured facts (ja_kana_facts): the build fails
# unless every one holds.  The fingerprint is docs/10 §1.7's.
JA_KANA_FACTS: dict[str, object] = {
    "rows": 77,
    "distinct keys": 77,
    "rows in code point order": True,
    "kana beyond ja_romaji.tsv's kana column and っ": [],
    "ja_romaji.tsv kana and っ without a row": [],
    "keys outside the alphabet": [],
    "alphabet keys no row uses": [],
    "two-key rows": 25,
    "two-key rows that are not base key + [ or ]": [],
    "ja_skk.tsv rows": 130_698,
    "readings": 130_697,
    "duplicated rows": ["がいひ"],
    "readings ja_romaji cannot type": [],
    "readings with a kana no row types": [],
    "distinct key strings": 130_697,
    "readings that do not parse back": [],
    "readings with む": 2_615,
    "む in the rows": 2_642,
    "ja_kana.keys_by_kana": (
        77, "f9333de1fd942829e53d968ac032291f4a439070347f1150b8b3eb24980c0263"),
}


def kana_keys(reading: str, rows: Sequence[tuple[str, str]]) -> str:
    """A reading typed on a kana table: the concatenation of its kana's keys.
    BuildError for a kana with no row."""
    keys = dict(rows)
    missing = sorted({ch for ch in reading if ch not in keys})
    if missing:
        raise BuildError(f"{reading!r}: no ja_kana row for {missing}")
    return "".join(keys[ch] for ch in reading)


def kana_reading(typed: str, rows: Sequence[tuple[str, str]]) -> str | None:
    """§5's backward parse: left to right, a two-key entry before a one-key
    entry; None on any other key sequence (or an empty one)."""
    by_keys = {keys: kana for kana, keys in rows}
    out: list[str] = []
    i = 0
    while i < len(typed):
        if len(typed[i:i + 2]) == 2 and typed[i:i + 2] in by_keys:
            out.append(by_keys[typed[i:i + 2]])
            i += 2
        elif typed[i] in by_keys:
            out.append(by_keys[typed[i]])
            i += 1
        else:
            return None
    return "".join(out) or None


def ja_kana_facts(rows: Sequence[tuple[str, str]], romaji_kana: Sequence[str],
                  skk_rows: Sequence[str], romaji_types: Callable[[str], bool]) -> dict[str, object]:
    """The measured value of every JA_KANA_FACTS assertion, against the
    kana column of ja_romaji.tsv (`romaji_kana`, its rows' kana strings), the
    reading column of ja_skk.tsv (`skk_rows`, one per data row) and
    ja_romaji's typeability rule (`romaji_types`: kana_to_romaji is defined)."""
    kana = [k for k, _keys in rows]
    keys = [k for _kana, k in rows]
    domain = set("".join(romaji_kana)) | {"っ"}
    by_kana = dict(rows)
    two_key = [(k, ks) for k, ks in rows if len(ks) == 2]
    bad_two_key = []
    for k, ks in two_key:
        try:
            base, mark = kana_base(k)
        except BuildError:
            bad_two_key.append(k)
            continue
        if by_kana.get(base, "") + mark != ks:
            bad_two_key.append(k)
    readings = list(dict.fromkeys(skk_rows))  # file order, each once
    typeable = [r for r in readings if romaji_types(r)]
    keyless = [r for r in typeable if any(ch not in by_kana for ch in r)]
    keyless_set = set(keyless)
    typed = {r: kana_keys(r, rows) for r in typeable if r not in keyless_set}
    untypeable = [r for r in readings if r not in typed and r not in keyless_set]
    seen: set[str] = set()
    duplicated: list[str] = []
    for reading in skk_rows:
        if reading in seen:
            duplicated.append(reading)
        seen.add(reading)
    return {
        "rows": len(rows),
        "distinct keys": len(set(keys)),
        "rows in code point order": kana == sorted(kana) and len(kana) == len(set(kana)),
        "kana beyond ja_romaji.tsv's kana column and っ": sorted(set(kana) - domain),
        "ja_romaji.tsv kana and っ without a row": sorted(domain - set(kana)),
        "keys outside the alphabet": sorted(set("".join(keys)) - JA_KANA_ALPHABET),
        "alphabet keys no row uses": sorted(JA_KANA_ALPHABET - set("".join(keys))),
        "two-key rows": len(two_key),
        "two-key rows that are not base key + [ or ]": bad_two_key,
        "ja_skk.tsv rows": len(skk_rows),
        "readings": len(readings),
        "duplicated rows": duplicated,
        "readings ja_romaji cannot type": untypeable[:5],
        "readings with a kana no row types": keyless[:5],
        "distinct key strings": len(set(typed.values())),
        "readings that do not parse back": [
            r for r, k in typed.items() if kana_reading(k, rows) != r][:5],
        "readings with む": sum("む" in r for r in readings),
        "む in the rows": sum(r.count("む") for r in skk_rows),
        "ja_kana.keys_by_kana": map_fingerprint(by_kana),
    }


def check_ja_kana_facts(facts: Mapping[str, object],
                        expected: Mapping[str, object] = JA_KANA_FACTS) -> None:
    """BuildError naming every docs/10 §5 assertion that does not hold."""
    wrong = [f"{name} is {facts.get(name)!r}, not {want!r}"
             for name, want in expected.items() if facts.get(name) != want]
    if wrong:
        raise BuildError("ja_kana assertions failed: " + "; ".join(wrong))


# Mozc's key names read with US keycaps (docs/10 §5): an unshifted name is
# its keycap, `Shift` + a name the shifted keycap (US_SHIFTED).
MOZC_KEYCAPS: dict[str, str] = {
    "Grave": "`", "Minus": "-", "Equal": "=", "LeftBracket": "[", "RightBracket": "]",
    "Backslash": "\\", "Semicolon": ";", "Quote": "'", "Comma": ",", "Period": ".",
    "Slash": "/",
    **{d: d for d in "0123456789"},
    **{c.upper(): c for c in "abcdefghijklmnopqrstuvwxyz"},
}
US_SHIFTED: dict[str, str] = {
    **dict(zip("`1234567890-=[]\\;',./", "~!@#$%^&*()_+{}|:\"<>?")),
    **{c: c.upper() for c in "abcdefghijklmnopqrstuvwxyz"},
}
MOZC_SKIPPED = ("kVK_JIS_", "Keypad")  # JIS-only and keypad rows (§5)
MOZC_MARKS = {"゛": VOICED_KEY, "゜": SEMI_VOICED_KEY}  # U+309B, U+309C
_MOZC_COMPOSITION = re.compile(r"[ぁ-ゖ][゛゜]")


def parse_mac_kana(text: str) -> dict[str, str]:
    """keycap -> output of Mozc's mac-kana.tsv key rows, keycaps read as §5
    says; `kVK_JIS_*` and `Keypad*` rows are skipped.  BuildError on an
    unknown key name, a row without output, a keycap listed twice, or no
    key rows."""
    out: dict[str, str] = {}
    for line in text.split("\n"):
        if not line:
            continue
        fields = line.split("\t")
        name = fields[0]
        if name.startswith(MOZC_SKIPPED):
            continue
        base = name.removeprefix("Shift ")
        if base not in MOZC_KEYCAPS:
            raise BuildError(f"{MOZC_MAC_KANA}: unknown key name {name!r}")
        cap = MOZC_KEYCAPS[base] if base == name else US_SHIFTED[MOZC_KEYCAPS[base]]
        if len(fields) < 2 or not fields[1]:
            raise BuildError(f"{MOZC_MAC_KANA}: key {name!r} has no output")
        if cap in out:
            raise BuildError(f"{MOZC_MAC_KANA}: keycap {cap!r} is listed twice")
        out[cap] = fields[1]
    if not out:
        raise BuildError(f"{MOZC_MAC_KANA}: no key rows found")
    return out


def parse_mozc_compositions(text: str) -> list[tuple[str, str, str]]:
    """(base, mark, result) of each `base mark<TAB>result` row of Mozc's
    kana.tsv, file order.  BuildError on any other row, or none."""
    out: list[tuple[str, str, str]] = []
    for line in text.split("\n"):
        if not line:
            continue
        fields = line.split("\t")
        if len(fields) < 2 or not _MOZC_COMPOSITION.fullmatch(fields[0]) or not fields[1]:
            raise BuildError(f"{MOZC_KANA}: {line!r} is not a `kana mark<TAB>kana` row")
        out.append((fields[0][0], fields[0][1], fields[1]))
    if not out:
        raise BuildError(f"{MOZC_KANA}: no compositions found")
    return out


def mozc_differences(rows: Sequence[tuple[str, str]], mac_kana: Mapping[str, str],
                     compositions: Sequence[tuple[str, str, str]],
                     romaji_kana: Sequence[str]) -> tuple[list[str], list[str]]:
    """docs/10 §5's Mozc check: (problems, compositions left out).
    (1) each one-key row's key is exactly the keycap mac-kana.tsv maps to its
    kana; (2) the two-key rows are exactly {base key + `[` (゛) or `]` (゜) :
    a kana.tsv composition whose result is in ja_romaji.tsv's kana column}."""
    problems: list[str] = []
    for kana, keys in rows:
        if len(keys) != 1:
            continue
        caps = [cap for cap, out in mac_kana.items() if out == kana]
        if caps != [keys]:
            problems.append(f"{kana}: table {keys!r}, mac-kana.tsv {caps}")
    domain = set("".join(romaji_kana))
    one_key = {kana: keys for kana, keys in rows if len(keys) == 1}
    composed: dict[str, str] = {}
    left_out: list[str] = []
    for base, mark, result in compositions:
        if result not in domain:
            left_out.append(result)
            continue
        if base not in one_key:
            problems.append(f"{result}: its base {base} has no one-key row")
            continue
        composed[result] = one_key[base] + MOZC_MARKS[mark]
    two_key = {kana: keys for kana, keys in rows if len(keys) == 2}
    for kana in sorted(set(two_key) | set(composed)):
        if two_key.get(kana) != composed.get(kana):
            problems.append(f"{kana}: table {two_key.get(kana)!r}, kana.tsv {composed.get(kana)!r}")
    return problems, left_out


def mozc_check(raw: Path, rows: Sequence[tuple[str, str]], romaji_kana: Sequence[str]) -> str:
    """docs/10 §5, §9.1: the Mozc check in both directions when both raw
    files are present at their pins.  Returns the line to print (the result,
    or why the check was skipped); BuildError when the pinned files disagree
    with the table."""
    for name in (MOZC_MAC_KANA, MOZC_KANA):
        path, pin = raw / name, CROSS_CHECK_PINS[name]
        if not path.is_file():
            return (f"[note] ja_kana: the Mozc check skipped: {name} is missing (see "
                    f"scripts/fetch_raw.py {name.removesuffix('.tsv')}); the authored table "
                    "(docs/10 §5) stands")
        got = sha256_file(path)
        if got != pin:
            return (f"[note] ja_kana: the Mozc check skipped: {name} has sha256 {got[:12]}…, "
                    f"not the pin {pin[:12]}… (never used to check); the authored table "
                    "(docs/10 §5) stands")
    mac_kana = parse_mac_kana((raw / MOZC_MAC_KANA).read_text(encoding="utf-8"))
    compositions = parse_mozc_compositions((raw / MOZC_KANA).read_text(encoding="utf-8"))
    problems, left_out = mozc_differences(rows, mac_kana, compositions, romaji_kana)
    if left_out != ["ゔ"]:
        problems.append(f"the compositions left out are {left_out}, not ['ゔ']")
    if problems:
        raise BuildError("ja_kana differs from Mozc: " + "; ".join(problems))
    one = sum(1 for _kana, keys in rows if len(keys) == 1)
    return (f"[..] ja_kana: equal to Mozc @ {MOZC_COMMIT[:8]} in both directions: mac-kana.tsv "
            f"types each of the {one} one-key rows on exactly its key; {len(compositions) - 1} "
            f"of kana.tsv's {len(compositions)} compositions are the two-key rows (ゔ left "
            "out: neither ja surface types it)")


def ja_kana_text(rows: Sequence[tuple[str, str]]) -> str:
    lines = ["# kana\tkeys  (JIS kana on US key positions, docs/10 §5: a voiced kana is "
             "its base key + [, a semi-voiced one + ]; code point order)"]
    lines += [_tsv_row(kana, keys) for kana, keys in rows]
    return "\n".join(lines) + "\n"


def _first_column(text: str) -> list[str]:
    return [line.split("\t", 1)[0] for line in text.split("\n")
            if line and not line.startswith("#")]


def build_ja_kana(ctx: Ctx) -> None:
    """ja_kana.tsv from the §5 constant; every §5 assertion holds against the
    committed ja_romaji.tsv and ja_skk.tsv, and the table equals Mozc's when
    both raws are present at their pins, before anything is written."""
    from keypath.errors import LayoutError
    from keypath.layouts.ja_romaji import kana_to_romaji

    romaji_kana = _first_column((ctx.tables / "ja_romaji.tsv").read_text(encoding="utf-8"))
    skk_rows = _first_column((ctx.tables / "ja_skk.tsv").read_text(encoding="utf-8"))

    def romaji_types(reading: str) -> bool:
        try:
            kana_to_romaji(reading)
        except LayoutError:
            return False
        return True

    with _keypath_tables(ctx.tables):
        facts = ja_kana_facts(JA_KANA, romaji_kana, skk_rows, romaji_types)
    check_ja_kana_facts(facts)
    cross_check = mozc_check(ctx.raw, JA_KANA, romaji_kana)
    ctx.writer.write("ja_kana.tsv", ja_kana_text(JA_KANA))
    print(f"[..] ja_kana: {facts['rows']} rows in code point order, injective; "
          f"{facts['readings']:,} ja_skk.tsv readings ({facts['ja_skk.tsv rows']:,} rows) type to "
          f"{facts['distinct key strings']:,} distinct key strings that parse back; む in "
          f"{facts['readings with む']:,} readings; the fingerprint holds")
    print(cross_check)


# ------------------------------------------------------------ Greek (M17)
# docs/10 §7.1-§7.3, §9.1-§9.3.  Two tables, two targets and the group `el`:
#   el_greek        el_greek.tsv        authored (§7.1); the §7.2 CLDR check
#   el_en_freedict  el_en_freedict.tsv  FreeDict ell-eng 2025.11.23 + wordfreq
# CLDR release-43's Windows keyboard files (CROSS_CHECK_PINS) are
# cross-check sources, never table inputs: the §7.2 derivation runs when both
# are present at their pins, else it is skipped with a note (the authored
# tables stand).

# Windows Greek (KLID 00000408) on US key positions, pinned by docs/10 §7.1,
# in the spec's listing order: the 25 one-key letters, then the 11 accented
# letters, each a dead key and its vowel's key.
EL_GREEK: tuple[tuple[str, str], ...] = (
    ("α", "a"), ("β", "b"), ("γ", "g"), ("δ", "d"), ("ε", "e"), ("ζ", "z"), ("η", "h"),
    ("θ", "u"), ("ι", "i"), ("κ", "k"), ("λ", "l"), ("μ", "m"), ("ν", "n"), ("ξ", "j"),
    ("ο", "o"), ("π", "p"), ("ρ", "r"), ("σ", "s"), ("ς", "w"), ("τ", "t"), ("υ", "y"),
    ("φ", "f"), ("χ", "x"), ("ψ", "c"), ("ω", "v"),
    ("ά", ";a"), ("έ", ";e"), ("ή", ";h"), ("ί", ";i"), ("ό", ";o"), ("ύ", ";y"), ("ώ", ";v"),
    ("ϊ", ":i"), ("ϋ", ":y"), ("ΐ", "Wi"), ("ΰ", "Wy"),
)
# docs/10 §3.2: the el word class, α-ω (U+03B1-U+03C9, ς included) and the
# eleven accented letters.
EL_LETTERS: tuple[str, ...] = (
    tuple(chr(cp) for cp in range(0x03B1, 0x03CA)) + tuple("άέήίόύώϊϋΐΰ"))
# docs/10 §3.1: a-p r-z ; : W
EL_GREEK_ALPHABET = frozenset("abcdefghijklmnoprstuvwxyz;:W")
# §7.1's dead keys by the marks they add (NFD): `;` tonos, `:` (Shift-;)
# dialytika, `W` (Shift-W) dialytika-tonos.
EL_DEAD_KEYS: dict[str, str] = {"\u0301": ";", "\u0308": ":", "\u0308\u0301": "W"}

CLDR_COMMIT = "66d15bfc1b4762b38bf1330319534e237d4670a3"
CLDR_EL = "cldr-el-t-k0-windows.xml"    # keyboards/windows/el-t-k0-windows.xml
CLDR_RU = "cldr-ru-t-k0-windows.xml"    # keyboards/windows/ru-t-k0-windows.xml
CLDR_LICENSE = "cldr-unicode-license.txt"  # unicode-license.txt at that commit
CLDR_SOURCES = {CLDR_EL: "cldr-el-windows", CLDR_RU: "cldr-ru-windows"}  # fetch_raw names
EL_GREEK_NOTE = (
    "(layout pinned by docs/10-v3-spec.md §7.1 (Windows Greek KLID 00000408 on US key "
    "positions), not derived from raw data; cross-checked at build time by the docs/10 §7.2 "
    "derivation from CLDR release-43 @ "
    f"{CLDR_COMMIT} keyboards/windows/el-t-k0-windows.xml (sha256 "
    f"{CROSS_CHECK_PINS[CLDR_EL]}), which also derives ru_jcuken.tsv from "
    f"keyboards/windows/ru-t-k0-windows.xml (sha256 {CROSS_CHECK_PINS[CLDR_RU]}), Unicode, Inc. "
    "License Agreement – Data Files and Software, not table inputs)"
)

# The §7.1 builder assertions, as measured facts (el_greek_facts): the build
# fails unless every one holds.  The fingerprint is docs/10 §1.7's.
EL_GREEK_FACTS: dict[str, object] = {
    "rows": 36,
    "letters outside docs/10 §3.2's 36": [],
    "docs/10 §3.2 letters without a row": [],
    "distinct keys": 36,
    "keys outside the alphabet": [],
    "alphabet keys no row uses": [],
    "one-key rows": 25,
    "accented rows that are not a dead key + their vowel's key": [],
    "key strings that are a prefix of another": [],
    "letters that do not parse back": [],
    "el_greek.keys_by_letter": (
        36, "c1140002eb16e8556ea4d2249f4c504b9e142c1745805dab6467fb34aa9ec8d2"),
}


def el_greek_parse(typed: str, rows: Sequence[tuple[str, str]]) -> str | None:
    """docs/10 §7.1's decode, left to right: a dead key (`;` `:` `W`) must be
    followed by a vowel key it combines with (a two-key row), else the unit
    is malformed; any other key is its letter.  None when malformed."""
    by_keys = {keys: letter for letter, keys in rows}
    dead = {keys[0] for keys in by_keys if len(keys) == 2}
    out: list[str] = []
    i = 0
    while i < len(typed):
        width = 2 if typed[i] in dead else 1
        letter = by_keys.get(typed[i:i + width])
        if letter is None or i + width > len(typed):
            return None
        out.append(letter)
        i += width
    return "".join(out) or None


def el_greek_facts(rows: Sequence[tuple[str, str]]) -> dict[str, object]:
    """The measured value of every EL_GREEK_FACTS assertion."""
    letters = [letter for letter, _keys in rows]
    keys = [k for _letter, k in rows]
    by_letter = dict(rows)
    accented = []
    for letter, typed in rows:
        base, *marks = unicodedata.normalize("NFD", letter)
        if not marks:
            continue
        dead = EL_DEAD_KEYS.get("".join(marks))
        if dead is None or by_letter.get(base) is None or typed != dead + by_letter[base]:
            accented.append(letter)
    return {
        "rows": len(rows),
        "letters outside docs/10 §3.2's 36": sorted(set(letters) - set(EL_LETTERS)),
        "docs/10 §3.2 letters without a row": sorted(set(EL_LETTERS) - set(letters)),
        "distinct keys": len(set(keys)),
        "keys outside the alphabet": sorted(set("".join(keys)) - EL_GREEK_ALPHABET),
        "alphabet keys no row uses": sorted(EL_GREEK_ALPHABET - set("".join(keys))),
        "one-key rows": sum(len(k) == 1 for k in keys),
        "accented rows that are not a dead key + their vowel's key": accented,
        "key strings that are a prefix of another": sorted(
            {a for a in keys for b in keys if a != b and b.startswith(a)}),
        "letters that do not parse back": [
            letter for letter, typed in rows if el_greek_parse(typed, rows) != letter],
        "el_greek.keys_by_letter": map_fingerprint(by_letter),
    }


def check_el_greek_facts(facts: Mapping[str, object],
                         expected: Mapping[str, object] = EL_GREEK_FACTS) -> None:
    """BuildError naming every docs/10 §7.1 assertion that does not hold."""
    wrong = [f"{name} is {facts.get(name)!r}, not {want!r}"
             for name, want in expected.items() if facts.get(name) != want]
    if wrong:
        raise BuildError("el_greek assertions failed: " + "; ".join(wrong))


# docs/10 §7.2: the 47 US key positions (ISO names as CLDR writes them) ->
# (unshifted keycap, shifted keycap).  CLDR's C12 is the key right of `'`,
# the ANSI backslash key.
def _us_key_positions() -> dict[str, tuple[str, str]]:
    rows = (("E", 0, "`1234567890-=", "~!@#$%^&*()_+"),
            ("D", 1, "qwertyuiop[]", "QWERTYUIOP{}"),
            ("C", 1, "asdfghjkl;'\\", "ASDFGHJKL:\"|"),
            ("B", 1, "zxcvbnm,./", "ZXCVBNM<>?"))
    return {f"{row}{first + i:02d}": (base, shifted)
            for row, first, bases, shifts in rows
            for i, (base, shifted) in enumerate(zip(bases, shifts, strict=True))}


US_KEY_POSITIONS: dict[str, tuple[str, str]] = _us_key_positions()
_CLDR_ESCAPE = re.compile(r"\\u\{([0-9A-Fa-f]{1,6})\}")


def _cldr_text(value: str | None, what: str, name: str) -> str:
    """An LDML attribute value with its `\\u{…}` escapes unescaped (XML
    entities are already unescaped by the parser).  BuildError on a missing
    value, a malformed `\\u{` escape or one beyond U+10FFFF."""
    if value is None:
        raise BuildError(f"{name}: a {what} without its value")
    if value.count("\\u{") != len(_CLDR_ESCAPE.findall(value)):
        raise BuildError(f"{name}: malformed \\u{{…}} escape in {value!r}")

    def char(match: re.Match[str]) -> str:
        code = int(match.group(1), 16)
        if code > 0x10FFFF:
            raise BuildError(f"{name}: \\u{{{match.group(1)}}} is beyond U+10FFFF")
        return chr(code)

    return _CLDR_ESCAPE.sub(char, value)


def derive_layout(xml: bytes, letters: Sequence[str], name: str = "LDML") -> dict[str, str]:
    """docs/10 §7.2 over a CLDR `keyboards/windows` LDML file: each letter ->
    its keys, in `letters` order.
    (1) only `<keyMap>` without `modifiers` (the base map) and
        `<keyMap modifiers="shift">` are read;
    (2) each `<map iso="P" to="S"/>` whose P is one of the 47 US positions
        gives S the US keycap of P, unshifted in the base map and shifted in
        the shift map (every other position, B00 and A03 among them, gives
        nothing); XML entities and `\\u{…}` are unescaped; a character both
        maps produce takes the base map's keycap, and within a map the
        first occurrence wins;
    (3) `<transform from="F" to="T"/>` gives T the concatenated keycaps of
        F's characters, the first such transform winning; one with a
        character that has no keycap from (2) is ignored;
    (4) a letter's keys are its keycap, else its transform keys; a letter
        with neither is a BuildError (as is malformed XML or a `map` or
        `transform` missing an attribute)."""
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise BuildError(f"{name}: not well-formed XML ({exc})") from None
    keycaps: dict[str, str] = {}
    for modifiers, layer in ((None, 0), ("shift", 1)):
        caps: dict[str, str] = {}
        for key_map in root.iter("keyMap"):
            if key_map.get("modifiers") != modifiers:
                continue
            for entry in key_map.iter("map"):
                iso = _cldr_text(entry.get("iso"), "map iso", name)
                produced = _cldr_text(entry.get("to"), "map to", name)
                if iso in US_KEY_POSITIONS:
                    caps.setdefault(produced, US_KEY_POSITIONS[iso][layer])
        for produced, cap in caps.items():
            keycaps.setdefault(produced, cap)  # the base map's keycap wins
    transformed: dict[str, str] = {}
    for transform in root.iter("transform"):
        source = _cldr_text(transform.get("from"), "transform from", name)
        result = _cldr_text(transform.get("to"), "transform to", name)
        if not source:
            raise BuildError(f"{name}: a transform from the empty string to {result!r}")
        if all(ch in keycaps for ch in source):
            transformed.setdefault(result, "".join(keycaps[ch] for ch in source))
    out: dict[str, str] = {}
    missing: list[str] = []
    for letter in letters:
        if letter in keycaps:
            out[letter] = keycaps[letter]
        elif letter in transformed:
            out[letter] = transformed[letter]
        else:
            missing.append(letter)
    if missing:
        raise BuildError(f"{name}: no keycap and no transform types {' '.join(missing)}")
    return out


def read_letter_table(text: str, name: str) -> list[tuple[str, str]]:
    """(letter, keys) rows of a `letter<TAB>keys` table text, file order.
    BuildError on any other row."""
    rows: list[tuple[str, str]] = []
    for line in text.split("\n"):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 2 or not fields[0] or not fields[1]:
            raise BuildError(f"{name}: {line!r} is not a `letter<TAB>keys` row")
        rows.append((fields[0], fields[1]))
    return rows


def _layout_differences(table: str, derived: Mapping[str, str],
                        rows: Sequence[tuple[str, str]]) -> list[str]:
    want = dict(rows)
    return [f"{table} {letter}: table {want.get(letter)!r}, CLDR {derived.get(letter)!r}"
            for letter in sorted(set(want) | set(derived))
            if want.get(letter) != derived.get(letter)]


def cldr_check(raw: Path, el_rows: Sequence[tuple[str, str]],
               ru_rows: Sequence[tuple[str, str]]) -> str:
    """docs/10 §7.2, §9.1: derive_layout(el-t-k0-windows.xml, the 36 letters)
    equals el_greek.tsv and derive_layout(ru-t-k0-windows.xml, а-я ё) equals
    ru_jcuken.tsv (33/33), when both CLDR files are present at their pins.
    Returns the line to print (the result, or why the check was skipped);
    BuildError when the pinned files disagree with a table."""
    for file in (CLDR_EL, CLDR_RU):
        path, pin = raw / file, CROSS_CHECK_PINS[file]
        if not path.is_file():
            return (f"[note] el_greek: the CLDR check skipped: {file} is missing (see "
                    f"scripts/fetch_raw.py {CLDR_SOURCES[file]}); the authored tables (docs/10 "
                    "§7.1, docs/07 §7) stand")
        got = sha256_file(path)
        if got != pin:
            return (f"[note] el_greek: the CLDR check skipped: {file} has sha256 {got[:12]}…, "
                    f"not the pin {pin[:12]}… (never used to check); the authored tables "
                    "(docs/10 §7.1, docs/07 §7) stand")
    greek = derive_layout((raw / CLDR_EL).read_bytes(), [letter for letter, _k in el_rows],
                          CLDR_EL)
    russian = derive_layout((raw / CLDR_RU).read_bytes(), RU_LETTERS, CLDR_RU)
    problems = (_layout_differences("el_greek.tsv", greek, el_rows)
                + _layout_differences("ru_jcuken.tsv", russian, ru_rows))
    if problems:
        raise BuildError("the CLDR derivation (docs/10 §7.2) differs: " + "; ".join(problems))
    return (f"[..] el_greek: CLDR release-43 @ {CLDR_COMMIT[:8]} derives el_greek.tsv from "
            f"el-t-k0-windows.xml ({len(greek)}/{len(el_rows)}) and ru_jcuken.tsv from "
            f"ru-t-k0-windows.xml ({len(russian)}/{len(ru_rows)})")


def el_greek_text(rows: Sequence[tuple[str, str]]) -> str:
    lines = ["# letter\tkeys  (Windows Greek KLID 00000408 on US key positions, docs/10 §7.1: "
             "; is the tonos dead key, : (Shift-;) dialytika, W (Shift-W) dialytika-tonos; "
             "q types the Greek question mark and no letter)"]
    lines += [_tsv_row(letter, keys) for letter, keys in rows]
    return "\n".join(lines) + "\n"


def build_el_greek(ctx: Ctx) -> None:
    """el_greek.tsv from the §7.1 constant; every §7.1 assertion holds, and
    the §7.2 CLDR derivation reproduces it and the committed ru_jcuken.tsv
    when both CLDR files are present at their pins, before anything is
    written."""
    facts = el_greek_facts(EL_GREEK)
    check_el_greek_facts(facts)
    ru_rows = read_letter_table(
        (ctx.tables / "ru_jcuken.tsv").read_text(encoding="utf-8"), "ru_jcuken.tsv")
    cross_check = cldr_check(ctx.raw, EL_GREEK, ru_rows)
    ctx.writer.write("el_greek.tsv", el_greek_text(EL_GREEK))
    print(f"[..] el_greek: {facts['rows']} letters in docs/10 §7.1's order, "
          f"{facts['one-key rows']} on one key and the accented ones on a dead key + their "
          "vowel's key; injective and prefix-free, every letter parses back; the "
          "fingerprint holds")
    print(cross_check)


EL_EN_FREEDICT_NOTE = (
    "(Zipf(el) millis (wordfreq zipf_frequency, which folds ς to σ) and the el→en order baked "
    "with wordfreq==3.1.1; the en→el order is derived at load)"
)
EL_RETRIEVED = "2026-09-29"
ELL_ENG_RELEASE = "2025.11.23"
ELL_ENG_URL = (
    "https://download.freedict.org/dictionaries/ell-eng/2025.11.23/"
    "freedict-ell-eng-2025.11.23.src.tar.xz"
)
ELL_ENG_TARBALL_SHA512 = (
    "61b64a5a89cc32f42ae99d9de14c38b6683fcdacc645aa1693d2f37c5944e49a"
    "b1a221138442c7fda0369f05c586f45567560dc606786a66dc0be15ab2c70300"
)
ELL_ENG_TARBALL_SHA256 = "3a102b1a72b5b7773dcd3669bc14c3e5d0df04616b525dca96c82d0d79ab17ef"

# §7.3 headwords: the whole NFC orth is one el word of docs/10 §3.2 (α-ω, ς
# included, and ά έ ή ί ό ύ ώ ϊ ϋ ΐ ΰ); capitals, polytonic letters,
# hyphenated and multiword entries fail.
_EL_HEADWORD = re.compile(r"[α-ωάέήίόύώϊϋΐΰ]+")
# §7.3: a translation with a character in Greek and Coptic (U+0370-U+03FF) or
# Greek Extended (U+1F00-U+1FFF) is dropped; fixed ranges, as for Cyrillic.
EL_GREEK_RANGES: tuple[tuple[int, int], ...] = ((0x0370, 0x03FF), (0x1F00, 0x1FFF))

# The §7.3 builder assertions, as measured facts (el_en_facts): the build
# fails unless every one holds.  The fingerprints are docs/10 §1.7's, over
# the maps keypath.tables' el_en loader derives from the table text.
EL_EN_FACTS: dict[str, object] = {
    "entries": 41_714,
    "kept_entries": 34_526,
    "headwords": 34_405,
    "with_translations": 34_383,
    "translations": 51_205,
    "el_en.translations_by_el": (
        34_383, "da6edb75fb6038fa93801724892d73cf62065bb72f40c62ea0a80b5ddce9d410"),
    "el_en.zipf_by_el": (
        34_383, "cb8304e56f19b7d5fe6ed7078646d42146d2536662deb0561dcc2292c591c233"),
    "el_en.candidates_by_en": (
        35_854, "f676f237c7e55981cd23d4754e15f57e6df82fef449f2e04fe3ed5f7696c7269"),
}


def contains_greek(text: str) -> bool:
    return any(lo <= ord(ch) <= hi for ch in text for lo, hi in EL_GREEK_RANGES)


def keeps_ell_eng_headword(orth: str) -> bool:
    """§7.3: keep an entry iff its NFC form/orth fully matches
    ^[α-ωάέήίόύώϊϋΐΰ]+$."""
    return _EL_HEADWORD.fullmatch(unicodedata.normalize("NFC", orth)) is not None


def clean_ell_eng_translation(text: str) -> str | None:
    """One §7.3 translation, cleaned as for rus-eng (escaped markup tags
    removed, en-normalized, the spaces at either end trimmed); None (dropped)
    if the result is empty or contains a Greek character (EL_GREEK_RANGES),
    '/' or a tab."""
    from keypath.normalize import normalize

    out = normalize(_MARKUP_TAG.sub("", text), "en").strip(" ")
    if not out or contains_greek(out) or "/" in out or "\t" in out:
        return None
    return out


def ell_eng_lexicon(entries: Sequence[tuple[str, Sequence[str]]]) -> dict[str, list[str]]:
    """§7.3: rus_eng_lexicon's merge with the ell-eng headword class and
    translation cleanup."""
    return rus_eng_lexicon(entries, keeps_ell_eng_headword, clean_ell_eng_translation)


def el_zipf_millis(word: str) -> int:
    """§7.3: round(1000 × wordfreq 3.1.1 zipf_frequency(w, 'el')), the API
    form (it folds ς to σ; the exact-lookup dict has no ς key at all)."""
    from wordfreq import zipf_frequency

    return round(zipf_frequency(word, "el") * 1000)


def el_en_freedict_text(rows: Sequence[RuEnRow]) -> str:
    lines = ["# el\tzipf_el_millis\ten translations ('/'-joined; FreeDict ell-eng "
             f"{ELL_ENG_RELEASE}, docs/10 §7.3: en Zipf desc, tie lexicographic)"]
    lines += [_tsv_row(word, str(zipf), "/".join(translations)) for word, zipf, translations in rows]
    return "\n".join(lines) + "\n"


def el_en_loaded_fingerprints(text: str) -> dict[str, tuple[int, str]]:
    """docs/10 §1.7's three el_en fingerprints, over the maps keypath.tables'
    el_en loader (the one the runtime uses) derives from `text`, read from a
    private temporary file without the loader's path-keyed cache."""
    from keypath import tables as keypath_tables

    with tempfile.TemporaryDirectory(prefix="keypath-el-en-") as tmp:
        path = Path(tmp) / "el_en_freedict.tsv"
        path.write_bytes(text.encode("utf-8"))
        table = keypath_tables._load_el_en.__wrapped__(str(path))
    return {
        "el_en.translations_by_el": map_fingerprint(table.translations_by_el),
        "el_en.zipf_by_el": map_fingerprint(table.zipf_by_el),
        "el_en.candidates_by_en": map_fingerprint(table.candidates_by_en),
    }


def el_en_facts(entries: Sequence[tuple[str, Sequence[str]]],
                rows: Sequence[RuEnRow], text: str) -> dict[str, object]:
    """The measured value of every EL_EN_FACTS assertion."""
    return {
        **rus_eng_stats(entries, keeps_ell_eng_headword, clean_ell_eng_translation),
        "translations": sum(len(translations) for _w, _z, translations in rows),
        **el_en_loaded_fingerprints(text),
    }


def check_el_en_facts(facts: Mapping[str, object],
                      expected: Mapping[str, object] = EL_EN_FACTS) -> None:
    """BuildError naming every docs/10 §7.3 assertion that does not hold."""
    wrong = [f"{name} is {facts.get(name)!r}, not {want!r}"
             for name, want in expected.items() if facts.get(name) != want]
    if wrong:
        raise BuildError("el_en_freedict assertions failed: " + "; ".join(wrong))


def build_el_en_freedict(ctx: Ctx) -> None:
    """el_en_freedict.tsv from the pinned ell-eng.tei (docs/10 §7.3): the
    rus-eng parse and merge with §7.3's headword class and cleanup, the
    el→en order (en Zipf desc, tie lexicographic) and Zipf(el) baked; every
    §7.3 count and §1.7 fingerprint holds before anything is written."""
    entries = parse_rus_eng_tei((ctx.raw / "ell-eng.tei").read_bytes(), "ell-eng.tei")
    rows = ru_en_freedict_rows(ell_eng_lexicon(entries), en_zipf_millis, el_zipf_millis)
    text = el_en_freedict_text(rows)
    facts = el_en_facts(entries, rows, text)
    check_el_en_facts(facts)
    ctx.writer.write("el_en_freedict.tsv", text)
    print(f"[..] el_en_freedict: {facts['entries']:,} TEI entries, {facts['kept_entries']:,} kept "
          f"over {facts['headwords']:,} headwords, {facts['with_translations']:,} with "
          f"translations ({facts['translations']:,} translations; "
          f"{sum(1 for _w, z, _t in rows if z == 0):,} headwords with Zipf(el) 0); the three "
          "fingerprints hold")


def _el_freedict_source(ctx: Ctx | None) -> str:
    return (
        "## Source: FreeDict ell-eng (el↔en; en→el derived as reverse index)\n"
        "\n"
        f"- url: {ELL_ENG_URL}\n"
        f"- release: {ELL_ENG_RELEASE} (TEI source; WikDict, from Wiktionary via DBnary)\n"
        f"- retrieved: {EL_RETRIEVED}\n"
        "- license: CC BY-SA 3.0\n"
        f"- tarball sha512 (as published in freedict-database.json): {ELL_ENG_TARBALL_SHA512}\n"
        f"- tarball sha256: {ELL_ENG_TARBALL_SHA256}\n"
        f"- raw sha256 (ell-eng.tei): {RAW_PINS['ell-eng.tei']}\n"
        "- ordering: wordfreq==3.1.1 zipf_frequency, en for the el→en order and el for the "
        "en→el order, Zipf baked at build\n"
    )


_WORD_CSV = "libchewing-data/dict/chewing/word.csv"
_TSI_CSV = "libchewing-data/dict/chewing/tsi.csv"

# Build order is this order.  The v1.0 targets are verify-only: every
# output is listed in the v1.0 edition, so the write guard refuses them.
TARGETS: dict[str, Target] = {
    t.name: t
    for t in (
        Target("zh_chars", ("zh_chars.tsv",), build_zh_chars, raws=(_WORD_CSV, _TSI_CSV)),
        Target("zh_phrases", ("zh_phrases.tsv",), build_zh_phrases, raws=(_WORD_CSV, _TSI_CSV)),
        Target("zh_daqian", ("zh_daqian.tsv",), build_zh_daqian),
        Target(
            "zh_en_cedict", ("zh_en_cedict.tsv",), build_zh_en_cedict,
            raws=("cedict_ts.u8", _WORD_CSV, _TSI_CSV),
        ),
        Target("ja_romaji", ("ja_romaji.tsv",), build_ja_romaji),
        Target("es_accent", ("es_accent.tsv",), build_es_accent),
        Target(
            "ja_skk", ("ja_skk.tsv",), build_ja_skk,
            raws=("SKK-JISYO.L",), inputs=("ja_romaji.tsv",),
        ),
        Target("ja_en_jmdict", ("ja_en_jmdict.tsv",), build_ja_en_jmdict,
               raws=("jmdict-eng-3.6.2.json",)),
        Target(
            "es_en_freedict", ("es_en_freedict.tsv",), build_es_en_freedict,
            raws=("spa-eng.tei",), tools=("wordfreq",),
        ),
        # M8 (docs/07 §5): derived from the committed zh_chars.tsv; the
        # pinned CC-CEDICT raw is a check when present, never an input.
        Target(
            "zh_pinyin", ("zh_pinyin.tsv",), build_zh_pinyin,
            inputs=("zh_chars.tsv",), notes={"zh_pinyin.tsv": (ZH_PINYIN_NOTE,)},
        ),
        # M9 (docs/07 §6): build them together with the group name `ko`.
        Target(
            "ko_dubeolsik", ("ko_dubeolsik.tsv",), build_ko_dubeolsik,
            notes={"ko_dubeolsik.tsv": (KO_DUBEOLSIK_NOTE,)},
        ),
        Target(
            "ko_hanja", ("ko_hanja.tsv", "ko_hanja_readings.tsv"), build_ko_hanja,
            raws=("hanja.txt",), source_block=_ko_hanja_source,
            notes={"ko_hanja.tsv": (KO_HANJA_NOTE,),
                   "ko_hanja_readings.tsv": (KO_HANJA_READINGS_NOTE,)},
        ),
        Target(
            "ko_en_kengdic", ("ko_en_kengdic.tsv",), build_ko_en_kengdic,
            raws=("kengdic.tsv",), tools=("wordfreq",), source_block=_ko_kengdic_source,
            notes={"ko_en_kengdic.tsv": (KO_KENGDIC_NOTE,)},
        ),
        # M10 (docs/07 §7): build them together with the group name `ru`.
        Target(
            "ru_jcuken", ("ru_jcuken.tsv",), build_ru_jcuken,
            notes={"ru_jcuken.tsv": (RU_JCUKEN_NOTE,)},
        ),
        Target(
            "ru_en_freedict", ("ru_en_freedict.tsv",), build_ru_en_freedict,
            raws=("rus-eng.tei",), tools=("wordfreq",), source_block=_ru_freedict_source,
            notes={"ru_en_freedict.tsv": (RU_EN_FREEDICT_NOTE,)},
        ),
        # M13 (docs/10 §4.1, §9.3): Unihan kCangjie over the committed
        # zh_chars.tsv.  It adds the Unihan source block, which also pins the
        # kCantonese lines for M16's zh_jyutping (whose target adds no block).
        Target(
            "zh_cangjie", ("zh_cangjie.tsv",), build_zh_cangjie,
            raws=("unihan-kCangjie.txt",), inputs=("zh_chars.tsv",),
            source_block=_unihan_source, notes={"zh_cangjie.tsv": (ZH_CANGJIE_NOTE,)},
        ),
        # M15 (docs/10 §6.1-§6.2, §9.3): authored here, no raw input; the
        # §6.7 wordfreq coverage check runs when wordfreq==3.1.1 is present.
        # vi_vni.tsv is its own target, reading the listed vi_syllables.tsv.
        Target(
            "vi", ("vi_syllables.tsv", "vi_telex.tsv"), build_vi,
            notes={"vi_syllables.tsv": (VI_SYLLABLES_NOTE,), "vi_telex.tsv": (VI_TELEX_NOTE,)},
        ),
        # M15 stretch (docs/10 §6.1, §9.3): VNI, authored here, over the G
        # of the listed vi_syllables.tsv (a committed input, so a later
        # builder invocation than `vi`).
        Target(
            "vi_vni", ("vi_vni.tsv",), build_vi_vni, inputs=("vi_syllables.tsv",),
            notes={"vi_vni.tsv": (VI_VNI_NOTE,)},
        ),
        # M16 (docs/10 §4.3, §9.3): ETen, authored here; checked against the
        # committed zh_daqian.tsv (symbol set, order) and zh_chars.tsv (the
        # 1,412 readings), and against libchewing's et.rs when present (a
        # cross-check source, CROSS_CHECK_PINS, never a raw input).
        Target(
            "zh_eten", ("zh_eten.tsv",), build_zh_eten, inputs=("zh_daqian.tsv", "zh_chars.tsv"),
            notes={"zh_eten.tsv": (ZH_ETEN_NOTE,)},
        ),
        # M16 (docs/10 §4.4, §9.3): Unihan kCantonese over the committed
        # zh_chars.tsv.  M13's Unihan source block already pins these lines,
        # so this target adds only its table entry.
        Target(
            "zh_jyutping", ("zh_jyutping.tsv",), build_zh_jyutping,
            raws=("unihan-kCantonese.txt",), inputs=("zh_chars.tsv",),
            notes={"zh_jyutping.tsv": (ZH_JYUTPING_NOTE,)},
        ),
        # M16 (docs/10 §5, §9.3): JIS kana, authored here; checked against the
        # committed ja_romaji.tsv (the kana domain, typeability) and
        # ja_skk.tsv (every reading types and parses back), and against Mozc
        # when present (cross-check sources, CROSS_CHECK_PINS, never raws).
        Target(
            "ja_kana", ("ja_kana.tsv",), build_ja_kana, inputs=("ja_romaji.tsv", "ja_skk.tsv"),
            notes={"ja_kana.tsv": (JA_KANA_NOTE,)},
        ),
        # M17 (docs/10 §7.1-§7.3, §9.3): build them together with the group
        # name `el`.  el_greek is authored here (no raw input); the §7.2 CLDR
        # derivation (cross-check sources, CROSS_CHECK_PINS, never raws) also
        # re-derives the committed ru_jcuken.tsv when both files are present.
        Target(
            "el_greek", ("el_greek.tsv",), build_el_greek, inputs=("ru_jcuken.tsv",),
            notes={"el_greek.tsv": (EL_GREEK_NOTE,)},
        ),
        Target(
            "el_en_freedict", ("el_en_freedict.tsv",), build_el_en_freedict,
            raws=("ell-eng.tei",), tools=("wordfreq",), source_block=_el_freedict_source,
            notes={"el_en_freedict.tsv": (EL_EN_FREEDICT_NOTE,)},
        ),
    )
}

# A group name builds its targets together (docs/07 §1.8 names `ko`).
TARGET_GROUPS: dict[str, tuple[str, ...]] = {
    "ko": ("ko_dubeolsik", "ko_hanja", "ko_en_kengdic"),
    "ru": ("ru_jcuken", "ru_en_freedict"),
    "el": ("el_greek", "el_en_freedict"),
}


# ---------------------------------------------------------- availability

class _Inputs:
    """Checks raw inputs, tools and committed inputs (hashing each once)."""

    def __init__(self, raw: Path, tables: Path, listed: Mapping[str, tuple[str, tuple[str, ...]]]):
        self.raw = raw
        self.tables = tables
        self.listed = listed
        self._sha: dict[Path, str] = {}

    def sha(self, path: Path) -> str:
        if path not in self._sha:
            self._sha[path] = sha256_file(path)
        return self._sha[path]

    def committed_problem(self, name: str) -> str | None:
        path = self.tables / name
        if name not in self.listed:
            return f"committed input {name} is not listed in any manifest"
        if not path.is_file():
            return f"committed table {name} is missing"
        sha, where = self.listed[name]
        if self.sha(path) != sha:
            return f"committed table {name} does not match {where[0]}"
        return None

    def unavailable(self, target: Target) -> str | None:
        """Why `target` cannot be (re)built here, or None."""
        for rel in target.raws:
            path = self.raw / rel
            if not path.is_file():
                return f"raw input {rel} is missing (see scripts/fetch_raw.py)"
            if rel in RAW_LINE_COUNTS:  # the count first, then the hash
                lines = path.read_bytes().count(b"\n")
                if lines != RAW_LINE_COUNTS[rel]:
                    return (
                        f"raw input {rel} has {lines:,} lines, not the pinned "
                        f"{RAW_LINE_COUNTS[rel]:,} (never used to build or check)"
                    )
            got = self.sha(path)
            if got != RAW_PINS[rel]:
                return (
                    f"raw input {rel} has sha256 {got[:12]}…, not the pin "
                    f"{RAW_PINS[rel][:12]}… (never used to build or check)"
                )
        for dist in target.tools:
            try:
                have = importlib.metadata.version(dist)
            except importlib.metadata.PackageNotFoundError:
                have = "not installed"
            if have != TOOL_PINS[dist]:
                return f"build tool {dist}=={TOOL_PINS[dist]} required ({have})"
        for name in target.inputs:
            problem = self.committed_problem(name)
            if problem:
                return problem
        return None


# -------------------------------------------------------------- verify mode

def verify(tables: Path, raw: Path) -> int:
    try:
        listed = listed_tables(tables)
    except BuildError as exc:
        print(f"[FAIL] {exc}")
        return EXIT_FAIL
    inputs = _Inputs(raw, tables, listed)
    failures: list[str] = []
    rebuilt = skipped = 0

    def fail(message: str) -> None:
        failures.append(message)
        print(f"[FAIL] {message}")

    producers = {out: t.name for t in TARGETS.values() for out in t.outputs}
    for name, (sha, where) in listed.items():
        if name not in producers:
            fail(f"{name} (listed in {', '.join(where)}) has no builder target")
        problem = inputs.committed_problem(name)
        if problem:
            fail(problem)

    with tempfile.TemporaryDirectory(prefix="keypath-verify-") as tmp:
        out = Path(tmp)
        ctx = Ctx(raw=raw, tables=tables, writer=TableWriter(out, frozen={}))
        for target in TARGETS.values():
            if not any(o in listed for o in target.outputs):
                print(f"[note] {target.name}: not in any manifest yet "
                      f"(build it with: build_tables.py {target.name})")
                continue
            reason = inputs.unavailable(target)
            if reason:
                skipped += 1
                print(f"[skip] {target.name}: {reason}")
                continue
            try:
                target.build(ctx)
            except BuildError as exc:  # a target's own checks (e.g. zh_pinyin (a)-(c))
                fail(f"{target.name}: {exc}")
                continue
            for o in target.outputs:
                if o not in listed:
                    fail(f"{target.name} outputs {o}, which no manifest lists")
                    continue
                got = sha256_file(out / o)
                want = listed[o][0]
                if got == want:
                    rebuilt += 1
                    print(f"[ok] {o}: rebuilt byte-identically ({got[:12]}…)")
                else:
                    fail(f"{o}: rebuilt sha256 {got[:12]}… != recorded {want[:12]}…")
    print(f"verify: {rebuilt} rebuilt identical, {skipped} target(s) skipped, "
          f"{len(failures)} failure(s)")
    return EXIT_FAIL if failures else 0


# -------------------------------------------------------------- target mode

def append_to_versions(
    old: str,
    sources: Sequence[str],
    entries: Sequence[tuple[str, str, Sequence[str]]],
) -> str:
    """The new VERSIONS.md text: `old` with new source blocks after the
    existing ones (just before `## Processed tables`) and new entries
    (file, sha256, note lines) after the existing entries.  Every existing
    line is kept byte-identically and in order (07 §1.8)."""
    existing = parse_manifest(old.encode("utf-8"), CURRENT_MANIFEST)
    lines = old.split("\n")
    idx = lines.index(SECTION_HEADING)  # exactly one: parse_manifest checked
    end = next(
        (i for i in range(idx + 1, len(lines)) if lines[i].startswith("## ")), len(lines)
    )
    last = end - 1
    while last > idx and lines[last] == "":
        last -= 1
    titles = {line for line in lines if line.startswith("## Source: ")}
    source_lines: list[str] = []
    for block in sources:
        block_lines = block.rstrip("\n").split("\n")
        if not block_lines[0].startswith("## Source: "):
            raise BuildError(f"source block must start with '## Source: ': {block_lines[0]!r}")
        if block_lines[0] in titles:
            raise BuildError(f"duplicate source block {block_lines[0]!r}")
        if not any(line.startswith("- license: ") for line in block_lines):
            raise BuildError(f"source block {block_lines[0]!r} has no '- license:' line")
        titles.add(block_lines[0])
        source_lines += block_lines + [""]
    entry_lines: list[str] = []
    for file, sha, notes in entries:
        if file in existing:
            raise FrozenTableError(f"refusing to re-list {file}: already in {CURRENT_MANIFEST}")
        entry_lines.append(f"- {file}: {sha}")
        entry_lines += [f"  {note}" for note in notes]
    new = "\n".join(
        lines[:idx] + source_lines + lines[idx : last + 1] + entry_lines + lines[last + 1 :]
    )
    parsed = parse_manifest(new.encode("utf-8"), CURRENT_MANIFEST)
    for file, sha in existing.items():  # belt and braces: nothing dropped or re-hashed
        assert parsed[file] == sha, file
    return new


EDITION_PREFIX_HEX = 12  # kp1's edition prefix: 6 bytes (docs/10 §1.4, §2.2)


def accepted_prefixes(tables: Path) -> set[str]:
    """The kp1 edition prefixes (12 hex digits) of every manifest under
    `tables`: VERSIONS.md and each edition file."""
    return {
        hashlib.sha256(path.read_bytes()).hexdigest()[:EDITION_PREFIX_HEX]
        for _name, path in manifest_files(tables)
    }


def unique_edition_prefix(text: str, taken: set[str]) -> str:
    """docs/10 §1.4: a manifest whose kp1 prefix (the first 6 bytes of its
    sha256) collides with an accepted edition's is not frozen as is.  The
    first of `  (edition prefix salt n: docs/10 §1.4)`, n = 1, 2, …, whose
    manifest has a prefix outside `taken` is appended as a note line (07
    §1.4) after the newest entry's lines; `text` is returned unchanged when
    its prefix is already free."""

    def prefix(candidate: str) -> str:
        return hashlib.sha256(candidate.encode("utf-8")).hexdigest()[:EDITION_PREFIX_HEX]

    if prefix(text) not in taken:
        return text
    lines = text.split("\n")
    idx = lines.index(SECTION_HEADING)
    end = next(
        (i for i in range(idx + 1, len(lines)) if lines[i].startswith("## ")), len(lines)
    )
    last = end - 1
    while last > idx and lines[last] == "":
        last -= 1
    salt = 1
    while True:
        note = f"  (edition prefix salt {salt}: docs/10 §1.4)"
        candidate = "\n".join(lines[: last + 1] + [note] + lines[last + 1 :])
        if prefix(candidate) not in taken:
            entries = parse_manifest(candidate.encode("utf-8"), CURRENT_MANIFEST)
            assert dict(entries) == dict(parse_manifest(text.encode("utf-8"), CURRENT_MANIFEST))
            return candidate
        salt += 1


def build_targets(names: Sequence[str], tables: Path, raw: Path) -> int:
    try:
        listed = listed_tables(tables)
    except BuildError as exc:
        print(f"refusing to build: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    frozen = {file: where for file, (_sha, where) in listed.items()}
    selected = [t for t in TARGETS.values() if t.name in names]
    refused = [(o, frozen[o]) for t in selected for o in t.outputs if o in frozen]
    for file, where in refused:
        print(
            f"refusing to write {file}: it is listed in {', '.join(where)} and "
            "tables are immutable (docs/07 §1.7-§1.8); verify it with no target",
            file=sys.stderr,
        )
    if refused:
        return EXIT_REFUSED
    guard = TableWriter(tables, frozen)
    try:
        check_versions_writable(tables)
        for target in selected:
            for o in target.outputs:
                guard.check(o)
    except FrozenTableError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_REFUSED
    inputs = _Inputs(raw, tables, listed)
    for target in selected:
        reason = inputs.unavailable(target)
        if reason:
            print(f"cannot build {target.name}: {reason}", file=sys.stderr)
            return EXIT_FAIL

    versions_path = tables / CURRENT_MANIFEST
    old = versions_path.read_bytes()
    edition_shas = {
        hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in manifest_files(tables)
        if name.startswith(f"{EDITIONS_DIR}/")
    }
    if hashlib.sha256(old).hexdigest() not in edition_shas:
        print(f"[note] the current {CURRENT_MANIFEST} is not a frozen edition; keys "
              "minted against it will stop decoding once it changes (docs/07 §1.3)")
    try:
        with tempfile.TemporaryDirectory(prefix="keypath-build-") as tmp:
            ctx = Ctx(raw=raw, tables=tables, writer=TableWriter(Path(tmp), frozen))
            for target in selected:
                target.build(ctx)
            new_entries: list[tuple[str, str, Sequence[str]]] = []
            for target in selected:
                for o in target.outputs:
                    data = (Path(tmp) / o).read_bytes()
                    guard.write_bytes(o, data)
                    new_entries.append((o, hashlib.sha256(data).hexdigest(), target.notes.get(o, ())))
                    print(f"[ok] {o}: {new_entries[-1][1]}")
            sources = [t.source_block(ctx) for t in selected if t.source_block is not None]
        new_text = append_to_versions(old.decode("utf-8"), sources, new_entries)
        new_text = unique_edition_prefix(new_text, accepted_prefixes(tables))
    except FrozenTableError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_REFUSED
    except BuildError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return EXIT_FAIL
    try:
        check_versions_writable(tables)  # re-checked right before the write
    except FrozenTableError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_REFUSED
    atomic_write(versions_path, new_text.encode("utf-8"))
    print(f"[ok] {CURRENT_MANIFEST} appended; tables_sha256 = "
          f"{hashlib.sha256(new_text.encode('utf-8')).hexdigest()}")
    return 0


# ---------------------------------------------------------------------- main

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_tables.py",
        description="Verify the committed tables (no target) or build new ones.",
        epilog=f"targets: {', '.join(TARGETS)}; groups: "
        + "; ".join(f"{g} = {' '.join(ts)}" for g, ts in TARGET_GROUPS.items()),
    )
    parser.add_argument("targets", nargs="*", metavar="TARGET",
                        help="tables to build (none: verify mode)")
    parser.add_argument("--tables-dir", type=Path, default=None,
                        help="tables root (default: KEYPATH_TABLES, else the repo's tables/)")
    parser.add_argument("--raw-dir", type=Path, default=None,
                        help="raw inputs (default: <tables-dir>/raw)")
    args = parser.parse_args(argv)
    unknown = [t for t in args.targets if t not in TARGETS and t not in TARGET_GROUPS]
    if unknown:
        parser.error(f"unknown target(s): {', '.join(unknown)}; known: "
                     f"{', '.join([*TARGETS, *TARGET_GROUPS])}")
    tables = args.tables_dir if args.tables_dir is not None else tables_dir()
    raw = args.raw_dir if args.raw_dir is not None else tables / "raw"
    if not args.targets:
        return verify(tables, raw)
    names = [name for t in args.targets for name in TARGET_GROUPS.get(t, (t,))]
    return build_targets(list(dict.fromkeys(names)), tables, raw)


if __name__ == "__main__":
    raise SystemExit(main())
