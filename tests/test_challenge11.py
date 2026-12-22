"""Golden triple for puzzles/challenge-11 ("Digits, Three Ways", an English
message typed through Greek onto el_greek, then one word each through
Chinese onto zh_jyutping, through Japanese onto ja_kana and through
Chinese onto zh_eten): locked, and every fact its solve path states is
recomputed from the tables and checked against the rows the public site
ships (docs/10 §10 M18).

The triple is an append-only golden (docs/07 §1.1, §1.9): if a test here
fails, the code is wrong, not the puzzle.
"""
from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Any

import pytest

import challenge_checks as cc
import site_parity as sp
from keypath import registry
from keypath.analyze import analyze
from keypath.editions import known_editions
from keypath.keycodec import pack
from keypath.trace import key_bits, trace
from keypath.walk import decode, encode

PUZZLE = cc.puzzle_dir("challenge-11")
CIPHERTEXT = "makr;ywfor;a;oxibl;epv;erxomaikaipot;ots;aimemoyseng53dqx83/04"
PLAINTEXT = "long time no see come and drink tea with me at five tomorrow evening"
HINT = "Greek first. Then three keyboards on which a digit means three different things."
SEGMENTS: list[dict[str, Any]] = [
    {"length": 47, "route": "el", "layout": "el_greek", "selector_mode": "keyed", "hint": HINT},
    {"length": 5, "route": "zh", "layout": "zh_jyutping", "selector_mode": "keyed"},
    {"length": 9, "route": "ja", "layout": "ja_kana", "selector_mode": "keyed"},
    {"length": 7, "route": "zh", "layout": "zh_eten", "selector_mode": "keyed"},
]
# The design's kp1 string (docs/design/m18-pack.md, 11's facts).
KP1 = ("kp1.AQEFsjc5NcUDBA8BAwJQR3JlZWsgZmlyc3QuIFRoZW4gdGhyZWUga2V5Ym9hcmRzIG9uIHdoaWNoIGEgZGlnaXQg"
       "bWVhbnMgdGhyZWUgZGlmZmVyZW50IHRoaW5ncy4MAgEOAQACAQoBAAIBCAEAAgEMAQACARABAAIBBgEAAgEKAQACAQoB"
       "AAIBBAEAAgEGAQECAQQBBAEBIA0BAwACAgEHAAEAAQEgDgEDAAICAQcAAQABASAMAQMAAQICBwAHAAEAvyiz")
SHA256 = {
    "ciphertext.txt": "f38893164eddd9eb152bca80898c08b45accaa1eac946481612f47e9835f78d6",
    "plaintext.txt": "b3ee085144cb2bac00357335c93790579213d417fd3a3012f2c363c7698157be",
    "key.json": "de0eba6e1c38fcd9c74a764cba83e60058f87eb03d1b6b96da4a3e9ac71278c5",
}
HINTS = [
    "The Greek is English turned into Greek word by word, as the site's Greek keyboard types it. "
    "Read it from the keyboard picture: a ; before a vowel is its accent, and w is the final ς, "
    "so a word ends there.",
    "After the Greek come one Cantonese syllable on Jyutping, one word in kana and one word on "
    "ETen. There 5 is a tone, 3 is あ, and 8 3 0 4 are ㄢ, ˇ, ㄤ and ˋ.",
    "It opens with what you say to someone you have not seen for ages, then asks them over for a "
    "cup and names the hour and the day.",
]
# (keys, Greek word, English word, FreeDict ell-eng gloss) in ciphertext order
GREEK = [
    ("makr;yw", "μακρύς", "long", "long"),
    ("for;a", "φορά", "time", "time"),
    (";oxi", "όχι", "no", "no"),
    ("bl;epv", "βλέπω", "see", "see/witness"),
    (";erxomai", "έρχομαι", "come", "come/happen"),
    ("kai", "και", "and", "and/both"),
    ("pot;o", "ποτό", "drink", "drink/beverage"),
    ("ts;ai", "τσάι", "tea", "tea"),
    ("me", "με", "with", "with"),
    ("moy", "μου", "me", "my/me/moo"),
    ("se", "σε", "at", "to/in/you/on/at/along"),
]
GREEK_KEYS = "".join(keys for keys, *_ in GREEK)
TAIL = "ng53dqx83/04"
# the three routed words after the Greek: (English, route, layout, keys, target)
ROUTED = [("five", "zh", "zh_jyutping", "ng5", "五"), ("tomorrow", "ja", "ja_kana", "3dq", "明日"),
          ("evening", "zh", "zh_eten", "x83/04", "晚上")]
