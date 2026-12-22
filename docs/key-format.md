# The KeyPath key, for humans

This page explains the key on one page. It is a summary, not a spec.
The normative text is spread across three specs: docs/06 §6 (schema
1.0), docs/07 §2 (format 1.1) and docs/10 §2 (kp1). Where this page
and they differ, they win.

## What the key is for

The key is **not a secret** in the cryptographic sense. A KeyPath
ciphertext is the keystrokes; the key records every choice the encoder
made on the way, so that decoding is exact and needs no judgement:

- **puzzles:** the key is the setter's proof that the answer is unique
  and the site's walk-back. It is a spoiler, published with the
  solution;
- **sharing:** a `#walk` link carries the ciphertext and the key
  together so a reader can watch the keystrokes turn back into text.

A solver's job is to rebuild the key's choices by hand: which layout,
where the units start, which candidate.

## A small key

`keypath encode --source-lang zh --out k.json "你好"` prints `su3cl3`
and writes:

```json
{
  "keypath": "1.1",
  "tables_sha256": "05b2373935c571bb838d6791d13dd567ca3fe2553ea42634daed5afa19379bd2",
  "source_language": "zh",
  "segments": [
    {
      "language": "zh",
      "layout": "zh_daqian",
      "route": ["homophone:zh", "keystroke:zh_daqian"],
      "selector_mode": "keyed",
      "words": [
        {"units": [{"len": 3, "homophone_index": 0},
                   {"len": 3, "homophone_index": 0}]}
      ]
    }
  ]
}
```

## The fields

| field | meaning |
|---|---|
| `keypath` | the key **schema** version, `"1.0"` or `"1.1"`. It is not the package version: KeyPath 3.0 still writes format 1.1, which is why `keypath analyze` prints `keypath 1.1`. A 1.0 key may name only the v1.0 languages and layouts. |
| `tables_sha256` | the **edition**: the sha256 of the `tables/VERSIONS.md` the key was made with. Decode refuses a key whose edition it does not have. Editions are frozen (`tables/editions/`), so old keys keep decoding. |
| `source_language` | the language of the plaintext, and of the decoded result. |
| `segments` | the ciphertext is the segments' keystrokes concatenated, with no separator. Each segment has one keyboard. |
| `segments[].language` / `layout` | what this segment was typed on (`keypath layouts` lists them). |
| `segments[].route` | the steps from plaintext to keystrokes, in encode order: zero or more `translate:a>b` hops, then the layout's own steps, e.g. `homophone:zh`, `keystroke:zh_daqian`. Decode walks it backwards. |
| `segments[].selector_mode` | `keyed`: candidate choices are in the key. `inline`: on Japanese romaji only, a digit in the ciphertext picks the candidate. |
| `segments[].hint` | optional free text for the solver. |
| `segments[].words[]` | one entry per word, in order. |
| `words[].units[]` | one entry per typed unit (a syllable, a Cangjie code, a kana run…). `len` is how many ciphertext characters it takes: **the boundary information**, which the ciphertext itself does not carry. `homophone_index` is the chosen candidate's position (from 0) in the unit's candidate list, on layouts that have candidates. |
| `words[].translation` / `translations[]` | on a route with hops, the choice at each hop: `{"tier": 1, "index": n}` picks the n-th word of the hop's ordered list. |
| `words[].literal` | `{"tier": 3, "text": …}`: the word is stored in the key verbatim, because no table could encode it. |

## The residual ladder

Every choice the tables cannot fix is one of three tiers:

1. **index:** a position in a pinned, ordered candidate list. This is
   the normal case.
2. **patch:** in the experimental free-translation mode only (Chinese
   on Dàqiān), a diff against the pinned mock translator's output.
3. **literal:** the text itself, in the key.

**Leakage** is the share of the plaintext's characters that sit in
tiers 2 and 3. A key with leakage 1.0 *is* the message. Shipped
puzzles stay under 0.05. Encode prints it every time.

## kp1, the same key on one line

`keypath key pack k.json` prints `kp1.AQEFsjc5NcUAAQAAAAEAAgcABwDcZEA`.
That is the same key in a compact binary layout, base64url-encoded, with
a checksum. It names the edition by the first 6 bytes of
`tables_sha256`, and `keypath key unpack` restores the identical JSON.
`decode` and `trace` take it via `--key-string`. Some keys have no kp1
form (docs/10 §2.2 lists the cases), and `pack` says so.

## What decoding does

For each segment, decode takes the next Σ`len` characters of the
ciphertext, cuts them into units by `len`, turns each unit's keystrokes
into a reading on the segment's layout, and picks candidate
`homophone_index`. It then walks the translation hops backwards to the
source language. A key that doesn't fit is refused: wrong edition,
leftover ciphertext, an index past the end of a list, a unit outside
the layout's alphabet. Decode never guesses. `keypath trace` prints
every one of these steps.
