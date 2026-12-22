# KeyPath — an IME-keystroke puzzle cipher

[![CI](https://github.com/Tz-Ray/keypaths/actions/workflows/ci.yml/badge.svg)](https://github.com/Tz-Ray/keypaths/actions/workflows/ci.yml)

This is KeyPath's Python reference implementation: the encoder, the
decoder, the language tables, the puzzles and the specs. To try it
without installing anything, use the site,
<https://tz-ray.github.io/keypath/>, which runs its own browser engine
([source](https://github.com/Tz-Ray/keypath)).

A **puzzle cipher** in the tradition of internet cipher hunts (Cicada
3301, ARGs, geocaching, CTF crypto). A message is encoded as a **walk
through the implicit graph** defined by public language data — keyboard
layouts, phonetic readings, homophone candidates, bilingual lexicons —
and the ciphertext is raw IME keystrokes: `su3` is what a Taiwanese
typist's key log looks like while typing ㄋㄧˇ = *nǐ* = 你. The key
records the route — every branch choice needed to walk back exactly.

⚠️ **Not cryptographically secure — and not trying to be.** This is a
*puzzle* cipher: the challenge is recognizing the method, not resisting
an attacker. Under analysis it reduces to book-cipher-class structure —
that honest framing is part of the project (see
[`docs/03-design-notes.md`](docs/03-design-notes.md)).

**v3.0 at a glance.** Eight languages — Chinese (Traditional
characters), Japanese, Korean, Russian, Spanish, English, Vietnamese and
Greek — typed on fifteen keyboard layouts. Translation goes through
English, the pivot: a Spanish word reaches a Russian keyboard as es → en
→ ru. One ciphertext can interleave segments on different layouts, and
each layout reads the same keys its own way: `o4` is ö on the Spanish
layout and ㄟˋ on the Chinese one, a comma is ㄝ on Dàqiān but б on
ЙЦУКЕН, and `;` is ㄤ on Dàqiān, ж on ЙЦУКЕН and the tonos on Greek.
Deliberate misdirection. The repository ships a pack of twelve
challenges from entry level to expert, in two packs; an offline browser
demo that decodes challenges 01–06; a hunter's toolkit (`keypath
lookup`, `keypath type`, `keypath layouts`, `keypath trace`); compact
`kp1` keys, one line each; a setter's guide; and a measured analysis of
the ambiguity each layout adds (see [Design & analysis](#design--analysis)).
The public site encodes, decodes and draws the walk in the browser, and
has a workbench for hand solving and `#walk` links (see
[The public site](#the-public-site)).

**Layouts** (`keypath layouts` prints each one's keyboard picture):
`zh_daqian` (Bopomofo Dàqiān, the default for zh), `zh_pinyin` (Hanyu
Pinyin with tone numbers, since v1.2: `ni3hao3`), `ja_romaji` (romaji
with SKK kanji candidates), `es_accent` (a digit after a letter picks
its accent), `en_identity`, `ko_dubeolsik` (the standard Korean
keyboard, since v1.3; shifted keys are uppercase), `ru_jcuken`
(Russian ЙЦУКЕН, the PC layout, since v1.4), `zh_cangjie` and
`zh_quick` (Chinese by shape: Cangjie and its two-key short form Quick,
速成, since v2.1), `vi_telex` and `vi_vni` (Vietnamese, since v2.3),
`zh_eten` (Bopomofo on the ETen keys), `zh_jyutping` (Cantonese
Jyutping with tone numbers) and `ja_kana` (the JIS kana keyboard), all
three since v2.4, and `el_greek` (Greek, the Windows layout, since
v2.5). Dàqiān, ETen and Pinyin share the readings and the candidate
order, so a key's `homophone_index` values are the same on any of the
three; only the keystrokes differ. Every Pinyin unit ends
in its tone digit (tone 1 is typed `1`, neutral `5`), and every
Jyutping unit in its Cantonese tone `1`–`6`, which makes those segments
self-delimiting and easier to solve than Dàqiān or ETen.

Korean and Chinese share the Dubeolsik keyboard as two surfaces. On
`(ko, ko_dubeolsik)` each Hangul syllable (or lone jamo) is one unit,
typed initial + vowel (+ final): 안녕하세요 is `dkssudgktpdy`, 빠르다 is
`Qkfmek`. That keyboard is a bijection, so a Korean key carries no
index. On `(zh, ko_dubeolsik)`, *hanja conversion*, each Chinese
character is typed as its Korean reading and picked from that
syllable's hanja candidates, as on a Korean IME: 國家 is `rnrrk` (국가),
and `rnr` alone could be any of 58 hanja. The same `rnr` is 국 on the
Korean surface, so telling which language sits behind a Dubeolsik
segment is part of the puzzle. A word is read the South-Korean way:
hanja.txt's word entry or each character's commonest reading, then the
initial-sound law, so 歷史 is `durtk` (역사) and 比率 is `qldbf` (비율);
a lone character keeps its reading, as in 2026년: 年 is `sus` (년). The
words are Chinese words (the zh segmentation), so pass `--zh-words` for
a Korean compound the Chinese phrase list lacks: 確率 splits into 確 +
率 (확율) unless given as one word (확률).

Russian is typed on `ru_jcuken`, the ЙЦУКЕН **PC layout** (Windows
Russian, = macOS "Russian – PC"; Apple's default Russian layout
differs, so a hint must say PC). Each word is one unit, typed letter by
letter, and the 33 letters sit on 33 distinct keys, so a Russian key
carries no index: привет мир is `ghbdtn` + `vbh`, sent as `ghbdtnvbh`.
Seven of those keys are punctuation — б `,` ю `.` ж `;` э `'` х `[`
ъ `]` ё `` ` `` — so хорошо is `[jhjij` and ёжик is `` `;br ``, and a
comma means б on ЙЦУКЕН but ㄝ on Dàqiān. Such ciphertext is full of
shell metacharacters: give it to `decode`, `analyze` and `trace` with
`--ciphertext-file` and a quoted heredoc, as below. Russian reaches
the other languages through English over FreeDict rus-eng, e.g. Spanish
amigo → friend → друг.

Chinese has seven keyboards. **Cangjie** types a character by its
shape: each key `a`–`y` is a radical (`a` 日, `b` 月, …), and a code is
one to five of them, from Unihan's kCangjie, so 歡 is `tgno` (廿土弓人),
which three characters share. **Quick** (速成) keeps the first and
last key of a longer code, so 你 (`onf`) is `of`, which 61 other
characters share. **ETen** puts
Bopomofo on other keys: 你好 is `ne3hz3` there and `su3cl3` on Dàqiān,
with the same readings and indices. **Jyutping** spells Cantonese, from
Unihan's kCantonese: 你好 is `nei5hou2`.

Japanese has two: romaji, and `ja_kana`, the JIS kana keyboard, where
each key is a kana (ね is `,` and こ is `b`, so ねこ is `,b`), `[` and
`]` add the voicing marks, and the readings and candidate indices are
romaji's. **Vietnamese** is typed in Telex, whose marks and tones are
letters (tôi có gì is `tooicosgif`), or in VNI, where they are digits
(`to6ico1gi2`). Each word, one syllable, is one unit, and the keyboard
is a bijection over the pinned syllable grammar, so a Vietnamese key
carries no index; Vietnamese is native-only (no translation hop reaches it).
**Greek** is typed on the Windows Greek layout: each word is one unit,
letter by letter, and an accent is a dead key typed before its vowel
(`;` the tonos), so καλημέρα is `kalhm;era`. Greek reaches the other
languages through English over FreeDict ell-eng.

## Quickstart

Requires Python 3.11+.

Just the CLI, no checkout:
`pip install git+https://github.com/Tz-Ray/keypaths`
(the wheel carries the tables as `keypath/_tables/`, so `keypath` runs
offline from any directory). To hack on it and run the tests, clone it:

```bash
git clone https://github.com/Tz-Ray/keypaths.git
cd keypaths
python3.11 -m venv .venv
.venv/bin/pip install -e . pytest==8.4.1
.venv/bin/pytest -q                      # full test suite, all green

.venv/bin/keypath encode --source-lang zh --out key.json "你好"
# su3cl3
# leakage: 0.000
.venv/bin/keypath decode --key key.json su3cl3
# 你好
.venv/bin/keypath analyze --key key.json su3cl3
# keypath 1.1 · source language: zh
# segment 0: zh/zh_daqian selector=keyed words=1 units=2 literal_chars=0 translated=0
#   route: homophone:zh -> keystroke:zh_daqian
#   candidate set sizes: [32, 4] (forced: 0, keyspace ~10^2.11)
# total homophone keyspace ~10^2.11
# leaked chars (tier 2/3): 0
# leakage: 0.000 (0/2 chars)

# the same text typed in Hanyu Pinyin (same readings, same indices)
.venv/bin/keypath encode --source-lang zh --layout zh_pinyin --out key-py.json "你好"
# ni3hao3
# leakage: 0.000
.venv/bin/keypath decode --key key-py.json ni3hao3
# 你好

# Spanish: a digit after a letter picks its accent (n1 is ñ, u4 is ü)
.venv/bin/keypath encode --source-lang es --out key-es.json "el niño pingüino"
# elnin1opingu4ino
# leakage: 0.000

# Korean on Dubeolsik, and Chinese typed on it (hanja conversion)
.venv/bin/keypath encode --source-lang ko --out key-ko.json "안녕하세요"
# dkssudgktpdy
# leakage: 0.000
.venv/bin/keypath encode --source-lang zh --layout ko_dubeolsik --out key-hanja.json "國家"
# rnrrk
# leakage: 0.000
.venv/bin/keypath decode --key key-hanja.json rnrrk
# 國家

# Russian on the PC ЙЦУКЕН layout (quote ciphertext with a heredoc)
.venv/bin/keypath encode --source-lang ru --out key-ru.json "привет мир"
# ghbdtnvbh
# leakage: 0.000
.venv/bin/keypath encode --source-lang ru --out key-ru.json "ёжик"
# `;br
# leakage: 0.000
.venv/bin/keypath decode --key key-ru.json --ciphertext-file - <<'EOF'
`;br
EOF
# ёжик

# a Spanish message pivoting through English onto ЙЦУКЕН (es → en → ru)
.venv/bin/keypath encode --source-lang es --route ru --out key-es-ru.json "amigo libro"
# lheurybuf
# leakage: 0.000
.venv/bin/keypath decode --key key-es-ru.json lheurybuf
# amigo libro
```

The keyboards added in v2.1–v2.5:

```bash
# Chinese by shape: an English message on Cangjie, then on Quick
.venv/bin/keypath encode --source-lang en --route zh --layout zh_cangjie --out key-cj.json "welcome home"
# tgnoyhvljmso
# leakage: 0.000
.venv/bin/keypath encode --source-lang en --route zh --layout zh_quick --out key-quick.json "welcome home"
# toyljo
# leakage: 0.000
.venv/bin/keypath decode --key key-cj.json tgnoyhvljmso
# welcome home

# Bopomofo on the ETen keys, and Cantonese in Jyutping
.venv/bin/keypath encode --source-lang zh --layout zh_eten --out key-eten.json "你好"
# ne3hz3
# leakage: 0.000
.venv/bin/keypath encode --source-lang zh --layout zh_jyutping --out key-jyut.json "你好"
# nei5hou2
# leakage: 0.000

# Japanese on the JIS kana keyboard
.venv/bin/keypath encode --source-lang ja --layout ja_kana --out key-kana.json "ねこ"
# ,b
# leakage: 0.000

# Vietnamese in Telex, then in VNI
.venv/bin/keypath encode --source-lang vi --out key-vi.json "tôi có gì"
# tooicosgif
# leakage: 0.000
.venv/bin/keypath encode --source-lang vi --layout vi_vni --out key-vni.json "tôi có gì"
# to6ico1gi2
# leakage: 0.000
.venv/bin/keypath decode --key key-vni.json to6ico1gi2
# tôi có gì

# Greek: `;` is the tonos, so the ciphertext goes in a heredoc
.venv/bin/keypath encode --source-lang el --out key-el.json "καλημέρα"
# kalhm;era
# leakage: 0.000
.venv/bin/keypath decode --key key-el.json --ciphertext-file - <<'EOF'
kalhm;era
EOF
# καλημέρα
```

Cross-language routes and mixed segments:

```bash
# English message, Chinese-layout ciphertext (translation layer)
.venv/bin/keypath encode --source-lang en --route zh --out k.json "hello there"
# su3cl3s84xu3
# leakage: 0.000

# Spanish source split across three layouts (ja inline selectors + en + zh)
.venv/bin/keypath encode --source-lang es --out k.json \
  --segments '[{"length":7,"route":"ja","selector_mode":"inline"},{"length":9,"route":"en"},{"length":13,"route":"zh"}]' \
  "la luna y el sol de la ciudad"
# sono3gatsu1andthesun2k7s84g4
# leakage: 0.069
```

That one ciphertext carries three layouts at once, and the digits are
layout-local: `3` and `1` are Japanese candidate selectors, while `2`,
`7`, `8` and `4` are Bopomofo symbols and tone marks. The leakage is the
two spaces at the segment boundaries, which ride in the key. `keypath
analyze` prints each segment's candidate-set sizes: the choices the
setter had, an upper bound rather than the solver's work.

## Compact keys (kp1)

A key is a JSON file. Its **kp1** form is the same key on one line:
`kp1.` and then base64url of a compact binary layout with a checksum.
It names the tables edition by the first 6 bytes of its sha256, so it
needs no tables to unpack, and it converts back to the identical JSON
(docs/10 §2.2). `encode --compact` prints it after the leakage line,
`decode` and `trace` take it with `--key-string`, and `keypath key`
converts either way:

```bash
.venv/bin/keypath encode --source-lang zh --compact --out key.json "你好"
# su3cl3
# leakage: 0.000
# kp1.AQEFsjc5NcUAAQAAAAEAAgcABwDcZEA
.venv/bin/keypath decode --key-string kp1.AQEFsjc5NcUAAQAAAAEAAgcABwDcZEA su3cl3
# 你好
.venv/bin/keypath key pack key-cj.json
# kp1.AQEFsjc5NcUDAQgBAwACAgIJAAkAAQECAQkAAQD8wIc
.venv/bin/keypath key unpack kp1.AQEFsjc5NcUDAQgBAwACAgIJAAkAAQECAQkAAQD8wIc --out key-back.json   # writes key-cj.json's JSON again, byte for byte
.venv/bin/keypath decode --key key-back.json tgnoyhvljmso
# welcome home
```

## Hunter's toolkit

Helpers for the *mechanical* steps of a hand solve, in the spirit of
dCode's tools — and still no solver. `lookup` reads one unit on a
layout you name, `type` shows what a guess types on a layout you name,
`layouts` prints the keyboards (or compares two you name), and `trace`
walks a key back step by step:

```bash
.venv/bin/keypath layouts              # every pinned keyboard map; or: layouts zh_daqian
.venv/bin/keypath lookup --layout zh_daqian su3 cl3 --top 4
# su3 · (zh, zh_daqian) · well-formed: yes
#   reading: ㄋㄧˇ / ni3
#   candidates: 32
#   0:你 1:妳 2:尼 3:擬  (+28 more)
#
# cl3 · (zh, zh_daqian) · well-formed: yes
#   reading: ㄏㄠˇ / hao3
#   candidates: 4
#   0:好 1:郝 2:㝀 3:㚼
.venv/bin/keypath lookup --layout zh_pinyin ni3             # the same syllable on Pinyin: 0:你 …
.venv/bin/keypath lookup --layout ja_romaji --gloss kami2   # inline digit: selected candidate marked *
.venv/bin/keypath lookup --layout ko_dubeolsik --top 3 rnr  # 국 (ko), and 0:國 1:局 2:菊 of 58 (zh)
.venv/bin/keypath lookup --layout ru_jcuken ghbdtn          # 0:привет (a bijection: 1 candidate)
.venv/bin/keypath lookup --layout zh_cangjie tgno
# tgno · (zh, zh_cangjie) · well-formed: yes
#   reading: tgno / 廿土弓人
#   candidates: 3
#   0:歡 1:莰 2:羑
.venv/bin/keypath lookup --layout zh_jyutping --top 3 nei5  # 0:你 1:您 2:妳 of 14

# what a guess types, unit by unit: keys, then index / candidates
.venv/bin/keypath type --layout zh_quick 明天
# (zh, zh_quick)
# 明 ab 0/14
# 天 mk 1/60
.venv/bin/keypath type --layout vi_telex "tôi có gì"
# (vi, vi_telex)
# tôi tooi -
# có cos -
# gì gif -

# two keyboards side by side: what each key means on each
.venv/bin/keypath layouts zh_daqian zh_eten   # a line per key (`*` where they differ), ending `41 of 43 keys differ`

# walk a key back, every step and its bits
.venv/bin/keypath trace --key key-cj.json tgnoyhvljmso
# (from the ciphertext and the tables: keys, readings, set sizes; from the key: unit lengths, #indices, hop records, literals)
# segment 1 · (zh, zh_cangjie) · keyed · hops en>zh
#   word 1: welcome
#     en>zh: 歡迎 → #1 of 2 → welcome (1.00 bits)
#     tgno → tgno / 廿土弓人 → #0 of 3 → 歡 (1.58 bits)
#     yhvl → yhvl / 卜竹女中 → #0 of 1 → 迎 (0.00 bits)
#   word 2: home
#     en>zh: 家 → #0 of 6 → home (2.58 bits)
#     jmso → jmso / 十一尸人 → #0 of 1 → 家 (0.00 bits)
# key bits 5.17 = index 5.17 + residual 0
```

`lookup` takes **one unit per chunk, on a layout you name**: it says
whether the chunk is well-formed (or which rule it breaks), its reading
(Chinese: bopomofo / numbered pinyin, a Cangjie or Quick code / its
radicals, or the Jyutping syllable; Japanese: kana; Korean: the Hangul
syllable; Russian, Vietnamese and Greek: the word), the
candidate-set size, and the first N candidates as `rank:candidate`,
where the rank is the `homophone_index` a key would carry. It uses the
same per-unit parse as `keypath analyze`, so the two agree given the same
selector mode. A ja chunk ending in `1`–`9` is read as an inline unit;
pass `--selector-mode inline` for a digitless unit of an inline segment
(a kana-identity unit, which the chunk alone cannot reveal).
`--layout` is required (`keypath lookup su3` is a usage error, exit 2)
because recognizing the layout is the puzzle: lookup never reports which
layouts accept a chunk. `type` also requires `--layout`, `layouts`
compares at most two layouts, both named by you, and `trace` needs the
key. None of them splits a stream, picks a route or judges coherence
(see "Why no solver?" below).

Ciphertext full of shell metacharacters (`;` is ㄤ on Dàqiān) can be
passed to `decode`, `analyze` and `trace` through a file or a quoted
heredoc:

```bash
.venv/bin/keypath encode --source-lang zh --out k.json "上升"
# g;4g/
# leakage: 0.000
.venv/bin/keypath decode --key k.json --ciphertext-file - <<'EOF'
g;4g/
EOF
# 上升
```

## The public site

<https://tz-ray.github.io/keypath/> is KeyPath in the browser: a static
page whose own JavaScript engine encodes, decodes and draws the walk,
with no server and no third-party requests. It is the public browser
engine; this Python package is the reference implementation, and the
site's parity tests check that the page prints exactly what it prints. The site has:

- **a playground** that types a message on any of the fifteen
  keyboards (the Japanese ones from English) and shows its key, as
  JSON and as a kp1 line;
- **Walk one back**, which decodes a ciphertext with a key (either
  form) and animates the walk;
- **`#walk` links**: a link whose fragment carries a ciphertext and its
  kp1 key, so whoever opens it sees that walk decoded (anyone with the
  link can read the message);
- **a workbench** for hand solving, on a keyboard the visitor names
  (every layout but the two Japanese ones): its lookup and type print
  what `keypath lookup` and `keypath type` print, and it never guesses
  the keyboard or the unit boundaries;
- **the twelve challenges**, with the hints of 07–12 revealed one per
  click, and keyboard pictures for every layout.

## How it works

Every layer is a **lossy public transform**; the **key stores the
minimal residual context to invert it** (the "residual ladder": an index
into a canonically ordered candidate set → a patch against a pinned
deterministic mock translator, in the experimental free-translation mode
that no shipped puzzle uses → a verbatim literal). The layers:

1. **Keystroke** — a unit is the QWERTY keystrokes that produce it under
   a declared IME layout; digit semantics are layout-local.
2. **Homophone** — a reading (or a Cangjie or Quick code) maps to an
   ordered candidate set (ㄋㄧˇ → 你/妳/尼/擬/…); the key's index picks
   one.
3. **Segmentation** — the split of the delimiter-free stream is itself
   keyed information.
4. **Translation** — segments may route through another language via
   pinned lexicons (zh↔en, ja↔en, es↔en, ko↔en, ru↔en, el↔en; English
   is the pivot).
   A hop takes only a word whose dictionary gloss is exactly the English
   word, and the lexicons gloss verbs and adjectives as "to go" or "to
   be good", so those mostly do not translate: `go` has no Chinese
   translation, and 가다, 하다 and 좋다 have no English one. Such words ride as
   verbatim literals (tier 3, counted in leakage); nouns mostly translate.
   A hop is a **single-word dictionary lookup**, not a translation: the
   intermediate text is a gloss chain, and the first exact gloss can be
   an odd pick (`fish` → 鱻, a rare literary form, before 魚; `gato` →
   `jack` on es→en). A setter checks every routed word with `keypath
   lookup --gloss` (docs/08, "The dictionaries' quirks").

Decoding is a deterministic walk back:
`decode(encode(P, K), K) == P` exactly (after documented normalization),
guaranteed by construction — the test suite's sacred invariant.

The encoder prints **key leakage** — the fraction of the message living
in the key itself (tiers 2–3). 0.0 = fully index-encoded; shipped
challenges stay under 0.05.

**What the key is for.** It is not a secret. It records every choice
the encoder made (unit boundaries, candidate and hop indices), so that
decoding is exact. For a puzzle it is the setter's proof of a unique
answer and the site's walk-back, published with the solution. In a
`#walk` link it travels with the ciphertext. The solver's work is to
rebuild those choices by hand. [`docs/key-format.md`](docs/key-format.md)
explains every field on one page.

## Try the sample challenges

Twelve challenges, a difficulty ladder from entry level to expert:
pack I (01–06, v2.0) on the keyboards of v2.0, and pack II (07–12,
v2.6) on the keyboards added since, ending in a meta.

- [`puzzles/challenge-01/`](puzzles/challenge-01/) — `su3cl3` and a
  keyboard-shaped hint. Entry level.
- [`puzzles/challenge-02/`](puzzles/challenge-02/) — *dos teclados, un
  mensaje.* Two layouts, digit polysemy, a translation layer. A step up.
- [`puzzles/challenge-03/`](puzzles/challenge-03/) — *The Key Right of
  the Space Bar.* One keyboard, one line of chat. Easy.
- [`puzzles/challenge-04/`](puzzles/challenge-04/) — *Mother Tongue.* A
  postcard on two keyboards; one word went home. Medium.
- [`puzzles/challenge-05/`](puzzles/challenge-05/) — *A Friend from
  Afar.* A famous line on three keyboards; one word travelled. Hard.
- [`puzzles/challenge-06/`](puzzles/challenge-06/) — *Each in Its Own
  Way.* The capstone: one sentence on four keyboards. Expert.
- [`puzzles/challenge-07/`](puzzles/challenge-07/) — *Every Key a
  Shape.* Seven characters on a keyboard whose keys are shapes. Easy.
- [`puzzles/challenge-08/`](puzzles/challenge-08/) — *A Question from
  Hanoi.* One sentence on one keyboard, and not every syllable of it
  Vietnamese. Medium.
- [`puzzles/challenge-09/`](puzzles/challenge-09/) — *One Handover.* A
  line from a hillside town, on #1's keyboard and its twin. Medium.
- [`puzzles/challenge-10/`](puzzles/challenge-10/) — *Metal and
  Orchids.* A classical couplet on #7's keyboard, its second line typed
  in a hurry. Hard.
- [`puzzles/challenge-11/`](puzzles/challenge-11/) — *Digits, Three
  Ways.* An English message through Greek, then three keyboards on which
  a digit means three different things. Expert.
- [`puzzles/challenge-12/`](puzzles/challenge-12/) — *The Key You
  Carried.* The meta: a line that came without a key, whose key the
  answers of #7 to #11 carry. Meta.

Each ships its ciphertext, the author's key, and a spoiler
`solve-path.md` documenting the intended human solve (recognition →
layout inversion → candidates → coherence) with a fairness checklist;
03–12 also record a playtest by an AI-agent solver of the same model
family as the setter (03–06 with the reference tools, tables and cipher
docs; 07–12 with only the public site's engine, behind a small
command-line wrapper, and the published solutions of the earlier
challenges), and 07–12 ship `hints.json`, three hints the public site
reveals one per click. The difficulty labels are the setter's intent
and are **uncalibrated**: no human has playtested the pack, and the
agent solvers already knew the method and read the languages. They
solved most of 07–12 at the first answer with no hint. See
[`puzzles/README.md`](puzzles/README.md) for the pack's errata and
calibration notes.

**Offline demo:** open [`demo/index.html`](demo/index.html) in any
browser — paste ciphertext + key (or load one of challenges 01–06) and
decode; it decodes challenges 01–06, and stays frozen at those six
(docs/10 §1.6). Fully self-contained, no network: it embeds only the
table entries those challenges need, and refuses (never misreads) a key
that needs more. The public site decodes all twelve.

## Reproducibility

All linguistic tables are committed under [`tables/`](tables/) with
provenance and checksums in [`tables/VERSIONS.md`](tables/VERSIONS.md)
(libchewing-data, CC-CEDICT, SKK-JISYO, JMdict, FreeDict spa-eng,
rus-eng and ell-eng, libhangul hanja.txt, kengdic, Unihan, wordfreq —
all pinned to commits/releases/dated snapshots). Every key embeds
`tables_sha256`
— the hash of `VERSIONS.md`, which in turn carries the sha256 of every
table file — and the decoder accepts a key only if that hash names a
known edition (the current `VERSIONS.md` or a frozen
`tables/editions/v<major>.<minor>.md`) whose every table still matches:
the book-cipher "same edition of the book" requirement, made mechanical.

Tables are append-only: a table listed in any edition never changes
again, so every key ever shipped keeps decoding (a frozen corpus of
v1.0 keys under `tests/golden/keys-v1.0/` proves it on every test run).
`scripts/fetch_raw.py` re-downloads the pinned raw sources;
`scripts/build_tables.py` with no arguments is a **verify mode** that
rebuilds each committed table in a temp dir and checks it against its
recorded sha256 (CC-CEDICT publishes only a rolling daily snapshot, so
that one is pinned by its committed checksum), and with an explicit
target it only ever *adds* new tables — it refuses to overwrite a frozen
one (v1.2 added `zh_pinyin.tsv`, derived from the committed
`zh_chars.tsv` by the spelling rules of docs/07 §5 and cross-checked
against the pinned CC-CEDICT snapshot). Encode/decode/tests run fully
offline. CC-CEDICT's pinned snapshot can no longer be
fetched, so its raw file is the one input you cannot download again; the
committed `tables/zh_en_cedict.tsv` is the table to use.

## Developing

- The full suite (`pytest -q`) takes about 9–15 minutes; target a file
  while working. About 70 tests skip where their inputs are missing: the
  raw downloads (`tables/raw/`, gitignored; `scripts/fetch_raw.py`), the
  optional `wordfreq` package, `node` (the offline demo's tests), and a
  clone of the public site next to this one (`../keypath-site`, or set
  `KEYPATH_SITE`), whose fixtures the parity tests read. CI checks out
  the public site, so those tests run there too.
- `KEYPATH_TABLES=DIR` points the package at another tables root (the
  builder's tests use it).
- An offline install needs the build backend already present: `pip
  install --no-index --no-build-isolation -e .`.
- The specs are docs/06 (v1.0), docs/07 (v1.1–v2.0) and docs/10
  (v2.1–v3.0). Where they conflict, docs/06 decides for v1.0 keys and
  docs/10 decides over docs/07.
- Tables, shipped keys and golden files are append-only: if a golden test
  fails, the code is wrong, not the golden file.

## Design & analysis

- [`docs/01-cipher-spec.md`](docs/01-cipher-spec.md) — the model
- [`docs/06-build-spec.md`](docs/06-build-spec.md) — normative tables,
  grammar, key schema, test vectors (v1.0)
- [`docs/07-extensions-spec.md`](docs/07-extensions-spec.md) — normative
  for v1.1 → v2.0: editions, the new layouts and languages, the puzzle
  pack
- [`docs/10-v3-spec.md`](docs/10-v3-spec.md) — normative for v2.1 →
  v3.0: the shape, ETen, Jyutping, kana, Vietnamese and Greek keyboards,
  kp1, `trace`, `type`, the public site and the second pack
- [`docs/03-design-notes.md`](docs/03-design-notes.md) — puzzle-design
  rationale, fairness rules, the honest security positioning
- [`docs/08-puzzle-setting-guide.md`](docs/08-puzzle-setting-guide.md) —
  setting a fair puzzle with the tools, with the shipped challenges as
  worked examples
- [`docs/09-analysis.md`](docs/09-analysis.md) — the ambiguity each
  layout and translation hop adds, measured from the tables: candidate-set
  sizes, how often keys pick rank 0, key size in bits, and where the
  ambiguity lives (key against unit boundaries, kp1 size, telltales)
- [`docs/key-format.md`](docs/key-format.md) — the key, field by field,
  for humans
- [`docs/catalog-entry.md`](docs/catalog-entry.md) — catalog-style entry

**Why no solver?** A design choice, not a hardness claim. Once the
layout is known, a native segment is an ordinary input-method
conversion problem: a phrase-frequency pass over the public tables,
which is what any Zhuyin IME does, reads most of a plain Dàqiān
sentence without the key. What a KeyPath puzzle asks of a solver is
*recognition* (which keyboards, where the segments start, which
dictionary hops) and then a hand solve, and the hand solve is the
product. So the project ships no solver, as most puzzle ciphers don't.
`keypath analyze` counts the setter's choices (how many candidates
each unit had): an upper bound on the key, not a measure of the
solver's work (docs/09 §8).

## License notes

Code and the authored keyboard-layout tables: MIT ([`LICENSE`](LICENSE)). The
MIT license does not cover the dictionary data: if you redistribute the
tables, their own licenses apply. The
other data tables derive from libchewing-data (LGPL-2.1-or-later),
CC-CEDICT (CC BY-SA 4.0), SKK-JISYO.L (GPL-2.0-or-later), JMdict via
jmdict-simplified (CC BY-SA 4.0), FreeDict spa-eng (GPL-2.0-or-later),
libhangul hanja.txt (BSD-3-Clause), kengdic (LGPL-2.0-or-later),
FreeDict rus-eng (CC BY-SA 3.0), Unihan (Unicode License V3) and FreeDict
ell-eng (CC BY-SA 3.0), with wordfreq frequency data (CC BY-SA 4.0) — see
`tables/LICENSES.md` for each table's license (it quotes the Unicode
License V3 notice) and `tables/VERSIONS.md` for exact provenance.
