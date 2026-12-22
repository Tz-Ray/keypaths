"""M16 acceptance, JIS kana (docs/10 §5, §1.5, §2.1, §3.1, §3.3, §8.2, §8.6,
§10 M16 "Kana"): the (ja, ja_kana) surface end to end.

- Registry (§1.3): surface ordinal 14, the third M16 append, right after
  (zh, zh_jyutping); its layout after zh_jyutping's; ja's default is still
  ja_romaji.  Route tail `homophone:ja`, `keystroke:ja_kana`; keyed only;
  the 54-symbol alphabet of §5, the one alphabet with a backslash
  (Amendment A); ja_skk.tsv, ja_romaji.tsv and ja_kana.tsv.
- The §5 goldens (tests/golden/vectors_ja_kana.json, equal to the spec's
  paragraph): keys, the kana reading, and the keyed ja_romaji twin's words
  and index; `4[` (ゔ) is rejected.
- ja_romaji with another keystroke edge: every JA_CORPUS text on ja_kana
  has exactly the word structure and homophone indices of its keyed
  ja_romaji key; a ja_romaji + ja_kana message round-trips; so does one
  whose ciphertext has kana `\\` next to ЙЦУКЕН `[`, via `keypath decode
  --ciphertext-file`.
- Keyed only (§5, §2.1): inline raises EncodeError on encode; a hand-set
  inline key (JSON, or kp1 flags bit 0) raises KeyValidationError, §5's
  `t3` negative golden included; decode_unit never splits a trailing digit.
- lookup's reading line is the kana (§8.2); trace's reading option covers
  ja_kana (§8.6); the frozen demo refuses a kana key.
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from keypath import registry, trace as trace_module
from keypath.cli import main
from keypath.editions import edition_tables, known_editions
from keypath.errors import DecodeError, EncodeError, KeyValidationError
from keypath.keycodec import pack, payload, text, unpack
from keypath.keyspec import dumps_key, loads_key, validate_key
from keypath.layouts import ja_kana as kana_layout
from keypath.layouts.ja_romaji import romaji_to_kana
from keypath.lookup import lookup
from keypath.normalize import normalize
from keypath.tables import jmdict, skk, tables_sha256
from keypath.walk import decode, encode
from test_walk_roundtrip_ja_es import JA_CORPUS

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "10-v3-spec.md"
GOLDEN = json.loads((ROOT / "tests" / "golden" / "vectors_ja_kana.json").read_text(encoding="utf-8"))
VECTORS = GOLDEN["vectors"]
TAIL = ["homophone:ja", "keystroke:ja_kana"]


def _spec_section() -> str:
    return SPEC.read_text(encoding="utf-8").split("## 5. Japanese kana (`ja_kana`)", 1)[1].split(
        "\n## 6.", 1)[0]


def _spec_alphabet() -> frozenset[str]:
    """§5's "Alphabet (54 symbols): …" line, its code spans and ranges."""
    line = " ".join(_spec_section().split("Alphabet (54 symbols):", 1)[1].split(".\n", 1)[0].split())
    out: set[str] = set()
    for span in re.findall(r"`` (.) ``|`([^`]+)`(?:–`([^`]+)`)?", line):
        single, first, last = span
        if single:
            out.add(single)
        elif last:
            out.update(chr(c) for c in range(ord(first), ord(last) + 1))
        else:
            out.update(first)
    return frozenset(out)


def _units(key: dict[str, Any]) -> list[dict[str, Any]]:
    return [u for s in key["segments"] for w in s["words"] for u in w.get("units", [])]


def _shape(key: dict[str, Any]) -> list[Any]:
    """A key's words without the unit lens: literals, records, and each
    unit's homophone_index (or None)."""
    out = []
    for segment in key["segments"]:
        for word in segment["words"]:
            if "literal" in word:
                out.append(("literal", word["literal"]["text"]))
                continue
            records = {k: v for k, v in word.items() if k != "units"}
            out.append((json.dumps(records, sort_keys=True),
                        [u.get("homophone_index") for u in word["units"]]))
    return out


