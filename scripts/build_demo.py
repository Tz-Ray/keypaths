#!/usr/bin/env python3
"""Regenerate demo/index.html: the single-file offline decoder demo.

The page decodes challenges 01–06 (docs/06 §10 M6, docs/07 §10 M11) and
is frozen at those six (`DEMO_CHALLENGES`, docs/10 §1.6); the public site
decodes every later challenge.  It embeds only the minimal tables they
need, computed here from the keys: each of their puzzles/challenge-NN/
keys is walked the way decode walks it (`trace`), recording every table
entry it reads.  So the page embeds

- the key maps of the layouts the challenges type on, whole (they are
  tiny: Dàqiān's 41 keys, the es accent selectors, the 51 Dubeolsik jamo,
  the 33 ЙЦУКЕН letters) and, for zh_pinyin, only the spellings typed;
- each candidate list they index — a zh reading's homophones, a hangul
  syllable's hanja, a hop's list for one word — as [its full length, its
  prefix up to the highest index used], so the page tells an index out of
  range from one it lacks;
- the challenge triples, `editionHashes` (the sha256 of tables/VERSIONS.md
  and of every frozen edition file, docs/07 §1.3) with each edition's
  table list, keypath.keyspec's structural KEY_SCHEMA, and the registry:
  the registered languages, surfaces (route tail, homophone layer,
  alphabet, tables read) and hops (tables read).

The page accepts a key iff its `keypath` is "1.0" or "1.1", its
`tables_sha256` is one of those hashes, it matches KEY_SCHEMA (checked by a
port of keyspec's validator), and it names only registered
languages, (language, layout) surfaces with their registered route tails,
known and connected hops, and no homophone_index on a surface without a
homophone layer; a "1.0" key must use only v1 languages and layouts
(docs/07 §2); the key's edition must list every table its surfaces and
hops read (§1.5(b)).  Each unit must be in its layout's alphabet (§4) and
well-formed, and each index in range — the rules keypath.keyspec and
decode apply.  A key needing a table entry the page does not embed is
refused, naming it; it is never misread.

Re-run after any table, edition or registry change (docs/10 §1.6):
    python scripts/build_demo.py [OUT]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from keypath import registry  # noqa: E402
from keypath.editions import edition_tables, known_editions  # noqa: E402
from keypath.keyspec import KEY_SCHEMA, V1_LANGUAGES, V1_LAYOUTS  # noqa: E402
from keypath.layouts import ko_dubeolsik as ko_layout  # noqa: E402
from keypath.layouts import zh_pinyin as pinyin_layout  # noqa: E402
from keypath.surfaces.base import SPACED  # noqa: E402
from keypath.tables import (  # noqa: E402
    es_accent, ko_dubeolsik, ru_jcuken, zh_daqian, zh_pinyin,
)
from keypath.walk import decode  # noqa: E402

# The layouts the page's JS decoder reads (its LAYOUT_READERS).  A demo
# challenge on any other layout fails the build: the demo must decode them all.
JS_LAYOUTS = ("zh_daqian", "zh_pinyin", "es_accent", "ko_dubeolsik", "ru_jcuken")

# docs/10 §1.6 (Amendment B): the demo stays the offline decoder of
# challenges 01-06; the public site decodes every later one.  The page is
# still regenerated whenever tables/VERSIONS.md or the registry changes, so
# its editionHashes and embedded registry stay complete.
DEMO_CHALLENGES = (1, 2, 3, 4, 5, 6)

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KeyPath — offline decoder demo</title>
<style>
  :root { color-scheme: light dark; }
  body { font-family: system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.5; }
  h1 { font-size: 1.4rem; } h1 small { font-weight: normal; opacity: .7; }
  textarea { width: 100%; box-sizing: border-box; font-family: ui-monospace, monospace; font-size: .9rem; }
  button { font-size: 1rem; padding: .4rem 1rem; margin: 0 .5rem .5rem 0; cursor: pointer; }
  #out { font-size: 1.3rem; padding: 1rem; border: 1px solid #8884; border-radius: .5rem; min-height: 1.5rem; white-space: pre-wrap; overflow-wrap: anywhere; }
  .err { color: #c0392b; } .ok { color: #27ae60; }
  #selftest { font-size: .85rem; opacity: .8; }
  footer { font-size: .8rem; opacity: .7; margin-top: 2rem; }
</style>
</head>
<body>
<h1>KeyPath <small>— IME-keystroke puzzle cipher · offline decoder</small></h1>
<p>Paste a ciphertext and its key JSON, or load one of challenges 01–06.
This page is fully self-contained and runs offline: it embeds only the
public table entries challenges 01–06 need
(about&nbsp;__KB__&nbsp;KB).</p>
<p>
  __BUTTONS__
</p>
<p><label>Ciphertext<br><textarea id="cipher" rows="2" spellcheck="false"></textarea></label></p>
<p><label>Key (JSON)<br><textarea id="key" rows="8" spellcheck="false"></textarea></label></p>
<p><button onclick="runDecode()">Decode</button></p>
<div id="out"></div>
<p id="selftest"></p>
<footer>KeyPath — a puzzle cipher, not cryptography. Full decoder,
tables and provenance: see the repository (tables/VERSIONS.md pins
everything). This demo accepts key format 1.0 or 1.1 whose tables_sha256
names a known table edition: the current tables/VERSIONS.md or a frozen
tables/editions/v&lt;major&gt;.&lt;minor&gt;.md. It reads the keyboards
and translation hops challenges 01–06 use (Bopomofo Dàqiān, Hanyu
Pinyin, Spanish accent selectors, Korean Dubeolsik with hanja conversion,
Russian ЙЦУКЕН); a key that needs a table entry it does not embed is
refused, never misread.</footer>
<script>
"use strict";
// ---- embedded data (generated by scripts/build_demo.py from tables/) ---
const TABLES = __TABLES__;
const CHALLENGES = __CHALLENGES__;

// ---- decoder ----------------------------------------------------------
function fail(msg) { throw new Error(msg); }
const has = (obj, k) => obj !== null && typeof obj === "object" && Object.prototype.hasOwnProperty.call(obj, k);
const NOT_EMBEDDED = "is not embedded in this demo (full tables: see the repository)";

function layoutData(layout) {
  if (!has(TABLES.layouts, layout)) fail(`the ${layout} key map ${NOT_EMBEDDED}`);
  return TABLES.layouts[layout];
}

// {a: b} -> Map(b -> a), built once per embedded map; refuses a map that is not injective
const INVERSES = new WeakMap();
function inverse(map, table) {
  let inv = INVERSES.get(map);
  if (!inv) {
    inv = new Map();
    for (const [a, b] of Object.entries(map)) {
      if (inv.has(b)) fail(`${table} is not injective: '${b}' types both ${inv.get(b)} and ${a}`);
      inv.set(b, a);
    }
    INVERSES.set(map, inv);
  }
  return inv;
}

// Each reader parses one unit (already cut to its len and alphabet-checked)
// to its reading: the key of a homophone list on a homophone surface, else
// the unit's text.  Each mirrors its keypath/layouts/*.py module.

// zh_daqian.reading_for_keys: symbols, then at most one final tone key
function daqianReading(chunk) {
  const { keyToSymbol, keyToTone } = layoutData("zh_daqian");
  if (!chunk) fail("empty keystroke unit");
  let out = "";
  for (let i = 0; i < chunk.length; i++) {
    const k = chunk[i];
    if (has(keyToSymbol, k)) {
      if (i > 0 && has(keyToTone, chunk[i - 1])) fail(`symbol after tone mark in unit ${chunk}`);
      out += keyToSymbol[k];
    } else if (has(keyToTone, k)) {
      if (i !== chunk.length - 1) fail(`tone key not final in unit ${chunk}`);
      if (i === 0) fail(`unit ${chunk} is a bare tone key`);
      out += keyToTone[k];
    } else fail(`key '${k}' is not on layout zh_daqian`);
  }
  return out;
}

// zh_pinyin.reading_for_keys: an a-z spelling, then one tone digit 1-5
function pinyinReading(chunk) {
  const { markByDigit, baseBySpelling } = layoutData("zh_pinyin");
  if (!chunk) fail("empty keystroke unit");
  const digit = chunk[chunk.length - 1], spelling = chunk.slice(0, -1);
  if (!has(markByDigit, digit)) fail(`unit ${chunk} does not end in a tone digit 1-5`);
  if (!spelling) fail(`unit ${chunk} is a bare tone digit`);
  for (const ch of spelling)
    if (ch < "a" || ch > "z") fail(`key '${ch}' in unit ${chunk}: a spelling is a-z and one tone digit ends the unit`);
  if (!has(baseBySpelling, spelling)) fail(`the zh_pinyin spelling ${spelling} ${NOT_EMBEDDED}`);
  return baseBySpelling[spelling] + markByDigit[digit];
}

// es_accent.word_for_keys: a digit selects a variant of the letter before it
function esWord(chunk) {
  const { variants } = layoutData("es_accent");
  if (!chunk) fail("empty unit for es_accent");
  const out = [];
  let prevDigit = false;
  for (let i = 0; i < chunk.length; i++) {
    const ch = chunk[i];
    if (ch >= "a" && ch <= "z") { out.push(ch); prevDigit = false; }
    else if (ch >= "0" && ch <= "9") {
      if (i === 0 || prevDigit) fail(`digit '${ch}' has no base letter in unit ${chunk}`);
      if (!has(variants, chunk[i - 1] + ch)) fail(`no variant '${ch}' for base '${chunk[i - 1]}' in unit ${chunk}`);
      out[out.length - 1] = variants[chunk[i - 1] + ch];
      prevDigit = true;
    } else fail(`key '${ch}' is not on layout es_accent`);
  }
  return out.join("");
}

// ko_dubeolsik: keys -> unit over all 11,223 units (the 51 compatibility jamo,
// then every syllable composed by Unicode §3.12: L, V, optional T), each
// typed as its jamo's keys — the inverse enumeration of _enumeration_at
const KO_UNITS = new WeakMap();
function koUnits(ko) {
  let inv = KO_UNITS.get(ko);
  if (inv) return inv;
  inv = new Map();
  const keysOf = jamo => (has(ko.keysByJamo, jamo) && ko.keysByJamo[jamo]) || fail(`ko_dubeolsik.tsv does not map the jamo ${jamo}`);
  const add = (keys, unit) => {
    if (inv.has(keys)) fail(`ko_dubeolsik.tsv is not injective: '${keys}' types both ${inv.get(keys)} and ${unit}`);
    inv.set(keys, unit);
  };
  for (let cp = ko.jamoFirst; cp <= ko.jamoLast; cp++) add(keysOf(String.fromCharCode(cp)), String.fromCharCode(cp));
  const T = ko.finals.length, V = ko.vowels.length;
  for (let cp = ko.syllableFirst; cp <= ko.syllableLast; cp++) {
    const index = cp - ko.syllableFirst, t = index % T, lv = (index - t) / T, v = lv % V, l = (lv - v) / V;
    add(keysOf(ko.initials[l]) + keysOf(ko.vowels[v]) + (t ? keysOf(ko.finals[t]) : ""), String.fromCharCode(cp));
  }
  KO_UNITS.set(ko, inv);
  return inv;
}
function koUnit(chunk) {
  const units = koUnits(layoutData("ko_dubeolsik"));
  if (!chunk) fail("empty keystroke unit");
  if (!units.has(chunk)) fail(`'${chunk}' types no single syllable or jamo on layout ko_dubeolsik`);
  return units.get(chunk);
}

// ru_jcuken.word_for_keys: each key is one letter
function ruWord(chunk) {
  const letters = inverse(layoutData("ru_jcuken").keysByLetter, "ru_jcuken.tsv");
  if (!chunk) fail("empty unit for ru_jcuken");
  let out = "";
  for (const ch of chunk) {
    if (!letters.has(ch)) fail(`key '${ch}' types no letter on layout ru_jcuken`);
    out += letters.get(ch);
  }
  return out;
}

const LAYOUT_READERS = {
  zh_daqian: daqianReading, zh_pinyin: pinyinReading, es_accent: esWord,
  ko_dubeolsik: koUnit, ru_jcuken: ruWord,
};

// Candidate `index` of `value`'s list on `edge` (a homophone edge, or a hop
// walked backward).  Each list is embedded as [its length, a prefix of it].
function pick(edge, value, index, what) {
  const lists = has(TABLES.lists, edge) ? TABLES.lists[edge] : null;
  if (!has(lists, value)) fail(`the ${edge} candidates of ${value} ${NOT_EMBEDDED}`);
  const [count, prefix] = lists[value];
  if (index === undefined) fail(`missing ${what} for ${value}`);
  if (!(Number.isInteger(index) && index >= 0 && index < count))
    fail(`${what} ${index} out of range for ${value} (${count} candidates)`);
  if (index >= prefix.length) fail(`${edge} candidate ${index} of ${value} ${NOT_EMBEDDED}`);
  return prefix[index];
}

// Surface.decode_word: cut each unit, check the layout alphabet (docs/07 §4),
// parse it, and on a homophone surface select its candidate.
function decodeUnits(cipher, pos, seg, surface, units) {
  if (!has(LAYOUT_READERS, seg.layout)) fail(`layout ${seg.layout} is not supported by this demo`);
  const read = LAYOUT_READERS[seg.layout];
  let text = "";
  for (const unit of units) {
    if (pos + unit.len > cipher.length) fail("ciphertext ends mid-unit");
    const chunk = cipher.slice(pos, pos + unit.len);
    for (const ch of chunk)
      if (!surface.alphabet.includes(ch)) fail(`unit ${chunk} contains '${ch}', which is outside the ${seg.layout} alphabet`);
    const reading = read(chunk);
    text += surface.homophoneLayer ? pick(surface.routeTail[0], reading, unit.homophone_index, "homophone_index") : reading;
    pos += unit.len;
  }
  return [text, pos];
}

const KEY_VERSIONS = ["1.0", "1.1"];  // key formats this decoder reads (docs/07 §2)
const HOP_PREFIX = "translate:";

// [leading translate:* steps, the surface tail] (keypath.registry.split_route)
function splitRoute(route) {
  let i = 0;
  while (i < route.length && typeof route[i] === "string" && route[i].startsWith(HOP_PREFIX)) i++;
  return [route.slice(0, i), route.slice(i)];
}

// keypath.keyspec._check over the embedded KEY_SCHEMA (the structural key
// schema), with Python's == for const/enum (true == 1) and no bool integers.
const IS_TYPE = {
  object: v => v !== null && typeof v === "object" && !Array.isArray(v),
  array: v => Array.isArray(v),
  string: v => typeof v === "string",
  number: v => typeof v === "number" || typeof v === "boolean",
  boolean: v => typeof v === "boolean",
  integer: v => Number.isInteger(v),
};
const pyNumber = v => (typeof v === "boolean" ? Number(v) : v);
const pyEqual = (a, b) => (typeof pyNumber(a) === "number" && typeof pyNumber(b) === "number"
  ? pyNumber(a) === pyNumber(b) : a === b);
const typeName = v => (v === null ? "null" : Array.isArray(v) ? "array" : typeof v);
function checkSchema(value, schema, path) {
  const bad = message => fail(`${path}: ${message}`);
  if (has(schema, "const") && !pyEqual(value, schema.const))
    bad(`expected ${JSON.stringify(schema.const)}, got ${JSON.stringify(value)}`);
  if (has(schema, "enum") && !schema.enum.some(e => pyEqual(value, e)))
    bad(`${JSON.stringify(value)} not one of ${JSON.stringify(schema.enum)}`);
  if (has(schema, "type") && !IS_TYPE[schema.type](value)) bad(`expected ${schema.type}, got ${typeName(value)}`);
  if (has(schema, "minimum") && value < schema.minimum) bad(`${JSON.stringify(value)} < minimum ${schema.minimum}`);
  if (has(schema, "minLength") && value.length < schema.minLength) bad(`length ${value.length} < minLength ${schema.minLength}`);
  if (has(schema, "maxLength") && value.length > schema.maxLength) bad(`length ${value.length} > maxLength ${schema.maxLength}`);
  if (has(schema, "minItems") && value.length < schema.minItems) bad(`${value.length} items < minItems ${schema.minItems}`);
  if (has(schema, "anyOf") && !schema.anyOf.some(sub => {
    try { checkSchema(value, sub, path); return true; } catch (e) { return false; }
  })) bad("matches no allowed alternative");
  if (IS_TYPE.object(value)) {
    for (const name of schema.required || []) if (!has(value, name)) bad(`missing required field ${JSON.stringify(name)}`);
    for (const [name, sub] of Object.entries(schema.properties || {}))
      if (has(value, name)) checkSchema(value[name], sub, `${path}.${name}`);
  }
  if (schema.type === "array" && has(schema, "items")) value.forEach((item, i) => checkSchema(item, schema.items, `${path}[${i}]`));
}

// The key rules keypath.keyspec.validate_key and decode's route and
// edition-table checks apply.
function checkKey(key) {
  if (!IS_TYPE.object(key)) fail("key is not a JSON object");
  if (!KEY_VERSIONS.includes(key.keypath)) fail(`unsupported key version ${key.keypath}`);
  if (!TABLES.editionHashes.includes(key.tables_sha256))
    fail("key tables_sha256 is not a known table edition (tables/VERSIONS.md or tables/editions/)");
  checkSchema(key, TABLES.keySchema, "$");
  const listed = TABLES.editionTables[key.tables_sha256];
  const requireListed = (owner, files) => {
    for (const file of files)
      if (!listed.includes(file)) fail(`${owner} reads table ${file}, which the key's edition does not list`);
  };
  const v1 = key.keypath === "1.0";
  const checkLanguage = (lang, where) => {
    if (v1 && !TABLES.v1Languages.includes(lang)) fail(`a 1.0 key cannot use language ${lang}`);
    if (!TABLES.languages.includes(lang)) fail(`${where} ${lang} is not a registered language`);
  };
  checkLanguage(key.source_language, "source language");
  key.segments.forEach((seg, si) => {
    checkLanguage(seg.language, `segment ${si} language`);
    if (v1 && !TABLES.v1Layouts.includes(seg.layout)) fail(`a 1.0 key cannot use layout ${seg.layout}`);
    const surface = has(TABLES.surfaces, seg.language) && has(TABLES.surfaces[seg.language], seg.layout)
      ? TABLES.surfaces[seg.language][seg.layout] : null;
    if (!surface) fail(`segment ${si}: (${seg.language}, ${seg.layout}) is not a registered surface`);
    const [hops, tail] = splitRoute(seg.route);
    if (JSON.stringify(tail) !== JSON.stringify(surface.routeTail))
      fail(`segment ${si}: route tail ${JSON.stringify(tail)} is not the tail registered for (${seg.language}, ${seg.layout})`);
    let from = key.source_language;
    for (const hop of hops) {
      if (!TABLES.hops.includes(hop)) fail(`segment ${si}: unknown hop ${hop}`);
      const [a, b] = hop.slice(HOP_PREFIX.length).split(">");
      if (v1 && ![a, b].every(l => TABLES.v1Languages.includes(l))) fail(`a 1.0 key cannot use language ${[a, b].find(l => !TABLES.v1Languages.includes(l))}`);
      if (a !== from) fail(`segment ${si}: hop chain is not connected (${hop} after ${from})`);
      from = b;
    }
    if (hops.length && from !== seg.language) fail(`segment ${si}: hops do not end at ${seg.language}`);
    for (const hop of hops) requireListed(`segment ${si}: hop ${hop}`, TABLES.hopTables[hop]);
    requireListed(`segment ${si}: surface (${seg.language}, ${seg.layout})`, surface.tables);
    if (!surface.homophoneLayer)
      for (const word of seg.words)
        for (const unit of word.units || [])
          if (has(unit, "homophone_index"))
            fail(`segment ${si}: surface (${seg.language}, ${seg.layout}) has no homophone layer; its units carry no homophone_index`);
  });
}

function decodeKeypath(cipher, key) {
  checkKey(key);
  const joiner = TABLES.spacedLanguages.includes(key.source_language) ? " " : "";
  let out = "", pos = 0;
  for (const seg of key.segments) {
    const surface = TABLES.surfaces[seg.language][seg.layout];
    const hops = splitRoute(seg.route)[0];
    const parts = [];
    for (const word of seg.words) {
      if (has(word, "literal")) {
        // walk._emit_literal_text: the text must be valid Unicode (no lone surrogate)
        if (/\p{Cs}/u.test(word.literal.text)) fail("tier-3 literal in key is not valid Unicode (a lone surrogate)");
        parts.push(["verbatim", word.literal.text]);
        continue;
      }
      const records = has(word, "translations") ? word.translations
        : has(word, "translation") ? [word.translation] : [];
      if (!Array.isArray(records) || records.length !== hops.length)
        fail(`word has ${Array.isArray(records) ? records.length : "no list of"} translation records for ${hops.length} hops`);
      let text;
      [text, pos] = decodeUnits(cipher, pos, seg, surface, word.units);
      for (let h = hops.length - 1; h >= 0; h--) {
        const record = records[h];
        if (!record || record.tier !== 1) fail(`translation tier ${record && record.tier} is not supported by this demo`);
        text = pick(hops[h], text, record.index, "translation index");
      }
      parts.push(["word", text]);
    }
    let prev = null;
    for (const [kind, text] of parts) {
      if (joiner && kind === "word" && prev === "word") out += joiner;
      out += text;
      prev = kind;
    }
  }
  if (pos !== cipher.length) fail(`${cipher.length - pos} unconsumed ciphertext characters`);
  return out;
}

// Every embedded challenge decodes to its plaintext; returns how many.
function selfTest() {
  const numbers = Object.keys(CHALLENGES);
  for (const n of numbers)
    if (decodeKeypath(CHALLENGES[n].cipher, CHALLENGES[n].key) !== CHALLENGES[n].plaintext)
      throw new Error(`challenge #${n} self-test mismatch`);
  return numbers.length;
}

// ---- UI ---------------------------------------------------------------
if (typeof document !== "undefined") {
  window.loadChallenge = n => {
    document.getElementById("cipher").value = CHALLENGES[n].cipher;
    document.getElementById("key").value = JSON.stringify(CHALLENGES[n].key, null, 1);
    document.getElementById("out").textContent = "";
  };
  window.runDecode = () => {
    const out = document.getElementById("out");
    try {
      const key = JSON.parse(document.getElementById("key").value);
      out.textContent = decodeKeypath(document.getElementById("cipher").value.trim(), key);
      out.className = "";
    } catch (e) {
      out.textContent = "✗ " + e.message;
      out.className = "err";
    }
  };
  window.addEventListener("DOMContentLoaded", () => {
    const st = document.getElementById("selftest");
    try {
      st.textContent = `self-test: all ${selfTest()} of challenges 01–06 decode correctly ✓`;
      st.className = "ok";
    } catch (e) {
      st.textContent = "self-test FAILED: " + e.message;
      st.className = "err";
    }
  });
}
if (typeof module !== "undefined") module.exports = { decodeKeypath, selfTest, CHALLENGES, TABLES };
</script>
</body>
</html>
"""


