"""The offline demo decodes challenges 01–06 (docs/06 §10 M6, docs/07 §10
M7 and M11), and is frozen at those six (docs/10 §1.6, Amendment B: the
public site decodes every later challenge).

M7: the demo is edition-aware.  It embeds `editionHashes` (the sha256 of
tables/VERSIONS.md and of every frozen edition file) and accepts a key iff
its `keypath` is "1.0"/"1.1" and its `tables_sha256` is one of them; a
"1.0" key must use only v1 languages and layouts.

M11: its JS decoder reads every layout and hop the shipped challenges use
(Dàqiān, Pinyin, es accents, Dubeolsik incl. hanja conversion, ЙЦУКЕН; the
es/ru/zh hops through English) and embeds only what those challenges need,
computed by scripts/build_demo.py from the keys: whole key maps for the
layouts they use, the zh_pinyin spellings they type, and each candidate
list cut after the highest index they select (with the list's full length,
so an index out of range is told apart from one the demo lacks).  Every
check here is generated from the puzzles/ folders of the challenges in
build_demo's `DEMO_CHALLENGES` (read from the script), never a hard-coded
list; only `test_every_challenge_folder_is_found` looks at every folder.
"""
import ast
import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

import pytest

from keypath import registry
from keypath.editions import known_editions
from keypath.errors import KeypathError
from keypath.surfaces import zh, zh_ko_hanja
from keypath.tables import es_accent, ko_dubeolsik, ru_jcuken, tables_sha256, zh_daqian, zh_pinyin
from keypath.walk import encode

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo" / "index.html"
NODE = pytest.mark.skipif(shutil.which("node") is None, reason="node not available")

Case = tuple[str, dict[str, Any]]


def _demo_challenges() -> tuple[int, ...]:
    """scripts/build_demo.py's DEMO_CHALLENGES, read without running the script."""
    source = (ROOT / "scripts" / "build_demo.py").read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and [
                t.id for t in node.targets if isinstance(t, ast.Name)] == ["DEMO_CHALLENGES"]:
            value: tuple[int, ...] = ast.literal_eval(node.value)
            return value
    raise AssertionError("no DEMO_CHALLENGES in scripts/build_demo.py")


DEMO_CHALLENGES = _demo_challenges()


def _challenges() -> dict[int, tuple[str, dict[str, Any], str]]:
    """The demo's challenges (DEMO_CHALLENGES, docs/10 §1.6), each read from
    its puzzles/challenge-NN folder: N -> (ciphertext, key, plaintext)."""
    out = {}
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        n = int(folder.name.removeprefix("challenge-"))
        if n not in DEMO_CHALLENGES:
            continue
        out[n] = (
            (folder / "ciphertext.txt").read_text(encoding="utf-8"),
            json.loads((folder / "key.json").read_text(encoding="utf-8")),
            (folder / "plaintext.txt").read_text(encoding="utf-8"),
        )
    assert tuple(out) == DEMO_CHALLENGES, f"demo challenges missing: {DEMO_CHALLENGES} vs {tuple(out)}"
    return out


def test_the_demo_is_frozen_at_challenges_01_to_06() -> None:
    """docs/10 §1.6: the demo stays the offline decoder of 01–06."""
    assert DEMO_CHALLENGES == (1, 2, 3, 4, 5, 6)
    html = DEMO.read_text(encoding="utf-8")
    assert "or load one of challenges 01–06." in html
    assert "public table entries challenges 01–06 need" in html
    assert "and translation hops challenges 01–06 use" in html
    assert "self-test: all ${selfTest()} of challenges 01–06 decode correctly ✓" in html
    assert "shipped challenge" not in html
    # the README and the catalog entry say so too (docs/10 §1.6)
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert "an offline browser demo that decodes challenges 01–06" in readme
    assert ("paste ciphertext + key (or load one of challenges 01–06) and decode; it decodes "
            "challenges 01–06, and stays frozen at those six (docs/10 §1.6).") in readme
    catalog = " ".join((ROOT / "docs" / "catalog-entry.md").read_text(encoding="utf-8").split())
    assert "a single-file offline web decoder that decodes challenges 01–06." in catalog
    for text in (readme, catalog):
        assert "decodes every shipped challenge" not in text


def test_every_challenge_folder_is_found() -> None:
    """Every puzzles/challenge-* folder, unfiltered: numbered 1..N with no
    gap, N ≥ 6 (docs/10 §1.6; docs/08 §10 "Number it next")."""
    numbers = sorted(int(folder.name.removeprefix("challenge-"))
                     for folder in (ROOT / "puzzles").glob("challenge-*"))
    assert len(numbers) >= 6 and numbers == list(range(1, len(numbers) + 1))


def _load_build_demo(monkeypatch: pytest.MonkeyPatch) -> Any:
    """scripts/build_demo.py as a module (its ROOT can then be pointed at a
    scratch copy of puzzles/), registered for the test's duration (its
    dataclasses resolve their annotations through sys.modules)."""
    name = "build_demo_under_test"
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "build_demo.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


