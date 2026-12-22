# 06 — Build Spec (NORMATIVE)

> **About this copy.** This spec was written while the Python
> implementation was private, and it doubles as the build plan of that
> time. Release steps, and mentions of a private repository or demo,
> describe how it was built, not how to work on it now. DECISIONS,
> PROGRESS, docs/05 and `docs/design/` were internal working files and
> are not included here. The tables, grammar, key format and test
> vectors are current.

> **Reading order (added 2026-10-01).** This spec is normative for v1.0
> and for the decoded output of every v1.0 key. Later work is governed
> by `07-extensions-spec.md` (v1.1 → v2.0; its §1 supersedes the
> table-acceptance rule of §6 here) and `10-v3-spec.md` (v2.1 → v3.0),
> which amend 07 in four named clauses (10 §1.5, §1.6, §1.9, §3.3).
> For a human-readable summary of
> the key format across all three, see `docs/key-format.md`.

This document is authoritative. Where any other document conflicts with
it, this one wins. Everything here has been verified against primary
sources or live tests before the build; the test vectors in §9 were
produced by an independent reference implementation and cross-checked
against Apple's published IME documentation.

## 1. The model (one paragraph)

Every layer of the cipher is a **lossy public transform** whose exact
inverse requires context; the **key stores the minimal residual context
to invert it**. The language data (layouts, readings, lexicons) defines
an enormous implicit directed multigraph; a message is a **walk**
through it. The ciphertext is the sequence of terminal (keystroke-side)
node values, concatenated with no delimiters. The key is the route: per
segment, the language/layout and edge sequence; per unit, the number of
ciphertext characters consumed and the choice made at each branch.
Decoding is the deterministic walk back. The graph is never
materialized — only the edge tables exist; edges are evaluated lazily.

## 2. Languages and their pipelines (v1)

Each language module implements a subset of the general pipeline
`[segmentation] → [translation] → [reading/homophone] → [keystroke]`:

| lang | layout id     | keystroke layer            | homophone layer          | translation edges |
|------|---------------|----------------------------|--------------------------|-------------------|
| zh   | `zh_daqian`   | Bopomofo Dàqiān (§3)       | reading → chars (§5)     | zh↔en (CC-CEDICT) |
| ja   | `ja_romaji`   | romaji → kana (§4.2)       | kana → words (SKK-JISYO) | ja↔en (JMdict)    |
| es   | `es_accent`   | accent selectors (§4.1)    | none (identity)          | es↔en (FreeDict)  |
| en   | `en_identity` | identity (letters as-is)   | none (identity)          | (pivot language)  |

English is the pivot: cross-language routes not involving English go
through it (e.g. es→en→zh), each hop recorded in the key.

## 3. Pinned layout: Bopomofo Dàqiān (`zh_daqian`)

**Canonical table** (symbol = QWERTY key). This is the Standard/Dàqiān
layout; it has been verified against Apple's Zhuyin documentation
(example: ㄓˊㄨˋㄒㄩㄝˊ = `56j4vm,6` = 植物學).

```
ㄅ=1  ㄆ=q  ㄇ=a  ㄈ=z
ㄉ=2  ㄊ=w  ㄋ=s  ㄌ=x
ㄍ=e  ㄎ=d  ㄏ=c
ㄐ=r  ㄑ=f  ㄒ=v
ㄓ=5  ㄔ=t  ㄕ=g  ㄖ=b
ㄗ=y  ㄘ=h  ㄙ=n
ㄧ=u  ㄨ=j  ㄩ=m
ㄚ=8  ㄛ=i  ㄜ=k  ㄝ=,
ㄞ=9  ㄟ=o  ㄠ=l  ㄡ=.
ㄢ=0  ㄣ=p  ㄤ=;  ㄥ=/  ㄦ=-
```

