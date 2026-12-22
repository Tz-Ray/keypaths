"""`keypath layouts A B` and the layouts' key legends (docs/10 §8.4, §8.1; M16).

- Every registered layout's `LayoutInfo.legends` maps exactly the keys of
  its alphabet (the union of its surfaces' alphabets): a layout lacks a key
  iff the key is not in the mapping.  The overrides are §8.4's, read from
  the tables: Dàqiān and ETen the bopomofo symbol or tone mark (ETen `1` =
  ˙); Pinyin `1`-`5` the marks ˉ ˊ ˇ ˋ ˙; Dubeolsik its jamo, shifted keys
  included; ЙЦУКЕН its letters; Cangjie and Quick the §4.1 radicals, `x` 難,
  no `z`; VNI's tone names and marks; every other key (Jyutping's digits
  included) is its own legend.
- `layouts A B` prints `key  legendA  legendB` for every key of the union,
  in US order (the four rows, then their shifted keys), `·` where a layout
  lacks the key, ` *` where the legends differ, then `N of M keys differ`.
  Goldens: Dàqiān/ETen, `41 of 43 keys differ`, only `3` and `4` unmarked;
  Pinyin/Jyutping, `6 of 32 keys differ` (M16 stage 2).
- 0 or 1 names keep their v2.0 behaviour; 3+ names, or an unknown name,
  exit 2 (a usage error before any table is read).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from keypath import registry
from keypath.cli import main
from keypath.layouts import zh_cangjie
from keypath.layouts.keyboard import US_KEY_ORDER, US_ROWS, US_SHIFTED_ROWS, Legends, own_legends
from keypath.lookup import (
    MISSING_LEGEND,
    UsageError,
    compare_layouts,
    describe_layouts,
    render_comparison,
    render_layouts,
)
from keypath.tables import ko_dubeolsik, ru_jcuken, vi_vni, zh_daqian, zh_eten

ROOT = Path(__file__).resolve().parent.parent

# docs/10 §8.4's golden: every line of `keypath layouts zh_daqian zh_eten`.
DAQIAN_ETEN = """\
1  ㄅ  ˙ *
2  ㄉ  ˊ *
3  ˇ   ˇ
4  ˋ   ˋ
5  ㄓ  · *
6  ˊ   · *
7  ˙   ㄑ *
8  ㄚ  ㄢ *
9  ㄞ  ㄣ *
0  ㄢ  ㄤ *
-  ㄦ  ㄥ *
=  ·   ㄦ *
q  ㄆ  ㄟ *
w  ㄊ  ㄝ *
e  ㄍ  ㄧ *
r  ㄐ  ㄜ *
t  ㄔ  ㄊ *
y  ㄗ  ㄡ *
u  ㄧ  ㄩ *
i  ㄛ  ㄞ *
o  ㄟ  ㄛ *
p  ㄣ  ㄆ *
a  ㄇ  ㄚ *
s  ㄋ  ㄙ *
d  ㄎ  ㄉ *
f  ㄑ  ㄈ *
g  ㄕ  ㄐ *
h  ㄘ  ㄏ *
j  ㄨ  ㄖ *
k  ㄜ  ㄎ *
l  ㄠ  ㄌ *
;  ㄤ  ㄗ *
'  ·   ㄘ *
z  ㄈ  ㄠ *
x  ㄌ  ㄨ *
c  ㄏ  ㄒ *
v  ㄒ  ㄍ *
b  ㄖ  ㄅ *
n  ㄙ  ㄋ *
m  ㄩ  ㄇ *
,  ㄝ  ㄓ *
.  ㄡ  ㄔ *
/  ㄥ  ㄕ *
41 of 43 keys differ
"""


def _legends(layout: str) -> dict[str, str]:
    info = registry.layout_info(layout)
    assert info is not None
    return dict(info.legends)


def _alphabet(layout: str) -> set[str]:
    return set().union(*(s.alphabet for s in registry.surfaces_with_layout(layout)))


# ================================================================ legends

@pytest.mark.parametrize("layout", registry.registered_layouts())
def test_every_layout_has_legends_for_exactly_its_alphabet(layout: str) -> None:
    """§8.4: `LayoutInfo` gains `legends` for EVERY registered layout; a
    layout lacks a key iff the key is not in the mapping."""
    info = registry.layout_info(layout)
    assert info is not None and isinstance(info.legends, Legends)
    legends = _legends(layout)
    assert set(legends) == _alphabet(layout)
    assert set(legends) <= set(US_KEY_ORDER)
    assert all(isinstance(v, str) and v for v in legends.values())


def test_the_us_key_order() -> None:
    """§8.4: the rows `1234567890-=, qwertyuiop[]\\, asdfghjkl;', zxcvbnm,./
    (with the backtick first), then their shifted keys in the same order."""
    assert US_ROWS == ("`1234567890-=", "qwertyuiop[]\\", "asdfghjkl;'", "zxcvbnm,./")
    assert US_SHIFTED_ROWS == ("~!@#$%^&*()_+", "QWERTYUIOP{}|", 'ASDFGHJKL:"', "ZXCVBNM<>?")
    assert US_KEY_ORDER == "".join(US_ROWS) + "".join(US_SHIFTED_ROWS)
    assert len(US_KEY_ORDER) == len(set(US_KEY_ORDER)) == 94
    assert all(len(a) == len(b) for a, b in zip(US_ROWS, US_SHIFTED_ROWS))