def _js(obj: object) -> str:
    """JSON for embedding inside a <script> element.

    `</` is escaped: a `</script>` inside any gloss, hint or literal would
    otherwise close the tag early and split the page in two.
    """
    dumped = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return dumped.replace("</", "<\\/")


# ============================================================ the challenges

@dataclass(frozen=True)
class Challenge:
    number: int
    ciphertext: str
    key: dict[str, Any]
    plaintext: str


def challenges() -> list[Challenge]:
    """The puzzles/challenge-NN/ triples whose number is in DEMO_CHALLENGES
    (docs/10 §1.6), in number order.  Every one of them must exist."""
    out = []
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        number = int(folder.name.removeprefix("challenge-"))
        if number not in DEMO_CHALLENGES:
            continue
        out.append(Challenge(
            number=number,
            ciphertext=(folder / "ciphertext.txt").read_text(encoding="utf-8"),
            key=json.loads((folder / "key.json").read_text(encoding="utf-8")),
            plaintext=(folder / "plaintext.txt").read_text(encoding="utf-8"),
        ))
    found = tuple(c.number for c in out)
    if found != DEMO_CHALLENGES:
        raise SystemExit(f"build_demo: challenges {DEMO_CHALLENGES} expected, found {found}")
    return out


# ================================================================== tracing