def test_a_later_challenge_leaves_the_demo_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """docs/10 §1.6: the build reads only DEMO_CHALLENGES.  A next challenge
    folder, here on ja_romaji (which the page's JS cannot read), changes
    nothing: the page built with it is byte-identical to demo/index.html.
    A missing demo challenge fails the build."""
    build_demo = _load_build_demo(monkeypatch)
    root = tmp_path / "repo"
    shutil.copytree(ROOT / "puzzles", root / "puzzles")
    numbers = [int(f.name.removeprefix("challenge-")) for f in (root / "puzzles").glob("challenge-*")]
    later = root / "puzzles" / f"challenge-{max(numbers) + 1:02d}"
    later.mkdir()
    minted = encode("東京", source_language="ja")
    (later / "ciphertext.txt").write_text(minted.ciphertext, encoding="utf-8")
    (later / "key.json").write_text(json.dumps(minted.key, ensure_ascii=False), encoding="utf-8")
    (later / "plaintext.txt").write_text("東京", encoding="utf-8")
    monkeypatch.setattr(build_demo, "ROOT", root)
    assert tuple(c.number for c in build_demo.challenges()) == DEMO_CHALLENGES
    out = tmp_path / "index.html"
    build_demo.build(out)
    assert out.read_bytes() == DEMO.read_bytes()
    assert f"; {len(DEMO_CHALLENGES)} challenges)" in capsys.readouterr().out
    shutil.rmtree(root / "puzzles" / "challenge-03")
    with pytest.raises(SystemExit, match="challenges"):
        build_demo.challenges()


def test_demo_is_self_contained() -> None:
    html = DEMO.read_text(encoding="utf-8")
    assert "<script src" not in html and "http://" not in html
    assert "https://" not in html.split("<script>")[1]  # no runtime fetches


def _embedded(name: str) -> Any:
    html = DEMO.read_text(encoding="utf-8")
    match = re.search(rf"^const {name} = (\{{.*\}});$", html, re.MULTILINE)
    assert match, f"demo embeds no {name} object"
    return json.loads(match.group(1))  # `<\/` is a valid JSON escape


def _embedded_tables() -> dict[str, Any]:
    tables: dict[str, Any] = _embedded("TABLES")
    return tables


def test_demo_embeds_every_edition_hash_and_every_challenge() -> None:
    hashes = _embedded_tables()["editionHashes"]
    assert hashes == sorted(set(hashes)) == sorted(known_editions())
    assert tables_sha256() in hashes  # the edition encode mints against
    embedded = _embedded("CHALLENGES")
    challenges = _challenges()
    assert embedded == {
        str(n): {"cipher": cipher, "key": key, "plaintext": plain}
        for n, (cipher, key, plain) in challenges.items()
    }
    for _cipher, key, _plain in challenges.values():
        assert key["tables_sha256"] in hashes


def test_demo_has_a_load_button_for_every_challenge() -> None:
    html = DEMO.read_text(encoding="utf-8")
    buttons = re.findall(r'<button onclick="loadChallenge\((\d+)\)">Load challenge #(\d+)</button>', html)
    assert [(int(a), int(b)) for a, b in buttons] == [(n, n) for n in _challenges()]


# ------------------------------------------------------------------ node runs

_NODE_LOAD = r"""
const fs = require("fs");
const html = fs.readFileSync(process.argv[1], "utf-8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const m = { exports: {} };
new Function("module", "window", script)(m, undefined);
"""

# Decode each case of a JSON file {label: {cipher, key}}: {label: {ok} | {error}}.
_NODE_DECODE_CASES = _NODE_LOAD + r"""
const cases = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [label, c] of Object.entries(cases)) {
  try { out[label] = { ok: m.exports.decodeKeypath(c.cipher, c.key) }; }
  catch (e) { out[label] = { error: e.message }; }
}
console.log(JSON.stringify(out));
"""