VOWEL_KEYS = set("aehioyv")  # α ε η ι ο υ ω


def read(name: str) -> str:
    return cc.read(PUZZLE, name)


def doc() -> str:
    return read("solve-path.md")


def flat(text: str | None = None) -> str:
    """The solve path (or `text`) with line breaks folded."""
    return " ".join((doc() if text is None else text).split())


def listed(layout: str, chunk: str) -> tuple[str, ...] | None:
    surface = next(iter(registry.surfaces_with_layout(layout)))
    return cc.unit_list(surface.language, layout, chunk)


def reading(language: str, layout: str, chunk: str) -> str:
    surface = registry.surface(language, layout)
    assert surface is not None
    return str(surface.unit_candidates(chunk, "keyed").reading)


@cache
def cuts(layout: str, keys: str) -> tuple[tuple[str, ...], ...]:
    """Every cut of `keys` into well-formed units of the layout."""
    if not keys:
        return ((),)
    found: list[tuple[str, ...]] = []
    for end in range(1, len(keys) + 1):
        if listed(layout, keys[:end]) is not None:
            found.extend((keys[:end], *rest) for rest in cuts(layout, keys[end:]))
    return tuple(found)


def freedict(word: str) -> list[str]:
    """The en translations field of each row of `word` in
    tables/el_en_freedict.tsv, exactly as the table spells it."""
    return [fields[2] for fields in cc.tsv_rows("el_en_freedict.tsv", word)]


# ================================================================ the triple

def test_triple_is_locked() -> None:
    assert read("ciphertext.txt") == CIPHERTEXT
    assert read("plaintext.txt") == PLAINTEXT
    assert decode(CIPHERTEXT, cc.load_key(PUZZLE)) == PLAINTEXT
    assert {name: cc.file_sha256(PUZZLE, name) for name in SHA256} == SHA256


def test_encoder_still_produces_the_shipped_triple() -> None:
    """docs/07 §1.9: re-encode from the recorded spec; compare minus
    `keypath`/`tables_sha256`; the shipped edition is accepted."""
    shipped = cc.load_key(PUZZLE)
    result = encode(PLAINTEXT, source_language="en", segments=SEGMENTS)
    assert result.ciphertext == CIPHERTEXT
    assert cc.without_edition(result.key) == cc.without_edition(shipped)
    assert shipped["keypath"] == "1.1"
    assert shipped["tables_sha256"] in known_editions()


def test_the_recorded_minting_command_is_the_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = cc.recorded_encode(cc.section(doc(), "How it was minted"))
    assert cc.option(argv, "--source-lang") == "en"
    assert json.loads(cc.option(argv, "--segments")) == SEGMENTS
    assert argv[-1] == PLAINTEXT
    out = cc.run_shown(argv, PUZZLE, tmp_path / "mint", capsys, monkeypatch)
    assert out == f"{CIPHERTEXT}\nleakage: 0.044\n"
    minted = json.loads((tmp_path / "mint" / cc.option(argv, "--out")).read_text(encoding="utf-8"))
    assert cc.without_edition(minted) == cc.without_edition(cc.load_key(PUZZLE))


def test_the_kp1_line() -> None:
    assert pack(cc.load_key(PUZZLE)) == cc.kp1_line(PUZZLE) == KP1


def test_the_three_hints() -> None:
    assert cc.load_hints(PUZZLE) == HINTS


def test_every_command_the_solve_path_shows_is_real_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = cc.shown_runs(doc())
    assert [argv[0] for argv, _stdin, _out in shown] == [
        "layouts", "lookup", "lookup", "lookup", "lookup", "lookup", "layouts", "lookup", "lookup",
        "encode", "encode", "encode", "encode", "trace", "lookup", "encode"]
    # the ciphertext's `;` goes through a quoted heredoc (docs/10 §3.3)
    assert [stdin for _argv, stdin, _out in shown if stdin is not None] == [CIPHERTEXT + "\n"]
    assert cc.run_every_shown(doc(), PUZZLE, tmp_path, capsys, monkeypatch) == len(shown)