@dataclass
class Needs:
    """What the shipped keys read: layouts, zh_pinyin spellings, and for each
    edge (a homophone edge or a hop walked backward) and list key, the full
    list and the highest index selected from it."""

    layouts: set[str] = field(default_factory=set)
    spellings: set[str] = field(default_factory=set)
    lists: dict[str, dict[str, tuple[tuple[str, ...], int]]] = field(default_factory=dict)

    def select(self, where: str, edge: str, value: str, full: Sequence[str], index: Any) -> str:
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(full):
            raise SystemExit(f"{where}: index {index!r} out of range for {value!r} on {edge}")
        lists = self.lists.setdefault(edge, {})
        highest = lists[value][1] if value in lists else -1
        lists[value] = (tuple(full), max(highest, index))
        return full[index]


def trace(challenge: Challenge, needs: Needs) -> None:
    """Walk one shipped key as decode does, recording each table entry read."""
    where = f"challenge-{challenge.number:02d}"
    cipher, key = challenge.ciphertext, challenge.key
    if decode(cipher, key) != challenge.plaintext:
        raise SystemExit(f"{where}: the key does not decode to plaintext.txt")
    pos = 0
    for si, segment in enumerate(key["segments"]):
        layout = segment["layout"]
        if layout not in JS_LAYOUTS:
            raise SystemExit(f"{where} segment {si}: the demo's JS decoder does not read layout {layout}")
        surface = registry.surface(segment["language"], layout)
        assert surface is not None  # decode validated the key
        hops, tail = registry.split_route(segment["route"])
        needs.layouts.add(layout)
        for word in segment["words"]:
            if "literal" in word:
                continue
            start = pos
            for unit in word["units"]:
                chunk = cipher[pos : pos + unit["len"]]
                pos += unit["len"]
                if layout == "zh_pinyin":
                    needs.spellings.add(chunk[:-1])
                if surface.homophone_layer:
                    parsed = surface.unit_candidates(chunk, segment["selector_mode"])
                    needs.select(where, tail[0], parsed.reading, parsed.candidates,
                                 unit["homophone_index"])
            text, _end = surface.decode_word(cipher, start, word["units"], segment["selector_mode"])
            records = (word["translations"] if "translations" in word
                       else [word["translation"]] if "translation" in word else [])
            for step, record in zip(reversed(hops), reversed(records)):
                if record.get("tier") != 1:
                    raise SystemExit(f"{where}: the demo's JS decoder reads tier-1 records only")
                a, b = step.removeprefix(registry.HOP_PREFIX).split(">")
                full = registry.HOPS[(a, b)].edge.backward(text)
                text = needs.select(where, step, text, full, record["index"])


