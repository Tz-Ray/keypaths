"""`keypath type --layout L` (docs/10 §8.3, M13): what you would type for a
text on a keyboard you chose.

For each surface on L (narrowed by `--language`), a header `(language, L)`
and then that surface's own native encoder over the text normalized for
its language, keyed mode: `{unit text} {keys} {index}/{size}` per unit,
`{unit text} {keys} -` for a unit without `homophone_index`, and
`(literal: {JSON string})` per tier-3 literal.  It never searches layouts
or splits, and without `--layout` it exits 2 (§8.1).

The acceptance test of §10 M13: the §8.3 goldens, and `type` agrees with
`encode` on every unit of the round-trip corpora (the ones
`scripts/analysis.py` encodes) on every registered surface.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import test_ko
import test_ru
import test_walk_roundtrip_el
import test_walk_roundtrip_en
import test_walk_roundtrip_ja_es
import test_walk_roundtrip_vi
import test_walk_roundtrip_zh
from keypath import registry
from keypath.cli import main
from keypath.errors import EncodeError
from keypath.lookup import (
    UsageError,
    lookup_unit,
    render_typed,
    type_on_surface,
    type_text,
)
from keypath.normalize import normalize
from keypath.walk import decode, encode

ROOT = Path(__file__).resolve().parent.parent

# The round-trip corpora, per language: exactly the native corpora
# scripts/analysis.py's build_runs() encodes on every layout of a language.
# A language registered later must add its corpus here (the first test).
CORPORA: dict[str, list[str]] = {
    "zh": list(test_walk_roundtrip_zh.corpus()) + list(test_walk_roundtrip_zh.OOV_CASES),
    "ja": list(test_walk_roundtrip_ja_es.JA_CORPUS),
    "es": list(test_walk_roundtrip_ja_es.ES_CORPUS),
    "en": list(test_walk_roundtrip_en.CORPUS),
    "ko": [v["plaintext"] for v in test_ko.GOLDEN],
    "ru": [v["plaintext"] for v in test_ru.GOLDEN],
    "vi": list(test_walk_roundtrip_vi.CORPUS),  # M15
    "el": list(test_walk_roundtrip_el.CORPUS),  # M17
}

SURFACES = tuple(registry.SURFACES)


def _run(argv: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "keypath", *argv], input=stdin,
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120,
    )


def _typed(capsys: pytest.CaptureFixture[str], argv: list[str]) -> str:
    capsys.readouterr()
    assert main(["type", *argv]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    return captured.out


# ================================================================ goldens

def test_the_s8_3_goldens(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.3: `type --layout zh_cangjie 明天` → `明 ab 0/1`, `天 mk 0/1`;
    `--layout zh_quick` → `明 ab 0/14`, `天 mk 1/60`."""
    assert _typed(capsys, ["--layout", "zh_cangjie", "明天"]) == (
        "(zh, zh_cangjie)\n明 ab 0/1\n天 mk 0/1\n")
    assert _typed(capsys, ["--layout", "zh_quick", "明天"]) == (
        "(zh, zh_quick)\n明 ab 0/14\n天 mk 1/60\n")


def test_the_goldens_end_to_end() -> None:
    proc = _run(["type", "--layout", "zh_quick", "明天"])
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "(zh, zh_quick)\n明 ab 0/14\n天 mk 1/60\n"
    assert proc.stderr == ""


def test_the_report_behind_the_goldens() -> None:
    report = type_text("明天", "zh_cangjie")
    assert report["layout"] == "zh_cangjie" and report["language"] is None
    [block] = report["surfaces"]
    assert block["surface"] == "(zh, zh_cangjie)" and block["text"] == "明天"
    assert block["items"] == [
        {"text": "明", "keys": "ab", "index": 0, "size": 1},
        {"text": "天", "keys": "mk", "index": 0, "size": 1},
    ]


def test_units_without_an_index_and_literals(capsys: pytest.CaptureFixture[str]) -> None:
    """A unit with no `homophone_index` prints `-`; a tier-3 literal prints
    as a JSON string (quotes and backslashes escaped, non-ASCII kept)."""
    assert _typed(capsys, ["--layout", "es_accent", "Hola, pingüino"]) == (
        "(es, es_accent)\nhola hola -\n(literal: \", \")\npingüino pingu4ino -\n")
    assert _typed(capsys, ["--layout", "zh_daqian", '你好a"b\\c']) == (
        '(zh, zh_daqian)\n你 su3 0/32\n好 cl3 0/4\n(literal: "a\\"b\\\\c")\n')
    assert _typed(capsys, ["--layout", "zh_cangjie", "ㄅ〇\U00022536中"]) == (
        '(zh, zh_cangjie)\n(literal: "ㄅ〇\U00022536")\n中 l 0/1\n')
    assert _typed(capsys, ["--layout", "ja_romaji", "わたしは学生です"]) == (
        "(ja, ja_romaji)\nわたしは watashiha -\n学生 gakushou 1/4\nです desu -\n")


