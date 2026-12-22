# References

## Cipher catalogs ("the book" being added to)
- dCode — https://www.dcode.fr/
- CacheSleuth — https://www.cachesleuth.com/
- rumkin cipher tools — https://rumkin.com/tools/cipher/
- Boxentriq — https://www.boxentriq.com/

## Puzzle-hunt background
- Cicada 3301 (layered puzzle ciphers) — general background.

## Layout documentation (the keystroke layer — verified)
- Apple: Zhuyin - Traditional input (Standard/Dàqiān layout; contains
  the golden example ㄓˊㄨˋㄒㄩㄝˊ = `56j4vm,6` = 植物學; space = tone 1) —
  https://support.apple.com/guide/chinese-input-method/zhuyin-traditional-cimzt15531/mac
- Microsoft Traditional Chinese IME (note: "number keys 1–5 = tones"
  applies to the *HanYu Pinyin* layout, NOT Dàqiān) —
  https://support.microsoft.com/en-us/windows/microsoft-traditional-chinese-ime-ef596ca5-aff7-4272-b34b-0ac7c2631a38
- W3C IME API (keystroke → phonetic → candidate model) —
  https://www.w3.org/TR/ime-api/

## Data sources (pinned in tables/VERSIONS.md at build time)
- libchewing-data (zh: 26k chars + 160k phrases w/ freq + bopomofo;
  LGPL-2.1) — https://github.com/chewing/libchewing-data
- CC-CEDICT (zh↔en) — https://www.mdbg.net/chinese/export/cedict/ (or GitHub mirrors)
- SKK-JISYO (ja kana→word candidates) — https://github.com/skk-dev/dict
- jmdict-simplified (ja↔en, JSON releases) — https://github.com/scriptin/jmdict-simplified
- FreeDict spa-eng / eng-spa — https://github.com/freedict/fd-dictionaries
- wordfreq (en/es frequency ordering; PyPI) — https://pypi.org/project/wordfreq/
- pypinyin (optional cross-check only; PyPI) — https://pypi.org/project/pypinyin/

## Book cipher (the honest comparison)
- Book cipher / Ottendorf / Beale ciphers — Beale No. 1 & No. 3 remain
  unsolved; the "no general solver" precedent.

## Note
This is a **puzzle cipher**, not a cryptographic scheme; positioning in
`03` and `05`.