def layout_data(layout: str, needs: Needs) -> dict[str, Any]:
    """The key map a layout reader needs (zh_pinyin: only the spellings typed)."""
    if layout == "zh_daqian":
        t = zh_daqian()
        return {"keyToSymbol": {k: s for s, k in t.symbol_to_key.items()},
                "keyToTone": {k: s for s, k in t.tone_to_key.items()}}
    if layout == "zh_pinyin":
        base_by_spelling = {spelling: base for base, spelling in zh_pinyin().spelling_by_base.items()}
        return {"markByDigit": {digit: mark for mark, digit in pinyin_layout.TONE_DIGITS.items()},
                "baseBySpelling": {s: base_by_spelling[s] for s in sorted(needs.spellings)}}
    if layout == "es_accent":
        return {"variants": {base + digit: variant for base, digit, variant in es_accent().rows}}
    if layout == "ko_dubeolsik":
        return {"keysByJamo": dict(ko_dubeolsik().keys_by_jamo),
                "initials": ko_layout.INITIALS, "vowels": ko_layout.VOWELS,
                "finals": list(ko_layout.FINALS),
                "jamoFirst": ko_layout.JAMO_FIRST, "jamoLast": ko_layout.JAMO_LAST,
                "syllableFirst": ko_layout.SBASE, "syllableLast": ko_layout.SLAST}
    if layout == "ru_jcuken":
        return {"keysByLetter": dict(ru_jcuken().keys_by_letter)}
    raise SystemExit(f"no key map for layout {layout}")


