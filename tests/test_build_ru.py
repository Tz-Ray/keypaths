"""The `ru` builder targets (docs/07 §7, §7 "Data ladders", §1.7-§1.8).

- ru_jcuken.tsv: the §7 ЙЦУКЕН key map (Windows Russian, KLID 00000419),
  parsed here straight from the spec's own code block, so table, builder
  and spec cannot drift apart.
- ru_en_freedict.tsv from FreeDict rus-eng 2025.11.23's TEI source: the §7
  headword filter, translation cleanup, merge and dedupe, the ru→en order
  (en Zipf desc, tie lexicographic) and the baked Zipf(ru) the en→ru
  reverse index is ordered by (derived at load, keypath.tables).

Synthetic inputs pin each rule; the pinned raw TEI (when present under
tables/raw/) pins the committed table to the derivation.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import importlib.util
import re
import sys
import unicodedata
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_tables.py"
TABLES = ROOT / "tables"
RAW = TABLES / "raw"
RUS_ENG_PIN = "294932498ca0e75420565731c8cdfc0737b49c7714e8108f0db61ccdca318d37"
TARBALL_SHA512 = (
    "9adf7a5eda27ccfa3e496b86b2fd575fc0e4af7ac5626a219d44e4ebfd56280d"
    "eaf67cefd995ab04e9d7ef415e88f8cf0f9cae3252da6221376fd6d0c39012ba"
)
TARBALL_SHA256 = "9ab8e1a00c463f631e510899d20d26738b11af7b8cdddf8e44a396ba8349bfd5"


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_tables_ru_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _wordfreq_pinned() -> bool:
    try:
        return importlib.metadata.version("wordfreq") == "3.1.1"
    except importlib.metadata.PackageNotFoundError:
        return False


def _rus_eng_pinned() -> bool:
    path = RAW / "rus-eng.tei"
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == RUS_ENG_PIN


needs_rus_eng = pytest.mark.skipif(
    not _rus_eng_pinned(), reason="tables/raw/rus-eng.tei absent or not the pin"
)
needs_rus_eng_build = pytest.mark.skipif(
    not (_rus_eng_pinned() and _wordfreq_pinned()),
    reason="tables/raw/rus-eng.tei absent/not the pin, or wordfreq != 3.1.1",
)


# --------------------------------------------------------------- ru_jcuken

def _spec_layout() -> list[tuple[str, str]]:
    """The `X=k` tokens of the §7 layout code block, in spec order."""
    spec = (ROOT / "docs" / "07-extensions-spec.md").read_text(encoding="utf-8")
    section = spec.split("## 7. Russian", 1)[1].split("\n## 8.", 1)[0]
    block = section.split("```", 2)[1]
    return re.findall(r"(\S)=(\S)", block)


RU_LETTERS = sorted("абвгдежзийклмнопрстуфхцчшщъыьэюя" + "ё")


def test_jcuken_is_the_s7_code_block_in_order(builder: ModuleType) -> None:
    spec = _spec_layout()
    assert len(spec) == 33
    assert builder.RU_JCUKEN == spec
    assert spec[:3] == [("й", "q"), ("ц", "w"), ("у", "e")]
    assert spec[-1] == ("ё", "`")


def test_jcuken_covers_the_33_letters_on_the_s4_alphabet(builder: ModuleType) -> None:
    letters = [letter for letter, _k in builder.RU_JCUKEN]
    assert sorted(letters) == RU_LETTERS
    assert len(RU_LETTERS) == 33 and "ё" not in "абвгдежзийклмнопрстуфхцчшщъыьэюя"
    keys = [k for _l, k in builder.RU_JCUKEN]
    assert len(set(keys)) == 33
    assert set(keys) == set("abcdefghijklmnopqrstuvwxyz[];',.`")  # §4: 26 + 7, all used
    assert builder.RU_JCUKEN_ALPHABET == frozenset("abcdefghijklmnopqrstuvwxyz[];',.`")


@pytest.mark.parametrize(
    "word, keys", [("привет", "ghbdtn"), ("хорошо", "[jhjij"), ("ёжик", "`;br")]
)
def test_jcuken_types_the_s7_goldens(builder: ModuleType, word: str, keys: str) -> None:
    by = dict(builder.RU_JCUKEN)
    assert "".join(by[ch] for ch in word) == keys


@pytest.mark.parametrize(
    "mutate, why",
    [
        (lambda rows: rows[:-1], "not exactly the 33"),
        (lambda rows: rows + [("ё", "~")], "not exactly the 33"),
        (lambda rows: [("е", k) if letter == "ё" else (letter, k) for letter, k in rows],
         "not exactly the 33"),
        (lambda rows: [(letter, "q" if letter == "ц" else k) for letter, k in rows], "same key"),
        (lambda rows: [(letter, "Q" if letter == "й" else k) for letter, k in rows], "outside"),
        (lambda rows: [(letter, "qq" if letter == "й" else k) for letter, k in rows], "outside"),
        (lambda rows: [(letter, "" if letter == "й" else k) for letter, k in rows], "outside"),
    ],
    ids=["missing", "extra", "no-yo", "duplicate-key", "shifted", "two-keys", "empty"],
)
def test_jcuken_check_fails_closed(builder: ModuleType, mutate: object, why: str) -> None:
    rows = mutate(list(builder.RU_JCUKEN))  # type: ignore[operator]
    with pytest.raises(builder.BuildError, match=why):
        builder.check_ru_jcuken(rows)


def test_committed_ru_jcuken_is_the_derivation(builder: ModuleType) -> None:
    builder.check_ru_jcuken(builder.RU_JCUKEN)
    committed = (TABLES / "ru_jcuken.tsv").read_text(encoding="utf-8")
    assert committed == builder.ru_jcuken_text()
    assert committed.startswith("# letter\tkey")
    assert committed.count("\n") == 34
    assert committed.split("\n")[1:4] == ["й\tq", "ц\tw", "у\te"]


# ------------------------------------------------------- the TEI and rules

def _tei(entries: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE TEI SYSTEM "freedict-P5.dtd">\n'
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader/><text><body xml:lang="ru">\n'
        + entries
        + "</body></text></TEI>\n"
    ).encode("utf-8")


def _entry(orth: str, *senses: tuple[str, ...], cit_type: str = "trans") -> str:
    body = "".join(
        f'<sense><cit type="{cit_type}" xml:lang="en">'
        + "".join(f"<quote>{q}</quote>" for q in quotes)
        + "</cit><sense><def>определение</def></sense></sense>"
        for quotes in senses
    )
    return f"<entry><form><orth>{orth}</orth></form><gramGrp><pos>n</pos></gramGrp>{body}</entry>\n"


def test_parse_tei_gives_orth_and_quotes_in_document_order(builder: ModuleType) -> None:
    data = _tei(
        _entry("август", ("August", "&lt;u&gt;Au&lt;/u&gt;gust"))
        + _entry("чай", ("tea",), ("tea party", "five o'clock tea"))
        + _entry("кот", ("tomcat",), cit_type="example")  # only cit[@type='trans'] counts
    )
    assert builder.parse_rus_eng_tei(data) == [
        ("август", ["August", "<u>Au</u>gust"]),
        ("чай", ["tea", "tea party", "five o'clock tea"]),
        ("кот", []),
    ]


def test_parse_tei_removes_xml_markup_inside_a_quote(builder: ModuleType) -> None:
    data = _tei('<entry><form><orth>ч<hi>а</hi>й</orth></form><sense><cit type="trans">'
                "<quote>t<hi>e</hi>a</quote></cit></sense></entry>")
    assert builder.parse_rus_eng_tei(data) == [("чай", ["tea"])]


@pytest.mark.parametrize(
    "entry",
    ["<entry><sense/></entry>",
     "<entry><form><orth>а</orth></form><form><orth>б</orth></form></entry>",
     "<entry><form><orth>а</orth><orth>б</orth></form></entry>"],
    ids=["no-orth", "two-forms", "two-orths"],
)
def test_parse_tei_requires_exactly_one_form_orth(builder: ModuleType, entry: str) -> None:
    with pytest.raises(builder.BuildError, match="entry 1"):
        builder.parse_rus_eng_tei(_tei(entry))


@pytest.mark.parametrize(
    "raw, clean",
    [
        ("August", "august"),
        ("<u>Au</u>gust", "august"),                         # escaped wiki markup removed
        ("q<u>ue</u>stion", "question"),
        ("coated <nowiki>[</nowiki>thoroughly<nowiki>]</nowiki> with dust",
         "coated [thoroughly] with dust"),
        ("kilt <small> </small>", "kilt"),                   # the ends are trimmed
        ("peck  <sup>?</sup>", "peck ?"),                    # runs of spaces collapse
        ("Tea  Party", "tea party"),
        ("five o'clock tea", "five o'clock tea"),
        ("café", "café"),                              # NFC
        ("R&B", "r&b"),
        ("", None), ("<small> </small>", None),              # empty
        ("<i>амер.</i> trunk", None),                        # Cyrillic
        ("pasśportЀ", None),
        ("letter ꙮ", None),                             # Cyrillic Extended-B
        ("analyse / analyze", None), ("and/or", None),       # '/'
        ("tab\there", None), ("\ttea", None),  # only spaces are trimmed
    ],
)
def test_translation_cleanup(builder: ModuleType, raw: str, clean: str | None) -> None:
    assert builder.clean_rus_eng_translation(raw) == clean


@pytest.mark.parametrize(
    "ch, cyrillic",
    [("а", True), ("ё", True), ("Ѐ", True), ("ԯ", True), ("ᲀ", True), ("ⷠ", True), ("ꙮ", True),
     ("\U0001e030", True), ("\U0001e08f", True), ("a", False), ("é", False), ("ӿ", True),
     ("԰", False), ("⸀", False), ("ꚠ", False), ("\U0001e090", False)],
)
def test_cyrillic_is_a_fixed_set_of_blocks(builder: ModuleType, ch: str, cyrillic: bool) -> None:
    """Not unicodedata.name(): Python 3.11 and 3.12 carry different Unicode
    versions (Cyrillic Extended-D is new in 15.0), and the table must not
    depend on the interpreter."""
    assert builder.contains_cyrillic(f"x{ch}y") is cyrillic


def test_headword_filter(builder: ModuleType) -> None:
    keep = ["август", "ёжик", "ежик", "съёмка", "я"]
    drop = ["Август", "Ёкшин", "АЭС", "Абу-Даби", "SIM-карта", "восемьдесят два", "К2",
            "О’Хара", "", "ёжик ", "cafe", "але́"]
    assert [w for w in keep if builder.keeps_rus_eng_headword(w)] == keep
    assert [w for w in drop if builder.keeps_rus_eng_headword(w)] == []
    # NFC first: a decomposed ё (е + U+0308) is kept as ё, never folded to е
    assert builder.keeps_rus_eng_headword(unicodedata.normalize("NFD", "ёжик"))


def test_lexicon_filters_merges_dedupes_and_drops_empty(builder: ModuleType) -> None:
    entries = [
        ("август", ["August", "<u>Au</u>gust"]),
        ("Август", ["Augustus"]),                      # capitalized: dropped
        ("чай", ["tea", "tea plant"]),
        ("пусто", ["<i>амер.</i> x", "a/b"]),         # nothing survives: dropped
        ("чай", ["five o'clock tea", "Tea", "tea party"]),  # merged in file order
        (unicodedata.normalize("NFD", "ёж"), ["hedgehog"]),  # NFC headword
        ("ёж", ["Hedgehog", "urchin"]),
        ("без", []),                                   # no translations: dropped
    ]
    lexicon = builder.rus_eng_lexicon(entries)
    assert list(lexicon.items()) == [
        ("август", ["august"]),
        ("чай", ["tea", "tea plant", "five o'clock tea", "tea party"]),
        ("ёж", ["hedgehog", "urchin"]),
    ]
    stats = builder.rus_eng_stats(entries)
    assert stats == {"entries": 8, "kept_entries": 7, "headwords": 5, "with_translations": 3}


def test_rows_order_translations_by_en_zipf_then_lexicographic(builder: ModuleType) -> None:
    lexicon = {"чай": ["tea party", "tea plant", "tea", "five o'clock tea", "chai"],
               "ёж": ["urchin", "hedgehog"]}
    en = {"tea": 4730, "tea party": 3000, "tea plant": 3000, "five o'clock tea": 0,
          "chai": 3000, "urchin": 2800, "hedgehog": 2800}
    ru = {"чай": 4560, "ёж": 3100}
    rows = builder.ru_en_freedict_rows(lexicon, en.__getitem__, ru.__getitem__)
    assert rows == [
        ("чай", 4560, ("tea", "chai", "tea party", "tea plant", "five o'clock tea")),
        ("ёж", 3100, ("hedgehog", "urchin")),
    ]
    text = builder.ru_en_freedict_text(rows)
    assert text.split("\n")[1:] == [
        "чай\t4560\ttea/chai/tea party/tea plant/five o'clock tea", "ёж\t3100\thedgehog/urchin", "",
    ]
    assert text.startswith("# ru\tzipf_ru_millis\t")
    with pytest.raises(builder.BuildError, match="line break"):  # fails closed
        builder.ru_en_freedict_text([("чай", 1, ("tea\u2028party",))])


def test_zipf_is_wordfreq_zipf_frequency_in_millis(builder: ModuleType) -> None:
    """en for the ru→en order and ru for the en→ru order, each with an
    explicit language literal (never 'ko', which needs MeCab)."""
    calls = [
        node for node in ast.walk(ast.parse(SCRIPT.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "zipf_frequency"
    ]
    langs = {tuple(a.value for a in c.args if isinstance(a, ast.Constant)) for c in calls}
    assert ("en",) in langs and ("ru",) in langs


@pytest.mark.skipif(not _wordfreq_pinned(), reason="wordfreq==3.1.1 absent")
def test_real_wordfreq_millis(builder: ModuleType) -> None:
    assert builder.ru_zipf_millis("чай") == 4560
    assert builder.en_zipf_millis("tea") == 4730
    assert builder.ru_zipf_millis("ёжик") != builder.ru_zipf_millis("ежик")  # no folding
    assert builder.ru_zipf_millis("лазарёк") == 0


# ------------------------------------------------------- the pinned raw TEI

@needs_rus_eng
def test_pinned_tei_counts(builder: ModuleType) -> None:
    """DECISIONS 2026-09-23 (M10 stage 1) records these."""
    entries = builder.parse_rus_eng_tei((RAW / "rus-eng.tei").read_bytes())
    assert builder.rus_eng_stats(entries) == {
        "entries": 42600, "kept_entries": 39095, "headwords": 38938,
        "with_translations": 38887,
    }
    lexicon = builder.rus_eng_lexicon(entries)
    assert sum(len(v) for v in lexicon.values()) == 71386
    assert lexicon["август"] == ["august"]  # 'August' and '<u>Au</u>gust' dedupe
    assert "Август" not in lexicon


@needs_rus_eng
def test_ru_to_en_rank0_vs_tei_document_order(builder: ModuleType) -> None:
    """The M10 review: 07 §7's en-Zipf order and the
    hop's first typable translation differ from the TEI's first typable
    translation for 386 of the 1,076 headwords at Zipf(ru) >= 4.5. Document
    order is not uniformly better (у -> howl, до -> c, ли -> li, море -> moore)."""
    from keypath.tables import ru_en

    lexicon = builder.rus_eng_lexicon(builder.parse_rus_eng_tei((RAW / "rus-eng.tei").read_bytes()))
    table = ru_en()

    def first_typable(translations: tuple[str, ...] | list[str]) -> str | None:
        return next((t for t in translations if re.fullmatch(r"[a-z]+", t)), None)

    frequent = [ru for ru, zipf in table.zipf_by_ru.items() if zipf >= 4500]
    differ = [ru for ru in frequent
              if first_typable(table.translations_by_ru[ru]) != first_typable(lexicon[ru])]
    assert (len(frequent), len(differ)) == (1076, 386)
    assert {ru: first_typable(lexicon[ru]) for ru in (
        "собака", "он", "сегодня", "почему", "хлеб", "у", "до", "ли", "море")} == {
        "собака": "dog", "он": "he", "сегодня": "today", "почему": "why", "хлеб": "bread",
        "у": "howl", "до": "c", "ли": "li", "море": "moore",
    }


@pytest.mark.skipif(not _wordfreq_pinned(), reason="wordfreq==3.1.1 absent")
def test_top_english_words_without_a_ru_candidate() -> None:
    """The M10 review: 258 of the 1,458 a-z words in
    wordfreq's top 1,500 English list have no en>ru candidate. They ride as
    tier-3 literals on en>ru."""
    from wordfreq import top_n_list

    from keypath.tables import ru_en

    words = [w for w in top_n_list("en", 1500) if re.fullmatch(r"[a-z]+", w)]
    missing = [w for w in words if w not in ru_en().candidates_by_en]
    assert (len(words), len(missing)) == (1458, 258)
    assert {"son", "beautiful", "is", "an"} <= set(missing)


@needs_rus_eng_build
def test_committed_ru_en_freedict_is_the_derivation(builder: ModuleType) -> None:
    entries = builder.parse_rus_eng_tei((RAW / "rus-eng.tei").read_bytes())
    rows = builder.ru_en_freedict_rows(
        builder.rus_eng_lexicon(entries), builder.en_zipf_millis, builder.ru_zipf_millis
    )
    assert (TABLES / "ru_en_freedict.tsv").read_text(encoding="utf-8") == (
        builder.ru_en_freedict_text(rows)
    )


def test_committed_ru_en_freedict_rows() -> None:
    lines = (TABLES / "ru_en_freedict.tsv").read_text(encoding="utf-8").split("\n")
    assert lines[0].startswith("# ru\tzipf_ru_millis\t") and lines[-1] == ""
    rows = [line.split("\t") for line in lines[1:-1]]
    assert len(rows) == 38887
    assert all(len(r) == 3 for r in rows)
    by = {r[0]: (int(r[1]), r[2].split("/")) for r in rows}
    assert len(by) == len(rows)  # one row per headword
    assert by["август"] == (4280, ["august"])
    assert by["чай"] == (4560, ["tea", "tea party", "tea plant", "five o'clock tea"])
    assert by["друг"] == (5470, ["friend", "mate"])
    assert by["семья"] == (5040, ["family"])
    assert by["ёжик"][1] == ["butch cut"] and "ежик" not in by
    for word, (_z, translations) in by.items():
        assert re.fullmatch(r"[а-яё]+", word), word
        assert translations and all(translations), word
        assert len(set(translations)) == len(translations), word
        assert not any(t != t.strip() for t in translations), word
    assert b"\r" not in (TABLES / "ru_en_freedict.tsv").read_bytes()


# ------------------------------------------------------------ the targets

def test_ru_targets_and_the_ru_group(builder: ModuleType) -> None:
    assert builder.TARGET_GROUPS["ru"] == ("ru_jcuken", "ru_en_freedict")
    t = builder.TARGETS
    assert t["ru_jcuken"].outputs == ("ru_jcuken.tsv",)
    assert (t["ru_jcuken"].raws, t["ru_jcuken"].inputs, t["ru_jcuken"].tools) == ((), (), ())
    assert t["ru_jcuken"].source_block is None
    assert t["ru_en_freedict"].outputs == ("ru_en_freedict.tsv",)
    assert (t["ru_en_freedict"].raws, t["ru_en_freedict"].tools) == (("rus-eng.tei",), ("wordfreq",))
    assert builder.RAW_PINS["rus-eng.tei"] == RUS_ENG_PIN
    # right after the v1.0, M8 and M9 targets (M13's zh_cangjie follows)
    assert list(builder.TARGETS)[13:15] == ["ru_jcuken", "ru_en_freedict"]


def test_the_ru_group_is_refused_once_built(
    builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import shutil

    root = tmp_path / "tables"
    shutil.copytree(TABLES, root, ignore=shutil.ignore_patterns("raw"))
    assert builder.main(["--tables-dir", str(root), "ru"]) == builder.EXIT_REFUSED
    err = capsys.readouterr().err
    for name in ("ru_jcuken.tsv", "ru_en_freedict.tsv"):
        assert f"refusing to write {name}: it is listed in VERSIONS.md" in err


# ------------------------------------------------ VERSIONS.md (§1.8)

RUS_ENG_BLOCK = (
    "## Source: FreeDict rus-eng (ru↔en; en→ru derived as reverse index)\n"
    "\n"
    "- url: https://download.freedict.org/dictionaries/rus-eng/2025.11.23/"
    "freedict-rus-eng-2025.11.23.src.tar.xz\n"
    "- release: 2025.11.23 (TEI source; WikDict, from Wiktionary via DBnary)\n"
    "- retrieved: 2026-09-23\n"
    "- license: CC BY-SA 3.0\n"
    f"- tarball sha512 (as published in freedict-database.json): {TARBALL_SHA512}\n"
    f"- tarball sha256: {TARBALL_SHA256}\n"
    f"- raw sha256 (rus-eng.tei): {RUS_ENG_PIN}\n"
    "- ordering: wordfreq==3.1.1 zipf_frequency, en for the ru→en order and ru for the "
    "en→ru order, Zipf baked at build\n"
    "\n"
)
RU_NOTES = {
    "ru_jcuken.tsv": (
        "(layout pinned by docs/07-extensions-spec.md §7 (Windows Russian KLID 00000419), "
        "not derived from raw data)"
    ),
    "ru_en_freedict.tsv": (
        "(Zipf(ru) millis and the ru→en order baked with wordfreq==3.1.1; the en→ru "
        "order is derived at load)"
    ),
}


def test_versions_md_is_v1_3_plus_the_m10_block_and_entries_first() -> None:
    """M10 added exactly one source block and two entries (with notes) to
    the v1.3 manifest; later milestones may only add after them."""
    from manifest_additions import additions

    v13 = (TABLES / "editions" / "v1.3.md").read_text(encoding="utf-8")
    current = (TABLES / "VERSIONS.md").read_text(encoding="utf-8")
    blocks, lines = additions(v13, current)
    assert blocks[:1] == [RUS_ENG_BLOCK]
    expected: list[str] = []
    for name, note in RU_NOTES.items():
        sha = hashlib.sha256((TABLES / name).read_bytes()).hexdigest()
        expected += [f"- {name}: {sha}", f"  {note}"]
    assert lines[:4] == expected
    for name in RU_NOTES:
        assert b"\r" not in (TABLES / name).read_bytes()


def test_versions_md_keeps_every_v1_3_byte() -> None:
    """07 §1.8: the v1.3 manifest's text is VERSIONS.md's up to the new
    block, and its table list is VERSIONS.md's up to the new entries.
    Later source blocks go after M10's (Unihan at M13, docs/10 §9.1), so the
    table list is compared from its heading."""
    v13 = (TABLES / "editions" / "v1.3.md").read_bytes()
    current = (TABLES / "VERSIONS.md").read_bytes()
    cut = v13.index(b"## Processed tables\n")
    assert current.startswith(v13[:cut] + RUS_ENG_BLOCK.encode("utf-8"))
    assert current[current.index(b"## Processed tables\n"):].startswith(v13[cut:])


def test_target_notes_and_source_block_are_what_versions_md_records(builder: ModuleType) -> None:
    notes = {o: n for t in builder.TARGET_GROUPS["ru"] for o, n in builder.TARGETS[t].notes.items()}
    assert notes == {name: (note,) for name, note in RU_NOTES.items()}
    assert builder.TARGETS["ru_en_freedict"].source_block(None) + "\n" == RUS_ENG_BLOCK
