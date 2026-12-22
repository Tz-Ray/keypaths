# 01 — Cipher Specification

> **Historical (v1.0 model, written before the build).** The model
> still holds; the lists and examples are v1.0's (three lexicons, four
> layouts; today's candidate order for ㄋㄧˇ is 你/妳/尼/擬). For the
> current system see the README, `docs/key-format.md` and docs/10.
> "Public" tables mean published by the project, in `tables/` and
> through the public site.

The cipher, defined precisely enough to reimplement. Working name
**KeyPath**. (Exact tables, grammar, key schema and test vectors live in
`06-build-spec.md`, which is normative; this file is the model.)

## 1. Concept

Every layer of the cipher is a **lossy public transform**; the **key
stores the minimal residual context needed to invert it exactly**. A
reading like *nǐ* is lossy (dozens of candidate characters) — a small
index restores it. A translation is lossy (paraphrase on the way back) —
a patch or literal restores it. One principle, applied at every layer.

The public language data — keyboard layouts, phonetic readings,
bilingual lexicons, segmentation dictionaries — defines an enormous
implicit **directed multigraph**. It is layered graphs, not trees: a
reading has many character children, a character can have many reading
parents, a word has many translations and vice versa. Encoding a message
means finding a **walk** through this graph from the plaintext to a
string of raw IME keystrokes; the ciphertext is that keystroke stream,
and the key is the recorded route — every branch choice taken.
Decoding is the deterministic walk back.

The signature move remains the keystroke layer: `su3` looks like
gibberish Latin until the solver recognizes it as Bopomofo input for
ㄋㄧˇ = *nǐ* = 你.

## 2. The layers (each a recognition gate for the solver)

1. **Keystroke layer.** A unit is represented by the QWERTY keystrokes
   that produce it under a specified IME layout. **Keystroke semantics
   are layout-local:** on the Bopomofo Dàqiān layout digits 1/2/5/8/9/0
   are phonetic symbols and 6/3/4/7 are tone marks; on the Spanish
   layout a digit after a letter selects an accent variant (`o4` = ö);
   on the Japanese layout a digit can be an inline candidate selector.
   The same ciphertext characters mean different things per segment —
   deliberate misdirection.
2. **Homophone / candidate layer.** A phonetic reading maps to an
   ordered candidate set (ㄋㄧˇ → 你/妳/泥/擬/…; kana → kanji words).
   The key's index fixes the choice.
3. **Segmentation layer (optional).** In the delimiter-free stream, the
   split into units/words is itself keyed information.
4. **Translation layer.** A segment may route through another language
   via pinned bilingual lexicons (zh↔en, ja↔en, es↔en; English is the
   pivot). Free-form translation is supported through the residual
   ladder (§5): the key carries whatever context exact inversion needs.
5. **Cross-language mixing.** Each segment declares its own language and
   layout; one ciphertext can interleave Japanese, English, Chinese and
   Spanish segments. The final decoded message is always in the source
   language recorded in the key.

## 3. Roles

- **Graph / tables (PUBLIC):** layout maps, reading tables, ordered
  candidate indices, lexicons, segmentation dictionary — published,
  pinned, checksummed. Recognition of *which* tables are in play is the
  puzzle. (Not Kerckhoffs' principle: the method itself is what the
  solver must recognize; see docs/09 §8.)
- **Key (per-message, English/JSON):** the route — segment order and
  language/layout, unit lengths (all boundary information; the stream
  itself has no delimiters), and the choice at every branch (index,
  patch, or literal — see §5).
- **Ciphertext:** the concatenated keystroke stream, alphabet
  `a-z 0-9 , . ; / -`, no delimiters.

## 4. Encode / decode

```
encode(P, options) -> (C, K):
  normalize P; record source_language in K
  segment P into language-tagged segments (options or heuristics)
  for each segment:
    walk plaintext-side -> ciphertext-side:
      [translate]  word -> target-language candidates; record residual
      [homophone]  choose character/word for each reading; record index
      [keystroke]  reading -> keystrokes (deterministic per layout)
    record unit lengths, layout, route in K
  C = concatenation of all keystrokes

decode(C, K) -> P:
  verify K.tables_sha256 against local tables
  split C by K's unit lengths, segment by segment
  for each segment, walk the route in reverse:
    [keystroke]  keystrokes -> reading (deterministic inverse)
    [homophone]  ordered candidates; K's index selects
    [translate]  reverse lexicon / mock-engine + patch / literal
  reassemble in source_language; un-normalize per K
```

Decode is deterministic and exact: `decode(encode(P,K),K) == P` after
the documented normalization — the invariant the entire test suite
enforces, guaranteed by construction via the residual ladder.

## 5. The residual ladder (what a "choice" is)

Every lossy edge records exactly one of:

- **Tier 1 — index** into the pinned, canonically ordered candidate set
  (ordering rules in `06` §5). The normal case; leaks ~nothing.
- **Tier 2 — patch** against the deterministic pinned mock translation
  engine's back-translation (free-translation edges only).
- **Tier 3 — literal**: the key stores the text verbatim. Universal
  fallback (out-of-vocabulary input); makes correctness unconditional.

The encoder reports **key leakage** — the fraction of plaintext that
lives in tiers 2–3 — so a puzzle setter can see how close a key is to
degenerately containing the message.

## 6. Solve intent (without key — for the human hunter)

Unchanged in spirit from the original design: (1) recognize that the
Latin-looking stream is IME keystrokes; (2) identify the layout(s),
now per segment; (3) invert to readings; (4) resolve candidates by
linguistic coherence — possibly across languages. Fairness rules and
the no-solver rationale are in `03-design-notes.md`.

## 7. Parameters / difficulty knobs

Single vs. mixed languages per message; keyed vs. inline candidate
selectors (ja); homophone obscurity; segmentation on/off; hint/crib
provided or not; message length; leakage budget.

## 8. Build order

M1 core+Chinese → M2 sample challenge → M3 English+translation →
M4 Japanese+Spanish+mixing → M5 segmentation → M6 polish. Criteria in
`06` §10.