def tables_data(needs: Needs) -> dict[str, Any]:
    editions = sorted(known_editions())
    return {
        "editionHashes": editions,
        "editionTables": {sha: sorted(edition_tables(sha)) for sha in editions},
        "keySchema": KEY_SCHEMA,
        "v1Languages": list(V1_LANGUAGES),
        "v1Layouts": list(V1_LAYOUTS),
        "spacedLanguages": sorted(SPACED),
        "languages": list(registry.LANGUAGES),
        "surfaces": {
            lang: {
                s.layout: {"routeTail": list(s.route_tail), "homophoneLayer": s.homophone_layer,
                           "alphabet": "".join(sorted(s.alphabet)), "tables": list(s.tables)}
                for (s_lang, _layout), s in registry.SURFACES.items() if s_lang == lang
            }
            for lang in registry.LANGUAGES
        },
        "hops": [hop.name for hop in registry.HOPS.values()],
        "hopTables": {hop.name: list(hop.tables) for hop in registry.HOPS.values()},
        "layouts": {layout: layout_data(layout, needs) for layout in JS_LAYOUTS
                    if layout in needs.layouts},
        "lists": {
            edge: {value: [len(full), list(full[: highest + 1])]
                   for value, (full, highest) in sorted(lists.items())}
            for edge, lists in sorted(needs.lists.items())
        },
    }


