# Frozen v1.0 key corpus (docs/07 §1.2)

**Append-only golden. Never regenerate, never edit.** If a test against
these files fails, the code is wrong, not the files.

## Provenance

- Minted on 2026-09-22 by `scripts/freeze_v1_corpus.py` at commit
  `a79379aed029bdaf6b781f5105a4a4de3acf5015`, whose `keypath/` is
  byte-identical to tag `v1.0` (commit
  `216a21f9b98218e04da65723bc3a50b1ab05582b`): only docs had changed
  since the tag. No M7 code change preceded the mint.
- Tables edition: `tables/VERSIONS.md` sha256
  `2e8c5305ac52868917e1f7b48fc0aae20e2f23a4828eda4945ce8230dd260995`
  (the v1.0 edition).
- Python 3.11.15. The generator is deterministic: re-minting in memory
  gives byte-identical files under different `PYTHONHASHSEED`s.
- File hashes (also pinned in `tests/test_frozen_v1.py`):
  - `corpus.json` sha256
    `a38f870a81f329b57139cd129765efe20af23b715a85b78160f78efd638c7fe6`
  - `derived-order.json` sha256
    `81365ead4ab520c6f97f2fe6fc251a03bc8fb4e048752eb319c9ea5c6cc2bb45`

The generator refuses to run when `keypath/` differs from `v1.0` or the
tables are not the v1.0 edition. It also refuses to overwrite these files.
To re-verify the mint, check out the commit that added this directory
(its `keypath/` is still v1.0) and run
`.venv/bin/python scripts/freeze_v1_corpus.py --check`. It must print
`identical`.

## `corpus.json`

`{"_comment", "provenance", "cases": [...]}`. There are 100 cases. Each case
has these fields:

| field | meaning |
|---|---|
| `id`, `description` | what the case is for |
| `exercises` | tags: hand-written ones plus ones computed from the key and trace (`route:…`, `nonzero:<edge>`, `tie:<edge>`, `tier2-mockmt-1`, `tier3-literal`, `ja-kana-identity`, `inline-selector-nonzero`, `multi-segment`, …) |
| `plaintext` | already normalized (docs/06 §5.5), so decode must return it byte-for-byte |
| `source_language`, `encode_kwargs` | `encode(plaintext, source_language=…, **encode_kwargs)` minted the case |
| `ciphertext`, `key` | the minted pair (`keypath` `"1.0"`, v1.0 `tables_sha256`) |
| `leakage` | the encoder's leakage metric at mint time |
| `choices` | every keyed choice the decoder makes, in order: `edge`, `at` (the value looked up), `index`, `of` (candidate-set size), `chosen`, and `tie` (`"last"`/`"member"` when the chosen candidate shares the edge's canonical sort key with a neighbour, so only the tie-break places it) |
| `summary` | counts: units, keyed/non-zero/tie choices, max index, literal chars, kana-identity and inline-selector units |

Coverage: every v1.0 path. That means zh greedy, lattice, explicit
`zh_words` and explicit `readings` (heteronyms 好 長 行 重 樂), tone-1
boundaries, sandhi fallback, zh_phrases reading ties, every Dàqiān key,
ja keyed and inline (kana identity, a reading fallback, digits 2–9, and
the inline→literal fallback), every ja_romaji row, en, es (every
es_accent row), all six direct hops and all six English pivots, tier-2
`mockmt-1`, tier-3 literals (leading, middle and trailing), empty
plaintexts, hints, zero-length segments, and multi-segment messages (the
README 3-segment example, a challenge-02-like message, the docs/06 §9
class). The generator found the frequency-tie groups itself: zh
homophone lists, and the `candidates_by_en` lists of cedict, es_en and
jmdict that the zh>en, es>en and ja>en hops index into. The chosen
candidates are last members of tie groups. A rank-0-only corpus would
not notice a candidate reordering.

A key under `tests/golden/` must decode byte-identically forever. The
keys in this directory are the `key` fields of `corpus.json`'s cases. The
key sits next to its ciphertext and plaintext.

## `derived-order.json`

This file holds the sha256 and size of the canonical serialization of
each candidate map the v1.0 loaders derive from the v1.0 tables:

- `zh_chars.*`, `zh_phrases.*`, `zh_daqian.*`
- `cedict.*`, `skk.*`, `jmdict.*`, `es_en.*`
- `ja_romaji.kana_to_romaji` and `es_accent.rows`

It also covers the keystroke layouts' public conversions over their full
domains (`layout.*`). It stores `mockmt-1`'s output on a fixed sample of
228 zh strings: the sample, the pairs and their digest.

The canonical serialization is defined in `tests/golden_fingerprint.py`.
A mapping becomes a list of `[key, value]` pairs sorted by key (code point
order). Tuple and list values keep their order. A frozenset becomes a
sorted list. The result is written with `json.dumps(ensure_ascii=False,
separators=(",", ":"))` as UTF-8, then hashed with sha256. If a later
milestone moves an accessor, repoint the extractor in that module. Never
change a stored digest.

## Tests

`tests/test_frozen_v1.py` runs three groups:

- **(a) Decode**, mandatory forever. Each key validates and decodes to its
  plaintext. Each recorded choice still resolves to the same candidate.
- **(b) Encoder reproduction.** The re-encoded ciphertext is identical,
  and the key is equal once `keypath` and `tables_sha256` are removed
  (docs/07 §1.9).
- **(c) Fingerprints**, mandatory forever. Every fingerprint and the
  `mockmt-1` sample reproduce.