def _node(script: str, *args: str) -> str:
    result = subprocess.run(["node", "-e", script, str(DEMO), *args],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _js_decode(cases: dict[str, Case], tmp_path: Path) -> dict[str, dict[str, str]]:
    path = tmp_path / "cases.json"
    # ASCII-escaped, so a lone surrogate in a mutant survives the file
    path.write_text(json.dumps({k: {"cipher": c, "key": key} for k, (c, key) in cases.items()}),
                    encoding="utf-8")
    got: dict[str, dict[str, str]] = json.loads(_node(_NODE_DECODE_CASES, str(path)))
    assert set(got) == set(cases)
    return got


def _py_decode(cipher: str, key: dict[str, Any]) -> dict[str, str]:
    from keypath import decode

    try:
        return {"ok": decode(cipher, key)}
    except KeypathError as exc:
        return {"error": str(exc)}


@NODE
def test_demo_decodes_every_shipped_challenge_headless(tmp_path: Path) -> None:
    """Each demo challenge's triple (01–06), read from its folder: the demo
    decodes the key to exactly plaintext.txt (as the reference decoder does)."""
    challenges = _challenges()
    got = _js_decode({f"challenge-{n:02d}": (c, k) for n, (c, k, _p) in challenges.items()}, tmp_path)
    for n, (cipher, key, plain) in challenges.items():
        assert got[f"challenge-{n:02d}"] == {"ok": plain} == _py_decode(cipher, key)


_NODE_SELF_TEST = _NODE_LOAD + r"""
console.log(JSON.stringify(m.exports.selfTest()));
"""


@NODE
def test_the_page_self_test_decodes_every_embedded_challenge() -> None:
    """The self-test the page runs on load: every embedded challenge decodes
    to its embedded plaintext."""
    assert json.loads(_node(_NODE_SELF_TEST)) == len(_challenges())


_NODE_ACCEPTANCE = _NODE_LOAD + r"""
const { decodeKeypath, CHALLENGES, TABLES } = m.exports;
const clone = o => JSON.parse(JSON.stringify(o));
function rejects(label, cipher, key, pattern) {
  try { decodeKeypath(cipher, key); } catch (e) {
    if (!pattern.test(e.message)) throw new Error(label + ": wrong error: " + e.message);
    return;
  }
  throw new Error(label + ": accepted");
}
const c1 = CHALLENGES[1];
// a 1.1 key of an embedded edition decodes
const k11 = clone(c1.key); k11.keypath = "1.1";
if (decodeKeypath(c1.cipher, k11) !== "你好") throw new Error("1.1 key");
// every embedded edition hash is accepted
for (const sha of TABLES.editionHashes) {
  const k = clone(c1.key); k.tables_sha256 = sha;
  if (decodeKeypath(c1.cipher, k) !== "你好") throw new Error("edition " + sha);
}
const unknown = clone(c1.key); unknown.tables_sha256 = "0".repeat(64);
rejects("unknown edition", c1.cipher, unknown, /not a known table edition/);
for (const v of ["1.2", "2.0", "1", undefined]) {
  const k = clone(c1.key); k.keypath = v;
  rejects("version " + v, c1.cipher, k, /unsupported key version/);
}
const pinyin10 = clone(c1.key); pinyin10.segments[0].layout = "zh_pinyin";
rejects("1.0 key on a non-v1 layout", c1.cipher, pinyin10, /1\.0 key cannot use layout zh_pinyin/);
const ko10 = clone(c1.key); ko10.segments[0].language = "ko";
rejects("1.0 key in a non-v1 language", c1.cipher, ko10, /1\.0 key cannot use language ko/);
const fake11 = clone(pinyin10); fake11.keypath = "1.1"; fake11.segments[0].layout = "zh_fake";
rejects("1.1 key on an unregistered surface", c1.cipher, fake11, /\(zh, zh_fake\) is not a registered surface/);
const en11 = clone(c1.key); en11.keypath = "1.1"; en11.source_language = "en";
Object.assign(en11.segments[0], { language: "en", layout: "en_identity", route: ["keystroke:en_identity"] });
en11.segments[0].words = [{ units: [{ len: 6 }] }];
rejects("1.1 key on a registered surface the demo lacks", c1.cipher, en11, /not supported by this demo/);
for (const len of [0, -1, 1.5, "3", true]) {
  const k = clone(c1.key); k.segments[0].words[0].units[0].len = len;
  rejects("unit len " + JSON.stringify(len), c1.cipher, k, /^\$\.segments\[0\]\.words\[0\]\.units\[0\]\.len: /);
}
console.log("PASS");
"""


@NODE
def test_demo_key_acceptance_rules_headless() -> None:
    """keypath "1.0"/"1.1" only; tables_sha256 among editionHashes; a 1.0
    key limited to v1 languages and layouts (docs/07 §2, §10 M7)."""
    assert _node(_NODE_ACCEPTANCE).strip() == "PASS"


def test_demo_regeneration_is_deterministic(tmp_path: Path) -> None:
    """The committed demo is exactly what the build emits — checked without
    touching the working tree, so a stale demo fails every run, not just once."""
    rebuilt = tmp_path / "index.html"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_demo.py"), str(rebuilt)],
        check=True, capture_output=True,
    )
    assert rebuilt.read_bytes() == DEMO.read_bytes()


def test_build_demo_help_writes_nothing(tmp_path: Path) -> None:
    """UX-7: `build_demo.py --help` used to write a page to a file named
    --help; it prints the usage (naming the default output) instead."""
    for flag in ("--help", "-h"):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_demo.py"), flag],
            capture_output=True, cwd=tmp_path, timeout=120,
        )
        assert proc.returncode == 0, proc.stderr
        out = proc.stdout.decode("utf-8")
        assert out.startswith("usage: build_demo.py [-h] [OUT]")
        assert "demo/index.html" in out
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------- parity with the reference decoder

def _challenge(n: int) -> tuple[str, dict[str, Any]]:
    cipher, key, _plain = _challenges()[n]
    return cipher, key