def build(out: Path | None = None) -> None:
    shipped = challenges()
    needs = Needs()
    for challenge in shipped:
        trace(challenge, needs)
    tables = _js(tables_data(needs))
    buttons = "\n  ".join(
        f'<button onclick="loadChallenge({c.number})">Load challenge #{c.number}</button>'
        for c in shipped)
    embedded = {str(c.number): {"cipher": c.ciphertext, "key": c.key, "plaintext": c.plaintext}
                for c in shipped}
    html = (TEMPLATE
            .replace("__KB__", str(math.ceil(len(tables.encode("utf-8")) / 1024)))
            .replace("__BUTTONS__", buttons)
            .replace("__TABLES__", tables)
            .replace("__CHALLENGES__", _js(embedded)))
    out = out or ROOT / "demo" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"[ok] wrote {out} ({len(html)} bytes; {len(shipped)} challenges)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_demo.py",
        description="Regenerate the offline decoder demo (challenges "
        f"{', '.join(f'{n:02d}' for n in DEMO_CHALLENGES)}) from the committed tables "
        "and keys.",
    )
    parser.add_argument(
        "out", nargs="?", default=None, metavar="OUT",
        help="where to write the page (default: demo/index.html, the committed demo)",
    )
    args = parser.parse_args(argv)
    build(Path(args.out) if args.out is not None else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