def test_every_surface_on_the_layout_in_registry_order(capsys: pytest.CaptureFixture[str]) -> None:
    """Dubeolsik carries two surfaces: each gets its header and its own
    encoder over the text normalized for its language."""
    assert _typed(capsys, ["--layout", "ko_dubeolsik", "한국 國"]) == (
        "(ko, ko_dubeolsik)\n한 gks -\n국 rnr -\n(literal: \" 國\")\n"
        "(zh, ko_dubeolsik)\n(literal: \"한국 \")\n國 rnr 0/58\n")
    assert _typed(capsys, ["--layout", "ko_dubeolsik", "--language", "zh", "國"]) == (
        "(zh, ko_dubeolsik)\n國 rnr 0/58\n")
    headers = [block["surface"] for block in type_text("x", "ko_dubeolsik")["surfaces"]]
    assert headers == [s.name for s in registry.surfaces_with_layout("ko_dubeolsik")]


def test_normalization_is_the_surfaces_language(capsys: pytest.CaptureFixture[str]) -> None:
    """en, es and ru lowercase and every language collapses space runs
    (07 §3), exactly as encode normalizes a native segment."""
    assert _typed(capsys, ["--layout", "ru_jcuken", "Ёжик   КОТ"]) == (
        "(ru, ru_jcuken)\nёжик `;br -\nкот rjn -\n")
    assert type_text("Hello  World", "en_identity")["surfaces"][0]["text"] == "hello world"


def test_zh_segmentation_is_the_encoders(capsys: pytest.CaptureFixture[str]) -> None:
    """--zh-segmentation picks encode's word split; type itself never
    searches splits."""
    text = "研究生命起源"
    for mode in ("greedy", "lattice"):
        result = encode(text, source_language="zh", layout="zh_cangjie", zh_segmentation=mode)
        typed = type_text(text, "zh_cangjie", zh_segmentation=mode)["surfaces"][0]["items"]
        assert "".join(item["keys"] for item in typed) == result.ciphertext
        assert [item["index"] for item in typed] == [
            u["homophone_index"] for s in result.key["segments"] for w in s["words"]
            for u in w["units"]]


# ======================================= agreement with encode (§10 M13)

def test_every_registered_language_has_a_corpus() -> None:
    assert list(CORPORA) == list(registry.LANGUAGES)


def _encode_items(text: str, language: str, layout: str,
                  zh_segmentation: str = "greedy") -> tuple[str, list[tuple[Any, ...]]]:
    """What encode records for `text` on (language, layout): the ciphertext,
    and per word part ('unit', keys, homophone_index) or ('literal', text)."""
    result = encode(text, source_language=language, layout=layout,
                    zh_segmentation=zh_segmentation)
    assert decode(result.ciphertext, result.key) == normalize(text, language)
    items: list[tuple[Any, ...]] = []
    pos = 0
    for segment in result.key["segments"]:
        for word in segment["words"]:
            if "literal" in word:
                items.append(("literal", word["literal"]["text"]))
                continue
            for unit in word["units"]:
                items.append(("unit", result.ciphertext[pos : pos + unit["len"]],
                              unit.get("homophone_index")))
                pos += unit["len"]
    assert pos == len(result.ciphertext)
    return result.ciphertext, items