def _mutants() -> dict[str, Case]:
    """Keys the reference decoder rejects, each on a key rule (not on the
    demo's missing tables).  Mutations of challenges 01 and 02."""
    c1, k1 = _challenge(1)
    c2, k2 = _challenge(2)
    out: dict[str, Case] = {}

    def add(label: str, cipher: str, key: dict[str, Any], edit: Any) -> None:
        key = json.loads(json.dumps(key))
        edit(key)
        out[label] = (cipher, key)

    def seg(i: int, **fields: Any) -> Any:
        return lambda k: k["segments"][i].update(fields)

    add("(es, zh_daqian) is not a surface", c1, k1, seg(0, language="es"))
    add("route tail of another surface", c1, k1, seg(0, route=["keystroke:es_accent"]))
    add("route tail with a hop after it", c1, k1,
        seg(0, route=["homophone:zh", "keystroke:zh_daqian", "translate:en>zh"]))
    add("unregistered segment language xx (1.1, source ko)", c1, k1,
        lambda k: (k.update(keypath="1.1", source_language="ko"), k["segments"][0].update(language="xx")))
    add("(ru, zh_daqian) is not a surface (1.1, source ru)", c1, k1,
        lambda k: (k.update(keypath="1.1", source_language="ru"), k["segments"][0].update(language="ru")))
    add("challenge-02 relabelled source ru (1.1)", c2, k2, lambda k: k.update(keypath="1.1", source_language="ru"))
    add("challenge-02 relabelled source en (hops start at es)", c2, k2,
        lambda k: k.update(keypath="1.1", source_language="en"))
    add("unknown hop", c2, k2, lambda k: [s.update(route=["translate:es>xx", *s["route"][1:]])
                                          for s in k["segments"] if s["route"][0].startswith("translate:")])
    add("hop chain not connected", c2, k2, lambda k: [s.update(route=["translate:es>en", "translate:ja>zh", *s["route"][2:]])
                                                      for s in k["segments"] if len(s["route"]) > 3])
    add("homophone_index on an es_accent unit", c2, k2,
        lambda k: next(s for s in k["segments"] if s["layout"] == "es_accent")["words"][0]["units"][0]
        .update(homophone_index=0))
    add("1.0 key routed through a non-v1 language", c2, k2,
        lambda k: [s.update(route=["translate:es>ko", *s["route"][1:]])
                   for s in k["segments"] if s["route"][0].startswith("translate:")])
    add("translation record on a hop-free segment", c1, k1,
        lambda k: k["segments"][0]["words"][0].update(translation={"tier": 1, "index": 0}))

    def chain_record(record: dict[str, Any]) -> Any:
        def edit(k: dict[str, Any]) -> None:
            word = next(w for s in k["segments"] if len(s["route"]) > 3 for w in s["words"]
                        if "translations" in w)
            word["translations"][0] = record
        return edit

    add("tier-3 record (with an index) in a chain", c2, k2,
        chain_record({"tier": 3, "index": 0, "text": "to"}))
    add("tier-2 record off the en>zh Daqian path", c2, k2,
        chain_record({"tier": 2, "index": 0, "engine": "mockmt-1", "patch": []}))
    add("tables_sha256 of another length", c1, k1, lambda k: k.update(tables_sha256=k["tables_sha256"][:63]))
    # walk.decode refuses a tier-3 literal that is not valid Unicode
    add("literal with a lone surrogate", c2, k2,
        lambda k: k["segments"][0]["words"][5]["literal"].update(text="\ud800"))
    return out | _schema_mutants()


def _schema_mutants() -> dict[str, Case]:
    """Keys that break only the structural key schema
    (keypath.keyspec.KEY_SCHEMA): mutations of challenges 01 and 02."""
    c1, k1 = _challenge(1)
    c2, k2 = _challenge(2)
    out: dict[str, Case] = {}

    def add(label: str, cipher: str, key: dict[str, Any], edit: Any) -> None:
        key = json.loads(json.dumps(key))
        edit(key)
        out[label] = (cipher, key)

    def seg(i: int, **fields: Any) -> Any:
        return lambda k: k["segments"][i].update(fields)

    def word(i: int, j: int, **fields: Any) -> Any:
        return lambda k: k["segments"][i]["words"][j].update(fields)

    def unit(i: int, j: int, **fields: Any) -> Any:
        return lambda k: k["segments"][i]["words"][j]["units"][0].update(fields)

    add("segment without selector_mode", c1, k1, lambda k: k["segments"][0].pop("selector_mode"))
    add("selector_mode 'random'", c1, k1, seg(0, selector_mode="random"))
    add("hint that is not a string", c2, k2, seg(0, hint=5))
    add("empty route", c1, k1, seg(0, route=[]))
    add("route step that is not a string", c1, k1, seg(0, route=[1, "keystroke:zh_daqian"]))
    add("literal of tier 2", c2, k2, word(0, 5, literal={"tier": 2, "text": " "}))
    add("literal tier true", c2, k2, word(0, 5, literal={"tier": True, "text": " "}))
    add("literal without text", c2, k2, word(0, 5, literal={"tier": 3}))
    add("word entry that is a string", c2, k2, lambda k: k["segments"][0]["words"].append("x"))
    add("word with neither units nor literal", c2, k2, lambda k: k["segments"][0]["words"].append({}))
    add("empty translations list", c2, k2, word(1, 0, translations=[]))
    add("record index -1", c2, k2, word(1, 0, translations=[{"tier": 1, "index": -1}, {"tier": 1, "index": 2}]))
    add("record index 1.5", c2, k2, word(1, 0, translations=[{"tier": 1, "index": 1.5}, {"tier": 1, "index": 2}]))
    add("record tier '1'", c2, k2, word(1, 0, translations=[{"tier": "1", "index": 1}, {"tier": 1, "index": 2}]))
    add("record tier true", c2, k2, word(1, 0, translations=[{"tier": True, "index": 1}, {"tier": 1, "index": 2}]))
    add("tier-1 record without index", c2, k2, word(1, 0, translations=[{"tier": 1}, {"tier": 1, "index": 2}]))
    add("homophone_index -1", c1, k1, unit(0, 0, homophone_index=-1))
    add("homophone_index 1.5", c1, k1, unit(0, 0, homophone_index=1.5))
    add("homophone_index true", c1, k1, unit(0, 0, homophone_index=True))
    add("unit len '3'", c1, k1, unit(0, 0, len="3"))
    add("unit len 0", c1, k1, unit(0, 0, len=0))
    add("segments that is an object", c1, k1, lambda k: k.update(segments={}))
    return out


