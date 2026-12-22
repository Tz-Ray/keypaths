# 10 — v3 Spec, v2.1 → v3.0 (NORMATIVE for M13–M19)

> **About this copy.** This spec was written while the Python
> implementation was private, and it doubles as the build plan of that
> time. Release steps, and mentions of a private repository or demo,
> describe how it was built, not how to work on it now. DECISIONS,
> PROGRESS, docs/05 and `docs/design/` were internal working files and
> are not included here. The tables, grammar, key format and test
> vectors are current.

`06-build-spec.md` stays authoritative for the v1.0 tables, grammar, key
schema, ordering rules and test vectors, and for the **decoded output of
every v1.0 key**. `07-extensions-spec.md` stays normative for everything
it added (M7–M12, tags v1.1 → v2.0). This document is normative for
milestones M13–M19 (tags v2.1 → v3.0) and **extends 07 §1 (table and
edition acceptance) through v3.0**. Where it amends 07, it says so and
names the clause; nothing here changes the decoded output of a shipped
key, drops, renames or re-hashes a listed table, or loosens 07 beyond
the amendments it names (§1.5, §1.6, §1.9, §3.3).

Design input: `docs/design/v3-roadmap.md`; where they differ, this
document wins. Every count, golden, pin and sha256 below was re-measured
on 2026-09-27 against the committed tables (edition `67a40391…61f2`), the
v2.0 CLI and freshly fetched upstream files; values only a builder can
measure are marked *builder-measured* and go to `DECISIONS.md`. This spec
is reviewed adversarially before any M13 code, as 07 was (logged in
DECISIONS). The no-solver stance of docs/03 §4 and 07 §8 stands (§8.1).

## 1. The compatibility contract, extended through v3.0

1. **07 §1.1–§1.10 apply unchanged through v3.0**: shipped keys decode
   byte-identically forever; the frozen v1.0 corpus and its derived-order
   fingerprints are asserted forever; editions, the manifest grammar and
   the decoder edition check are as written; one tables root with
   path-keyed caches; the builder is additive with a write guard and a
   verify mode; shipped keys are append-only goldens; `-text` line
   endings. Two textual changes: 07 §1.7 "Through v2.0 a new edition
   may add table files…" reads **"Through v3.0 …"**; and 07 §1.2's
   derived-order fingerprints extend to every table added after v1.0
   (§1.7). Replacing a table's contents stays out of scope.
2. **New append-only artifact classes.** Each is created at the named
   milestone, then only ever appended to. The four `.jsonl` files are
   JSON Lines: each line is `json.dumps(obj, ensure_ascii=False) + "\n"`
   (default separators `", "` and `": "`, fields in the order listed),
   UTF-8, LF. Appending means the file at the previous release tag is a
   byte prefix of the current one (checked by the §10 ritual and by a
   pytest against the previous tag). Trace goldens are separate files,
   `tests/golden/trace/<id>.json` with id `challenge-NN` or
   `corpus-<case id>`, each exactly the `keypath trace --json` output
   for that key and ciphertext (the test finds the key through the id);
   they are added and never edited. Tests recompute every entry (kp1
   strings, fingerprints, ordinals, traces).

   | file | one line per | created |
   |---|---|---|
   | `tests/golden/derived-order-v3.jsonl` | `{"map", "sha256", "size"}`: a candidate, key or layout map (§1.7) | M13 |
   | `tests/golden/kp1-ordinals.jsonl` | `{"list": "languages"\|"surfaces", "ordinal", "id"}` (§2.2) | M14 |
   | `tests/golden/kp1.jsonl` | `{"source", "path", "kp1"}`: a shipped key's kp1 string (§2.2) | M14 |
   | `tests/golden/kp1-reject.jsonl` | `{"why", "kp1"}`: a string every unpack must reject (§2.2) | M14 |
   | `tests/golden/trace/<id>.json` | one trace/1 golden per file; files are added, never edited | M14 |

3. **Registry order is append-only.** `_LANGUAGE_LIST`, `_SURFACE_LIST`,
   `_LAYOUT_LIST` and `hops.HOPS` only ever gain entries at the end; kp1
   ordinals (§2.2), the demo's embedded registry and the site depend on
   it. Order at v2.0 (languages / surfaces):
   `zh ja es en ko ru` /
   `(zh,zh_daqian) (zh,zh_pinyin) (ja,ja_romaji) (es,es_accent) (en,en_identity) (ko,ko_dubeolsik) (zh,ko_dubeolsik) (ru,ru_jcuken)`
   = ordinals 0–5 / 0–7. Appends, in landing order: M13 `(zh,zh_cangjie)`,
   `(zh,zh_quick)`; M15 language `vi`, `(vi,vi_telex)` [, `(vi,vi_vni)`];
   M16 `(zh,zh_eten)`, `(zh,zh_jyutping)`, `(ja,ja_kana)`; M17 language
   `el`, `(el,el_greek)`, hops `en>el`, `el>en`. A slipped item is
   appended when it lands; the ordinals golden records what happened
   (a deferred item is never appended, §10).
   Each language's default layout stays its first surface (vi →
   `vi_telex`, el → `el_greek`).
4. **Edition prefixes are unique.** kp1 names an edition by the first 6
   bytes of its sha256 (§2.2). A test asserts that the accepted editions
   (07 §1.5: `VERSIONS.md` plus every edition file, deduplicated by
   sha256) have pairwise-distinct 6-byte prefixes. A manifest whose
   prefix would collide is not frozen as is: the builder appends a note
   line (07 §1.4) to its newest entry until the prefix is unique. Today
   (each is `sha256(git show <tag>:tables/VERSIONS.md)[:6]`):
   `2e8c5305ac52` (v1.0 = v1.1), `d076af7695e4` (v1.2), `b6007ff8d6ab`
   (v1.3), `67a40391169b` (v1.4 = v1.5 = v2.0 = `VERSIONS.md`).
5. **Amendment A — backslash (amends 07 §4 "No alphabet contains a space
   or backslash"; effective at M16).** Space stays forbidden in every
   alphabet. Backslash `\` is allowed in exactly one alphabet,
   `ja_kana`'s (む, §5). `check_registry()`'s assertion
   `not (surf.alphabet & {" ", "\\"})` narrows to: no space anywhere, and
   `"\\" in surf.alphabet` only if `surf.layout == "ja_kana"`.
6. **Amendment B — the private demo freezes at challenges 01–06
   (supersedes the 07 §10 sentence "the demo must still decode every
   shipped challenge"; effective at M13).** `demo/index.html` stays the
   offline decoder of challenges 01–06; the public site (§9.7) is the
   browser decoder for everything later. It is still regenerated whenever
   `tables/VERSIONS.md` or the registry changes, so its `editionHashes`
   and embedded registry stay complete. Mandated changes, all at M13
   (07 §1.9 precedent: "updated as mandated here — that is not a
   refactor"):
   - `scripts/build_demo.py`: `challenges()` returns only folders whose
     number is in `DEMO_CHALLENGES = (1, 2, 3, 4, 5, 6)`. Its page
     template (line numbers at v2.0) reads: line 84 "load a shipped
     challenge" → "load one of challenges 01–06"; line 86 "the
     \_\_COUNT\_\_ shipped challenges need" → "challenges 01–06 need";
     line 101 "the shipped challenges use" → "challenges 01–06 use";
     line 430 the self-test line → "self-test: all ${selfTest()} of
     challenges 01–06 decode correctly ✓"; and the module docstring
     (line 4) says the page decodes challenges 01–06.
   - `tests/test_demo.py`: the helper `_challenges()` returns only
     `DEMO_CHALLENGES`. This narrows every test that calls it (at v2.0:
     lines 78, 92, 147, 162, 231, 354, 469, 529, 566, 599, 649 — the
     roadmap's list of four was incomplete).
   - `test_every_challenge_folder_is_found` (which at v2.0 calls
     `_challenges()`) gets its own unfiltered glob over
     `puzzles/challenge-*` and asserts the folders are numbered 1..N
     contiguously, N ≥ 6.
   - `tests/test_setting_guide.py::test_the_demo_facts` computes
     `unread` over `V2_LAYOUTS` (§1.9); docs/08 §10's demo item (line
     869 at v2.0, "`tests/test_demo.py` finds every
     `puzzles/challenge-*` folder …") reads "`demo/index.html` decodes
     challenges 01–06 only (docs/10 §1.6); later challenges are checked
     on the public site".
   - README.md (line 27 "an offline browser demo that decodes every one
     of them", lines 265–268 "it decodes every shipped challenge") and
     `docs/catalog-entry.md` line 102 ("decodes every shipped
     challenge") say the demo decodes challenges 01–06;
     `tests/test_v2_docs.py::test_readme_intro_describes_v2` asserts the
     new wording.
7. **Derived-order fingerprints (extends 07 §1.2).** Rule: every
   candidate, key or layout map that the loaders and layout modules
   derive from a table added after v1.0 is fingerprinted before any later
   code change can alter its derivation, and `tests/test_frozen_v3.py`
   recomputes each from current code forever. Through v3.0 these are
   exactly the maps of the two tables below. Serialization is
   `tests/golden_fingerprint.py`'s (sorted `[key, value]` pairs, ordered
   values, compact UTF-8 JSON, sha256); a layout map is the public
   conversion over its full domain, as the v1.0 file's `layout.*`
   entries. A mismatch is a bug in the builder or loader, never a reason
   to edit the value.

   **The v1.1–v2.0 tables.** 07 §1.2 fingerprinted only the v1.0 tables,
   and every shipped `en>ru`, `ru>en` and `ko>en` record is index 0, so no
   shipped key sees their order. At M13, before any change under
   `keypath/` (the builder first confirms `git diff v2.0 -- keypath
   tables` is empty), these are written, in this order, as the first
   lines of `derived-order-v3.jsonl`. Values measured on the v2.0 code:

   | map | size | sha256 |
   |---|---|---|
   | `zh_pinyin.spelling_by_base` | 429 | `f33aeb5e405d62009ccefad842983e1bf85b3de54a8fbed91c21910feda28564` |
   | `ko_dubeolsik.keys_by_jamo` | 51 | `af3c9570293989e44bf66949098ae56ba68e8421887fa36d55bc15e77fc5ca2c` |
   | `ko_hanja.candidates_by_syllable` | 555 | `a6e70cd3a62d5286d4022984c09e168a815f6d9035a37b35b06015cf980e9408` |
   | `ko_hanja.syllables_by_char` | 27,552 | `7c6343ea91835e0e74134fc86495d34ddaced82c3a1851e1fb61d5755f402ff5` |
   | `ko_hanja.gloss_by_pair` | 28,472 | `8eda6f084f0561300cfdb1a698382c171e8479dbb3d36cc535d757306d35004b` |
   | `ko_hanja_readings.primary_by_char` | 27,552 | `a6fc0ba684127c6a6cdfea5b844953866de01775f76df4e3f26eda753675d957` |
   | `ko_hanja_readings.reading_by_word` | 13,330 | `ed94e9600d6731d2d726cc9dd40444757e772ebf68d6e9fb4bd0ed93be68c336` |
   | `kengdic.glosses_by_surface` | 67,631 | `1826a9777cd00f8194cdcba7e2b325c4be53e1ccb901b893c6756d4b30fd5634` |
   | `kengdic.zipf_by_surface` | 67,631 | `b66746bb425756d2023cb77b7355ec783bd8bb2b4f8febc48bf55a7501fcb0d6` |
   | `kengdic.candidates_by_en` | 44,381 | `f8b76b265c13252fc821b9cbe931a5c5ee61d9594d807be0356cf0b649a1e563` |
   | `ru_jcuken.keys_by_letter` | 33 | `2312be9a1ad4f9795457309f3222519a5da75dcc77d812e44c7b54d58b3682be` |
   | `ru_en.translations_by_ru` | 38,887 | `e3243c5f7adebff034fbec9077908d103db274c54dc2e512dafefc4b10eb8fdc` |
   | `ru_en.zipf_by_ru` | 38,887 | `38cfdb890dfa2712ec006f7ee180adb658e941045df27a249ef60b021bbca96e` |
   | `ru_en.candidates_by_en` | 45,280 | `ab50b9c848b1d962236b7428c9044dfd1b2795fd6581b19cf82ee28e1f980faf` |
   | `layout.zh_pinyin.keys_for_reading` (every `zh_chars` reading) | 1,412 | `3bd71cdd0ec2b15c3a6e6c32510dd36a0bab11e37e95e9e1e2716d8ba6c7d2d4` |
   | `layout.zh_pinyin.reading_for_keys` | 1,412 | `9a1b37520f13099b4957aa73754a2150baa0d1ded5e9fcd00325a2ba970d5996` |
   | `layout.ko_dubeolsik.keys_for_unit` (the 11,223 units) | 11,223 | `b21e1ab418ffe455c08355093ccc0e44f4258d2f82451c7ead8b23e2848765a6` |
   | `layout.ko_dubeolsik.unit_for_keys` | 11,223 | `fbcb480ebf955ffb8c83aba0567759a114248cc435b106224d19d7dac41ddeda` |
   | `layout.ru_jcuken.keys_for_word` (the 33 letters) | 33 | `2312be9a1ad4f9795457309f3222519a5da75dcc77d812e44c7b54d58b3682be` |
   | `layout.ru_jcuken.word_for_keys` | 33 | `77e5cc91c47cac4f8da98481283c68530368fec092b2eee55ab7e962566f4135` |

   **New maps.** Every map below is appended to `derived-order-v3.jsonl`
   when its table is first listed. Values computed for this spec from the
   pinned sources by the rules of §4–§7; the builder must reproduce them.

   | map (loader attribute) | size | sha256 |
   |---|---|---|
   | `zh_cangjie.candidates_by_code` | 17,758 | `815a2051263015a06648604dff7778332d1a8bafd20cdf279e5562e21e5fd803` |
   | `zh_quick.candidates_by_code` | 646 | `da401ee71a28d48883af45fbd7faba1533580e88a0615ac1c1498af8955f2702` |
   | `zh_jyutping.candidates_by_reading` | 1,716 | `c4c5d96cd6251fbf209a5b3db3c0c45955449931ab6e4e73f8ee3c275ec1fd36` |
   | `zh_eten.symbol_to_key` | 37 | `b0f51b9f0fab88550592ccd9a20e1e70b1b00307fed1575c69386e49390e831f` |
   | `zh_eten.tone_to_key` | 4 | `d69181ea5a0c0a5cc7412a08e73899cd0196ce0e208793e4e17fca217d7ef1d3` |
   | `ja_kana.keys_by_kana` | 77 | `f9333de1fd942829e53d968ac032291f4a439070347f1150b8b3eb24980c0263` |
   | `vi_syllables.grammar` (frozenset G) | 111,003 | `0d81f5c95a7e13e247096e6e74c6d451266e96142e12aa3dc0a025f9bd5ccbe0` |
   | `vi_telex.keys_by_syllable` (E over G) | 111,003 | `73fd49b2ed5d7365428fde3587832c8240dac1e947d98bee9c8f8c34669d8116` |
   | `vi_vni.keys_by_syllable` (E over G) | 111,003 | `89e1053249ff638cf12f4b9c57800fbdb556179181712b9d250631f9d6076c48` |
   | `el_greek.keys_by_letter` | 36 | `c1140002eb16e8556ea4d2249f4c504b9e142c1745805dab6467fb34aa9ec8d2` |
   | `el_en.translations_by_el` | 34,383 | `da6edb75fb6038fa93801724892d73cf62065bb72f40c62ea0a80b5ddce9d410` |
   | `el_en.zipf_by_el` | 34,383 | `cb8304e56f19b7d5fe6ed7078646d42146d2536662deb0561dcc2292c591c233` |
   | `el_en.candidates_by_en` | 35,854 | `f676f237c7e55981cd23d4754e15f57e6df82fef449f2e04fe3ed5f7696c7269` |

   The `el_en` values assume the 2025.11.23 release; on the §9.1
   fallback they are builder-measured and recorded.
8. **The public boundary and the site standing rule (from M14).** The
   private repository stays private. Only the site's own JavaScript and
   derived data are ever published (repo `Tz-Ray/keypath`, local clone
   `../keypath-site`); parity is proven by fixtures
   generated from the installed `keypath` package, never by copying
   Python. Every milestone from M14 on finishes in this order: (1) private
   work green; (2) annotated **local** tag, not pushed; (3) the site venv
   installs `keypath` from that tag's checkout, and `tools/build_data.py`,
   `tools/copy_docs.py`, `tools/build_fonts.py` run, then each with
   `--check`; (4) `npm test` in the site repo, headless e2e included, is
   green; (5) push the site, let S = `git -C ../keypath-site
   rev-parse HEAD` (= `origin/main`), and poll `gh api
   repos/Tz-Ray/keypath/pages/builds/latest --jq '.status+" "+.commit'`
   every 15 s until it prints `built S` (a `built` line for any other
   commit does not count; `errored` for S fails the step); (6) push the
   private tag. An unpushed tag may be moved if (3)–(4) expose a Python
   bug; a pushed tag never moves. If step (5) has not printed `built S`
   after 20 minutes while (4) is green, that is an external outage:
   push the private tag, log it in
   DECISIONS, and re-check Pages at the next milestone. At M19, which has
   no next milestone, an outage defers only the Pages check: PROGRESS
   says "COMPLETE (v3.0) — Pages build pending" with the exact poll
   command, and the next session re-runs that poll before anything else
   and, once it prints `built S`, drops the suffix.

   **Minimum site gate.** Steps (3)–(5) hold a tag only for: every
   existing site suite green; encode, decode and trace parity for the
   milestone's new surfaces; the budget tests; the NOTICE and
   DATA-LICENSES coverage test (§9.2) and link checks; no request leaving
   the site's origin; Pages `built`. The workbench, the Shape band and
   the keyboard legends are slippable under the §10 ritual: one that is
   not green is deferred as a whole to the next milestone's site work
   (its later layout additions ride with it) and logged; if still not
   green there, beyond v3.0. A site feature never holds the private tag
   back for more than one milestone.
9. **Amendment C — tests that pin the v2.0 registry or the six-challenge
   pack (07 §1.9 precedent; effective M13).** Registering a surface
   breaks v1.1–v2.0 tests that assert the whole live registry equals the
   v2.0 set, and three of them back statements in frozen solve paths;
   M18 breaks those that pin the pack at six. Mandated ("updated as
   mandated here — that is not a refactor"):
   - `tests/v2_snapshot.py` holds literal tuples copied from §1.3 and the
     v2.0 code, never slices of the live lists: `V2_LANGUAGES` (6 ids),
     `V2_SURFACES` (8 pairs), `V2_LAYOUTS` (the 7 layouts in v2.0
     `registered_layouts()` order), `V2_HOPS` (10 pairs),
     `V2_SPACED = {en, es, ko, ru}`, `V2_LOWERED = {en, es, ru}`. One test
     asserts the live lists start with these tuples.
   - Principle: a test that pins a registry-wide or pack-wide fact *as of
     v2.0* reads the `V2_*` constants; a test of a layout's own behaviour,
     or of a value this spec states normatively, reads the live registry.
   - *Registry shape* (compare the v2.0 prefix with `V2_*`):
     `test_registry.py::test_registered_surfaces_are_the_s3_rows_through_m10`,
     `::test_default_layout_is_the_languages_first_row`,
     `::test_homophone_layers_and_selector_modes`,
     `::test_surface_and_hop_table_declarations`,
     `::test_alphabets_are_the_s4_table`,
     `::test_a_second_zh_layout_is_a_registry_entry` (the fake layout is
     last, after the live zh layouts);
     `test_ko_hanja.py::test_hanja_surface_is_registered_after_zh_pinyin`;
     `test_toolkit.py::test_layouts_prints_every_registered_layout`
     (headers equal the live list, which starts with `V2_LAYOUTS`).
   - *Normative values, exact and live*, updated in the milestone that
     changes them: `test_registry.py::test_spaced_is_one_constant`,
     `test_setting_guide.py::test_the_joiner_languages` (with docs/08's
     joiner sentence) and `test_ru.py::test_other_languages_are_unchanged`
     assert §3.2's SPACED and lowercased sets (vi joins at M15, el at
     M17); `test_toolkit.py::test_lookup_reading_line_adds_numbered_pinyin_on_every_zh_surface`
     asserts "bopomofo surfaces (`homophone:zh`) romanize to numbered
     pinyin, shape surfaces to their radicals, all others none" (M13;
     `(zh, zh_jyutping)` joins the "none" list at M16).
   - *Frozen solve-path facts* evaluate over `V2_LAYOUTS`, the seven
     layouts their solve paths name:
     `test_challenge03.py::test_the_capitals_are_shift_and_only_dubeolsik_has_capitals`,
     `test_challenge04.py::test_which_layouts_type_a_digit`,
     `test_challenge05.py::test_lheu_reads_as_a_word_on_one_layout_only`.
     `puzzles/` is never edited. docs/08 gains at M13 an erratum
     "solve paths 01–06 describe the seven layouts of v2.0 (tag v2.0)",
     and each milestone that falsifies one of their statements adds it
     there: from M15 (VNI, if shipped) and M16 (ETen, Jyutping, kana)
     more layouts type a `2`; kana types capitals `V Z` (M16) and Greek
     `W` (M17); `lheu` also parses on ja_kana, as りくいな (M16), and on
     el_greek, as ληεθ (M17).
   - *README, catalog and docs/05 claims* assert the v2.0 snapshot until
     M19 replaces them with v3.0 prose tests (license notes excepted,
     next item):
     `test_v2_docs.py::test_readme_intro_describes_v2` (its layout and
     language counts),
     `::test_the_catalog_states_the_exact_union`,
     `::test_the_catalog_layout_rows`, `::test_daqian_tones_end_syllables`,
     `::test_dubeolsik_capitals_and_alternation`,
     `::test_jcuken_punctuation_letters`,
     `::test_framing_keeps_the_rule_and_describes_v2`, and the layout-table
     half of `::test_the_catalog_lists_every_data_source` (the References
     bullet naming each layout's `<layout>.tsv`, each with an "authored
     here … MIT" `LICENSES.md` row), which reads `V2_LAYOUTS` in place of
     `registry.registered_layouts()`. M19's replacement names every
     registered layout's table and requires "authored here" and "MIT" only
     of the tables §9.2 lists as authored (`zh_cangjie.tsv` and
     `zh_jyutping.tsv` are Unihan-derived and credited under Unihan).
   - *License notes stay live*: README's "License notes" and the
     catalog's "References" gain each new source, in the form those tests
     check, in the milestone that adds its `## Source:` block to
     `tables/LICENSES.md` (Unihan at M13, FreeDict ell-eng at M17).
     `test_v2_docs.py::licensed_sources()` asserts, in place of `== 8`,
     8 plus the source blocks this spec has added by then (9 from M13,
     10 from M17), so `::test_readme_license_notes_name_every_source` and
     the source half of `::test_the_catalog_lists_every_data_source` read
     the live file.
   - *docs/08 tables* follow docs/08, which each milestone updates in the
     commit that registers a layout: `test_setting_guide.py::test_the_surfaces_table`,
     `::test_the_fingerprint_characters`,
     `::test_what_the_fingerprint_characters_type` (live registry).
   - *Pack-size assertions* follow the pack and are updated at M18:
     `test_setting_guide.py::test_the_pack_at_a_glance`,
     `::test_the_names_in_the_pack_table`, `::test_the_pick_depths`,
     `::test_the_tables_each_key_reads`, `::test_the_translated_words`;
     `test_v2_docs.py::test_readme_intro_describes_v2` (its challenge
     count and "a pack of six challenges") and
     `::test_readme_challenge_ladder_matches_the_pack`.
   - `test_toolkit.py::test_every_registered_layout_has_a_keyboard_map`
     and `::test_layouts_output_is_deterministic` stay live: every new
     layout ships a keyboard map.

   This list is the design review's, measured by registering stand-in
   surfaces on the v2.0 code. At M13 the builder re-runs the suite with
   the real surfaces; any further test that pins the whole v2.0 registry
   or pack is handled by the same principle and named in DECISIONS.

## 2. Keys

### 2.1 Key format stays 1.1

- A new surface is an ordinary 1.1 key: a registered (language, layout)
  with its registered route tail (§3.1). `keyspec` compares the tail
  with the registry as whole strings, so step kinds such as `shape:`
  need no schema change.
- On shape and Jyutping layers `homophone_index` means "candidate
  index" (the name is kept so the 1.1 schema is untouched). Bijective
  surfaces (vi_telex, vi_vni, el_greek) carry none (07 §2).
- A `"1.0"` key still names only v1 languages and layouts. A decoder
  older than the edition a key names refuses it (unknown edition,
  07 §1.5): v2.0 refuses every v2.1+ key.
- **Selector mode on new surfaces.** For a surface first registered in
  v2.1 or later (surface ordinal ≥ 8), `validate_key` rejects, with
  `KeyValidationError`, a segment whose `selector_mode` is not in that
  surface's `selector_modes` (every new surface is keyed-only, so
  `inline` is rejected on all of them). The check lands with each
  surface (M13 for Cangjie and Quick). Surfaces registered through v2.0
  keep their v2.0 behaviour, which ignores the mode on keyed-only
  surfaces, so no shipped key, golden or the §9.5 tamper baseline
  changes. kp1 `unpack` inherits the check through `validate_key`, and
  `pack` refuses such a key. The site's key check (`checkKey`, and so JS
  unpack, §2.2) applies the same rule to each new surface the site adds
  (from M14, Cangjie and Quick).