# ================================================================ registry

def test_registered_as_the_third_m16_append() -> None:
    """§1.3: (ja, ja_kana) is appended after (zh, zh_jyutping), ordinal 14;
    its layout after zh_jyutping's; ja's default stays ja_romaji."""
    surfaces = tuple(registry.SURFACES)
    assert surfaces[12:15] == (("zh", "zh_eten"), ("zh", "zh_jyutping"), ("ja", "ja_kana"))
    assert registry.surface_ordinal("ja", "ja_kana") == 14
    assert registry.surface_ordinal("ja", "ja_kana") >= registry.STRICT_SELECTOR_ORDINAL
    layouts = registry.registered_layouts()
    assert layouts[layouts.index("zh_jyutping") + 1] == "ja_kana"
    assert tuple(registry.LAYOUTS)[layouts.index("ja_kana")] == "ja_kana"
    assert registry.layouts_for("ja") == ("ja_romaji", "ja_kana")
    assert registry.LANGUAGES["ja"].default_layout == "ja_romaji"
    registry.check_registry()


def test_surface_declarations() -> None:
    """§3.1's kana row: ja_skk.tsv, ja_romaji.tsv and ja_kana.tsv; index;
    keyed; the 54 symbols of §5; the candidate layer and glosses are
    ja_romaji's."""
    surface = registry.SURFACES[("ja", "ja_kana")]
    romaji = registry.SURFACES[("ja", "ja_romaji")]
    assert surface.route_tail == tuple(TAIL)
    assert surface.route_tail[0] == romaji.route_tail[0]
    assert surface.alphabet == _spec_alphabet() == kana_layout.ALPHABET
    assert len(surface.alphabet) == 54 and "\\" in surface.alphabet and " " not in surface.alphabet
    assert surface.tables == ("ja_skk.tsv", "ja_romaji.tsv", "ja_kana.tsv")
    assert surface.homophone_layer is True
    assert surface.selector_modes == ("keyed",)
    assert surface.units is not None and surface.romanize is None
    assert surface.gloss is romaji.gloss  # JMdict


def test_amendment_a_backslash_only_on_ja_kana(monkeypatch: pytest.MonkeyPatch) -> None:
    """§1.5: no space in any alphabet; `\\` only when the layout is ja_kana."""
    import dataclasses
    from types import MappingProxyType

    assert [s.layout for s in registry.SURFACES.values() if "\\" in s.alphabet] == ["ja_kana"]
    assert registry.BACKSLASH_LAYOUT == "ja_kana"
    romaji = registry.SURFACES[("ja", "ja_romaji")]
    leaky = dataclasses.replace(romaji, alphabet=romaji.alphabet | {"\\"})
    monkeypatch.setattr(registry, "SURFACES",
                        MappingProxyType({**registry.SURFACES, ("ja", "ja_romaji"): leaky}))
    with pytest.raises(AssertionError, match="backslash"):
        registry.check_registry()
    kana = registry.SURFACES[("ja", "ja_kana")]
    spaced = dataclasses.replace(kana, alphabet=kana.alphabet | {" "})
    monkeypatch.setattr(registry, "SURFACES",
                        MappingProxyType({**registry.SURFACES, ("ja", "ja_romaji"): romaji,
                                          ("ja", "ja_kana"): spaced}))
    with pytest.raises(AssertionError):
        registry.check_registry()


# ================================================================= goldens

def _spec_goldens() -> list[tuple[str, str]]:
    """§5's **Goldens** paragraph: (text, keys) in order, 日本語's given
    after its `=` reading."""
    para = " ".join(_spec_section().split("**Goldens**", 1)[1].split())
    rows = []
    for m in re.finditer(r"(?:^|; )(?:\(keys; keyed index\): )?(\S+?)(?: = \S+ \(`ja_romaji` `\w+`\))? "
                         r"`([^`]+)`", para):
        rows.append((m.group(1), m.group(2)))
    return rows