@NODE
def test_demo_applies_the_key_schema(tmp_path: Path) -> None:
    """The demo checks keys against keypath.keyspec's own KEY_SCHEMA (it
    embeds it): each schema mutant is refused by both decoders at the
    schema, naming the same JSON path."""
    cases = _schema_mutants()
    got = _js_decode(cases, tmp_path)
    for label, (cipher, key) in cases.items():
        py = _py_decode(cipher, key)
        assert py.get("error", "").startswith("$"), (label, py)
        assert got[label].get("error", "").startswith("$"), (label, got[label])
        assert got[label]["error"].split(": ")[0] == py["error"].split(": ")[0], (label, got[label], py)


@NODE
def test_demo_rejects_every_key_the_reference_decoder_rejects(tmp_path: Path) -> None:
    """The demo's key checks follow the registry: each mutant the reference
    decoder rejects is rejected by the demo too, and every shipped
    challenge still decodes in both."""
    cases = _mutants()
    for label, (cipher, key) in cases.items():
        assert "error" in _py_decode(cipher, key), label
    for n in _challenges():
        cases[f"shipped challenge-{n:02d}"] = _challenge(n)
    got = _js_decode(cases, tmp_path)
    for n in _challenges():
        assert got.pop(f"shipped challenge-{n:02d}") == _py_decode(*_challenge(n))
    accepted = {label: r for label, r in got.items() if "error" not in r}
    assert accepted == {}, f"demo accepted keys the reference decoder rejects: {accepted}"
    # rejected on the key rule itself, not for a table the demo lacks
    assert not [label for label, r in got.items() if "not embedded" in r["error"]]


# Per tampering: what the reference decoder and the demo must each say.
_WRONG_LAYOUT = (
    r"is not a layout registered for|are not the route tail|is not a v1 layout",
    r"is not a registered surface|is not the tail registered|1\.0 key cannot use layout",
)
_ALPHABET = (r"outside the \w+ alphabet", r"outside the \w+ alphabet")
_HOMOPHONE_RANGE = (r"homophone_index \d+ out of range", r"homophone_index \d+ out of range")
_NO_HOMOPHONE_LAYER = (r"has no homophone layer", r"has no homophone layer")
_HOP_RANGE = (r"translation index \d+ out of range", r"translation index \d+ out of range")
_CUT_SHORT = (r"ciphertext ends mid-unit", r"ciphertext ends mid-unit")
_LEFT_OVER = (r"1 unconsumed ciphertext characters", r"1 unconsumed ciphertext characters")
_UNION = sorted(set().union(*(s.alphabet for s in registry.SURFACES.values())))
# The shape rules of keypath/layouts/*.py: a unit of in-alphabet keys that
# does not parse, as opposed to one that parses to a reading with no
# candidates (which the demo cannot tell from a reading it does not embed).
_SHAPE_RULES = (
    "symbol after tone mark", "tone key not final", "bare tone key",      # zh_daqian
    "does not end in a tone digit", "bare tone digit", "a spelling is a-z",  # zh_pinyin
    "types no single syllable or jamo",                                   # ko_dubeolsik
    "has no base letter", "no variant",                                   # es_accent
)


def _malformed(surface: Any, chunk: str, selector_mode: str) -> dict[str, str]:
    """For each shape rule, the first in-alphabet one-key change of `chunk`
    (by position, then key) that the reference decoder refuses on that
    rule; none on ЙЦУКЕН, where every key is a letter."""
    found: dict[str, str] = {}
    for i in range(len(chunk)):
        for ch in sorted(surface.alphabet):
            mutant = chunk[:i] + ch + chunk[i + 1 :]
            try:
                surface.unit_candidates(mutant, selector_mode)
            except KeypathError as exc:
                rule = next((r for r in _SHAPE_RULES if r in str(exc)), None)
                if rule is not None:
                    found.setdefault(rule, mutant)
    return found


def _hop_edge(step: str) -> Any:
    a, b = step.removeprefix(registry.HOP_PREFIX).split(">")
    return registry.HOPS[(a, b)].edge


def _records_field(word: dict[str, Any]) -> str:
    return "translations" if "translations" in word else "translation"


def _records(word: dict[str, Any]) -> list[dict[str, Any]]:
    records = word.get(_records_field(word))
    return [] if records is None else records if isinstance(records, list) else [records]


