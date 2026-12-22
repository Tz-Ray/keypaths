# Challenge #9 — intended solve path (SPOILERS)

Ciphertext: `gey3f94dr1mzx03x03x03x03g94w94u;6` · hint: *"The keyboard of #1
has a twin in Taipei. One passed the message to the other, once."* ·
framing: "The line comes from a hillside town near Taipei, and each
keyboard typed one of its doubled words."

Every step uses a tool of the public site: a keyboard picture, the
workbench (Look up keys and Type a guess, on the keyboard you name) or
the playground. Under each step, a `$ keypath` block asks the
command-line tools the same question and shows their real output.

The ciphertext holds `;`, which a shell would read as the end of a
command, so the blocks below pass it through `--ciphertext-file` with a
quoted heredoc, and quote the chunk `'u;6'` (docs/10 §3.3).

## Step 1 — Recognition

Digits that close units the way tone keys do (`3`, `4`, `1` and the
final `6`), other digits inside units (`9`, `0`) and a `;` mark a
Bopomofo stream. The card points at #1's keyboard, Dàqiān, and at its
twin in Taipei, ETen (倚天), and says the message changed keyboards
once. The site's two keyboard pictures show the same Bopomofo symbols
on other keys:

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

ETen has no `5` and no `6`, so the final `6` is Dàqiān's (the tone ˊ).

## Step 2 — Dàqiān reads the end, not the start

On the workbench (keyboard: Bopomofo (Taiwan), which is Dàqiān), the
last three units read ㄕㄞˋ ㄊㄞˋ ㄧㄤˊ, and 曬 太 陽 are among their
first candidates. The card asks for the standard Traditional forms, so
the first is 曬 (rank 1), not its variant 晒 (rank 2). CC-CEDICT glosses 曬太陽 as "to be in the sun
(getting warm or sunbathing etc)". The start does not read: `gey3`,
`mz`, `f94` and `dr1` are no syllables there.

```
$ keypath lookup --layout zh_daqian --top 4 g94 w94 'u;6' gey3 mz f94 dr1
g94 · (zh, zh_daqian) · well-formed: yes
  reading: ㄕㄞˋ / shai4
  candidates: 5
  0:殺 1:曬 2:晒 3:鎩  (+1 more)

w94 · (zh, zh_daqian) · well-formed: yes
  reading: ㄊㄞˋ / tai4
  candidates: 20
  0:大 1:太 2:態 3:泰  (+16 more)

u;6 · (zh, zh_daqian) · well-formed: yes
  reading: ㄧㄤˊ / yang2
  candidates: 41
  0:陽 1:洋 2:揚 3:羊  (+37 more)

gey3 · (zh, zh_daqian) · well-formed: no
  violated rule: unit 'gey3' maps to 'ㄕㄍㄗˇ', which is not a syllable in the reading table

mz · (zh, zh_daqian) · well-formed: no
  violated rule: unit 'mz' maps to 'ㄩㄈ', which is not a syllable in the reading table

f94 · (zh, zh_daqian) · well-formed: no
  violated rule: unit 'f94' maps to 'ㄑㄞˋ', which is not a syllable in the reading table

dr1 · (zh, zh_daqian) · well-formed: no
  violated rule: unit 'dr1' maps to 'ㄎㄐㄅ', which is not a syllable in the reading table
```