def test_the_golden_file_is_the_spec_paragraph() -> None:
    assert [(v["plaintext"], v["ciphertext"]) for v in VECTORS] == _spec_goldens()
    para = " ".join(_spec_section().split("**Goldens**", 1)[1].split())
    assert "ありがとう `3lt[s4` (kana identity)" in para
    assert "日本語 = にっぽんご (`ja_romaji` `nipponngo`) `iZ-]yb[` [7] idx 0" in para
    by = {v["plaintext"]: v for v in VECTORS}
    assert by["ありがとう"]["homophone_index"] is None
    assert (by["日本語"]["reading"], by["日本語"]["romaji"], by["日本語"]["unit_lens"],
            by["日本語"]["homophone_index"]) == ("にっぽんご", "nipponngo", [7], 0)


@pytest.mark.parametrize("vec", VECTORS, ids=[v["plaintext"] for v in VECTORS])
def test_golden_encode_and_decode(vec: dict[str, Any]) -> None:
    result = encode(vec["plaintext"], source_language="ja", layout="ja_kana")
    assert result.ciphertext == vec["ciphertext"]
    [unit] = _units(result.key)
    assert [unit["len"]] == vec["unit_lens"] == [len(vec["ciphertext"])]
    assert unit.get("homophone_index") == vec["homophone_index"]
    [segment] = result.key["segments"]
    assert segment["route"] == TAIL
    assert (segment["language"], segment["layout"], segment["selector_mode"]) == (
        "ja", "ja_kana", "keyed")
    assert result.leakage == 0.0
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == vec["plaintext"]
    surface = registry.SURFACES[("ja", "ja_kana")]
    parsed = surface.unit_candidates(vec["ciphertext"], "keyed")
    assert parsed.reading == vec["reading"]
    if vec["homophone_index"] is None:
        assert surface.decode_unit(vec["ciphertext"], {"len": unit["len"]}, "keyed") == vec[
            "plaintext"]
    else:
        assert parsed.candidates[vec["homophone_index"]] == vec["plaintext"]
    # the keyed ja_romaji twin: the same words and index, other keys
    romaji = encode(vec["plaintext"], source_language="ja", layout="ja_romaji")
    assert romaji.ciphertext == vec["romaji"] and romaji_to_kana(vec["romaji"]) == vec["reading"]
    assert _shape(romaji.key) == _shape(result.key)
    assert kana_layout.kana_to_keys(vec["reading"]) == vec["ciphertext"]
    assert kana_layout.keys_to_kana(vec["ciphertext"]) == vec["reading"]


def test_vu_is_rejected() -> None:
    """§5: ゔ is typeable on neither ja surface, so `4[` is rejected (and
    ゔ as text is a tier-3 literal on both)."""
    assert GOLDEN["rejected"] == ["4["]
    [entry] = lookup(["4["], "ja_kana")["chunks"][0]["surfaces"]
    assert not entry["well_formed"]
    assert entry["error"] == ("key '[' (゛) at position 1 of unit '4[' voices no kana after '4' "
                              "on layout ja_kana")
    surface = registry.SURFACES[("ja", "ja_kana")]
    with pytest.raises(DecodeError, match="malformed unit '4\\['"):
        surface.decode_unit("4[", {"len": 2}, "keyed")
    for layout in ("ja_romaji", "ja_kana"):
        result = encode("ゔ", source_language="ja", layout=layout)
        assert result.ciphertext == "" and result.key["segments"][0]["words"] == [
            {"literal": {"tier": 3, "text": "ゔ"}}]
    with pytest.raises(Exception, match="cannot be typed"):
        kana_layout.kana_to_keys("ゔ")