def _walk(cipher: str, key: dict[str, Any]) -> list[dict[str, Any]]:
    """Every keyed word, with where it starts and each index it selects:
    homophone indices (with their list's length) and hop records (each
    with the word its list belongs to and that list's length)."""
    words = []
    pos = 0
    for si, segment in enumerate(key["segments"]):
        surface = registry.surface(segment["language"], segment["layout"])
        assert surface is not None
        hops, _tail = registry.split_route(segment["route"])
        for wi, word in enumerate(segment["words"]):
            if "literal" in word:
                continue
            start, units = pos, []
            for ui, unit in enumerate(word["units"]):
                chunk = cipher[pos : pos + unit["len"]]
                count = (len(surface.unit_candidates(chunk, segment["selector_mode"]).candidates)
                         if surface.homophone_layer else None)
                units.append({"ui": ui, "pos": pos, "chunk": chunk, "count": count,
                              "index": unit.get("homophone_index")})
                pos += unit["len"]
            text = surface.decode_word(cipher, start, word["units"], segment["selector_mode"])[0]
            records = []
            for h in reversed(range(len(hops))):
                candidates = _hop_edge(hops[h]).backward(text)
                index = _records(word)[h]["index"]
                records.append({"h": h, "hop": hops[h], "word": text, "count": len(candidates),
                                "index": index})
                text = candidates[index]
            words.append({"si": si, "wi": wi, "surface": surface, "units": units,
                          "records": records[::-1]})
    assert pos == len(cipher)
    return words


def _set_record_index(key: dict[str, Any], si: int, wi: int, h: int, index: int) -> None:
    word = key["segments"][si]["words"][wi]
    if _records_field(word) == "translations":
        word["translations"][h]["index"] = index
    else:
        word["translation"]["index"] = index


def _tampered() -> dict[str, tuple[str, dict[str, Any], tuple[str, str]]]:
    """For every demo challenge and each of its segments: a wrong layout
    name (the next registered layout), a character outside the segment's
    layout alphabet (the first of the §4 union that is not in it) in its
    first unit, that unit made malformed by one in-alphabet key (where the
    layout has such units), that unit's homophone_index set to its list's
    length (or, on a surface with no homophone layer, a homophone_index),
    and each hop record of its first translated word set to its list's
    length.  And the ciphertext one key short, and one key too long."""
    layouts = registry.registered_layouts()
    out = {}
    for n, (cipher, key, _plain) in _challenges().items():
        def add(label: str, text: str, edit: Callable[[dict[str, Any]], None],
                expect: tuple[str, str], _n: int = n, _key: dict[str, Any] = key) -> None:
            mutant = copy.deepcopy(_key)
            edit(mutant)
            out[f"challenge-{_n:02d} {label}"] = (text, mutant, expect)

        add("ciphertext one key short", cipher[:-1], lambda k: None, _CUT_SHORT)
        add("ciphertext one key too long", cipher + cipher[-1], lambda k: None, _LEFT_OVER)
        for si, segment in enumerate(key["segments"]):
            wrong = layouts[(layouts.index(segment["layout"]) + 1) % len(layouts)]
            add(f"segment {si}: layout {wrong} for {segment['layout']}", cipher,
                lambda k, si=si, wrong=wrong: k["segments"][si].update(layout=wrong), _WRONG_LAYOUT)
        seen_units: set[int] = set()
        seen_hops: set[int] = set()
        for word in _walk(cipher, key):
            si, wi, surface = word["si"], word["wi"], word["surface"]
            if si not in seen_units:
                seen_units.add(si)
                unit = word["units"][0]
                bad = next(ch for ch in _UNION if ch not in surface.alphabet)
                pos = unit["pos"]
                add(f"segment {si}: {bad!r} in unit {unit['chunk']!r} ({surface.layout})",
                    cipher[:pos] + bad + cipher[pos + 1 :], lambda k: None, _ALPHABET)
                mode = key["segments"][si]["selector_mode"]
                for rule, malformed in _malformed(surface, unit["chunk"], mode).items():
                    add(f"segment {si}: malformed unit {malformed!r} for {unit['chunk']!r} "
                        f"({surface.layout}: {rule})",
                        cipher[:pos] + malformed + cipher[pos + len(malformed) :], lambda k: None,
                        (re.escape(rule), re.escape(rule)))
                if surface.homophone_layer:
                    add(f"segment {si}: homophone_index {unit['count']} of {unit['chunk']!r}", cipher,
                        lambda k, si=si, wi=wi, c=unit["count"]:
                        k["segments"][si]["words"][wi]["units"][0].update(homophone_index=c),
                        _HOMOPHONE_RANGE)
                else:
                    add(f"segment {si}: homophone_index on {surface.name}", cipher,
                        lambda k, si=si, wi=wi:
                        k["segments"][si]["words"][wi]["units"][0].update(homophone_index=0),
                        _NO_HOMOPHONE_LAYER)
            if word["records"] and si not in seen_hops:
                seen_hops.add(si)
                for record in word["records"]:
                    add(f"segment {si}: {record['hop']} index {record['count']} for {record['word']!r}",
                        cipher, lambda k, si=si, wi=wi, h=record["h"], c=record["count"]:
                        _set_record_index(k, si, wi, h, c), _HOP_RANGE)
    return out