def test_no_japanese_source_no_el_to_x_and_only_en_hops() -> None:
    """docs/10 §10 M18: every hop is en→X, from a word the playground
    encodes, onto a surface it offers for English."""
    key = cc.load_key(PUZZLE)
    assert key["source_language"] == "en"
    hops = [list(registry.split_route(segment["route"])[0]) for segment in key["segments"]]
    assert hops == [["translate:en>el"], ["translate:en>zh"], ["translate:en>ja"],
                    ["translate:en>zh"]]


# ================================================================ leakage

def test_leakage_is_the_three_boundary_spaces() -> None:
    key = cc.load_key(PUZZLE)
    report = analyze(key, CIPHERTEXT)
    assert (report["leaked_chars"], report["plaintext_chars"]) == (3, 68)
    assert round(report["leakage"], 3) == 0.044 and report["leakage"] < 0.05
    literals = [[w["literal"] for w in s["words"] if "literal" in w] for s in key["segments"]]
    assert literals == [[{"tier": 3, "text": " "}]] * 3 + [[]]
    ends = [s["words"][-2]["translation"] for s in key["segments"][:3]]
    assert all(e["tier"] == 1 for e in ends)
    assert "3/68 = 0.044." in cc.section(doc(), "Leakage")
    assert ('The three spaces where the keyboard changes (after "at", "five" and "tomorrow") are '
            "tier-3 literals in the key") in flat()
    assert round(4 / 68, 3) == 0.059 > 0.05
    assert "a fourth change of keyboard would make it 4/68 = 0.059, over the bound." in flat()
    # How it was minted: the Greek segment is the first 47 characters, its space included
    assert PLAINTEXT[:47] == "long time no see come and drink tea with me at "
    assert "the first 47 characters routed through Greek onto `el_greek`" in flat()
    assert ";" in CIPHERTEXT and ";" in cc.HEREDOC_CHARACTERS
    assert "single-quotes each chunk that holds a `;`" in flat(cc.section(doc(), "Leakage"))


def test_the_records_the_key_adds() -> None:
    """Leakage: 'the hop records ("me" 1 of μου's 3, "at" 4 of σε's 6, the
    rest 0) and the homophone picks (each the first of its list)'."""
    key = cc.load_key(PUZZLE)
    records = [(w["translation"]["index"]) for s in key["segments"] for w in s["words"]
               if "translation" in w]
    assert records == [0] * 9 + [1, 4] + [0, 0, 0]
    picks = [u["homophone_index"] for _s, _w, u, _c in cc.keyed_units(CIPHERTEXT, key)
             if "homophone_index" in u]
    assert picks == [0, 0, 0, 0]
    assert ('the hop records ("me" 1 of μου\'s 3, "at" 4 of σε\'s 6, the rest 0) and the homophone '
            "picks (each the first of its list)") in flat()


def test_analyze_reports_the_set_sizes() -> None:
    report = analyze(cc.load_key(PUZZLE), CIPHERTEXT)
    sizes = [s["unit_candidate_counts"] for s in report["segments"]]
    assert sizes == [[1] * 11, [11], [3], [58, 8]]


# ================================================================ the README

def test_readme_is_the_public_page() -> None:
    readme = read("README.md")
    assert readme.startswith(f"# Challenge #11: Digits, Three Ways\n\n> {HINT}\n")
    assert cc.readme_ciphertext(readme) == CIPHERTEXT
    assert ("An English message. Most of it went through Greek; each of its last three words went "
            "through a keyboard of its own.") in flat(readme)
    assert "\nFour keyboards.\n" in readme
    assert len({s["layout"] for s in cc.load_key(PUZZLE)["segments"]}) == 4
    assert "\nDifficulty: expert.\n" in readme
    assert cc.readme_problems(PUZZLE) == []
    words = set(re.findall(r"\w+", readme.replace(CIPHERTEXT, "").lower()))
    for spoiler in ("jyutping", "kana", "eten", "tea", "five", "tomorrow", "evening", "see"):
        assert spoiler not in words, spoiler


# ============================================ step 1: recognition