def test_lheu_parses_on_ja_kana() -> None:
    """docs/10 §1.9: `lheu` also parses on ja_kana, as りくいな (a kana
    reading with no SKK entry: a kana-identity unit)."""
    [entry] = lookup(["lheu"], "ja_kana")["chunks"][0]["surfaces"]
    assert (entry["well_formed"], entry["reading"], entry["identity"]) == (
        True, GOLDEN["lheu"], True)
    assert "りくいな" not in skk().valid_readings


# ================================================ ja_romaji, another edge

@pytest.mark.parametrize("text_", JA_CORPUS)
def test_ja_corpus_equals_the_keyed_romaji_key(text_: str) -> None:
    """§10 M16: every JA_CORPUS key re-encoded on ja_kana has exactly the
    word structure and homophone indices of the keyed ja_romaji key; each
    unit's keys are the kana keys of the romaji unit's reading."""
    romaji = encode(text_, source_language="ja", layout="ja_romaji")
    kana = encode(text_, source_language="ja", layout="ja_kana")
    assert _shape(kana.key) == _shape(romaji.key)
    pos_r = pos_k = 0
    for ru, ku in zip(_units(romaji.key), _units(kana.key)):
        reading = romaji_to_kana(romaji.ciphertext[pos_r:pos_r + ru["len"]])
        assert kana.ciphertext[pos_k:pos_k + ku["len"]] == kana_layout.kana_to_keys(reading)
        pos_r += ru["len"]
        pos_k += ku["len"]
    assert (pos_r, pos_k) == (len(romaji.ciphertext), len(kana.ciphertext))
    assert kana.leakage == romaji.leakage
    assert set(kana.ciphertext) <= kana_layout.ALPHABET
    assert decode(kana.ciphertext, loads_key(dumps_key(kana.key))) == normalize(text_, "ja")


def test_a_romaji_and_kana_message_round_trips() -> None:
    """§10 M16: one ja text, both keyboards, alternating."""
    plain = "東京は日本の首都です"
    segments = [
        {"length": 3, "route": "ja", "layout": "ja_romaji"},
        {"length": 3, "route": "ja", "layout": "ja_kana"},
        {"length": 4, "route": "ja", "layout": "ja_romaji", "selector_mode": "inline"},
    ]
    result = encode(plain, source_language="ja", segments=segments)
    assert [s["layout"] for s in result.key["segments"]] == ["ja_romaji", "ja_kana", "ja_romaji"]
    assert decode(result.ciphertext, loads_key(dumps_key(result.key))) == plain
    en = encode("hello useless dream", source_language="en", segments=[
        {"length": 6, "route": "ja", "layout": "ja_romaji"},
        {"length": 13, "route": "ja", "layout": "ja_kana"},
    ])
    assert decode(en.ciphertext, en.key) == "hello useless dream"
    assert [s["route"][-1] for s in en.key["segments"]] == ["keystroke:ja_romaji",
                                                           "keystroke:ja_kana"]


def test_en_to_ja_chains_equal_romaji() -> None:
    """Every hop into ja works unchanged: the same words and records."""
    for plain in ("useless dream", "the insect and the village", "good morning"):
        romaji = encode(plain, source_language="en", route_language="ja")
        kana = encode(plain, source_language="en", route_language="ja", layout="ja_kana")
        assert _shape(kana.key) == _shape(romaji.key)
        assert all(s["route"] == ["translate:en>ja", *TAIL] for s in kana.key["segments"])
        assert decode(kana.ciphertext, loads_key(dumps_key(kana.key))) == normalize(plain, "en")


