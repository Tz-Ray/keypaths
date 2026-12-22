# 07 — Extensions Spec, v1.1 → v2.0 (NORMATIVE for extensions)

> **About this copy.** This spec was written while the Python
> implementation was private, and it doubles as the build plan of that
> time. Release steps, and mentions of a private repository or demo,
> describe how it was built, not how to work on it now. DECISIONS,
> PROGRESS, docs/05 and `docs/design/` were internal working files and
> are not included here. The tables, grammar, key format and test
> vectors are current.

> **Amended by `10-v3-spec.md` (added 2026-10-01).** docs/10 is normative
> for v2.1 → v3.0 and amends this document in four places, each marked
> below where it lands: §4's alphabet rule (10 §1.5, Amendment A: `\`
> joins ja_kana's alphabet), the demo rule in §10 (10 §1.6, Amendment
> B), the v2.0 snapshot tests (10 §1.9, Amendment C) and §7's heredoc
> character list (10 §3.3). 10 §1.1 also reads "through v2.0" in §1.7 as
> "through v3.0". Key format summary: `docs/key-format.md`.

`06-build-spec.md` stays authoritative for the v1.0 tables, grammar, key
schema, ordering rules and test vectors, and for the **decoded output of
every v1.0 key**. This document is normative for everything built after
v1.0, and for table/edition acceptance (§1) for keys of every version —
it supersedes the acceptance rule implied by 06 §6 ("`tables_sha256` =
sha256 of the current `tables/VERSIONS.md`"). Where it widens something
06 scoped to "v1" (the language set, the ciphertext alphabet, the key
version), the wider rule applies only to keys with `"keypath": "1.1"`.

This spec was adversarially reviewed before implementation; the counts and pins quoted below were measured then.

## 1. The compatibility contract ("the past is frozen")

1. **Every shipped key decodes byte-identically forever.** Shipped means
   `puzzles/*/key.json` and every key under `tests/golden/`, as of v1.0
   or later. A code change that alters the decoded output of a shipped
   key is a bug, even if it is otherwise an improvement.
2. **The frozen v1.0 corpus.** Before any M7 code change, a corpus of
   keys is minted **with the untouched v1.0 code** into
   `tests/golden/keys-v1.0/` covering every v1.0 path: zh keyed
   (greedy, lattice, explicit `zh_words`, explicit `readings`), ja keyed
   and inline (incl. kana-identity units), en, es, every translation hop
   (en↔zh, en↔ja, es↔en, pivots), tier-2 `mockmt-1`, tier-3 literals,
   and mixed multi-segment messages. Units deliberately select non-zero
   candidates, including members of frequency-tie groups (rank-0-only
   keys are blind to reordering). Next to it,
   `tests/golden/keys-v1.0/derived-order.json` records a sha256 of the
   canonical serialization (sorted keys → ordered value tuples) of every
   candidate map the v1.0 loaders derive from the v1.0 tables, plus
   `mockmt-1` output on a fixed sample. Tests assert both forever: the
   keys decode to their plaintexts, and current code reproduces every
   fingerprint for the v1.0 tables. **A table's frozen meaning is its
   bytes plus the derivation from bytes to ordered candidates.**
3. **Editions.** An *edition* is one manifest. The current manifest is
   `tables/VERSIONS.md` (the edition encode mints against). The v1.0
   manifest and the manifest current at every later release tag
   (`v<major>.<minor>`, annotated) are frozen byte-identically as
   `tables/editions/v<major>.<minor>.md` — e.g. `tables/editions/v1.0.md`,
   sha256 `2e8c5305ac52868917e1f7b48fc0aae20e2f23a4828eda4945ce8230dd260995`.
   A manifest is frozen *before* `tables/VERSIONS.md` first changes after
   its tag. Pre-v1.0 manifests (v0.1–v0.5) are not editions; keys minted
   then were superseded and are not shipped.
4. **Manifest grammar.** Edition files are exactly the files in
   `tables/editions/` matching `^v[0-9]+\.[0-9]+\.md$`; nothing else there
   is an edition. A manifest is UTF-8 with LF line endings. Its table
   list is the lines after `## Processed tables` up to the next line
   starting `## ` or EOF, where a line matching
   `^- ([A-Za-z0-9_.-]+\.tsv): ([0-9a-f]{64})$` is an entry, a line
   starting with two spaces is a note, a blank line is ignored, and any
   other line makes the manifest invalid (as does a missing section, zero
   entries, or a duplicate file). `raw sha256` lines are provenance only
   and never verified at runtime.
5. **Decoder edition check.** A key's `tables_sha256` is accepted iff it
   is the sha256 of `tables/VERSIONS.md` or of an edition file. The
   decoder then (a) verifies **every** table listed in that manifest
   against its recorded sha256 — a mismatch raises `TableMismatchError`
   naming the table; and (b) requires every table read by the key's
   surfaces and hops (each registered surface and hop declares the table
   files it reads) to be listed in that manifest — else
   `KeyValidationError` naming the surface and the missing table.
6. **One root, path-keyed caches.** `tables_dir()` (`KEYPATH_TABLES`,
   else the packaged tables, else the repo's `tables/` — §9) is the single
   root for `VERSIONS.md`, `editions/` and every table; paths in §1 are
   relative to it. Verification may be cached per process only under
   (resolved path, size, mtime_ns, expected sha256). Every value derived
   from a table — including layout inverse maps — is cached keyed by the
   resolved table path; no path-blind `lru_cache(maxsize=1)` accessors.
7. **Tables are immutable; editions are additive.** Through v2.0 a new
   edition may add table files with new names but never drops, renames
   or re-hashes a file listed in an earlier edition, and never changes a
   table's derivation (§1.2). Loaders open fixed file names. Replacing a
   table's contents is out of scope for 07.
8. **The builder is additive.** `scripts/build_tables.py` takes explicit
   targets (`zh_pinyin`, `ko`, `ru`, …) and MUST refuse (non-zero exit) to
   write any file listed in `tables/VERSIONS.md` or an edition. With no
   target it runs **verify mode**: it rebuilds each existing table into
   a temporary directory iff that table's raw inputs are present with
   their pinned sha256, compares against the committed sha256, and fails
   on a mismatch; tables whose raw input is missing or differs from the
   pin are skipped with a note. Writing a new `VERSIONS.md` copies every
   existing source block and entry byte-identically and appends. A raw
   re-fetch whose sha256 differs from its pin (CC-CEDICT is a rolling
   snapshot) is never used to build or check anything. New tables derive
   from committed tables where possible.
9. **Shipped keys are append-only goldens** and are never regenerated;
   this supersedes the pre-v1.0 regeneration practice. A test that
   re-encodes a shipped plaintext asserts: the ciphertext is identical;
   the minted key equals the shipped key with `keypath` and
   `tables_sha256` removed from both; the shipped key's `tables_sha256`
   is an accepted edition; and decode(shipped ciphertext, shipped key) ==
   shipped plaintext. Tests that pinned the *current* edition hash (the
   demo, the CLI's `keypath == "1.0"`) are updated at M7 as mandated
   here — that is not a refactor of a completed milestone.
10. **Line endings.** `.gitattributes` marks `tables/**`, `puzzles/**`,
    `tests/golden/**` and `demo/index.html` as `-text`; a test asserts no
    `\r` in any file under `tables/` (excluding `raw/`).

## 2. Key format 1.1

`keypath` is `"1.0"` or `"1.1"`; encode emits `"1.1"`. The 1.1 schema
is the 1.0 schema with:

- `source_language` and segment `language` ∈ the language table (§3);
- segment `layout` ∈ the layouts registered for that `language`, and
  `route`'s surface tail equal to the tail registered for the
  (language, layout) pair; translation hops before the tail as in 06;
- a `"1.0"` key MUST use only v1 languages (zh ja es en) and v1 layouts
  (zh_daqian ja_romaji es_accent en_identity), else it is invalid.

Everything else is unchanged: `len`, the residual ladder, leakage,
hints, selector modes, translation records. Units on surfaces with no
homophone layer (en, es, ko, ru) MUST NOT carry `homophone_index`.

**Tier-2 free translation** (`mockmt-1`) stays exactly as in 06/M4: only
on the surface (zh, zh_daqian) reached by the single hop en→zh. Encode
raises for `translation_mode: "free"` anywhere else; decode raises for a
tier-2 record in any segment whose layout is not `zh_daqian`.

## 3. Languages and surfaces (v1.1+)

A **surface** is a (language, layout) pair with a fixed route tail. The
segment's `language` is the language of the text the surface consumes;
the `layout` is the IME the typist used.

| language | layout         | route tail                                     | added |
|----------|----------------|------------------------------------------------|-------|
| zh       | `zh_daqian`    | `homophone:zh`, `keystroke:zh_daqian`          | v1.0  |
| zh       | `zh_pinyin`    | `homophone:zh`, `keystroke:zh_pinyin`          | M8    |
| zh       | `ko_dubeolsik` | `homophone:ko_hanja`, `keystroke:ko_dubeolsik` | M9    |
| ja       | `ja_romaji`    | `homophone:ja`, `keystroke:ja_romaji`          | v1.0  |
| es       | `es_accent`    | `keystroke:es_accent`                          | v1.0  |
| en       | `en_identity`  | `keystroke:en_identity`                        | v1.0  |
| ko       | `ko_dubeolsik` | `keystroke:ko_dubeolsik`                       | M9    |
| ru       | `ru_jcuken`    | `keystroke:ru_jcuken`                          | M10   |

Each language's **default layout** is its first row. An encode segment
spec may name a registered layout with an optional `"layout"` field; an
unregistered one raises `EncodeError`. The CLI gains `--layout L` for
single-segment encodes; multi-segment encodes put `layout` in
`--segments`. (zh, ko_dubeolsik) is *hanja conversion* (§6).

The surface registry is keyed by (language, layout). Each surface
provides, from one module: word encode, unit decode, its alphabet, the
tables it reads, and a `unit_candidates` function that `analyze` and
`lookup` both use (so they can never disagree). A unit that does not
parse, or parses to a reading with no candidates, is an error for that
unit — never counted as a candidate set of size 1.

**Normalization** (extends 06 §5.5, still one module): ru joins en/es as
a lowercased language; ko has no case. NFC and space-collapsing apply to
every language; NFKC is never used.

**Joiner rule** (extends M4 decision 8): `SPACED = {en, es, ko, ru}` is
one module-level constant read by every encoder and by decode. The
encoder elides a single U+0020 between two successfully encoded words
iff the message's source language is in SPACED; decode re-inserts
exactly one U+0020 between consecutive word parts iff the same holds.
Any other separator, and any space next to a tier-3 word, is literal.

## 4. Ciphertext grammar 1.1

Still delimiter-free; all boundary information lives in the key. The
alphabet is **layout-local** and supersedes 06 §7's alphabet bullet
(every other 06 §7 rule still applies):

| layout         | unit alphabet                                              |
|----------------|------------------------------------------------------------|
| `zh_daqian`    | `a-z` `0-9` `,` `.` `;` `/` `-` (06 §3, unchanged)         |
| `zh_pinyin`    | `a-z` + tone digits `1`–`5`                                |
| `ja_romaji`    | `a-z` (+ `1`–`9` inline selectors)                         |
| `es_accent`    | `a-z` + selector digits `1`–`6`                            |
| `en_identity`  | `a-z`                                                      |
| `ko_dubeolsik` | `a-z` + shifted `Q` `W` `E` `R` `T` `O` `P`                |
| `ru_jcuken`    | `a-z` + `[` `]` `;` `'` `,` `.` `` ` `` (U+0060, for ё)    |

The union is `a-z`, `QWERTOP`, `0-9` and nine punctuation characters
`,` `.` `;` `/` `-` `[` `]` `'` `` ` ``. No alphabet contains a space or
backslash. *(Amended by 10 §1.5, Amendment A: from v2.4, `\` is in
ja_kana's alphabet only; no alphabet contains a space.)* The decoder rejects any unit containing a character outside
its layout's alphabet. The polysemy now spans letters and punctuation:
`,` is ㄝ on Dàqiān and б on ЙЦУКЕН; `s` is ㄋ, ы or ㄴ by keyboard.

## 5. `zh_pinyin` — Hanyu Pinyin with tone numbers

Same readings and same candidate order as `zh_daqian` (06 §5.1); only
the keystroke layer differs.

- A unit is `spelling + tone digit`: tones 1–4 = `1`–`4`, neutral (˙) =
  `5`. **Every unit ends in a digit**, so pinyin segments are
  self-delimiting — an easier layout, a difficulty knob.
- **Spelling rules** (bopomofo base syllable → a-z), applied to every
  base in `zh_chars.tsv`: standard Hanyu Pinyin with these exact cases —
  - after an initial: ㄧㄡ=iu, ㄨㄟ=ui, ㄨㄣ=un, ㄨㄥ=ong, ㄩㄥ=iong;
  - zero-initial forms are exactly: ㄧ yi, ㄧㄚ ya, ㄧㄛ yo, ㄧㄝ ye,
    ㄧㄞ yai, ㄧㄠ yao, ㄧㄡ you, ㄧㄢ yan, ㄧㄣ yin, ㄧㄤ yang, ㄧㄥ ying;
    ㄨ wu, ㄨㄚ wa, ㄨㄛ wo, ㄨㄞ wai, ㄨㄟ wei, ㄨㄢ wan, ㄨㄣ wen,
    ㄨㄤ wang, ㄨㄥ weng; ㄩ yu, ㄩㄝ yue, ㄩㄢ yuan, ㄩㄣ yun, ㄩㄥ yong;
  - ㄓㄔㄕㄖㄗㄘㄙ alone = zhi chi shi ri zi ci si;
  - ㄩ-finals after ㄌ/ㄋ use `v` (lv, lve, lvan, nv, nve), even where
    mainland dictionaries spell the character otherwise; after ㄐㄑㄒ
    ㄩ is `u` (ju, xue, xuan);
  - the other bare initials (the bopomofo letters used as characters, and
    real characters such as 胠 ㄑ) are spelled by their initial alone:
    ㄅ b, ㄆ p, ㄇ m, ㄈ f, ㄉ d, ㄊ t, ㄋ n, ㄌ l, ㄍ g, ㄎ k, ㄏ h,
    ㄐ j, ㄑ q, ㄒ x;
  - ㄝ alone (ê) = `eh`.
- The builder derives `tables/zh_pinyin.tsv` (base → spelling) from the
  committed `zh_chars.tsv` and MUST verify: (a) the spelling is **total**
  over every base in `zh_chars.tsv` and **injective**; (b) every spelling
  that occurs in no CC-CEDICT pinyin syllable (after lowercasing and
  `u:`→`v`) is on an allowlist recorded in DECISIONS.md with a reason
  (expected: the bare initials, eh, fong, fiao, lvan, nia, yai, …);
  (c) the **CC-CEDICT cross-check**: for each character with exactly
  one libchewing reading and at least one single-character CC-CEDICT
  entry, the character *agrees* if some entry's toneless, normalized
  spelling equals the rule's; the build fails below 95% agreement, and
  DECISIONS.md records the population, the rate, the disagreement
  classes (lexical/reading-source vs other) and the separate
  tone-differs count. zh_pinyin spells libchewing's Taiwan Guoyu
  readings (垃 le4, 息 xi2), which may differ from mainland dictionaries.
  Check (c) runs only if `tables/raw/cedict_ts.u8` has the v1.0 pinned
  sha256; otherwise it is skipped with a note, and the recorded result
  of the run that executed it stands.
- **Index equality:** because the spelling is total, for any zh text and
  segmentation options a `zh_pinyin` key has exactly the word structure
  and `homophone_index` values of the `zh_daqian` key.
- Golden vectors (ciphertext; unit `len`s): 你好 → `ni3hao3` [3,4];
  植物學 → `zhi2wu4xue2` [4,3,4]; 無所不能 → `wu2suo3bu4neng2`
  [3,4,3,5]; 攣 → `lvan2`; 誒 with reading ㄝˋ → `eh4`. Index golden:
  each equals its Dàqiān key's indices (a cross-layout equality test).

## 6. Korean — `ko_dubeolsik` and hanja conversion

**Layout** (KS X 5002 Dubeolsik, shifted keys uppercase):

```
ㅂ=q ㅈ=w ㄷ=e ㄱ=r ㅅ=t ㅛ=y ㅕ=u ㅑ=i ㅐ=o ㅔ=p
ㅁ=a ㄴ=s ㅇ=d ㄹ=f ㅎ=g ㅗ=h ㅓ=j ㅏ=k ㅣ=l
ㅋ=z ㅌ=x ㅊ=c ㅍ=v ㅠ=b ㅜ=n ㅡ=m
ㅃ=Q ㅉ=W ㄸ=E ㄲ=R ㅆ=T ㅒ=O ㅖ=P
compound vowels:  ㅘ=hk ㅙ=ho ㅚ=hl ㅝ=nj ㅞ=np ㅟ=nl ㅢ=ml
compound finals:  ㄳ=rt ㄵ=sw ㄶ=sg ㄺ=fr ㄻ=fa ㄼ=fq ㄽ=ft ㄾ=fx ㄿ=fv ㅀ=fg ㅄ=qt
```

- **Units.** A ko unit is exactly one precomposed syllable U+AC00–U+D7A3
  (decomposed arithmetically, Unicode §3.12, into L+V(+T), each typed as
  above) or exactly one modern compatibility jamo U+3131–U+3163 (51 code
  points, compounds included: ㅋ = `z`, ㄳ = `rt`; ㅋㅋㅋ = `zzz`, three
  units). The 11,223 units map to pairwise-distinct key strings; decode
  is a lookup in the inverse enumeration. Units carry no
  `homophone_index`.
- **ko text.** After NFC (never NFKC), a word is a maximal run of
  `[가-힣ㄱ-ㅣ]`. Every other character is tier-3, including U+3164, the
  archaic jamo U+3165–U+318E, conjoining jamo left uncomposed by NFC
  (U+1100–U+11FF, U+A960–U+A97F, U+D7B0–U+D7FF) and halfwidth jamo
  U+FFA0–U+FFDC — never mapped through compatibility equivalents.
- **ko↔en lexicon — kengdic** (garfieldnate/kengdic, pinned commit; used
  under LGPL-2.0-or-later, the license both its README and
  datapackage.json offer). Keep a row iff its NFC `surface` fully matches
  `^[가-힣]+$` and its gloss is non-empty; rows with the same surface merge
  in ascending `id` order. Each gloss field is split on `,` and `;` at
  parenthesis depth 0; each piece is en-normalized (06 §5.5), stripped,
  and loses at most one leading `a `, `an ` or `the ` (kengdic-specific;
  a leading `to ` is kept, as in CC-CEDICT); empties are dropped and
  duplicates removed keeping the first. That merged list is the ko→en
  list hop indices point into. Match classes (exact / first-gloss /
  any-gloss) are judged per raw row, and tier-1 uses exact-gloss
  candidates only. **en→ko order:** match class, then
  Zipf(ko) desc, then code point. Zipf(ko)(w) uses
  `F = wordfreq.get_frequency_dict('ko', 'best')` (wordfreq==3.1.1, exact
  lookup, **no** tokenizer, no MeCab): `9 + log10(F[w])` if `w ∈ F`; else,
  for `w` = X+`하다` with X non-empty, Zipf(X); else, for `w` = X+`다`,
  Zipf(X); else 0 — rounded to 2 decimals and baked into the table.
- **Hanja conversion** — surface (zh, ko_dubeolsik), edge
  `homophone:ko_hanja`, data libhangul `data/hanja/hanja.txt` (pinned
  commit; the file's own BSD-3-Clause header, © 2005–2006 Choe Hwanjin).
  Parse: split on `:` into (hangul, hanja, gloss); skip `#` comments and
  blank lines. **Candidates** for a hangul syllable are its
  single-character entries in file order (the processed table keeps the
  gloss column for `lookup --gloss`).
  - Text domain and words are zh's: zh normalization, the zh
    segmentation (greedy / lattice / explicit `zh_words`; the bopomofo
    `readings` option raises). Each character of a word is one unit: the
    Dubeolsik keys of its reading, with `homophone_index` = its index
    among that syllable's candidates. A word containing any character
    that is not in `zh_chars.tsv` or has no single-character entry is one
    tier-3 literal (the zh_daqian word granularity).
  - **Reading choice (encode only)**: if hanja.txt has an entry whose
    hanja equals the word, whose hangul has the same length, and whose
    every character is a single-character candidate under its aligned
    syllable, the first such entry in file order gives the readings (so
    the initial-sound law comes out right: 論文 논문, 討論 토론). Otherwise
    each character takes its **primary reading**: the syllable s
    maximizing the number of multi-character hanja.txt entries with
    len(hangul) = len(hanja) in which the character is aligned with s;
    ties → lowest candidate index → first in file. The builder bakes word
    and primary readings into a committed table. *Amended 2026-09-23:* hanja.txt also lists North-Korean readings,
    which sort first (녀자 before 여자, 력사 before 역사). So encode then
    applies South-Korean orthography to the baked reading of a word of
    ≥ 2 characters:
    - syllable 0 with initial ㄹ takes ㅇ before ㅑ ㅕ ㅖ ㅛ ㅠ ㅣ, and ㄴ
      before any other vowel;
    - syllable 0 with initial ㄴ before ㅑ ㅕ ㅖ ㅛ ㅠ ㅣ takes ㅇ;
    - a later 렬/률 after a syllable with no final or a ㄴ final becomes
      열/율.

    Each change is made only where the new syllable lists the character
    as a candidate: 歷史 역사, 女子 여자, 比率 비율, 分裂 분열, but 你們
    stays 니문 and 行列 stays 항렬. A one-character word keeps its primary
    reading (年 년). The baked table is unchanged. Decode never depends on
    this choice (the syllable is in the ciphertext, the index in the key).
  - Direct hanja conversion requires `source_language` zh; from other
    sources the surface is reached through the en pivot.
- Golden vectors: 안녕하세요 → `dkssudgktpdy`; 한국어 → `gksrnrdj`;
  빠르다 → `Qkfmek`; ㅋㅋㅋ → `zzz`; and on (zh, ko_dubeolsik): 國家 →
  `rnrrk`, 十月 → `tldnjf`, 北京 → `qnrrud` (erratum: printed `qnrrudd` until 2026-09-23, DECISIONS M9), 論文 → `shsans`,
  討論 → `xhfhs`. Ciphertext goldens never depend on lexicon contents.

## 7. Russian — `ru_jcuken`

**Layout** (Windows "Russian" ЙЦУКЕН, KLID 00000419 = macOS "Russian –
PC", on US key positions; Apple's default "Russian" layout differs, so
hints must say "PC"):

```
й=q ц=w у=e к=r е=t н=y г=u ш=i щ=o з=p х=[ ъ=]
ф=a ы=s в=d а=f п=g р=h о=j л=k д=l ж=; э='
я=z ч=x с=c м=v и=b т=n ь=m б=, ю=. ё=`
```

- ru text is NFC + lowercased; words are maximal runs of `[а-яё]` (note
  ё is outside `а-я`); everything else is tier-3; spaced joiner. One unit
  per word, no `homophone_index`.
- **ru↔en lexicon — FreeDict `rus-eng` 2025.11.23** (TEI source release
  from download.freedict.org, WikDict-generated, CC BY-SA 3.0; sha512
  checked against freedict-database.json, sha256 pinned in VERSIONS.md).
  For each TEI `entry`, keep it iff its NFC `form/orth` fully matches
  `^[а-яё]+$` (capitalized proper nouns and multiword entries are
  dropped; no ё→е folding). Translations are every
  `cit[@type='trans']/quote` in document order, markup removed,
  en-normalized; drop any that is empty or contains Cyrillic, `/` or a
  tab. Entries sharing a headword merge in file order; duplicates are
  removed keeping the first; headwords left with none are dropped.
  **ru→en order** (the list en→ru hop indices point into): en Zipf desc
  (baked millis), tie lexicographic — as es_en_freedict. **en→ru**: the
  derived reverse index, Zipf(ru) desc (`zipf_frequency(w, 'ru')` needs
  no extras), tie code point (ё after я).
- Golden vectors: привет → `ghbdtn`; хорошо → `[jhjij`; ёжик → `` `;br ``.
- ЙЦУКЕН ciphertext contains shell metacharacters, so `decode` and
  `analyze` accept `--ciphertext-file PATH` (`-` = stdin; one trailing
  newline stripped; exclusive with the positional). Docs use it with a
  quoted heredoc whenever a ciphertext contains `' " $ \ ; [ ]` or `` ` ``.
  *(Amended by 10 §3.3: the shell set grows with the v3 alphabets; see
  there for the current list.)*

**Data ladders** (extend 06 §8; pins recorded in VERSIONS.md): hanja.txt
raw URL at the pinned commit → the same commit's codeload tarball (same
sha256) → no fallback (the goldens depend on it; defer and log).
kengdic: raw URL → codeload tarball → `coverage: seed`. rus-eng:
2025.11.23 → 2024.10.10 (logged) → `coverage: seed`.
`tables/LICENSES.md` records every source's license (v1.0 sources
included, spa-eng's exact TEI `<availability>` text, wordfreq's data
license) and ships as package data; a test fails if a `## Source:` block
lacks a `license:` line or is missing from LICENSES.md.

## 8. The hunter's toolkit (dCode-style, still no solver)

The catalog tradition ships tools for the *mechanical* steps. Neither
command searches splits, routes, layouts or coherence: they answer
questions about **one unit, on a layout the human already chose**, so
docs/03 §4 stands and layout recognition (06 §4.1, 03 §2) stays a human
gate.

- `keypath layouts [LAYOUT]` — print the pinned keyboard map(s), the
  public "keyboard picture" a hint would point at.
- `keypath lookup --layout L [--language X] [--top N] [--gloss] CHUNK...`
  — `--layout` is **required** (missing → usage error, exit 2); lookup
  never reports which layouts accept a chunk. For each chunk and each
  surface with layout L (narrowed by `--language`): well-formed yes/no
  (with the violated rule); the reading (zh: bopomofo, plus numbered
  pinyin once `zh_pinyin.tsv` exists; ja: kana; ko: hangul; es/en/ru:
  the word); the candidate-set size; and the first N (default 10)
  candidates as `rank:candidate`, rank 0-based and equal to the
  `homophone_index` a key would carry. ja: a chunk ending in `1`–`9` is
  an inline unit and the selected candidate is marked. Identity and
  bijective surfaces report size 1. `--gloss` adds CC-CEDICT (zh),
  JMdict (ja) or hanja.txt meaning (zh via ko_hanja) glosses.
- `keypath analyze` uses the same `unit_candidates` per surface.

## 9. Packaging and CI

- `tables_dir()` resolution: `KEYPATH_TABLES` → the packaged
  `keypath/_tables/` (used iff it contains `VERSIONS.md`) → the repo's
  `tables/`. The wheel maps `tables/` to `keypath/_tables/` with exactly
  `VERSIONS.md`, `LICENSES.md`, `*.tsv` and `editions/*.md` — never
  `raw/`.
- A GitHub Actions workflow (ubuntu-latest, Python 3.11 and 3.12) runs
  `pytest -q` on push and pull request, plus a job that builds the wheel,
  installs it into a fresh venv and, from outside the repo with
  `KEYPATH_TABLES` unset, encodes 你好 → `su3cl3`, decodes both shipped
  challenges, and asserts the wheel contains every table listed in every
  edition, `editions/v1.0.md`, and no `/raw/` path. CI is offline after
  install. The same wheel check runs locally as a test when `pip`/`build`
  are available.

## 10. Milestones and acceptance criteria

Same ritual as 06 §10: full `pytest -q` green, `PROGRESS.md` updated,
annotated tag, push. *(Amended by 10 §1.6, Amendment B: the private demo
freezes at challenges 01–06, and the public site is the browser decoder
for later work; and by 10 §1.9, Amendment C, for the tests that pin the
v2.0 registry.)* From M8 on, every milestone that changes
`tables/VERSIONS.md` also regenerates `demo/index.html`, and the demo
must still decode every shipped challenge.

**M7 — foundations (tag v1.1).** The frozen v1.0 corpus (§1.2) minted
first, from untouched v1.0 code. Editions + manifest grammar +
verification (§1.3–1.6), the additive builder (§1.8), `.gitattributes`
(§1.10), key format 1.1 (§2), the (language, layout) surface registry
and SPACED constant (§3), layout-local alphabets (§4), toolkit +
`--ciphertext-file` (§7, §8), analyze through the registry, packaging +
CI (§9), `tables/LICENSES.md`. The demo embeds `editionHashes` (sha256 of
`VERSIONS.md` and every edition file) and accepts a key iff its
`keypath` is "1.0"/"1.1" and its `tables_sha256` is among them.
**Accept when:** the frozen corpus and both shipped challenges decode;
the derived-order fingerprints reproduce; `git diff v1.0 --
puzzles/*/key.json tests/golden/` is empty; flipping one byte of any
table (fresh temp root per table, so no cache can mask it) makes
decoding a key of that edition fail naming the table; `keypath lookup
--layout zh_daqian su3` lists `0:你`; `keypath lookup su3` exits 2;
analyze and lookup agree on every unit of both challenges; a unit with a
character outside its layout's alphabet is rejected; the builder's
verify mode passes and its write guard trips on a frozen table; a fresh
non-editable wheel install encodes 你好 → `su3cl3` from outside the repo.

**M8 — `zh_pinyin` (tag v1.2).** §5. **Accept when:** the §5 goldens
pass; builder checks (a)–(c) pass and are recorded; indices equal the
Dàqiān key's across the whole zh round-trip corpus; a message mixing
Dàqiān and Pinyin segments round-trips; `analyze` reports 32 candidates
for `ni3` on (zh, zh_pinyin); free mode on zh_pinyin raises.

**M9 — Korean (tag v1.3).** §6. **Accept when:** the §6 goldens pass;
the exhaustive 11,223-unit test passes; tier-3 tests for ᄏᄏᄏ, U+3165 and
U+FFA1 round-trip; en→ko and ko→en routes round-trip; `analyze` reports
58 candidates for `rnr` on (zh, ko_dubeolsik) and 1 on (ko,
ko_dubeolsik); a message with source ko and segments [ko (≥2 words), ko
→en→zh on ko_dubeolsik, ko→en] round-trips; free mode on the hanja
surface raises.

**M10 — Russian (tag v1.4).** §7. **Accept when:** the §7 goldens pass;
an es→en→ru pivot round-trips; a message whose ciphertext has ЙЦУКЕН
punctuation keys next to Dàqiān punctuation keys round-trips; `август`'s
ru→en list starts with `august`.

**M11 — puzzle pack (tag v1.5).** At least three new challenges, each a
golden triple + `solve-path.md` + fairness checklist + tests that
recompute the solve path's facts from `tables/`, leakage < 0.05, and
together exercising every layout added since v1.0. The offline demo
decodes **every** shipped challenge (its JS decoder grows to the layouts
they use, still embedding only the minimal tables).
`docs/08-puzzle-setting-guide.md` teaches setting a fair puzzle with the
tools.

**M12 — v2.0.** README, catalog entry and docs/05 framing updated for
seven layouts; `docs/09-analysis.md` measures from the tables the
ambiguity each layout adds: candidate-set size distributions, the share
of chosen candidates at rank 0 on the test corpora, and key size in bits
(per message, Σ log2(n) over every keyed choice from a set of size n,
plus 8 × the UTF-8 bytes of tier-2/3 residual text; JSON syntax
excluded). A final adversarial review; `PROGRESS.md` says
COMPLETE (v2.0).