def test_bopomofo_legends_are_the_tables() -> None:
    for layout, table in (("zh_daqian", zh_daqian()), ("zh_eten", zh_eten())):
        assert _legends(layout) == {
            **{k: s for s, k in table.symbol_to_key.items()},
            **{k: t for t, k in table.tone_to_key.items()},
        }, layout
    assert _legends("zh_eten")["1"] == "˙" and _legends("zh_daqian")["1"] == "ㄅ"


def test_pinyin_digits_are_tone_marks() -> None:
    legends = _legends("zh_pinyin")
    assert {d: legends[d] for d in "12345"} == {"1": "ˉ", "2": "ˊ", "3": "ˇ", "4": "ˋ", "5": "˙"}
    assert all(legends[c] == c for c in "abcdefghijklmnopqrstuvwxyz")


def test_dubeolsik_legends_are_its_jamo_shifted_keys_included() -> None:
    legends = _legends("ko_dubeolsik")
    one_key = {keys: jamo for jamo, keys in ko_dubeolsik().keys_by_jamo.items() if len(keys) == 1}
    assert legends == one_key and len(legends) == 33
    assert "".join(legends[k] for k in "QWERTOP") == "ㅃㅉㄸㄲㅆㅒㅖ"


def test_jcuken_legends_are_its_letters() -> None:
    assert _legends("ru_jcuken") == {k: letter for letter, k in ru_jcuken().keys_by_letter.items()}


@pytest.mark.parametrize("layout", ["zh_cangjie", "zh_quick"])
def test_shape_legends_are_the_radicals(layout: str) -> None:
    """§8.4: the radical of §4.1, `x` → 難; `z` is absent."""
    legends = _legends(layout)
    assert legends == dict(zh_cangjie.RADICALS)
    assert legends["x"] == "難" and "z" not in legends
    assert " ".join(f"{k.upper()}{r}" for k, r in legends.items()) == zh_cangjie.LEGEND


def test_vni_digits_are_tone_names_and_marks() -> None:
    legends = _legends("vi_vni")
    assert {d: legends[d] for d in "123456789"} == {
        "1": "sắc", "2": "huyền", "3": "hỏi", "4": "ngã", "5": "nặng",
        "6": "âêô", "7": "ơư", "8": "ă", "9": "đ"}
    # read from vi_vni.tsv, not written twice
    assert {legends[k] for k in vi_vni().tone_keys.values()} == {
        "sắc", "huyền", "hỏi", "ngã", "nặng"}
    assert all(legends[c] == c for c in "abcdefghijklmnopqrstuvwxyz")


@pytest.mark.parametrize("layout", ["vi_telex", "es_accent", "ja_romaji", "en_identity",
                                    "zh_jyutping"])
def test_every_other_key_is_its_own_legend(layout: str) -> None:
    """§8.4: Telex tone and modifier letters, es_accent and ja_romaji
    digits, Jyutping digits (M16), en_identity — every key is its own
    legend."""
    assert _legends(layout) == own_legends(_alphabet(layout))