def test_the_greek_keyboard_fits_the_stream() -> None:
    surface = registry.surface("el", "el_greek")
    info = registry.layout_info("el_greek")
    assert surface is not None and info is not None
    assert CIPHERTEXT == GREEK_KEYS + TAIL and len(GREEK_KEYS) == 50
    assert (info.legends[";"], info.legends["w"]) == ("΄", "ς")
    assert "q" not in surface.alphabet and "q" not in GREEK_KEYS  # the tail's `3dq` has one
    assert not any(ch.isdigit() for ch in surface.alphabet)
    assert set(GREEK_KEYS) <= set(surface.alphabet)
    assert all(GREEK_KEYS[i + 1] in VOWEL_KEYS for i, ch in enumerate(GREEK_KEYS) if ch == ";")
    assert [i for i, ch in enumerate(GREEK_KEYS) if ch == "w"] == [len("makr;yw") - 1]
    first_digit = next(i for i, ch in enumerate(CIPHERTEXT) if ch.isdigit())
    assert CIPHERTEXT[first_digit] == "5"
    assert ("The stream fits up to its first digit: every `;` there comes before a vowel key, the "
            "one `w` comes early, and there is no `q`. The Greek keyboard types no digit, so the "
            "Greek ends before the first digit, the `5`, or earlier.") in flat()


# ============================================ step 2: the Greek

def test_the_greek_run_reads_as_one_run_of_letters() -> None:
    run = CIPHERTEXT[:CIPHERTEXT.index("5")]
    assert run == GREEK_KEYS + "ng"
    assert listed("el_greek", run) == ("".join(word for _k, word, *_ in GREEK) + "νγ",)
    assert listed("el_greek", "ng") == ("νγ",) and freedict("νγ") == []
    assert "and then `ng`, νγ, which is no Greek word" in flat()


def test_the_greek_words_and_their_freedict_glosses() -> None:
    key = cc.load_key(PUZZLE)
    units = [chunk for seg, _w, _u, chunk in cc.keyed_units(CIPHERTEXT, key)
             if seg["layout"] == "el_greek"]
    assert units == [keys for keys, *_ in GREEK]
    shown_words = []
    shown_glosses = []
    for keys, word, english, gloss in GREEK:
        assert listed("el_greek", keys) == (word,), keys
        assert freedict(word) == [gloss], word
        assert english in gloss.split("/"), word
        shown_words.append(f"`{keys}` {word}")
        shown_glosses.append(f'{word} "{gloss}"')
    assert " · ".join(shown_words) in flat()
    assert "FreeDict ell-eng glosses them: " + " · ".join(shown_glosses) in flat()
    assert " ".join(english for *_x, english, _g in GREEK) == PLAINTEXT[:46]
    assert ('One gloss each, word by word, gives "long time no see" and then "come and drink tea '
            'with me at".') in flat()


def test_the_trap_me_is_with() -> None:
    assert listed("el_greek", "me") == ("με",) and freedict("με") == ["with"]
    me = cc.cli_en_row("el", "el_greek", "me")
    assert me is not None and (me[0], me[3]) == ("μου", "moy")
    assert 'the keys `me` are με, "with"; the English "me" is `moy`, μου.' in flat()


# ============================================ step 3: where the Greek ends

def test_ng5_is_the_one_jyutping_unit() -> None:
    assert CIPHERTEXT[len(GREEK_KEYS):] == TAIL
    assert [listed("zh_jyutping", c) for c in ("seng5", "eng5", "g5")] == [None] * 3
    ng5 = listed("zh_jyutping", "ng5") or ()
    assert (ng5[:2], len(ng5)) == (("五", "午"), 11)
    assert [c for c in ("n", "ng", "ng5", "ng53", "g5", "eng5", "seng5")
            if listed("zh_jyutping", c) is not None] == ["ng5"]
    assert listed("zh_pinyin", "ng5") is None
    assert cc.cedict_glosses("五") == ["five/5"]
    jyutping = registry.surface("zh", "zh_jyutping")
    assert jyutping is not None and "5" in jyutping.alphabet
    assert ("`seng5`, `eng5` and `g5` are no readings, and `ng5` is one, with 五 first of 11. "
            "Pinyin, which also ends every syllable in a tone digit, has no spelling `ng`. "
            'CC-CEDICT glosses 五 as "five/5".') in flat()


# ============================================ step 4: a 3 that is a kana

