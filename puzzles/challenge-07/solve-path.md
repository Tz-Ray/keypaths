# Challenge #7 — intended solve path (SPOILERS)

Ciphertext: `hoooomboiianmtvirhbndoiargrmbc` · hint: *"日月金木水火土"* ·
framing: "Seven characters. Every letter on this keyboard stands for a
shape."

Every step uses a tool of the public site: a keyboard picture, the
workbench (Look up keys and Type a guess, on the keyboard you name) or
the playground. Under each step, a `$ keypath` block asks the
command-line tools the same question and shows their real output.

## Step 1 — Recognition

The stream is 30 keys, all lowercase letters: no digit, no punctuation,
and no `z`. Cangjie and Quick are the only keyboards of the pack whose
alphabet stops at `y` (docs/08 §4, fingerprints). The Vietnamese
keyboards list a `z` but never type one, since no Vietnamese syllable
holds it, so the missing `z` does not settle the keyboard; the card
does: 日月金木水火土 are the legends of the keys A to G on the Cangjie
keyboard, as the site's Cangjie keyboard picture shows. Quick has the
same legends, but it types a character with one or two letters, so
seven characters would take at most 14 keys, not 30. It is Cangjie.

```
$ keypath layouts zh_cangjie
zh_cangjie: Cangjie codes as in Unihan kCangjie (Unicode 18.0.0)
  surfaces: (zh, zh_cangjie)
  alphabet: a-y
  A日 B月 C金 D木 E水 F火 G土 H竹 I戈 J十 K大 L中 M一 N弓 O人 P心 Q手 R口 S尸 T廿 U山 V女 W田 X難 Y卜
  q 手  w 田  e 水  r 口  t 廿  y 卜  u 山  i 戈  o 人  p 心
   a 日  s 尸  d 木  f 火  g 土  h 竹  j 十  k 大  l 中
             x 難  c 金  v 女  b 月  n 弓  m 一
  x 難 is the difficult-character key (no character's code is x alone); z is unused
  unit: one character's code, 1-5 letters a-y, typed as written (zh_cangjie.tsv: 17,758 codes for 18,687 characters)
  a code's candidates are its characters in table order; the key's index picks one
```

## Step 2 — Layout inversion

Each key is a radical, a piece of a character's shape. Read the
stream's keys off the picture: `h` 竹, `o` 人, `m` 一, `b` 月, `i` 戈,
`a` 日, `n` 弓, `t` 廿, `v` 女, `r` 口, `d` 木, `g` 土 and `c` 金.
`hoooo` reads 竹人人人人 and `oiar` 人戈日口. A Cangjie radical need not
be a part you can see: 竹 often stands for a short slanting stroke, such
as the one at the top of 彳.

## Step 3 — The cut

A Cangjie code is one to five letters, and the card says seven
characters, so seven codes use all 30 keys. On the workbench (keyboard:
Cangjie), take the longest piece that reads each time:

```
$ keypath lookup --layout zh_cangjie hoooo mboii anmt vir hbnd oiar grmbc
hoooo · (zh, zh_cangjie) · well-formed: yes
  reading: hoooo / 竹人人人人
  candidates: 1
  0:從

mboii · (zh, zh_cangjie) · well-formed: yes
  reading: mboii / 一月人戈戈
  candidates: 1
  0:零

anmt · (zh, zh_cangjie) · well-formed: yes
  reading: anmt / 日弓一廿
  candidates: 1
  0:開

vir · (zh, zh_cangjie) · well-formed: yes
  reading: vir / 女戈口
  candidates: 1
  0:始

hbnd · (zh, zh_cangjie) · well-formed: yes
  reading: hbnd / 竹月弓木
  candidates: 1
  0:學

oiar · (zh, zh_cangjie) · well-formed: yes
  reading: oiar / 人戈日口
  candidates: 1
  0:倉

grmbc · (zh, zh_cangjie) · well-formed: yes
  reading: grmbc / 土口一月金
  candidates: 1
  0:頡
```

Each code has one candidate: 從 零 開 始 學 倉 頡. The shorter pieces are
decoys. `hoo`, `hooo`, `mb`, `mbo` and `mboi` are not codes at all.
`h` (竹), `ho` (八 or 彳) and `oo` (从) are codes, but each leaves more
than seven units:

```
$ keypath lookup --layout zh_cangjie hoo hooo mb mbo mboi h ho oo
hoo · (zh, zh_cangjie) · well-formed: no
  violated rule: unit 'hoo' is not a code on layout zh_cangjie: no character of zh_cangjie.tsv has it

hooo · (zh, zh_cangjie) · well-formed: no
  violated rule: unit 'hooo' is not a code on layout zh_cangjie: no character of zh_cangjie.tsv has it

mb · (zh, zh_cangjie) · well-formed: no
  violated rule: unit 'mb' is not a code on layout zh_cangjie: no character of zh_cangjie.tsv has it

mbo · (zh, zh_cangjie) · well-formed: no
  violated rule: unit 'mbo' is not a code on layout zh_cangjie: no character of zh_cangjie.tsv has it

mboi · (zh, zh_cangjie) · well-formed: no
  violated rule: unit 'mboi' is not a code on layout zh_cangjie: no character of zh_cangjie.tsv has it

h · (zh, zh_cangjie) · well-formed: yes
  reading: h / 竹
  candidates: 1
  0:竹

ho · (zh, zh_cangjie) · well-formed: yes
  reading: ho / 竹人
  candidates: 2
  0:八 1:彳

oo · (zh, zh_cangjie) · well-formed: yes
  reading: oo / 人人
  candidates: 1
  0:从
```

