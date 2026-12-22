# 08 — Setting a fair KeyPath puzzle

A practical guide for setters. It covers the decisions behind a
KeyPath challenge: the message, the keyboards, the hint, the segment
boundaries and the translation routes. For each one it shows the tool
that checks it. The twelve shipped challenges in `puzzles/` are the
worked examples. The rules applied come from three places:

- fairness: docs/03 §5;
- leakage under 0.05: docs/06 §6;
- the compatibility contract: docs/07 §1.

**Spoilers.** This guide discusses the solutions of all twelve
challenges. Solve them first.

**Contents.** §1 What a solver does, and what you control; §2 Choose a
message and an audience; §3 Layouts are difficulty knobs; §4 Cluing
recognition; §5 Segment boundaries and leakage; §6 Translation routes
through English; §7 Candidate depth; §8 Measuring a draft with analyze
and lookup; §9 The fairness checklist (docs/03 §5); §10 Pre-flight
checklist; §11 Pack II: budgets, seams, puns and a meta.

**Conventions.**

- Every command block shows a real run. Its first line is the command,
  run from the repository root, and the rest is exactly what it prints.
  In a checkout the program is `.venv/bin/keypath`.
- `tests/test_setting_guide.py` runs every block in order and fails if
  any output differs. It also recomputes every table and quoted fact
  below from the keys and `tables/`, so the guide cannot drift from the
  data.
- Drafts are written to `draft*.json` and `probe.json` in the current
  directory. `.gitignore` ignores these names at the repository root,
  so following along leaves `git status` clean.
- A *rank* is 0-based: rank 0 is the first candidate. It is the
  `homophone_index`, or the translation `index`, that a key records.
  `keypath lookup` prints candidates as `rank:candidate`. One document
  counts from 1: 02's solve path, frozen with the rest of its folder
  since v1.0, says "ranks 2/1/2" for what this guide calls 1, 0 and 1.

## 1. What a solver does, and what you control

A solver has the ciphertext, the public page (`README.md`) and the
public tables. They never see the key. The intended solve has four
kinds of step, and every solve path in `puzzles/` is built from them:

1. **Recognition.** Which keyboards typed this, and where does each one
   start?
2. **Layout inversion.** Turn the keys back into readings: bopomofo,
   pinyin, hangul, Cyrillic, kana or accented letters.
3. **Candidates.** List each reading's ranked homophones, and each
   translated word's dictionary lists.
4. **Coherence.** Find the one reading that makes sense and that the
   whole message confirms.

You control six things:

- the message and its source language;
- how the message is split into segments;
- each segment's layout;
- each segment's route (typed as it is, or translated first);
- for Chinese, the split into words (`--zh-words`, or `"zh_words"` in a
  segment), which decides each word's reading;
- the hint.

The encoder does the rest. The ranks a key records follow from these
choices and the tables' fixed order (docs/06 §5). You never pick a rank
by hand. So you tune a puzzle by changing the message, the segments,
the words or the layouts, and then measuring again.

### The pack at a glance

| # | title (or hint) | level | source | segments, in ciphertext order | units (forced) | keyspace | leakage |
|---|---|---|---|---|---|---|---|
| 01 | *Type it like a local.* | entry | zh | `zh_daqian` | 2 (0) | 10^2.11 | 0/2 = 0.000 |
| 02 | *dos teclados, un mensaje* | step up | es | `es_accent` · `zh_daqian` via es>en>zh | 8 (5) | 10^4.21 | 1/42 = 0.024 |
| 03 | The Key Right of the Space Bar | easy | ko | `ko_dubeolsik` | 20 (20) | 10^0.0 | 0/26 = 0.000 |
| 04 | Mother Tongue | medium | ru | `ru_jcuken` · `zh_pinyin` via ru>en>zh | 13 (12) | 10^1.36 | 1/56 = 0.018 |
| 05 | A Friend from Afar | hard | zh | `zh_pinyin` · `ko_dubeolsik` (hanja) · `ru_jcuken` via zh>en>ru · `ko_dubeolsik` (hanja) · `zh_pinyin` | 21 (1) | 10^30.96 | 0/21 = 0.000 |
| 06 | Each in Its Own Way | expert | zh | `ko_dubeolsik` (hanja) · `zh_pinyin` · `ru_jcuken` via zh>en>ru · `zh_daqian` · `ko_dubeolsik` (hanja) | 20 (1) | 10^31.53 | 0/21 = 0.000 |
| 07 | Every Key a Shape | easy | zh | `zh_cangjie` | 7 (7) | 10^0.0 | 0/7 = 0.000 |
| 08 | A Question from Hanoi | medium | vi | `vi_telex` | 13 (13) | 10^0.0 | 0/52 = 0.000 |
| 09 | One Handover | medium | zh | `zh_eten` · `zh_daqian` | 11 (0) | 10^13.58 | 0/11 = 0.000 |
| 10 | Metal and Orchids | hard | zh | `zh_cangjie` · `zh_quick` | 16 (8) | 10^12.06 | 0/16 = 0.000 |
| 11 | Digits, Three Ways | expert | en | `el_greek` via en>el · `zh_jyutping` via en>zh · `ja_kana` via en>ja · `zh_eten` via en>zh | 15 (11) | 10^4.19 | 3/68 = 0.044 |
| 12 | The Key You Carried | meta | zh | `zh_quick` | 5 (0) | 10^8.22 | 0/5 = 0.000 |

The numbers are `keypath analyze` on each shipped key and ciphertext:

- *units (forced)*: how many units the ciphertext has, and how many of
  them have a single candidate;
- *keyspace*: the total homophone keyspace, the sum of log10 of every
  unit's candidate-set size. It counts the setter's choices, an upper
  bound: a solver reading the top candidates by context does far less
  work (docs/09 §8);
- *leakage*: the share of the plaintext stored verbatim in the key.

The level is the `Difficulty:` line of each README. 01 and 02 predate
that line; their solve paths call them the introductory challenge and
the step up from #1.

### Erratum: the solve paths describe v2.0

Solve paths 01–06 describe the seven layouts of v2.0 (tag v2.0). Their
folders are frozen (§10), so where one of them counts or compares the
layouts (which of them type a digit or a capital, on which of them a
chunk reads as a word), it means those seven, and its tests check it
over them. A layout added later that makes one of those statements
false is listed here, with the release that added it:

- v2.3, `vi_vni`: 04 says "Four of the seven layouts have a `2`". VNI
  types a `2` too (the huyền tone), so five layouts do, and `cha2` is
  well-formed there, as the Vietnamese syllable chà.
- v2.4, `zh_eten`: ETen types a `2` too (the tone ˊ), so six layouts
  have one. `cha2` is not well-formed there: it reads ㄒㄏㄚˊ, which is
  no syllable.
- v2.4, `zh_jyutping`: Jyutping types a `2` too (Cantonese tone 2), so
  seven layouts have one. `cha2` is not well-formed there: no Jyutping
  reading is spelled `cha` (茶 is `caa4`).
- v2.4, `ja_kana`: 03 says `ko_dubeolsik` is the only layout whose
  alphabet has capitals. Kana types `V` (ゐ) and `Z` (っ) with Shift,
  so two layouts do, though 03's `E`, `R`, `Q` and `T` are still
  Dubeolsik's alone. Kana types a `2` too (ふ), so eight layouts have
  one, and `cha2` is well-formed there, as the kana そくちふ, which is
  no word. 05 says `lheu` reads as a word on one layout only; it also
  parses on `ja_kana`, as the kana りくいな, which is no word either.
- v2.5, `el_greek`: Greek types `W` (the dialytika-tonos, ΐ is `Wi`)
  with Shift, so three layouts have capitals, though 03's `E`, `R`, `Q`
  and `T` are still Dubeolsik's alone. Greek types no `2`. `lheu` also
  parses on `el_greek`, as ληεθ, which is no word.

## 2. Choose a message and an audience

Every solve ends in coherence: the solver knows they are done because
the message makes sense. So choose a message that confirms itself. The
pack uses four kinds:

- **A common phrase.** 01 is 你好. Any solver with a dictionary can
  confirm it.
- **A sentence that completes itself.** The easy part leaves a gap that
  the hard part must fill. 02 reads "el pingüino canta la canción ___
  ___ ___", and 04 reads "…везу книгу и ___".
- **A meme.** 03 opens with `dkssudgktpdy`, the best-known wrong-layout
  string on the Korean internet.
- **A famous text,** which a solver can look up once they recognize
  it. 05 is the opening line of the Analects. 06 is the first sentence
  of Anna Karenina in its standard Chinese rendering. A known text is
  also what makes deep candidates fair (§7).

Decide who the solver is. 03 ends in ㅋㅋ, which a Korean reader
recognizes at once and anyone else must look up. 05 and 06 reward
knowing the classics, and their hints (the Master, Seoul, Tolstoy's
words in Russian) are enough to search for the text. If the audience
needs it, say on the public page what kind of message to expect: 01
says "two characters of very common courtesy", 03 "one ordinary line
of chat".

**Keep the plaintext clean.** The encoder normalizes plaintext first
(docs/06 §5: NFC, lowercase for en, es, ru, vi and el, spaces collapsed).
Then any character the route cannot type, such as punctuation or a
digit, is stored in the key as a tier-3 literal and counts as leakage.
Here is the Analects line with its punctuation:

```
$ keypath encode --source-lang zh --out draft.json 子曰：學而時習之，不亦說乎？
y3m,vm,6-6g6vu651j6u4gjicj
leakage: 0.214
```

Three of the fourteen characters are punctuation, so the leakage is
3/14, far over the limit. Challenge 05 ships the passage without
punctuation, at 0.000. Its solve path puts the punctuation back in the
coherence step.

## 3. Layouts are difficulty knobs

### The fifteen layouts

Fifteen layouts carry sixteen surfaces. A surface is a language typed on
a layout. Dubeolsik has two, because it types both Korean and Chinese.

| surface | alphabet | a unit is | candidates | shipped in |
|---|---|---|---|---|
| `(zh, zh_daqian)` | `a-z 0-9 , - . / ;` | one syllable; a tone key ends it, and tone 1 types no key | homophones | 01, 02, 06, 09 |
| `(zh, zh_pinyin)` | `a-z 1-5` | one syllable, always ending in its tone digit | homophones | 04, 05, 06 |
| `(ja, ja_romaji)` | `a-z 1-9` | one word's romaji, plus a selector digit in inline mode | homophones | — |
| `(es, es_accent)` | `a-z 1-6` | one word; a digit after a letter picks its accent | 1 | 02 |
| `(en, en_identity)` | `a-z` | one word | 1 | — |
| `(ko, ko_dubeolsik)` | `a-z E O-R T W` | one hangul syllable or lone jamo | 1 | 03 |
| `(zh, ko_dubeolsik)` | `a-z E O-R T W` | one Chinese character, typed as its Korean reading | homophones | 05, 06 |
| `(ru, ru_jcuken)` | `` a-z ' , . ; [ ] ` `` | one word | 1 | 04, 05, 06 |
| `(zh, zh_cangjie)` | `a-y` | one Chinese character's Cangjie code, one to five letters | same code | 07, 10 |
| `(zh, zh_quick)` | `a-y` | one Chinese character's Quick code, one or two letters | same code | 10, 12 |
| `(vi, vi_telex)` | `a-z` | one Vietnamese syllable, its marks and tone typed as letters | 1 | 08 |
| `(vi, vi_vni)` | `a-z 1-9` | one Vietnamese syllable, its marks and tone typed as digits | 1 | — |
| `(zh, zh_eten)` | `a-z 0-4 7-9 ' , - . / ; =` | one syllable on the ETen keys; a tone key ends it, and tone 1 types no key | homophones | 09, 11 |
| `(zh, zh_jyutping)` | `a-z 1-6` | one Chinese character's Cantonese reading, always ending in its tone digit | homophones | 11 |
| `(ja, ja_kana)` | `` a-z V Z 0-9 & ' ( ) * + , - . / ; = [ \ ] ` `` | one word's kana, key by key; a voiced kana adds `[`, a semi-voiced one `]` | homophones | 11 |
| `(el, el_greek)` | `a-p r-z W : ;` | one Greek word, letter by letter; an accented vowel is a dead key (`;` `:` `W`) and then the vowel | 1 | 11 |

`keypath layouts` prints each keyboard. The knobs below are the ones the
pack turns.

### Self-delimiting Pinyin, tone-1 Dàqiān

Dàqiān and Pinyin share readings and candidate order, so a key's
ranks are the same on either (docs/07 §5). What differs is how hard the
stream is to cut. Every Pinyin unit ends in its tone digit, tone 1
included. On Dàqiān, tone 1 types no key at all:

