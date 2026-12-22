"""The hunter's toolkit (docs/07 §8): `keypath layouts` and `keypath lookup`.

Both answer questions about ONE unit on a layout the human already chose:
lookup requires --layout and never reports which layouts accept a chunk.
Lookup and analyze share each surface's `unit_candidates`, so given the
same selector mode they agree (§3); the agreement tests below hold that
line (a digitless unit of an inline ja segment needs `--selector-mode`).
"""
from __future__ import annotations

import dataclasses
import json
import re
import subprocess
import sys
from pathlib import Path
from types import MappingProxyType
from typing import Any, Iterator

import pytest

from keypath import registry
from keypath.analyze import analyze
from keypath.cli import main
from keypath.edges.zh_homophone import ZhHomophoneEdge
from keypath.layouts.keyboard import describe_alphabet, display_width, keyboard_grid
from keypath.lookup import describe_layouts, lookup, render, render_layouts
from keypath.tables import es_accent, ja_romaji, skk, zh_daqian
from keypath.walk import decode, encode
from v2_snapshot import V2_LAYOUTS

ROOT = Path(__file__).resolve().parent.parent
CHALLENGES = ("challenge-01", "challenge-02")
CORPUS = json.loads(
    (ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json").read_text(encoding="utf-8")
)


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "keypath", *argv],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120,
    )


def _entry(report: dict[str, Any], chunk: int = 0, surface: int = 0) -> dict[str, Any]:
    return report["chunks"][chunk]["surfaces"][surface]


def _units(ciphertext: str, key: dict[str, Any]) -> Iterator[tuple[dict[str, Any], dict[str, Any], str]]:
    """(segment, unit, chunk) for every keyed unit, in ciphertext order."""
    pos = 0
    for segment in key["segments"]:
        for word in segment["words"]:
            for unit in word.get("units", []):
                yield segment, unit, ciphertext[pos : pos + unit["len"]]
                pos += unit["len"]
    assert pos == len(ciphertext)


# ================================================================ layouts

def test_layouts_prints_every_registered_layout(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["layouts"]) == 0
    out = capsys.readouterr().out
    headers = [line.split(":")[0] for line in out.splitlines() if line and not line.startswith(" ")
               and re.match(r"^[a-z_]+: ", line)]
    # every live layout, in registry order, which starts with the seven of
    # v2.0 (docs/10 §1.9)
    assert headers == list(registry.registered_layouts())
    assert tuple(headers[: len(V2_LAYOUTS)]) == V2_LAYOUTS == (
        "zh_daqian", "zh_pinyin", "ja_romaji", "es_accent", "en_identity", "ko_dubeolsik",
        "ru_jcuken")
    assert "(zh, zh_daqian)" in out and "(zh, zh_pinyin)" in out and "(ja, ja_romaji)" in out
    assert "  surfaces: (ko, ko_dubeolsik), (zh, ko_dubeolsik)\n" in out
    assert "  surfaces: (ru, ru_jcuken)\n" in out