def test_3dq_is_no_eten_or_jyutping_unit() -> None:
    for layout in ("zh_eten", "zh_jyutping"):
        for chunk in ("3dq", "3"):
            assert listed(layout, chunk) is None, (layout, chunk)
    assert "`3dq` puts it first, and `3` alone is a bare tone key." in flat()
    assert "On Jyutping, `3dq` ends in no tone digit and `3` alone is a bare tone digit." in flat()


def test_3dq_reads_ashita_on_the_kana_picture() -> None:
    info = registry.layout_info("ja_kana")
    assert info is not None
    assert [info.legends[key] for key in "3dq"] == ["あ", "し", "た"]
    assert reading("ja", "ja_kana", "3dq") == "あした"
    assert listed("ja_kana", "3dq") == ("明日", "朝", "晨")
    [row] = cc.tsv_rows("ja_en_jmdict.tsv", "明日")
    assert json.loads(row[2]) == ["tomorrow", "near future"]
    assert ("`3` is あ, `d` is し and `q` is た: あした, \"tomorrow\". JMdict glosses its word 明日 "
            'as "tomorrow" and "near future".') in flat()


# ============================================ step 5: Bopomofo letters on ETen

def test_x83_04_on_eten_and_on_daqian() -> None:
    assert (reading("zh", "zh_eten", "x83"), reading("zh", "zh_eten", "/04")) == ("ㄨㄢˇ", "ㄕㄤˋ")
    x83, s04 = listed("zh_eten", "x83") or (), listed("zh_eten", "/04") or ()
    assert (x83[0], len(x83), s04[0], len(s04)) == ("晚", 58, "上", 8)
    assert cc.cedict_glosses("晚上") == ["evening/night/in the evening"]
    info = registry.layout_info("zh_eten")
    assert info is not None
    assert [info.legends[key] for key in "8304"] == ["ㄢ", "ˇ", "ㄤ", "ˋ"]
    assert reading("zh", "zh_daqian", "x83") == "ㄌㄚˇ"
    assert listed("zh_daqian", "x83") == ("拉", "喇", "藞")
    assert listed("zh_daqian", "/04") is None
    assert ("`x83` is ㄨㄢˇ, with 晚 first of 58, and `/04` is ㄕㄤˋ, with 上 first of 8. Together "
            'they are 晚上, which CC-CEDICT glosses as "evening/night/in the evening". Here 8 and 0 '
            "are the Bopomofo letters ㄢ and ㄤ, and 3 and 4 are tones.") in flat()


def test_the_kana_eten_boundary() -> None:
    """17 ways to finish the stream with the kana part as one unit, over six
    kana lengths; the named examples; only 3dq | x83 /04 is one kana word
    (an SKK reading) and one ETen word (a zh_phrases word over all units)."""
    rest = TAIL[len("ng5"):]
    assert rest == "3dqx83/04"
    assert all(listed("ja_kana", rest[:n]) is not None for n in range(1, len(rest)))
    joint = [(rest[:n], eten) for n in range(1, len(rest)) for eten in cuts("zh_eten", rest[n:])]
    assert len(joint) == 17
    per_length = {kana: sum(1 for k, _ in joint if k == kana) for kana, _ in joint}
    assert per_length == {"3": 4, "3d": 4, "3dq": 4, "3dqx": 2, "3dqx83": 2, "3dqx83/": 1}
    assert sum(len(cuts("ja_kana", rest[:n])) * len(cuts("zh_eten", rest[n:]))
               for n in range(1, len(rest))) == 172
    assert ("3", ("d", "q", "x83", "/04")) in joint
    assert ("3dqx", ("83", "/04")) in joint and ("3dqx83", ("/04",)) in joint
    assert reading("ja", "ja_kana", "3dqx") == "あしたさ"
    assert reading("ja", "ja_kana", "3dqx83") == "あしたさゆあ"
    assert (listed("zh_eten", "83") or ())[0] + (listed("zh_eten", "/04") or ())[0] == "俺上"
    for letter in ("d", "q", "x", "/"):
        assert listed("zh_eten", letter) is not None, letter

    def one_word(units: tuple[str, ...]) -> bool:
        lists = [listed("zh_eten", u) or () for u in units]
        return len(units) >= 2 and any(
            len(w) == len(units) and all(ch in lst for ch, lst in zip(w, lists))
            for w in cc.phrase_words())

    def kana_word(kana: str) -> bool:
        """An SKK reading: its candidates are words, not the kana itself."""
        return (listed("ja_kana", kana) or ()) != (reading("ja", "ja_kana", kana),)

    assert listed("ja_kana", "3dqx") == ("あしたさ",) and not kana_word("3dqx")
    words = [(kana, eten) for kana, eten in joint if kana_word(kana) and one_word(eten)]
    assert words == [("3dq", ("x83", "/04"))]
    assert "晚上" in cc.phrase_words()
    assert ("With the kana part as one unit, there are 17 ways to finish the stream, over six "
            "kana lengths: for example `3 | d q x83 /04`, `3dqx | 83 /04` (あしたさ, then 俺上) and "
            "`3dqx83 | /04` (あしたさゆあ, then 上). Only `3dq | x83 /04` gives one kana word and "
            "one ETen word (hint 2) that finish the message.") in flat()


