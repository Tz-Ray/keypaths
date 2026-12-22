# 03 — Design Notes (puzzle-design rationale)

Why this is a *puzzle* cipher, how to make it fair and fun, and why security metrics don't apply.

## 1. The right rubric

Puzzle ciphers (Cicada 3301, ARGs, geocaching, CTF crypto) are judged on:

- **Recognition difficulty** — how cleverly hidden is *which* method is in play. This is the real challenge; solvers spend most effort on identification, not on breaking a known cipher.
- **Fairness / solvability** — a good puzzle *can* be solved by the intended path. Unsolvable-by-anyone is a bug, not a feature.
- **Elegance / memorability** — the "aha" moment.

Security-against-a-resourced-attacker is **not** on this list. So the entire earlier security analysis (key entropy, unicity distance) is simply the wrong lens here, and this project does not claim security.

## 2. Why this cipher fits the puzzle world well

- **The keystroke layer is a natural recognition gate.** `su3` reads as gibberish Latin until the solver realizes it's Bopomofo input. That "wait, it's *keystrokes*" flip is exactly the kind of step these puzzles are built around.
- **Layered misdirection.** Mixing layouts/scripts per segment gives the multi-stage structure the genre loves.
- **Culturally/linguistically flavored.** Distinctive from the usual Caesar/Base64/binary fare.

## 2b. The unifying design principle (v2)

Every layer — keystroke, homophone, segmentation, and now translation —
is a **lossy public transform whose exact inverse requires context**,
and the key stores the minimal residual context to invert it (index →
patch → literal; the "residual ladder", see `01` §5 and `06` §6).
Information loss without the key is the *design*, not a defect. The
honest self-check this enables is the **key-leakage metric**: what
fraction of the message lives in the key itself. Near 0 = elegant;
near 1 = degenerate (the ciphertext is decoration). Shipped puzzles must
report and minimize it — this is the kind of both-sides analysis that
makes the project credible.

## 3. Where the "key" lives in a puzzle (vs. a cipher)

In a real cipher the key is a withheld secret. In a *puzzle*, you choose how much to withhold:

- **Coherence-resolved:** no explicit key; the solver picks readings that form a sensible message (the homophone ambiguity resolves by context). Easiest to set, most common in puzzles.
- **Hint-gated:** provide a crib, an image, or a clue that reveals the layout or the selection rule.
- **Embedded key:** hide the selection rule elsewhere in the puzzle chain (very ARG-like).

Pick per challenge based on desired difficulty.

## 4. Why there is NO solver (and why that's correct)

> **Erratum (2026-10-01, outside review).** The first bullet and the
> design remark below overstate the case. The Beale analogy is
> backwards: Beale No. 1/3 resist because their key text is unknown,
> while KeyPath's tables (the "book") are public. Once a segment's
> layout is known, an IME-style phrase-frequency conversion over the
> tables reads most of a plain Dàqiān sentence without the key (a
> 50-line script read 108 of 121 characters of 15 fresh sentences).
> What resists automation is recognition (which layouts, where segments
> start, which hops). The project ships no solver by design (the
> tradition and fairness bullets stand), not because one is infeasible.
> The README, docs/09 §8 and the catalog entry say so.

- **A brute-force solver is trivial to describe but compute-infeasible to run** — the path space across layouts × candidates × segmentations is astronomical, so walking it is not viable. This is the same reason **book ciphers have no general solver** and why Beale No. 1 and No. 3 remain unsolved after ~140 years: with no crib and no known key-object, there's no shortcut.
- **The tradition doesn't ship solvers.** Cipher catalog entries (dCode et al.) provide encode/decode; solving is the human hunter's job, aided by *recognition*, not automation.
- **Therefore:** the deliverable is spec + encoder + decoder + a fair sample challenge with an intended human solve path. A solver is explicitly out of scope. Noting *why* (compute-infeasible, tradition, fairness) in the writeup is a strength — it shows you understand the cipher from both sides.

> Design remark to include in the writeup: "An automated solver is intentionally omitted. Brute-forcing the transformation path is compute-infeasible (the same property that leaves book ciphers like Beale No. 1/3 unsolved); the cipher is instead designed to be *recognized and hand-solved* via its intended path, which is the norm for puzzle ciphers."

## 5. Fairness checklist (so puzzles are solvable, not just obscure)

- Is the keystroke layer *recognizable* (valid IME sequences, not arbitrary)? 
- Does at least one coherent decoding exist and stand out enough to confirm a solve?
- Are the tables you used public/derivable, so a solver can reproduce them?
- Is the difficulty tuned (hints, length, single vs. mixed layout) to the intended audience?

## 6. Honest positioning (protects you in interviews)

- Say: "a novel **puzzle cipher** exploring IME-keystroke and cross-linguistic ambiguity, with encoder/decoder tooling and a solvable sample challenge."
- Don't say: "a new **secure** encryption scheme." (That invites the 'don't roll your own crypto' critique and misrepresents the artifact.)
- If asked about security, the strong answer is: "It's not meant to be secure — it's a puzzle cipher; under analysis it reduces to book-cipher-class structure, which is exactly why it's solvable-by-design rather than a one-way mess." That answer demonstrates real cipher literacy.