def _type_items(block: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [("literal", item["literal"]) if "literal" in item
            else ("unit", item["keys"], item["index"]) for item in block["items"]]


@pytest.mark.parametrize("pair", SURFACES, ids=[f"{a}-{b}" for a, b in SURFACES])
def test_type_agrees_with_encode_on_the_round_trip_corpus(pair: tuple[str, str]) -> None:
    """§8.3 / §10 M13: on every surface, over its language's round-trip
    corpus, type's units (keys, index) and literals are exactly encode's,
    in order; each unit's text and size are the ones its parse gives (the
    lookup parse); and the keys concatenate to encode's ciphertext."""
    language, layout = pair
    surface = registry.SURFACES[pair]
    modes = ("greedy", "lattice") if language == "zh" else ("greedy",)
    units = 0
    for mode in modes:
        for text in CORPORA[language]:
            ciphertext, expected = _encode_items(text, language, layout, mode)
            report = type_text(text, layout, language=language, zh_segmentation=mode)
            [block] = report["surfaces"]
            assert block["surface"] == surface.name
            assert block["text"] == normalize(text, language)
            assert _type_items(block) == expected, (text, mode)
            assert "".join(i["keys"] for i in block["items"] if "keys" in i) == ciphertext
            for item in block["items"]:
                if "literal" in item:
                    continue
                units += 1
                parsed = surface.unit_candidates(item["keys"], "keyed")
                if item["index"] is None:
                    assert item["size"] is None
                    assert item["text"] == parsed.reading, (text, item)
                else:
                    entry = lookup_unit(surface, item["keys"], selector_mode="keyed")
                    assert item["size"] == entry["size"] == len(parsed.candidates)
                    assert item["text"] == parsed.candidates[item["index"]], (text, item)
    assert units > 0


def test_type_on_surface_is_what_type_text_prints() -> None:
    surface = registry.SURFACES[("zh", "zh_quick")]
    report = type_text("歡迎家", "zh_quick")
    assert report["surfaces"] == [type_on_surface(surface, "歡迎家")]
    assert render_typed(report) == "(zh, zh_quick)\n歡 to 0/59\n迎 yl 4/38\n家 jo 0/29"


# ======================================================== inputs and exits

def test_without_layout_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.1 / §8.3: type never guesses the layout."""
    with pytest.raises(SystemExit) as exc:
        main(["type", "明天"])
    assert exc.value.code == 2
    assert "--layout" in capsys.readouterr().err
    proc = _run(["type", "明天"])
    assert proc.returncode == 2 and proc.stdout == "" and "--layout" in proc.stderr


@pytest.mark.parametrize("argv", [
    ["--layout", "qwerty_dvorak", "明天"],
    ["--layout", "zh_daqian", "--language", "ja", "明天"],
    ["--layout", "zh_daqian", "--language", "xx", "明天"],
    ["--layout", "zh_cangjie"],
    ["--layout", "zh_cangjie", "--text-file", "t.txt", "明天"],
    ["--layout", "zh_cangjie", "--zh-segmentation", "best", "明天"],
])
def test_usage_errors_exit_2(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["type", *argv])
    assert exc.value.code == 2
    assert capsys.readouterr().out == ""


def test_usage_errors_come_before_any_table_or_file(tmp_path: Path) -> None:
    missing = tmp_path / "missing.txt"
    proc = _run(["type", "--layout", "nope", "--text-file", str(missing)])
    assert proc.returncode == 2 and "unknown layout 'nope'" in proc.stderr
    with pytest.raises(UsageError, match="unknown zh segmentation"):
        type_text("明天", "zh_cangjie", zh_segmentation="best")
    with pytest.raises(UsageError, match="unknown layout"):
        type_text("明天", "nope")


def test_text_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--text-file reads UTF-8 with one trailing newline stripped, as
    --ciphertext-file does; '-' reads stdin."""
    path = tmp_path / "text.txt"
    path.write_bytes("明天\n".encode("utf-8"))
    expected = "(zh, zh_cangjie)\n明 ab 0/1\n天 mk 0/1\n"
    assert _typed(capsys, ["--layout", "zh_cangjie", "--text-file", str(path)]) == expected
    path.write_bytes("明天\n\n".encode("utf-8"))
    assert _typed(capsys, ["--layout", "zh_cangjie", "--text-file", str(path)]) == (
        expected + '(literal: "\\n")\n')
    proc = _run(["type", "--layout", "zh_cangjie", "--text-file", "-"], stdin="明天\n")
    assert proc.returncode == 0 and proc.stdout == expected, proc.stderr


def test_bad_text_is_an_error_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "latin1.txt"
    path.write_bytes(b"caf\xe9")
    assert main(["type", "--layout", "zh_cangjie", "--text-file", str(path)]) == 1
    assert f"error: text file {path} is not UTF-8" in capsys.readouterr().err
    assert main(["type", "--layout", "zh_cangjie", "--text-file", str(tmp_path / "no")]) == 1
    assert "error:" in capsys.readouterr().err
    assert main(["type", "--layout", "zh_cangjie", "明\ud800"]) == 1
    assert "error: text is not valid Unicode" in capsys.readouterr().err
    with pytest.raises(EncodeError):
        type_text("\ud800", "en_identity")


def test_a_dash_initial_text(capsys: pytest.CaptureFixture[str]) -> None:
    assert _typed(capsys, ["--layout", "zh_cangjie", "-明"]) == (
        '(zh, zh_cangjie)\n(literal: "-")\n明 ab 0/1\n')
    assert _typed(capsys, ["-明", "--layout", "zh_cangjie"]) == (
        '(zh, zh_cangjie)\n(literal: "-")\n明 ab 0/1\n')


def test_one_header_per_surface_on_the_layout() -> None:
    """Every layout: one header per surface typed on it, in registry order,
    and no other (tests/test_no_solver.py checks that no other layout is
    named at all)."""
    for layout in registry.registered_layouts():
        text = render_typed(type_text("你好 hello привет 한국 東京", layout))
        headers = [line for line in text.splitlines()
                   if re.fullmatch(r"\([a-z]+, [a-z_]+\)", line)]
        assert headers == [s.name for s in registry.surfaces_with_layout(layout)]


def test_output_is_deterministic() -> None:
    first = _run(["type", "--layout", "ko_dubeolsik", "한국어 韓國語"])
    second = _run(["type", "--layout", "ko_dubeolsik", "한국어 韓國語"])
    assert first.returncode == 0, first.stderr
    assert first.stdout == second.stdout
    assert first.stdout == render_typed(type_text("한국어 韓國語", "ko_dubeolsik")) + "\n"
    json.dumps(type_text("한국어 韓國語", "ko_dubeolsik"))  # plain data