# ============================================ step 7: the pieces and the walk back

def test_the_trace_records() -> None:
    obj = trace(CIPHERTEXT, cc.load_key(PUZZLE))
    chain = [(word["source"], link["word"], link["index"], link["count"])
             for seg in obj["segments"] for word in seg["words"] if "chain" in word
             for link in word["chain"]]
    assert chain == [(english, word, {"me": 1, "at": 4}.get(english, 0),
                      len(registry.HOPS[("en", "el")].edge.backward(word)))
                     for _k, word, english, _g in GREEK] + [
        ("five", "五", 0, 2), ("tomorrow", "明日", 0, 2), ("evening", "晚上", 0, 3)]
    backward = {word: registry.HOPS[("en", lang)].edge.backward(word)
                for word, lang in (("μου", "el"), ("σε", "el"), ("五", "zh"), ("明日", "ja"),
                                   ("晚上", "zh"))}
    assert backward["μου"] == ("my", "me", "moo")
    assert len(backward["σε"]) == 6 and backward["σε"][4] == "at"
    assert [backward[w][0] for w in ("五", "明日", "晚上")] == ["five", "tomorrow", "evening"]
    total, _index, _residual = key_bits(obj)
    assert round(total, 2) == 50.07
    assert ('"me" is 1 of μου\'s 3 (my, me, moo), "at" is 4 of σε\'s 6, and every other word is the '
            'first of its list, as "five" is of 五\'s 2, "tomorrow" of 明日\'s 2 and "evening" of '
            "晚上's 3.") in flat()


def test_the_pieces_type_on_the_playground() -> None:
    greek = encode(PLAINTEXT[:46], source_language="en", route_language="el", layout="el_greek")
    assert greek.ciphertext == GREEK_KEYS
    for english, route, layout, keys, target in ROUTED:
        row = cc.cli_en_row(route, layout, english)
        assert row is not None and (row[0], row[3]) == (target, keys), english
    assert "".join(keys for *_x, keys, _t in ROUTED) == TAIL


# ============================================ the aha: digits and both readings

def test_the_digits_change_meaning_in_the_last_ten_keys() -> None:
    digits = [i for i, ch in enumerate(CIPHERTEXT) if ch.isdigit()]
    assert (digits[0], digits[-1]) == (len(CIPHERTEXT) - 10, len(CIPHERTEXT) - 1)
    assert CIPHERTEXT[-10:] == "53dqx83/04"
    jyutping = registry.layout_info("zh_jyutping")
    kana, eten = registry.layout_info("ja_kana"), registry.layout_info("zh_eten")
    assert kana is not None and eten is not None and jyutping is not None
    assert kana.legends["3"] == "あ" and eten.legends["3"] == "ˇ"
    assert "In the last ten keys the digits change meaning three times" in flat()
    assert "So the two 3s in `3dqx83` mean different things." in flat()