### 2.2 kp1 — the compact key transport

kp1 is a canonical, table-independent transport of one 1.0 or 1.1 key
object. Key JSON stays the normative key; kp1 never names a surface or
edition the key does not.

**Text form.** `kp1.` + base64url(`payload ‖ check`) per RFC 4648 §5,
unpadded; `check` = the first 3 bytes of SHA-256(`payload`). Canonical
base64url only: the decoder rejects any character outside
`A–Z a–z 0–9 - _` (so `=` too), a length ≡ 1 (mod 4), and non-zero
unused bits in the last character.

**Primitives.**
- `u8`: one byte.
- `uv`: unsigned LEB128 (7 value bits per byte, least significant group
  first, bit 7 = continuation) for an integer in 0 … 2³²−1. At most 5
  bytes; a 5th byte must be ≤ `0x0F`; a multi-byte varint must not end
  in `0x00` (minimal form).
- `str`: `uv` byte length L, then L bytes of well-formed UTF-8
  (RFC 3629). An encoder never substitutes U+FFFD: a string with a lone
  surrogate has no kp1 form (JS: check `isWellFormed()`).
- **Integer arithmetic.** Every `uv` and the unit word
  2·`len` + has_index (up to 2³²−1) are read and written with
  arithmetic, never with 32-bit operators. In JS: decode
  `v += (b & 127) * 2 ** (7 * i)`; encode `b = v % 128; v =
  Math.floor(v / 128)`; split the unit word with `len = Math.floor(x /
  2)`, `has_index = x % 2`; never `<<`, `>>`, `|` or `&` on a value that
  may reach 2³¹.

**Payload** (fields in this order):

| field | type | rule |
|---|---|---|
| format | u8 | `0x01` |
| version | uv | 0 = `"1.0"`, 1 = `"1.1"` |
| edition | 6 bytes | first 6 bytes of the binary digest named by `tables_sha256` |
| source | uv | language ordinal of `source_language` |
| segment count | uv | |
| *per segment:* surface | uv | surface ordinal of (`language`, `layout`) |
| hop count H | uv | leading `translate:` steps of `route` |
| hop sources | H × uv | language ordinal of each hop's source, route order |
| flags | u8 | bit 0 = `selector_mode` is `inline`; bit 1 = `hint` present; bits 2–7 = 0 |
| hint | str | iff flags bit 1 |
| word count | uv | |
| *per word:* tag | u8 | bit 0: body 0 = `units`, 1 = `literal`; bits 1–2: records 0 = none, 1 = `translation`, 2 = `translations`, 3 invalid; bit 3: records field precedes the body in the JSON (must be 0 when bits 1–2 are 0); bits 4–7 = 0 |
| body | | literal: str (the `text`); units: uv U, then per unit uv (2·`len` + has_index) and, iff has_index, uv `homophone_index` |
| records | | form 1: one record; form 2: uv N (N ≥ 1) then N records |
| *record* | | uv `tier`; tier 1: uv `index`; tier 2: str `engine`, uv P, P × (uv start, uv end, str text); tier 3: str `text`; any other tier is invalid |

**Reconstruction and the canonical JSON order.** Ordinals index
the registry lists (§1.3). The route is rebuilt as
`translate:s₀>s₁, …, translate:s_{H−1}>L` (sᵢ the hop sources, L the
segment language) followed by the surface's registered tail. Objects are
built with exactly these fields in this order (this is the order the
encoder emits and `dumps_key` preserves):
key `keypath, tables_sha256, source_language, segments`; segment
`language, layout, route, selector_mode, words[, hint]`; word body then
records (or records then body when tag bit 3 is set); literal
`{"tier": 3, "text"}`; unit `len[, homophone_index]`; records
`{tier, index}` / `{tier, engine, patch: [[start, end, text], …]}` /
`{tier, text}`. `tables_sha256` is the lowercase hex of the one accepted
edition whose digest starts with the 6 prefix bytes.

**Raw functions.** `payload(K)` builds the byte layout above from K's
fields; `text(p)` = `kp1.` + base64url(`p ‖ check`); `parse(s,
accepted)` decodes a string, running every check of the unpack list
below except the last, builds the key and runs `validate_key`.
`accepted` is the set of accepted edition digests, a parameter that
defaults to the tables root's (07 §1.5). Neither raw function calls
`pack` or `unpack`, and neither calls the other.

**unpack(s, accepted)** = `parse(s, accepted)`, then require
`text(payload(parse(s, accepted))) == s`. It needs no tables and no
ciphertext — only the ordinal lists and `accepted`. It raises
`KeyValidationError` iff any of these holds: no `kp1.` prefix
(case-sensitive; callers trim ASCII whitespace first, the codec does
not); non-canonical base64url; decoded length < 4; check
mismatch; format ≠ `0x01`; a truncated, non-minimal or out-of-range
varint; version > 1; an edition prefix matching zero or two or more
accepted digests; a language or surface ordinal outside its list;
nonzero reserved bits, records form 3, bit 3 without records, or N = 0;
an unknown tier; truncated or invalid UTF-8; trailing bytes after the
last segment; a result failing `validate_key`; or
`text(payload(parse(s, accepted))) ≠ s` (non-canonical payload).
**Hardening:** before reading a count n of segments, hop sources, words,
units, records or patch spans, or a string length L, `parse` rejects n
or L larger than the payload bytes remaining (every item takes at least
one byte); it never preallocates from a count. Every failure is
`KeyValidationError`.

**pack(K)** is defined only for keys that survive the round trip:
`validate_key(K)`; then `s = text(payload(K))`, where anything the table
cannot express raises `KeyValidationError` (an unregistered language or
surface, a hop chain that is not connected or does not end at the
segment language, an integer outside 0 … 2³²−1 or a `len` above
2³¹−1, a string with no UTF-8 form, a record or patch span of another
shape); then require `dumps_key(parse(s)) == dumps_key(K)`, else
`KeyValidationError` ("no kp1 form": extra fields, another field order,
an uppercase digest, a word with both `units` and `literal`, …).
`--no-hints` packs K with every segment's `hint` removed.

**What kp1 accepts.** Exactly what `validate_key` accepts. Hop
registration, the chain starting at `source_language` and the edition's
table list are decode's checks (07 §1.5), not kp1's, so `keypath key
unpack` may write a key that decode refuses, exactly as for key JSON.
The site's JS unpack ends in every `validate_key` rule — the schema;
registered languages; the 1.0 language, layout and hop-language rules;
registered surface and route tail; the `homophone_index` rule (no index
on a surface without a homophone layer); and §2.1's selector-mode rule —
and in none of decode's checks (hop registration, the chain's start at
`source_language` and its connectivity, `requireListed`). At v2.0 the
site's `checkKey` interleaves the two (the 1.0 hop-language rule sits
inside its hop loop, the `homophone_index` rule after `requireListed`,
and it has no selector-mode rule), so it is split or reordered into a
`validate_key` part, which JS unpack calls, and decode's part, which
`checkKey` runs after it. JS unpack decodes base64url with its own
canonical decoder, never `atob` or `Buffer` (both accept non-canonical
text).

**Ordinals golden.** `kp1-ordinals.jsonl` holds one line per language and
surface, e.g. `{"list": "surfaces", "ordinal": 8, "id": ["zh",
"zh_cangjie"]}`. A test asserts, for each list, that the golden's lines
have ordinals 0, 1, …, n−1 with no gaps or duplicates and that their ids
in ordinal order equal `registry.LANGUAGES` / `registry.SURFACES`
exactly (same length, same order — the golden is not merely a prefix),
so a registry append does not pass until its golden line is appended.