def test_layouts_one_layout_and_unknown_layout(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["layouts", "es_accent"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("es_accent: ") and "zh_daqian" not in out
    with pytest.raises(SystemExit) as exc:
        main(["layouts", "qwerty_dvorak"])
    assert exc.value.code == 2
    assert "zh_daqian" in capsys.readouterr().err  # the usage error lists the registered ones


def test_layouts_output_is_deterministic() -> None:
    first = _run(["layouts"])
    second = _run(["layouts"])
    assert first.returncode == 0, first.stderr
    assert first.stdout == second.stdout
    assert first.stdout == render_layouts(describe_layouts()) + "\n"


def test_daqian_map_is_a_keyboard_grid_of_the_table() -> None:
    [entry] = describe_layouts("zh_daqian")
    assert entry["alphabet"] == "a-z 0-9 , - . / ;"
    lines = entry["map"]
    t = zh_daqian()
    pairs = list(t.symbol_to_key.items()) + list(t.tone_to_key.items())
    assert len(pairs) == 41
    grid = lines[1 : next(i for i, line in enumerate(lines) if line.startswith("tones:"))]
    assert len(grid) == 4
    text = "\n".join(grid)
    for symbol, key in pairs:  # every table row is drawn exactly once
        assert len(re.findall(rf"(?<!\S){re.escape(key)} {re.escape(symbol)}(?!\S)", text)) == 1, key
    assert [re.findall(r"(\S) \S", r) for r in grid] == [
        list("1234567890-"), list("qwertyuiop"), list("asdfghjkl;"), list("zxcvbnm,./")]
    # physical stagger: each row starts further right than the one above
    starts = [display_width(r) - display_width(r.lstrip(" ")) for r in grid]
    assert starts == sorted(starts) and len(set(starts)) == 4
    assert "tones: 1 = no key · 2 ˊ = 6 · 3 ˇ = 3 · 4 ˋ = 4 · neutral ˙ = 7" in lines
    assert "digits 1 2 5 8 9 0 are phonetic symbols; 3 4 6 7 are tone keys" in lines


def test_romaji_map_lists_the_table_in_gojuon_rows() -> None:
    [entry] = describe_layouts("ja_romaji")
    assert entry["alphabet"] == "a-z 1-9"
    text = "\n".join(entry["map"])
    for kana, romaji in ja_romaji().kana_to_romaji.items():
        assert re.search(rf"(?<!\S){kana} {romaji}(?!\S)", text), kana
    rows = entry["map"]
    assert re.findall(r"(\S+) \S+", next(r for r in rows if "か ka" in r)) == list("かきくけこ")
    assert re.findall(r"(\S+) \S+", next(r for r in rows if "わ wa" in r)) == list("わゐゑをん")
    assert "きって = kitte" in text and "とうきょう = toukyou" in text


def test_accent_map_lists_every_variant() -> None:
    [entry] = describe_layouts("es_accent")
    assert entry["alphabet"] == "a-z 1-6"
    text = "\n".join(entry["map"])
    for base, digit, variant in es_accent().rows:
        assert f"{base}{digit} {variant}" in text
    assert "pingüino = pingu4ino" in text


def test_identity_map() -> None:
    [entry] = describe_layouts("en_identity")
    assert entry["alphabet"] == "a-z"
    assert "types itself" in "\n".join(entry["map"])


def test_every_registered_layout_has_a_keyboard_map() -> None:
    registry.check_registry()
    assert tuple(registry.LAYOUTS) == registry.registered_layouts()
    for layout in registry.registered_layouts():
        info = registry.layout_info(layout)
        assert info is not None and info.id == layout and info.title
        assert info.keyboard_map()


def test_keyboard_helpers() -> None:
    assert describe_alphabet("zyx0123,-") == "x-z 0-3 , -"
    assert describe_alphabet("ab19") == "a b 1 9"
    assert display_width("ㄋa") == 3
    # cells are 5 wide; the q row starts 1.5 keys right of the ` row
    assert keyboard_grid({"q": "й", "`": "ё"}) == ["` ё", "        q й"]
    with pytest.raises(ValueError, match="not on the US grid"):
        keyboard_grid({"Q": "ㅃ"})


# ================================================================ lookup

def test_lookup_su3_lists_ni(capsys: pytest.CaptureFixture[str]) -> None:
    """07 §10 M7 acceptance: `keypath lookup --layout zh_daqian su3` lists 0:你."""
    assert main(["lookup", "--layout", "zh_daqian", "su3"]) == 0
    out = capsys.readouterr().out
    assert "0:你" in out
    assert "ㄋㄧˇ" in out and "32" in out
    entry = _entry(lookup(["su3"], "zh_daqian"))
    assert entry["surface"] == "(zh, zh_daqian)"
    assert entry["well_formed"] is True and entry["error"] is None
    assert entry["reading"] == "ㄋㄧˇ"
    assert entry["size"] == entry["public_size"] == 32
    assert entry["candidates"][:3] == [
        {"rank": 0, "candidate": "你"}, {"rank": 1, "candidate": "妳"}, {"rank": 2, "candidate": "尼"}]
    assert len(entry["candidates"]) == 10  # default --top


def test_lookup_ni3_on_zh_pinyin_lists_ni(capsys: pytest.CaptureFixture[str]) -> None:
    """07 §5/§8 (M8): `keypath lookup --layout zh_pinyin ni3` lists 0:你 —
    the same reading, set and ranks as Dàqiān's su3."""
    assert main(["lookup", "--layout", "zh_pinyin", "ni3"]) == 0
    out = capsys.readouterr().out
    assert "ni3 · (zh, zh_pinyin) · well-formed: yes" in out
    assert "reading: ㄋㄧˇ / ni3" in out and "0:你" in out
    pinyin = _entry(lookup(["ni3"], "zh_pinyin", top=100))
    daqian = _entry(lookup(["su3"], "zh_daqian", top=100))
    for field in ("reading", "romanized", "size", "public_size", "candidates"):
        assert pinyin[field] == daqian[field], field
    assert pinyin["size"] == 32


def test_lookup_reading_line_adds_numbered_pinyin_on_every_zh_surface() -> None:
    """07 §8: zh readings show bopomofo plus numbered pinyin once
    zh_pinyin.tsv exists — on every zh surface whose reading is bopomofo
    (homophone:zh); hanja conversion's reading is a Hangul syllable (ko:
    hangul), and other languages have no romanization.  docs/10 §1.9, live:
    bopomofo surfaces romanize to numbered pinyin, shape surfaces
    (`shape:*`, from M13) to their radicals, all others none."""
    report = lookup(["su3", "cl3", "u/", "2k7"], "zh_daqian")
    shown = [(_entry(report, i)["reading"], _entry(report, i)["romanized"]) for i in range(4)]
    assert shown == [("ㄋㄧˇ", "ni3"), ("ㄏㄠˇ", "hao3"), ("ㄧㄥ", "ying1"), ("ㄉㄜ˙", "de5")]
    assert "  reading: ㄧㄥ / ying1\n" in render(report)
    for surface in registry.SURFACES.values():
        bopomofo = surface.language == "zh" and surface.route_tail[0] == "homophone:zh"
        shape = surface.route_tail[0].startswith("shape:")
        assert (surface.romanize is not None) == (bopomofo or shape), surface.name
        if bopomofo:
            assert surface.romanize is not None and surface.romanize("ㄋㄧˇ") == "ni3", surface.name
        if shape:
            assert surface.romanize is not None and surface.romanize("ab") == "日月", surface.name
    assert [s.name for s in registry.SURFACES.values() if s.route_tail[0].startswith("shape:")] == [
        "(zh, zh_cangjie)", "(zh, zh_quick)"]
    # the bopomofo surfaces: Dàqiān, Pinyin and, from M16, ETen (docs/10 §8.2:
    # "ETen: ㄋㄧˇ / ni3")
    assert [s.name for s in registry.SURFACES.values() if s.route_tail[0] == "homophone:zh"] == [
        "(zh, zh_daqian)", "(zh, zh_pinyin)", "(zh, zh_eten)"]
    assert "  reading: ㄋㄧˇ / ni3\n" in render(lookup(["ne3"], "zh_eten"))
    assert "  reading: ab / 日月\n" in render(lookup(["ab"], "zh_cangjie"))
    # all others none: hanja conversion and, from M16, Jyutping, whose
    # reading line is the syllable alone (docs/10 §1.9, §8.2)
    assert [s.name for s in registry.SURFACES.values()
            if s.language == "zh" and s.romanize is None] == [
        "(zh, ko_dubeolsik)", "(zh, zh_jyutping)"]
    assert "  reading: nei5\n  candidates: 14\n" in render(lookup(["nei5"], "zh_jyutping"))
    ja = _entry(lookup(["toukyou"], "ja_romaji"))
    assert ja["romanized"] is None and "  reading: とうきょう\n" in render(lookup(["toukyou"], "ja_romaji"))


def test_lookup_reading_line_without_zh_pinyin_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tables root with no zh_pinyin.tsv (an older table set) still
    looks up Dàqiān units, showing bopomofo alone."""
    import shutil

    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "zh_pinyin.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    report = lookup(["su3"], "zh_daqian")
    entry = _entry(report)
    assert entry["well_formed"] and entry["reading"] == "ㄋㄧˇ" and entry["romanized"] is None
    assert "  reading: ㄋㄧˇ\n" in render(report)


def _v1_1_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A v1.1 table set: no zh_pinyin.tsv, VERSIONS.md = editions/v1.1.md
    (so the builder calls it healthy), selected via KEYPATH_TABLES."""
    import shutil

    root = tmp_path / "tables"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "zh_pinyin.tsv"))
    shutil.copyfile(root / "editions" / "v1.1.md", root / "VERSIONS.md")
    # A real v1.1 table set predates every later edition (v1.2 lists
    # zh_pinyin.tsv, which this root lacks).
    for later in root.joinpath("editions").glob("v*.md"):
        major, minor = later.stem[1:].split(".")
        if (int(major), int(minor)) > (1, 1):
            later.unlink()
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    return root