def test_every_challenge_gets_each_kind_of_tampering() -> None:
    labels = list(_tampered())
    for n in _challenges():
        mine = [label for label in labels if label.startswith(f"challenge-{n:02d} ")]
        assert any(" layout " in label for label in mine), n
        assert any(" in unit " in label for label in mine), n
        assert any(" malformed unit " in label for label in mine), n
        assert any("homophone_index" in label for label in mine), n
    # the malformed-unit tampering breaks every shape rule of the layouts the
    # challenges type on, except the bare tone key/digit (a one-key change of
    # a unit of 2+ keys never leaves a lone key) and "symbol after tone mark"
    # (unreachable: a tone key before a symbol already fails "not final")
    rules = {rule for label in labels for rule in _SHAPE_RULES if f": {rule})" in label}
    assert rules == set(_SHAPE_RULES) - {"bare tone key", "bare tone digit", "symbol after tone mark"}
    # the translation-index tampering reaches every hop the challenges use
    hops = {h for _c, key, _p in _challenges().values() for s in key["segments"]
            for h in registry.split_route(s["route"])[0]}
    assert {h for h in hops if any(f": {h} index " in label for label in labels)} == hops


@NODE
def test_demo_rejects_tampered_challenge_keys_like_the_reference_decoder(tmp_path: Path) -> None:
    """For every demo challenge: an index out of range, a wrong layout
    name, a malformed unit and a character outside the layout's alphabet
    are rejected by the
    reference decoder and by the demo, both for that reason — never for a
    table the demo lacks."""
    cases = _tampered()
    got = _js_decode({label: (c, k) for label, (c, k, _e) in cases.items()}, tmp_path)
    for label, (cipher, key, (py_expect, js_expect)) in cases.items():
        py = _py_decode(cipher, key)
        assert "error" in py and re.search(py_expect, py["error"]), (label, py)
        assert "error" in got[label] and re.search(js_expect, got[label]["error"]), (label, got[label])
        assert "not embedded" not in got[label]["error"], label


@NODE
def test_demo_never_misreads_an_in_range_index(tmp_path: Path) -> None:
    """Each index of every demo challenge's key moved to the next candidate (when
    there is one): the demo decodes exactly what the reference decoder
    does, or — past the prefix it embeds — refuses, naming the missing
    table data; it never returns a different text."""
    cases: dict[str, Case] = {}
    for n, (cipher, key, _plain) in _challenges().items():
        for word in _walk(cipher, key):
            si, wi = word["si"], word["wi"]
            for unit in word["units"]:
                if unit["count"] is not None and unit["index"] + 1 < unit["count"]:
                    mutant = copy.deepcopy(key)
                    mutant["segments"][si]["words"][wi]["units"][unit["ui"]]["homophone_index"] += 1
                    cases[f"challenge-{n:02d} {si}/{wi}/{unit['ui']} {unit['chunk']} +1"] = (cipher, mutant)
            for record in word["records"]:
                if record["index"] + 1 < record["count"]:
                    mutant = copy.deepcopy(key)
                    _set_record_index(mutant, si, wi, record["h"], record["index"] + 1)
                    cases[f"challenge-{n:02d} {si}/{wi} {record['hop']} +1"] = (cipher, mutant)
    assert len(cases) > 50
    got = _js_decode(cases, tmp_path)
    decoded = 0
    for label, (cipher, key) in cases.items():
        py = _py_decode(cipher, key)
        if "ok" in got[label]:
            decoded += 1
            assert got[label] == py, label
        else:
            assert "error" in py or "not embedded in this demo" in got[label]["error"], (label, got[label])
    assert decoded > 0  # some +1 candidates are inside a prefix another unit needs


@NODE
def test_demo_checks_the_edition_lists_the_tables_a_key_reads(tmp_path: Path) -> None:
    """docs/07 §1.5(b): every demo challenge's key relabelled with every known
    edition — the demo decodes it iff the reference decoder does (an older
    edition does not list the Pinyin, Korean or Russian tables)."""
    cases: dict[str, Case] = {}
    for n, (cipher, key, _plain) in _challenges().items():
        for sha in sorted(known_editions()):
            cases[f"challenge-{n:02d} as {sha[:12]}"] = (cipher, {**key, "tables_sha256": sha})
    got = _js_decode(cases, tmp_path)
    rejected = 0
    for label, (cipher, key) in cases.items():
        py = _py_decode(cipher, key)
        if "ok" in py:
            assert got[label] == py, label
        else:
            rejected += 1
            assert re.search(r"does not list", py["error"]), (label, py)
            assert re.search(r"does not list", got[label].get("error", "")), (label, got[label])
    assert rejected > 0


# ------------------------------------------------------ the embedded tables

def test_demo_embeds_the_registry() -> None:
    tables = _embedded_tables()
    assert tables["languages"] == list(registry.LANGUAGES)
    assert tables["hops"] == [h.name for h in registry.HOPS.values()]
    assert tables["hopTables"] == {h.name: list(h.tables) for h in registry.HOPS.values()}
    assert {(lang, lay) for lang, lays in tables["surfaces"].items() for lay in lays} == set(
        registry.SURFACES)
    for (lang, layout), surface in registry.SURFACES.items():
        assert tables["surfaces"][lang][layout] == {
            "routeTail": list(surface.route_tail), "homophoneLayer": surface.homophone_layer,
            "alphabet": "".join(sorted(surface.alphabet)), "tables": list(surface.tables)}
    from keypath.editions import edition_tables

    assert tables["editionTables"] == {sha: sorted(edition_tables(sha)) for sha in known_editions()}
    from keypath.keyspec import KEY_SCHEMA

    assert tables["keySchema"] == KEY_SCHEMA


