"""tables/LICENSES.md covers every table source (docs/07 §7, last paragraph)."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from keypath.editions import manifest_files

TABLES = Path(__file__).resolve().parent.parent / "tables"
LICENSES = TABLES / "LICENSES.md"
SPA_ENG = TABLES / "raw" / "spa-eng.tei"
SPA_ENG_PIN = "d1a48cd5b1fb5111d36243a9ee4a226d2e29b70f0f8a8262b9f334b2b8f6c47c"


def _source_blocks(text: str) -> list[tuple[str, list[str]]]:
    """(heading line, body lines) for every `## Source:` block."""
    blocks: list[tuple[str, list[str]]] = []
    current: list[str] | None = None
    for line in text.split("\n"):
        if line.startswith("## "):
            current = None
            if line.startswith("## Source: "):
                current = []
                blocks.append((line, current))
        elif current is not None:
            current.append(line)
    return blocks


def _manifests() -> list[tuple[str, str]]:
    return [
        (name, path.read_text(encoding="utf-8"))
        for name, path in manifest_files(TABLES)
    ]


def test_every_manifest_has_source_blocks() -> None:
    manifests = _manifests()
    assert [name for name, _ in manifests][0] == "VERSIONS.md"
    assert "editions/v1.0.md" in [name for name, _ in manifests]
    for name, text in manifests:
        assert len(_source_blocks(text)) >= 5, name


@pytest.mark.parametrize("name", [name for name, _ in _manifests()])
def test_every_source_block_has_a_license_and_is_in_licenses_md(name: str) -> None:
    text = dict(_manifests())[name]
    licenses = LICENSES.read_text(encoding="utf-8").split("\n")
    for heading, body in _source_blocks(text):
        assert any(line.startswith("- license: ") and line[11:].strip() for line in body), (
            f"{name}: {heading!r} has no '- license:' line"
        )
        assert heading in licenses, f"{name}: {heading!r} is missing from tables/LICENSES.md"


def test_licenses_md_is_not_a_manifest_entry() -> None:
    for name, text in _manifests():
        assert "LICENSES.md" not in re.findall(r"(?m)^- (\S+): [0-9a-f]{64}$", text), name


def test_wordfreq_data_license_is_recorded() -> None:
    text = LICENSES.read_text(encoding="utf-8")
    assert "## wordfreq 3.1.1" in text
    section = text.split("## wordfreq 3.1.1", 1)[1].split("\n## ", 1)[0]
    assert "CC BY-SA 4.0" in section


@pytest.mark.skipif(not SPA_ENG.is_file(), reason="tables/raw/spa-eng.tei absent")
def test_spa_eng_availability_text_is_verbatim() -> None:
    """The exact TEI <availability> paragraphs (whitespace collapsed) are
    quoted in LICENSES.md, recomputed from the pinned raw file."""
    import xml.etree.ElementTree as ET

    if hashlib.sha256(SPA_ENG.read_bytes()).hexdigest() != SPA_ENG_PIN:
        pytest.skip("tables/raw/spa-eng.tei is not the pinned file")
    root = ET.parse(SPA_ENG).getroot()
    availability = root.find(".//{*}availability")
    assert availability is not None
    paragraphs = [" ".join("".join(p.itertext()).split()) for p in availability.findall("{*}p")]
    assert len(paragraphs) == 5
    quoted = [
        line.strip()[2:]
        for line in LICENSES.read_text(encoding="utf-8").split("\n")
        if line.strip().startswith("> ")
    ]
    assert quoted == paragraphs


HANJA = TABLES / "raw" / "hanja.txt"
HANJA_PIN = "b1004034589f1357daaea3534a6136f6b5ef825afa8779886b20f0b7908bbe3b"
HANJA_HEADING = "## Source: libhangul hanja.txt (hangul -> hanja candidates, glosses)"


def _hanja_notice() -> list[str]:
    """The fenced BSD notice in LICENSES.md's hanja.txt section."""
    section = LICENSES.read_text(encoding="utf-8").split(HANJA_HEADING + "\n", 1)[1]
    section = section.split("\n## ", 1)[0]
    return section.split("```text\n", 1)[1].split("\n```", 1)[0].split("\n")


def test_hanja_notice_is_recorded() -> None:
    notice = _hanja_notice()
    assert notice[0] == "Copyright (c) 2005,2006 Choe Hwanjin"
    assert "BSD-3-Clause" in LICENSES.read_text(encoding="utf-8").split(HANJA_HEADING, 1)[1]
    assert len(notice) == 26


@pytest.mark.skipif(not HANJA.is_file(), reason="tables/raw/hanja.txt absent")
def test_hanja_notice_is_the_pinned_file_header_verbatim() -> None:
    data = HANJA.read_bytes()
    if hashlib.sha256(data).hexdigest() != HANJA_PIN:
        pytest.skip("tables/raw/hanja.txt is not the pinned file")
    header: list[str] = []
    for line in data.decode("utf-8").split("\n"):
        if not line.startswith("#"):
            break
        header.append(line[2:] if line.startswith("# ") else line[1:])
    assert _hanja_notice() == header