**Tone keys:** ˊ=`6` ˇ=`3` ˋ=`4` ˙=`7`. **Tone 1 has no character**
(it is the space bar on a real IME; in our nospace grammar a tone-1
syllable simply has no terminator — the key's unit length disambiguates).

⚠️ NOTE: digits `1 2 5 8 9 0` are **phonetic symbols**, not tones. Any
older doc text saying "tone digits 1–5" is wrong and refers to a
different (HanYu Pinyin) layout. This table is canonical.

## 4. Pinned layouts: Spanish and Japanese

### 4.1 `es_accent` — accent-variant selectors

Plain letters map to themselves. A digit immediately after a base letter
selects a variant from this canonical table (1-based; inspired by the
macOS press-and-hold picker but **pinned here by definition**):

```
a: 1=á 2=à 3=â 4=ä 5=ã 6=å
e: 1=é 2=è 3=ê 4=ë
i: 1=í 2=ì 3=î 4=ï
o: 1=ó 2=ò 3=ô 4=ö 5=õ
u: 1=ú 2=ù 3=û 4=ü
n: 1=ñ
c: 1=ç
```

So Spanish uses á=`a1`, é=`e1`, í=`i1`, ó=`o1`, ú=`u1`, ü=`u4`, ñ=`n1`.
A digit not preceded by a base letter in this table is illegal in an es
segment. Note the deliberate cross-layout digit polysemy: `o4` reads as
ö under `es_accent` but as ㄟˋ under `zh_daqian` — identifying the
layout per segment is an intended recognition gate, not an accident.

### 4.2 `ja_romaji` — romaji → kana, then kana → word candidates

Pinned Hepburn-based romaji table (full gojūon + youon + voiced rows;
builder writes the complete table to `tables/ja_romaji.tsv`). Pinned
rules: っ = doubled following consonant (`kk`, `tt`, …); ん = `nn`;
long vowels spelled out (東京 → `toukyou`); し=`shi`, ち=`chi`, つ=`tsu`,
ふ=`fu`, じ=`ji`. The kana string is the reading; SKK-JISYO provides the
ordered candidate set (reading → words/kanji).

**Selector modes (per segment):**
- `keyed` — candidate index lives in the key (default).
- `inline` — a single digit `1`–`9` follows the romaji run in the
  ciphertext and publicly selects the candidate (authentic IME-transcript
  flavor; an easier puzzle mode). In inline mode the key stores no
  homophone index for that unit.

## 5. Canonical ordering + normalization rules

Candidate indices are meaningless without pinned ordering. These rules
are normative:

1. **zh homophones (reading → chars):** order by derived character
   frequency, descending; frequency of char c = sum of `freq` over all
   rows of libchewing `tsi.csv` whose word contains c, plus its
   `word.csv` freq. Tie-break: ascending Unicode codepoint.
2. **zh↔en lexicon (CC-CEDICT):** candidates for an English word =
   Chinese entries whose gloss set contains it (exact match first, then
   match-as-first-gloss, then any-gloss); within each class order by the
   zh word's libchewing frequency desc, tie-break codepoint-ascending.
   Reverse direction: gloss order as listed in the entry.
3. **ja (SKK-JISYO):** candidate order = file order of the pinned
   SKK-JISYO.L entry. ja↔en via jmdict-simplified: sense order as in the
   file; word candidates for an English gloss ordered by JMdict
   priority tags (news/ichi/spec/gai) then kanji-codepoint.
4. **es/en lexicons:** order by `wordfreq` Zipf frequency desc (pinned
   package version), tie-break lexicographic.
5. **Normalization (applied to plaintext before encode; round-trip
   equality is defined after normalization):** Unicode NFC; lowercase
   for en/es; ASCII spaces collapsed to single; characters outside a
   language's supported set are carried as tier-3 residuals (§6), never
   dropped. Record the normalization function in one module and test it.

## 6. Key schema and the residual ladder

The key is a JSON document (ASCII / English field names throughout):

```json
{
  "keypath": "1.0",
  "tables_sha256": "<sha256 of tables/VERSIONS.md>",
  "source_language": "en",
  "segments": [
    {
      "language": "zh",
      "layout": "zh_daqian",
      "route": ["translate:en>zh", "homophone:zh", "keystroke:zh_daqian"],
      "selector_mode": "keyed",
      "words": [
        {
          "translation": {"tier": 1, "index": 2},
          "units": [
            {"len": 3, "homophone_index": 0},
            {"len": 2, "homophone_index": 4}
          ]
        }
      ]
    }
  ]
}
```

- `len` = number of ciphertext characters this unit consumes (this is
  the "space information in the key": it resolves tone-1 termination,
  segment boundaries, and layout switches in the delimiter-free stream).
- `route` lists the edges in encode order; decode walks it in reverse.

**Residual ladder** — every lossy edge choice is one of three tiers:

- **Tier 1 (index):** integer into the canonical ordered candidate set.
  Cheapest; the normal case for homophone and lexicon edges.
- **Tier 2 (patch):** for the free-translation edge: the decoder runs
  the **pinned mock engine** (deterministic, versioned, local:
  lexicon-first word-by-word translation with fixed rules, engine id
  `mockmt-1`) to produce a back-translation, then applies the stored
  patch (list of `[start, end, replacement]` spans over the
  back-translated string) to recover the exact source. Encoder computes
  the patch; tests must prove `apply(patch, mockmt(x)) == source` on
  the corpus.
- **Tier 3 (literal):** the key stores the segment text verbatim.
  Guaranteed fallback for out-of-vocabulary input; makes the round-trip
  invariant hold **by construction for any input**.

**Key-leakage metric (reported by the encoder):**
`leakage = chars stored in tier-2 patches + tier-3 literals ÷ chars of
normalized plaintext`. 0.0 = fully index-encoded; 1.0 = degenerate (the
key IS the message). Print it on every encode; the sample challenges
must have leakage < 0.05.

## 7. Ciphertext grammar (nospace, v1)

- Ciphertext alphabet: `a-z 0-9 , . ; / -` (lowercase only).
- The stream is the concatenation of all units of all segments, **no
  delimiters anywhere**. All boundary information lives in the key
  (`len` fields and segment order).
- zh unit = initial?+medial?+final?+tone-terminator?, where tones
  2/3/4/5 emit `6/3/4/7` and tone 1 emits nothing.
- ja unit = romaji run (+ inline selector digit iff `selector_mode` =
  `inline`).
- es/en unit = letters (+ accent-selector digits per §4.1 for es).
- The decoder MUST validate: every consumed unit is well-formed for its
  layout (e.g., a zh unit's keys map to a syllable that exists in the
  reading table). Malformed input → hard error, not best-effort.

## 8. Data sources — primary → fallback ladder

Vendor **processed compact TSVs** into `tables/` (committed); raw
downloads are gitignored and re-derivable via `scripts/fetch_raw.py`.
Record for every table in `tables/VERSIONS.md`: source URL, upstream
version/commit, retrieval date, sha256 of raw and of processed file.

1. **zh readings + frequencies + phrases:**
   `git clone https://github.com/chewing/libchewing-data` →
   `dict/chewing/word.csv` (26k chars: `char,freq,bopomofo`) and
   `dict/chewing/tsi.csv` (160k phrases: `word,freq,readings`). Pin the
   commit hash. *(Verified reachable and format-checked pre-build.)*
2. **zh↔en lexicon:** CC-CEDICT. Primary:
   `https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip`.
   Fallback: any GitHub mirror of `cedict_ts.u8` (search GitHub code for
   the file; verify line format `TRAD SIMP [pinyin] /gloss/gloss/`).
   Last resort: derive a reduced zh↔en seed lexicon (~2k common words)
   from tsi.csv top-frequency words with glosses from jmdict-simplified's
   xrefs is NOT possible — instead ship the seed list generated from the
   builder's own knowledge, mark `coverage: seed` in VERSIONS.md, and log
   the decision. Coverage degradation is acceptable; blocking is not.
3. **ja candidates:** SKK-JISYO —
   `https://raw.githubusercontent.com/skk-dev/dict/master/SKK-JISYO.L`
   (EUC-JP encoded; convert to UTF-8 in the build step). Fallback: the
   smaller `SKK-JISYO.S` from the same repo.
4. **ja↔en:** `jmdict-simplified` JSON from GitHub releases:
   `https://github.com/scriptin/jmdict-simplified/releases` (pick the
   latest `jmdict-eng` asset; pin the release tag).
5. **es↔en:** FreeDict `spa-eng` and `eng-spa` (TEI XML) from
   `https://github.com/freedict/fd-dictionaries`. Fallback: build from
   `wordfreq` top-N Spanish words + builder-knowledge glosses, mark as
   seed coverage.
6. **es/en frequencies:** `pip install wordfreq` (pin exact version).

## 9. Normative test vectors (golden; verified pre-build)

Readings via the zh tables, keystrokes via §3, grammar via §7:

| plaintext | readings | ciphertext (nospace) |
|---|---|---|
| 你好 | ㄋㄧˇ ㄏㄠˇ | `su3cl3` |
| 植物學 | ㄓˊ ㄨˋ ㄒㄩㄝˊ | `56j4vm,6` |
| 無所不能 | ㄨˊ ㄙㄨㄛˇ ㄅㄨˋ ㄋㄥˊ | `j6nji31j4s/6` |

Unit lengths for 你好: `[3,3]`; for 植物學: `[2,2,4]`; for 無所不能:
`[2,4,3,3]`. These become golden tests in M1 (keystroke layer) and the
你好 triple becomes the M2 sample challenge. Cross-check: the 植物學
vector matches Apple's published Zhuyin documentation independently of
this project. If an implementation disagrees with these vectors, the
implementation is wrong.

Additional required test classes: heteronyms (好 hǎo/hào, 長, 行),
homophone-heavy syllables (shì: 是/事/市/世…), tone-1-terminated units
followed immediately by another unit, empty/OOV candidates (must fall
to tier 3), a 3-segment mixed-language message (e.g. ja + en + zh
ciphertext, Spanish source), and es accented words (año, canción,
pingüino → note ü=`u4`).

## 10. Milestones and acceptance criteria

Each milestone ends with: full `pytest -q` green,
annotated tag, push. Do them in order.

**M1 — graph core + Chinese (tag v0.1).**
Table build pipeline + `tables/VERSIONS.md`; edge interface
(`forward/backward → ordered candidates`); walk evaluator; key schema
(+ JSON-schema validation); `keypath encode|decode` CLI; round-trip
tests over ≥50 zh phrases covering §9's required classes; §9 vectors
pass as goldens. **Accept when:** `keypath encode` 你好 emits `su3cl3`
+ a key, `keypath decode` inverts it, all tests green.

**M2 — sample challenge #1 (tag v0.2).**
`puzzles/challenge-01/`: ciphertext, key, plaintext (golden triple),
`solve-path.md` writeup (recognition → layout inversion → candidates →
coherence), fairness checklist from `docs/03` answered in writing.
**Accept when:** golden test locks the triple; the solve-path doc walks
`su3cl3` → 你好 with the §3 table.

**M3 — English + translation + residual ladder (tag v0.3).**
`en_identity`; zh↔en lexicon edge; mock engine `mockmt-1`; tiers 1/2/3
implemented; leakage metric printed by encoder. **Accept when:** an
English sentence encodes to Chinese-layout ciphertext and decodes back
byte-identical (post-normalization); OOV words round-trip via tier 3;
patch tests prove `apply(patch, mockmt(x)) == x` on the corpus; leakage
reported.

**M4 — Japanese + Spanish + mixed segments (tag v0.4).**
`ja_romaji` (both selector modes) + SKK candidates + JMdict edges;
`es_accent` + FreeDict edges; multi-segment messages with per-segment
language and source-language restoration. **Accept when:** the mixed
3-segment vector class in §9 round-trips; inline-selector ciphertext
decodes without homophone indices in the key; es accent goldens pass.

**M5 — segmentation layer + difficulty knobs (tag v0.5).**
tsi.csv lattice segmentation (word-level zh encoding), per-segment
options (selector mode, hint fields), a `keypath analyze` helper that
reports candidate-set sizes and ambiguity stats for puzzle setting.
**Accept when:** 無所不能 encodes both as one word and as 無/所/不能
with distinct keys, both round-trip.

**M6 — polish (tag v1.0).**
Single-file static web demo (`demo/index.html`: paste ciphertext +
key JSON → decoded message; embeds only the minimal tables needed for
the shipped sample challenges); public-facing `README.md` per
`docs/05`'s template; catalog-style spec entry (`docs/catalog-entry.md`);
sample challenge #2 (mixed-language, harder). **Accept when:** demo
decodes challenge #1 offline in a browser; README quickstart commands
are copy-paste-verified.

## 11. Repository layout

```
keypath/
  README.md  LICENSE  LICENSES/
  docs/                  # these design docs
  keypath/               # package: edges/, layouts/, walk.py, keyspec.py,
                         #   normalize.py, mockmt.py, cli.py
  tables/                # committed compact TSVs + VERSIONS.md
  scripts/fetch_raw.py   # re-derivation of tables/ from pinned sources
  scripts/build_tables.py
  tests/                 # unit + round-trip + golden/
  puzzles/               # challenge-01/, challenge-02/
  demo/                  # index.html (M6)
```