def test_layouts_without_zh_pinyin_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """M8 review: one layout's table missing from an older table set must not
    take down `keypath layouts`.  Every layout still prints (the others
    exactly as on the full root), and zh_pinyin keeps its unit shape and tone
    digits plus a note that names the missing table."""
    full = {e["layout"]: e for e in describe_layouts()}
    _v1_1_tables_root(tmp_path, monkeypatch)
    older = {e["layout"]: e for e in describe_layouts()}
    assert list(older) == list(full) == list(registry.registered_layouts())
    for layout, entry in older.items():
        if layout != "zh_pinyin":
            assert entry == full[layout], layout
    pinyin = older["zh_pinyin"]
    assert pinyin["alphabet"] == full["zh_pinyin"]["alphabet"]
    assert pinyin["map"][0].startswith("unit: Hanyu Pinyin spelling (a-z, from zh_pinyin.tsv)")
    assert pinyin["map"][1] == full["zh_pinyin"]["map"][1]  # the tone digits
    assert pinyin["map"][2:] == [
        "no sample spellings: zh_pinyin.tsv is not under this tables root "
        "(an older table set), so this layout cannot be used here"
    ]
    assert main(["layouts"]) == 0
    out = capsys.readouterr()
    assert out.err == "" and "zh_daqian: " in out.out and "zh_pinyin: " in out.out
    assert main(["layouts", "zh_pinyin"]) == 0
    assert "no sample spellings: zh_pinyin.tsv" in capsys.readouterr().out


