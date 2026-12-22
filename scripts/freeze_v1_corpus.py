#!/usr/bin/env python3
"""Mint the frozen v1.0 key corpus + derived-order fingerprints (docs/07 §1.2).

    .venv/bin/python scripts/freeze_v1_corpus.py            # mint (once, ever)
    .venv/bin/python scripts/freeze_v1_corpus.py --check    # re-mint in memory, compare

Writes, into tests/golden/keys-v1.0/:

* ``corpus.json`` — cases ``{id, description, exercises, plaintext,
  source_language, encode_kwargs, ciphertext, key, leakage, choices,
  summary}`` covering every v1.0 path.  Units deliberately select NON-ZERO
  candidates, including members (preferably the last member) of
  frequency-TIE groups, found programmatically below: a rank-0-only corpus
  is blind to candidate reordering.  ``choices`` lists every keyed choice
  the decoder makes (edge, the value it looked up, the index taken, the
  candidate-set size, and whether the chosen candidate sits in a tie group
  of the edge's canonical sort key).
* ``derived-order.json`` — sha256 fingerprints of every candidate map the
  v1.0 loaders derive (see tests/golden_fingerprint.py for the canonical
  serialization) plus mockmt-1 output over a fixed ~200-string sample.

This script is only meaningful against the UNTOUCHED v1.0 code: it refuses
to run if ``keypath/`` differs from tag v1.0 or tables/VERSIONS.md is not
the v1.0 edition.  It never overwrites an existing corpus: the files are
append-only goldens and are never regenerated (docs/07 §1.9).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import golden_fingerprint as gf  # noqa: E402

from keypath import mockmt, walk  # noqa: E402
from keypath.errors import KeypathError  # noqa: E402
from keypath.keyspec import validate_key  # noqa: E402
from keypath.normalize import normalize  # noqa: E402
from keypath.tables import (  # noqa: E402
    _rows,
    cedict,
    es_en,
    jmdict,
    skk,
    tables_dir,
    tables_sha256,
    zh_chars,
    zh_phrases,
)
from keypath.walk import decode, encode  # noqa: E402

V1_TAG = "v1.0"
V1_EDITION_SHA256 = "2e8c5305ac52868917e1f7b48fc0aae20e2f23a4828eda4945ce8230dd260995"
OUT_DIR = ROOT / "tests" / "golden" / "keys-v1.0"
_EN_WORD = re.compile(r"[a-z]+")


# ================================================================== guards

def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def guard_v1_code() -> str:
    """Refuse unless keypath/ is byte-identical to v1.0; return HEAD sha."""
    try:
        diff = _git("diff", V1_TAG, "--", "keypath/")
        untracked = _git("status", "--porcelain", "--untracked-files=all", "--", "keypath/")
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"refusing: cannot verify keypath/ against {V1_TAG} with git ({exc})")
    untracked = "\n".join(
        line for line in untracked.splitlines() if "__pycache__" not in line
    )
    if diff or untracked:
        sys.exit(f"refusing: keypath/ differs from {V1_TAG}; the corpus must be "
                 "minted from untouched v1.0 code")
    if tables_sha256() != V1_EDITION_SHA256:
        sys.exit("refusing: tables/VERSIONS.md is not the v1.0 edition")
    return _git("rev-parse", "HEAD").strip()


# ============================================================ tie analysis
# Canonical sort keys per edge (docs/06 §5), recomputed independently of the
# loaders from the raw table rows, used only to ANNOTATE choices.

class _TieOracle:
    def __init__(self) -> None:
        self.zh_freq: dict[tuple[str, str], int] = {}
        for char, reading, freq in _rows(tables_dir() / "zh_chars.tsv"):
            self.zh_freq.setdefault((reading, char), int(freq))
        self.es_zipf: dict[str, int] = {}
        for es_word, zipf, _joined in _rows(tables_dir() / "es_en_freedict.tsv"):
            self.es_zipf.setdefault(es_word, int(zipf))
        self.jm_common: dict[str, bool] = {}
        for word, common, _glosses in _rows(tables_dir() / "ja_en_jmdict.tsv"):
            self.jm_common[word] = self.jm_common.get(word, False) or common == "1"
        self._cedict_entries: dict[str, list[list[str]]] | None = None

    def _cedict_class(self, en: str, trad: str) -> int:
        if self._cedict_entries is None:
            self._cedict_entries = {}
            for trad_s, joined in _rows(tables_dir() / "zh_en_cedict.tsv"):
                self._cedict_entries.setdefault(trad_s, []).append(joined.split("/"))
        best = 9
        for glosses in self._cedict_entries[trad]:
            for gi, raw in enumerate(glosses):
                gloss = normalize(raw, "en")
                if en in _EN_WORD.findall(gloss):
                    best = min(best, 0 if gloss == en else (1 if gi == 0 else 2))
        return best

    def _jm_class(self, en: str, word: str) -> int:
        glosses = jmdict().glosses_by_word[word]
        return 0 if en in glosses else 1

    def sort_key(self, edge: str, at: str, cand: str) -> tuple[Any, ...] | None:
        """The canonical ordering key WITHOUT the final tie-break, or None
        for edges ordered by file order (no ties possible)."""
        if edge == "homophone:zh":
            return (-self.zh_freq[(at, cand)],)
        if edge == "translate:zh>en":
            return (self._cedict_class(at, cand), -zh_phrases().freq_by_word.get(cand, 0))
        if edge == "translate:es>en":
            return (-self.es_zipf[cand],)
        if edge == "translate:ja>en":
            return (self._jm_class(at, cand), -int(self.jm_common.get(cand, False)))
        return None

    def tie(self, edge: str, at: str, cands: tuple[str, ...], i: int) -> str | None:
        key = self.sort_key(edge, at, cands[i])
        if key is None:
            return None
        prev_tie = i > 0 and self.sort_key(edge, at, cands[i - 1]) == key
        next_tie = i + 1 < len(cands) and self.sort_key(edge, at, cands[i + 1]) == key
        if prev_tie and not next_tie:
            return "last"
        if prev_tie or next_tie:
            return "member"
        return None


class _Traced(tuple):
    """A candidate tuple that records which index the decoder takes."""

    log: list[tuple[str, str, int, tuple[str, ...]]]
    edge: str
    at: str

    def __getitem__(self, i: Any) -> Any:  # type: ignore[override]
        if isinstance(i, int):
            self.log.append((self.edge, self.at, i, tuple(self)))
        return tuple.__getitem__(self, i)


_ChoiceLog = list[tuple[str, str, int, tuple[str, ...]]]


@contextmanager
def _tracing(log: _ChoiceLog) -> Iterator[None]:
    """Temporarily wrap every decode-side `backward` so candidate tuples
    record the index the decoder takes (instance attributes, removed after)."""
    edges: dict[str, Any] = {
        "homophone:zh": walk._zh_homophone,
        "homophone:ja": walk._ja_homophone,
    }
    for (a, b), edge in walk.HOPS.items():
        edges[f"translate:{a}>{b}"] = edge

    def wrap(name: str, inner: Callable[[str], tuple[str, ...]]) -> Callable[[str], _Traced]:
        def backward(value: str) -> _Traced:
            out = _Traced(inner(value))
            out.log, out.edge, out.at = log, name, value
            return out
        return backward

    try:
        for name, edge in edges.items():
            edge.backward = wrap(name, type(edge).backward.__get__(edge))
        yield
    finally:
        for edge in edges.values():
            edge.__dict__.pop("backward", None)


def trace_choices(ciphertext: str, key: dict[str, Any], oracle: _TieOracle) -> list[dict[str, Any]]:
    log: _ChoiceLog = []
    with _tracing(log):
        decode(ciphertext, key)
    choices = []
    for edge, at, i, cands in log:
        choices.append({
            "edge": edge,
            "at": at,
            "index": i,
            "of": len(cands),
            "chosen": cands[i],
            "tie": oracle.tie(edge, at, cands, i),
        })
    return choices


def _units_with_chunks(ciphertext: str, key: dict[str, Any]) -> Iterator[tuple[dict, dict, str]]:
    pos = 0
    for seg in key["segments"]:
        for word in seg["words"]:
            for unit in word.get("units", []):
                yield seg, unit, ciphertext[pos : pos + unit["len"]]
                pos += unit["len"]


def summarize(case: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    key, ct, choices = case["key"], case["ciphertext"], case["choices"]
    auto: set[str] = set()
    summary: dict[str, Any] = {
        "segments": len(key["segments"]),
        "units": 0,
        "keyed_choices": len(choices),
        "nonzero_choices": sum(c["index"] > 0 for c in choices),
        "tie_group_choices": sum(c["tie"] is not None for c in choices),
        "tie_group_last_member": sum(c["tie"] == "last" for c in choices),
        "max_index": max((c["index"] for c in choices), default=None),
        "literal_chars": 0,
        "kana_identity_units": 0,
        "inline_selector_units": 0,
    }
    for c in choices:
        if c["index"] > 0:
            auto.add(f"nonzero:{c['edge']}")
        if c["tie"]:
            auto.add(f"tie:{c['edge']}")
    for seg in key["segments"]:
        auto.add(f"route:{'|'.join(seg['route'])}")
        if seg.get("hint") is not None:
            auto.add("hint")
        for word in seg["words"]:
            if "literal" in word:
                summary["literal_chars"] += len(word["literal"]["text"])
                auto.add("tier3-literal")
            t = word.get("translation")
            if t is not None and t.get("tier") == 2:
                auto.add("tier2-mockmt-1")
            if "translations" in word:
                auto.add("pivot-chain")
    for seg, unit, chunk in _units_with_chunks(ct, key):
        summary["units"] += 1
        if seg["language"] == "ja":
            if seg["selector_mode"] == "inline" and chunk[-1:].isdigit():
                summary["inline_selector_units"] += 1
                auto.add("inline-selector")
                if chunk[-1] != "1":
                    auto.add("inline-selector-nonzero")
            elif "homophone_index" not in unit:
                summary["kana_identity_units"] += 1
                auto.add("ja-kana-identity")
        if seg["language"] == "zh" and len(chunk) > 0 and chunk[-1] not in "6347":
            auto.add("zh-tone1-unit")
    if len(key["segments"]) > 1:
        auto.add("multi-segment")
    if not key["segments"]:
        auto.add("empty")
    return summary, sorted(auto)


# ======================================================== corpus: curated
# Every plaintext is already normalized (asserted), so decode(ct, key) ==
# plaintext byte-for-byte.  `expect` is a mint-time self-check of intent.

def C(
    cid: str,
    plaintext: str,
    source_language: str,
    description: str,
    exercises: list[str],
    expect: dict[str, Any] | None = None,
    **encode_kwargs: Any,
) -> dict[str, Any]:
    segments = encode_kwargs.get("segments")
    if segments is not None and all("_piece" in seg for seg in segments):
        assert "".join(seg["_piece"] for seg in segments) == plaintext, cid
        encode_kwargs["segments"] = [
            {k: v for k, v in seg.items() if k != "_piece"} for seg in segments
        ]
    return {
        "id": cid,
        "description": description,
        "exercises": exercises,
        "plaintext": plaintext,
        "source_language": source_language,
        "encode_kwargs": encode_kwargs,
        "_expect": expect or {},
    }


def P(piece: str, route: str, **extra: Any) -> dict[str, Any]:
    """A segment spec whose length is derived from its text piece."""
    return {"length": len(piece), "route": route, **extra, "_piece": piece}


def curated() -> list[dict[str, Any]]:
    return [
        # ------------------------------------------------ zh native, greedy
        C("zh-golden-nihao", "你好", "zh", "docs/06 §9 golden vector; challenge-01 plaintext",
          ["zh-greedy", "golden-vector"], {"ciphertext": "su3cl3"}),
        C("zh-golden-zhiwuxue", "植物學", "zh", "docs/06 §9 golden vector (Apple-verified)",
          ["zh-greedy", "golden-vector"], {"ciphertext": "56j4vm,6"}),
        C("zh-golden-wusuobuneng-greedy", "無所不能", "zh",
          "docs/06 §9 golden vector as ONE greedy word", ["zh-greedy", "golden-vector"],
          {"ciphertext": "j6nji31j4s/6"}),
        C("zh-wusuobuneng-lattice", "無所不能", "zh", "M5 acceptance: lattice segmentation",
          ["zh-lattice"], {"ciphertext": "j6nji31j4s/6"}, zh_segmentation="lattice"),
        C("zh-wusuobuneng-explicit-words", "無所不能", "zh",
          "M5 acceptance: explicit split 無/所/不能 — same ciphertext, distinct key",
          ["zh-explicit-words"], {"ciphertext": "j6nji31j4s/6"}, zh_words=["無", "所", "不能"]),
        C("zh-greedy-vs-lattice-greedy", "新聞學校", "zh",
          "greedy takes 新聞學+校 so 校 reads ㄐㄧㄠˋ (differs from lattice)",
          ["zh-greedy", "segmentation-changes-ciphertext"], {"ciphertext": "vupjp6vm,6rul4"}),
        C("zh-greedy-vs-lattice-lattice", "新聞學校", "zh",
          "lattice takes 新聞+學校 so 校 reads ㄒㄧㄠˋ", ["zh-lattice", "segmentation-changes-ciphertext"],
          {"ciphertext": "vupjp6vm,6vul4"}, zh_segmentation="lattice"),
        C("zh-lattice-yige-geren", "一個個人", "zh",
          "lattice 一個+個人 vs greedy 一個個+人: neutral-tone 個 differs",
          ["zh-lattice", "neutral-tone"], {"ciphertext": "uek7ek4bp6"}, zh_segmentation="lattice"),
        C("zh-greedy-yige-geren", "一個個人", "zh", "greedy 一個個+人",
          ["zh-greedy"], {"ciphertext": "uek4ek4bp6"}),
        C("zh-lattice-long-sentence", "工程處理教育學校的新聞", "zh",
          "lattice over a longer text with several competing splits", ["zh-lattice"],
          zh_segmentation="lattice"),
        C("zh-explicit-words-nonphrase-split", "銀行行長", "zh",
          "explicit split into a non-dictionary grouping; 行 as ㄏㄤˊ then 行長 via phrase table",
          ["zh-explicit-words", "heteronym"], zh_words=["銀", "行行", "長"]),
        C("zh-explicit-words-with-oov", "我愛😀台北101", "zh",
          "explicit split with a word containing OOV chars -> tier-3 literal run",
          ["zh-explicit-words", "tier3-literal", "oov"], zh_words=["我", "愛😀", "台北", "101"]),
        # heteronyms through the phrase table (reading chosen by the word)
        C("zh-heteronym-phrases", "銀行行人長大愛好重要音樂快樂", "zh",
          "heteronyms resolved by tsi phrases: 行 ㄏㄤˊ/ㄒㄧㄥˊ, 長 ㄓㄤˇ, 好 ㄏㄠˋ, 重 ㄓㄨㄥˋ, 樂 ㄩㄝˋ/ㄌㄜˋ",
          ["zh-greedy", "heteronym", "nonzero-homophone"], {"min_nonzero": 4}),
        # heteronyms through explicit readings (docs/06 §9 required class)
        C("zh-readings-hao4", "好", "zh", "explicit reading 好=ㄏㄠˋ (heteronym)",
          ["zh-explicit-readings", "heteronym"], {"ciphertext": "cl4"}, readings=["ㄏㄠˋ"]),
        C("zh-readings-hao3", "好", "zh", "explicit reading 好=ㄏㄠˇ", ["zh-explicit-readings", "heteronym"],
          {"ciphertext": "cl3"}, readings=["ㄏㄠˇ"]),
        C("zh-readings-chang-zhang", "長長", "zh", "長 read ㄔㄤˊ then ㄓㄤˇ",
          ["zh-explicit-readings", "heteronym"], readings=["ㄔㄤˊ", "ㄓㄤˇ"]),
        C("zh-readings-xing-hang", "行行行行", "zh", "行 read ㄒㄧㄥˊ, ㄏㄤˊ, ㄏㄤˋ, ㄒㄧㄥˋ",
          ["zh-explicit-readings", "heteronym"], readings=["ㄒㄧㄥˊ", "ㄏㄤˊ", "ㄏㄤˋ", "ㄒㄧㄥˋ"]),
        C("zh-readings-nonzero-heteronyms", "重樂樂和", "zh",
          "heteronym readings whose candidate index is non-zero: 重 ㄓㄨㄥˋ(1) 樂 ㄩㄝˋ(3) 樂 ㄧㄠˋ(2)",
          ["zh-explicit-readings", "heteronym", "nonzero-homophone"], {"min_nonzero": 3},
          readings=["ㄓㄨㄥˋ", "ㄩㄝˋ", "ㄧㄠˋ", "ㄏㄜˊ"]),
        C("zh-homophone-heavy-shi4", "是事市世試視示室式勢", "zh",
          "homophone-heavy ㄕˋ: ten chars on one reading, ten different indices",
          ["zh-explicit-readings", "homophone-heavy", "nonzero-homophone"], {"min_nonzero": 9},
          readings=["ㄕˋ"] * 10),
        # tone-1 boundaries
        C("zh-tone1-boundaries", "他說今天天氣中心", "zh",
          "runs of tone-1 syllables (no terminator key): unit lens are the only boundary",
          ["zh-greedy", "tone1-boundary"]),
        C("zh-tone1-then-digit-initial", "他八", "zh",
          "tone-1 unit followed by a unit starting with a phonetic digit (ㄅ=1, ㄚ=8)",
          ["zh-explicit-readings", "tone1-boundary", "digit-polysemy"], {"ciphertext": "w818"},
          readings=["ㄊㄚ", "ㄅㄚ"]),
        C("zh-er-dash-initial", "兒子", "zh", "ㄦ is the '-' key: dash-initial ciphertext",
          ["zh-greedy", "punctuation-keys"], {"ciphertext": "-6y3"}),
        C("zh-bopomofo-letters-as-chars", "ㄅㄆㄇㄈ", "zh", "bopomofo letters are themselves chars in zh_chars",
          ["zh-greedy", "bare-initial-readings"]),
        # zh_phrases tie readings (encode side: which reading a word gets)
        C("zh-phrase-reading-ties", "我們什麼謝謝禁", "zh",
          "tsi duplicate words with EQUAL max freq and different readings (first row wins)",
          ["zh-greedy", "tie:zh_phrases.readings_by_word"]),
        C("zh-phrase-reading-later-row-wins", "一個的得和了不", "zh",
          "tsi duplicates where a LATER row has the higher freq (the/和 ㄏㄢˋ, 不 ㄅㄨˊ)",
          ["zh-greedy", "zh_phrases.dedupe"]),
        C("zh-sandhi-fallback", "一骨碌", "zh",
          "phrase reading ㄌㄨ absent from the char table: per-unit fallback to the primary reading",
          ["zh-greedy", "sandhi-fallback", "nonzero-homophone"]),
        # tier-3 literals
        C("zh-oov-literals-mid", "你好😀世界", "zh", "OOV emoji mid-sentence -> tier-3 literal",
          ["tier3-literal", "oov"]),
        C("zh-punctuation-literals", "你好，世界！", "zh", "full-width punctuation -> literals",
          ["tier3-literal"]),
        C("zh-ascii-and-space-literals", "A你 好B 2026年", "zh",
          "ASCII letters, digits and a space inside zh text -> literals (leading, middle, trailing)",
          ["tier3-literal"]),
        C("zh-all-literal", "ABC", "zh", "a zh segment with no encodable char at all", ["tier3-literal"],
          {"ciphertext": ""}),
        C("empty-plaintext-zh", "", "zh", "empty plaintext -> segments [] and empty ciphertext",
          ["empty"], {"ciphertext": ""}),
        C("zh-hint", "你好", "zh", "segment hint stored in the key, ignored by decode", ["hint"],
          hint="注音"),
        # ------------------------------------------------------------ en
        C("en-native", "hello world", "en", "en_identity", ["en-identity"],
          {"ciphertext": "helloworld"}),
        C("en-native-literals", " it's 2026, isn't it? ", "en",
          "apostrophes, digits, punctuation and leading/trailing spaces ride as literals",
          ["en-identity", "tier3-literal"]),
        C("empty-plaintext-en", "", "en", "empty en plaintext", ["empty"]),
        # ------------------------------------------------------------ es
        C("es-native-accents", "el pingüino canta la canción del año", "es",
          "es_accent: ü=u4, ó=o1, ñ=n1", ["es-accent"]),
        C("es-native-all-variants", "á à â ä ã å é è ê ë í ì î ï ó ò ô ö õ ú ù û ü ñ ç", "es",
          "every es_accent row as its own word (a1..a6 e1..e4 i1..i4 o1..o5 u1..u4 n1 c1)",
          ["es-accent", "es-accent-all-rows"]),
        C("es-native-punctuation", "¡hola, señor garçon! ¿qué tal? (año 2026)", "es",
          "inverted punctuation, parentheses and digits as literals between es words",
          ["es-accent", "tier3-literal"]),
        # ------------------------------------------------------------ ja
        C("ja-keyed-sentence", "東京は日本の首都です", "ja", "ja keyed: SKK words + kana identity runs",
          ["ja-keyed", "ja-kana-identity"]),
        C("ja-keyed-high-index", "長官消耗河", "ja",
          "keyed indices deep in SKK lists: 長官 かみ[13], 消耗 しょうこう[15], 河 か[72]",
          ["ja-keyed", "nonzero-homophone"], {"min_nonzero": 2}),
        C("ja-inline-sentence", "東京は日本の首都です", "ja", "inline selector digits in the ciphertext",
          ["ja-inline"], selector_mode="inline"),
        C("ja-inline-reading-fallback", "消耗長官", "ja",
          "inline: first reading's index > 8, encoder falls to a later reading (しょうもう, ちょうかん)",
          ["ja-inline", "inline-reading-fallback", "inline-selector-nonzero"],
          {"ciphertext": "shoumou1choukann2"}, selector_mode="inline"),
        C("ja-kana-identity", "こんにちはありがとうきって", "ja", "kana identity units (っ doubling)",
          ["ja-kana-identity"]),
        C("ja-katakana-literal", "カタカナとひらがな", "ja", "katakana -> tier-3 literal", ["tier3-literal"]),
        C("ja-sokuon-unrepresentable", "あっ、ほんとう!", "ja",
          "っ at reading end is unrepresentable: char-by-char with literal fallback; 、 is "
          "itself an SKK candidate (きごう[118]) so it is KEYED, not literal; ん=nn",
          ["ja-kana-identity", "tier3-literal", "ja-punctuation-keyed"]),
        C("ja-all-romaji-rows", "あいうえおかきくけこがぎぐげごさしすせそざじずぜぞたちつてとだぢづでどなにぬねのはひふへほばびぶべぼぱぴぷぺぽまみむめもやゆよらりるれろわゐゑをんきゃきゅきょぎゃぎゅぎょしゃしゅしょじゃじゅじょちゃちゅちょぢゃぢゅぢょにゃにゅにょひゃひゅひょびゃびゅびょぴゃぴゅぴょみゃみゅみょりゃりゅりょ", "ja",
          "every ja_romaji table row in table order (ぢ=di, づ=du, ゐ=wi, ゑ=we, を=wo)",
          ["ja-keyed", "ja-romaji-all-rows"]),
        C("ja-inline-all-romaji-rows", "あいうえおかきくけこがぎぐげごさしすせそざじずぜぞたちつてとだぢづでどなにぬねのはひふへほばびぶべぼぱぴぷぺぽまみむめもやゆよらりるれろわゐゑをんきゃきゅきょぎゃぎゅぎょしゃしゅしょじゃじゅじょちゃちゅちょぢゃぢゅぢょにゃにゅにょひゃひゅひょびゃびゅびょぴゃぴゅぴょみゃみゅみょりゃりゅりょ", "ja",
          "same kana in inline mode", ["ja-inline", "ja-romaji-all-rows"], selector_mode="inline"),
        C("empty-plaintext-ja", "", "ja", "empty ja plaintext", ["empty"], selector_mode="inline"),
        # ---------------------------------------------------- translation hops
        C("hop-en-zh-readme", "hello there", "en", "README: English message, Chinese-layout ciphertext",
          ["hop:en>zh"], {"ciphertext": "su3cl3s84xu3"}, route_language="zh"),
        C("hop-en-zh-nonzero", "the old man and the sea", "en",
          "en>zh with non-zero gloss indices and non-zero homophone indices",
          ["hop:en>zh", "nonzero-hop", "nonzero-homophone"], {"min_nonzero": 6}, route_language="zh"),
        C("hop-en-zh-sentence", "good morning my friend i love green tea", "en", "en>zh sentence",
          ["hop:en>zh", "nonzero-hop"], route_language="zh"),
        C("hop-en-zh-oov-mid", "hello xqzzy friend, cat!", "en",
          "OOV word and punctuation mid-sentence -> tier-3 literals with their spaces",
          ["hop:en>zh", "tier3-literal"], route_language="zh"),
        C("hop-zh-en", "你好世界", "zh", "zh>en", ["hop:zh>en"], route_language="en"),
        C("hop-zh-en-nonzero", "他對於小", "zh", "zh>en choices at index 1 (他->him, 對->right, ...)",
          ["hop:zh>en", "nonzero-hop"], route_language="en"),
        C("hop-en-ja", "hello friend the old man and the sea", "en", "en>ja",
          ["hop:en>ja", "nonzero-hop"], route_language="ja"),
        C("hop-en-ja-inline", "water fire earth wind", "en", "en>ja with inline selectors",
          ["hop:en>ja", "ja-inline"], route_language="ja", selector_mode="inline"),
        C("hop-ja-en", "東京は首都", "ja", "ja>en", ["hop:ja>en"], route_language="en"),
        C("hop-es-en", "amigo del año", "es", "es>en", ["hop:es>en"], route_language="en"),
        C("hop-es-en-nonzero", "detrás único próximo capitán dueño", "es",
          "es>en choices at indices 3..5", ["hop:es>en", "nonzero-hop"], {"min_nonzero": 5},
          route_language="en"),
        C("hop-en-es", "friend year song", "en", "en>es (accents in the es output)",
          ["hop:en>es", "es-accent"], route_language="es"),
        C("hop-en-es-nonzero", "iron plan brown chief old small cat speak eat", "en",
          "en>es: 'de hierro' skipped (not typable), non-zero translation indices, OOV literal",
          ["hop:en>es", "nonzero-hop", "surface-skip"], route_language="es"),
        # pivots through English (docs/06 §2)
        C("pivot-es-en-zh", "el viejo hombre y el mar", "es", "pivot es>en>zh",
          ["pivot:es>en>zh", "nonzero-hop"], route_language="zh"),
        C("pivot-es-en-zh-literal", "mi amigo tiene un libro", "es", "pivot es>en>zh with an unroutable word",
          ["pivot:es>en>zh", "tier3-literal"], route_language="zh"),
        C("pivot-es-en-ja", "la ciudad de la luna", "es", "pivot es>en>ja", ["pivot:es>en>ja"],
          route_language="ja"),
        C("pivot-es-en-ja-inline", "la luna y el sol", "es", "pivot es>en>ja inline (README segment)",
          ["pivot:es>en>ja", "ja-inline"], route_language="ja", selector_mode="inline"),
        C("pivot-zh-en-es", "他很好水火土風", "zh", "pivot zh>en>es", ["pivot:zh>en>es", "nonzero-hop"],
          route_language="es"),
        C("pivot-zh-en-ja", "我的朋友水火土風", "zh", "pivot zh>en>ja", ["pivot:zh>en>ja", "nonzero-hop"],
          route_language="ja"),
        C("pivot-ja-en-zh", "水と火、友達の本", "ja", "pivot ja>en>zh", ["pivot:ja>en>zh", "nonzero-hop"],
          route_language="zh"),
        C("pivot-ja-en-es", "水と火、友達の本", "ja", "pivot ja>en>es", ["pivot:ja>en>es", "nonzero-hop"],
          route_language="es"),
        # --------------------------------------------------- tier 2 (mockmt-1)
        C("tier2-free-hello", "hello there", "en", "tier-2 free translation against mockmt-1",
          ["tier2-mockmt-1"], route_language="zh", translation_mode="free"),
        C("tier2-free-sentence", "the old man and the sea, again!", "en",
          "free mode: back-translation differs, punctuation recovered by the patch",
          ["tier2-mockmt-1"], route_language="zh", translation_mode="free"),
        C("tier2-free-oov", "i love xqzzy green tea", "en",
          "free mode: OOV word contributes nothing, patch restores it",
          ["tier2-mockmt-1", "oov"], route_language="zh", translation_mode="free"),
        # ------------------------------------------------------ multi-segment
        C("multi-readme-3seg", "la luna y el sol de la ciudad", "es",
          "README 3-segment example: ja inline + en + zh, Spanish source",
          ["multi-segment", "readme"], {"ciphertext": "sono3gatsu1andthesun2k7s84g4"},
          segments=[{"length": 7, "route": "ja", "selector_mode": "inline"},
                    {"length": 9, "route": "en"}, {"length": 13, "route": "zh"}]),
        C("multi-challenge02-like", "el pingüino canta la canción para mi amigo", "es",
          "challenge-02 shape: es_accent segment with hint + es>en>zh segment (digit polysemy)",
          ["multi-segment", "hint", "digit-polysemy"], {"ciphertext": "elpingu4inocantalacancio1n54ji3u.3"},
          segments=[P("el pingüino canta la canción ", "es", hint="dos teclados, un mensaje"),
                    P("para mi amigo", "zh")]),
        C("multi-spec9-3seg", "la canción del año es buena", "es",
          "docs/06 §9 mixed class: ja inline + en + zh, Spanish source",
          ["multi-segment"],
          segments=[P("la canción", "ja", selector_mode="inline"),
                    P(" del año ", "en"), P("es buena", "zh")]),
        C("multi-zh-source", "我愛你們新聞學校他很好", "zh",
          "zh source: zh (explicit words) + zh (lattice) + zh>en + zh>en>ja",
          ["multi-segment", "zh-explicit-words", "zh-lattice"],
          segments=[P("我愛你們", "zh", zh_words=["我", "愛", "你們"]),
                    P("新聞學校", "zh", zh_segmentation="lattice"),
                    P("他", "en"), P("很好", "ja")]),
        C("multi-en-source", "hello there my old friend and the sea", "en",
          "en source: en + en>zh free + en>ja keyed + en>es, with a zero-length segment",
          ["multi-segment", "tier2-mockmt-1", "zero-length-segment"],
          segments=[P("hello ", "en"),
                    P("there my ", "zh", translation_mode="free"),
                    P("", "ja"),
                    P("old friend ", "ja", hint="nihongo"),
                    P("and the sea", "es")]),
        C("multi-ja-source", "東京は日本の首都です長官", "ja",
          "ja source: ja keyed + ja inline + ja>en, boundaries mid-word",
          ["multi-segment", "ja-inline", "ja-keyed"],
          segments=[P("東京は", "ja"), P("日本の首都です", "ja", selector_mode="inline"),
                    P("長官", "en")]),
        C("multi-arbitrary-boundaries", "la canción del año", "es",
          "segment boundaries inside words (slices reconstruct exactly)",
          ["multi-segment", "split-inside-word"],
          segments=[P("la ca", "es"), P("nción ", "zh"), P("del año", "en")]),
    ]


# ================================================= corpus: programmatic sweeps

def _zh_tie_groups() -> list[tuple[int, str, int, str]]:
    """(freq, reading, index, char) for the LAST member of every tie group
    of equal derived frequency in zh candidate lists (index > 0)."""
    freq: dict[tuple[str, str], int] = {}
    for char, reading, f in _rows(tables_dir() / "zh_chars.tsv"):
        freq.setdefault((reading, char), int(f))
    out = []
    for reading, cands in zh_chars().candidates_by_reading.items():
        fs = [freq[(reading, c)] for c in cands]
        for i in range(1, len(cands)):
            if fs[i] == fs[i - 1] and (i + 1 == len(cands) or fs[i + 1] != fs[i]):
                out.append((fs[i], reading, i, cands[i]))
    out.sort(key=lambda t: (-t[0], t[1], t[2]))
    return out


def sweep_zh_homophone_ties() -> list[dict[str, Any]]:
    groups = [g for g in _zh_tie_groups() if g[0] > 0]
    cases = []
    for n in range(4):  # top 32 positive-frequency tie groups, 8 per case
        chunk = groups[n * 8 : (n + 1) * 8]
        text = "".join(g[3] for g in chunk)
        cases.append(C(
            f"sweep-zh-homophone-ties-{n + 1}", text, "zh",
            "last members of the highest-frequency zh homophone tie groups (equal derived "
            "freq, broken by code point): " + ", ".join(f"{g[3]} {g[1]}[{g[2]}]" for g in chunk),
            ["zh-explicit-readings", "tie:homophone:zh", "sweep"],
            {"min_tie_last": 8}, readings=[g[1] for g in chunk],
        ))
    # zero-frequency tail: the very last candidate of the largest readings
    by_size = sorted(zh_chars().candidates_by_reading.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:8]
    text = "".join(c[-1] for _r, c in by_size)
    cases.append(C(
        "sweep-zh-homophone-tail", text, "zh",
        "the LAST candidate (zero-freq code-point tie group) of the 8 largest readings: "
        + ", ".join(f"{c[-1]} {r}[{len(c) - 1}]" for r, c in by_size),
        ["zh-explicit-readings", "tie:homophone:zh", "sweep", "max-index"],
        {"min_tie_last": 8}, readings=[r for r, _c in by_size],
    ))
    # greedy (phrase-table readings) through tie-group members
    cases.append(C(
        "sweep-zh-homophone-ties-greedy", "蚵仔煎埕丞相灼熱", "zh",
        "tie-group members reached by ordinary greedy encoding (phrase readings)",
        ["zh-greedy", "tie:homophone:zh", "sweep"], {"min_tie": 2},
    ))
    return cases


def sweep_bopomofo_cover() -> list[dict[str, Any]]:
    """Chars covering every Dàqiān symbol and tone key, each at index > 0."""
    from keypath.tables import zh_daqian as zh_daqian_table

    table = zh_daqian_table()
    need = set(table.symbol_to_key) | set(table.tone_to_key) | {"tone1"}
    cands = zh_chars().candidates_by_reading
    picked: list[tuple[str, str]] = []
    covered: set[str] = set()
    while need - covered:
        best = None
        for reading in sorted(cands):
            if len(cands[reading]) < 2:
                continue
            feats = set(reading) | ({"tone1"} if reading[-1] not in "ˊˇˋ˙" else set())
            gain = len((feats & need) - covered)
            if gain and (best is None or gain > best[0]):
                best = (gain, reading, feats)
        assert best is not None
        _g, reading, feats = best
        picked.append((cands[reading][1], reading))  # index 1: non-zero
        covered |= feats & need
    text = "".join(c for c, _r in picked)
    return [C(
        "sweep-zh-daqian-all-keys", text, "zh",
        "greedy set cover: every Dàqiān symbol key, all four tone keys and tone 1, "
        "each unit at candidate index 1",
        ["zh-explicit-readings", "zh-daqian-all-keys", "nonzero-homophone", "sweep"],
        {"min_nonzero": len(picked)}, readings=[r for _c, r in picked],
    )]


def _zh_en_tie_words(limit: int) -> list[tuple[int, str, str, int]]:
    """zh words whose zh>en choice is the LAST member of a tie group in
    cedict.candidates_by_en (same match class and libchewing freq)."""
    oracle = _TieOracle()
    ce, ph, zc = cedict(), zh_phrases(), zh_chars()
    out = []
    for w in sorted(ce.glosses_by_trad):
        if not all(c in zc.readings_by_char for c in w):
            continue
        if walk._source_tokens(w, "zh") != [("word", w)]:
            continue
        for g in ce.glosses_by_trad[w]:
            back = ce.candidates_by_en.get(g, ())
            if w in back and _EN_WORD.fullmatch(g):
                i = back.index(w)
                if i > 0 and oracle.tie("translate:zh>en", g, back, i) == "last":
                    out.append((ph.freq_by_word.get(w, 0), w, g, i))
                break
    out.sort(key=lambda t: (-t[0], t[1]))
    return out[:limit]


def sweep_zh_en_ties() -> list[dict[str, Any]]:
    words = _zh_en_tie_words(12)
    cases = []
    for n in range(3):
        chunk = words[n * 4 : (n + 1) * 4]
        cases.append(C(
            f"sweep-zh-en-ties-{n + 1}", "、".join(w for _f, w, _g, _i in chunk), "zh",
            "zh>en choices that are the last member of a cedict candidates_by_en tie group "
            "(same class, same freq, code-point tie-break): "
            + ", ".join(f"{w}->{g}[{i}]" for _f, w, g, i in chunk),
            ["hop:zh>en", "tie:translate:zh>en", "sweep"], {"min_tie_last": 4},
            route_language="en",
        ))
    # the same words pivoted on to Spanish / Japanese keep the zh>en index
    chunk = words[:4]
    cases.append(C(
        "sweep-zh-en-ties-pivot-ja", "、".join(w for _f, w, _g, _i in chunk), "zh",
        "zh>en tie-group choices continued through en>ja", ["pivot:zh>en>ja", "tie:translate:zh>en", "sweep"],
        route_language="ja",
    ))
    return cases


def _es_en_tie_words() -> list[tuple[int, str, str, int]]:
    oracle = _TieOracle()
    ee = es_en()
    out = []
    for es in sorted(ee.translations_by_es):
        if not re.fullmatch(r"[a-zñáéíóúü]+", es):
            continue
        for t in ee.translations_by_es[es]:
            back = ee.candidates_by_en.get(t, ())
            if es in back and _EN_WORD.fullmatch(t):
                i = back.index(es)
                if i > 0 and oracle.tie("translate:es>en", t, back, i):
                    out.append((oracle.es_zipf[es], es, t, i))
                break
    out.sort(key=lambda t: (-t[0], t[1]))
    return out


def sweep_es_en_ties() -> list[dict[str, Any]]:
    words = _es_en_tie_words()
    return [C(
        "sweep-es-en-ties", " ".join(w for _z, w, _t, _i in words), "es",
        "every es word whose es>en choice sits in an es_en candidates_by_en tie group "
        "(equal Zipf, lexicographic tie-break): "
        + ", ".join(f"{w}->{t}[{i}]" for _z, w, t, i in words),
        ["hop:es>en", "tie:translate:es>en", "sweep"], {"min_tie": len(words)},
        route_language="en",
    ), C(
        "sweep-es-en-ties-pivot-zh", " ".join(w for _z, w, _t, _i in words[:5]), "es",
        "the same tie-group es words pivoted es>en>zh", ["pivot:es>en>zh", "tie:translate:es>en", "sweep"],
        route_language="zh",
    )]


def _ja_en_tie_words(limit: int) -> list[tuple[int, str, str, int]]:
    oracle = _TieOracle()
    jm, sk = jmdict(), skk()
    out = []
    for w in sorted(sk.readings_by_word):
        if w not in jm.glosses_by_word or not oracle.jm_common.get(w):
            continue
        if walk._source_tokens(w, "ja") != [("word", w)] or len(w) < 2:
            continue
        for g in jm.glosses_by_word[w]:
            back = jm.candidates_by_en.get(g, ())
            if w in back and _EN_WORD.fullmatch(g):
                i = back.index(w)
                if i > 0 and oracle.tie("translate:ja>en", g, back, i) == "last":
                    out.append((i, w, g, i))
                break
    out.sort(key=lambda t: (-t[0], t[1]))
    return out[:limit]


def sweep_ja_en_ties() -> list[dict[str, Any]]:
    words = _ja_en_tie_words(8)
    cases = []
    for n in range(2):
        chunk = words[n * 4 : (n + 1) * 4]
        cases.append(C(
            f"sweep-ja-en-ties-{n + 1}", "、".join(w for _k, w, _g, _i in chunk), "ja",
            "ja>en choices that are the last member of a jmdict candidates_by_en tie group "
            "(same class, same common flag, code-point tie-break), deepest indices first: "
            + ", ".join(f"{w}->{g}[{i}]" for _k, w, g, i in chunk),
            ["hop:ja>en", "tie:translate:ja>en", "sweep"], {"min_tie_last": 4},
            route_language="en",
        ))
    chunk = words[:4]
    cases.append(C(
        "sweep-ja-en-ties-pivot-es", "、".join(w for _k, w, _g, _i in chunk), "ja",
        "ja>en tie-group choices continued through en>es", ["pivot:ja>en>es", "tie:translate:ja>en", "sweep"],
        route_language="es",
    ))
    return cases


def sweep_skk_deep() -> list[dict[str, Any]]:
    """Words at the deepest reachable SKK index for the largest readings."""
    sk = skk()
    picked = []
    for reading, cands in sorted(sk.candidates_by_reading.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:6]:
        for i in range(len(cands) - 1, 0, -1):
            w = cands[i]
            if sk.readings_by_word.get(w, ())[:1] == (reading,) and walk._source_tokens(w, "ja") == [("word", w)]:
                picked.append((reading, i, w))
                break
    return [C(
        "sweep-skk-deep-keyed", "、".join(w for _r, _i, w in picked), "ja",
        "deepest SKK candidates of the six largest readings (keyed): "
        + ", ".join(f"{w} {r}[{i}]" for r, i, w in picked),
        ["ja-keyed", "nonzero-homophone", "sweep", "max-index"], {"min_nonzero": len(picked)},
    ), C(
        "sweep-skk-inline-digits", "記器期機基忌生", "ja",
        "inline selector digits: 記 き[5]=6, 期 き[6]=7, 機 き[8]=9, 基 もと[1]=2, 生 うぶ[4]=5; "
        "忌 has no reading with index <= 8 so inline mode falls to a tier-3 literal",
        ["ja-inline", "inline-selector-nonzero", "inline-no-reading-literal", "sweep"],
        {"ciphertext": "ki6utsuwa1ki7ki9moto2ubu5"}, selector_mode="inline",
    )]


def sweep_en_hop_indices() -> list[dict[str, Any]]:
    """en words whose en>X key index (position of the en word in the chosen
    target word's gloss/translation list) is the deepest available."""
    cases = []
    for route, cid in (("zh", "sweep-en-zh-deep-gloss"), ("ja", "sweep-en-ja-deep-gloss"),
                       ("es", "sweep-en-es-deep-translation")):
        scored = []
        vocab = sorted({w for w in es_en().candidates_by_en if _EN_WORD.fullmatch(w)})
        for w in vocab:
            try:
                r = encode(w, "en", route_language=route)
            except KeypathError:  # pragma: no cover - defensive
                continue
            words = r.key["segments"][0]["words"] if r.key["segments"] else []
            if len(words) == 1 and "translation" in words[0]:
                scored.append((words[0]["translation"]["index"], w))
        scored.sort(key=lambda t: (-t[0], t[1]))
        chosen = [w for _i, w in scored[:6]]
        cases.append(C(
            cid, " ".join(chosen), "en",
            f"en>{route}: the six words (from the es_en English vocabulary) with the deepest "
            "tier-1 index into the target word's gloss list: "
            + ", ".join(f"{w}[{i}]" for i, w in scored[:6]),
            [f"hop:en>{route}", "nonzero-hop", "sweep", "max-index"], {"min_nonzero": 6},
            route_language=route,
        ))
    return cases


# ============================================================ mockmt sample

def mockmt_sample(corpus_zh: list[str]) -> list[str]:
    ce, ph = cedict(), zh_phrases()
    by_freq = sorted(ce.glosses_by_trad, key=lambda t: (-ph.freq_by_word.get(t, 0), t))
    top = by_freq[:60]
    sample: list[str] = list(top)
    sample += [top[i] + top[i + 1] for i in range(0, 50)]                 # 50 pairs
    all_trads = sorted(ce.glosses_by_trad)
    step = len(all_trads) // 40
    sample += [all_trads[i * step] for i in range(40)]                     # 40 stride
    long_phrases = sorted(w for w in ph.readings_by_word if len(w) >= 3)
    step = len(long_phrases) // 25
    sample += [long_phrases[i * step] for i in range(25)]                  # 25 stride
    sample += [
        "", " ", "A", "ABC", "你好，世界！", "我愛 Python 3.11", "😀你好", "ㄅㄆㄇㄈ",
        "2026年9月22日", "中文English混合", "臺灣", "台湾", "東京", "ＡＢＣ", "〇一二三",
        "…", "新聞學校", "一個個人", "無所不能", "植物學",
    ]
    for text in corpus_zh:
        if text not in sample:
            sample.append(text)
    return sample


# ================================================================== minting

def mint_case(spec: dict[str, Any], oracle: _TieOracle) -> dict[str, Any]:
    src, text, kwargs = spec["source_language"], spec["plaintext"], spec["encode_kwargs"]
    assert normalize(text, src) == text, f"{spec['id']}: plaintext not normalized"
    result = encode(text, source_language=src, **kwargs)
    validate_key(result.key)
    assert decode(result.ciphertext, result.key) == text, spec["id"]
    case = {k: v for k, v in spec.items() if not k.startswith("_")}
    case["ciphertext"] = result.ciphertext
    case["key"] = result.key
    case["leakage"] = result.leakage
    case["choices"] = trace_choices(result.ciphertext, result.key, oracle)
    summary, auto = summarize(case)
    case["summary"] = summary
    case["exercises"] = sorted(set(spec["exercises"]) | set(auto))
    exp = spec["_expect"]
    if "ciphertext" in exp:
        assert result.ciphertext == exp["ciphertext"], (spec["id"], result.ciphertext)
    if "min_nonzero" in exp:
        assert summary["nonzero_choices"] >= exp["min_nonzero"], (spec["id"], summary)
    if "min_tie" in exp:
        assert summary["tie_group_choices"] >= exp["min_tie"], (spec["id"], summary)
    if "min_tie_last" in exp:
        assert summary["tie_group_last_member"] >= exp["min_tie_last"], (spec["id"], summary)
    return case


def build(head: str) -> tuple[dict[str, Any], dict[str, Any]]:
    specs = (
        curated()
        + sweep_zh_homophone_ties()
        + sweep_bopomofo_cover()
        + sweep_zh_en_ties()
        + sweep_es_en_ties()
        + sweep_ja_en_ties()
        + sweep_skk_deep()
        + sweep_en_hop_indices()
    )
    ids = [s["id"] for s in specs]
    assert len(ids) == len(set(ids)), "duplicate case ids"
    oracle = _TieOracle()
    cases = [mint_case(s, oracle) for s in specs]
    provenance = {
        "minted_from_commit": head,
        "code_identical_to_tag": V1_TAG,
        "tag_commit": _git("rev-parse", f"{V1_TAG}^{{commit}}").strip(),
        "tables_sha256": V1_EDITION_SHA256,
        "generator": "scripts/freeze_v1_corpus.py",
    }
    corpus = {
        "_comment": (
            "FROZEN v1.0 key corpus (docs/07 §1.2), minted once from the untouched v1.0 "
            "code. APPEND-ONLY golden: never regenerate, never edit. Every key must "
            "decode to its plaintext byte-identically forever."
        ),
        "provenance": provenance,
        "cases": cases,
    }
    corpus_zh = [c["plaintext"] for c in cases if c["source_language"] == "zh"]
    sample = mockmt_sample(corpus_zh)
    pairs = gf.mockmt_pairs(sample)
    derived = {
        "_comment": (
            "FROZEN derived-order fingerprints of the v1.0 tables (docs/07 §1.2): sha256 "
            "of the canonical serialization (tests/golden_fingerprint.py) of every "
            "candidate map the v1.0 loaders derive, plus mockmt-1 on a fixed sample. "
            "APPEND-ONLY golden: never regenerate, never edit."
        ),
        "provenance": provenance,
        "serialization": (
            "mapping -> [[key, value], ...] sorted by key (code point); tuple/list values "
            "keep their order; frozenset -> sorted list; json.dumps(ensure_ascii=False, "
            "separators=(',', ':')), UTF-8; sha256 hex"
        ),
        "fingerprints": {name: gf.fingerprint(name) for name in gf.EXTRACTORS},
        "mockmt": {
            "engine": mockmt.ENGINE_ID,
            "function": "keypath.mockmt.translate_zh_to_en",
            "sha256": gf.mockmt_digest(pairs),
            "pairs": pairs,
        },
    }
    return corpus, derived


def _dump(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--check", action="store_true",
                        help="re-mint in memory and compare with the files on disk")
    args = parser.parse_args(argv)
    head = guard_v1_code()
    corpus_path = args.out_dir / "corpus.json"
    derived_path = args.out_dir / "derived-order.json"
    if args.check:
        on_disk = json.loads(corpus_path.read_text(encoding="utf-8"))
        corpus, derived = build(on_disk["provenance"]["minted_from_commit"])
        ok = _dump(corpus) == corpus_path.read_bytes() and _dump(derived) == derived_path.read_bytes()
        print("identical" if ok else "DIFFERS")
        return 0 if ok else 1
    if corpus_path.exists() or derived_path.exists():
        sys.exit(f"refusing: {args.out_dir} already holds a frozen corpus (append-only; "
                 "never regenerate)")
    corpus, derived = build(head)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    corpus_path.write_bytes(_dump(corpus))
    derived_path.write_bytes(_dump(derived))
    for path in (corpus_path, derived_path):
        print(f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: "
              f"sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}")
    print(f"{len(corpus['cases'])} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