The stream has 671,232 cuts into Cangjie codes. Exactly one of them has
seven units (9 have eight, 51 nine and 225 ten), and taking the longest
code each time finds it.

## Step 4 — A crib

The workbench's Type a guess answers the other way round. 倉頡 types
`oiar grmbc`, the last nine keys, so the message ends in the keyboard's
own name:

```
$ keypath type --layout zh_cangjie 倉頡
(zh, zh_cangjie)
倉 oiar 0/1
頡 grmbc 0/1
```

## Step 5 — Coherence

從零開始學倉頡. CC-CEDICT glosses 從零開始 as "to start from scratch",
and 倉頡 as "Cang Jie, legendary scribe of the Yellow Emperor and
inventor of Chinese writing" and "(computing) Cangjie input method".
The setter's translation: "learning Cangjie from scratch", literally
starting from zero.

## Step 6 — Confirmation

On the playground (Chinese source, the Cangjie chip), the answer types
to the same 30 keys:

```
$ keypath encode --source-lang zh --layout zh_cangjie --out typed.json 從零開始學倉頡
hoooomboiianmtvirhbndoiargrmbc
leakage: 0.000
```

With the author's key, `analyze` agrees: seven units, each with a
single candidate.

```
$ keypath analyze --key key.json --ciphertext-file ciphertext.txt
keypath 1.1 · source language: zh
segment 0: zh/zh_cangjie selector=keyed words=5 units=7 literal_chars=0 translated=0
  hint: 日月金木水火土
  route: shape:zh_cangjie -> keystroke:zh_cangjie
  candidate set sizes: [1, 1, 1, 1, 1, 1, 1] (forced: 7, keyspace ~10^0.0)
total homophone keyspace ~10^0.0
leaked chars (tier 2/3): 0
leakage: 0.000 (0/7 chars)
```

## The aha

The Latin letters are pictures. `hoooo` spells 從 as Cangjie sees it:
one slanting stroke (竹) and four 人 shapes. The last nine keys spell
the keyboard's own name, 倉頡. The message
says what the solver is doing: learning Cangjie from zero.

No stretch here reads two ways, since every code has one candidate. A
decoy only: `oo` is 从, the simplified form of 從, on Cangjie.

## Leakage

0/7 = 0.000. Chinese is written without spaces, the plaintext has no
punctuation, and the key carries no literal text. Every unit has one
candidate, so the key adds only the unit lengths (the seven codes) and
their grouping into words.

The ciphertext holds none of the shell-set characters (docs/10 §3.3),
so it can be passed as a plain argument.

## How it was minted

One segment on `zh_cangjie` from a Chinese source. The `zh_words` equal
the greedy split and are pinned so the split cannot drift:

```
$ keypath encode --source-lang zh --out key.json --segments '[{"length":7,"route":"zh","layout":"zh_cangjie","selector_mode":"keyed","zh_words":["從","零","開始","學","倉頡"],"hint":"日月金木水火土"}]' 從零開始學倉頡
hoooomboiianmtvirhbndoiargrmbc
leakage: 0.000
```

## Fairness checklist (docs/03 §5), answered

1. **Is the keystroke layer recognizable?** Yes. The stream is a valid
   Cangjie key log: seven codes of one to five letters. The missing `z`
   points at the shape keyboards, and the hint quotes Cangjie's own key
   legends, which the site's keyboard picture shows.
2. **Does one coherent decoding exist and stand out?** Yes. Exactly one
   cut has the seven units the card promises, every code in it has one
   candidate, and the line is plain modern Chinese that names the
   keyboard it was typed on.
3. **Are the tables public and derivable?** Yes: `zh_cangjie.tsv`
   (Unihan kCangjie, Unicode 18.0.0), with `zh_chars.tsv` and
   `zh_phrases.tsv`, which the Cangjie surface declares. All are pinned
   in `tables/VERSIONS.md`. The glosses in step 5 are CC-CEDICT's rows.
4. **Is the difficulty tuned to the audience?** Yes, as the easy opener
   of the second pack. One keyboard, no homophones and a unit count on
   the card; the hint names the key legends outright. A reader with no
   Chinese can still solve it on the workbench, one code at a time.

Setter's note for the meta (not shown on the site): 07's one
number word is 零 = 0, the meta's first value, and 從零開始 also cues
the meta's zero-based count.

## Playtest

Blind playtest on 2026-09-30, completed on the third run that day.
Solved exactly at the first answer, with no hint.

The solver was an AI agent (Opus 5.5, in a fresh session), asked in
plain words to find the hidden message. It had the public page, a copy
of the public site with the answers, answer hashes and hints of 07–12
taken out, the site's own engine behind a small command-line wrapper
(the workbench, the playground and the keyboard pictures, as a visitor
uses them), the published solutions of 01–06 and its own knowledge of
languages; no key, no KeyPath CLI, no git and no repository. The
orchestrator compared each answer with `plaintext.txt` and would reveal
the three hints one at a time, each only after an answer that was not
yet right.

It read the solution of #1 only. On the workbench it listed the
keyboards (`layouts`), looked up the whole stream (rejected: a Cangjie
code is one to five letters), then `h`, `ho`, `hoo`, `hooo` and `hoooo`,
and then made one lookup of every one- to five-letter chunk of the
stream at once, to see which are codes. The seven codes of its cut read
one candidate each, and `type --layout zh_cangjie` of its answer gave
back the ciphertext. It misread nothing.

Calibration: an easy puzzle, solved by the intended path at the first
answer, as its level intends.

The two earlier runs that day were refused by the model service before
they completed.

Nothing in the run points at a fairness problem, so the hints, the page
and the key are unchanged.