def test_kengdic_license_records_both_upstream_statements() -> None:
    text = LICENSES.read_text(encoding="utf-8")
    section = text.split("## Source: kengdic (ko↔en lexicon)\n", 1)[1].split("\n## ", 1)[0]
    assert "- license: LGPL-2.0-or-later" in section
    for statement in ("MPL 2.0", "version 2.0 or later", "CC-BY-SA-3.0", "`LGPL-2.0`"):
        assert statement in section, statement


RUS_ENG = TABLES / "raw" / "rus-eng.tei"
RUS_ENG_PIN = "294932498ca0e75420565731c8cdfc0737b49c7714e8108f0db61ccdca318d37"
RUS_ENG_HEADING = "## Source: FreeDict rus-eng (ru↔en; en→ru derived as reverse index)"


def _rus_eng_blocks() -> list[list[str]]:
    """The fenced text blocks of LICENSES.md's rus-eng section, in order."""
    section = LICENSES.read_text(encoding="utf-8").split(RUS_ENG_HEADING + "\n", 1)[1]
    section = section.split("\n## ", 1)[0]
    return [block.split("\n```", 1)[0].split("\n") for block in section.split("```text\n")[1:]]


def test_rus_eng_license_is_recorded() -> None:
    section = LICENSES.read_text(encoding="utf-8").split(RUS_ENG_HEADING + "\n", 1)[1]
    section = section.split("\n## ", 1)[0]
    assert "- license: CC BY-SA 3.0" in section
    assert "https://creativecommons.org/licenses/by-sa/3.0/legalcode" in section
    assert _rus_eng_blocks() == [
        ["Licensed under the Creative Commons Attribution-ShareAlike 3.0 Unported license"],
        ["Automatic creation of this bilingual dictionary by WikDict.",
         "Base data from Wiktionary.org via DBnary."],
    ]
    wordfreq = LICENSES.read_text(encoding="utf-8").split("## wordfreq 3.1.1", 1)[1]
    assert "`ru_en_freedict.tsv`" in wordfreq.split("\n## ", 1)[0]


@pytest.mark.skipif(not RUS_ENG.is_file(), reason="tables/raw/rus-eng.tei absent")
def test_rus_eng_availability_and_source_text_is_verbatim() -> None:
    """The exact TEI <availability> and <sourceDesc> paragraphs (whitespace
    collapsed), recomputed from the pinned raw file (docs/07 §7)."""
    import xml.etree.ElementTree as ET

    if hashlib.sha256(RUS_ENG.read_bytes()).hexdigest() != RUS_ENG_PIN:
        pytest.skip("tables/raw/rus-eng.tei is not the pinned file")
    root = ET.parse(RUS_ENG).getroot()

    def paragraphs(tag: str) -> list[str]:
        element = root.find(f".//{{*}}{tag}")
        assert element is not None, tag
        return [" ".join("".join(p.itertext()).split()) for p in element.findall("{*}p")]

    assert _rus_eng_blocks() == [paragraphs("availability"), paragraphs("sourceDesc")]
    legal = root.find(".//{*}availability/{*}p/{*}ref")
    assert legal is not None
    assert legal.get("target") == "https://creativecommons.org/licenses/by-sa/3.0/legalcode"


# ------------------------------------------------ M13: Unihan (docs/10 §9.2)

UNIHAN_HEADING = "## Source: Unihan (Cangjie codes, Cantonese readings)"
UNICODE_V3_SHA256 = "e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96"


def _section(text: str, heading: str) -> str:
    return text.split(heading + "\n", 1)[1].split("\n## ", 1)[0]


def _unicode_v3_notice() -> list[str]:
    """The fenced notice in LICENSES.md's Unihan section."""
    section = _section(LICENSES.read_text(encoding="utf-8"), UNIHAN_HEADING)
    return section.split("```text\n", 1)[1].split("\n```", 1)[0].split("\n")


def test_unicode_license_v3_notice_is_quoted() -> None:
    """The license grants its permissions only if its notice appears with
    the copies or in associated documentation, and Unihan.zip carries no
    license file: the Unihan block quotes the notice verbatim, as fetched
    from https://www.unicode.org/license.txt on 2026-09-27 (39 lines), and
    its sha256 is the one VERSIONS.md's Unihan block records."""
    notice = _unicode_v3_notice()
    assert notice[0] == "UNICODE LICENSE V3"
    assert len(notice) == 39
    assert "Copyright © 1991-2026 Unicode, Inc." in notice
    text = "\n".join(notice) + "\n"
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == UNICODE_V3_SHA256
    section = _section(LICENSES.read_text(encoding="utf-8"), UNIHAN_HEADING)
    assert "- license: Unicode License V3 (SPDX `Unicode-3.0`)" in section
    assert UNICODE_V3_SHA256 in section
    versions = _section((TABLES / "VERSIONS.md").read_text(encoding="utf-8"), UNIHAN_HEADING)
    assert (f"- license: Unicode License V3 (notice text https://www.unicode.org/license.txt, "
            f"sha256 {UNICODE_V3_SHA256})") in versions.split("\n")


