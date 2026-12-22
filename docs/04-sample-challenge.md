# 04 — Sample Challenge + Intended Solve Path

The worked example. Vectors below are verified (see `06` §9) and become
the M2 golden triple.

## The challenge (what a solver receives)

> A short "gibberish" Latin string with a subtle hint pointing at a
> keyboard/Taiwan theme — e.g. an image of a Taiwanese keyboard, or the
> flavor text "type it like a local."

Ciphertext (nospace grammar):
```
su3cl3
```

## Intended solve path (human)

**Step 1 — Recognition.** The mix of letters with interior digits looks
un-wordlike but structured. The hint nudges toward a Taiwan/keyboard
reading → **Bopomofo (Zhuyin) input, Dàqiān layout.** (Note: on this
layout digits are *not* simply tones — 1/2/5/8/9/0 are phonetic symbols;
6/3/4/7 are the tone marks; tone 1 is silent. The solver who assumes
"digits = tones 1–5" hits a wall, which is itself a clue that the layout
must be looked up — the tables are public, in `tables/` and through the
site's workbench and keyboard pictures.)

**Step 2 — Layout inversion (keystroke layer).**
`s`→ㄋ, `u`→ㄧ, `3`→ˇ ⇒ ㄋㄧˇ = *nǐ*; `c`→ㄏ, `l`→ㄠ, `3`→ˇ ⇒ ㄏㄠˇ =
*hǎo*. The tone characters terminate syllables, so even without spaces
the stream splits naturally here.

**Step 3 — Candidate generation (homophone layer).** *nǐ* → {你, 妳,
尼, 擬, …} (32 candidates in the full table); *hǎo* → {好, 郝, …} (4
candidates). `keypath lookup --layout zh_daqian su3 cl3` lists them in
canonical order.

**Step 4 — Coherence resolution.** Only one combination reads as a
sensible message: **你好 ("hello").** Ambiguity collapses by context —
the intended "aha."

**Step 5 — Confirm.** Clean, meaningful phrase → solve confirmed.

## What made it fair

- Valid, recognizable IME sequences (not arbitrary symbol soup).
- A hint gated the recognition step.
- One coherent decoding stands out.
- The tables are public/derivable, so the inversion is reproducible.

## Difficulty variants (same cipher, harder puzzles)

- **Remove the hint** → cold recognition.
- **Mix layouts** → e.g. a Spanish `es_accent` segment beside a Bopomofo
  one; `o4` = ö in one and ㄟˋ in the other, so digit polysemy defeats
  pattern-matching (this is challenge #2's trick).
- **Tone-1 boundaries** → syllables ending in tone 1 have no terminator
  character, so segmentation itself becomes part of the puzzle.
- **Inline vs. keyed selectors (ja)** → an inline digit publicly picks
  the kanji candidate (easier, authentic IME-transcript flavor); keyed
  mode hides it.
- **Route through translation** → the coherent reading is in a
  different language than the ciphertext suggests.

## Author's key (golden test)

Store the (ciphertext, key, plaintext) triple under `puzzles/` and lock
it with a golden test so the sample can never silently break when
tables update. For `su3cl3`: unit lengths `[3,3]`, homophone indices
selecting 你 and 好 per the canonical frequency ordering (`06` §5.1).

## Note on the walkthrough

This doubles as the published "intended solve path" — the artifact that
lets others *set* puzzles with the cipher and verify their own are
solvable. Writeup + encoder/decoder is what "adding one to the book"
concretely means.