The first twelve keys, `gey3f94dr1mz`, have no Dàqiān cut into units
that each type a character (only a bare phonetic letter such as ㄈ for
`z`, as in #6).

## Step 3 — ETen reads the start, not the end

On the workbench with the keyboard Bopomofo ETen, the first four units
read ㄐㄧㄡˇ ㄈㄣˋ ㄉㄜ˙ ㄇㄠ: 九份的貓. The hillside town is Jiufen, which
CC-CEDICT glosses as "Jiufen (or Jioufen or Chiufen), mountainside town
in north Taiwan, …", so the second character is 份 (rank 1), not the
rank-0 分, and ㄇㄠ is 貓 (rank 0), not its variant 猫 (rank 2). ETen
cannot read the tail: `g94` is ㄐㄣˋ and `w94` is ㄝㄣˋ, no syllables,
and `u;6` holds a `6`, which ETen never types.

```
$ keypath lookup --layout zh_eten --top 4 gey3 f94 dr1 mz g94 w94 'u;6'
gey3 · (zh, zh_eten) · well-formed: yes
  reading: ㄐㄧㄡˇ / jiu3
  candidates: 33
  0:九 1:久 2:酒 3:糾  (+29 more)

f94 · (zh, zh_eten) · well-formed: yes
  reading: ㄈㄣˋ / fen4
  candidates: 31
  0:分 1:份 2:奮 3:憤  (+27 more)

dr1 · (zh, zh_eten) · well-formed: yes
  reading: ㄉㄜ˙ / de5
  candidates: 10
  0:地 1:的 2:得 3:底  (+6 more)

mz · (zh, zh_eten) · well-formed: yes
  reading: ㄇㄠ / mao1
  candidates: 3
  0:貓 1:摸 2:猫

g94 · (zh, zh_eten) · well-formed: no
  violated rule: unit 'g94' maps to 'ㄐㄣˋ', which is not a syllable in the reading table

w94 · (zh, zh_eten) · well-formed: no
  violated rule: unit 'w94' maps to 'ㄝㄣˋ', which is not a syllable in the reading table

u;6 · (zh, zh_eten) · well-formed: no
  violated rule: unit 'u;6' contains '6', which is outside the zh_eten alphabet
```

So the message starts on ETen and ends on Dàqiān, and the one handover
lies between `mz` and `g94`.

## Step 4 — The run of four x03

Between them, `x03` comes four times, and it reads on both keyboards:
ㄨㄤˇ on ETen (網 往 …) and ㄌㄢˇ on Dàqiān (覽 纜 攬 懶 …). A handover
could also fall inside one `x03`: ETen reads `x` alone as ㄨ, and Dàqiān
reads `03` as ㄢˇ.

```
$ keypath lookup --layout zh_eten --top 4 x03 x
x03 · (zh, zh_eten) · well-formed: yes
  reading: ㄨㄤˇ / wang3
  candidates: 22
  0:網 1:往 2:惘 3:枉  (+18 more)

x · (zh, zh_eten) · well-formed: yes
  reading: ㄨ / wu1
  candidates: 41
  0:於 1:屋 2:喔 3:污  (+37 more)
```

```
$ keypath lookup --layout zh_daqian --top 4 x03 03
x03 · (zh, zh_daqian) · well-formed: yes
  reading: ㄌㄢˇ / lan3
  candidates: 25
  0:覽 1:纜 2:攬 3:懶  (+21 more)

03 · (zh, zh_daqian) · well-formed: yes
  reading: ㄢˇ / an3
  candidates: 13
  0:俺 1:黤 2:匼 3:晻  (+9 more)
```

One ETen-to-Dàqiān handover can fall in nine places, all in the run or
at its edges: before any of the four units, after the last, or inside
one of them. Put it after the first k units:

- k = 2 reads as words: 往往 on ETen (CC-CEDICT: "usually", "in many
  cases", "more often than not"), then 懶懶 on Dàqiān. CC-CEDICT has 懶
  "lazy" and no row for 懶懶; "lazily" is the setter's gloss.
- k = 1 and k = 3 read as no words.
- k = 0 and k = 4 put the handover at the edge of the run and double a
  doubled word: 懶懶懶懶, 往往往往. One keyboard then types the whole run
  and the other none of it, so the card's "each keyboard typed one of
  its doubled words" excludes both.
- A handover inside an `x03` gives the other four places, such as
  九份的貓於俺懶懶懶曬太陽, and none of them reads as words.

A Dàqiān-to-ETen handover never parses. The reverse order, 懶懶 then
往往, types the same 33 keys, but it needs three handovers (ETen,
Dàqiān, ETen, Dàqiān), and the card's "once" excludes it; 往往, a word
of frequency, also goes before the manner word 懶懶.

## Step 5 — Coherence

九份的貓往往懶懶曬太陽. The setter's translation: "Jiufen's cats often
laze in the sun."

## Step 6 — Confirmation

On the playground (Chinese source), the first half on the ETen chip and
the second on the Dàqiān chip type the two halves:

```
$ keypath encode --source-lang zh --layout zh_eten --out head.json 九份的貓往往
gey3f94dr1mzx03x03
leakage: 0.000
```

```
$ keypath encode --source-lang zh --layout zh_daqian --out tail.json 懶懶曬太陽
x03x03g94w94u;6
leakage: 0.000
```

With the author's key, `analyze` agrees: six units on ETen, then five
on Dàqiān.

```
$ keypath analyze --key key.json --ciphertext-file - <<'EOF'
gey3f94dr1mzx03x03x03x03g94w94u;6
EOF
keypath 1.1 · source language: zh
segment 0: zh/zh_eten selector=keyed words=4 units=6 literal_chars=0 translated=0
  hint: The keyboard of #1 has a twin in Taipei. One passed the message to the other, once.
  route: homophone:zh -> keystroke:zh_eten
  candidate set sizes: [33, 31, 10, 3, 22, 22] (forced: 0, keyspace ~10^7.17)
segment 1: zh/zh_daqian selector=keyed words=2 units=5 literal_chars=0 translated=0
  route: homophone:zh -> keystroke:zh_daqian
  candidate set sizes: [25, 25, 5, 20, 41] (forced: 0, keyspace ~10^6.41)
total homophone keyspace ~10^13.58
leaked chars (tier 2/3): 0
leakage: 0.000 (0/11 chars)
```

## The aha

The same keys, `x03`, appear four times in a row. The first two are
ETen's 往往, "often"; the last two are Dàqiān's 懶懶, "lazily". The one
handover falls in the middle of identical keystrokes: twin keyboards,
the same keys, different words.

Both readings, recorded:

- `x03x03` (and the whole run) is well-formed on `zh_eten`, ㄨㄤˇ ㄨㄤˇ,
  where 往往 is 往 (rank 1 of 22) twice, and on `zh_daqian`, ㄌㄢˇ ㄌㄢˇ,
  where 懶懶 is 懶 (rank 3 of 25) twice. The first pair makes sense only
  on ETen and the second only on Dàqiān.
- The neighbours settle it: `gey3` and `mz` fail on Dàqiān, `g94`,
  `w94` and `u;6` fail on ETen, the card allows one handover and has
  each keyboard type one doubled word, and neither 往往往往 nor 懶懶懶懶
  is a sentence.

## Leakage

0/11 = 0.000. Chinese is written without spaces, the plaintext has no
punctuation, and the key carries no literal text. The key adds the
unit lengths, their grouping into words, one rank per unit (份 1, 的 1,
往 1 twice, 懶 3 twice, 曬 1, 太 1, the rest 0) and where the keyboard
changes.

The ciphertext's `;` is in the shell set (docs/10 §3.3). Every document
passes the ciphertext through `--ciphertext-file`, a file or a quoted
heredoc, never as an argument, and a lookup quotes `'u;6'`.

## How it was minted

Two segments from a Chinese source: 九份的貓往往 on `zh_eten`, then
懶懶曬太陽 on `zh_daqian`. The `zh_words` equal the greedy split of each
segment and are pinned so the split cannot drift:

```
$ keypath encode --source-lang zh --out key.json --segments '[{"length":6,"route":"zh","layout":"zh_eten","selector_mode":"keyed","zh_words":["九份","的","貓","往往"],"hint":"The keyboard of #1 has a twin in Taipei. One passed the message to the other, once."},{"length":5,"route":"zh","layout":"zh_daqian","selector_mode":"keyed","zh_words":["懶懶","曬太陽"]}]' 九份的貓往往懶懶曬太陽
gey3f94dr1mzx03x03x03x03g94w94u;6
leakage: 0.000
```

## Fairness checklist (docs/03 §5), answered

1. **Is the keystroke layer recognizable?** Yes. Tone keys and a `;`
   mark Bopomofo, the card names #1's keyboard and its twin, and each
   keyboard fails visibly on the other's half: the start is no Dàqiān
   syllable, and ETen never types the final `6`.
2. **Does one coherent decoding exist and stand out?** Yes. The town on
   the card fixes 九份, the end is a common phrase, and of the nine
   places one handover can fall, only one reads as words; the card's
   line that each keyboard typed one doubled word rules out the run's
   two edges. The deeper
   picks (份 1 of 31, 懶 3 of 25) are confirmed by the town and by the
   doubled word, inside the workbench's default ten.
3. **Are the tables public and derivable?** Yes: `zh_daqian.tsv` and
   `zh_eten.tsv` (the two key maps; ETen's is authored here under MIT
   and cross-checked against libchewing), with `zh_chars.tsv` and
   `zh_phrases.tsv`, which order the candidates and choose each word's
   reading. All are pinned in `tables/VERSIONS.md`. The glosses are
   CC-CEDICT's rows.
4. **Is the difficulty tuned to the audience?** Yes, a medium step. It
   reuses #1's keyboard and adds its twin, and the site draws both
   keyboards. The hints name ETen and say which end of the line each
   keyboard reads, say the handover falls inside the run and not at its
   edge, and give the meanings of the two doubled words (rewritten after
   the playtest below).

Setter's note for the meta (not shown on the site): 09's one
number word is 九 = 9, the meta's third value.

## Playtest

Blind playtest on 2026-09-30, completed on the third run that day.
Solved exactly at the second answer, after one wrong answer and hint 1.

The solver was an AI agent (Opus 5.5, in a fresh session), asked in
plain words to find the hidden message. It had the public page, a copy
of the public site with the answers, answer hashes and hints of 07–12
taken out, the site's own engine behind a small command-line wrapper
(the workbench, the playground and the keyboard pictures, as a visitor
uses them), the published solutions of 01–08 and its own knowledge of
languages; no key, no KeyPath CLI, no git and no repository. The
orchestrator compared each answer with `plaintext.txt` and would reveal
the three hints one at a time, each only after an answer that was not
yet right.

It read the solution of #1 only. It listed the keyboards, looked up
`gey3`, `f94`, `dr1`, `mz` and `x03` on `zh_eten` and `x03`, `g94`,
`w94` and `u;6` on `zh_daqian`, then `gey3` and `mz` on `zh_daqian` (no
syllables there), and made playground encodes of both halves. Its first
answer gave all four `x03` to Dàqiān, the handover at the run's edge, on
the reasoning that four of ETen's reading in a row makes no sense; it
did not try a handover inside the run. Told "not right yet" and shown
hint 1, it answered `plaintext.txt` exactly: two `x03` on ETen, then two
on Dàqiān. It noted that the tools cannot tell this split from its first
answer and that it chose it on meaning alone. It used the standard forms
the card asks for.

Hint 1 told it nothing it had not found unaided (it had already seen
`gey3` and `mz` fail on Dàqiān); the "not right" signal, which the
site's answer checker also gives, is what moved it. The puzzle's one
step, the handover inside the run and the doubled words it makes, was
clued only by hint 3. That is a fairness finding about the hints, not
the puzzle, so the hints were rewritten: the second now says the
handover falls inside the run, not at its edge, and the third gives the
meanings of the two words; the plaintext, key, ciphertext and page are
unchanged.

The two earlier runs that day were refused by the model service before
they completed.

Re-test after the hint change, on 2026-09-30: a fresh solver (an AI
agent, Opus 5.5, the same harness as above) gave, with no hint, the same
wrong first answer: all four `x03` on Dàqiān, the handover at the run's
edge. Told "not right yet" and shown the new hint 1, it answered
`plaintext.txt` exactly, again saying the switch could fall anywhere in
that run and choosing by sense. The new hint 1 did not help; the "not
right" signal did. Two of two blind solvers took the edge reading
first, so the card's "once" does not rule it out, and for a Medium that
is a fairness gap in the page. The README's framing line and the site
card now add that each keyboard typed one of the line's doubled words,
which rules out both edges and names no answer character; the
plaintext, key, ciphertext, `kp1.jsonl` line and hints are unchanged.

Second re-test after the framing change, on 2026-09-30: a fresh solver
(an AI agent, Opus 5.5, the same harness, the new page) answered
`plaintext.txt` exactly at its first answer, with no hint. It read the
start on ETen and the end on Dàqiān, and split the `x03` run two and
two because the card says each keyboard typed one of its doubled
words. Tools: the keyboard pictures of both, lookups on each, and
`type` of each half, which joined to the ciphertext.