def test_every_listed_table_has_a_license_row() -> None:
    """Each table VERSIONS.md lists is named in a row of the table at the top
    of LICENSES.md; the Unihan tables share one row naming both licenses
    (docs/10 §9.2: zh_cangjie.tsv at M13, zh_jyutping.tsv joins it at M16)."""
    from keypath.editions import parse_manifest

    rows = [line for line in LICENSES.read_text(encoding="utf-8").split("\n")
            if line.startswith("| `")]
    for name in parse_manifest((TABLES / "VERSIONS.md").read_bytes(), "VERSIONS.md"):
        assert [row for row in rows if f"`{name}`" in row], name
    (unihan,) = [row for row in rows if "`zh_cangjie.tsv`" in row]
    assert unihan.split(" | ") == [
        "| `zh_cangjie.tsv`, `zh_jyutping.tsv`",
        "Unihan kCangjie / kCantonese; character set and order from `zh_chars.tsv`",
        "Unicode License V3 (codes, readings) and LGPL-2.1-or-later (set, order) |",
    ]


# ------------------------------------------ M17: FreeDict ell-eng (docs/10 §9.2)

ELL_ENG = TABLES / "raw" / "ell-eng.tei"
ELL_ENG_PIN = "c5476f83b7955755dc161a47c91aa4d6a9053b8781c9f3ffa3ec25435676d673"
ELL_ENG_HEADING = "## Source: FreeDict ell-eng (el↔en; en→el derived as reverse index)"


def _ell_eng_blocks() -> list[list[str]]:
    """The fenced text blocks of LICENSES.md's ell-eng section, in order."""
    section = _section(LICENSES.read_text(encoding="utf-8"), ELL_ENG_HEADING)
    return [block.split("\n```", 1)[0].split("\n") for block in section.split("```text\n")[1:]]


def test_ell_eng_license_is_recorded() -> None:
    """docs/10 §9.2: CC BY-SA 3.0 from the TEI <availability>, the
    <sourceDesc> attribution, and the wordfreq section naming the table."""
    section = _section(LICENSES.read_text(encoding="utf-8"), ELL_ENG_HEADING)
    assert "- license: CC BY-SA 3.0" in section
    assert "https://creativecommons.org/licenses/by-sa/3.0/legalcode" in section
    assert "- tables: `el_en_freedict.tsv`" in section
    assert _ell_eng_blocks() == [
        ["Licensed under the Creative Commons Attribution-ShareAlike 3.0 Unported license"],
        ["Automatic creation of this bilingual dictionary by WikDict.",
         "Base data from Wiktionary.org via DBnary."],
    ]
    text = LICENSES.read_text(encoding="utf-8")
    wordfreq = text.split("## wordfreq 3.1.1", 1)[1]
    heading, body = wordfreq.split("\n", 1)
    assert "`el_en_freedict.tsv`" in heading
    body = " ".join(body.split("\n## ", 1)[0].split())
    assert ("into `el_en_freedict.tsv` (the Zipf(el) column, `round(1000 × zipf_frequency(w, "
            "'el'))`, the API form, which folds ς to σ, and the order of the en translations; "
            "docs/10 §7.3)") in body
    rows = [line for line in text.split("\n") if line.startswith("| `el_en_freedict.tsv`")]
    assert rows == ["| `el_en_freedict.tsv` | FreeDict ell-eng 2025.11.23 (WikDict, from "
                    "Wiktionary via DBnary), ordered by wordfreq data | CC BY-SA 3.0 "
                    "(dictionary); CC BY-SA 4.0 (wordfreq data) |"]


@pytest.mark.skipif(not ELL_ENG.is_file(), reason="tables/raw/ell-eng.tei absent")
def test_ell_eng_availability_and_source_text_is_verbatim() -> None:
    """The exact TEI <availability> and <sourceDesc> paragraphs (whitespace
    collapsed), recomputed from the pinned raw file (docs/10 §9.2)."""
    import xml.etree.ElementTree as ET

    if hashlib.sha256(ELL_ENG.read_bytes()).hexdigest() != ELL_ENG_PIN:
        pytest.skip("tables/raw/ell-eng.tei is not the pinned file")
    root = ET.parse(ELL_ENG).getroot()

    def paragraphs(tag: str) -> list[str]:
        element = root.find(f".//{{*}}{tag}")
        assert element is not None, tag
        return [" ".join("".join(p.itertext()).split()) for p in element.findall("{*}p")]

    assert _ell_eng_blocks() == [paragraphs("availability"), paragraphs("sourceDesc")]
    legal = root.find(".//{*}availability/{*}p/{*}ref")
    assert legal is not None
    assert legal.get("target") == "https://creativecommons.org/licenses/by-sa/3.0/legalcode"
    publisher = root.find(".//{*}publicationStmt/{*}publisher")
    assert publisher is not None and publisher.text == "Karl Bartel"
    assert "Maintainer and publisher (TEI header): Karl Bartel." in " ".join(
        _section(LICENSES.read_text(encoding="utf-8"), ELL_ENG_HEADING).split())