def _backward() -> dict[str, Callable[[str], tuple[str, ...]]]:
    edges: dict[str, Callable[[str], tuple[str, ...]]] = {
        h.name: h.edge.backward for h in registry.HOPS.values()}
    edges[zh.HOMOPHONE.name] = zh.HOMOPHONE.backward
    edges[zh_ko_hanja.HANJA.name] = zh_ko_hanja.HANJA.backward
    return edges


def test_demo_embedded_tables_are_the_tables() -> None:
    """Each embedded candidate list is [its full length, a non-empty prefix
    of it]; each key map is its table's; each Pinyin spelling is the one
    zh_pinyin.tsv gives its base."""
    tables = _embedded_tables()
    backward = _backward()
    for edge, lists in tables["lists"].items():
        for value, (count, prefix) in lists.items():
            full = backward[edge](value)
            assert count == len(full) and prefix and prefix == list(full[: len(prefix)]), (edge, value)
    layouts = tables["layouts"]
    assert set(layouts) == {s["layout"] for _c, k, _p in _challenges().values() for s in k["segments"]}
    t = zh_daqian()
    assert layouts["zh_daqian"] == {
        "keyToSymbol": {v: k for k, v in t.symbol_to_key.items()},
        "keyToTone": {v: k for k, v in t.tone_to_key.items()}}
    assert layouts["es_accent"] == {"variants": {b + d: v for b, d, v in es_accent().rows}}
    assert layouts["ru_jcuken"] == {"keysByLetter": dict(ru_jcuken().keys_by_letter)}
    assert layouts["ko_dubeolsik"]["keysByJamo"] == dict(ko_dubeolsik().keys_by_jamo)
    from keypath.layouts import ko_dubeolsik as ko_layout
    from keypath.layouts import zh_pinyin as pinyin_layout

    assert {k: v for k, v in layouts["ko_dubeolsik"].items() if k != "keysByJamo"} == {
        "initials": ko_layout.INITIALS, "vowels": ko_layout.VOWELS,
        "finals": list(ko_layout.FINALS), "jamoFirst": ko_layout.JAMO_FIRST,
        "jamoLast": ko_layout.JAMO_LAST, "syllableFirst": ko_layout.SBASE,
        "syllableLast": ko_layout.SLAST}
    pinyin = layouts["zh_pinyin"]
    assert pinyin["markByDigit"] == {d: m for m, d in pinyin_layout.TONE_DIGITS.items()}
    by_base = zh_pinyin().spelling_by_base
    assert pinyin["baseBySpelling"] and all(
        by_base[base] == spelling for spelling, base in pinyin["baseBySpelling"].items())


_NODE_ABLATE = _NODE_LOAD + r"""
const { decodeKeypath, CHALLENGES, TABLES } = m.exports;
function failures() {
  const out = [];
  for (const [n, c] of Object.entries(CHALLENGES)) {
    try {
      if (decodeKeypath(c.cipher, c.key) !== c.plaintext) out.push(`#${n} MISREAD`);
    } catch (e) { out.push(`#${n} ${e.message}`); }
  }
  return out;
}
const report = { baseline: failures() };
function ablate(label, remove, restore) { remove(); report[label] = failures(); restore(); }
for (const [edge, lists] of Object.entries(TABLES.lists))
  for (const [value, entry] of Object.entries(lists)) {
    const prefix = entry[1];
    if (!prefix.length) { report[`list ${edge} ${value}`] = []; continue; }
    let last;
    ablate(`list ${edge} ${value}`, () => { last = prefix.pop(); }, () => { prefix.push(last); });
  }
const spellings = TABLES.layouts.zh_pinyin ? TABLES.layouts.zh_pinyin.baseBySpelling : {};
for (const [spelling, base] of Object.entries(spellings))
  ablate(`spelling ${spelling}`, () => { delete spellings[spelling]; }, () => { spellings[spelling] = base; });
for (const [layout, data] of Object.entries(TABLES.layouts))
  ablate(`layout ${layout}`, () => { delete TABLES.layouts[layout]; }, () => { TABLES.layouts[layout] = data; });
report.after = failures();
console.log(JSON.stringify(report));
"""


@NODE
def test_demo_embeds_only_what_the_challenges_need() -> None:
    """Minimal tables (docs/07 §10): dropping the last embedded candidate of
    any list, any embedded Pinyin spelling or any embedded key map makes
    some demo challenge undecodable — the demo refuses it, naming what it
    lacks, and never misreads it."""
    report = json.loads(_node(_NODE_ABLATE))
    assert report.pop("baseline") == [] and report.pop("after") == []
    assert len(report) > 20
    for label, failures in report.items():
        assert failures, f"{label} is embedded but no demo challenge needs it"
        for failure in failures:
            assert "MISREAD" not in failure and "not embedded in this demo" in failure, (label, failure)
