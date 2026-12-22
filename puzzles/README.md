# The KeyPath challenges

Twelve challenges in two packs: pack I (01–06, set for KeyPath 2.0)
and pack II (07–12, set for 2.6, ending in the meta, #12). The
puzzle folders are frozen as they were released: their keys are golden
files, and their texts are what the playtests saw. This page holds the
notes that came later.

> **Spoilers.** Every `plaintext.txt`, `key.json` and `solve-path.md`
> below gives an answer away, and so does `answer-variants.json` here.
> Solvers should start at each folder's `README.md`, or on the public
> site (https://tz-ray.github.io/keypath/), which checks answers
> without showing them.

| # | title | label |
|---|---|---|
| 01 | (untitled; `su3cl3`) | entry level |
| 02 | (untitled; *dos teclados, un mensaje*) | a step up |
| 03 | The Key Right of the Space Bar | Easy |
| 04 | Mother Tongue | Medium |
| 05 | A Friend from Afar | Hard |
| 06 | Each in Its Own Way | Expert |
| 07 | Every Key a Shape | Easy |
| 08 | A Question from Hanoi | Medium |
| 09 | One Handover | Medium |
| 10 | Metal and Orchids | Hard |
| 11 | Digits, Three Ways | Expert |
| 12 | The Key You Carried | Meta |

## Where a solver finds the tables

The challenge READMEs say "All tables are public: `tables/` in this
repository" and point at `keypath layouts`. The public site is the other
way in. Its workbench looks up the candidates for any chunk and types any
text on every keyboard the packs use. Its keyboard pictures match
`keypath layouts`, and its `VERSIONS.md` names every table and source.
The site shows each card's text in the form solvers should read.

## Answers

Answers ignore spaces, punctuation and capitals. On the site, a Han
answer may be written in Traditional or Simplified characters, and
#11's number may be written as a digit (`answer-variants.json` lists the
accepted alternate forms; the site stores only their hashes). An answer
that is right except for its accents (#2, #8) is accepted with a note.

The READMEs of 03–12 say "the message is written in one language".
That is loose for #8, whose card says not every syllable is
Vietnamese: its borrowed English phrase is part of the answer, kept as
it was typed.

## Calibration

The labels are the setter's intent, **not measurements**. Every
playtest solver was an AI agent of the same model family as the setter:
- pack I's solvers had the reference CLI, the tables and the cipher docs;
- pack II's had the site's engine and the solutions of the earlier
  challenges.

They read Chinese, Korean, Russian, Vietnamese and Greek, and knew the
method. Under those conditions:
- 07, 08, 10, 11 and 12 fell at the first answer with no hint;
- 09 was the hardest of pack II;
- 04 and 05 played about one step easier than labelled.

01 and 02 have no playtest, and no human has playtested either pack.
A solver who does not read the languages, or who must first recognise
the method, will find every challenge harder than its label.

## Errata in the frozen solve paths

The pack I solve paths describe KeyPath 2.0. Later keyboards made some
of their statements false, e.g. 04's "four of the seven layouts have a
`2`". docs/08 §1 ("Erratum: the solve paths describe v2.0") lists each
one with its correction. The intended solves themselves still hold:
every key still decodes, and the tests check each one.

06's playtest was not blind (a commit message had named its layouts,
and its solve path says so). It has not been re-run.