def test_backslash_next_to_a_jcuken_bracket_via_ciphertext_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """§10 M16: a ciphertext with kana `\\` (む) right after ЙЦУКЕН `[` (х)
    round-trips through `keypath decode --ciphertext-file` (§3.3: never as
    an argument)."""
    key_file = tmp_path / "key.json"
    segments = json.dumps([{"length": 8, "route": "ru", "layout": "ru_jcuken"},
                           {"length": 8, "route": "ja", "layout": "ja_kana"}])
    assert main(["encode", "--source-lang", "en", "--segments", segments,
                 "--out", str(key_file), "laughter useless"]) == 0
    ciphertext = capsys.readouterr().out.splitlines()[0]
    assert ciphertext == "cvt[\\94"
    assert "[\\" in ciphertext
    key = json.loads(key_file.read_text(encoding="utf-8"))
    assert [s["layout"] for s in key["segments"]] == ["ru_jcuken", "ja_kana"]
    cipher_file = tmp_path / "ciphertext.txt"
    cipher_file.write_text(ciphertext, encoding="utf-8")
    assert main(["decode", "--key", str(key_file), "--ciphertext-file", str(cipher_file)]) == 0
    assert capsys.readouterr().out == "laughter useless\n"
    assert main(["trace", "--key", str(key_file), "--ciphertext-file", str(cipher_file)]) == 0
    out = capsys.readouterr().out
    assert "segment 2 · (ja, ja_kana) · keyed · hops en>ja" in out
    assert "\\94 → むよう" in out


# ============================================================ keyed only

def test_inline_raises_on_encode() -> None:
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("東京", source_language="ja", layout="ja_kana", selector_mode="inline")
    with pytest.raises(EncodeError, match="inline selector mode is not available"):
        encode("東京", source_language="ja", segments=[
            {"length": 2, "route": "ja", "layout": "ja_kana", "selector_mode": "inline"}])
    surface = registry.SURFACES[("ja", "ja_kana")]
    with pytest.raises(EncodeError, match="digits are kana keys"):
        surface.encode_word("東京", "inline")