```
$ keypath encode --source-lang zh --layout zh_pinyin --out draft.json 開車
kai1che1
leakage: 0.000
```

```
$ keypath encode --source-lang zh --out draft.json 開車
d9tk
leakage: 0.000
```

Nothing in `d9tk` marks where 開 ends, so the solver has to try cuts:

```
$ keypath lookup --layout zh_daqian --top 3 d9 tk d9tk
d9 · (zh, zh_daqian) · well-formed: yes
  reading: ㄎㄞ / kai1
  candidates: 5
  0:開 1:侅 2:痎  (+2 more)

tk · (zh, zh_daqian) · well-formed: yes
  reading: ㄔㄜ / che1
  candidates: 6
  0:車 1:硨 2:莗  (+3 more)

d9tk · (zh, zh_daqian) · well-formed: no
  violated rule: unit 'd9tk' maps to 'ㄎㄞㄔㄜ', which is not a syllable in the reading table
```

It gets harder than that: every phonetic key alone is a well-formed
Dàqiān unit, because libchewing lists each bopomofo letter as a
candidate of its own reading. For example, `d` types ㄎ, whose only
candidate is ㄎ. So a run without digits could always be Dàqiān, one
tone-1 syllable at a time. Single keys often type characters too (in
06's `ctvmz`, `t` is 吃 and `vm` is 需). What rules Dàqiān out is that
no cut of the run types only characters: every cut leaves some key
typing a bare phonetic letter. The solve paths of 05 (`dblheu…`) and
06 (`ctvmz`) make that argument.

How the pack uses this:

- 04, 05 and 06 type in Pinyin the Chinese that should be easy to cut:
  04's `cha2`, 05's opening line and 06's foothold `bu2xing4de5`.
- 06 keeps one Dàqiān segment, `ek4u.3ek42k7`. Its `7` and its `.` rule
  out Pinyin.
- 01's syllables are both tone 3 (`su3cl3`), so its Dàqiān cuts itself.

If you want a hard Dàqiān segment, make it heavy in tone 1.

### Bijective and homophone surfaces

The ko, ru, es, en, vi and el surfaces are bijective: each unit has
exactly one reading and one candidate, so the key carries no index. The
solver's work there is recognition and finding the word boundaries, and
every unit is forced (03: 20 of 20).

The zh, ja and hanja surfaces have homophones: each reading has a
ranked candidate list, and the key carries the rank. That is where
coherence does the work; 05 and 06 each have a keyspace near 10^31.

The same keys can be both:

```
$ keypath lookup --layout ko_dubeolsik --top 3 rnr
rnr · (ko, ko_dubeolsik) · well-formed: yes
  reading: 국
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:국

rnr · (zh, ko_dubeolsik) · well-formed: yes
  reading: 국
  candidates: 58
  0:國 1:局 2:菊  (+55 more)
```

### Same text, different depth

The layout also sets how deep the picks are. Here are the same five
characters typed in Pinyin and as hanja:

```
$ keypath encode --source-lang zh --layout zh_pinyin --out draft.json 都是相似的
dou1shi4xiang1si4de5
leakage: 0.000
```

```
$ keypath encode --source-lang zh --layout ko_dubeolsik --out draft-hanja.json 都是相似的
ehtltkdtkwjr
leakage: 0.000
```

The Pinyin key picks ranks 0, 0, 0, 3 and 1; the hanja key picks 5, 9,
1, 19 and 1. 06 types this stretch as hanja, and the famous text
carries the solver through the deep picks (§7). It can go the other
way too: 亦 is rank 12 of 215 under Pinyin `yi4` but rank 1 of 83 under
hanja 역 (`dur`).

### Shape keyboards: Cangjie and Quick

Cangjie (倉頡) types a character by its shape: its code is one to five
letters, each standing for a radical on the keyboard picture
(`keypath layouts zh_cangjie`). Quick (速成) keeps only the code's first
and last letters. Both read Chinese text as the other Chinese layouts
do, word by word, but a unit is a character's code, not a reading, and
the key's index picks among the characters that share the code:

```
$ keypath encode --source-lang zh --layout zh_cangjie --out draft.json 歡迎家
tgnoyhvljmso
leakage: 0.000
```

```
$ keypath encode --source-lang zh --layout zh_quick --out draft.json 歡迎家
toyljo
leakage: 0.000
```

The two turn the knobs of this section in opposite directions. A
Cangjie code almost always names one character, so the key picks
almost nothing, and the work is the cut: nothing marks where a code
ends, and most prefixes of a code are codes too:

```
$ keypath lookup --layout zh_cangjie tgno tg tgn
tgno · (zh, zh_cangjie) · well-formed: yes
  reading: tgno / 廿土弓人
  candidates: 3
  0:歡 1:莰 2:羑

tg · (zh, zh_cangjie) · well-formed: yes
  reading: tg / 廿土
  candidates: 2
  0:芏 1:𦍌

tgn · (zh, zh_cangjie) · well-formed: no
  violated rule: unit 'tgn' is not a code on layout zh_cangjie: no character of zh_cangjie.tsv has it
```

Quick is easy to cut, one or two letters a unit, but each code gathers
dozens of characters, so coherence has to carry the ranks, as it does
on Dàqiān:

```
$ keypath lookup --layout zh_quick --top 3 to yl jo
to · (zh, zh_quick) · well-formed: yes
  reading: to / 廿人
  candidates: 59
  0:歡 1:欺 2:蒙  (+56 more)

yl · (zh, zh_quick) · well-formed: yes
  reading: yl / 卜中
  candidates: 38
  0:新 1:部 2:近  (+35 more)

jo · (zh, zh_quick) · well-formed: yes
  reading: jo / 十人
  candidates: 29
  0:家 1:定 2:軟  (+26 more)
```

**Budget the cut.** On Cangjie the cut is the puzzle, so pay for it in
the hint. The twelve keys of 歡迎家 cut into Cangjie codes 180 ways, and
the nineteen of 學而時習之 3,366 ways; on Quick they cut 13 and 89 ways.
No `keypath` command lists the cuts, since enumerating the splits of a
stream is a solver's job (docs/10 §8.1); docs/09 measures them over
the test corpora as unit-boundary bits. Two things make a long Cangjie
stretch fair:

- a unit count in the hint: "five characters" leaves only the cuts
  into five codes;
- a crib: a character or word the solver can guess, type, and find in
  the stream, such as a name or the opening of a famous text.

`keypath type` shows what a crib types on a layout, unit by unit, with
the rank the key would record and the size of its set, before you mint
anything:

```
$ keypath type --layout zh_cangjie 學而時習之
(zh, zh_cangjie)
學 hbnd 0/1
而 mbll 0/1
時 agdi 0/1
習 smha 0/1
之 ino 0/1
```

```
$ keypath type --layout zh_quick 學而時習之
(zh, zh_quick)
學 hd 0/61
而 ml 0/54
時 ai 0/17
習 sa 1/15
之 io 0/20
```

Like `lookup`, `type` needs `--layout`, and it never tries another
layout or another split: it types the text the way `encode` would, word
split included.

**Mind the `x` codes.** Cangjie has gone through several generations,
and charts and IMEs disagree on some codes. KeyPath's codes are
Unihan's (Unicode 18.0.0). The codes that differ most across
generations contain `x` (難, the difficult-character key), so
`keypath analyze` flags every unit whose code contains one:

```
$ keypath encode --source-lang zh --layout zh_cangjie --out draft.json 我與你
hqihxyconf
leakage: 0.000
```

```
$ keypath analyze --key draft.json hqihxyconf
keypath 1.1 · source language: zh
segment 0: zh/zh_cangjie selector=keyed words=3 units=3 literal_chars=0 translated=0
  route: shape:zh_cangjie -> keystroke:zh_cangjie
  candidate set sizes: [1, 1, 1] (forced: 3, keyspace ~10^0.0)
  unit 1 'hxyc': code contains x (難), the kind of code that differs most across Cangjie generations
total homophone keyspace ~10^0.0
leaked chars (tier 2/3): 0
leakage: 0.000 (0/3 chars)
```

Prefer characters without them, and let the solve path quote KeyPath's
own `lookup` output for each code, never another chart's.

A character with no Cangjie code (a bopomofo letter, 〇, a few rare
ideographs) makes its whole word a tier-3 literal, as on the other
Chinese layouts. Neither layout accepts the bopomofo `readings` option
or free translation.

### Keyed and inline Japanese

Japanese has two selector modes:

- **Keyed** (the default) puts the rank in the key.
- **Inline** types the choice into the ciphertext as a digit 1–9 after
  the word (digit n picks rank n − 1), so the solver can read it.

```
$ keypath encode --source-lang ja --out draft-ja.json 紙
kami
leakage: 0.000
```

```
$ keypath encode --source-lang ja --selector-mode inline --out draft-ja-inline.json 紙
kami2
leakage: 0.000
```

```
$ keypath analyze --key draft-ja.json kami
keypath 1.1 · source language: ja
segment 0: ja/ja_romaji selector=keyed words=1 units=1 literal_chars=0 translated=0
  route: homophone:ja -> keystroke:ja_romaji
  candidate set sizes: [15] (forced: 0, keyspace ~10^1.18)
total homophone keyspace ~10^1.18
leaked chars (tier 2/3): 0
leakage: 0.000 (0/1 chars)
```

```
$ keypath analyze --key draft-ja-inline.json kami2
keypath 1.1 · source language: ja
segment 0: ja/ja_romaji selector=inline words=1 units=1 literal_chars=0 translated=0
  route: homophone:ja -> keystroke:ja_romaji
  candidate set sizes: [1] (forced: 1, keyspace ~10^0.0)
total homophone keyspace ~10^0.0
leaked chars (tier 2/3): 0
leakage: 0.000 (0/1 chars)
```

The keyed unit is one choice among 15. The inline unit is forced, but
its `2` is one more digit that means something different on each
layout (§4). Only challenge 11 uses Japanese: one keyed word on
`ja_kana`, reached by a hop from English. No shipped challenge uses
`ja_romaji`, and the offline demo, frozen at challenges 01–06, reads
neither (§10).

### JIS kana: Japanese on the kana keys

`ja_kana` types the same Japanese as `ja_romaji`, kana by kana, on the
JIS kana keyboard read at US key positions (docs/10 §5). Each key has
its own kana, Shift gives seven more, and a voiced kana is its base key
followed by `[` (が is `t[`), a semi-voiced one its base key followed by
`]` (ぱ is `f]`):

```
$ keypath layouts ja_kana
ja_kana: JIS kana on a US keyboard, as Mozc's macOS kana table (SKK kanji candidates)
  surfaces: (ja, ja_kana)
  alphabet: a-z V Z 0-9 & ' ( ) * + , - . / ; = [ \ ] `
  keyboard (ja_kana.tsv), each key drawn as `key kana`:
    ` ろ  1 ぬ  2 ふ  3 あ  4 う  5 え  6 お  7 や  8 ゆ  9 よ  0 わ  - ほ  = へ
             q た  w て  e い  r す  t か  y ん  u な  i に  o ら  p せ  [ ゛  ] ゜  \ む
              a ち  s と  d し  f は  g き  h く  j ま  k の  l り  ; れ  ' け
                  z つ  x さ  c そ  v ひ  b こ  n み  m も  , ね  . る  / め
  shift layer: & ゃ (Shift 7) · * ゅ (Shift 8) · ( ょ (Shift 9) · ) を (Shift 0) · + ゑ (Shift =) · Z っ (Shift z) · V ゐ (Shift v)
  voiced kana: base key + [ (゛): が t[ ぎ g[ ぐ h[ … (20 kana) · base key + ] (゜): ぱ f] ぴ v] ぷ 2] … (5 kana)
  a unit is one word's kana, key by key: the readings, SKK candidates and indices are ja_romaji's; digits are kana, so there is no inline selector
```

The words, the SKK candidate lists and the ranks are ja_romaji's, so a
key's indices are the same on both keyboards. Only the keystrokes
differ, and with them the unit lengths:

```
$ keypath type --layout ja_kana むずかしい日本語
(ja, ja_kana)
むずかしい \r[tde -
日本語 iZ-]yb[ 0/1
```

```
$ keypath type --layout ja_romaji むずかしい日本語
(ja, ja_romaji)
むずかしい muzukashii -
日本語 nipponngo 0/1
```

Kana is keyed only. Its digits are kana (`1` is ぬ, `3` is あ), so a
digit can never be a public selector: `--selector-mode inline` is an
error on `ja_kana`, and decode refuses a key that names it. A keyed unit
may still leave its index out and read as its kana, as on ja_romaji, so
its key chooses from the candidates and the kana:

```
$ keypath encode --source-lang ja --layout ja_kana --out draft-kana.json 紙
tn
leakage: 0.000
```

```
$ keypath analyze --key draft-kana.json tn
keypath 1.1 · source language: ja
segment 0: ja/ja_kana selector=keyed words=1 units=1 literal_chars=0 translated=0
  route: homophone:ja -> keystroke:ja_kana
  candidate set sizes: [15] (forced: 0, keyspace ~10^1.18)
total homophone keyspace ~10^1.18
leaked chars (tier 2/3): 0
leakage: 0.000 (0/1 chars)
```

**Shell characters.** Kana ciphertexts are full of characters a shell
reads for itself: `\` is む, `[` and `]` voice the kana before them,
and Shift gives `&` `*` `(` `)`. docs/10 §3.3 sends every character of
its shell set (`' " $ \ ; [ ] & ( ) * |` and the backtick) out of the
command line. A `decode`, `analyze` or `trace` ciphertext that holds
one goes through `--ciphertext-file`, from a file or from a quoted
heredoc (`<<'EOF'`, so the shell leaves the text alone). A `lookup`
chunk that holds one is single-quoted:

```
$ keypath lookup --layout ja_kana --top 3 '\r[tde' 's4g(4' '4['
\r[tde · (ja, ja_kana) · well-formed: yes
  reading: むずかしい
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:むずかしい

s4g(4 · (ja, ja_kana) · well-formed: yes
  reading: とうきょう
  candidates: 2
  0:東京 1:東教

4[ · (ja, ja_kana) · well-formed: no
  violated rule: key '[' (゛) at position 1 of unit '4[' voices no kana after '4' on layout ja_kana
```

Unquoted, the shell would drop the backslash of `\r[tde` and stop at
the `(` of `s4g(4`. `4[` would be ゔ, which neither Japanese keyboard
types: `[` voices only a kana that has a voiced row in
`tables/ja_kana.tsv`.

### Spanish accent digits

On `es_accent`, a digit right after a letter picks that letter's accented
variant: `u4` is ü and `o1` is ó. The layout is bijective. Its digits
collide with Dàqiān's: in 02, `u4` is ü, and twenty keys later `54` is
ㄓˋ.

### The Telex/English seam

Telex types Vietnamese with the letters `a`–`z` alone. A letter's
shape mark is a second key right after it (`aa` â, `aw` ă, `ee` ê, `oo`
ô, `ow` ơ, `uw` ư, `dd` đ), and a tone is one more letter after the
vowel and its mark (`s` sắc, `f` huyền, `r` hỏi, `x` ngã, `j` nặng). A
unit is one syllable of the grammar that `vi_syllables.tsv` pins
(docs/10 §6.2), and the keys record where the tone mark sits, so both
spellings of hòa and of thủy are typeable, and distinct:

```
$ keypath type --layout vi_telex "hòa hoà thủy thuỷ"
(vi, vi_telex)
hòa hofa -
hoà hoaf -
thủy thury -
thuỷ thuyr -
```

The layout is bijective, so the key carries no index, and Vietnamese is
native-only: no hop leaves or reaches it. The solver's work is
recognition and the cut, and a cut is well-formed only if its keys are
the canonical ones. Canonical Telex types the tone right after its
vowel, so việt is `vieejt`, never `vieetj` as many typists would press
it. Undo escapes (`xooong`), automatic mark re-placement and a lone `w`
for ư are not canonical either.

**English inside Vietnamese is not reliably tier-3.** Every `a`–`z`
word that spells a toneless syllable is a Telex unit: `the`, `to`, `a`,
`in`, `on`, `be`, `he`, `my`, `so`, `can`, `man`, `long`, `thing`,
`sing`. Only words outside the grammar ride as literals: English shapes
such as `is`, `of`, `with` and `you`, and checked syllables without
sắc or nặng such as `cat`, `it`, `top` and `not`. So an English line can
hide in a Vietnamese message at no leakage, or leak most of itself:

```
$ keypath encode --source-lang vi --out draft-vi.json "the man can sing"
themancansing
leakage: 0.000
```

```
$ keypath encode --source-lang vi --out draft-vi.json "the cat sat on the mat"
theonthe
leakage: 0.591
```

`cat`, `sat` and `mat` end in a stop consonant without sắc or nặng,
which no Vietnamese syllable does, so they and the spaces around them
ride in the key: 13 of the 22 characters. A setter who wants the seam
to be the puzzle picks English words that are syllables and keeps the
rest under the leakage bound.

**The oo rhymes.** The grammar has no `oo` nucleus. With one, xoong
would type `xoong`, the keys of xông, and canonical Telex could not tell
the two apart. So every syllable with the double-o rhyme `oong` or
`ooc`, loan or native (xoong, boong, moóc, voọc), is a tier-3 literal.
Conversely, a chunk can be a unit while the same letters as text are
not:

```
$ keypath lookup --layout vi_telex xoong is vieetj
xoong · (vi, vi_telex) · well-formed: yes
  reading: xông
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:xông

is · (vi, vi_telex) · well-formed: yes
  reading: í
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:í

vieetj · (vi, vi_telex) · well-formed: no
  violated rule: D(vieetj) = viêtj is not a syllable of G; canonical Telex types a vowel's tone key right after that vowel and its modifier key (e.g. việt = vieejt)
```

### VNI: the same syllables, marked by digits

VNI types the same grammar with its marks on digits. A modifier digit
follows the letter whose shape it changes (`a6` â, `a8` ă, `e6` ê, `o6`
ô, `o7` ơ, `u7` ư, `d9` đ), and a tone digit follows the vowel that
carries it (`1` sắc, `2` huyền, `3` hỏi, `4` ngã, `5` nặng). The
canonical keys and the reading are Telex's rules over the other table
(docs/10 §6.3–§6.4), so every syllable has one VNI spelling and both
placements of a tone stay distinct:

```
$ keypath type --layout vi_vni "hòa hoà thủy thuỷ"
(vi, vi_vni)
hòa ho2a -
hoà hoa2 -
thủy thu3y -
thuỷ thuy3 -
```

Telex stays vi's default layout. A segment names `vi_vni` to switch, so
one Vietnamese message can change keyboards between words; the switch
costs the space at the boundary (§5):

```
$ keypath encode --source-lang vi --out draft-vi.json --segments '[{"length":9,"route":"vi","layout":"vi_telex"},{"length":7,"route":"vi","layout":"vi_vni"}]' "hòa bình hoà hợp"
hofabifnhhoa2ho75p
leakage: 0.062
```

The digits are what give VNI away, and they also bound what a cut can
be. A digit that neither changes nor tones the letter right before it
leaves the chunk unreadable, and lookup names the key. A toneless
syllable in `a`–`z` types the same keys on both schemes, so the English
seam above is VNI's too:

```
$ keypath lookup --layout vi_vni cha2 vie55
cha2 · (vi, vi_vni) · well-formed: yes
  reading: chà
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:chà

vie55 · (vi, vi_vni) · well-formed: no
  violated rule: key '5' at position 4 cannot follow 'vie5' (VNI: a digit must follow the letter it marks)
```

### Keyboard twins and puns

Two keyboards are *twins* when they type the same readings with the
same candidate lists on different keys. Dàqiān and ETen (倚天, an older
Taiwanese PC layout) are twins: both type Bopomofo syllables, tone 1
types no key on either, and a key's ranks are the same on both
(docs/10 §4.3). Only the keystrokes change, and with them the unit
lengths:

```
$ keypath type --layout zh_daqian 檔案
(zh, zh_daqian)
檔 2;3 2/14
案 04 0/28
```

```
$ keypath type --layout zh_eten 檔案
(zh, zh_eten)
檔 d03 2/14
案 84 0/28
```

`keypath layouts` with two layout names puts the two keyboards side by
side, key by key, in keyboard order. `·` marks a key the layout lacks,
and `*` a key that means something else on the other:

```
$ keypath layouts zh_daqian zh_eten
1  ㄅ  ˙ *
2  ㄉ  ˊ *
3  ˇ   ˇ
4  ˋ   ˋ
5  ㄓ  · *
6  ˊ   · *
7  ˙   ㄑ *
8  ㄚ  ㄢ *
9  ㄞ  ㄣ *
0  ㄢ  ㄤ *
-  ㄦ  ㄥ *
=  ·   ㄦ *
q  ㄆ  ㄟ *
w  ㄊ  ㄝ *
e  ㄍ  ㄧ *
r  ㄐ  ㄜ *
t  ㄔ  ㄊ *
y  ㄗ  ㄡ *
u  ㄧ  ㄩ *
i  ㄛ  ㄞ *
o  ㄟ  ㄛ *
p  ㄣ  ㄆ *
a  ㄇ  ㄚ *
s  ㄋ  ㄙ *
d  ㄎ  ㄉ *
f  ㄑ  ㄈ *
g  ㄕ  ㄐ *
h  ㄘ  ㄏ *
j  ㄨ  ㄖ *
k  ㄜ  ㄎ *
l  ㄠ  ㄌ *
;  ㄤ  ㄗ *
'  ·   ㄘ *
z  ㄈ  ㄠ *
x  ㄌ  ㄨ *
c  ㄏ  ㄒ *
v  ㄒ  ㄍ *
b  ㄖ  ㄅ *
n  ㄙ  ㄋ *
m  ㄩ  ㄇ *
,  ㄝ  ㄓ *
.  ㄡ  ㄔ *
/  ㄥ  ㄕ *
41 of 43 keys differ
```

Only `3` and `4` agree: they are the tones ˇ and ˋ on both. A tone key
ends its unit on either keyboard, so a `3` or a `4` closes a unit at
the same place on both. The keys that tell the twins apart are the ones
one of them lacks: ETen never types `5` or `6`, and Dàqiān never types
`'` or `=`.

A *pun* is a stretch that is well-formed on two keyboards, so that the
solver who tries the wrong one still reads something. Before you ship
one, prove it with the tools:

1. **Well-formed on both named layouts.** Run `keypath lookup` on each
   layout with the same chunks. Every chunk must read on both.
2. **Coherent on the intended one.** The candidates there must make
   the word or sentence.
3. **Settled on the other.** Either the other reading makes no sense,
   or the rest of the message rules it out. Say which in the solve
   path.

ETen types 檔案 ("a file") as `d0384`. `3` and `4` end units on both
keyboards, so on both a unit boundary falls after each of them. That
leaves two cuts on each keyboard: `d03 84`, and `d 03 84`, whose `d`
types only a bare phonetic letter (ㄉ on ETen, ㄎ on Dàqiān). Take
`d03 84`: both chunks read on both:

```
$ keypath lookup --layout zh_eten --top 3 d03 84
d03 · (zh, zh_eten) · well-formed: yes
  reading: ㄉㄤˇ / dang3
  candidates: 14
  0:當 1:黨 2:檔  (+11 more)

84 · (zh, zh_eten) · well-formed: yes
  reading: ㄢˋ / an4
  candidates: 28
  0:案 1:按 2:岸  (+25 more)
```

```
$ keypath lookup --layout zh_daqian --top 3 d03 84
d03 · (zh, zh_daqian) · well-formed: yes
  reading: ㄎㄢˇ / kan3
  candidates: 22
  0:砍 1:嵌 2:坎  (+19 more)

84 · (zh, zh_daqian) · well-formed: yes
  reading: ㄚˋ / a4
  candidates: 2
  0:阿 1:錒
```

On ETen the two chunks give 檔 and 案. On Dàqiān they give ㄎㄢˇ and
ㄚˋ, and no word in `tables/zh_phrases.tsv` reads ㄎㄢˇ ㄚˋ, so a solver
who tries Dàqiān first meets characters that make no word. Record both
readings in the solve path.

Not every pun is one-sided. Some stretches are a word on both
keyboards. The same four keys are 貪慾 ("greed") on ETen and 差異
("difference") on Dàqiān, in CC-CEDICT's glosses:

```
$ keypath encode --source-lang zh --layout zh_eten --out draft.json 貪慾
t8u4
leakage: 0.000
```

```
$ keypath encode --source-lang zh --out draft.json 差異
t8u4
leakage: 0.000
```

Such a stretch fails check 3 on its own. The rest of the message, or
the hint, must pick the keyboard.

Puns do not need twins. Pinyin and Jyutping type the same Chinese
characters as two languages, Mandarin and Cantonese, and each ends
every unit in its tone digit. Their readings and candidate lists are
their own, but their keyboards are nearly the same:

```
$ keypath layouts zh_pinyin zh_jyutping
1  ˉ  1 *
2  ˊ  2 *
3  ˇ  3 *
4  ˋ  4 *
5  ˙  5 *
6  ·  6 *
q  q  q
w  w  w
e  e  e
r  r  r
t  t  t
y  y  y
u  u  u
i  i  i
o  o  o
p  p  p
a  a  a
s  s  s
d  d  d
f  f  f
g  g  g
h  h  h
j  j  j
k  k  k
l  l  l
z  z  z
x  x  x
c  c  c
v  v  v
b  b  b
n  n  n
m  m  m
6 of 32 keys differ
```

Only the digits differ: Pinyin marks its tones with them, Jyutping
types them as numbers, and only Jyutping has a `6`. So a run of letters
closed by a digit from `1` to `5` could be either. Jyutping types 你好
("hello") as `nei5hou2`:

```
$ keypath type --layout zh_jyutping 你好
(zh, zh_jyutping)
你 nei5 0/14
好 hou2 0/2
```

Run the three checks on its two chunks:

```
$ keypath lookup --layout zh_jyutping --top 3 nei5 hou2
nei5 · (zh, zh_jyutping) · well-formed: yes
  reading: nei5
  candidates: 14
  0:你 1:您 2:妳  (+11 more)

hou2 · (zh, zh_jyutping) · well-formed: yes
  reading: hou2
  candidates: 2
  0:好 1:恏
```

```
$ keypath lookup --layout zh_pinyin --top 3 nei5 hou2
nei5 · (zh, zh_pinyin) · well-formed: no
  violated rule: unit 'nei5' maps to 'ㄋㄟ˙', which is not a syllable in the reading table

hou2 · (zh, zh_pinyin) · well-formed: yes
  reading: ㄏㄡˊ / hou2
  candidates: 21
  0:侯 1:猴 2:喉  (+18 more)
```

`hou2` is the pun. It is well-formed on both keyboards, and index 0
reads 好 of 2 on Jyutping but 侯 of 21 on Pinyin. `nei5` settles it
(check 3): it is no Pinyin syllable, so a solver who tries Pinyin meets
a broken unit right before the pun. Without such a neighbour, the rest
of the message or the hint must pick the keyboard.

Not every chunk that reads on both keyboards is a pun. `si1` is 司 at
rank 0 on both. What it holds deeper differs: on Jyutping 詩 ("poem") is
`si1`, and on Pinyin it is `shi1`, rank 3 of 39:

```
$ keypath lookup --layout zh_jyutping --top 8 si1
si1 · (zh, zh_jyutping) · well-formed: yes
  reading: si1
  candidates: 68
  0:司 1:師 2:施 3:斯 4:思 5:私 6:絲 7:詩  (+60 more)
```

Romaji and kana are twins too (docs/10 §5): the same readings and SKK
candidate lists, so the same ranks, on other keys. Every lowercase
letter is a kana key, so any run of letters that reads on romaji also
reads on kana, as other kana. Kana types 力 ("strength") as `ato`:

```
$ keypath type --layout ja_kana 力
(ja, ja_kana)
力 ato 0/4
```

Run the checks on `ato`:

```
$ keypath lookup --layout ja_kana --top 3 ato
ato · (ja, ja_kana) · well-formed: yes
  reading: ちから
  candidates: 4
  0:力 1:税 2:主税  (+1 more)
```

```
$ keypath lookup --layout ja_romaji --top 3 ato
ato · (ja, ja_romaji) · well-formed: yes
  reading: あと
  candidates: 6
  0:後 1:跡 2:痕  (+3 more)
```

On romaji the same three keys read あと, whose rank 0 is 後 ("after").
Both readings are words, so, as with 貪慾 and 差異, the rest of the
message or the hint must pick the keyboard (check 3). The other way
round a pun is rare. Kana's digits, capitals and punctuation break
romaji, which types only letters, plus one selector digit at the end of
an inline unit:

```
$ keypath lookup --layout ja_romaji 's4g(4'
s4g(4 · (ja, ja_romaji) · well-formed: no
  violated rule: unit 's4g(4' contains '(', which is outside the ja_romaji alphabet
```

### Greek: the accent before the letter

`el_greek` types Greek on the Windows Greek keyboard, read at US key
positions (docs/10 §7.1). Each of the 25 unaccented letters has a key of
its own, final ς included: α is `a`, θ is `u`, ψ is `c` and ς is `w`.
An accented vowel takes two keys, a *dead key* first and then the vowel.
The tonos is `;` (ά is `;a`), the dialytika is `:`, Shift-`;` (ϊ is
`:i`), and both together are `W`, Shift-`w` (ΐ is `Wi`). `q` types the
Greek question mark, which is no letter, so it never occurs:

```
$ keypath layouts el_greek
el_greek: Greek, Windows layout (Windows Greek KLID 00000408 on US key positions)
  surfaces: (el, el_greek)
  alphabet: a-p r-z W : ;
  keyboard (el_greek.tsv), each key drawn as `key letter`:
        w ς  e ε  r ρ  t τ  y υ  u θ  i ι  o ο  p π
    a α  s σ  d δ  f φ  g γ  h η  j ξ  k κ  l λ  ; ΄
      z ζ  x χ  c ψ  v ω  b β  n ν  m μ
  shift layer (dead keys): W ΅ (Shift w) · : ¨ (Shift ;)
  dead keys, typed before the vowel they accent: ; ΄ + a ά e έ h ή i ί o ό y ύ v ώ · : ¨ + i ϊ y ϋ · W ΅ + i ΐ y ΰ
  q types the Greek question mark and no letter, so it never occurs in a unit
  unit: one word, typed letter by letter; the 36 letters have distinct keys and a dead key must be followed by a vowel it accents, so no homophone layer
  e.g. καλημέρα = kalhm;era · ευχαριστώ = eyxarist;v · θάλασσα = u;alassa · καΐκι = kaWiki · προϊόν = pro:i;on · οδος = odow
```

The layout is bijective, like ЙЦУКЕН: one unit per word, one candidate,
no index. Greek is lowercased before it is typed, as en, es, ru and vi
are, and lowercasing gives a word-final Σ the final form ς. A capital Ϊ
or Ϋ with a tonos has no precomposed form, so the encoder composes the
lowercase text once more: ΚΑΪ́ΚΙ becomes καΐκι, one word, and no stray
accent rides in the key.

```
$ keypath type --layout el_greek "Καλημέρα ΟΔΟΣ προϊόν ΚΑΪ́ΚΙ"
(el, el_greek)
καλημέρα kalhm;era -
οδος odow -
προϊόν pro:i;on -
καΐκι kaWiki -
```

The dead keys are the fingerprint. Each is followed by a vowel key it
accents, `;` by `a e h i o y v`, `:` and `W` by `i y`. A dead key
followed by anything else is no unit, and lookup names the key. A chunk
with a `;` is single-quoted, because the shell ends a command at `;`
(docs/10 §3.3):

```
$ keypath lookup --layout el_greek 'u;alassa' 'kal;b' lheu
u;alassa · (el, el_greek) · well-formed: yes
  reading: θάλασσα
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:θάλασσα

kal;b · (el, el_greek) · well-formed: no
  violated rule: dead key ';' (΄) at position 3 of unit 'kal;b' is followed by 'b'; on el_greek it must be followed by a vowel key it combines with (a e h i o y v)

lheu · (el, el_greek) · well-formed: yes
  reading: ληεθ
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:ληεθ
```

Every run of lowercase letters other than `q` reads on Greek, the way it
reads on en_identity, so a Greek reading proves little until it is a
word. 05's `lheu` is ληεθ here, which is no word (§1, the erratum).

Dàqiān, ЙЦУКЕН, ETen and kana type `;` too, as ㄤ, ж, ㄗ and れ. A
message that changes keyboards can put two meanings of the key side by
side. Here "light sun" types its first word on Dàqiān (光, which ends in
ㄤ) and its second in Greek (ήλιος, which starts with the tonos):

```
$ keypath encode --source-lang en --out draft-el.json --segments '[{"length":6,"route":"zh","layout":"zh_daqian"},{"length":3,"route":"el"}]' "light sun"
ej;;hliow
leakage: 0.111
```

The first `;` is ㄤ and the second is the tonos. A `decode`, `analyze`
or `trace` of such a ciphertext takes it through `--ciphertext-file`,
here from a quoted heredoc:

```
$ keypath decode --key draft-el.json --ciphertext-file - <<'EOF'
ej;;hliow
EOF
light sun
```

**The Greek hop's rank-0 quirks.** en↔el reads FreeDict ell-eng
(docs/10 §7.3). Its el→en lists are ordered by English word frequency,
as the es→en and ru→en lists are (§6), so `tables/el_en_freedict.tsv`
translates γάτα ("cat") as queen/cat: queen is the more frequent English
word. Probe the first hop with en_identity:

```
$ keypath encode --source-lang el --route en --out probe.json γάτα
queen
leakage: 0.000
```

From English, cat's Greek list is γάτα/γάτος/γατί, ordered by Greek
word frequency, and the encoder takes γάτα. The key records where cat
sits in γάτα's own list, the one the solver walks back: index 1 of 2.
`keypath trace` shows it:

```
$ keypath encode --source-lang en --route el --out draft-el.json cat
g;ata
leakage: 0.000
```

```
$ keypath trace --key draft-el.json --ciphertext-file - <<'EOF'
g;ata
EOF
(from the ciphertext and the tables: keys, readings, set sizes; from the key: unit lengths, #indices, hop records, literals)
segment 1 · (el, el_greek) · keyed · hops en>el
  word 1: cat
    en>el: γάτα → #1 of 2 → cat (1.00 bits)
    g;ata → γάτα → identity → γάτα (0.00 bits)
key bits 1.00 = index 1.00 + residual 0
```

A solver who reads γάτα and takes its rank 0 gets queen, and English
queen would not even come back here: its Greek list starts with
βασίλισσα. Plain nouns fare better. θάλασσα's only translation is sea,
and φίλος reads friend/mate/buddy, so both walk back at rank 0:

```
$ keypath encode --source-lang en --route el --out draft-el.json "sea friend"
u;alassaf;ilow
leakage: 0.000
```

Its key records sea at index 0 of 1 and friend at index 0 of 3. As in
§6, probe both directions, and prefer a word that is rank 0 both ways,
or one that a known text fixes. The public site ships the en→el lists
only, so a challenge that must be checkable there types Greek from
English alone: never from es, ru or zh through English, whose hops into
English the site does not ship, and never from Greek into another
language (docs/10 §10 M18).

## 4. Cluing recognition

Recognition is the real puzzle (docs/03 §1), and the tools leave it to
the human. `keypath lookup` requires `--layout` (`keypath lookup su3` is
a usage error), and it never reports which layouts accept a chunk.
`keypath type` requires `--layout` too. So the ciphertext and the public
page together must give a human enough to recognize each layout.

### Fingerprints in the alphabet

Every layout's alphabet holds `a`–`p` and `r`–`y`. All but Greek's hold
`q`, and all but Cangjie's and Quick's hold `z`, so a `q` rules Greek out
and a `z` rules those two out. Some layouts have a letter key that no
unit types, because no syllable or reading on them holds it: `ja_romaji`
never types `l` `q` `v` `x`, `vi_telex` never types `z`, `vi_vni` never
types `f` `j` `w` `z`, and `zh_jyutping` never types `q` `r` `v` `x`. Such a
letter inside a unit rules that layout out too, and a stream without it
rules nothing out. Every other character narrows the field:

| characters | typed on | what they type there |
|---|---|---|
| `E` `O` `P` `Q` `R` `T` | `ko_dubeolsik` | Shift: ㄸ ㅒ ㅖ ㅃ ㄲ ㅆ |
| `W` | `ko_dubeolsik`, `el_greek` | Shift: ㅉ on Dubeolsik; Shift: ΅ on Greek (a dead key) |
| `:` | `el_greek` | Shift: ¨ (a dead key) |
| `&` `(` `)` `*` `+` `V` `Z` `\` | `ja_kana` | Shift: ゃ ょ を ゅ ゑ ゐ っ; む |
| `[` `]` `` ` `` | `ru_jcuken`, `ja_kana` | х ъ ё on ЙЦУКЕН; ゛ ゜ ろ on kana |
| `'` | `ru_jcuken`, `zh_eten`, `ja_kana` | э on ЙЦУКЕН; ㄘ on ETen; け on kana |
| `=` | `zh_eten`, `ja_kana` | ㄦ on ETen; へ on kana |
| `-` `/` `0` | `zh_daqian`, `zh_eten`, `ja_kana` | ㄦ ㄥ ㄢ on Dàqiān; ㄥ ㄕ ㄤ on ETen; ほ め わ on kana |
| `,` `.` | `zh_daqian`, `ru_jcuken`, `zh_eten`, `ja_kana` | ㄝ ㄡ on Dàqiān; б ю on ЙЦУКЕН; ㄓ ㄔ on ETen; ね る on kana |
| `;` | `zh_daqian`, `ru_jcuken`, `zh_eten`, `ja_kana`, `el_greek` | ㄤ on Dàqiān; ж on ЙЦУКЕН; ㄗ on ETen; れ on kana; ΄ on Greek (a dead key) |
| `1` `2` `3` `4` | `zh_daqian`, `zh_pinyin`, `ja_romaji`, `es_accent`, `vi_vni`, `zh_eten`, `zh_jyutping`, `ja_kana` | tone or phonetic keys; tones; selectors; accents; tones sắc huyền hỏi ngã; tones ˙ ˊ ˇ ˋ; Cantonese tones 1–4; ぬ ふ あ う |
| `5` | `zh_daqian`, `zh_pinyin`, `ja_romaji`, `es_accent`, `vi_vni`, `zh_jyutping`, `ja_kana` | ㄓ; neutral tone; selector; accents; tone nặng; Cantonese tone 5; え |
| `6` | `zh_daqian`, `ja_romaji`, `es_accent`, `vi_vni`, `zh_jyutping`, `ja_kana` | tone 2; selector; accent (å); â ê ô; Cantonese tone 6; お |
| `7` `8` `9` | `zh_daqian`, `ja_romaji`, `vi_vni`, `zh_eten`, `ja_kana` | neutral tone, ㄚ, ㄞ; selectors; ơ ư, ă, đ; ㄑ, ㄢ, ㄣ; や, ゆ, よ |

- A capital letter means Dubeolsik, kana or Greek. Dubeolsik's are
  `E O P Q R T W`, kana's only `V` and `Z`, Greek's only `W`, so 03's
  `E`, `R`, `Q` and `T` give Dubeolsik away.
- `:` means Greek. Greek's `;`, `:` and `W` are dead keys: each is
  always followed by a vowel key it accents (`;` by `a e h i o y v`, `:`
  and `W` by `i y`), where the `;` of Dàqiān, ЙЦУКЕН, ETen and kana is a
  phonetic key, a letter or a kana wherever it stands.
- `\` and `&` `(` `)` `*` `+` mean kana. `[`, `]` and the backtick mean
  ЙЦУКЕН or kana, and `=` means ETen or kana. On kana, `[` and `]` only
  ever follow a kana they voice (が is `t[`, ぱ is `f]`), where on
  ЙЦУКЕН they are the letters х and ъ anywhere in a word. `'` is one of
  the three. ЙЦУКЕН's `,` `.` `;` are letters too, but both Bopomofo
  keyboards and kana also have those three keys, and Greek has `;`. 04's
  one comma is б.
- A digit alone is weak evidence, because eight layouts type `1`–`4`
  (seven type `5`, and six type `6`). Where it sits says more:
  - Pinyin puts a digit at the end of every unit.
  - Jyutping does too, but its tones run from `1` to `6`, and Pinyin has
    no `6`. Their spellings differ as well: `nei5` is a Jyutping unit
    and no Pinyin one (§3, "Keyboard twins and puns").
  - es_accent puts one right after the letter it accents.
  - VNI puts one right after the letter it marks: `6`–`9` after the
    letter whose shape it changes, `1`–`5` after the vowel that carries
    the tone, at most one tone per unit.
  - ja_romaji puts one at the end of a word, in inline mode only.
  - Dàqiān puts them anywhere: `1 2 5 8 9 0` are phonetic keys and
    `3 4 6 7` are tones.
  - ETen puts them anywhere too, on other keys: `7 8 9 0` are phonetic
    keys and `1 2 3 4` are tones, `1` the neutral one. It never types
    `5` or `6`, and Dàqiān never types `'` or `=` (§3, "Keyboard twins
    and puns").
  - Kana puts them anywhere as well: every digit is a kana (`1` ぬ,
    `3` あ, `0` わ), and none is a selector or a tone (§3, "JIS kana:
    Japanese on the kana keys").

The shape of the stream is a fingerprint too:

- A Dubeolsik stream alternates between consonant keys on the left
  half of the keyboard and vowel keys on the right.
- Readers recognize the famous wrong-layout strings on sight:
  `dkssudgktpdy` (안녕하세요) and `ghbdtn` (привет). 03 and 04 open with
  them.

### The PC-layout rule

ЙЦУКЕН has two common variants: Windows Russian, the PC layout that
`ru_jcuken` pins, and Apple's default Russian, which puts some letters
on other keys. A hint that points at Russian must therefore say PC
(docs/07 §7). 04's hint says "typed on a PC", and the READMEs of 03–06
all carry this line:

> All keyboards in this pack are PC layouts; `keypath layouts` prints every one.

```
$ keypath layouts ru_jcuken
ru_jcuken: Russian ЙЦУКЕН, PC layout (Windows Russian on US key positions)
  surfaces: (ru, ru_jcuken)
  alphabet: a-z ' , . ; [ ] `
  keyboard (ru_jcuken.tsv), each key drawn as `key letter`:
    ` ё
            q й  w ц  e у  r к  t е  y н  u г  i ш  o щ  p з  [ х  ] ъ
             a ф  s ы  d в  f а  g п  h р  j о  k л  l д  ; ж  ' э
               z я  x ч  c с  v м  b и  n т  m ь  , б  . ю
  PC layout; Apple's default Russian differs (this is Windows Russian, KLID 00000419 = macOS "Russian – PC")
  unit: one word, typed letter by letter; the 33 letters а-я and ё are pairwise-distinct keys, so no homophone layer
  e.g. привет = ghbdtn · хорошо = [jhjij · ёжик = `;br · тебе = nt,t · съел = c]tk · эхо = '[j
```

### Make the wrong layout fail visibly

A good multi-layout puzzle lets the solver notice that they are on the
wrong keyboard. In 02, `54` cannot be Spanish, because an accent digit
must follow the letter it accents:

```
$ keypath lookup --layout es_accent 54
54 · (es, es_accent) · well-formed: no
  violated rule: digit '5' has no base letter in unit '54'
```

In 04, the final `2` cannot be ЙЦУКЕН:

```
$ keypath lookup --layout ru_jcuken cha2
cha2 · (ru, ru_jcuken) · well-formed: no
  violated rule: unit 'cha2' contains '2', which is outside the ru_jcuken alphabet
```

The solver then has to find where the other keyboard starts. In 04 the
Pinyin could start at `a2`, `ha2` or `cha2`, and only `cha2` leaves the
Russian in whole words. Check each fork of your own with `keypath
lookup` on every possible cut, and write the reasoning into the solve
path.

### Hints nudge

The pack's hints show the range:

- **A theme.** "Type it like a local." with a Taiwan and keyboard motif
  (01); "dos teclados, un mensaje" (02).
- **A riddle about a key.** "Nobody pressed the key to the right of the
  space bar." (03) That key is the Korean 한/영 key.
- **A place, and the PC rule.** "Открытка из Москвы, typed on a PC. …"
  (04)
- **The text's own words.** "The Master said it. Seoul recites it." (05)
  and Tolstoy's "…несчастлива по-своему." (06). A solver can search for
  either.

Put the hint on the public page and in the key: `keypath encode --hint`,
or `"hint"` in a `--segments` entry. `keypath analyze` prints it.

From 07 on, each challenge also ships `hints.json`: three more hints,
which the public site reveals one per click. Each goes further than the
one before, and none names an answer: `scripts/check_spoilers.py hints`
checks them (§10).

## 5. Segment boundaries and leakage

Leakage is the share of the plaintext stored verbatim in the key: tier-2
and tier-3 characters over plaintext characters (docs/06 §6). A shipped
challenge must stay under 0.05. The usual cost is a segment boundary.

A message whose source language (en, es, ko, ru, vi or el) writes spaces
between words pays for its boundaries. Inside a segment the encoder
drops the spaces, and decode puts one back between consecutive words
(docs/07 §3). A space between two segments belongs to neither, so the
key stores it as a one-character literal. Here is the same Russian
sentence, first on one keyboard, then with its tea typed in Pinyin:

```
$ keypath encode --source-lang ru --out draft.json "я пью чай утром"
zgm.xfqenhjv
leakage: 0.000
```

```
$ keypath encode --source-lang ru --out draft.json --segments '[{"length":6,"route":"ru","layout":"ru_jcuken"},{"length":3,"route":"zh","layout":"zh_pinyin"},{"length":6,"route":"ru","layout":"ru_jcuken"}]' "я пью чай утром"
zgm.cha2enhjv
leakage: 0.133
```

Two boundaries cost two spaces: 2/15. Since leakage is spaces over
characters, each boundary space needs more than 20 characters of
message to stay under 0.05. 02 and 04 put their second keyboard last,
so each has one boundary, in a sentence of 42 and 56 characters:

```
$ keypath analyze --key puzzles/challenge-02/key.json --ciphertext-file puzzles/challenge-02/ciphertext.txt
keypath 1.0 · source language: es
segment 0: es/es_accent selector=keyed words=6 units=5 literal_chars=1 translated=0
  hint: dos teclados, un mensaje
  route: keystroke:es_accent
  candidate set sizes: [1, 1, 1, 1, 1] (forced: 5, keyspace ~10^0.0)
segment 1: zh/zh_daqian selector=keyed words=3 units=3 literal_chars=0 translated=3
  route: translate:es>en -> translate:en>zh -> homophone:zh -> keystroke:zh_daqian
  candidate set sizes: [134, 4, 30] (forced: 0, keyspace ~10^4.21)
total homophone keyspace ~10^4.21
leaked chars (tier 2/3): 1
leakage: 0.024 (1/42 chars)
```

The Spanish segment's `literal_chars=1` is the space before *para*.

A Chinese message has no spaces, so its boundaries cost nothing, however
many there are:

```
$ keypath encode --source-lang zh --out draft.json --segments '[{"length":2,"route":"zh","layout":"zh_pinyin"},{"length":1,"route":"ru","layout":"ru_jcuken"}]' 我喝茶
wo3he1xfq
leakage: 0.000
```

That is how 05 and 06 afford five segments each with leakage 0/21. The
spacing follows the message's source language, not the segment's: in
05 the Russian word is a segment of a Chinese message, so no space
surrounds it.

The rest of the boundary information is the key's unit lengths (`len`)
and their grouping into words, which is where decode puts the spaces
back. Both are free: they never count as leakage. The lengths settle
every cut the ciphertext leaves open:

- 03's `dyzz`, which is 요ㅋㅋ and not the IME's 욬ㅋ;
- Dàqiān's tone-1 runs;
- the keystroke where one layout stops and the next starts.

The solver does not have the lengths, so coherence must settle every
fork they settle. The solve path should say how.

The solver does not have the grouping either, so they cannot know
where the author put the spaces. Do not make them guess. The READMEs
of 03–06 say how an answer is checked, which also settles the language
of a translated word:

> Checking an answer: the message is written in one language, with no
> punctuation or capital letters, and spaces are ignored, since the
> ciphertext carries none.

In 03's playtest, the solver read every syllable right and still put
one space somewhere other than the author did.

## 6. Translation routes through English

A segment can be typed in a different language from the message. Its
words are translated one by one through the public dictionaries, and
every route pivots through English. es→zh is `es>en` then `en>zh`, and
zh→ru is `zh>en` then `en>ru`. The registered hops are es↔en, zh↔en,
ja↔en, ko↔en, ru↔en and el↔en. `keypath analyze` prints each segment's
route.

### How the encoder picks

For each hop, the encoder walks the source word's translations in
dictionary order. It takes the first one that meets two conditions:

- **The exact-gloss rule.** Its reverse list must contain the source
  word exactly.
- The rest of the route can type it.

Per hop, the key records the source word's rank in that reverse list. A
word with no such path becomes a tier-3 literal. The solver walks the
same lists backward: the typed word's glosses, then the candidates for
the chosen gloss. These are the pack's translated words, six in 02–06
and fourteen in 11:

| # | word | route | typed | walking back (rank of list size) |
|---|---|---|---|---|
| 02 | para | es>en>zh onto `zh_daqian` | `54` = 至 | 至 → 'to' (2 of 4) → para (1 of 2) |
| 02 | mi | es>en>zh onto `zh_daqian` | `ji3` = 我 | 我 → 'my' (2 of 3) → mi (0 of 1) |
| 02 | amigo | es>en>zh onto `zh_daqian` | `u.3` = 友 | 友 → 'friend' (0 of 1) → amigo (0 of 2) |
| 04 | чай | ru>en>zh onto `zh_pinyin` | `cha2` = 茶 | 茶 → 'tea' (0 of 2) → чай (0 of 3) |
| 05 | 朋 | zh>en>ru onto `ru_jcuken` | `lheu` = друг | друг → 'friend' (0 of 2) → 朋 (4 of 94) |
| 06 | 家庭 | zh>en>ru onto `ru_jcuken` | `ctvmz` = семья | семья → 'family' (0 of 1) → 家庭 (1 of 480) |
| 11 | long | en>el onto `el_greek` | `makr;yw` = μακρύς | μακρύς → 'long' (0 of 1) |
| 11 | time | en>el onto `el_greek` | `for;a` = φορά | φορά → 'time' (0 of 1) |
| 11 | no | en>el onto `el_greek` | `;oxi` = όχι | όχι → 'no' (0 of 1) |
| 11 | see | en>el onto `el_greek` | `bl;epv` = βλέπω | βλέπω → 'see' (0 of 2) |
| 11 | come | en>el onto `el_greek` | `;erxomai` = έρχομαι | έρχομαι → 'come' (0 of 2) |
| 11 | and | en>el onto `el_greek` | `kai` = και | και → 'and' (0 of 2) |
| 11 | drink | en>el onto `el_greek` | `pot;o` = ποτό | ποτό → 'drink' (0 of 2) |
| 11 | tea | en>el onto `el_greek` | `ts;ai` = τσάι | τσάι → 'tea' (0 of 1) |
| 11 | with | en>el onto `el_greek` | `me` = με | με → 'with' (0 of 1) |
| 11 | me | en>el onto `el_greek` | `moy` = μου | μου → 'me' (1 of 3) |
| 11 | at | en>el onto `el_greek` | `se` = σε | σε → 'at' (4 of 6) |
| 11 | five | en>zh onto `zh_jyutping` | `ng5` = 五 | 五 → 'five' (0 of 2) |
| 11 | tomorrow | en>ja onto `ja_kana` | `3dq` = 明日 | 明日 → 'tomorrow' (0 of 2) |
| 11 | evening | en>zh onto `zh_eten` | `x83/04` = 晚上 | 晚上 → 'evening' (0 of 3) |

In 04–06 every step is at rank 0 except the last step of 05 and 06, into
the Chinese list for 'friend' and 'family'. There the known text fixes
the word: 有朋自遠方來 and 幸福的家庭. Two of 02's chains start at a
third gloss ('to' for 至, 'my' for 我), and 02's Spanish sentence tells
the solver which gloss fits. In 11 every word takes one step from
English, and every step is at rank 0 except 'me' (1 of μου's 3) and
'at' (4 of σε's 6); the English sentence fixes both.

### The dictionaries' quirks

**1. Rank 0 is not always the main sense.** The es→en, ru→en and el→en
lists are ordered by English word frequency (docs/06 §5.4, docs/07 §7,
docs/10 §7.3), so a frequent English word can outrank the obvious
translation. `tables/es_en_freedict.tsv` translates gato as jack/cat,
`tables/ru_en_freedict.tsv` translates собака as at/dog/commercial
at/at symbol/hound/watchdog timer (at is the @ sign), and Greek γάτα
reads queen/cat (§3, "Greek: the accent before the letter"). To probe the
first hop, route the word to English. `en_identity` types any word, so
the ciphertext is the English word the route passes through:

```
$ keypath encode --source-lang es --route en --out probe.json gato
jack
leakage: 0.000
```

```
$ keypath encode --source-lang ru --route en --out probe.json собака
at
leakage: 0.000
```

Going back is no better: собака is rank 7 of the 9 Russian words for
'at'. Probe the full route as well, because if the rest of the route
cannot take the first English word, the encoder moves on to the next
one. On a Chinese target, check the result with `keypath lookup
--gloss`:

```
$ keypath encode --source-lang es --route zh --out probe.json gato
t8dj/3
leakage: 0.000
```

```
$ keypath lookup --layout zh_daqian --gloss --top 2 t8 dj/3
t8 · (zh, zh_daqian) · well-formed: yes
  reading: ㄔㄚ / cha1
  candidates: 22
  0:差  difference; discrepancy; (math.) difference (amount remaining after a subtraction) (+16 more)
  1:插  to insert; stick in; pierce (+3 more)
  (+20 more)

dj/3 · (zh, zh_daqian) · well-formed: yes
  reading: ㄎㄨㄥˇ / kong3
  candidates: 5
  0:恐  afraid; frightened; to fear
  1:孔  surname kong; hole; classifier for cave dwellings
  (+3 more)
```

The key picks rank 1 of each: 插孔, which CC-CEDICT glosses jack/socket.
Every translation index in that key is 0, yet a solver who reaches a
socket would never walk back to a cat. The indices measure position in
a list, not sense. Read the chain.

The other direction has the same trap. en→ru ranks by Russian word
frequency, and вода's translations (drink/waters/spa/ade/dihydrogen
monoxide) lack "water":

```
$ keypath encode --source-lang en --route ru --out probe.json water
djlysq
leakage: 0.000
```

```
$ keypath lookup --layout ru_jcuken djlysq
djlysq · (ru, ru_jcuken) · well-formed: yes
  reading: водный
  candidates: 1 (identity: the unit is its reading; a key carries no homophone_index)
  0:водный
```

What came out is водный, the adjective ("water-, aqueous"), not the
noun вода.

**2. Exact glosses only, and verbs are glossed "to X".** CC-CEDICT
glosses 去 as "to go", kengdic glosses 가다 as "to go", and no CC-CEDICT
entry has the gloss go. So English `go` has no Chinese translation, and
it is stored as a literal:

```
$ keypath encode --source-lang en --route zh --out probe.json "go home"
ru8
leakage: 0.429
```

Only home was typed (家). "go " is 3 of the 7 characters, all leakage.
Route nouns, and keep verbs and adjectives in untranslated segments.

**3. Dictionary forms only.** The dictionaries list headwords, so an
inflected form usually has no entry:

```
$ keypath encode --source-lang ru --route en --out probe.json "везу книгу и чай"
andtea
leakage: 0.688
```

Only и (and) and чай (tea) translate. везу is an inflected verb and
книгу an accusative noun, so both are stored as literals. 04 keeps them
in Russian and routes only чай.

**4. Check both directions.** The safest translated word is rank 0
both ways, as the pack's three Russian words are: чай → tea and tea →
чай, друг → friend and friend → друг, семья → family and family →
семья. Probe the way back too:

```
$ keypath encode --source-lang en --route ru --out probe.json tea
xfq
leakage: 0.000
```

`xfq` is чай. If the way back is deep, the solve path needs a reason the
solver will still find the word. 05's 朋 is rank 4 of the 94 Chinese
words for 'friend', and the known text supplies it. The M10 review
measured how often these lists pick noise.

**5. The other lists have noise at rank 0 too** (found by a
2026-10-01 review). The en→zh,
en→ja and en→ko lists rank by an exact-gloss rule and then by frequency
or a common flag, and some rows are artifacts of the source data. Some
examples, for a setter's probe:

- en→zh: `fish` gives 鱻 (a rare literary form) before 魚, because 魚's
  gloss carries a classifier note; `love` gives 春.
- en→ja: `i` and `me` list 下等 ("inferior") third, after おい and わ,
  because jmdict-simplified's common flag is merged across
  homographs. `dog` gives a derogatory word at rank 0, which can't be
  typed on romaji, so the word falls to a literal.
- en→ko: kengdic's inverted articles ("White House, the") leave rows
  whose gloss is just "the", so `the` gives 백악관. Acronyms are case-folded
  into common words, so `it` gives 기술정보 ("IT").
- ru: there is no е/ё folding. Most ё headwords have no е spelling, so
  `черный` leaks where `чёрный` translates. Type ё.

None of this changes a shipped key: a hop's index records a position
in a list, and the list is frozen with its edition. Probe every routed
word both ways, and reject a rank 0 you would not put in front of a
solver.

A translated word, then, should be:

- a noun in dictionary form;
- probed to the English you expect;
- glossed on the target side with that English, plainly;
- at rank 0 both ways, or at a rank a known text fixes.

## 7. Candidate depth

A pick's rank is how far down its list the solver has to look. Here is
every homophone pick in the pack:

| # | picks | at rank 0 | deepest (rank/size) | how the solver gets them |
|---|---|---|---|---|
| 01 | 2 | 2 | 你 0/32, 好 0/4 | searched: the top of each list |
| 02 | 3 | 1 | 至 1/134, 友 1/30 | searched, then filtered by what translates back into the Spanish |
| 03 | 0 | 0 | — | nothing to pick: the surface is bijective |
| 04 | 1 | 0 | 茶 2/23 | searched: "tea" shows in the first three with `--gloss` |
| 05 | 20 | 12 | 亦 12/215, 遠 2/139 | confirmed against the Analects |
| 06 | 19 | 4 | 似 19/299, 是 9/146 | confirmed against the known sentence |
| 07 | 7 | 7 | 從 0/1, 零 0/1 | nothing to choose: every Cangjie code here has one candidate |
| 08 | 0 | 0 | — | nothing to pick: the surface is bijective |
| 09 | 11 | 3 | 懶 3/25, 份 1/31 | confirmed: the town on the card fixes 份, and the doubled word fixes 懶 |
| 10 | 16 | 14 | 臭 7/69, 言 4/91 | confirmed: the known couplet fixes both Quick picks, inside the workbench's default ten |
| 11 | 4 | 4 | 五 0/11, 明日 0/3 | the top of each list; the choice rides on the hops, where the sentence fixes 'me' and 'at' |
| 12 | 5 | 1 | 遇 9/73, 知 5/74 | given: the numbers of #7 to #11 are the ranks, all inside the workbench's default ten, and a famous line confirms them |

Two rules follow from the pack.

**A searched pick must be shallow.** When the solver has to find the
character by trying candidates, it should sit well within what
`keypath lookup` shows by default (10). The pack's searched picks stay
at rank 2 or better, like 04's 茶.

**A confirmed pick can be deep.** When a known text fixes the
character, the solver checks the list instead of searching it. 06's 似
is rank 19 of 299, and its solve path passes `--top 20` so that it
shows:

```
$ keypath lookup --layout ko_dubeolsik --language zh --top 20 tk
tk · (zh, ko_dubeolsik) · well-formed: yes
  reading: 사
  candidates: 299
  0:四 1:事 2:食 3:士 4:死 5:思 6:使 7:史 8:私 9:寺 10:師 11:仕 12:絲 13:舍 14:謝 15:巳 16:射 17:司 18:辭 19:似  (+279 more)
```

**The reading is the encoder's, not yours.** Chinese words are typed in
the phrase table's most frequent reading. So 說 in 不亦說乎 is typed
`shuo1`, not yue4, and 不 before a fourth tone is `bu2`. Hanja are
typed in hanja.txt's reading of the word if it has one, and otherwise
in each character's primary reading: 來 is 래, not 내. Then, for a word
of two or more characters, the South-Korean initial-sound law applies
(docs/07 §6), so 歷史 is 역사. A one-character word keeps its primary
reading: 歷 alone is 력, and 來 alone is 래. Always run `keypath
lookup` on the ciphertext's own units, cut where the key's `len` cuts
them, not on the reading you expect.

**The order ignores which reading it is.** A zh candidate list is
ordered by the character's overall frequency (docs/06 §5.1), not by how
often the character is read that way. So a frequent character with a
rare reading can outrank the usual one: ㄊㄞˋ (`w94`) lists 大 before
太, and ㄑㄧ (`fu`) lists 期 before 七. The same holds on Pinyin, ETen
and Jyutping, which share these lists. A searched pick on such a
syllable sits one rank lower than a typist expects. Check it with
`keypath lookup`.

**Japanese words take their first SKK reading.** The encoder types a
word in the first reading of its SKK entry, in the dictionary's order,
which is not always the everyday one: 日本 is typed `jipponn`, and 私
`atai`. Run `keypath type --layout ja_romaji` on the text and read the
romaji it prints before setting a Japanese segment.

**Jyutping is Cantonese readings of the Chinese character set.** The
characters come from libchewing (Traditional Mandarin usage). So
written-Cantonese characters such as 哋, 喺 and 咗 are not typable and
fall to literals, and the candidate order is Mandarin frequency. Set
standard written Chinese on `zh_jyutping`, not colloquial Cantonese.

To change a pick's depth, change what is typed: the character, the word
or the layout (§3). The order within each list is fixed by the tables
(docs/06 §5). A future edition could fix the orders above, with new
tables and old keys unchanged.

## 8. Measuring a draft with analyze and lookup

A draft goes through four checks:

1. Encode it, and note the ciphertext and the leakage.
2. Run `keypath analyze --key draft.json` with the ciphertext. Per
   segment you get the route, each unit's candidate-set size, the
   forced units and the keyspace, and at the end the leakage.
3. Run `keypath lookup` on every unit your solve path mentions, on the
   layout the solver would try. Add `--gloss`, and a `--top` deep
   enough to show the pick.
4. Look up the decoys too: the cuts and layouts a solver would try
   first. Each should fail, or mislead only briefly.

Before step 1, `keypath type --layout L` shows what a message would type
on a layout: each unit's keys, and the rank and set size a key would
record (§3). It writes no key.

Here is the hanja draft from §3:

```
$ keypath analyze --key draft-hanja.json ehtltkdtkwjr
keypath 1.1 · source language: zh
segment 0: zh/ko_dubeolsik selector=keyed words=3 units=5 literal_chars=0 translated=0
  route: homophone:ko_hanja -> keystroke:ko_dubeolsik
  candidate set sizes: [202, 146, 134, 299, 116] (forced: 0, keyspace ~10^11.14)
total homophone keyspace ~10^11.14
leaked chars (tier 2/3): 0
leakage: 0.000 (0/5 chars)
```

How to read the output:

- **`candidate set sizes`**: the public candidates of each unit. A 1 is
  forced: a bijective surface, an inline digit, or a reading with a
  single candidate.
- **`keyspace`**: a brute-force bound, not the difficulty. 05 and 06
  are near 10^31, yet coherence and a known text collapse them. The
  difficulty lies in recognition, and in how many picks must be searched
  rather than confirmed.
- **`literal_chars` and `leakage`**: what the key gives away (§5).

Some `lookup` options:

- `--language` narrows Dubeolsik to one surface: `--language zh` for
  hanja.
- `--gloss` adds glosses: CC-CEDICT for zh, JMdict for ja, hanja.txt for
  hanja.
- The es, en, ko and ru surfaces have no gloss dictionary. They are
  bijective, and you probe their dictionaries through a route (§6).

`analyze` and `lookup` parse units with the same function, so they
always agree. Each challenge's tests assert this for every unit.

### Walk the key back with trace

`keypath trace --key draft.json CIPHERTEXT` walks a key back exactly as
`decode` does and prints every step. It fails wherever `decode` fails.
The legend line says where each value comes from. The keys, readings
and set sizes come from the ciphertext and the tables. The unit
lengths, the `#` indices, the hop records and the literals come from the
key. Each keyed choice shows its bits. The last line adds them up, plus
8 bits per byte of literal and tier-2 patch text. That total is the key
size docs/09 measures. Here is the hanja draft again:

```
$ keypath trace --key draft-hanja.json ehtltkdtkwjr
(from the ciphertext and the tables: keys, readings, set sizes; from the key: unit lengths, #indices, hop records, literals)
segment 1 · (zh, ko_dubeolsik) · keyed
  word 1: 都是
    eh → 도 → #5 of 202 → 都 (7.66 bits)
    tl → 시 → #9 of 146 → 是 (7.19 bits)
  word 2: 相似
    tkd → 상 → #1 of 134 → 相 (7.07 bits)
    tk → 사 → #19 of 299 → 似 (8.22 bits)
  word 3: 的
    wjr → 적 → #1 of 116 → 的 (6.86 bits)
key bits 37.00 = index 37.00 + residual 0
```

How to read a trace:

- **Words** are numbered by their place in the segment's `words`, so a
  literal takes a number but prints as `literal:`.
- **Hop lines** come before a word's units, in decode order. Each shows
  the word after the hop, the record's index into that word's list of
  translations back, the list's size, and the word it gives back.
- **Keyed Japanese:** a unit may also stay kana, so the key picks from
  the candidates plus the kana. `#0 of 2` costs log₂ 3 bits, and a unit
  left at its kana reads `kana of N`. An inline selector is public and
  costs nothing.

`--json` prints the same walk as a trace/1 object (docs/10 §8.6). A
ciphertext with shell metacharacters goes through `--ciphertext-file`,
as for `decode`.

## 9. The fairness checklist (docs/03 §5)

Every solve path in the pack ends by answering docs/03 §5's four
questions:

1. Is the keystroke layer recognizable: valid IME sequences, not
   arbitrary?
2. Does at least one coherent decoding exist, and does it stand out
   enough to confirm a solve?
3. Are the tables public or derivable, so a solver can reproduce them?
4. Is the difficulty tuned (hints, length, single or mixed layout) to
   the intended audience?

### Questions 1, 2 and 4 in the pack

| # | 1. recognizable | 2. stands out | 4. tuned |
|---|---|---|---|
| 01 | A keyboard-motif hint; the tone key `3` recurs | 你好, rank 0 twice, is the only common phrase among 32 × 4 combinations | entry: one layout, two self-cutting syllables |
| 02 | The Spanish half reads almost as Spanish; `54` fails it visibly | The Spanish sentence completes itself; 至 我 友 are at ranks 1, 0 and 1 | a step up: a text-only hint, two layouts sharing digits, one translation |
| 03 | Capitals only Dubeolsik types; a famous opener; the hint names the 한/영 key | No candidates at all; the one fork, `dyzz`, closes on 요ㅋㅋ | easy: one keyboard, no homophones, one trap |
| 04 | The famous opener `ghbdtn`; the hint names Moscow and PC; the final digit breaks the Russian | Only `cha2` leaves whole Russian words; only 茶 is something you bring; both hops at rank 0 | medium: two keyboards, one choice, one translation back into the source |
| 05 | Pinyin cuts itself; on 2-set the digitless run is the recitation with a hole; `lheu` is a word only on ЙЦУКЕН | The Analects' first line; the deep 亦 is confirmed, not searched | hard: three keyboards, one word translated twice; a strong crib and #4's `lheu` balance it |
| 06 | Digits mark the two Chinese keyboards; `ctvmz` is семья on #4's keyboard; the rest assembles on 2-set | One of the most quoted first lines; two footholds and a searchable hint; the fork closes on семья | expert: five segments on four layouts, placed last in pack I, after the challenges that teach each keyboard |
| 07 | No `z`, which fits a shape keyboard; the hint quotes Cangjie's key legends | Exactly one cut has the seven units the card gives; every code has one candidate | easy: one keyboard, no homophones, a unit count on the card |
| 08 | The card names Telex; doubled vowels, `uw`, `ow` and tone letters after vowels | Of the nine shortest cuts one reads as Vietnamese; the toneless run makes sense only as English | medium: one keyboard, two forks where the longest piece misleads, a seam between two languages |
| 09 | Tone keys and `;`; the card names #1's keyboard and its twin; each twin fails visibly on the other's half | The town on the card; of the nine places one handover can fall, one reads as words | medium: #1's keyboard and its twin, drawn side by side; the deep picks are confirmed |
| 10 | No `z`, which fits a shape keyboard; 36 keys for sixteen characters rule out Quick alone; the card says the second line was typed in a hurry | One eight-unit cut of line one starts with the 易經 crib; the known second half confirms Quick's two deep picks | hard: #7's keyboard and its shorthand; longest-first misleads, and the crib and the unit count balance it |
| 11 | The card says Greek first; `;` before vowels and one final `w`; the Jyutping and Bopomofo keyboards fail visibly on each other's units, and kana, which reads almost anything, is settled by its word | One gloss per Greek word gives a well-known greeting; the three last words are common and at rank 0 | expert: four keyboards and three meanings of a digit, after the challenges that teach them |
| 12 | No `z`, which fits a shape keyboard; the card gives five characters of two keys each on a keyboard of #10, and Cangjie fails at `or` | The numbers of #7 to #11, read as ranks from zero, pick a famous line; any four of them fix the fifth (`tests/test_meta.py`) | meta: every earlier answer of the pack and #10's keyboard; the hints name the number words, the zero-based count and the keyboard |

### Question 3: the tables each key reads

Every table is committed in `tables/` and pinned in `tables/VERSIONS.md`,
with its source and license. Each solve path's answer cites exactly the
tables its key reads, as the surfaces and hops declare them (docs/07
§1.5(b)):

| # | tables the key reads |
|---|---|
| 01 | `zh_chars.tsv`, `zh_daqian.tsv`, `zh_phrases.tsv` |
| 02 | `es_accent.tsv`, `es_en_freedict.tsv`, `zh_chars.tsv`, `zh_daqian.tsv`, `zh_en_cedict.tsv`, `zh_phrases.tsv` |
| 03 | `ko_dubeolsik.tsv` |
| 04 | `ru_en_freedict.tsv`, `ru_jcuken.tsv`, `zh_chars.tsv`, `zh_en_cedict.tsv`, `zh_phrases.tsv`, `zh_pinyin.tsv` |
| 05 | `ko_dubeolsik.tsv`, `ko_hanja.tsv`, `ko_hanja_readings.tsv`, `ru_en_freedict.tsv`, `ru_jcuken.tsv`, `zh_chars.tsv`, `zh_en_cedict.tsv`, `zh_phrases.tsv`, `zh_pinyin.tsv` |
| 06 | `ko_dubeolsik.tsv`, `ko_hanja.tsv`, `ko_hanja_readings.tsv`, `ru_en_freedict.tsv`, `ru_jcuken.tsv`, `zh_chars.tsv`, `zh_daqian.tsv`, `zh_en_cedict.tsv`, `zh_phrases.tsv`, `zh_pinyin.tsv` |
| 07 | `zh_cangjie.tsv`, `zh_chars.tsv`, `zh_phrases.tsv` |
| 08 | `vi_syllables.tsv`, `vi_telex.tsv` |
| 09 | `zh_chars.tsv`, `zh_daqian.tsv`, `zh_eten.tsv`, `zh_phrases.tsv` |
| 10 | `zh_cangjie.tsv`, `zh_chars.tsv`, `zh_phrases.tsv` |
| 11 | `el_en_freedict.tsv`, `el_greek.tsv`, `ja_en_jmdict.tsv`, `ja_kana.tsv`, `ja_romaji.tsv`, `ja_skk.tsv`, `zh_chars.tsv`, `zh_en_cedict.tsv`, `zh_eten.tsv`, `zh_jyutping.tsv`, `zh_phrases.tsv` |
| 12 | `zh_cangjie.tsv`, `zh_chars.tsv`, `zh_phrases.tsv` |

## 10. Pre-flight checklist

Before you ship `puzzles/challenge-NN/`, check each item:

- [ ] **Number it next.** `tests/test_demo.py` requires the folders to
  run challenge-01, challenge-02, and so on with no gap.
- [ ] **Mint against the current edition.** Encode with the tables as
  they are, and never edit `tables/` for a puzzle: tables are
  append-only (docs/07 §1.7). The key's `tables_sha256` names
  `tables/VERSIONS.md`, which the next release freezes as
  `tables/editions/v<major>.<minor>.md`, so the key decodes forever.
- [ ] **The golden triple.** `ciphertext.txt`, `plaintext.txt` (the
  normalized plaintext) and `key.json` exactly as `keypath encode`
  wrote it. The two text files have no trailing newline. Decoding the
  ciphertext with the key gives the plaintext.
- [ ] **Leakage under 0.05,** as encode prints it.
- [ ] **The public page, `README.md`.** It has:
  - a `# Challenge #N: Title` heading;
  - the hint as a blockquote, the same text as the key's `hint`;
  - the ciphertext in a fenced block after "Ciphertext:";
  - one line of framing;
  - a `Difficulty: …` line;
  - the pack line;
  - the answer line (§5), if the message loses anything the solver
    cannot recover;
  - the list of spoiler files.

  Nothing on it gives the answer away.
- [ ] **Three hints, from 07 on.** `hints.json` is a JSON list of exactly
  three setter-written hints, in the order the site reveals them, and
  the README's spoiler list names it. `tests/test_pack_two.py` checks
  both, and that no hint quotes an answer.
- [ ] **The solve path, `solve-path.md`.** It has:
  - the steps: recognition, layout inversion, candidates, coherence,
    confirmation;
  - every tool run as a `$ keypath` block of real output (run it, then
    paste it);
  - each fork and decoy, and why it closes;
  - a `## Leakage` section;
  - a `## How it was minted` section with the one encode command that
    reproduces the key;
  - `## Fairness checklist (docs/03 §5), answered`, whose tables answer
    cites exactly the tables the key reads;
  - a `## Playtest` section: who solved it blind, where they got stuck,
    and what you changed.
- [ ] **Shell safety.** If the ciphertext holds any character of the
  shell set (`' " $ \ ; [ ] & ( ) * |` and the backtick; docs/07 §7's
  heredoc list, extended by docs/10 §3.3), every document passes it with
  `--ciphertext-file` (a file or a quoted heredoc), never as an argument.
  A `lookup` or `layouts` argument that holds one is single-quoted, or
  avoided. `tests/test_setting_guide.py` checks every `$ keypath` line
  of this guide both ways docs/10 §3.3 names: no shell character outside
  quotes, and Python's `shlex` splits the line exactly as bash does. A
  block whose first line ends in `<<'EOF'` runs with the lines up to
  `EOF` on stdin, as in the Greek section (§3).
- [ ] **Tests: `tests/test_challengeNN.py`,** built on
  `tests/challenge_checks.py` like 03–06. They should:
  - lock the triple by sha256;
  - re-encode from the recorded spec and compare with the shipped key
    minus `keypath` and `tables_sha256` (docs/07 §1.9);
  - run every `$ keypath` block of the solve path and compare its
    output;
  - recompute from `tables/` every fact the solve path states: ranks,
    list sizes, glosses and forks;
  - check that `analyze` and `lookup` agree on every unit;
  - check that the fairness answer cites exactly the tables the key
    reads.
- [ ] **The demo.** `demo/index.html` decodes challenges 01–06 only
  (docs/10 §1.6); later challenges are checked on the public site. The
  page is still regenerated whenever `tables/VERSIONS.md` or the
  registry changes: run `.venv/bin/python scripts/build_demo.py` and
  commit `demo/index.html`. `tests/test_demo.py` decodes each of 01–06
  with the page's JS under node, and a stale page fails it. The page's
  JS reads `zh_daqian`, `zh_pinyin`, `es_accent`, `ko_dubeolsik` and
  `ru_jcuken`, and tier-1 translation records only; no challenge among
  01–06 uses `ja_romaji`, `en_identity` or a tier-2 record.
- [ ] **The listing.** Add the challenge to the README's "Try the sample
  challenges".
- [ ] **A blind playtest.** From challenge 07 on, give the solver only
  the public site and the earlier challenges, plus their own knowledge
  of languages and a general bilingual dictionary: never KeyPath's CLI,
  its tables or this repository (docs/10 §10 M18). They solve it, or
  they tell you where they got stuck. Keep the repository's history out
  of their view: 06's solver saw a commit message that named its
  layouts. Fix what they found unfair or too revealing. Record in the
  solve path's `## Playtest` what they used, whether they are a person
  or an agent, and what happened. Challenges 03–06 were playtested
  under the older protocol, with the docs and the tables too (docs/07
  §10 M11).
- [ ] **Keep answers out of history.** A pushed commit message is
  permanent and public. Before each
  push, run `.venv/bin/python scripts/check_spoilers.py commits` over
  the commits about to leave (`@{u}..HEAD`) and
  `.venv/bin/python scripts/check_spoilers.py hints` over every
  `hints.json` at every commit. For the site's clone, put `--repo`
  before the mode:
  `.venv/bin/python scripts/check_spoilers.py --repo ../keypath-site commits`
  and `.venv/bin/python scripts/check_spoilers.py --repo ../keypath-site hints`
  (after the mode, `--repo` is a usage error). It fails on four CJK characters
  in a row, a word of six letters or more, or three words in a row,
  taken from a plaintext of challenges 07–12 (docs/10 §10 M18). A
  string that gives nothing away can be exempted in
  `scripts/spoiler_allowlist.txt`, with a comment above it that says
  why. `scripts/pre-push-spoilers.sh` runs both as a git pre-push hook.
  It is not installed automatically: link it as `.git/hooks/pre-push`
  to use it.
- [ ] **The full suite.** `.venv/bin/pytest -q` is green.
- [ ] **After release, append-only.** Once a tag ships the triple, it
  never changes (docs/07 §1.1, §1.9). You may fix the solve path or the
  README's framing; you may not change the key (which holds the hint),
  the ciphertext or the plaintext. The folders shipped at v1.0 (01 and
  02) are frozen whole: never make any change
  there.

## 11. Pack II: budgets, seams, puns and a meta

Challenges 07–12, the second pack, put the layouts added since v2.0 to
work, all but VNI: Cangjie and Quick, Telex, ETen, Jyutping, kana and
Greek, the last reached by a hop from English (docs/10 §10 M18). Every
step of their solve paths can be checked on the public site, so none of
them has a Japanese source, routes out of Greek, or takes a hop whose
list the site does not ship. The pack ends in a meta, 12. Four lessons
came out of setting it.

### Put the cut budget on the card

On Cangjie the key stores almost nothing, so the cut is the puzzle (§3,
"Shape keyboards: Cangjie and Quick"). 07's key has seven units, each
with a single candidate:

```
$ keypath analyze --key puzzles/challenge-07/key.json hoooomboiianmtvirhbndoiargrmbc
keypath 1.1 · source language: zh
segment 0: zh/zh_cangjie selector=keyed words=5 units=7 literal_chars=0 translated=0
  hint: 日月金木水火土
  route: shape:zh_cangjie -> keystroke:zh_cangjie
  candidate set sizes: [1, 1, 1, 1, 1, 1, 1] (forced: 7, keyspace ~10^0.0)
total homophone keyspace ~10^0.0
leaked chars (tier 2/3): 0
leakage: 0.000 (0/7 chars)
```

Its 30 keys cut into Cangjie codes 671,232 ways, and exactly one of the
cuts has seven units. The card says "Seven characters.", which leaves
that one. 12's card does the same on Quick: "Five characters, two keys
each" leaves one of the 89 Quick cuts of its ten keys. Count the cuts
before you ship. docs/09's table of the shipped challenges gives each
count as unit-boundary bits, its log₂: 19.36 for 07 (671,232 cuts) and
6.48 for 12 (89). Each challenge's tests recompute the counts from the
tables.

A count is not always enough, because longest-first, the habit 07
teaches, can find a wrong cut of the right size. 10's first line has 21
keys and 23,660 Cangjie cuts, 30 of them with the card's eight units.
Longest-first gives one of the 30, `mm obmr pt mm chd ln vihml c`, which
reads 二侗世二鉌鬥斷金. Its wrong pieces are real codes:

```
$ keypath lookup --layout zh_cangjie obmr chd
obmr · (zh, zh_cangjie) · well-formed: yes
  reading: obmr / 人月一口
  candidates: 1
  0:侗

chd · (zh, zh_cangjie) · well-formed: yes
  reading: chd / 金竹木
  candidates: 1
  0:鉌
```

Pay for such a line with a crib. 10's card names the 易經, and the
saying's opening splits longest-first's `obmr` into `o bmr`:

```
$ keypath type --layout zh_cangjie 二人同心
(zh, zh_cangjie)
二 mm 0/1
人 o 0/1
同 bmr 0/1
心 p 0/1
```

Exactly one of the 30 eight-unit cuts starts with 二人同心.

### The Telex/English seam at no leakage

08 hides an English idiom in a Vietnamese question at leakage 0. `in`,
`the`, `long` and `run` are toneless Telex syllables (§3, "The
Telex/English seam"), so they are units, not literals. One English word
outside the grammar would have pushed the message over the bound:

```
$ keypath encode --source-lang vi --out draft-vi.json "một người bạn hỏi tôi in the long run có nghĩa là gì ok"
moojtnguwowfibajnhoritooiinthelongruncosnghixalafgif
leakage: 0.055
```

`ok` and the space before it ride in the key, 3 of 55 characters, and
the ciphertext does not change. `keypath type` shows which words of a
draft are units and which are literals, before you encode. It also
finds the seam's reverse traps, Vietnamese syllables whose keys look
English. 08 puts two of them right after the idiom:

```
$ keypath type --layout vi_telex "có gì ok"
(vi, vi_telex)
có cos -
gì gif -
(literal: " ok")
```

Three more things make such a seam fair:

- **A reason to read English.** Use a whole idiom, not a stray word.
  Each of the four syllables is also a Vietnamese word, and only
  English makes sense of all four.
- **The answer line.** The pinned line says the message "is written in
  one language" (§5). 08's card adds "Keep the borrowed phrase as it
  was typed: it is part of the answer."
- **The cut.** The 52 keys have 2,592 Telex cuts. The 9 with the fewest
  syllables come from two forks where the longest piece misleads, and
  only one of the 9 reads as Vietnamese words. 08's first hint warns
  that the longest piece is not always the right one.

### Puns the card settles

A pun (§3, "Keyboard twins and puns") must pass three checks: it is
well-formed on both keyboards, coherent on the intended one, and
settled on the other. In pack II the card does most of the settling.

**09: a pun at the handover.** `x03` reads on both twins:

```
$ keypath lookup --layout zh_eten --top 2 x03
x03 · (zh, zh_eten) · well-formed: yes
  reading: ㄨㄤˇ / wang3
  candidates: 22
  0:網 1:往  (+20 more)
```

```
$ keypath lookup --layout zh_daqian --top 4 x03
x03 · (zh, zh_daqian) · well-formed: yes
  reading: ㄌㄢˇ / lan3
  candidates: 25
  0:覽 1:纜 2:攬 3:懶  (+21 more)
```

09 types 往往 on ETen, then 懶懶 on Dàqiān, so the same three keys come
four times in a row and the keyboard changes in the middle. A handover
from ETen to Dàqiān can fall in nine places in or at the edges of the
run, and only one of them reads as words. The order needed the card
too: 懶懶 then 往往 types the same 33 keys with three handovers, so the
key's hint says the message passed from one keyboard to the other
"once". Count the places where a switch can fall, and let the card or
the neighbours rule out all but one.

**10: a keyboard and its shorthand.** Quick types a character with its
Cangjie code's first and last letters, so a Quick line also reads on
Cangjie, as other characters. 10's second line reads 冋心庂占共夭如曲 on
Cangjie, every pick at rank 0, and the couplet's second line on Quick,
with two deep picks the known text confirms. The tell is the words the
two lines share, typed on both keyboards:

```
$ keypath type --layout zh_cangjie 同心其
(zh, zh_cangjie)
同 bmr 0/1
心 p 0/1
其 tmmc 0/1
```

```
$ keypath type --layout zh_quick 同心其
(zh, zh_quick)
同 br 0/59
心 p 0/1
其 tc 0/47
```

**11: one digit, three meanings.** In 11's last ten keys, `53dqx83/04`,
the `5` is a Cantonese tone (`ng5` on Jyutping), the first `3` is the
kana あ (`3dq` on kana), and `8` and `0` are Bopomofo letters (`x83/04`
on ETen), whose `3` and `4` are tones. That is not a pun, since each
chunk fails on the other Chinese keyboards: `3dq` on ETen and
Jyutping, `ng5` on ETen (which has no `5`) and `/04` on Dàqiān; a cut
that takes the last Greek letters into the Jyutping unit fails there
too (`seng5`). Kana is the exception. It reads almost any run of keys
as identity kana (`ng5` is みきえ there, and `x83/04` is さゆあめわう),
which spell no word, so the kana boundary is settled by the kana word
and by hint 2, not by a broken rule.

```
$ keypath lookup --layout zh_eten 3dq
3dq · (zh, zh_eten) · well-formed: no
  violated rule: tone key not final in unit '3dq'
```

Where one key means something else on each side of a switch, make each
side fail on the other's keys (§4, "Make the wrong layout fail
visibly").

Record both readings of every pun in the solve path's aha, in a list
headed "Both readings, recorded", naming the two layouts in backticks.
`tests/test_pack_two.py` checks that each such stretch is well-formed on
both layouts it names.

### A meta from the keys

A meta takes its material from the other answers by a documented rule,
and any four of its five feeders must solve it (docs/10 §10 M18).
KeyPath can make a meta no other cipher has: the material is a key.
Each answer of 07–11 holds exactly one number word, 零, một, 九, 二 and
five, and the five numbers are 12's key: the rank of each character on
Quick, counted from zero.

```
$ keypath type --layout zh_quick 他鄉遇故知
(zh, zh_quick)
他 od 0/39
鄉 vl 1/33
遇 yb 9/73
故 jk 2/24
知 or 5/74
```

Four rules made it fair, and checkable:

- **A slot with a finite alphabet for each feeder.** Each gives one
  digit, 0 to 9, so every rank sits in the ten the workbench lists by
  default. 遇, at 9, is the last of them.
- **A pinned predicate.** A completion counts only if its five picks
  spell a word of column 1 of `tables/zh_phrases.tsv`, whose sha256
  `tests/test_meta.py` pins. The meta adds no word list and no package.
- **One completion per blank.** `tests/test_meta.py` blanks each
  feeder's slot in turn, tries every digit, and requires exactly one
  accepted completion, the true one. Run as a script
  (`.venv/bin/python tests/test_meta.py`), it prints the report that
  12's solve path quotes.
- **An honest caveat.** With no feeder at all, the five Quick lists
  (166,856,976 picks) still hold only one word of the table, so a
  reader who knows the line can backsolve it. 12's solve path says so.

A meta's published steps can spoil its feeders. 12's quote only the one
number word of each, and each feeder's note on its number sits under
its fairness checklist, among the setter's sections the public site does
not copy.