**Goldens (`kp1.jsonl`).** At M14 the file gets exactly these 8 lines,
in the printed order; each later puzzle key is appended when its
challenge lands (M18). `path` is a JSON array: `[]` for a whole-file key
such as `puzzles/challenge-01/key.json`, `["key"]` for the mixed goldens
(printed `#key` below). The 100 frozen-corpus keys are not stored; the
M14 round trip over all 108 keys covers them. Computed for this spec by
two independent packers (Python and Node, byte-identical on all 108 keys
in the repo: 6 challenges, 100 frozen v1.0 keys, 2 mixed goldens); unpack
was checked by a second Python implementation written from this text
alone (`dumps_key` byte-identical for the six challenges; all 184
single-bit flips of challenge-01's 23 decoded bytes rejected).

```
puzzles/challenge-01/key.json  kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvM
puzzles/challenge-02/key.json  kp1.AQAujFMFrFICAgMAAhhkb3MgdGVjbGFkb3MsIHVuIG1lbnNhamUGAAEEAAESAAEKAAEEAAEQAQEgAAICAwADBAEFAQIBAQECBAEHAAIBAAECBAEHAQIBAAEATv-e
puzzles/challenge-03/key.json  kp1.AQFnpAORFpsEAQUAAjVOb2JvZHkgcHJlc3NlZCB0aGUga2V5IHRvIHRoZSByaWdodCBvZiB0aGUgc3BhY2UgYmFyLgcABQYGBAQEAAIGBgAEBggEBgABBgABBAAFBgYGBAQAAgICkwrT
puzzles/challenge-04/key.json  kp1.AQFnpAORFpsFAgcAAn3QntGC0LrRgNGL0YLQutCwINC40Lcg0JzQvtGB0LrQstGLLCB0eXBlZCBvbiBhIFBDLiBFdmVyeSB3b3JkIGJ1dCBvbmU7IHRoYXQgb25lIGluc2lzdGVkIG9uIGJlaW5nIHR5cGVkIGluIGl0cyBtb3RoZXIgdG9uZ3VlLg0AAQwAAQgAAQYAAQIAAQgAAQQAAQwAAQIAAQgAAQgAAQoAAQIBASABAgUDAAEEAQkCAgEAAQDKepg
puzzles/challenge-05/key.json  kp1.AQFnpAORFpsABQEAAktUaGUgTWFzdGVyIHNhaWQgaXQuIFNlb3VsIHJlY2l0ZXMgaXQuIE9uZSB3b3JkIGNhbWUgZnJvbSBldmVuIGZhcnRoZXIgYXdheS4JAAIHAAkBAAEJAAABBwAAAQkBAAEHAAABCQAAAgcABwwAAQsAAAEHAQYAAAEAAQUABwIAAwABBAEIAgEEAQAGAAADAAEFAQACCQIHAAABBQABAAABAAQHAAcMBwAHAYDKNQ
puzzles/challenge-06/key.json  kp1.AQFnpAORFpsABQYAAizigKbQvdC10YHRh9Cw0YHRgtC70LjQstCwINC_0L4t0YHQstC-0LXQvNGDLgYAAgcBBwAAAQcBAAIFAQcFAAIFBQUJAAIHAQUTAAEHAQEAAAIAAgcACwQAAQcBBwIAAwABBAEKAgEBAQAAAAACAAIHAQcAAAIHAQcBBgAAAQACBwAHAZ17uQ
tests/golden/ko_mixed_message.json#key  kp1.AQG2AH_41qsEAwUAAAMABQYGBAQEAAMGBgQBASAGAgQDAAMEAQUDAgEAAQAEAgcABQACAQABAAEBIAQBBAACAgEKAQACAQoBAIoYNg
tests/golden/ru_mixed_message.json#key  kp1.AQFnpAORFpsFBAcAAAMAAQQAAQgBASAAAgUDAAMEAQUAAgEAAQIBAiwgBAEHAQIBAAEABwAACAECLCAAAQgAAQIAAQYBAi4gAAEGAAEGAQEgAAIFAwABBAEFAAIBAAEASCcO
```

Lengths 35/128/144/267/254/202 (challenges; `--no-hints` 35/95/72/99/
152/142), 106 and 136 (mixed); median over the 108 keys 59, against a
key-JSON median of 1,148 bytes. No ratio bound applies (against
`dumps_key` bytes the largest ratio is 0.110, challenge-04).
`dumps_key(unpack(s))` of each challenge string equals its `key.json`
file byte for byte.

**Reject vectors (`kp1-reject.jsonl`, M14).** One line per row, in this
order, `why` as printed. Python `unpack` and the site's JS unpack must
reject every line with `KeyValidationError` (whichever rule catches it)
and accept every line of `kp1.jsonl`. The rows after "check mismatch"
carry a recomputed check, and all of them except the two count rows and
the `homophone_index` row are challenge-01's payload with one change
(the ko row inserts one hop source), so a decoder that skips the
named rule and the final canonical check maps six of them (non-minimal
version, flags bit 7, tag bit 4, tag bit 3, non-minimal index, trailing
byte) to challenge-01's key.

| why | kp1 |
|---|---|
| base64: unused bits 01 in the last character | `kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvN` |
| base64: unused bits 10 in the last character | `kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvO` |
| base64: unused bits 11 in the last character | `kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvP` |
| base64: padding character | `kp1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvM=` |
| prefix is case-sensitive | `KP1.AQAujFMFrFIAAQAAAAEAAgcABwAIwvM` |
| decoded length < 4 | `kp1.AAAA` |
| check mismatch | `kp1.AQAujFMFrFIAAQAAAAAAAgcABwAIwvM` |
| format 0x02 | `kp1.AgAujFMFrFIAAQAAAAEAAgcABwCfmDM` |
| version 0 as non-minimal 80 00 | `kp1.AYAALoxTBaxSAAEAAAABAAIHAAcAA_-m` |
| version 2 | `kp1.AQIujFMFrFIAAQAAAAEAAgcABwA2-LY` |
| edition prefix matches no accepted edition | `kp1.AQAAAAAAAAAAAQAAAAEAAgcABwC6nvU` |
| language ordinal 2^32-1 | `kp1.AQAujFMFrFL_____DwEAAAABAAIHAAcAxp3E` |
| surface ordinal 2^32-1 | `kp1.AQAujFMFrFIAAf____8PAAABAAIHAAcADLT7` |
| flags bit 7 | `kp1.AQAujFMFrFIAAQAAgAEAAgcABwD2Ezc` |
| word tag bit 4 | `kp1.AQAujFMFrFIAAQAAAAEQAgcABwA9bx8` |
| tag bit 3 without records | `kp1.AQAujFMFrFIAAQAAAAEIAgcABwBSkgA` |
| records form 3 | `kp1.AQAujFMFrFIAAQAAAAEGAgcABwABAE1YjA` |
| translations with N = 0 | `kp1.AQAujFMFrFIAAQAAAAEEAgcABwAAv6bY` |
| tier 4 | `kp1.AQAujFMFrFIAAQAAAAECAgcABwAEAII0cA` |
| hint with invalid UTF-8 | `kp1.AQAujFMFrFIAAQAAAgH_AQACBwAHAK8YHw` |
| homophone_index 0 as 80 00 | `kp1.AQAujFMFrFIAAQAAAAEAAgeAAAcAVQ7U` |
| 5th varint byte 0x10 | `kp1.AQAujFMFrFIAAQAAAAEAAgf_____EAcAU5yG` |
| trailing 00 byte | `kp1.AQAujFMFrFIAAQAAAAEAAgcABwAAQVJR` |
| segment count 2^32-1 exceeds the remaining bytes | `kp1.AQFnpAORFpsA_____w_UrUE` |
| hint length 2^32-1 exceeds the remaining bytes | `kp1.AQFnpAORFpsAAQAAAv____8PXPfC` |
| a "1.0" key with source language ru fails validate_key | `kp1.AQAujFMFrFIFAQAAAAEAAgcABwDDSls` |
| homophone_index on a surface with no homophone layer | `kp1.AQFnpAORFpsDAQQAAAEAAQcAT8QU` |
| a "1.0" key with a hop through ko | `kp1.AQAujFMFrFIAAQABBAABAAIHAAcASm5x` |

**Accepted but refused** (parity fixtures, not goldens). Both codecs
unpack each string to the same key JSON and `pack` returns the same
string; both decoders refuse the key:
`kp1.AQFnpAORFpsFAQABBQABAgEHAAEAkvYj` (route `translate:ru>zh`: unknown
hop); `kp1.AQFnpAORFpsFAQABAwABAgEHAAEAMGz8` (source ru, hop `en>zh`: the
chain does not start at the source); `kp1.AQEujFMFrFIEAQUAAAEAAQZoE74` (a
1.1 key on edition v1.0 with a ko_dubeolsik segment: the edition does not
list its table); `kp1.AQAujFMFrFIAAQAAAAEAAv____8P_____w8HAJ_yXA`
(challenge-01 with its first unit `{"len": 2³¹−1, "homophone_index":
2³²−1}`: 5-byte varints; decode refuses it).

## 3. Languages, surfaces, text rules and alphabets

### 3.1 Surfaces at v3.0

`zh_chars.tsv` and `zh_phrases.tsv` are abbreviated `chars`, `phrases`.

| # | language | layout | route tail | tables read | index | modes | alphabet | added |
|---|---|---|---|---|---|---|---|---|
| 0–7 | *as 07 §3* | | | | | | | ≤ v2.0 |
| 8 | zh | `zh_cangjie` | `shape:zh_cangjie`, `keystroke:zh_cangjie` | chars, phrases, `zh_cangjie.tsv` | yes | keyed | `a`–`y` | M13 |
| 9 | zh | `zh_quick` | `shape:zh_quick`, `keystroke:zh_quick` | chars, phrases, `zh_cangjie.tsv` | yes | keyed | `a`–`y` | M13 |
| 10 | vi | `vi_telex` | `keystroke:vi_telex` | `vi_syllables.tsv`, `vi_telex.tsv` | no | keyed | `a`–`z` | M15 |
| (11) | vi | `vi_vni` | `keystroke:vi_vni` | `vi_syllables.tsv`, `vi_vni.tsv` | no | keyed | `a`–`z` `1`–`9` | M15 stretch |
| … | zh | `zh_eten` | `homophone:zh`, `keystroke:zh_eten` | chars, phrases, `zh_eten.tsv` | yes | keyed | `a`–`z` `0 1 2 3 4 7 8 9` `' , - . / ; =` | M16 |
| … | zh | `zh_jyutping` | `homophone:zh_jyutping`, `keystroke:zh_jyutping` | chars, phrases, `zh_jyutping.tsv` | yes | keyed | `a`–`z` `1`–`6` | M16 |
| … | ja | `ja_kana` | `homophone:ja`, `keystroke:ja_kana` | `ja_skk.tsv`, `ja_romaji.tsv`, `ja_kana.tsv` | yes | keyed | 54 symbols (§5) | M16 |
| … | el | `el_greek` | `keystroke:el_greek` | `el_greek.tsv` | no | keyed | `a`–`p` `r`–`z` `;` `:` `W` | M17 |

Hops at v3.0: the 10 of v2.0, then `en>el` and `el>en`, both reading
`el_en_freedict.tsv` (12). End state: 8 languages, 15 surfaces and 14
layouts (16 and 15 with VNI), 12 hops, key format 1.1.

### 3.2 Languages vi and el

- **Normalization** (extends 07 §3, still `keypath/normalize.py`): NFC,
  then `str.lower` for `LOWERCASE_LANGUAGES = {en, es, ru, vi, el}`, then
  NFC again for el, then space-run collapse. The second NFC is a no-op
  except after capital Ϊ́ / Ϋ́ (U+03AA / U+03AB + U+0301, which have no
  precomposed form): they lowercase to ϊ / ϋ + U+0301 and compose here
  to ΐ / ΰ (`ΚΑΪ́ΚΙ` → `καΐκι`, one word). Normalization is idempotent (a
  test asserts `normalize(normalize(x)) == normalize(x)` over the el and
  vi fixtures). Python's `str.lower` applies Unicode Final_Sigma
  (`"ΟΔΟΣ"` → `"οδος"`, final U+03C2); so does JS
  `String.prototype.toLowerCase` on a whole string. Final_Sigma depends
  on the Cased / Case_Ignorable properties of the code points around a
  Σ, which change between Unicode versions (CI's Python 3.11 has Unicode
  14.0, 3.12 has 15.0, the site's JS runtime 17.0: `ΑΣ` + U+1E030 + `Α`
  lowercases to ς with 3.11's `str.lower` and to σ with 3.12's and with
  JS `toLowerCase`; the site's `normalize.js` decides each capital Σ over
  Unicode 14.0's Cased and Case_Ignorable properties, which it carries,
  so it gives ς there, as 3.11 does). Results are part of the contract —
  across CI's Pythons and the site — only when every code point around a
  Σ is assigned in Unicode 14.0; other text may lowercase Σ differently
  per implementation but still round-trips within one.
- **Joiner:** `SPACED = {en, es, ko, ru, vi, el}`.
- **vi words** are maximal runs of the 93 letters `a`–`z` plus the 67
  non-ASCII letters `àáảãạ ăằắẳẵặ âầấẩẫậ đ èéẻẽẹ êềếểễệ ìíỉĩị òóỏõọ
  ôồốổỗộ ơờớởỡợ ùúủũụ ưừứửữự ỳýỷỹỵ`; every other character is tier-3.
- **el words** are maximal runs of the 36 letters `α`–`ω` (U+03B1–U+03C9,
  which includes ς), `ά έ ή ί ό ύ ώ ϊ ϋ ΐ ΰ`; everything else (polytonic
  letters, capitals with no lowercase form, Greek punctuation) is tier-3.
- Each language's `tokenize` (used when it is a chain source) is the
  regex tokenizer over its word class.

### 3.3 Alphabets

Layout-local alphabets are in §3.1 (07 §4 for the v2.0 rows); they are
normative as declared. Every keystroke an encoder emits is in its
alphabet (the kit asserts closure, §9.4), and a unit with any other
character is rejected (07 §4). With Amendment A (§1.5) the union grows from
52 to **62** symbols: `a`–`z`; `Q W E R T O P V Z`; `0`–`9`; and
`,` `.` `;` `/` `-` `[` `]` `'` `` ` `` `=` `\` `&` `(` `)` `*` `+` `:`.
Added: `=` (ETen, kana); `\ & ( ) * + V Z` (kana); `:` (Greek). `W` is
already there (Dubeolsik ㅉ); VNI adds nothing. The site carries every
ciphertext inside a base64url fragment.

**Shell characters (amends 07 §7's heredoc list; effective M16).** The
shell set is `' " $ \ ; [ ] & ( ) * |` plus the backtick (07 §7's list
plus `& ( ) * |`). `tests/challenge_checks.HEREDOC_CHARACTERS`, docs/08's
list and its assertion in
`test_setting_guide.py::test_the_pack_line_and_the_heredoc_characters`
are updated at M16. A `decode`, `analyze` or `trace` ciphertext
containing one goes through `--ciphertext-file` with a quoted heredoc; a
`lookup` or `layouts` argument containing one is single-quoted in docs,
or avoided. The docs command test covers every `$ keypath` line in
docs/08 and in the solve paths of challenges 07–12 (every argument, not
only `decode`/`analyze` ciphertexts). With `rest` the line after
`$ keypath `: (i) `rest` with its single-quoted spans and its
double-quoted spans free of `$`, `\` and the backtick removed contains
no character of the shell set (all 29 such lines in docs/08 at v2.0
pass); (ii) `shlex.split(rest)` equals bash's own
parse of the same text, the NUL-separated output of
`bash -c "set -f; printf '%s\0' " + rest` (a non-zero exit is a
mismatch). (i) catches `\r[tde`, whose backslash both parsers silently
drop; (ii) catches any other shell syntax, e.g. the `;` split of
`kalhm;era` and the `(` syntax error of `s4g(4`. The frozen solve paths
01–06 keep their v2.0 tests.

### 3.4 Rules shared by the new zh surfaces

Cangjie, Quick, ETen and Jyutping use zh's text domain and segmentation
(greedy, lattice or explicit `zh_words`; 07 §6 hanja precedent): each
character of a word is one unit; a word containing a character with no
unit on that surface is one tier-3 literal (word granularity); in a
translation chain an unencodable target falls through to the next
candidate exactly as `_encode_chain` does. The bopomofo `readings`
option is accepted by ETen (a Bopomofo layout) and raises `EncodeError`
on Cangjie, Quick and Jyutping. Tier-2 free mode raises on all four
(07 §2). Every existing hop into zh works unchanged onto them.

## 4. Chinese keyboards

### 4.1 Cangjie (`zh_cangjie`)

**Table** `tables/zh_cangjie.tsv` (builder target `zh_cangjie`): header
`# char<TAB>code …`, then one row `char<TAB>code` per character of
`zh_chars.tsv` that has a Unihan `kCangjie` value, code lowercased.
**Row order** is the global zh candidate order of 06 §5.1: `derived_freq`
(from `zh_chars.tsv`, identical across a character's rows) descending,
then code point ascending. Candidate lists are the stable group-by of the
rows by code in file order, so the table carries its own order.

**Domain.** Exactly `zh_chars.tsv`'s character set; no NFC filter. It
includes the compatibility ideographs U+FA0C 兀 and U+FA0D 嗀, which
plaintext (NFC) can never reach but which rank in lists: 嗀 U+55C0 is
index 1 of `grhne` because U+FA0D (freq 1) outranks it (freq 0); 兀
U+5140 is index 0 of `mu` (freq 224 against U+FA0C's 19). Because
`encode` applies NFC, the four (code, index) pairs of these two
characters never re-encode to themselves through `encode`: U+FA0C
(Cangjie `mu`#1, Quick `mu`#41) re-encodes as 兀 (`mu`#0 / `mu`#18),
and U+FA0D (Cangjie `grhne`#0, Quick `ge`#29) as 嗀 (`grhne`#1 /
`ge`#31). Jyutping is unaffected (neither has kCantonese).

**Builder assertions:** kCangjie single-valued (0 of Unihan 18's 29,189
values contains a space); every domain code matches `^[A-Y]{1,5}$`;
18,687 rows; 17,758 codes; largest set 6 (`ykhaf`: 鵁鷟鳼鸆鴍鵺);
78 uncovered characters (37 bopomofo letters, 40 supplementary-plane
ideographs, U+3007 〇), none with `derived_freq` > 3; `derived_freq`
single-valued per character; fingerprint (§1.7).

**Unit.** Encode: the character's code, `homophone_index` = its position
in the code's list. Decode: a chunk is well-formed iff it is a code of
the table; reading = the code; `romanize` = its radicals (display only).
Measured: 95.28% of codes are unique, mean set 1.052, frequency-weighted
rank-0 share 99.60%; 1-letter codes are exactly `a`–`y` minus `x`;
698 codes (713 characters) contain `x`.

**Keyboard picture (INFO)**, "Cangjie codes as in Unihan kCangjie
(Unicode 18.0.0)". Each legend except X is a character whose code is
that single letter (checked for all 24); X 難 is the conventional
difficult-character key (no character's code is `x`); `Z` is unused:

```
A日 B月 C金 D木 E水 F火 G土 H竹 I戈 J十 K大 L中 M一 N弓 O人 P心 Q手 R口 S尸 T廿 U山 V女 W田 X難 Y卜
```

### 4.2 Quick (`zh_quick`, 速成)

No table. `quick(code)` = the code if it has ≤ 2 letters, else its first
and last letters. Quick lists are the stable group-by of the
`zh_cangjie.tsv` rows by `quick(code)`, in file order. INFO: "the first
and last Cangjie letters". Measured: 646 codes, 3.9% singletons, median
set 26, max 105 (`hr`), frequency-weighted rank-0 share 57.51%.

**Goldens (§4.1–4.2)** — keys, [unit lens], [indices], (set sizes):

| text | Cangjie | Quick |
|---|---|---|
| 明 | `ab` [2] [0] (1) | `ab` [2] [0] (14) |
| 你好 | `onfvnd` [3,3] [0,0] (1,1) | `ofvd` [2,2] [0,1] (62,53) |
| 中國 | `lwirm` [1,4] [0,0] (1,2) | `lwm` [1,2] [0,0] (1,13) |
| 我愛你 | `hqibbpeonf` [3,4,3] [0,0,0] | `hibeof` [2,2,2] [0,2,0] (81,47,62) |
| 森林 | `ddddd` [3,2] [0,0] | `dddd` [2,2] [3,0] (52,52) |
| 日 / 曰 | `a` [0] / [1] of (2) | same |
| 大 | `k` [0] of 3 (大乂㐅) | same |
| 龍 | `ybysp` [0] of 2 (龍㡣) | `yp` [3] of 46 |
| 歡迎家 | `tgnoyhvljmso` [4,4,4] [0,0,0] (3,1,1) | `toyljo` [2,2,2] [0,4,0] (59,38,29) |
| 倉頡 | `oiargrmbc` [4,5] [0,0] | `orgc` [2,2] [15,7] (74,31) |
| 植物學 | `djbmhqphhhbnd` [4,5,4] [0,0,0] | `dmhhhd` [2,2,2] [4,1,0] (43,36,61) |
| 謝謝 | `yrhhiyrhhi` [5,5] [0,0] | `yiyi` [2,2] [3,3] (62,62) |
| 學而時習之 | `hbndmbllagdismhaino` [4,4,4,4,3] (19 keys) | `hdmlaisaio` [2,2,2,2,2] |

Unit-boundary parses (analysis `unit_parses`): Cangjie 你好 12, 歡迎家
180, 學而時習之 3,366, 倉頡輸入法 7,931; Quick 5, 13, 89, 89.

### 4.3 ETen (`zh_eten`, 倚天)

**Table** `tables/zh_eten.tsv` (authored, MIT; same format as
`zh_daqian.tsv`, symbol rows in its order, then `ˊ ˇ ˋ ˙`). Tone 1 types
nothing, as on Dàqiān:

```
ㄅ=b ㄆ=p ㄇ=m ㄈ=f ㄉ=d ㄊ=t ㄋ=n ㄌ=l ㄍ=v ㄎ=k ㄏ=h ㄐ=g ㄑ=7 ㄒ=c
ㄓ=, ㄔ=. ㄕ=/ ㄖ=j ㄗ=; ㄘ=' ㄙ=s ㄧ=e ㄨ=x ㄩ=u
ㄚ=a ㄛ=o ㄜ=r ㄝ=w ㄞ=i ㄟ=q ㄠ=z ㄡ=y ㄢ=8 ㄣ=9 ㄤ=0 ㄥ=- ㄦ==
tones: ˊ=2 ˇ=3 ˋ=4 ˙=1
```

Built with `zh.make_surface` over the Dàqiān parse rules (06 §3/§7 shape:
symbols, then at most one final tone key; no bare tone key), so its
words and indices equal Dàqiān's by construction. Builder: same 41-symbol
set as `zh_daqian.tsv`, injective, 0 key collisions over the 1,412
readings, and (when the raw is present) equal to libchewing `et.rs`
(§9.1). Only ˇ `3` and ˋ `4` share a key with Dàqiān; ETen never types
`5` or `6`, Dàqiān never `'` or `=`.

**Goldens** (ETen keys, [lens], [indices]; Dàqiān keys for comparison):
你好 `ne3hz3` [3,3] [0,0] (`su3cl3`); 植物學 `,2x4cuw2` [2,2,4] [5,1,0]
(`56j4vm,6`); 無所不能 `x2sxo3bx4n-2` [2,4,3,3] [0,0,0,0]; 明天見
`me-2te8ge84` [4,3,4] [1,0,3]; 中國 `,x-vxo2` [3,4] [0,0]; 兒子 `=2;3`
[2,2] [1,0].

### 4.4 Cantonese Jyutping (`zh_jyutping`)

**Table** `tables/zh_jyutping.tsv`: `char<TAB>reading`, one row per
`zh_chars.tsv` character with a Unihan `kCantonese` value, in the §4.1
row order; lists are the stable group-by by reading. One reading per
character ("the most customary jyutping reading", UAX #38; never rime
word readings): 行 = hang4 so 銀行 is `ngan4hang4`; 話 = waa6.

**Builder:** kCantonese single-valued (0 of 29,936 values contains a
space); every value matches `^[a-z]{1,6}[1-6]$`; 18,378 rows; 1,716
readings; 387 zh characters uncovered (tier-3); fingerprint (§1.7).
Measured: 13.4% singletons, median set 7, max 113 (`jyu4`),
frequency-weighted rank-0 share 73.1%.

**Unit** = the reading as written; a chunk is well-formed iff it is a
reading of the table (so units are self-delimiting: unit-boundary bits
are 0). Reading line = the jyutping syllable.

**Goldens** (keys [lens] [indices] (set sizes)): 你好 `nei5hou2` [4,4]
[0,0] (14,2); 香港 `hoeng1gong2` [6,5] [1,0]; 銀行 `ngan4hang4` [5,5]
[0,0]; 廣東話 `gwong2dung1waa6` [6,5,4] [0,0,0]; 中文 `zung1man4` [5,4]
[0,0] (69,46); 倉頡 `cong1kit3` [5,4] [0,4]; 我愛你 `ngo5oi3nei5`
[4,3,4] [0,0,0]; 歡迎家 `fun1jing4gaa1` [4,5,4] [0,4,0] (17,54,28).
**The pun (tested):** `hou2` is `0:侯` of 21 on Pinyin and `0:好` of 2 on
Jyutping; 詩 is `si1` (#7 of 68) only on Jyutping (Pinyin `shi1`, #3 of
39); `nei5` is not well-formed on Pinyin. (`si1` is no pun: 司 is rank 0
on both.)

## 5. Japanese kana (`ja_kana`)

JIS kana input at US key positions, as Mozc's macOS kana table
(`mac-kana.tsv`, §9.1) read with US keycaps: an unshifted key name is its
keycap (`Grave` = `` ` ``, `Backslash` = `\`, letters lowercase), `Shift`
+ key is the shifted keycap (`Shift 0` = `)`, `Shift Equal` = `+`,
`Shift Z` = `Z`); `kVK_JIS_*` and keypad rows are ignored. INFO: "JIS
kana on a US keyboard, as Mozc's macOS kana table".

**Table** `tables/ja_kana.tsv` (authored, MIT): exactly the 76 distinct
kana of `ja_romaji.tsv`'s kana column plus っ — 77 rows, in code point
order, `kana<TAB>keys`. A voiced kana is its base key + `[`, a
semi-voiced one + `]` (the ja_romaji-typeable subset of Mozc `kana.tsv`
compositions; see the Mozc check below):

```
あ=3 い=e う=4 え=5 お=6 か=t き=g く=h け=' こ=b さ=x し=d す=r せ=p そ=c
た=q ち=a つ=z て=w と=s な=u に=i ぬ=1 ね=, の=k は=f ひ=v ふ=2 へ== ほ=-
ま=j み=n む=\ め=/ も=m や=7 ゆ=8 よ=9 ら=o り=l る=. れ=; ろ=` わ=0
ゐ=V ゑ=+ を=) ん=y ゃ=& ゅ=* ょ=( っ=Z
base+[ : が ぎ ぐ げ ご ざ じ ず ぜ ぞ だ ぢ づ で ど ば び ぶ べ ぼ
base+] : ぱ ぴ ぷ ぺ ぽ
```

Alphabet (54 symbols): `&'()*+,-./`, `0`–`9`, `;=VZ[\]`, `` ` ``, `a`–`z`.

**Semantics — ja_romaji with another keystroke edge.** The surface is
built from `ja_romaji`'s encoder, candidate layer (`homophone:ja`) and
kana-identity rule unchanged; only the keystroke edge differs:
- forward(reading) is defined iff `ja_romaji`'s `kana_to_romaji(reading)`
  is (so both surfaces type exactly the same readings), and is then the
  concatenation of the per-kana keys;
- backward(chunk) parses left to right, taking a two-key entry
  (`base[` / `base]`) before a one-key entry; it fails on any other key
  sequence or if the parsed kana is not typeable by the rule above.

Hence words, `homophone_index` values, counts and heads equal the keyed
`ja_romaji` key's; lens differ. As on ja_romaji, a keyed unit may leave
the index out and decode to its kana, so docs/09's reading option
(`READING_OPTION`, the n + 1 keyed-choice set, in `keypath/trace.py`
from M14, §8.6) covers `(ja, ja_kana)` from M16. **Keyed only**: digits are kana, so
`selector_mode: inline` raises `EncodeError` on encode, and a key naming
it fails `validate_key` (§2.1); ja_kana's `decode_unit` always runs with
keyed semantics and never splits a trailing digit off as a selector.
Negative golden: the ja_kana chunk `t3` with unit `{"len": 2}` under an
`inline` key raises `KeyValidationError` (reused ja_romaji inline logic
would decode it to 可 instead of かあ).

**Builder:** 77 rows, injective; every `ja_skk.tsv` reading typeable —
130,698 rows = 130,697 distinct readings (one duplicated row, がいひ),
0 collisions, and parse∘type = identity on all; む occurs in 2,615
readings (2,642 times in the rows).

**Mozc check** (when both Mozc raws are present at their §9.1 pins;
otherwise skipped per §9.1). (1) Direction ja_kana → Mozc: for each
one-key row, `mac-kana.tsv` (with `kVK_JIS_*` and `Keypad*` rows skipped,
keycaps read as above) maps exactly that key name to the row's kana;
`mac-kana.tsv` entries with no ja_kana row (ぁ, ー, 、, 。, …) are
ignored. (2) The 25 two-key rows equal {base-key(b) + (`[` if m = ゛,
`]` if m = ゜) : (b m → r) in `kana.tsv`, r in `ja_romaji.tsv`'s kana
column} — 25 of the 26 compositions; the one left out is う゛→ゔ, because
ゔ is typeable on neither ja surface, so `4[` is rejected.

**Goldens** (keys; keyed index): ありがとう `3lt[s4` (kana identity);
日本語 = にっぽんご (`ja_romaji` `nipponngo`) `iZ-]yb[` [7] idx 0;
東京 `s4g(4`; 猫 `,b`; むずかしい `\r[tde`; がっこう `t[Zb4`; きって
`gZw`; ぱん `f]y`; こゑ `b+`; しほさゐ `d-xV`.

## 6. Vietnamese (`vi_telex`, `vi_vni`)

### 6.1 Tables (authored, MIT)

`tables/vi_telex.tsv` and `tables/vi_vni.tsv`, `name<TAB>keys`, 12 rows
each; tone rows are named, and the names map to the combining marks
sắc U+0301, huyền U+0300, hỏi U+0309, ngã U+0303, nặng U+0323:

| row | â | ă | ê | ô | ơ | ư | đ | sắc | huyền | hỏi | ngã | nặng |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Telex | `aa` | `aw` | `ee` | `oo` | `ow` | `uw` | `dd` | `s` | `f` | `r` | `x` | `j` |
| VNI | `a6` | `a8` | `e6` | `o6` | `o7` | `u7` | `d9` | `1` | `2` | `3` | `4` | `5` |

A *modified letter* is one of the seven; its first key is its base
letter, its second the *modifier key*.

### 6.2 The syllable grammar G (`tables/vi_syllables.tsv`)

Rows `kind<TAB>spelling`, kind ∈ {onset, nucleus, coda}, `-` = empty, in
this order:

- **onsets (28):** - b c ch d đ g gh gi h k kh l m n ng ngh nh p ph qu r s t th tr v x
- **nuclei (55):** a ă â e ê i o ô ơ u ư y ai ao au ay âu ây eo êu ia iê iu oa oă oe oi ôi ơi ua uâ uê ui uô uơ uy ưa ưi ươ ưu yê iêu oai oay oeo uây uôi uya uyê uyu ươi ươu yêu oao uơi
- **codas (9):** - c ch m n ng nh p t

A string t is in G iff t = NFC(o + n′ + c) for an onset o, nucleus n and
coda c, where n′ is n or n with exactly one of its letters carrying one
of the five tone marks, and, if c is one of the stop codas `c ch p t`,
n′ carries sắc or nặng (checked syllables take no other tone and are
never toneless). The coda of a string of G is determined by its ending,
so the rule is well defined. |G| = 111,003 (7,680 toneless strings from
7,700 non-stop triples; the rule removes 43,716 strings, e.g. `viêt`,
`hồc`, `cat`, `top`). G still over-generates tone position on purpose:
a tone may sit on any nucleus letter, including places no placement
convention uses, so that every placement a typist might choose is
typeable; such strings are harmless (they encode and decode like any
other) and documented.

### 6.3 Canonical keystrokes E

E(t), for t in G, types each letter in order: its base letter, then its
modifier key if it is modified (đ: `dd` / `d9`), then its tone key if it
carries the tone. The key string records where the mark sits, so both
placement styles are typeable and distinct: hòa `hofa` / hoà `hoaf`,
thủy `thury` / thuỷ `thuyr`. No placement heuristic exists.

### 6.4 Decode D (one pinned left-to-right function)

State: a list of cells (base, modified letter or none, tone or none).
For each key k of the chunk:
1. if the last cell is unmodified and untoned and (its base, k) is a
   modifier pair of the table (Telex `aa aw ee oo ow uw dd`, VNI
   `a6 a8 e6 o6 o7 u7 d9`), modify it;
2. else if the last cell's base is one of `a e i o u y`, k is a tone key,
   and no cell has a tone yet, give the last cell that tone;
3. else if k is in `a`–`z`, append a new cell;
4. else D is undefined (VNI: an unconsumed digit).

D(chunk) is the NFC concatenation of the cells. Checked for this spec:
E is injective on G and D(E(t)) = t for all 111,003 t, for both tables.

### 6.5 Words and units

One word = one unit, no `homophone_index`. Encode: a vi word (§3.2) is a
unit iff it is in G (keys E(word)); otherwise it is a tier-3 literal.
Decode: after the alphabet check, a chunk c is well-formed iff D(c) is
defined, D(c) ∈ G and E(D(c)) = c; the unit decodes to D(c).

**The Telex/English seam** (a design fact, documented in docs/08).
English inside a vi text is not reliably tier-3: every a–z word that
spells a toneless syllable of G is a vi unit — `the`, `to`, `a`, `in`,
`on`, `be`, `he`, `my`, `so`, `can`, `man`, `long`, `thing`, `sing`, …
(657 all-ASCII tokens of wordfreq's vi list are in G). Only words
outside G are tier-3 literals: English shapes such as `is`, `of`,
`with`, `you`; checked syllables without sắc or nặng such as `cat`,
`it`, `top`, `not`; abbreviations; names and loans such as `đắk`; and every syllable with
the double-o rhyme oong/ooc, loan or native (`xoong`, `boong`, `moóc`,
`voọc`, `coong`). G has no `oo` nucleus: with one, E(xoong) = `xoong` =
E(xông), so canonical Telex could not tell them apart and E would not be
injective; G is shared by both tables, so VNI (`oo` vs `o6`) rejects
these syllables too. Conversely a chunk may be well-formed while the
same letters as text are not: `xoong` decodes to xông, `is` to í, `of`
to ò.

**No vi hops.** A key has one `source_language` and every segment is
routed from it, so a vi-source message has only vi segments (Telex, or
Telex and VNI) and no other source reaches vi: `encode` raises
`EncodeError` naming the missing route for a vi-source segment routed to
any other language and for any other source routed to vi, and raises
`EncodeError` for free mode. Undo escapes (`xooong`), automatic mark
re-placement and lone-`w` = ư are not part of canonical Telex and are
rejected.

### 6.6 Goldens

| text | Telex | VNI | lens |
|---|---|---|---|
| việt | `vieejt` | `vie65t` | [6] |
| người | `nguwowfi` | `ngu7o72i` | [8] |
| đường | `dduwowfng` | `d9u7o72ng` | [9] |
| quốc | `quoosc` | `quo61c` | [6] |
| gì | `gif` | `gi2` | [3] |
| hòa / hoà | `hofa` / `hoaf` | `ho2a` / `hoa2` | [4] |
| thủy / thuỷ | `thury` / `thuyr` | `thu3y` / `thuy3` | [5] |
| tiếng | `tieesng` | `tie61ng` | [7] |
| được | `dduwowjc` | `d9u7o75c` | [8] |
| phở | `phowr` | `pho73` | [5] |
| xin chào | `xinchafo` | `xincha2o` | [3,5] |
| cảm ơn | `carmown` | `ca3mo7n` | [4,3] |
| Việt Nam | `vieejtnam` | `vie65tnam` | [6,3] |
| tôi có gì | `tooicosgif` | `to6ico1gi2` | [4,3,3] |
| chúc mừng năm mới | `chuscmuwfngnawmmowsi` | `chu1cmu72ngna8mmo71i` | [5,6,4,5] |

Seam goldens (vi source, vi_telex): `the man can sing` →
`themancansing`, lens [3,3,3,4], leakage 0; `the cat sat on the mat` →
`theonthe`, words: unit `the` [3], literal `" cat sat "`, units `on`
[2] and `the` [3], literal `" mat"`; leakage 13/22 (the checked
syllables `cat sat mat` are not in G); `xoong is of` → the empty
ciphertext with one literal `"xoong is of"`, leakage 1.

### 6.7 Coverage check (build time, skipped without wordfreq)

With `wordfreq==3.1.1`: T = the entries w of `top_n_list('vi', 50000)`
(10,622 returned) whose NFC lowercase fully matches the vi word class and
contains at least one of the 67 non-ASCII letters (4,156 tokens). The
frequency-weighted share of T not in G (`word_frequency(w, 'vi')`) must be
≤ 0.1%; measured **0.044%** (66 tokens: đc, kitô, đắk, giêsu, phêrô, …,
of which 8 are toneless misspellings of checked syllables that the
stop-coda rule rejects: đươc, môt, viêc, biêt, thưc, rât, hơp, tâp).
Over all 10,390 class-matching tokens the share not in G is 3.02%,
mostly English; only those out-of-G English words are tier-3 (counted as
leakage), while 657 ASCII tokens (`trong`, `cho`, `the`, `can`, …) are
in G and encode as units (§6.5). Placement statistics that justify
§6.3: Zipf hòa 5.79 / hoà 4.85, thủy 5.59 / thuỷ 4.51.

## 7. Greek (`el_greek`) and el ↔ en

### 7.1 Layout

Windows Greek (KLID 00000408) on US key positions. `tables/el_greek.tsv`
(authored, MIT), `letter<TAB>keys`, 36 rows, in this order:

```
α a  β b  γ g  δ d  ε e  ζ z  η h  θ u  ι i  κ k  λ l  μ m  ν n  ξ j  ο o  π p  ρ r
σ s  ς w  τ t  υ y  φ f  χ x  ψ c  ω v
ά ;a έ ;e ή ;h ί ;i ό ;o ύ ;y ώ ;v  ϊ :i ϋ :y  ΐ Wi ΰ Wy
```

`;` is the tonos dead key, `:` (Shift-;) dialytika, `W` (Shift-W)
dialytika-tonos; `q` types the Greek question mark and never occurs. One
unit per word, bijective, no index. Decode parses left to right: a dead
key must be followed by a vowel key it combines with (above), else the
unit is malformed; any other key is its letter.

**Goldens:** καλημέρα `kalhm;era`; ευχαριστώ `eyxarist;v`; θάλασσα
`u;alassa`; ωραίος `vra;iow`; καΐκι `kaWiki`; ψυχή `cyx;h`; σκύλος
`sk;ylow`; προϊόν `pro:i;on`; ΟΔΟΣ → οδος (ς U+03C2) `odow`.

### 7.2 CLDR derivation (a build check)

`derive_layout(xml, letters)` over a CLDR release-43 `keyboards/windows`
LDML file: (1) read only `<keyMap>` without `modifiers` and
`<keyMap modifiers="shift">`; (2) each `<map iso="P" to="S"/>` whose P is
one of the 47 US positions gives S the US keycap of P, unshifted for the
base map and shifted for shift: E00–E12 `` `1234567890-= `` (shifted
`~!@#$%^&*()_+`), D01–D12 `qwertyuiop[]` (`QWERTYUIOP{}`), C01–C12
`asdfghjkl;'\` (`ASDFGHJKL:"|`; CLDR's C12 is the key right of `'`, the
ANSI backslash key), B01–B10 `zxcvbnm,./` (`ZXCVBNM<>?`); `B00` and
`A03` are ignored; XML entities and `\u{…}` are unescaped; a character
produced by both maps takes the base-map keycap, and within a map the
first occurrence wins; (3) `<transform from="F" to="T"/>` gives T the
concatenated keys of F's characters; a transform with a character that
has no keycap from (2) is ignored (the el file's `΄ `, `¨ ` and `΅ `,
whose space is `A03`); (4) a letter's keys are its direct keycap, else
its transform keys; a letter with neither fails. The
builder asserts `derive_layout(el-t-k0-windows.xml, the 36 letters)` =
`el_greek.tsv` and `derive_layout(ru-t-k0-windows.xml, а–я ё)` =
`ru_jcuken.tsv` (33/33), when the raws are present (§9.1).

### 7.3 Lexicon `tables/el_en_freedict.tsv`

From FreeDict ell-eng 2025.11.23 (§9.1), by the 07 §7 rus-eng rules and
the builder's own `parse_rus_eng_tei` / merge logic, with: headword class
`^[α-ωάέήίόύώϊϋΐΰ]+$` on the NFC `form/orth`; translations dropped if
empty or containing a character in U+0370–U+03FF or U+1F00–U+1FFF, `/` or
a tab (markup removed and en-normalized first, as for rus-eng). Format
as `ru_en_freedict.tsv`: `el<TAB>zipf_el_millis<TAB>en translations
('/'-joined)`, headwords in first-appearance order.
- **el→en list** (the list `en>el` hop indices point into): en Zipf
  descending in baked millis (`round(1000 × zipf_frequency(t, 'en'))`),
  ties lexicographic.
- **Zipf(el)** = `round(1000 × wordfreq.zipf_frequency(w, 'el'))`
  (wordfreq 3.1.1). This API form is pinned because it case-folds ς to
  σ; the exact-lookup dict of `get_frequency_dict('el')` (46,916 keys)
  has no ς key at all, so a dict lookup would give every final-ς word 0.
- **en→el** (derived at load): the reverse index, Zipf(el) descending,
  ties by code point.
- **Counts** (builder asserts): 41,714 TEI entries → 34,526 kept →
  34,405 distinct headwords → **34,383 with translations, 51,205
  translations**; fingerprints §1.7.
- **Goldens:** θάλασσα → [sea]; φίλος → [friend, mate, buddy] (Zipf 5.37,
  4.55, 4.40); **γάτα → [queen, cat]** (4.86, 4.78; a documented rank-0
  quirk); en→el cat → [γάτα, γάτος, γατί]. So en `cat` on (el, el_greek)
  is `g;ata` with `en>el` record index 1 of 2; `sea` is `u;alassa`,
  index 0 of 1; `friend` is `f;ilow`, index 0 of 3.

Hops `en>el` (a `ReversedEdge` of the el→en edge, as `en>ru`) and
`el>en`; pivots go through en (es→en→el, zh→en→el, ru→en→el). `el_en`
is loaded by its own loader, or by a helper shared with `ru_en` that is
introduced only after the `ru_en` fingerprints are in
`derived-order-v3.jsonl` (§1.7); the `ru_en` fingerprints must still
reproduce.

## 8. Toolkit, trace/1 and the no-solver boundary

Throughout §8, `{JSON string}` in an output form means
`json.dumps(text, ensure_ascii=False)` (JS `JSON.stringify` gives the
same text for every string with no lone surrogate).

### 8.1 The boundary

Every tool answers a question about one hypothesis on a layout the human
named (docs/03 §4, 07 §8). **Allowed:** `lookup --layout L`; `type
--layout L`; `trace` with a key; `layouts A B` for two named layouts; the
site workbench with a required layout. **Forbidden:** layout detection or
"which layouts accept this chunk"; lookup or type without a layout;
enumerating the splits of a stream; coherence or n-gram ranking;
"try every layout"; a trace that compares layouts or ranks alternative
readings. **Tests assert the absence:** the CLI's subcommands are exactly
those shipped so far — v2.0's `encode decode analyze layouts lookup`,
plus `type` (M13), `trace` (M14) and `key` (M14, only if kp1 shipped).
Each subcommand's options are v2.0's plus exactly these: `type --layout L`
(required) `--language X --zh-segmentation greedy|lattice --text-file F`
(§8.3); `layouts` takes 0–2 layout names (§8.4); `trace`: `--key PATH`
(or `--key-string KP1` if kp1 shipped; one required), `--ciphertext-file
F` or a positional ciphertext (one required), `--json` (§8.6); and, only
if kp1 shipped, `decode --key-string` (with `--key`, a required mutually
exclusive group), `encode --compact`, `key pack FILE [--no-hints]` and
`key unpack STRING --out PATH` (`--out` required) (§8.5); `analyze`
gains none.
`lookup` and `type` without `--layout`, and `layouts` with three or more
names, exit 2; `trace` without a key or without a ciphertext exits 2; a
scan of `keypath`'s public callables (names not starting with `_`)
finds none with an underscore-separated name part among `detect guess
solve solver rank ranked accepts` or containing `try_all` (any
allowlisted exception is justified in DECISIONS). The
analysis script's split *count* (`unit_parses`) is a measurement, not a
tool, and stays in `scripts/`.

### 8.2 lookup (extends 07 §8)

Cangjie/Quick: the generic reading line, `reading: ab / 日月` (reading =
the code, `romanized` = its radicals, §4.1), as lookup and trace print
every surface; `--gloss` uses CC-CEDICT. ETen: `ㄋㄧˇ / ni3`. Jyutping:
the syllable. ja_kana: the kana. vi and el: the word, size 1. A vi
rejection prints one fixed message per §6.5 condition, built only from
the chunk, D and E (`pyrepr` is §9.7's quoting; the example in (b) is
constant text, never derived from the chunk — lookup never suggests a
syllable, §8.1):
- (a) D undefined — VNI only, since on Telex every key is a letter:
  `key {pyrepr(k)} at position {i} cannot follow {pyrepr(prefix)} (VNI:
  a digit must follow the letter it marks)`, i the 0-based offset of k
  in the chunk and prefix the chunk before it; golden: `lookup --layout
  vi_vni vie55` → `key '5' at position 4 cannot follow 'vie5' (VNI: a
  digit must follow the letter it marks)`.
- (b) D(c) not in G: `D({chunk}) = {D} is not a syllable of G; canonical
  Telex types a vowel's tone key right after that vowel and its modifier
  key (e.g. việt = vieejt)`, on VNI `canonical VNI types … (e.g. việt =
  vie65t)`; golden: `lookup --layout vi_telex vieetj` → `D(vieetj) =
  viêtj is not a syllable of G; …`.
- (c) E(D(c)) ≠ c: `D({chunk}) = {D}, whose canonical keys are
  {E(D)}`. This is a guard that cannot fire: each cell's keys are its
  base, then its modifier, then its tone, which is exactly what E emits,
  so E(D(c)) = c whenever D(c) is defined (checked for this spec on every
  Telex chunk of length ≤ 5 and every VNI chunk of length ≤ 4); a test
  asserts that on the same chunks.

lookup never names another layout. Goldens:
`--layout zh_cangjie tgno` → 3 candidates `0:歡 1:莰 2:羑`;
`--layout zh_cangjie ykhaf` → 6; `--layout zh_quick of` → 62, `0:你`;
`keypath lookup tgno` exits 2. `analyze` flags every Cangjie or Quick
unit whose code contains `x` (codes that differ most across Cangjie
generations).

### 8.3 type

`keypath type --layout L [--language X] [--zh-segmentation
greedy|lattice] (TEXT | --text-file F)`. For each surface on L (narrowed
by `--language`), a header line `(language, L)`, then the surface's own
native encoder over `normalize(TEXT, language)` (keyed mode), one line
per output item in order: a unit → `{unit text} {keys} {index}/{size}`
(size = candidate count), or `{unit text} {keys} -` for a unit without
`homophone_index`; a tier-3 literal → `(literal: {JSON string})`.
Goldens: `type --layout zh_cangjie 明天` → `明 ab 0/1`, `天 mk 0/1`;
`--layout zh_quick` → `明 ab 0/14`, `天 mk 1/60`. `type` agrees with
`encode` on every unit of the round-trip corpora on every surface. No
`--layout`: exit 2. It never searches layouts or splits.

### 8.4 layouts A B

`keypath layouts A B` prints, for every key in the union of the two
alphabets (US order: the rows `` `1234567890-= ``, `qwertyuiop[]\`,
`asdfghjkl;'`, `zxcvbnm,./`, then their shifted keys in the same
order), `key  legendA  legendB` with `·` where a
layout lacks the key and a trailing ` *` where the legends differ, then
`N of M keys differ` (a key one layout lacks counts as differing). A
legend is what the key alone means on that layout: `LayoutInfo` gains
`legends: Mapping[str, str]` (key → legend), and a layout lacks a key
iff the key is not in the mapping. Default: every key of the layout's
alphabet is its own legend. Overrides:
- Dàqiān, ETen: the bopomofo symbol or tone mark (ETen `1` = ˙);
- Pinyin: `1`–`5` → `ˉ ˊ ˇ ˋ ˙`;
- Dubeolsik: the jamo, shifted keys included; ЙЦУКЕН: the letter;
- Cangjie and Quick: the radical of §4.1, `x` → 難 (`z` is absent);
- kana: the kana of the one-key row (shift layer included);
- VNI: `1`–`5` → the tone names `sắc`, `huyền`, `hỏi`, `ngã`, `nặng`;
  `6` → `âêô`, `7` → `ơư`, `8` → `ă`, `9` → `đ`;
- Greek: the letter, with the dead keys `;` → `΄`, `:` → `¨`, `W` → `΅`.

Every other key — Telex tone and modifier letters, es_accent and
ja_romaji digits, Jyutping digits, en_identity — is its own legend.
Goldens: `layouts zh_daqian zh_eten` → `41 of 43 keys differ`; only `3`
(ˇ) and `4` (ˋ) are unmarked. `layouts zh_pinyin zh_jyutping` → `6 of 32
keys differ` (`1`–`5` are tone marks against digits; Pinyin lacks
`6`).

### 8.5 kp1 commands

`keypath key pack FILE [--no-hints]` prints the kp1 line;
`keypath key unpack STRING --out K` (`--out` required) writes
`dumps_key(unpack(STRING))`; `keypath decode --key-string STRING` (`--key`
and `--key-string` form a required mutually exclusive group);
`keypath encode --compact` prints the kp1 string as a final line after
the leakage line. Errors are `KeyValidationError` messages, exit 1.

### 8.6 trace and trace/1

`keypath trace (--key PATH | --key-string KP1) (--ciphertext-file F |
CIPHERTEXT) [--json]` walks one (ciphertext, key) exactly as `decode`
does, failing where decode fails; no key or no ciphertext exits 2.
Python API (`keypath/trace.py`): `trace(ciphertext: str, key: dict) ->
dict` returns the trace/1 object and `render(obj: dict) -> str` its text
form; `build_data.py` calls these.

**trace/1 JSON** (`--json`: `json.dumps(obj, ensure_ascii=False,
indent=2)` + newline; field order as listed):

| object | fields |
|---|---|
| top | `format` = `"trace/1"`, `source`, `text` (decoded), `ciphertext`, `leak` [06 §6 leakage numerator (characters in tier-2 patches and tier-3 literals), `len(text)`], `residualBytes` (UTF-8 bytes of tier-3 literal texts and tier-2 patch texts), `segments` |
| segment | `language`, `layout`, `selector` (the key's `selector_mode`), `hops` (names without `translate:`), `words`, `span` [start, end) (ciphertext code-point offsets, end exclusive; start = end for a segment with no units), `hint` (iff the key has one) |
| literal word | `{"literal": text}` |
| unit word | `source` (the word's decoded text), `chain`, `units` |
| tier-2 word | `source` (the decoded word, `apply_patch(back, patch)`), `chain` = `[]` (it adds no key bits), `units`, `tier2` = {`engine`, `back` (mockmt-1 output), `patch`} — `tier2` last |
| chain entry (route order) | `lang` (target language of the hop), `word` (the word after the hop), `index` (the record), `count` (`len(backward(word))`) |
| unit | `keys`, `at` (absolute code-point offset of `keys` in the ciphertext), `reading`, `count` (candidate-set size, 1 on bijective surfaces), `head` (first ≤ 4 candidates), `index` (`homophone_index` or null), `selected`, `out`, `choice` |

`reading`, `count`, `head` and `selected` are
`surface.unit_candidates(keys, selector_mode)`'s `.reading`,
`len(.candidates)`, `.candidates[:4]` and `.selected` (0-based: the
typed selector digit − 1; null when none), exactly as the site fixtures
record them. `choice` is `unit_choice`'s n, or null. The rule lives in
the package, since `keypath.trace` must run from a non-editable install
(the site venv, §1.8 step 3): at M14 `READING_OPTION`, `unit_choice`
and the `Choice` type it returns move from `scripts/analysis.py` to
`keypath/trace.py` unchanged (mandated here, 07 §1.9 precedent), and
`scripts/analysis.py` imports them from `keypath.trace` and keeps no
copy. M16 adds `(ja, ja_kana)` to `keypath.trace.READING_OPTION` (§5).

**The site's Trace** (site SPEC §7.4) is trace/1 minus `format`,
`residualBytes`, `span`, `hint`, `tier2` and every unit's `choice`, plus
`surface` (the site id) as each segment's first field. Checked for this
spec against all 419 site trace fixtures: 419/419 equal.

**Key bits** = Σ log₂(n) over every unit `choice` and chain `count`, plus
8 × `residualBytes` — docs/09's key size exactly (checked: equal to
`scripts/analysis.walk_key` for challenges 01–06, e.g. 7.00 for 01).

**Text form.** A legend line `(from the ciphertext and the tables: keys,
readings, set sizes; from the key: unit lengths, #indices, hop records,
literals)`; per segment `segment {i} · ({language}, {layout}) ·
{selector}` (+ ` · hops a>b …`); per word `  word {j}: {source}` (i, j
1-based), then its hop lines in decode order `    {a}>{b}: {word} →
#{index} of {count} → {previous word} ({bits} bits)` (a tier-2 word has
instead `    mockmt-1: {back} → patch → {source}`), then its unit lines `    {keys} →
{reading}[ / {romanized}] → {choice} → {out} ({bits} bits)`, where choice
is `#{index} of {count}`, `selector {selected+1} of {count}`, or, for a
unit with no index: `kana of {count}` when its `choice` is not null (a
keyed ja unit left at its kana) and `identity` when it is null; literals
`  literal: {JSON string}`; last line `key bits {total} = index {Σ} +
residual {8×bytes}`. Bits print with 2 decimals. Goldens: challenge-01
shows `su3 → ㄋㄧˇ / ni3 → #0 of 32 → 你 (5.00 bits)`, `cl3 → ㄏㄠˇ / hao3
→ #0 of 4 → 好 (2.00 bits)` and `key bits 7.00`; "welcome home" (en→zh,
Dàqiān, `cj0u/6ru8`) shows `en>zh: 歡迎 → #1 of 2 → welcome (1.00 bits)`,
units 歡 `#0 of 18`, 迎 `#1 of 46`, and `en>zh: 家 → #0 of 6 → home
(2.58 bits)`, 家 `#0 of 34`.

## 9. Data, verification, packaging and the site

### 9.1 Pins and ladders

All sha256s re-fetched 2026-09-27. Raw files live in `tables/raw/`
(git-ignored), fetched by `scripts/fetch_raw.py`.

| source | pin | used for |
|---|---|---|
| Unihan 18.0.0 | `https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip`, 8,340,649 B, sha256 `4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e` ("final data files for version 18.0.0") | kCangjie, kCantonese |
| — extracted field lines | every data line — one matching `^U\+[0-9A-F]{4,6}\tkCangjie\t` — of `Unihan_DictionaryLikeData.txt`, in file order, each LF-terminated (29,189 lines; the header comment line `#<TAB>kCangjie` is not a data line): sha256 `fccf1261026d081605dd32c3d5b3fb92d46e76b46952dde822824875a02e0b9a`; the same rule for `kCantonese` in `Unihan_Readings.txt` (29,936 lines; header `#<TAB>kCantonese` excluded): `87513d07ef4cc8c92513937caa8e0b449e03e76f6d40aaa6ce75a8a881a5dfe6`. The builder asserts the line count before hashing | the raw pins the builder checks (`tables/raw/unihan-kCangjie.txt`, `…-kCantonese.txt`) |
| Unihan 17.0.0 (fallback) | `…/17.0.0/ucd/Unihan.zip`, 8,518,517 B, sha256 `f7a48b2b545acfaa77b2d607ae28747404ce02baefee16396c5d2d7a8ef34b5e`; its extracted field lines are byte-identical to 18.0.0's | same |
| libchewing `et.rs` | `chewing/libchewing@3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf` (2026-03-27) `src/editor/zhuyin_layout/et.rs`, sha256 `c425bf5a8d432086e29f7c3e7cbb22d962a6a41ba6442c19b586e7a9e154da4d`, LGPL-2.1-or-later (the commit's `Cargo.toml` `license` field and README) | ETen cross-check only |
| Mozc | `google/mozc@b9c3fcbd6d76b19649ef572324fa9da2559bc18e` (2026-09-25): `src/data/preedit/mac-kana.tsv` (84 lines) `e0a8535aeef495351deaf45f75806e45b02bf8ec6aa5782189b666ae6689b0fe`; `src/data/preedit/kana.tsv` (26 compositions) `4116a66ff0eecac7f1c9a65e561b5b674828818ac1b304df271e71fcef587892`; BSD-3-Clause (`LICENSE`) | the §5 Mozc check only |
| CLDR release-43 | tag object `10d6bfcfd385234d4a306ba47259addbbdbe3043` → commit `66d15bfc1b4762b38bf1330319534e237d4670a3`: `keyboards/windows/el-t-k0-windows.xml` `25399fc0cbffa33732e2e8e3c61ea1db307db1a505cb67b70164e9723e2a1bd5`, `…/ru-t-k0-windows.xml` `102f149d9553606d2d65cbfc0800d00da6fb07220d12915b988bd94db1485999` (404 at release-44 and main: pin the commit); `unicode-license.txt` at that commit (the Unicode, Inc. License Agreement – Data Files and Software, © 1991-2023, the pre-V3 text; sha256 `830ec6dd25a943b70a31d74caa56b08b34c35f5c9679fba664c1658712849271`) | Greek and ЙЦУКЕН derivation check only |
| FreeDict ell-eng 2025.11.23 | `https://download.freedict.org/dictionaries/ell-eng/2025.11.23/freedict-ell-eng-2025.11.23.src.tar.xz`, 873,576 B, sha256 `3a102b1a72b5b7773dcd3669bc14c3e5d0df04616b525dca96c82d0d79ab17ef`, sha512 `61b64a5a89cc32f42ae99d9de14c38b6683fcdacc645aa1693d2f37c5944e49ab1a221138442c7fda0369f05c586f45567560dc606786a66dc0be15ab2c70300` (as published in `freedict-database.json`); `ell-eng.tei` `c5476f83b7955755dc161a47c91aa4d6a9053b8781c9f3ffa3ec25435676d673`; CC BY-SA 3.0 (TEI `<availability>`) | `el_en_freedict.tsv` |
| FreeDict ell-eng 2024.10.10 (fallback) | same URL pattern, 821,736 B, sha256 `77e74a01b8af33e1b13966175195ec5f4151aad4dccf41caf0904e7c85f4432d`, sha512 `66e3cb3e5fbabc6d77579f20ee750b05820a847aa79d92c8bba764d31aab731ed474b5d4a7eeacdb67bf7f4c6a0ca0ae925c705cca7db6cdf03834111201ce1e` (its `.src.tar.xz.sha512` file); `ell-eng.tei` `48d3e51c5e41d2cd4b8f952b29b3bb2cce17644919129ed301be520f684337ab` (32,460 headwords, 48,659 translations; θάλασσα, φίλος, γάτα lists unchanged) | same |
| wordfreq 3.1.1 | already pinned (`requirements.txt`); `get_frequency_dict('vi')` 10,719 keys, `'el'` 46,916 | build-time ordering and coverage |

The two ell-eng rows are the `FreedictRelease` pins of `freedict-ell-eng`
in `scripts/fetch_raw.py`, as for rus-eng.

**Ladders** (06 §8 spirit, 07 §7 precedent): Unihan 18.0.0 → 17.0.0
(same field lines, and the VERSIONS.md block below is unchanged, so the
edition and every golden are unchanged) → no further fallback: the shape
and Jyutping surfaces are deferred and logged (their goldens depend on
it). ell-eng 2025.11.23 → 2024.10.10 (logged; §7.3 counts and `el_en`
fingerprints builder-measured) → `coverage: seed`. The three cross-check
sources (et.rs, Mozc, CLDR) are never table inputs: if one is missing or
off-pin, its check is skipped with a note and the authored table (this
spec) stands; the run that executed it is recorded. Unihan data is never
re-derived from `latest` (both fields are *Provisional* in UAX #38).

`VERSIONS.md` gains source blocks for Unihan and ell-eng (as rus-eng).
The Unihan block is constant text that never depends on the rung
fetched: url `https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip`,
release 18.0.0, license "Unicode License V3" with the sha256 of its
notice text (§9.2), the 18.0.0 zip sha256 (full, as pinned above), a
line `- fallback accepted: <the 17.0.0 url>, sha256 <the full 17.0.0
pin> (byte-identical field lines)`, and the two field-line sha256s as
the raw pins (the only bytes the builder checks). The rung
actually used is recorded in DECISIONS.md, not in VERSIONS.md. Authored
tables get a note line naming this spec and, where one exists, the
cross-check source and its sha256.

### 9.2 Licensing

`tables/LICENSES.md` rows (07 §7 test applies):

| table | derived from | license |
|---|---|---|
| `zh_cangjie.tsv`, `zh_jyutping.tsv` | Unihan kCangjie / kCantonese; character set and order from `zh_chars.tsv` | Unicode License V3 (codes, readings) and LGPL-2.1-or-later (set, order) |
| `zh_eten.tsv`, `ja_kana.tsv`, `vi_syllables.tsv`, `vi_telex.tsv`, `vi_vni.tsv`, `el_greek.tsv` | authored here, pinned by docs/10 | MIT |
| `el_en_freedict.tsv` | FreeDict ell-eng, ordered by wordfreq | CC BY-SA 3.0 (dictionary); CC BY-SA 4.0 (wordfreq data) |

**The Unicode License V3 notice.** The license grants its permissions
only if its copyright and permission notice appears with all copies or
in associated documentation, and the Unihan zip carries no license file.
So `tables/LICENSES.md`'s `## Source: Unihan …` block quotes that notice
verbatim in a fenced block, as fetched from
`https://www.unicode.org/license.txt` on 2026-09-27: 39 lines, first line
`UNICODE LICENSE V3`, "Copyright © 1991-2026 Unicode, Inc.", sha256
`e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96`
(also recorded in the Unihan block of VERSIONS.md, §9.1). A test asserts
its first line and line count, as for the hanja BSD-3 notice
(`tests/test_licenses.py`). The `## wordfreq 3.1.1` section of
LICENSES.md also names `el_en_freedict.tsv` (its Zipf(el) column and its
en-translation order, the `zipf_frequency` form of §7.3).

A "Cross-check sources (not table inputs)" section names et.rs
(LGPL-2.1-or-later), Mozc (BSD-3-Clause) and CLDR (Unicode, Inc. License
Agreement – Data Files and Software, release-43 text; not V3), none
committed or published. ETen and ja_kana reuse the zh_chars (LGPL) and
ja_skk (GPL-2.0-or-later) candidate layers.

**On the site** the rule is per file: every published `data/` or
`tests/fixtures/` file derived from a GPL or LGPL source is named, with
that source and the date of the change, in its directory's `NOTICE`.
`tools/build_data.py` gains a `SOURCES` map (path glob → the sources it
derives from); `NOTICES` and the site test both derive from it, and the
test asserts that each directory's NOTICE names every GPL/LGPL source of
every file in it (the NOTICE and DATA-LICENSES coverage test). Expected
`NOTICES` entries after v3.0 (new files in bold):
- `data`: hero.json, layouts.json, **quick.json, jyutping.json**
  (libchewing-data);
- **`data/cangjie`**, **`data/en/zh_cangjie`**, **`data/en/zh_jyutping`**
  (libchewing-data: character set and order);
- `data/challenges`: adds SKK-JISYO.L when a challenge on ja_romaji or
  ja_kana ships (M18), and every other GPL/LGPL source the pack reads;
- `tests/fixtures`: every GPL/LGPL source its fixtures derive from;
- the existing entries unchanged. Directories derived only from
  permissive or CC sources get no NOTICE: `data/en/el_greek`, like
  `data/en/ru_jcuken` today.

DATA-LICENSES gains a row for every new path; adds SKK-JISYO.L, Unihan
and FreeDict ell-eng to the `data/challenges/*.json` row when the pack
reads them; lists each new path, with what changed, under its source in
"Changes to the GPL and LGPL sources"; and gains `### Unihan` and
`### FreeDict ell-eng` sections, the latter as rus-eng (TEI
`<availability>` text and sourceDesc attribution). The site's
`LICENSES/Unicode-3.0.txt` holds the V3 notice text above; it is added to
the `texts` map of `tests/content.test.js` (checked for
`^UNICODE LICENSE V3`) and linked from the credits and from every
DATA-LICENSES row for `data/cangjie/`, `data/quick.json`,
`data/jyutping.json` and `data/en/{zh_cangjie,zh_jyutping}/`.
`LICENSES/Unicode.txt` stays the notice for `data/unicode14.json` only.

### 9.3 Builder

New targets (07 §1.8 write guard and verify mode apply): `zh_cangjie`,
`zh_jyutping` (raw: the Unihan field lines, input `zh_chars.tsv`);
`zh_eten`, `ja_kana` (the §5 Mozc check when present), `vi` (writes
`vi_syllables.tsv` and `vi_telex.tsv`), `vi_vni` (its own target, as
`ja_kana` is: output `vi_vni.tsv`, committed input the listed
`vi_syllables.tsv`, so it runs in a later builder invocation than `vi`),
`el_greek` (no raw input; cross-checks when present);
`el_en_freedict` (raw `ell-eng.tei`, tool wordfreq). Each asserts the
counts and fingerprints of §1.7 and §4–§7 before writing.

**Slippable tables.** Once the builder writes a table into
`VERSIONS.md`, the write guard refuses to rewrite it and 07 §1.7–§1.8
forbid dropping or re-hashing it. So a stretch or slippable item's table
(`vi_vni.tsv`, `ja_kana.tsv`) is built into `VERSIONS.md` only in the
commit that registers its surface, after that surface's goldens and
round trips pass against a scratch tables root (`--tables-dir` pointing
at a temporary copy until then). A deferred item adds no `VERSIONS.md`
entry. Once listed, a table is final: if the item is deferred after
that, the listed table ships unchanged and only the surface is deferred,
and it must later use exactly those bytes.

### 9.4 Conformance kit (`tests/conformance/`, additive)

Plain functions `check_surface(s)` and `check_hop(h)`, parametrized over
`registry.SURFACES` and `registry.HOPS` (a new surface needs no new test
code). The kit does not import or modify `scripts/analysis.py` (which the
§10 ritual keeps current separately). `Surface` gains one additive field
(mandated here, 07 §1.9 precedent), `units: Callable[[],
Iterable[tuple[str, int | None, str]]] | None = None`, yielding in a
fixed order every (keys, index or None, text) of the surface's finite
unit domain: for a homophone or shape surface each reading or code, typed
by its layout, with each candidate index and that candidate; for a
bijective or identity surface each symbol's keys, None and the symbol;
for ja_romaji and ja_kana each SKK reading's keys, None and the kana.
Every surface registered at v3.0 sets it (each v2.0 surface at M13, each
new one when it lands); a kit test asserts that. Checks: **registry**
(tail registered, `keyed` in modes, alphabet non-empty, no space, `\`
only on ja_kana, `units` set); **closure and identity**, exhaustive over
`units()` — every (reading or code, index) pair (Dàqiān, Pinyin, ETen
26,097 over 1,412 readings; hanja 28,472 over 555; Cangjie and Quick
18,687; Jyutping 18,378), every ko unit (11,223), ru letter (33), es
letter and variant, en letter, vi syllable (111,003), el letter (36), and
every SKK reading on ja_romaji and ja_kana (130,697) — keys ⊆ alphabet,
`decode_unit(keys)` with that index (or none) equals the text, and with
an index `unit_candidates(keys).candidates[index]` equals it too;
**seeded samples** (≥ 2,000) of SKK (reading, index) pairs, lexicon
headwords, and each hop's source words through `encode`/`decode`;
**random chunks** — 1,000 strings of length 1–8 over the surface's own
alphabet (these must reach the parser) and 1,000 over the union alphabet
(these exercise rejection): `unit_candidates` returns or raises a
`KeypathError`, nothing else. **Determinism:** every population is
materialized as a list in a fixed order before sampling, never sampled
from a set or frozenset (string hashing varies per process): alphabets
sorted by code point, SKK (reading, index) pairs and lexicon headwords in
table file order, each hop's source words in its forward-list order.
`check_surface` seeds `random.Random(20260927 + the surface's index in
_SURFACE_LIST)` (its kp1 ordinal, §1.3) and `check_hop`
`random.Random(20261927 + the hop's index in registry.HOPS order)`, both
orders append-only (§1.3). **The kit is tested:** a toy
surface with an alphabet leak, and one whose decode is not the inverse,
each fail it.

### 9.5 Seeded fuzz (`tests/test_fuzz.py`, stdlib only)

**fuzz-gen/1** (a case is a function of the seed, this version, the
registry lists and the tables; a failure prints all of them; any change
to the procedure is `fuzz-gen/2`):

```
def data_rows(name): return [l.rstrip("\n") for l in open(tables_dir() / name, encoding="utf-8")
                             if not l.startswith("#")]
VOCAB = {
 "zh": [l.split("\t")[0] for l in data_rows("zh_phrases.tsv")][:20000:7],
 "ja": [w for w in [l.split("\t")[1].split("/")[0] for l in data_rows("ja_skk.tsv")][:40000:13] if w]
       + ["ひらがな", "です", "カタカナ", "ねこ"],
 "en": "the cat sleeps on a warm mat while dogs run and children laugh water fire moon sun king queen love book city".split(),
 "es": "el gato duerme niño pingüino canta corazón agua año señor café".split(),
 "ko": "안녕하세요 한국어 사랑 물 불 달 해 고양이 ㅋㅋㅋ 빠르다 역사".split(),
 "ru": "привет хорошо ёжик кот собака вода огонь луна солнце чай".split(),
 "vi": "tôi có gì người việt nam hòa hoà thủy thuỷ xoong đường".split(),
 "el": "καλημέρα θάλασσα γάτα φίλος ωραίος καΐκι προϊόν ΟΔΟΣ ψυχή σκύλος".split(),
}
NOISE = list(" ,.!?-'0123456789") + ["\u3000", "é", "ß", "\U0001F600", "\u110F", "\u3165", "Ω", "й", "ㄅ"]
# REACH[src]: registered languages, registry order, that encode can route to
# from src, src included (vi reaches only vi; no other source reaches vi)
def routable(a, b):
    try: walk._hop_langs(a, b); return True      # [] when a == b
    except EncodeError: return False
REACH = {s: [L for L in registry.LANGUAGES if routable(s, L)] for s in registry.LANGUAGES}
rng = random.Random(seed); LANGS = list(registry.LANGUAGES)
src = rng.choice(LANGS); parts = []
for _ in range(rng.randint(1, 6)):
    parts.append(rng.choice(NOISE) if rng.random() < 0.15 else rng.choice(VOCAB[src]))
    if src in SPACED and rng.random() < 0.8: parts.append(" ")
text = "".join(parts); norm = normalize(text, src); segs = []; pos = 0
while pos < len(norm):
    n = rng.randint(1, len(norm) - pos)
    route = rng.choice(REACH[src]) if rng.random() < 0.4 else src
    layout = rng.choice(registry.layouts_for(route))
    spec = {"length": n, "route": route, "layout": layout}
    if "inline" in registry.surface(route, layout).selector_modes and rng.random() < 0.3:
        spec["selector_mode"] = "inline"
    if (src, route, layout) == ("en", "zh", "zh_daqian") and rng.random() < 0.3:
        spec["translation_mode"] = "free"
    if route == src == "zh" and rng.random() < 0.3: spec["zh_segmentation"] = "lattice"
    segs.append(spec); pos += n
```

**Pass:** `encode(text, src, segments=segs)` returns (any exception is a
failure), `decode(ciphertext, loads_key(dumps_key(key))) == norm`, and
from M14 the trace's `text == norm` and, if kp1 shipped,
`unpack(pack(key))` equals the key. CI runs seeds 0–1999;
`KEYPATH_FUZZ_CASES=N` also runs seeds 10,000 … 10,000+N−1. Measured
with this exact procedure on the v2.0 code (six languages, `REACH` = all
six for each): seeds 0–1999 pass, the kp1 round trip of §2.2 included,
in 11.3 s (the design prototype also passed seeds 90,000–91,499);
runtime at each milestone is builder-measured and recorded.

**Tamper fuzz** (seed 777, 5,000 attempts over the challenge keys and
the frozen corpus: set a random JSON path to one of `0 1 -1 2 10**6 1.5
True None "" "x" [] {} "zh" "keyed" "inline" "translate:en>zh" [0,1,"a"]
{"tier":1,"index":0}` (60%), delete it (20%), or shift an integer by
+1/−1/+2 (20%), plus a 20% chance of one ciphertext character flip):
only `KeypathError` subclasses may escape `decode`. Informative v2.0
baseline, measured with the design prototype: 4,269 effective mutations →
3,494 `KeyValidationError`, 606 `DecodeError`, 169 valid decodes, 0
others (§2.1's selector check touches only v2.1+ surfaces, which these
keys do not use). **kp1 mutation fuzz** (M14): 10,000 mutations with
`random.Random(20260927)` of the six §2.2 challenge strings in challenge
order, case n mutating string n mod 6 (substitute a base64url character,
delete one, or swap neighbours): **0 accepted**, all
`KeyValidationError` (informative: 9,567 effective in the design
prototype); every single-bit flip of challenge-01's 23 decoded bytes
(all 8 bits of each, 184) is rejected. The check's false-accept rate is
2⁻²⁴. The counts marked informative depend on enumeration details this
text does not pin; tests assert only the pass conditions, never the
counts. The mutation fuzz exercises the text layer and the check (a
lenient base64 decoder is caught only by chance: 2 of the 9,567
effective mutations in the design prototype; informative); the payload
rules are covered by `kp1-reject.jsonl` (§2.2).

### 9.6 Packaging and CI

07 §9 unchanged, plus: the wheel carries every new table; package
versions 2.1.0 … 2.6.0, 3.0.0; at v3.0 the wheel job also encodes 明 →
`ab` on zh_cangjie from outside the repo. CI stays offline after install
(wordfreq is never needed by tests).

### 9.7 The public site (from M14)

**Budget** (`tests/data.test.js`, `tests/budget.test.js`), recorded in
DECISIONS at M14. Measured at site commit `8c39782`: `data/` 3,765,127 B,
served 4,147,442 B, first view 85,651 B gz, largest data file 98,721 B gz
(`data/zh/core.json`).

| limit | v2.0 | from M14 |
|---|---|---|
| `data/` raw | 4.5 MiB (4,718,592 B) | **6 MiB (6,291,456 B)** |
| served total (all but tests, tools, .git, .venv, node_modules, `*.md`) | 5 MiB | **6.5 MiB (6,815,744 B)** |
| any data file, gzip -9 | 120 KiB (122,880 B) | unchanged |
| first view, gzip -9 | 160 KiB (163,840 B) | unchanged |
| first-view data files, gzip -9 | 20 KiB | unchanged |

Estimated additions: Cangjie lists 236,401 B raw / 105,208 gz, Quick
61,294 / 44,805, Jyutping 73,047 / 48,486, en→Cangjie rows ≈243 KB,
en→Jyutping ≈249 KB, en→el ≈290 KB, six challenges ≈30 KB — ≈1.18 MB,
over the v2.0 caps. Each site milestone records the real figures.

**Data rules.** Derive, don't duplicate: twin surfaces ship no row files.
- ETen rows = Dàqiān rows with each unit's keys remapped symbol by symbol
  (lens and indices equal);
- ja_kana rows = ja_romaji rows with keys = kana keys of
  `romaji_to_kana(keys)`, lens = [its length] (index, count, head equal);
- Quick rows = Cangjie rows recoded per unit to `quick(code)`, index =
  the character's position in the Quick list.

`build_data.py` asserts, for every vocabulary word, that the derived row
equals the row Python's own encode yields on that surface (and that the
same words have rows). Encodability is identical in each pair (same
readings; all SKK readings typeable on both; Cangjie and Quick cover the
same characters), which this assertion proves per build. Files:
`data/cangjie/{a..y}.json` (Cangjie lists sharded by first code letter),
`data/quick.json`, `data/jyutping.json`, `data/en/{zh_cangjie,
zh_jyutping, el_greek}/{a..z}.json`; key maps and the vi inventories go
in `data/layouts.json`. Never shipped: `ja_skk.tsv` (4,103,135 B),
`ja_en_jmdict.tsv` (13,089,478 B), `zh_en_cedict.tsv` (6,323,226 B), the
el→en lists (so el→X routes are refused on the site). Notices: §9.2.

**Registry and digests.** `data/registry.json` gains `kp1Languages` and
`kp1Surfaces` (the §2.2 ordinal lists, `[language, layout]` pairs in
`_SURFACE_LIST` order, which the per-language `surfaces` object cannot
express; a test checks them against `kp1-ordinals.jsonl`) and
`derivedRows: {"zh_eten": "zh_daqian", "zh_quick": "zh_cangjie",
"ja_kana": "ja_romaji"}` (each derived surface present once it is
registered). The `tests/data.test.js` shape test expects 26 row files
exactly for the `allowed.en` surfaces other than `en_identity` and the
keys of `derivedRows`, and none for those keys. New `digests.json`
lines, in the site SPEC §10.4 style (sha256 over UTF-8 lines sorted by
code point; recorded in the site SPEC in the same commit): `cangjie`
`char<TAB>code<TAB>idx`; `quick` `char<TAB>quick<TAB>idx`; `jyutping`
`char<TAB>reading<TAB>idx`; `vi` `syllable<TAB>telex[<TAB>vni]` over G;
`el` `letter<TAB>keys`.

**Workbench** (layout required, no default, no "any"): lookup of chunks
the hunter split with spaces → the same text as `keypath lookup --layout
L --top N` without `--gloss`; type → the same text as `keypath type
--layout L` (greedy segmentation). Layouts: zh_daqian, zh_pinyin,
zh_cangjie, zh_quick, ko_dubeolsik (ko and hanja), ru_jcuken, es_accent,
en_identity (M14); vi_telex [, vi_vni] (M15); zh_eten, zh_jyutping
(M16); el_greek (M17); a layout is added only once the workbench has
landed (§1.8), else it rides with it. No Japanese, no glosses. Parity:
≥ 500 lookup fixtures (including not-well-formed chunks) and ≥ 200 type
fixtures, covering every distinct violated-rule template of every
workbench surface with chunks containing `'`, `"`, both, and `\`.
- *Chunks.* A workbench chunk may contain only printable ASCII other
  than space (U+0021–U+007E); the site refuses any other character with
  its own message, and such chunks are not parity fixtures.
- *Quoting.* lookup's violated-rule texts interpolate values with
  Python's `repr`. Both sides implement it as one named function,
  `pyrepr(s)`, for s in U+0020–U+007E plus printable non-ASCII
  (readings and radicals, which `repr` leaves as they are): the
  delimiter is `"` if s contains `'` and no `"`, else `'`; `\` becomes
  `\\`; the delimiter is escaped (`\'`) when it is `'`. `build_data.py`
  asserts `pyrepr(x) == repr(x)` for every value interpolated into a
  fixture message.
- *No solver.* The workbench is reached only through `lookup({layout,
  chunks, top})` and `type({layout, text})`; both return `{ok: false,
  reason: "noLayout"}` when `layout` is absent or not a workbench layout.
  A test asserts that the keys of the engine object and the module's
  named exports equal a checked-in allowlist (`detect`, plaintext
  language detection, listed explicitly), and a second test calls every
  allowlisted function with the unsplit stream `tgnoyhvljmso` and no
  layout and asserts none returns an array of splits. Adding an export
  means updating the allowlist.

**`#walk` links.** `#walk=` + base64url(UTF-8 JSON `{"c": ciphertext,
"k": kp1}`), body matching `^[A-Za-z0-9_-]{1,8000}$` like `#try` and
`#puzzle` (one constant, shared by the parser and the share control).
The body decodes (with `share.js` `fromB64url`) to an object with `c`, a
string matching `^[\x21-\x7e]{1,6000}$`, and exactly one of `k` (kp1
text, trimmed of ASCII whitespace, then unpacked) or `j` (compact
`JSON.stringify` key text, separators `,` and `:`), and nothing else;
anything else is a malformed fragment and is ignored (site SPEC §4.8).
If kp1 is deferred (§10, M14), links carry `j`. A well-formed `#walk`
runs through the same decode path as "Walk one back": it decodes and
animates the walk, or shows that mode's refusal (`keyInvalid`, `tier2`,
`notCarried`, el→X) and no walk. The UI says that anyone with the link
can read the message (a spoiler test checks the copy). The control that
makes a link is disabled, with the message "This key is too long for a
link; download the key instead.", when the body would exceed 8,000
characters — never truncated (for example a 200-character zh_pinyin
message over `j`, as site vector edge-7413: 12,203 characters even with
compact key JSON; over `k` the same message fits, 2,155). The control is
also disabled, with the message "This message has nothing to type on the
keyboard, so there is no walk to share.", when the ciphertext is empty
(an all-tier-3 message, e.g. en `12 34 5` on en_identity or §6.6's
`xoong is of`), which the parser would reject. Every string taken from
a fragment reaches the DOM only as a text node or through `textContent`.

**Text rules.** `normalize.js` does `.normalize('NFC').toLowerCase()`
on whole strings, then `.normalize('NFC')` again for el (§3.2); a test
asserts `LOWER_OVERRIDES` stays empty (a per-code-point path would break
Final_Sigma) and that ΟΔΟΣ, ΣΟΦΟΣ, `Α.Σ.`, `ΑΣ1` normalize as in Python
(`οδος σοφος α.ς. ας1`, checked today), and `ΚΑΪ́ΚΙ` → `καΐκι` and
capital Ϋ + U+0301 → ΰ in both the Python and the JS suites; Final_Sigma
fixtures use only characters assigned in Unicode 14.0. `detect()`
classifies the plaintext a visitor types (never a ciphertext): it returns
`el` for any
Greek-script letter and `vi` for any of the 62 Vietnamese letters not
shared with Spanish (the 67 of §3.2 minus `á é í ó ú`), both before its
Spanish test: "tôi có gì" → vi; "có" alone stays es (the writer can pick
the language by hand).

**Keyboard pictures** extend `assets/js/ui/keyboard.js` (no new SVG
module): Cangjie radicals, ETen symbols, the Telex/VNI modifier and tone
legend, Greek dead keys; M16 adds `=` and `\` to `ROWS` and a kana shift
layer. `keyboard.js` gets one US shift map (`` ` ``→`~`, `1`→`!` …
`=`→`+`, `[`→`{`, `]`→`}`, `\`→`|`, `;`→`:`, `'`→`"`, `,`→`<`, `.`→`>`,
`/`→`?`, letters → uppercase) through which Dubeolsik, kana and Greek all
read shifted legends (replacing the Dubeolsik-only `/[qwertop]/` test);
legends are asserted from the tables (ETen `7` = ㄑ, kana `\` = む; Greek
Shift-`;` = dialytika, Shift-`W` = dialytika-tonos); no overflow at
360 px. The walk figure gains a Shape band (radicals under each
character).

## 10. Milestones and acceptance criteria

**Ritual (every milestone, 07 §10 plus §1.8):** `pytest -q` green
locally and in CI (3.11, 3.12, wheel job); `git diff --name-only
--diff-filter=DMRT v<prev> -- tables/ puzzles/ tests/golden/` lists
nothing but `tables/VERSIONS.md` (which only gains lines, 07 §1.8),
`tables/LICENSES.md` (which may be edited; 07 §7's test covers it) and
the §1.2 JSONL goldens; for each `tests/golden/*.jsonl` file F present at
v<prev>, `git show v<prev>:F` is a byte prefix of F (a pytest runs the
same check against the previous release tag); `tables/editions/v<tag>.md`
(a byte copy of `VERSIONS.md`) is committed in the tagged commit itself,
as at every tag v1.1–v2.0 (`tests/test_release.py` requires it; a
byte-identical edition is fine, as v1.4/v1.5/v2.0); a byte flip of
every new table (fresh temp root per table) makes decoding a key of that
edition fail naming the table; builder verify mode passes and the write
guard trips on every newly frozen table; package version bumped;
`demo/index.html` regenerated if `VERSIONS.md` or the registry changed;
docs/08 gains a section for each new layout with a worked example that
`tests/test_setting_guide.py` runs, and updates its surfaces,
fingerprint and joiner tables and its v2.0 solve-path erratum (§1.9);
`scripts/analysis.py` kept total (below); PROGRESS and DECISIONS
updated; the site standing rule from M14; annotated tag pushed last.

**analysis.py stays total.** `analyse()` requires its domain maps to
equal the registry, `build_runs()` encodes each corpus on every layout of
its language and `challenges()` globs every `puzzles/challenge-*`. So a
milestone that registers a surface or hop, or ships a challenge, keeps
`scripts/analysis.py` total in that milestone (mandated here, 07 §1.9
precedent) and then runs `scripts/analysis.py --write` and `--check`
(generated blocks only; the prose stays free of numbers):
- zh_cangjie, zh_quick (M13) and zh_jyutping (M16) enter
  `HOMOPHONE_DOMAINS` with a working domain: their codes or readings,
  typed as written;
- zh_eten and ja_kana (M16) enter it with Dàqiān's and romaji's reading
  domains typed by their own keystroke edges; their rows print like any
  surface's, and a test asserts their `SurfaceSizes` equal those of
  zh_daqian and ja_romaji; `keypath.trace.READING_OPTION` (§8.6) gains
  `(ja, ja_kana)`;
- vi_telex [, vi_vni] (M15; symbols: G) and el_greek (M17; the 36
  letters) enter `BIJECTIVE`;
- `en>el` (el headwords → translations) and `el>en` (English words → el
  candidates) enter `HOP_DOMAINS` (M17), each word list exactly the
  domain of its `edge.backward`;
- challenges 07–12 (M18) enter the challenge blocks through the glob.

The runtime is recorded in DECISIONS. **Sampling rule:** if `--check`
exceeds 60 s at a milestone, `scripts/analysis.py` switches sampling on
in code (a constant, never a per-run choice), from that milestone
through v3.0, logged in DECISIONS: every `HOMOPHONE_DOMAINS` reading
domain and `BIJECTIVE` symbol domain with more than 20,000 items (today
ja_romaji's 130,697 readings; later also ja_kana's 130,697 and
vi_telex's and vi_vni's 111,003 syllables) is measured on `sorted(random.Random(20260927).sample(D,
20000))`, where D is the domain as a list sorted by code point, and its
row's source text ends in `, sample of 20,000 of N`. Twins share the
sample (same readings, same seed), so the twin-equality tests stand.
Hop domains and corpora are never sampled.

**Slips.** A stretch or slippable item (VNI, kp1, kana, and the site's
workbench, Shape band and keyboard legends, §1.8) that is not green when
the rest of its milestone is, is deferred as a whole — to the later
milestone its slip rule names, else beyond v3.0 — and logged in
DECISIONS; never half-shipped, and its table is never listed (§9.3).
**Deferral propagates:** when an item is deferred beyond v3.0 (its slip
rule's last named milestone passes, or a §9.1 ladder ends in deferral),
every acceptance criterion that names it is dropped — in its own
milestone and every later one, including goldens, fingerprints, CLI
options, site features and work-order steps, docs/08 sections, docs/09
generated rows and telltale facts, and M18's suggested ladder. A
criterion over a list of layouts (M18's coverage list, M19's 歡迎家 block
and layout count) is read over the layouts registered at that tag, with
the dropped rows omitted and the remaining values unchanged. The DECISIONS
entry that defers the item lists each dropped criterion by milestone.
§1.3's appends and §3.3's union shrink to match: with kana deferred,
Amendment A never takes effect, `check_registry` keeps forbidding `\`
and the union is 54 symbols. A Unihan deferral leaves M13 as its
foundations only (Amendments B and C, the kit, the fuzz, `LICENSES.md`,
`derived-order-v3.jsonl`) and drops M14's Cangjie/Quick site work and
M16's Jyutping.

**M13 — Chinese by shape (tag v2.1).** Foundations, in this order:
this spec reviewed adversarially and logged; the v2.0 fingerprints of
§1.7 written to `derived-order-v3.jsonl` from the untouched v2.0 code;
Amendments B (§1.6) and C (§1.9), with the
docs/08 erratum. Then §9.4 kit (with `Surface.units`), §9.5 fuzz,
§4.1–4.2, §3.4, §2.1's selector check, §8.2–8.3, Unihan pins (§9.1),
`LICENSES.md` (§9.2), the new-map lines of `derived-order-v3.jsonl`
(§1.7), `scripts/analysis.py` and docs/09 (§10 ritual).

**Accept when:** the §4.1–4.2 goldens, split counts and builder
assertions pass; the v2.0 fingerprints and the two new fingerprints
reproduce; every Cangjie and Quick (code, index) pair passes the §9.4
identity check, and `encode` of its character re-encodes to the same
pair, except the four compatibility-ideograph pairs of §4.1, which
re-encode to their NFC twins (a test pins these four); no Cangjie or
Quick keystroke contains `z` or a digit; ㄅ, 〇 and 𢔶 (U+22536)
round-trip as tier-3; the zh round-trip corpus round-trips on both
surfaces; a message mixing Dàqiān, Cangjie and Quick segments
round-trips; ko→en→zh onto zh_cangjie round-trips; free mode and the
`readings` option raise on both; a hand-set `inline` key on either
raises `KeyValidationError`; the §8.2–8.3 lookup and type goldens pass
and `type` agrees with `encode`; the kit is collected for 10 surfaces
and 10 hops and its toy surfaces fail it; fuzz seeds 0–1999 pass with 0
failures; tamper fuzz lets only `KeypathError` escape; the §1.9 tests
are rewritten as mandated, and README's License notes and the catalog's
References name Unihan; `scripts/analysis.py --check` passes; the
demo decodes challenges 01–06 and the narrowed demo tests pass.

**M14 — the walk as data, in the browser (tag v2.2).** No table change
(`editions/v2.2.md` may equal v2.1). Private: §8.6 (`keypath/trace.py`),
§2.2 and §8.5 (`keypath/keycodec.py`), the kp1 JSONL goldens
(`kp1-ordinals.jsonl`, `kp1.jsonl`, `kp1-reject.jsonl`), trace/1 goldens
(`tests/golden/trace/<id>.json`, §1.2) for challenges 01–06 and 10
frozen-corpus keys (ja inline, tier-2, tier-3, a two-hop chain among
them). Site: §9.7 for Cangjie and Quick, kp1, `#walk`, workbench,
budget, notices (§9.2); `build_data.py` takes traces from
`keypath.trace.trace` (`py_trace` deleted only after parity). Work
order: trace, Cangjie/Quick parity, workbench, kp1. **Accept
when** — *kp1:* for all 108 keys `dumps_key(unpack(pack(K))) ==
dumps_key(K)`; `kp1.jsonl`'s first 8 lines are the §2.2 strings in the
printed order, and every line equals `pack` of the key at its
`source`/`path`; the ordinals equality test passes; `unpack` rejects
every `kp1-reject.jsonl` line with `KeyValidationError`; the four
accepted-but-refused strings unpack, pack back to themselves and are
refused by decode; the §9.5 kp1 mutation fuzz accepts 0; `unpack` given
an accepted-digest set with two synthetic digests sharing their first
6 bytes (`"ab" * 6 + "0" * 52` and `"ab" * 6 + "1" * 52`) raises
`KeyValidationError` naming both (no hash collision is constructed);
`pack` refuses a key with an extra field; `keypath key unpack` of
challenge-06's string equals its `key.json` byte for byte; `--no-hints`
strings decode to the same text; the edition-prefix uniqueness test
passes. *trace:* the §8.6 challenge-01 and "welcome home" lines; key
bits equal docs/09's for challenges 01–06; `keypath.trace` mapped to site
ids equals all 419 site trace fixtures. *Site* (`npm test` green with
e2e): JS kp1 equals Python kp1 for every fixture key and unpacks them;
JS unpack rejects every `kp1-reject.jsonl` line and accepts every
`kp1.jsonl` line, and unpacks the accepted-but-refused strings to
Python's key JSON while its decoder refuses them; JS unpack calls the
`validate_key` part of the split `checkKey` (§2.2), and `checkKey`
enforces §2.1 on zh_cangjie and zh_quick: a decode-error parity fixture
(a zh_cangjie key with `selector_mode` `inline`) is refused by both
decoders; `registry.json`'s `kp1Languages`/`kp1Surfaces` equal
`kp1-ordinals.jsonl`; JS Cangjie/Quick
encode and decode equal the Python fixtures and the digests match; e2e:
"welcome home" on Cangjie shows `tgnoyhvljmso`, on Quick `toyljo`; a
`#walk` link opened in a fresh context decodes and animates; one reject
vector pasted into "Walk one back" and one opened as `#walk` show the
refusal, not a key; a `#walk` whose hint and literal are `<img src=x
onerror=alert(1)>` creates no element, fires no dialog and makes no
request; the function behind the link control that builds a `#walk`
body, called with `j` for a 200-character zh_pinyin message (site
vector edge-7413), reports the body too long (and, only when kp1 is
deferred, the UI's link control is disabled for that message); an
empty-ciphertext message disables the control with its own message; the
parser rejects an 8,001-character body; a static test fails on
`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`,
`eval(` or `new Function` in `assets/js`;
challenge-06's kp1 pasted into "Walk one back" decodes; challenges 01–06
still reveal; workbench parity, quoting and allowlist tests (§9.7);
budget tests pass under the new caps; the NOTICE and DATA-LICENSES
coverage test passes; no request leaves the site's origin and no page
links to the private repository; `build_data.py --check`,
`copy_docs.py --check`, `node tools/check_links.mjs` pass; the §1.8
step (5) Pages check passes for the pushed site HEAD. *Private:*
DECISIONS records the budget and the kp1 layout; PROGRESS records the
standing rule. **Slip rules:** if kp1 is not green, it is deferred
beyond v3.0 as a whole: no kp1 goldens, no `key` subcommand, no
`--key-string` or `--compact`, §9.5's kp1 round trip and mutation fuzz
drop, `#walk` carries `j`, and M18's kp1 criterion drops. The workbench,
the Shape band and the keyboard legends slip per §1.8.

**M15 — letters that are tones (tag v2.3).** §3.2 and §6 (VNI a
stretch), §8.2's rejection texts, docs/08 "the Telex/English seam" (§6.5,
the oo rhymes included); site: Tiếng Việt as a source with Telex [and
VNI] chips, `detect()`, JS D and E with an exhaustive grammar digest, vi
in the workbench (if it has landed). **Accept when:** the §6.6 goldens,
seam goldens included, pass; for each shipped scheme all 111,003
syllables of G map to distinct key strings that D inverts, and the §1.7
fingerprints reproduce; hòa and hoà both round-trip with distinct keys;
the Telex/English seam round-trips: a vi-source message whose English
words are all in G (`the man can sing`, leakage 0) and one mixing
G-words with out-of-G English (`the cat sat on the mat`, leakage 13/22),
with key and leakage asserted; `xoong`, `voọc`, `is` and `of` as text are
tier-3 and round-trip; a vi message with three or more vi_telex segments
round-trips (with VNI: alternating Telex and VNI segments); encode raises
`EncodeError` naming the missing route for a vi-source segment routed to
en, ko or ru and for an en-, ko- or ru-source segment routed to vi, and
free mode raises; the §8.2 vi goldens pass (`vieetj` on vi_telex; with
VNI, `vie55`) and the test that E(D(c)) = c on the §8.2 chunks passes;
the §6.7 coverage share is ≤ 0.1% and recorded; SPACED and the
lowercased set gain vi (§1.9); site chips encode the goldens identically,
the JS digest equals Python's over G, "tôi có gì" is detected as vi; the
NOTICE and DATA-LICENSES coverage test passes. **Slip rule:** VNI is
deferred beyond v3.0 if not green (§9.3: `vi_vni.tsv` is then never
listed). Roadmap lines 670–671 (vi beside en_identity, ko and ru) are
superseded: vi is native-only (§6.5).

**M16 — same text, other keyboard (tag v2.4).** `zh_eten` (§4.3), then
`zh_jyutping` (§4.4), then `ja_kana` (§5, with Amendment A and §3.3's
shell set); `keypath layouts A B` (§8.4); docs/08 "keyboard twins and
puns" (how to prove a stretch well-formed on both named layouts,
coherent on one; the shell rules of §3.3 for kana); site chips with
derived ETen and kana rows and shipped Jyutping rows, `ROWS` additions,
the US shift map, ETen and Jyutping in the workbench (if it has landed).
**Accept when** — *ETen:* §4.3 goldens and fingerprints; indices equal
Dàqiān's across the zh round-trip corpus; `analyze` reports 32
candidates for `ne3`; a Dàqiān + ETen message round-trips; the §8.4
Dàqiān/ETen golden. *Jyutping:* §4.4 goldens and fingerprint; the §8.4
Pinyin/Jyutping golden; `analyze` reports
`nei5` 14, `zung1` 69, `jyu4` 113; every unit matches
`^[a-z]{1,6}[1-6]$`; the pun facts are tested; a Pinyin + Jyutping +
Cangjie message over one text round-trips. *Kana:* §5 goldens and
fingerprint; the §5 Mozc check passes (or is skipped with a note); all
130,697 readings type to distinct strings and parse back; every
JA_CORPUS key on ja_kana has exactly the word structure and indices of
the keyed ja_romaji key; inline raises `EncodeError` on encode, and a
hand-set inline ja_kana key (JSON, or kp1 flags bit 0) raises
`KeyValidationError`, including §5's `t3` negative golden; a ja_romaji +
ja_kana message round-trips, and so does one whose ciphertext has kana
`\` next to ЙЦУКЕН `[`, via `--ciphertext-file`; `check_registry`
allows `\` only in ja_kana; the §3.3 shell set is in force and the
docs/08 kana and twins examples pass its command test. *Site:* derived
rows equal the Python fixtures; legends asserted from the tables; no
overflow at 360 px; the NOTICE and DATA-LICENSES coverage test passes.
**Slip rule:** kana may slip into M17's time box (registered when it
lands, §1.3; `ja_kana.tsv` is listed only then, §9.3); if it is not green
at M17's tag, it is deferred beyond v3.0 (the ritual's propagation
applies).

**M17 — the accent before the letter (tag v2.5).** Language el (§3.2),
`el_greek` (§7.1), the CLDR check (§7.2), `el_en_freedict.tsv` and the
two hops (§7.3); docs/08 on the Greek hop's rank-0 quirks; site: el chip
with en→el rows, native el, el→X refused, Final_Sigma fixtures, a
dead-key keyboard picture. **Accept when:** the §7.1 goldens pass and the
36-letter map is tested exhaustively (fingerprint §1.7); the CLDR derivation reproduces
`el_greek.tsv` and `ru_jcuken.tsv`; the §7.3 counts, lists and
fingerprints hold; native el (≥ 2 words), el→en, en→el, es→en→el,
ru→en→el and zh→en→el round-trip; en `cat` encodes as `g;ata` with
index 1; a message with Greek `;` next to Dàqiān `;` round-trips;
`ΚΑΪ́ΚΙ` normalizes to `καΐκι` (one word, no tier-3 U+0301) and
normalization is idempotent over the el and vi fixtures (§3.2); SPACED
and the lowercased set gain el, and README's License notes and the
catalog's References name FreeDict ell-eng (§1.9); the `ru_en` fingerprints still
reproduce (§7.3); the site's Final_Sigma and second-NFC fixtures agree
with Python; the NOTICE and DATA-LICENSES coverage test passes.

**M18 — challenge pack II (tag v2.6).** No new tables (the v2.5 edition).
Challenges 07–11 and the meta 12, each `puzzles/challenge-NN/` with the
golden triple, README, `solve-path.md` (fairness checklist, Playtest
section) and `hints.json` (exactly 3 setter-written hints, revealed one
at a time on the site); each key's kp1 line is appended to `kp1.jsonl`
(if kp1 shipped). Suggested ladder: 07 Easy (a Cangjie line, the
radical keyboard as hint); 08 Medium (the Telex/English seam: English
words inside a Telex sentence — which a–z runs are syllables? — the rest
tier-3 within the leakage bound); 09 Medium (a keyboard pun: Dàqiān/ETen
or romaji/kana); 10 Hard (Quick, or Jyutping's `hou2` pun, plus a Greek
hop); 11 Expert (digits change meaning three times: kana, ETen/Dàqiān,
Jyutping). Every step a solve path requires must be checkable on the
public site: kana or Greek read from the keyboard pictures or the
el_greek workbench, and every hop candidate list and rank confirmed by
encoding the recovered English word on the playground (the shipped
`data/en/<layout>/` rows, e.g. en→ja_romaji, ja_kana, el_greek). So no
challenge in 07–12 uses a Japanese-source segment, an el→X route, or a
hop whose list the site does not ship (e.g. zh→en, ja→en).

**The meta.** Its material is extracted from the plaintexts of 07–11 by
a documented rule and is solvable with any 4 of the 5 plus the meta
hint. The rule declares each feeder's contribution as a slot with a
finite alphabet (e.g. `a`–`z`, or the `zh_chars.tsv` inventory) and a
fixed length. `tests/test_meta.py` loads a committed, pinned predicate
for the meta hint's constraint — a word list in `puzzles/challenge-12/`
with its source and sha256 recorded, or a list derived from a named
`tables/` file; no third-party word-frequency package is added for it.
For each feeder f of 07–11 the test blanks f's slot, enumerates every
value of its alphabet and length, and asserts the predicate accepts
exactly one completion, the true material. The solve path quotes the
test's output.

**Playtests.** Blind playtests, one per challenge, with only the public
site and earlier challenges; the solver may also use their own language
knowledge and a general bilingual dictionary, never KeyPath's CLI,
tables or repository. Each Playtest section records what the solver
used and whether the solver is a human or an agent; results are
recorded honestly (07/M11 protocol, `docs/design/m11-ladder.md`).

**Spoilers.** `scripts/check_spoilers.py` runs as a pre-push check during
M18 over the commits about to be pushed (`@{u}..HEAD`) and over every
`hints.json` at every commit. Tokens: NFC then `str.casefold`; a CJK run
is a maximal run of Han, kana or Hangul characters; an alphabetic word is
a maximal `[^\W\d_]+` run in Latin (Vietnamese included), Cyrillic or
Greek script. It fails on a CJK run of ≥ 4 characters, an alphabetic word
of ≥ 6 letters, or a sequence of ≥ 3 consecutive plaintext words of any
length, taken from a 07–12 plaintext, unless the string is in
`scripts/spoiler_allowlist.txt` (each line justified by one DECISIONS
entry). A test feeds it one synthetic leak and one synthetic innocent
message. Pushed history is never rewritten: a leak found after a push is
logged in DECISIONS and the affected challenge's plaintext is re-set
before the tag.

**Accept when:** per challenge, re-encoding reproduces the ciphertext
and the key (ignoring `keypath` and `tables_sha256`), decode equals the
plaintext, `pack(key)` equals its `kp1.jsonl` line, leakage < 0.05, and
a test recomputes every candidate list, rank, split count and gloss its
solve path quotes from `tables/` and asserts that each list comes from
rows the site ships; across the pack the layouts cover zh_cangjie,
zh_quick, vi_telex, zh_eten, ja_kana, zh_jyutping and el_greek with at
least one el hop; every pun stretch is proven well-formed on both named
layouts with each reading recorded; the meta test passes; the spoiler
check passes on the final unpushed range and on all hints; hint spoiler
tests show nothing before a click; every Playtest section is present;
docs/08 commands run; challenges 01–06 and existing goldens are
unchanged; README's challenge list and pack sentence, the
`test_v2_docs.py` pack assertions (12 challenges, ladder 01–12), docs/08's
pack tables and their tests (§1.9) and docs/09's regenerated blocks
cover challenges 01–12 in this milestone; the site's `npm test` is green
with 12 challenges; the NOTICE and DATA-LICENSES coverage test passes
(SKK-JISYO.L in `data/challenges/NOTICE` if a ja challenge ships); the
private demo still covers 01–06 only.

**M19 — where the ambiguity lives (tag v3.0).** The §10 ritual has kept
`scripts/analysis.py` total and docs/09's existing blocks current since
M13 (candidate sets for zh_cangjie, zh_quick, zh_jyutping, zh_eten and
ja_kana, with the twin-equality tests; bijective rows for el_greek (36)
and vi_telex [, vi_vni] (G); el↔en hop lists; challenges 01–12). M19
adds the new generated blocks (locked by `test_analysis.py`; no number
outside a block): "where the ambiguity lives": key bits per character
against unit-boundary bits per character on the zh corpus for Dàqiān, Pinyin,
hanja, ETen, Jyutping, Cangjie and Quick; kp1 length against key-JSON
bytes for every shipped key; a telltale table of facts the tables prove
(Cangjie/Quick type only `a`–`y` and never `x` alone; ETen never `5 6`,
Dàqiān never `' =`; kana `[` `]` follow only a base kana with that form
and `\` occurs only on kana; Jyutping units end in `1`–`6`, Pinyin in
`1`–`5`; Greek never types `q` and `; : W` precede only vowel keys; Telex
`w` follows only `a o u`), with corpus observations labelled as such.
Docs: README, `docs/catalog-entry.md`, docs/05 updated (8 languages,
14–15 layouts, kp1, trace, workbench), every README command run by
tests; v3.0 prose tests replace the §1.9 README, catalog and docs/05
snapshot tests; public material links only public URLs (the catalog's
link to the private repository, line 120 at v2.0, becomes the site
URL); "public
browser engine; reference implementation private"; the private README's
badge, `pip install git+…` and clone lines (3, 78, 83) stay, labelled
private. A final adversarial review (compatibility, round-trip and
parity, data and notices, linguistic correctness, fairness and the
no-solver boundary, robustness of kp1/`#walk`/Telex, docs honesty).
**Accept when:** `scripts/analysis.py --check` passes (runtime
builder-measured and recorded; the §10 sampling rule in force if it
has exceeded 60 s);
a generated block shows 歡迎家 on the seven Chinese keyboards with these values —
Dàqiān `cj0u/6ru8` 14.78 key bits, 16 parses (4.00 bits); ETen
`hx8e-2gea` 14.78, 16 (4.00 bits); Pinyin
`huan1ying2jia1` 14.78, 1; hanja `ghksdudrk` 21.06, 1; Jyutping
`fun1jing4gaa1` 14.65, 1; Quick `toyljo` 15.99, 13 (3.70 bits); Cangjie
`tgnoyhvljmso` 1.58, 180 (7.49 bits); README and catalog commands print
what they show; a site test rejects any private-repository link in the
copied catalog; every edition v1.0–v3.0 verifies and challenges 01–12 and
all goldens decode byte-identically; CI is green at the tag (`gh run
list`); the site's `npm test` passes and the §1.8 step (5) Pages check
passes for the pushed site HEAD (or, during an outage, is deferred by
§1.8's M19 rule); review findings and dispositions are in
DECISIONS; package 3.0.0,
`tables/editions/v3.0.md`, the site footer reads keypath 3.0.0; PROGRESS
says "COMPLETE (v3.0)" with verification commands (with the "— Pages
build pending" suffix and poll command only under that rule); tag v3.0
pushed. Late
review fixes land after the tag; a pushed tag never moves.