def test_describe_layouts_survives_a_table_error_in_one_map(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M8 review: a table error in one layout's picture (any future layout's
    table missing from a root) costs only that picture, never the listing."""
    from keypath.errors import TableMismatchError

    def broken() -> list[str]:
        raise TableMismatchError("table xx.tsv cannot be read from the tables root")

    real = registry.layout_info

    def layout_info(layout: str) -> Any:
        info = real(layout)
        return dataclasses.replace(info, keyboard_map=broken) if layout == "zh_daqian" else info

    full = {e["layout"]: e for e in describe_layouts()}
    monkeypatch.setattr(registry, "layout_info", layout_info)
    entries = {e["layout"]: e for e in describe_layouts()}
    assert entries["zh_daqian"]["map"] == [
        "(keyboard map unavailable: table xx.tsv cannot be read from the tables root)"
    ]
    for layout, entry in entries.items():
        if layout != "zh_daqian":
            assert entry == full[layout], layout


def test_lookup_on_zh_pinyin_without_its_table_names_the_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """M8 review: on a root without zh_pinyin.tsv, lookup and analyze on
    zh_pinyin report a table error naming the file, never a raw Errno.
    Lookup raises it (the chunk is not malformed; the table is missing)."""
    from keypath.errors import TableMismatchError

    minted = encode("你好", source_language="zh", layout="zh_pinyin")
    _v1_1_tables_root(tmp_path, monkeypatch)
    with pytest.raises(TableMismatchError, match=r"^table zh_pinyin\.tsv cannot be read"):
        lookup(["ni3"], "zh_pinyin")
    assert main(["lookup", "--layout", "zh_pinyin", "ni3"]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error: table zh_pinyin.tsv cannot be read")
    assert "Errno" not in captured.err and captured.out == ""

    report = analyze(minted.key, minted.ciphertext)
    errors = report["segments"][0]["unit_errors"]
    assert [e["chunk"] for e in errors] == ["ni3", "hao3"]
    assert all(e["error"].startswith("table zh_pinyin.tsv cannot be read") for e in errors)
    assert "not a known edition" in report["decode_error"]
    key_file = tmp_path / "key.json"
    key_file.write_text(json.dumps(minted.key), encoding="utf-8")
    assert main(["analyze", "--key", str(key_file), minted.ciphertext]) == 0
    assert "Errno" not in capsys.readouterr().out


def test_lookup_without_layout_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    """07 §10 M7 acceptance: `keypath lookup su3` exits 2 — lookup never
    guesses the layout."""
    with pytest.raises(SystemExit) as exc:
        main(["lookup", "su3"])
    assert exc.value.code == 2
    assert "--layout" in capsys.readouterr().err
    proc = _run(["lookup", "su3"])
    assert proc.returncode == 2
    assert "--layout" in proc.stderr and proc.stdout == ""


def test_lookup_end_to_end_subprocess() -> None:
    proc = _run(["lookup", "--layout", "zh_daqian", "su3"])
    assert proc.returncode == 0, proc.stderr
    assert "0:你" in proc.stdout


@pytest.mark.parametrize("argv", [
    ["lookup", "--layout", "qwerty_dvorak", "su3"],
    ["lookup", "--layout", "zh_daqian", "--language", "ja", "su3"],
    ["lookup", "--layout", "zh_daqian", "--language", "xx", "su3"],
    ["lookup", "--layout", "zh_daqian", "--top", "-1", "su3"],
    ["lookup", "--layout", "zh_daqian"],
])
def test_lookup_bad_usage_exits_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2


def test_lookup_ranks_are_the_homophone_indices_a_key_carries() -> None:
    for text, source in (("我們今天去植物園", "zh"), ("東京の神様", "ja")):
        result = encode(text, source_language=source)
        for segment, unit, chunk in _units(result.ciphertext, result.key):
            entry = _entry(lookup([chunk], segment["layout"], top=10_000))
            assert entry["well_formed"], entry["error"]
            if "homophone_index" not in unit:  # a ja kana-identity unit
                assert decode(chunk, dict(result.key, segments=[
                    dict(segment, words=[{"units": [unit]}])])) == entry["reading"]
                continue
            index = unit["homophone_index"]
            one_unit_key = dict(result.key, segments=[dict(segment, words=[{"units": [unit]}])])
            assert entry["candidates"][index] == {
                "rank": index, "candidate": decode(chunk, one_unit_key)}


def test_lookup_reports_the_violated_rule(capsys: pytest.CaptureFixture[str]) -> None:
    cases = {
        "ni3": "not a syllable in the reading table",
        "s3u": "tone key not final",
        "su3!": "outside the zh_daqian alphabet",
        "3": "bare tone key",
    }
    report = lookup(list(cases), "zh_daqian")
    for i, (chunk, rule) in enumerate(cases.items()):
        entry = _entry(report, i)
        assert entry["well_formed"] is False and rule in entry["error"], chunk
        assert entry["size"] is None and entry["candidates"] == []
    assert main(["lookup", "--layout", "zh_daqian", "ni3"]) == 1
    out = capsys.readouterr().out
    assert "well-formed: no" in out and "not a syllable" in out
    # one malformed chunk among good ones still reports all, and exits 1
    assert main(["lookup", "--layout", "zh_daqian", "su3", "ni3"]) == 1
    assert "0:你" in capsys.readouterr().out


def test_lookup_ja_inline_marks_the_selected_candidate(capsys: pytest.CaptureFixture[str]) -> None:
    candidates = skk().candidates_by_reading["かみ"]
    entry = _entry(lookup(["kami2"], "ja_romaji"))
    assert entry["selector_mode"] == "inline"
    assert entry["reading"] == "かみ"
    assert entry["size"] == len(candidates) and entry["public_size"] == 1
    assert entry["selected"] == 1
    assert entry["selected_candidate"] == {"rank": 1, "candidate": candidates[1]}
    assert main(["lookup", "--layout", "ja_romaji", "kami2"]) == 0
    out = capsys.readouterr().out
    assert f"*1:{candidates[1]}" in out and f" 0:{candidates[0]}" in out
    # the selection is shown even past --top
    entry = _entry(lookup(["kami9"], "ja_romaji", top=2))
    assert len(entry["candidates"]) == 2
    assert entry["selected_candidate"] == {"rank": 8, "candidate": candidates[8]}
    # keyed (no digit): the whole SKK set is the ambiguity
    keyed = _entry(lookup(["kami"], "ja_romaji"))
    assert keyed["selector_mode"] == "keyed" and keyed["selected"] is None
    assert keyed["size"] == keyed["public_size"] == len(candidates)
    # a selector past the candidate list is a malformed inline unit
    over = _entry(lookup(["toukyou9"], "ja_romaji"))
    assert over["well_formed"] is False and "out of range" in over["error"]


def test_lookup_selector_mode_reads_a_digitless_inline_unit_like_analyze(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """In an inline ja segment a digitless chunk is a kana-identity unit.
    The chunk alone reads keyed (its SKK set); `--selector-mode inline`
    gives the segment's reading, which is analyze's answer."""
    result = encode("漢字あ", source_language="ja", selector_mode="inline")
    assert result.ciphertext == "kannji1a"
    seg = analyze(result.key, result.ciphertext)["segments"][0]
    assert seg["unit_candidate_counts"] == [1, 1]
    auto = _entry(lookup(["a"], "ja_romaji"))
    assert auto["selector_mode"] == "keyed" and auto["public_size"] > 1
    inline = _entry(lookup(["a"], "ja_romaji", selector_mode="inline"))
    assert inline["selector_mode"] == "inline"
    assert (inline["public_size"], inline["identity"], inline["candidates"]) == (
        1, True, [{"rank": 0, "candidate": "あ"}])
    assert main(["lookup", "--layout", "ja_romaji", "--selector-mode", "inline", "a", "kannji1"]) == 0
    out = capsys.readouterr().out
    assert "identity" in out and "inline selector 1" in out
    assert main(["lookup", "--layout", "ja_romaji", "--selector-mode", "keyed", "a"]) == 0
    assert "identity" not in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    ["lookup", "--layout", "zh_daqian", "--selector-mode", "inline", "su3"],
    ["lookup", "--layout", "es_accent", "--selector-mode", "inline", "hola"],
    ["lookup", "--layout", "ja_romaji", "--selector-mode", "psychic", "a"],
])
def test_lookup_selector_mode_usage_errors(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2


def _corrupt_root(tmp_path: Path) -> Path:
    """A tables root whose zh_daqian.tsv has one TAB turned into a space."""
    root = tmp_path / "tables"
    root.mkdir()
    for path in (ROOT / "tables").iterdir():
        if path.name not in ("raw", "zh_daqian.tsv"):
            (root / path.name).symlink_to(path)
    lines = (ROOT / "tables" / "zh_daqian.tsv").read_text(encoding="utf-8").split("\n")
    i = next(i for i, line in enumerate(lines) if line and not line.startswith("#"))
    lines[i] = lines[i].replace("\t", " ", 1)
    (root / "zh_daqian.tsv").write_text("\n".join(lines), encoding="utf-8")
    return root


@pytest.mark.parametrize("argv", [
    ["layouts", "zh_daqian"],
    ["lookup", "--layout", "zh_daqian", "su3"],
])
def test_a_corrupt_table_is_an_error_not_a_usage_error(
    argv: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Only argument problems exit 2 with the usage line; a table that fails
    to parse is 'error: ...' with exit 1."""
    monkeypatch.setenv("KEYPATH_TABLES", str(_corrupt_root(tmp_path)))
    assert main(argv) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "usage:" not in err


