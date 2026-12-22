# tables/LICENSES.md — licenses of the table sources

Every processed table in this directory derives from the sources below
(or is authored here), and carries that source's license. This file
records each source's license. It ships with the tables (docs/07 §7,
§9). It is **not** a manifest and is not listed in `VERSIONS.md`.
`tests/test_licenses.py` fails if any `## Source:` block of
`VERSIONS.md` or of an edition in `editions/` lacks a `license:` line or
is missing here. Exact provenance (URLs, commits, raw sha256 pins) is in
`VERSIONS.md`.

| table | derived from | license |
|-------|--------------|---------|
| `zh_chars.tsv`, `zh_phrases.tsv` | libchewing-data | LGPL-2.1-or-later |
| `zh_en_cedict.tsv` | CC-CEDICT (the table keeps only entries whose characters are in libchewing-data) | CC BY-SA 4.0 |
| `ja_skk.tsv` | SKK-JISYO.L | GPL-2.0-or-later |
| `ja_en_jmdict.tsv` | JMdict via jmdict-simplified | CC BY-SA 4.0 |
| `es_en_freedict.tsv` | FreeDict spa-eng, ordered by wordfreq data | GPL-2.0-or-later (dictionary); CC BY-SA 4.0 (wordfreq data) |
| `zh_daqian.tsv`, `ja_romaji.tsv`, `es_accent.tsv` | authored here: keyboard layouts pinned by docs/06 §3, §4 | MIT (the project `LICENSE`) |
| `zh_pinyin.tsv` | the syllable inventory of `zh_chars.tsv` (libchewing-data), spelled by the Hanyu Pinyin rules pinned in docs/07 §5 | LGPL-2.1-or-later (a derivative of libchewing-data's syllable list); the spelling rules are MIT |
| `ko_dubeolsik.tsv` | authored here: the Dubeolsik keyboard layout pinned by docs/07 §6 | MIT (the project `LICENSE`) |
| `ko_hanja.tsv`, `ko_hanja_readings.tsv` | libhangul `data/hanja/hanja.txt` (the single-character entries; the reading choice computed from all entries by the rules of docs/07 §6) | BSD-3-Clause (the file's own header) |
| `ko_en_kengdic.tsv` | kengdic, ordered by wordfreq data | LGPL-2.0-or-later (dictionary); CC BY-SA 4.0 (wordfreq data) |
| `ru_jcuken.tsv` | authored here: the ЙЦУКЕН keyboard layout (Windows Russian, KLID 00000419) pinned by docs/07 §7 | MIT (the project `LICENSE`) |
| `ru_en_freedict.tsv` | FreeDict rus-eng 2025.11.23 (WikDict, from Wiktionary via DBnary), ordered by wordfreq data | CC BY-SA 3.0 (dictionary); CC BY-SA 4.0 (wordfreq data) |
| `zh_cangjie.tsv`, `zh_jyutping.tsv` | Unihan kCangjie / kCantonese; character set and order from `zh_chars.tsv` | Unicode License V3 (codes, readings) and LGPL-2.1-or-later (set, order) |
| `vi_syllables.tsv`, `vi_telex.tsv` | authored here, pinned by docs/10 (§6.2: the Vietnamese syllable grammar; §6.1: the Telex key table) | MIT (the project `LICENSE`) |
| `vi_vni.tsv` | authored here, pinned by docs/10 (§6.1: the VNI key table, typed over the §6.2 grammar) | MIT (the project `LICENSE`) |
| `zh_eten.tsv` | authored here, pinned by docs/10 (§4.3: the ETen Bopomofo key map; cross-checked against libchewing's et.rs, below) | MIT (the project `LICENSE`) |
| `ja_kana.tsv` | authored here, pinned by docs/10 (§5: the JIS kana key map at US key positions; cross-checked against Mozc's macOS kana table and its compositions, below) | MIT (the project `LICENSE`) |
| `el_greek.tsv` | authored here, pinned by docs/10 (§7.1: the Windows Greek key map, KLID 00000408, at US key positions; cross-checked against CLDR release-43's Windows keyboard files, below) | MIT (the project `LICENSE`) |
| `el_en_freedict.tsv` | FreeDict ell-eng 2025.11.23 (WikDict, from Wiktionary via DBnary), ordered by wordfreq data | CC BY-SA 3.0 (dictionary); CC BY-SA 4.0 (wordfreq data) |

## Source: libchewing-data (zh readings, frequencies, phrases)

- tables: `zh_chars.tsv`, `zh_phrases.tsv`; also the character set and
  row order of `zh_cangjie.tsv` and `zh_jyutping.tsv` (their codes and
  readings are Unihan's, below)
- license: LGPL-2.1-or-later (GNU Lesser General Public License v2.1 or
  any later version). The raw `dict/chewing/word.csv` and `tsi.csv`
  declare it in their own header rows: `dc:license,LGPL-2.1-or-later`,
  `dc:rights,Copyright (c) 2025 libchewing Core Team`.
- upstream: https://github.com/chewing/libchewing-data

## Source: CC-CEDICT via MDBG (zh↔en lexicon)

- tables: `zh_en_cedict.tsv`
- license: CC BY-SA 4.0 (Creative Commons Attribution-ShareAlike 4.0
  International, https://creativecommons.org/licenses/by-sa/4.0/), as
  stated in the file header of `cedict_ts.u8`.
- attribution (from that header): "CC-CEDICT. Community maintained free
  Chinese-English dictionary. Published by MDBG." Referenced works:
  "CEDICT - Copyright (C) 1997, 1998 Paul Andrew Denisowski".
- upstream: https://www.mdbg.net/chinese/dictionary?page=cc-cedict

## Source: SKK-JISYO.L (ja reading -> word candidates)

- tables: `ja_skk.tsv`
- license: GPL-2.0-or-later. From the dictionary's own header: "This
  dictionary is free software; you can redistribute it and/or modify it
  under the terms of the GNU General Public License as published by the
  Free Software Foundation; either version 2, or (at your option) any
  later version."
- copyright (from that header): Copyright (C) 1988-1995, 1997,
  1999-2014 Masahiko Sato, Hironobu Takahashi, Masahiro Doteguchi, Miki
  Inooka, Yukiyoshi Kameyama, Akihiko Sasaki, Dai Ando, Junichi Okukawa,
  Katsushi Sato and Nobuhiro Yamagishi, NAKAJIMA Mikio, MITA Yuusuke,
  SKK Development Team.
- upstream: https://github.com/skk-dev/dict

## Source: jmdict-simplified (ja↔en)

- tables: `ja_en_jmdict.tsv`
- license: CC BY-SA 4.0. JMdict is the property of the Electronic
  Dictionary Research and Development Group (EDRDG) and is used in
  conformance with the Group's licence
  (https://www.edrdg.org/edrdg/licence.html), which applies CC BY-SA
  4.0. jmdict-simplified's JSON release redistributes JMdict under the
  same terms.
- upstream: https://github.com/scriptin/jmdict-simplified

## Source: FreeDict spa-eng (es↔en; en→es derived as reverse index)

- tables: `es_en_freedict.tsv`
- license: GPL-2.0-or-later. `VERSIONS.md` records this as "GPL
  (FreeDict)". The exact `<availability status="free">` text of the TEI
  header of the pinned `spa-eng.tei` (edition 0.3.1, 2019-04-30) follows,
  one paragraph per line with whitespace collapsed:

  > Copyright (C) 1999-2019 by various authors listed below.
  >
  > Available under the terms of the GNU General Public License ver. 2.0 and any later version.
  >
  > This program is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation; either version 2 of the License, or (at your option) any later version.
  >
  > This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
  >
  > You should have received a copy of the GNU General Public License along with this program; if not, write to the Free Software Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

- authors "listed below" in that header (its revision history): Horst
  Eyermann, Michael Bunk, Piotr Bański, Sebastian Humenda, Tom Green.
  The data was originally generated from Ergane (http://www.travlang.com/).
- upstream: https://github.com/freedict/fd-dictionaries

## Source: libhangul hanja.txt (hangul -> hanja candidates, glosses)

- tables: `ko_hanja.tsv`, `ko_hanja_readings.tsv`
- license: BSD-3-Clause. The tables derive from `data/hanja/hanja.txt`
  only, which carries its own license in its header comment (libhangul's
  library code is LGPL-2.1, per its `COPYING`; the data file is licensed
  by its header). Condition 2 asks a redistribution in binary form to
  reproduce the notice, so here it is, verbatim from the header of the
  pinned file (the `# ` comment prefix removed):

```text
Copyright (c) 2005,2006 Choe Hwanjin
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.
3. Neither the name of the author nor the names of its contributors
   may be used to endorse or promote products derived from this software
   without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

- upstream: https://github.com/libhangul/libhangul

## Source: kengdic (ko↔en lexicon)

- tables: `ko_en_kengdic.tsv`
- license: LGPL-2.0-or-later (GNU Library General Public License v2.0 or
  any later version). The pinned commit's two license statements
  disagree, and this is the one option both offer:
  - `README.md`: "The Kengdic data is released under dual licenses: users
    may choose to use [MPL 2.0](http://www.mozilla.org/MPL/2.0/) or the
    [LGPL](https://www.gnu.org/licenses/old-licenses/lgpl-2.0.en.html),
    version 2.0 or later."
  - `datapackage.json` `licenses`: `CC-BY-SA-3.0` (Creative Commons
    Attribution-ShareAlike 3.0 Unported) and `LGPL-2.0` (GNU Library
    General Public License, version 2.0).
- attribution: "Kengdic is a large, open Korean/English dictionary
  database created by Joe Speigle. It was originally hosted by Joe at
  ezcorean.com." (`README.md` at the pinned commit).
- upstream: https://github.com/garfieldnate/kengdic

## Source: FreeDict rus-eng (ru↔en; en→ru derived as reverse index)

- tables: `ru_en_freedict.tsv`
- license: CC BY-SA 3.0 (Creative Commons Attribution-ShareAlike 3.0
  Unported, https://creativecommons.org/licenses/by-sa/3.0/legalcode).
  The exact `<availability status="free">` text of the TEI header of the
  pinned `rus-eng.tei` (release 2025.11.23), one paragraph per line with
  whitespace collapsed; its `<ref>` points at the legal code above:

```text
Licensed under the Creative Commons Attribution-ShareAlike 3.0 Unported license
```

- attribution: the TEI header's `<sourceDesc>`, likewise:

```text
Automatic creation of this bilingual dictionary by WikDict.
Base data from Wiktionary.org via DBnary.
```

  Its links: WikDict http://www.wikdict.com/, Wiktionary
  https://www.wiktionary.org/, DBnary http://kaiko.getalp.org/about-dbnary/.
  Maintainer and publisher (TEI header): Karl Bartel. The release
  tarball's `COPYING` is the CC BY-SA 3.0 legal code.
- upstream: https://freedict.org/ (releases:
  https://download.freedict.org/dictionaries/rus-eng/)

## Source: Unihan (Cangjie codes, Cantonese readings)

- tables: `zh_cangjie.tsv` (the kCangjie codes, lowercased) and
  `zh_jyutping.tsv` (the kCantonese readings, as written; docs/10 §4.4);
  their character set and row order are `zh_chars.tsv`'s, from
  libchewing-data above.
- license: Unicode License V3 (SPDX `Unicode-3.0`). It grants its
  permissions only if its copyright and permission notice appears with
  all copies of the data or in associated documentation, and
  `Unihan.zip` carries no license file of its own. So here is the notice,
  verbatim as fetched from https://www.unicode.org/license.txt on
  2026-09-27 (39 lines, sha256
  `e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96`,
  also recorded in the Unihan block of `VERSIONS.md`; docs/10 §9.2):

```text
UNICODE LICENSE V3

COPYRIGHT AND PERMISSION NOTICE

Copyright © 1991-2026 Unicode, Inc.

NOTICE TO USER: Carefully read the following legal agreement. BY
DOWNLOADING, INSTALLING, COPYING OR OTHERWISE USING DATA FILES, AND/OR
SOFTWARE, YOU UNEQUIVOCALLY ACCEPT, AND AGREE TO BE BOUND BY, ALL OF THE
TERMS AND CONDITIONS OF THIS AGREEMENT. IF YOU DO NOT AGREE, DO NOT
DOWNLOAD, INSTALL, COPY, DISTRIBUTE OR USE THE DATA FILES OR SOFTWARE.

Permission is hereby granted, free of charge, to any person obtaining a
copy of data files and any associated documentation (the "Data Files") or
software and any associated documentation (the "Software") to deal in the
Data Files or Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, and/or sell
copies of the Data Files or Software, and to permit persons to whom the
Data Files or Software are furnished to do so, provided that either (a)
this copyright and permission notice appear with all copies of the Data
Files or Software, or (b) this copyright and permission notice appear in
associated Documentation.

THE DATA FILES AND SOFTWARE ARE PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT OF
THIRD PARTY RIGHTS.

IN NO EVENT SHALL THE COPYRIGHT HOLDER OR HOLDERS INCLUDED IN THIS NOTICE
BE LIABLE FOR ANY CLAIM, OR ANY SPECIAL INDIRECT OR CONSEQUENTIAL DAMAGES,
OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION,
ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THE DATA
FILES OR SOFTWARE.

Except as contained in this notice, the name of a copyright holder shall
not be used in advertising or otherwise to promote the sale, use or other
dealings in these Data Files or Software without prior written
authorization of the copyright holder.
```

- data: the Unicode Han Database (Unihan, UAX #38), release 18.0.0. Its
  kCangjie and kCantonese fields are *Provisional*, so the tables derive
  from the pinned release, never from `latest`. The 17.0.0 release is an
  accepted fallback: its field lines are byte-identical (docs/10 §9.1).
- upstream: https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip
  (documentation: https://www.unicode.org/reports/tr38/)

## Source: FreeDict ell-eng (el↔en; en→el derived as reverse index)

- tables: `el_en_freedict.tsv`
- license: CC BY-SA 3.0 (Creative Commons Attribution-ShareAlike 3.0
  Unported, https://creativecommons.org/licenses/by-sa/3.0/legalcode).
  The exact `<availability status="free">` text of the TEI header of the
  pinned `ell-eng.tei` (release 2025.11.23), one paragraph per line with
  whitespace collapsed; its `<ref>` points at the legal code above:

```text
Licensed under the Creative Commons Attribution-ShareAlike 3.0 Unported license
```

- attribution: the TEI header's `<sourceDesc>`, likewise:

```text
Automatic creation of this bilingual dictionary by WikDict.
Base data from Wiktionary.org via DBnary.
```

  Its links: WikDict http://www.wikdict.com/, Wiktionary
  https://www.wiktionary.org/, DBnary http://kaiko.getalp.org/about-dbnary/.
  Maintainer and publisher (TEI header): Karl Bartel. The release
  tarball's `COPYING` is the CC BY-SA 3.0 legal code.
- upstream: https://freedict.org/ (releases:
  https://download.freedict.org/dictionaries/ell-eng/)

## wordfreq 3.1.1 (frequency data baked into `es_en_freedict.tsv`, `ko_en_kengdic.tsv`, `ru_en_freedict.tsv` and `el_en_freedict.tsv`)

VERSIONS.md has no `## Source:` block for wordfreq. It appears as the
spa-eng, kengdic, rus-eng and ell-eng blocks' `ordering:` lines. Its Zipf
frequencies are baked into `es_en_freedict.tsv` (the es Zipf column, and
the order of the en translations), into `ko_en_kengdic.tsv` (the
Zipf(ko) column, from `get_frequency_dict('ko', 'best')` by exact
lookup), into `ru_en_freedict.tsv` (the Zipf(ru) column, and the
order of the en translations) and into `el_en_freedict.tsv` (the Zipf(el)
column, `round(1000 × zipf_frequency(w, 'el'))`, the API form, which
folds ς to σ, and the order of the en translations; docs/10 §7.3).
wordfreq runs only at build time. It is never shipped or imported at
runtime.

- license: the wordfreq **data** is CC BY-SA 4.0; the wordfreq **code**
  is Apache-2.0. From wordfreq's README: "`wordfreq` is freely
  redistributable under the Apache license (see `LICENSE.txt`), and it
  includes data files that may be redistributed under a Creative Commons
  Attribution-ShareAlike 4.0 license
  (<https://creativecommons.org/licenses/by-sa/4.0/>)."
- upstream: https://github.com/rspeer/wordfreq
- creator: Robyn Speer. Citation, as wordfreq's README asks: Robyn
  Speer. (2022). rspeer/wordfreq: v3.0 (v3.0.2). Zenodo.
  https://doi.org/10.5281/zenodo.7199437
- wordfreq's data derives from, and its README asks users to credit:
  the Leeds Internet Corpus (University of Leeds Centre for Translation
  Studies), Wikipedia, ParaCrawl, OPUS OpenSubtitles 2018 (data from the
  OpenSubtitles project), the SUBTLEX word lists by Marc Brysbaert et al.
  (SUBTLEX is freely available data), and word counts from the streaming
  Twitter API. Its README's "Citations to work that wordfreq is built
  on" gives the full references. (Added 2026-10-01, outside review.)

## Tables authored in this repository

`zh_daqian.tsv`, `ja_romaji.tsv` and `es_accent.tsv` are keyboard
layouts pinned by `docs/06-build-spec.md` §3, §4.1 and §4.2. They are
emitted by `scripts/build_tables.py` from constants in that script, not
derived from any upstream data. They are covered by the project's MIT
license (`LICENSE`).

`ko_dubeolsik.tsv` (M9) is the Dubeolsik (KS X 5002) key map pinned by
`docs/07-extensions-spec.md` §6, emitted from a constant in
`scripts/build_tables.py`; MIT like the other layouts.

`ru_jcuken.tsv` (M10) is the ЙЦУКЕН key map (Windows "Russian", KLID
00000419, on US key positions) pinned by `docs/07-extensions-spec.md`
§7, emitted from a constant in `scripts/build_tables.py`; MIT like the
other layouts.

`zh_pinyin.tsv` (M8) lists every bopomofo base syllable of `zh_chars.tsv`
with its Hanyu Pinyin spelling. The syllables come from libchewing-data;
the spellings come from rules pinned by `docs/07-extensions-spec.md` §5
and written as constants in `scripts/build_tables.py`. CC-CEDICT is used
only to *check* those rules at build time; no CC-CEDICT data enters the
table.

`vi_syllables.tsv` and `vi_telex.tsv` (M15) are authored here, emitted
from constants in `scripts/build_tables.py`: the onsets, nuclei and codas
of the Vietnamese syllable grammar pinned by `docs/10-v3-spec.md` §6.2,
and the Telex key table of §6.1. They derive from no upstream data.
wordfreq's vi list is used only to *check* the grammar's coverage at
build time (§6.7); none of its data enters either table. MIT like the
other layouts.

`vi_vni.tsv` (M15) is authored here too, emitted from a constant in
`scripts/build_tables.py`: the VNI key table of `docs/10-v3-spec.md`
§6.1, typed over the grammar of `vi_syllables.tsv`. It derives from no
upstream data. MIT like the other layouts.

`zh_eten.tsv` (M16) is authored here too, emitted from a constant in
`scripts/build_tables.py`: the ETen (倚天) Bopomofo key map pinned by
`docs/10-v3-spec.md` §4.3, in `zh_daqian.tsv`'s format and row order.
libchewing's `et.rs` is used only to *check* it at build time (next
section); nothing of that file enters the table. The surface typed on it
reads the `zh_chars.tsv` and `zh_phrases.tsv` candidate layer
(libchewing-data, LGPL-2.1-or-later, above), as Dàqiān does. MIT like the
other layouts.

`ja_kana.tsv` (M16) is authored here too, emitted from a constant in
`scripts/build_tables.py`: the JIS kana key map pinned by
`docs/10-v3-spec.md` §5 (JIS kana at US key positions; a voiced kana is
its base key + `[`, a semi-voiced one + `]`). Mozc's macOS kana table and
its compositions are used only to *check* it at build time (next
section); nothing of those files enters the table. The surface typed on
it reads the `ja_skk.tsv` candidate layer (SKK-JISYO.L,
GPL-2.0-or-later, above) and `ja_romaji.tsv`, as ja_romaji does. MIT
like the other layouts.

`el_greek.tsv` (M17) is authored here too, emitted from a constant in
`scripts/build_tables.py`: the Windows Greek (KLID 00000408) key map at US
key positions pinned by `docs/10-v3-spec.md` §7.1 (`;` the tonos dead
key, `:` dialytika, `W` dialytika-tonos). CLDR release-43's Windows
keyboard files are used only to *check* it (and `ru_jcuken.tsv`) at build
time, by the derivation of docs/10 §7.2 (next section); nothing of those
files enters the table. MIT like the other layouts.

## Cross-check sources (not table inputs)

`scripts/build_tables.py` compares an authored table with these files when
they are present under `tables/raw/` at their pins (fetched by
`scripts/fetch_raw.py`), and skips the comparison with a note otherwise.
No byte of them enters a table, and they are not committed or published: like
every raw file they stay out of git (`tables/raw/` is ignored), and they
are not listed in `VERSIONS.md` (the note line of the table they check
names each one's sha256).

- **libchewing `et.rs`** (checks `zh_eten.tsv`, docs/10 §4.3, §9.1):
  `src/editor/zhuyin_layout/et.rs` of
  https://github.com/chewing/libchewing at commit
  `3c4a93aa03d574c7f011ff84e8a2437c2f79b2cf` (2026-03-27), sha256
  `c425bf5a8d432086e29f7c3e7cbb22d962a6a41ba6442c19b586e7a9e154da4d`.
  License: LGPL-2.1-or-later (the `license` field of that commit's
  `Cargo.toml`, and its README). Raw file:
  `tables/raw/libchewing-et.rs`.
- **Mozc** (checks `ja_kana.tsv`, docs/10 §5, §9.1):
  `src/data/preedit/mac-kana.tsv` (84 lines, sha256
  `e0a8535aeef495351deaf45f75806e45b02bf8ec6aa5782189b666ae6689b0fe`) and
  `src/data/preedit/kana.tsv` (26 compositions, sha256
  `4116a66ff0eecac7f1c9a65e561b5b674828818ac1b304df271e71fcef587892`) of
  https://github.com/google/mozc at commit
  `b9c3fcbd6d76b19649ef572324fa9da2559bc18e` (2026-09-25). License:
  BSD-3-Clause (the repository's `LICENSE`, "Copyright 2010-2018, Google
  Inc."). Raw files: `tables/raw/mozc-mac-kana.tsv`,
  `tables/raw/mozc-kana.tsv`.
- **CLDR release-43** (checks `el_greek.tsv` and re-derives
  `ru_jcuken.tsv`, docs/10 §7.2, §9.1): `keyboards/windows/el-t-k0-windows.xml`
  (sha256 `25399fc0cbffa33732e2e8e3c61ea1db307db1a505cb67b70164e9723e2a1bd5`)
  and `keyboards/windows/ru-t-k0-windows.xml` (sha256
  `102f149d9553606d2d65cbfc0800d00da6fb07220d12915b988bd94db1485999`) of
  https://github.com/unicode-org/cldr at commit
  `66d15bfc1b4762b38bf1330319534e237d4670a3` (the `release-43` tag, tag
  object `10d6bfcfd385234d4a306ba47259addbbdbe3043`; both files are gone at
  release-44 and main, so the commit is pinned). License: the Unicode, Inc.
  License Agreement – Data Files and Software, release-43's text
  (`unicode-license.txt` at that commit, "Copyright © 1991-2023 Unicode,
  Inc.", sha256
  `830ec6dd25a943b70a31d74caa56b08b34c35f5c9679fba664c1658712849271`); the
  pre-V3 agreement, not Unicode License V3. Raw files:
  `tables/raw/cldr-el-t-k0-windows.xml`, `tables/raw/cldr-ru-t-k0-windows.xml`
  and the license text `tables/raw/cldr-unicode-license.txt`.