def test_legends_follow_the_tables_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Derived at call time from the table under the current root, like
    every loader (docs/07 §1.6)."""
    root = tmp_path / "t"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw"))
    text = (root / "zh_eten.tsv").read_text(encoding="utf-8")
    (root / "zh_eten.tsv").write_text(text.replace("ㄑ\t7\n", "ㄑ\t5\n"), encoding="utf-8")
    before = _legends("zh_eten")
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    after = _legends("zh_eten")
    assert before["7"] == "ㄑ" and "5" not in before
    assert after["5"] == "ㄑ" and "7" not in after


def _spec_info_strings() -> dict[str, str]:
    """layout -> the INFO string its docs/10 section gives (§4.1 "Keyboard
    picture (INFO)", "…"; §4.2 and §5 INFO: "…"), whitespace-normalized."""
    spec = (ROOT / "docs" / "10-v3-spec.md").read_text(encoding="utf-8")
    found: dict[str, str] = {}
    for section in re.split(r"(?m)^(?=#{2,3} )", spec):
        heading = re.match(r"#{2,3} [^\n]*?\(`([a-z_]+)`", section)
        info = re.search(r'INFO(?:\)\*\*,|:) "([^"]+)"', section)
        if heading and info:
            found[heading.group(1)] = " ".join(info.group(1).split())
    return found


def test_layout_titles_carry_the_spec_info_strings() -> None:
    """Where docs/10 gives a layout's INFO string, `keypath layouts`'
    title line carries it (M13's Cangjie and Quick; M16 review: ja_kana)."""
    info = _spec_info_strings()
    assert info["ja_kana"] == "JIS kana on a US keyboard, as Mozc's macOS kana table"
    assert {"zh_cangjie", "zh_quick", "ja_kana"} <= set(info)
    for layout, text in info.items():
        if layout in registry.registered_layouts():
            layout_info = registry.layout_info(layout)
            assert layout_info is not None and text in layout_info.title, layout
    assert main(["layouts", "ja_kana"]) == 0


# ============================================================= layouts A B

def test_the_daqian_eten_golden(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.4: `41 of 43 keys differ`; only `3` (ˇ) and `4` (ˋ) are unmarked."""
    assert main(["layouts", "zh_daqian", "zh_eten"]) == 0
    out = capsys.readouterr().out
    assert out == DAQIAN_ETEN
    report = compare_layouts("zh_daqian", "zh_eten")
    assert (report["differ"], report["keys"]) == (41, 43)
    assert [row["key"] for row in report["rows"] if not row["differs"]] == ["3", "4"]
    unmarked = [line for line in out.splitlines()[:-1] if not line.endswith(" *")]
    assert unmarked == ["3  ˇ   ˇ", "4  ˋ   ˋ"]


def test_the_pinyin_jyutping_golden(capsys: pytest.CaptureFixture[str]) -> None:
    """§8.4: `layouts zh_pinyin zh_jyutping` → `6 of 32 keys differ`: `1`–`5`
    are tone marks against digits, and Pinyin lacks `6`."""
    assert main(["layouts", "zh_pinyin", "zh_jyutping"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:6] == ["1  ˉ  1 *", "2  ˊ  2 *", "3  ˇ  3 *", "4  ˋ  4 *", "5  ˙  5 *",
                         "6  ·  6 *"]
    assert lines[6:-1] == [f"{k}  {k}  {k}" for k in "qwertyuiopasdfghjklzxcvbnm"]
    assert lines[-1] == "6 of 32 keys differ"
    report = compare_layouts("zh_pinyin", "zh_jyutping")
    assert (report["differ"], report["keys"]) == (6, 32)
    assert [row["key"] for row in report["rows"] if row["differs"]] == list("123456")


def test_kana_legends_are_its_one_key_rows_shift_layer_included() -> None:
    """§8.4: kana, the kana of each one-key row (shift layer included);
    `[` and `]`, on no one-key row (they only voice the kana before them),
    fall to the default: each is its own legend."""
    from keypath.tables import ja_kana

    rows = ja_kana().keys_by_kana
    legends = _legends("ja_kana")
    assert {k: v for k, v in legends.items() if k not in "[]"} == {
        keys: kana for kana, keys in rows.items() if len(keys) == 1}
    assert legends["\\"] == "む" and legends["Z"] == "っ" and legends["V"] == "ゐ"
    assert (legends[")"], legends["+"], legends["&"], legends["*"], legends["("]) == (
        "を", "ゑ", "ゃ", "ゅ", "ょ")
    assert (legends["["], legends["]"]) == ("[", "]")


def test_the_romaji_kana_comparison(capsys: pytest.CaptureFixture[str]) -> None:
    """The Japanese twins share no key meaning: every romaji key is its own
    letter or digit, every kana key a kana (or, `[` and `]`, its own
    legend); kana's other 19 keys are keys romaji lacks."""
    assert main(["layouts", "ja_romaji", "ja_kana"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == "54 of 54 keys differ"
    assert "[  ·  [ *" in lines and "]  ·  ] *" in lines
    assert lines[0] == "`  ·  ろ *" and "\\  ·  む *" in lines and "a  a  ち *" in lines
    assert lines[-8:-1] == ["&  ·  ゃ *", "*  ·  ゅ *", "(  ·  ょ *", ")  ·  を *", "+  ·  ゑ *",
                            "Z  ·  っ *", "V  ·  ゐ *"]
    report = compare_layouts("ja_romaji", "ja_kana")
    lacking = [row["key"] for row in report["rows"] if row["legends"][0] is None]
    assert len(lacking) == 19 and "0" in lacking


def test_the_rows_are_the_union_in_us_order() -> None:
    report = compare_layouts("ko_dubeolsik", "ru_jcuken")
    keys = [row["key"] for row in report["rows"]]
    assert keys == [k for k in US_KEY_ORDER if k in _alphabet("ko_dubeolsik") | _alphabet("ru_jcuken")]
    assert keys[-7:] == list("QWERTOP")        # the shifted keys come last
    assert keys[0] == "`" and report["keys"] == 40 == report["differ"]
    for row in report["rows"]:
        a, b = row["legends"]
        assert a == _legends("ko_dubeolsik").get(row["key"])
        assert b == _legends("ru_jcuken").get(row["key"])
        assert row["differs"] == (a != b)


def test_a_key_one_layout_lacks_counts_as_differing() -> None:
    report = compare_layouts("zh_cangjie", "en_identity")
    z = [row for row in report["rows"] if row["key"] == "z"][0]
    assert z == {"key": "z", "legends": [None, "z"], "differs": True}
    assert "z  " + MISSING_LEGEND in render_comparison(report)
    assert render_comparison(report).endswith("\n26 of 26 keys differ")


def test_a_layout_against_itself_differs_nowhere(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["layouts", "vi_telex", "vi_telex"]) == 0
    out = capsys.readouterr().out
    assert out.endswith("\n0 of 26 keys differ\n") and " *" not in out


def test_pinyin_against_vni(capsys: pytest.CaptureFixture[str]) -> None:
    """The digits are where they part: Pinyin's tone marks against VNI's
    tone names; Pinyin lacks 6-9."""
    assert main(["layouts", "zh_pinyin", "vi_vni"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:9] == ["1  ˉ  sắc *", "2  ˊ  huyền *", "3  ˇ  hỏi *", "4  ˋ  ngã *",
                         "5  ˙  nặng *", "6  ·  âêô *", "7  ·  ơư *", "8  ·  ă *", "9  ·  đ *"]
    assert lines[-1] == "9 of 35 keys differ"


def test_zero_and_one_names_keep_their_v2_behaviour(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["layouts"]) == 0
    assert capsys.readouterr().out == render_layouts(describe_layouts()) + "\n"
    assert main(["layouts", "zh_eten"]) == 0
    assert capsys.readouterr().out == render_layouts(describe_layouts("zh_eten")) + "\n"


@pytest.mark.parametrize("argv", [
    ["layouts", "zh_daqian", "zh_eten", "zh_pinyin"],
    ["layouts", "zh_daqian", "qwerty_dvorak"],
    ["layouts", "qwerty_dvorak", "zh_daqian"],
])
def test_usage_errors_exit_2(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "layouts" in err and ("at most two" in err or "unknown layout" in err)


def test_an_unknown_name_is_refused_before_any_table_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KEYPATH_TABLES", str(tmp_path / "nowhere"))
    with pytest.raises(UsageError, match="unknown layout 'nope'"):
        compare_layouts("zh_daqian", "nope")


def test_a_missing_table_is_an_error_not_a_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "t"
    shutil.copytree(ROOT / "tables", root, ignore=shutil.ignore_patterns("raw", "zh_eten.tsv"))
    monkeypatch.setenv("KEYPATH_TABLES", str(root))
    assert main(["layouts", "zh_daqian", "zh_eten"]) == 1
    assert "error: table zh_eten.tsv cannot be read" in capsys.readouterr().err


def test_the_output_is_deterministic() -> None:
    runs = [subprocess.run([sys.executable, "-m", "keypath", "layouts", "zh_daqian", "zh_eten"],
                           capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120)
            for _ in range(2)]
    assert runs[0].returncode == 0 and runs[0].stdout == runs[1].stdout == DAQIAN_ETEN