def test_lookup_identity_surfaces_report_size_1() -> None:
    es = _entry(lookup(["pingu4ino"], "es_accent"))
    assert (es["reading"], es["size"], es["identity"]) == ("pingüino", 1, True)
    assert es["candidates"] == [{"rank": 0, "candidate": "pingüino"}]
    en = _entry(lookup(["hello"], "en_identity"))
    assert (en["reading"], en["size"], en["identity"]) == ("hello", 1, True)
    bad = _entry(lookup(["o7"], "es_accent"))
    assert bad["well_formed"] is False and "outside the es_accent alphabet" in bad["error"]
    bad = _entry(lookup(["b1"], "es_accent"))
    assert bad["well_formed"] is False and "no variant" in bad["error"]


def test_lookup_top(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(_entry(lookup(["su3"], "zh_daqian", top=3))["candidates"]) == 3
    assert _entry(lookup(["su3"], "zh_daqian", top=0))["candidates"] == []
    assert len(_entry(lookup(["su3"], "zh_daqian", top=500))["candidates"]) == 32
    assert main(["lookup", "--layout", "zh_daqian", "--top", "2", "su3"]) == 0
    out = capsys.readouterr().out
    assert "1:妳" in out and "2:尼" not in out


def test_lookup_gloss(capsys: pytest.CaptureFixture[str]) -> None:
    zh = _entry(lookup(["su3"], "zh_daqian", top=1, gloss=True))
    assert zh["candidates"][0]["candidate"] == "你"
    assert any("you" in g for g in zh["candidates"][0]["gloss"])
    ja = _entry(lookup(["toukyou"], "ja_romaji", gloss=True))
    assert ja["candidates"][0] == {"rank": 0, "candidate": "東京", "gloss": ["tokyo"]}
    es = _entry(lookup(["an1o"], "es_accent", gloss=True))
    assert es["gloss_source"] is False and "gloss" not in es["candidates"][0]
    assert "gloss" not in _entry(lookup(["su3"], "zh_daqian"))["candidates"][0]
    assert main(["lookup", "--layout", "zh_daqian", "--gloss", "--top", "1", "su3"]) == 0
    assert "0:你  you (informal" in capsys.readouterr().out


def test_lookup_dash_initial_chunks_and_trailing_options(capsys: pytest.CaptureFixture[str]) -> None:
    # '-4' is ㄦˋ; options may follow a dash-initial chunk
    assert main(["lookup", "--layout", "zh_daqian", "-4", "--top", "3", "--gloss"]) == 0
    out = capsys.readouterr().out
    assert "ㄦˋ" in out and "0:二" in out and "3:" not in out and "two" in out
    assert main(["lookup", "--layout", "zh_daqian", "-6y3"]) == 1  # two units: not one chunk
    assert "tone key not final" in capsys.readouterr().out


def test_lookup_lists_every_surface_on_the_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Several languages may share a layout (07 §3: ko_dubeolsik); lookup
    reports each surface with layout L, and --language narrows."""
    fake = dataclasses.replace(registry.SURFACES[("zh", "zh_daqian")], language="zz")
    monkeypatch.setattr(registry, "SURFACES", MappingProxyType(
        {**registry.SURFACES, ("zz", "zh_daqian"): fake}))
    both = lookup(["su3"], "zh_daqian")["chunks"][0]["surfaces"]
    assert [e["surface"] for e in both] == ["(zh, zh_daqian)", "(zz, zh_daqian)"]
    only = lookup(["su3"], "zh_daqian", language="zz")["chunks"][0]["surfaces"]
    assert [e["surface"] for e in only] == ["(zz, zh_daqian)"]


def test_lookup_render_is_deterministic() -> None:
    report = lookup(["su3", "cl3", "ni3"], "zh_daqian", gloss=True)
    assert render(report) == render(lookup(["su3", "cl3", "ni3"], "zh_daqian", gloss=True))
    assert render(report).count("well-formed: yes") == 2


# ============================================= lookup agrees with analyze

@pytest.mark.parametrize("name", CHALLENGES)
def test_analyze_and_lookup_agree_on_every_challenge_unit(name: str) -> None:
    """07 §10 M7 acceptance: the same chunk, the same answer — lookup as a
    hunter runs it (layout from the hint, mode from the chunk)."""
    puzzle = ROOT / "puzzles" / name
    ciphertext = (puzzle / "ciphertext.txt").read_text(encoding="utf-8")
    key = json.loads((puzzle / "key.json").read_text(encoding="utf-8"))
    counts = [c for s in analyze(key, ciphertext)["segments"] for c in s["unit_candidate_counts"]]
    units = list(_units(ciphertext, key))
    assert len(units) == len(counts) > 0
    zh = ZhHomophoneEdge()
    for (segment, unit, chunk), count in zip(units, counts):
        entry = _entry(lookup([chunk], segment["layout"], language=segment["language"]))
        assert entry["well_formed"] and entry["public_size"] == count, chunk
        if "homophone_index" in unit:
            assert entry["size"] == len(zh.backward(entry["reading"]))


def test_analyze_and_lookup_agree_on_the_frozen_corpus() -> None:
    """Every unit of the 100 frozen v1.0 keys (all four surfaces, keyed and
    inline ja): given the segment's selector mode, lookup's public size is
    analyze's count; where the chunk alone implies that mode, the CLI's
    inference gives the same answer."""
    checked = inferred = 0
    for case in CORPUS["cases"]:
        key, ciphertext = case["key"], case["ciphertext"]
        counts = [c for s in analyze(key, ciphertext)["segments"] for c in s["unit_candidate_counts"]]
        for (segment, _unit, chunk), count in zip(_units(ciphertext, key), counts, strict=True):
            layout, mode = segment["layout"], segment["selector_mode"]
            entry = _entry(lookup([chunk], layout, language=segment["language"], selector_mode=mode))
            assert entry["well_formed"] and entry["public_size"] == count, (case["id"], chunk)
            checked += 1
            auto = _entry(lookup([chunk], layout, language=segment["language"]))
            if auto["selector_mode"] == mode:
                assert auto["public_size"] == count
                inferred += 1
    assert checked > 300 and inferred > 0.9 * checked


# ============================================ README examples stay true

def test_readme_toolkit_examples_are_real_output() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    start = readme.index(".venv/bin/keypath lookup --layout zh_daqian su3 cl3 --top 4")
    shown: list[str] = []
    for line in readme[start + 1 :]:
        if not line.startswith("#"):
            break
        shown.append(line[2:] if line.startswith("# ") else line[1:])
    assert "\n".join(shown) == render(lookup(["su3", "cl3"], "zh_daqian", top=4))
    # the --ciphertext-file heredoc example
    heredoc = readme.index(".venv/bin/keypath decode --key k.json --ciphertext-file - <<'EOF'")
    assert readme[heredoc - 3] == '.venv/bin/keypath encode --source-lang zh --out k.json "上升"'
    result = encode("上升", source_language="zh")
    assert readme[heredoc - 2] == f"# {result.ciphertext}" and readme[heredoc + 1] == result.ciphertext
    assert readme[heredoc - 1] == "# leakage: 0.000"  # the whole output (M12: every command's)
    assert readme[heredoc + 2 : heredoc + 4] == ["EOF", "# 上升"]
    assert decode(result.ciphertext, result.key) == "上升"