def test_the_puns_read_on_both_named_layouts() -> None:
    """me: el_greek με / en_identity 'me'; x83: zh_eten ㄨㄢˇ / zh_daqian
    ㄌㄚˇ, where the next unit /04 fails."""
    assert listed("el_greek", "me") == ("με",)
    assert listed("en_identity", "me") == ("me",)
    assert (reading("zh", "zh_eten", "x83"), (listed("zh_eten", "x83") or ())[0]) == ("ㄨㄢˇ", "晚")
    daqian = listed("zh_daqian", "x83") or ()
    assert (reading("zh", "zh_daqian", "x83"), daqian[0], len(daqian)) == ("ㄌㄚˇ", "拉", 3)
    assert listed("zh_daqian", "/04") is None
    assert ('`me` is well-formed on `el_greek`, as με "with", which fits "drink tea with me", and '
            'on `en_identity`, as the English "me"') in flat()
    assert ("`x83` is well-formed on `zh_eten`, as ㄨㄢˇ (0:晚 of 58), and on `zh_daqian`, as ㄌㄚˇ "
            "(0:拉 of 3). On Dàqiān the next unit, `/04`, fails") in flat()
    assert listed("zh_pinyin", "ng5") is None
    # of every registered surface, only kana reads `3dq` at all
    assert [(lang, lay) for lang, lay in registry.SURFACES
            if cc.unit_list(lang, lay, "3dq") is not None] == [("ja", "ja_kana")]
    assert "Not puns, but recorded: `ng5` fails on Pinyin, and `3dq` reads あした only on the kana" \
           " keyboard." in flat()


# ============================================ step 6 and the site

def test_every_list_comes_from_rows_the_site_ships() -> None:
    """docs/10 §10 M18: every lookup, keyboard picture and playground encode
    of the solve path is one the public site answers the same way, and every
    routed word's row is shipped (el_greek, zh_jyutping) or derived by the
    page (ja_kana from ja_romaji, zh_eten from zh_daqian)."""
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    assert cc.site_rows_problems(doc(), PUZZLE) == []
    workbench = set(sp.site_workbench_layouts())
    assert {"el_greek", "zh_jyutping", "zh_eten", "zh_daqian", "zh_pinyin",
            "en_identity"} <= workbench
    assert "ja_kana" not in workbench  # kana is read from the keyboard picture
    assert {"el_greek", "zh_jyutping", "ja_kana", "zh_eten"} <= set(sp.site_playground_chips("en"))
    assert sp.site_registry()["derivedRows"]["ja_kana"] == "ja_romaji"
    assert sp.site_registry()["derivedRows"]["zh_eten"] == "zh_daqian"
    for keys, _word, english, _gloss in GREEK:
        assert sp.site_en_row("el_greek", english) == cc.cli_en_row("el", "el_greek", english)
        assert sp.site_candidates("el", "el_greek", keys) == listed("el_greek", keys)
    for english, route, layout, _keys, _target in ROUTED:
        assert sp.site_en_row(layout, english) == cc.cli_en_row(route, layout, english), english
    assert [sp.site_kana_keys(kana) for kana in "あした"] == list("3dq")


def test_the_english_words_that_type_the_same_keys() -> None:
    """Step 6: over the playground's 10,000 words, `moy` is also 'my', `se`
    also 'in', 'on', 'you' and 'along', `bl;epv` also 'witness' and `kai`
    also 'both'; every other routed word types keys of its own."""
    if not sp.site_present():
        pytest.skip("the site clone is not next to this repository")
    by_keys: dict[tuple[str, str], set[str]] = {}
    for layout in ("el_greek", "zh_jyutping", "ja_kana", "zh_eten"):
        for word in sp.site_vocabulary():
            row = sp.site_en_row(layout, word)
            if row is not None:
                by_keys.setdefault((layout, row[3]), set()).add(word)
    shared = {keys: by_keys[("el_greek", keys)] for keys, *_ in GREEK
              if len(by_keys[("el_greek", keys)]) > 1}
    assert shared == {"bl;epv": {"see", "witness"}, "kai": {"and", "both"}, "moy": {"me", "my"},
                      "se": {"along", "at", "in", "on", "you"}}
    for english, _route, layout, keys, _target in ROUTED:
        assert by_keys[(layout, keys)] == {english}, english
    assert ("`my` types `moy` as `me` does, `in`, `on`, `you` and `along` type `se` as `at` does, "
            "`witness` types `bl;epv` and `both` types `kai`.") in flat()


def test_the_published_steps_say_nothing_of_the_meta() -> None:
    published = cc.published_solve_path(doc())
    assert not re.search(r"\bmeta\b", published, re.IGNORECASE)
    fairness = cc.section(doc(), "Fairness checklist (docs/03 §5), answered")
    assert "11's one number word is five = 5, the meta's fifth value" in flat(fairness)