def test_a_hand_set_inline_key_raises() -> None:
    """§2.1, §5: ordinal 14 ≥ 8, so an inline selector fails validate_key;
    kp1 refuses it both ways (flags bit 0)."""
    result = encode("東京", source_language="ja", layout="ja_kana")
    inline = copy.deepcopy(result.key)
    inline["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError, match="selector_mode"):
        validate_key(inline)
    with pytest.raises(KeyValidationError):
        decode(result.ciphertext, inline)
    with pytest.raises(KeyValidationError):
        loads_key(json.dumps(inline))
    s = pack(result.key)
    assert dumps_key(unpack(s)) == dumps_key(result.key)
    flagged = text(payload(inline))
    assert flagged != s
    with pytest.raises(KeyValidationError, match="selector"):
        pack(inline)
    with pytest.raises(KeyValidationError, match="selector"):
        unpack(flagged)


def test_the_t3_negative_golden() -> None:
    """§5: the chunk `t3` with unit {"len": 2} under an inline key raises
    KeyValidationError; keyed it reads かあ, never 可 (ja_romaji's inline
    split would take the `3` as selector 3 of か)."""
    neg = GOLDEN["inline_negative"]
    assert (neg["chunk"], neg["unit"]) == ("t3", {"len": 2})
    minted = encode(neg["keyed"], source_language="ja", layout="ja_kana")
    assert minted.ciphertext == neg["chunk"]
    assert _units(minted.key) == [neg["unit"]]
    assert decode(neg["chunk"], minted.key) == neg["keyed"] == "かあ"
    inline = copy.deepcopy(minted.key)
    inline["segments"][0]["selector_mode"] = "inline"
    with pytest.raises(KeyValidationError):
        decode(neg["chunk"], inline)
    with pytest.raises(KeyValidationError):
        unpack(text(payload(inline)))
    # what the reused romaji rule would have read: か, candidate 3
    assert kana_layout.keys_to_kana("t") == "か"
    assert skk().candidates_by_reading["か"][2] == neg["romaji_inline_would_read"] == "可"


def test_decode_unit_never_splits_a_trailing_digit() -> None:
    surface = registry.SURFACES[("ja", "ja_kana")]
    for mode in ("keyed", "inline"):
        assert surface.decode_unit("t3", {"len": 2}, mode) == "かあ"
        assert surface.decode_unit("t3", {"len": 2, "homophone_index": 0}, mode) == "母"
        parsed = surface.unit_candidates("t3", mode)
        assert (parsed.reading, parsed.selected, parsed.candidates) == ("かあ", None, ("母",))
    assert surface.unit_candidates("1", "keyed").reading == "ぬ"


def test_index_errors() -> None:
    result = encode("東京", source_language="ja", layout="ja_kana")
    far = copy.deepcopy(result.key)
    n = len(skk().candidates_by_reading["とうきょう"])
    far["segments"][0]["words"][0]["units"][0]["homophone_index"] = n
    with pytest.raises(DecodeError, match=f"out of range for 'とうきょう' \\({n} candidates\\)"):
        decode(result.ciphertext, far)
    lone = encode("りくいな", source_language="ja", layout="ja_kana")
    indexed = copy.deepcopy(lone.key)
    indexed["segments"][0]["words"][0]["units"][0]["homophone_index"] = 0
    with pytest.raises(DecodeError, match="not in the SKK reading table"):
        decode(lone.ciphertext, indexed)


# ============================================================ editions

def test_an_older_edition_cannot_carry_the_surface() -> None:
    """07 §1.5(b): a key naming an edition that does not list ja_kana.tsv is
    refused, naming the table."""
    result = encode("東京", source_language="ja", layout="ja_kana")
    older = [sha for sha in known_editions() if "ja_kana.tsv" not in edition_tables(sha)]
    assert len(older) >= 6 and tables_sha256() not in older
    for sha in older:
        with pytest.raises(KeyValidationError, match="ja_kana.tsv"):
            decode(result.ciphertext, dict(result.key, tables_sha256=sha))


def test_a_1_0_key_cannot_use_ja_kana() -> None:
    result = encode("東京", source_language="ja", layout="ja_kana")
    with pytest.raises(KeyValidationError, match="not a v1 layout"):
        decode(result.ciphertext, dict(result.key, keypath="1.0"))


# =============================================== lookup, analyze, trace

def test_lookup_reading_line_is_the_kana(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.2: ja_kana's reading line is the kana."""
    assert main(["lookup", "--layout", "ja_kana", "--top", "3", ",b"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(",b · (ja, ja_kana) · well-formed: yes\n  reading: ねこ\n")
    assert main(["lookup", "--layout", "ja_kana", "\\r[tde"]) == 0
    assert capsys.readouterr().out.splitlines()[1] == "  reading: むずかしい"
    [entry] = lookup(["s4g(4"], "ja_kana", gloss=True, top=1)["chunks"][0]["surfaces"]
    assert (entry["reading"], entry["romanized"]) == ("とうきょう", None)
    assert entry["candidates"][0]["candidate"] == "東京"
    assert tuple(entry["candidates"][0]["gloss"]) == jmdict().glosses_by_word["東京"]


def test_lookup_on_both_japanese_layouts_agrees_on_the_reading() -> None:
    """The twins read the same kana with the same candidate list."""
    for vec in VECTORS:
        [kana] = lookup([vec["ciphertext"]], "ja_kana", top=50)["chunks"][0]["surfaces"]
        [romaji] = lookup([vec["romaji"]], "ja_romaji", top=50)["chunks"][0]["surfaces"]
        for field in ("reading", "size", "identity", "candidates"):
            assert kana[field] == romaji[field], (vec["plaintext"], field)


def test_the_reading_option_covers_ja_kana() -> None:
    """§8.6: (ja, ja_kana) is in READING_OPTION; its unit choices equal the
    keyed ja_romaji twin's (a unit left at its kana chooses among n + 1)."""
    assert ("ja", "ja_kana") in trace_module.READING_OPTION
    kana_s, romaji_s = registry.SURFACES[("ja", "ja_kana")], registry.SURFACES[("ja", "ja_romaji")]
    cases = [(v["ciphertext"], v["romaji"], v["homophone_index"]) for v in VECTORS]
    cases.append(("t3", "kaa", None))  # かあ left at its kana: 母 or かあ
    for kana_keys, romaji_keys, index in cases:
        extra = {} if index is None else {"homophone_index": index}
        mine = trace_module.unit_choice(kana_s, kana_keys, {"len": len(kana_keys), **extra}, "keyed")
        twin = trace_module.unit_choice(romaji_s, romaji_keys,
                                        {"len": len(romaji_keys), **extra}, "keyed")
        assert (mine is None) == (twin is None), kana_keys
        if mine is not None and twin is not None:
            assert (mine.kind, mine.where, mine.n, mine.index) == (
                twin.kind, kana_s.name, twin.n, twin.index), kana_keys
    choice = trace_module.unit_choice(kana_s, "t3", {"len": 2}, "keyed")
    assert choice is not None and (choice.n, choice.index) == (2, 1)


def test_trace_text_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_file = tmp_path / "key.json"
    assert main(["encode", "--source-lang", "ja", "--layout", "ja_kana", "--out", str(key_file),
                 "かあ"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "t3"
    assert main(["trace", "--key", str(key_file), "t3"]) == 0
    out = capsys.readouterr().out
    assert "segment 1 · (ja, ja_kana) · keyed" in out
    assert "    t3 → かあ → kana of 1 → かあ (1.00 bits)" in out
    obj = trace_module.trace("t3", json.loads(key_file.read_text(encoding="utf-8")))
    [unit] = obj["segments"][0]["words"][0]["units"]
    assert (unit["reading"], unit["count"], unit["index"], unit["choice"], unit["out"]) == (
        "かあ", 1, None, 2, "かあ")


def test_analyze_a_kana_key(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    result = encode("日本語", source_language="ja", layout="ja_kana")
    key_file = tmp_path / "key.json"
    key_file.write_text(dumps_key(result.key), encoding="utf-8")
    cipher = tmp_path / "ciphertext.txt"
    cipher.write_text(result.ciphertext, encoding="utf-8")
    assert main(["analyze", "--key", str(key_file), "--ciphertext-file", str(cipher)]) == 0
    out = capsys.readouterr().out
    n = len(skk().candidates_by_reading["にっぽんご"])
    assert "segment 0: ja/ja_kana selector=keyed words=1 units=1" in out
    assert "  route: homophone:ja -> keystroke:ja_kana" in out
    assert f"candidate set sizes: [{n}]" in out


def test_type_agrees_with_romaji_indices(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["type", "--layout", "ja_kana", "東京は日本の首都です"]) == 0
    kana = capsys.readouterr().out.splitlines()
    assert main(["type", "--layout", "ja_romaji", "東京は日本の首都です"]) == 0
    romaji = capsys.readouterr().out.splitlines()
    assert kana[0] == "(ja, ja_kana)" and romaji[0] == "(ja, ja_romaji)"
    assert kana[1] == "東京 s4g(4 0/2"
    assert [(line.split(" ")[0], line.split(" ")[-1]) for line in kana[1:]] == [
        (line.split(" ")[0], line.split(" ")[-1]) for line in romaji[1:]]


_NODE_DEMO = r"""
const fs = require("fs");
const html = fs.readFileSync(process.argv[1], "utf-8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const m = { exports: {} };
new Function("module", "window", script)(m, undefined);
try { console.log(JSON.stringify({ ok: m.exports.decodeKeypath(process.argv[2], JSON.parse(process.argv[3])) })); }
catch (e) { console.log(JSON.stringify({ error: e.message })); }
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_the_demo_refuses_a_kana_key() -> None:
    """docs/10 §1.6: the offline demo is frozen at challenges 01–06; it knows
    the edition and the registry, and refuses the key rather than misread
    it."""
    result = encode("東京", source_language="ja", layout="ja_kana")
    proc = subprocess.run(
        ["node", "-e", _NODE_DEMO, str(ROOT / "demo" / "index.html"), result.ciphertext,
         json.dumps(result.key, ensure_ascii=False)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == {"error": "layout ja_kana is not supported by this demo"}
