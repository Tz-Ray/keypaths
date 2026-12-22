"""keypath analyze: candidate-set sizes and ambiguity stats for puzzle
setting (docs/06 §10 M5).

With a ciphertext, each unit is parsed by its surface's `unit_candidates`
(the same function `lookup` uses, docs/07 §3/§8) and the public
candidate-set size reported — the honest measure of how much ambiguity a
solver faces without the key.  A unit that does not parse, or whose
reading has no candidates, is reported as an error for that unit: its
count is None and it is excluded from `forced_units` and the keyspace
(never counted as a candidate set of size 1).  So is a unit whose key
entry gives a `homophone_index` its parse cannot take — a reading with no
candidate set (a kana-identity unit, an identity surface), a public inline
selector, or an index out of range — since decode rejects it.  Key-only
mode reports structure and leakage counts.

On a shape layer (Cangjie, Quick: route tail `shape:…`) every well-formed
unit whose code contains `x` (難, the difficult-character key) is flagged
(docs/10 §8.2): those are the codes that differ most across Cangjie
generations, so a setter can see where a solver's own chart may disagree.
The flag reads the unit's own code, its keystrokes (on Quick the Quick
code), so it follows from the ciphertext alone.
"""
from __future__ import annotations

import math
from typing import Any

from keypath import registry
from keypath.errors import DecodeError, KeypathError, KeyValidationError, LayoutError
from keypath.keyspec import patch_chars
from keypath.layouts.zh_cangjie import DIFFICULT_KEY
from keypath.tables import pinned_table_paths
from keypath.walk import decode


# docs/10 §8.2: the route-tail step kind of a shape layer, and the key whose
# codes analyze flags there.
SHAPE_STEP_PREFIX = "shape:"
FLAGGED_KEY = DIFFICULT_KEY


def _is_length(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _unit_candidates(
    ciphertext: str, pos: int, unit: dict[str, Any], segment: dict[str, Any]
) -> int:
    """Public candidate-set size for the unit at `pos`; raises KeypathError
    if it does not parse, has no candidates, or the key's homophone_index
    cannot select one of them."""
    length = unit.get("len", 0)
    surface = registry.surface(segment.get("language"), segment.get("layout"))
    if surface is None:
        raise KeyValidationError(
            f"no surface registered for ({segment.get('language')}, "
            f"{segment.get('layout')})"
        )
    if not _is_length(length):
        raise KeyValidationError(f"unit len {length!r} is not a positive integer")
    if pos + length > len(ciphertext):
        raise DecodeError("ciphertext ends mid-unit")
    chunk = ciphertext[pos : pos + length]
    parsed = surface.unit_candidates(chunk, segment.get("selector_mode", "keyed"))
    index = unit.get("homophone_index")
    if index is not None:
        if parsed.identity:
            raise LayoutError(
                f"unit {chunk!r}: the key gives homophone_index {index!r}, but the "
                f"reading {parsed.reading!r} has no candidates to select from"
            )
        if parsed.selected is not None:
            raise LayoutError(
                f"unit {chunk!r}: an inline unit is selected by its public digit "
                f"and carries no homophone_index (the key gives {index!r})"
            )
        if not (isinstance(index, int) and not isinstance(index, bool)
                and 0 <= index < len(parsed.candidates)):
            raise LayoutError(
                f"unit {chunk!r}: homophone_index {index!r} out of range for "
                f"{parsed.reading!r} ({len(parsed.candidates)} candidates)"
            )
    return parsed.public_size


@pinned_table_paths()
def analyze(key: dict[str, Any], ciphertext: str | None = None) -> dict[str, Any]:
    report: dict[str, Any] = {
        "keypath": key.get("keypath"),
        "source_language": key.get("source_language"),
        "segments": [],
    }
    leaked_chars = 0
    pos = 0
    for segment in key.get("segments", []):
        seg_report: dict[str, Any] = {
            "language": segment.get("language"),
            "layout": segment.get("layout"),
            "route": segment.get("route"),
            "selector_mode": segment.get("selector_mode"),
            "hint": segment.get("hint"),
            "words": len(segment.get("words", [])),
            "units": 0,
            "literal_chars": 0,
            "translated_words": 0,
        }
        candidate_counts: list[int | None] = []
        unit_errors: list[dict[str, Any]] = []
        x_codes: list[dict[str, Any]] = []
        surface = registry.surface(segment.get("language"), segment.get("layout"))
        shape_layer = surface is not None and surface.route_tail[0].startswith(
            SHAPE_STEP_PREFIX)
        for word in segment.get("words", []):
            if "literal" in word:
                seg_report["literal_chars"] += len(word["literal"].get("text", ""))
                leaked_chars += len(word["literal"].get("text", ""))
                continue
            if "translation" in word or "translations" in word:
                seg_report["translated_words"] += 1
                translation = word.get("translation")
                if isinstance(translation, dict) and translation.get("tier") == 2:
                    leaked_chars += patch_chars(translation)
            for unit in word.get("units", []):
                seg_report["units"] += 1
                if ciphertext is not None:
                    length = unit.get("len", 0)
                    step = length if _is_length(length) else 0
                    try:
                        candidate_counts.append(
                            _unit_candidates(ciphertext, pos, unit, segment)
                        )
                        chunk = ciphertext[pos : pos + step]
                        if shape_layer and FLAGGED_KEY in chunk:
                            x_codes.append({"unit": len(candidate_counts) - 1, "chunk": chunk})
                    except KeypathError as exc:
                        candidate_counts.append(None)
                        unit_errors.append({
                            "unit": len(candidate_counts) - 1,
                            "chunk": ciphertext[pos : pos + step],
                            "error": str(exc),
                        })
                    pos += step
        if ciphertext is not None:
            seg_report["unit_candidate_counts"] = candidate_counts
            counted = [c for c in candidate_counts if c is not None]
            seg_report["keyspace_log10"] = (
                round(sum(math.log10(c) for c in counted), 2) if counted else 0.0
            )
            seg_report["forced_units"] = sum(1 for c in counted if c == 1)
            seg_report["unit_errors"] = unit_errors
            seg_report["x_codes"] = x_codes
        report["segments"].append(seg_report)

    report["leaked_chars"] = leaked_chars
    if ciphertext is not None:
        try:
            # decode's output is the normalized text the key was minted from
            # (normalizing it again can shorten it: en normalizes Ϊ́ to 2
            # chars, and those 2 to 1), and encode's leakage divides
            # by that length (keyspec.compute_leakage).
            plaintext = decode(ciphertext, key)
            report["plaintext_chars"] = len(plaintext)
            report["leakage"] = (
                leaked_chars / len(plaintext) if plaintext else 0.0
            )
        except KeypathError as exc:
            report["decode_error"] = str(exc)
        total_logs = [
            s.get("keyspace_log10", 0.0) for s in report["segments"]
        ]
        report["total_keyspace_log10"] = round(sum(total_logs), 2)
    return report


def render(report: dict[str, Any]) -> str:
    lines = [
        f"keypath {report.get('keypath')} · source language: "
        f"{report.get('source_language')}",
    ]
    for i, seg in enumerate(report["segments"]):
        lines.append(
            f"segment {i}: {seg['language']}/{seg['layout']} "
            f"selector={seg['selector_mode']} words={seg['words']} "
            f"units={seg['units']} literal_chars={seg['literal_chars']} "
            f"translated={seg['translated_words']}"
        )
        if seg.get("hint"):
            lines.append(f"  hint: {seg['hint']}")
        lines.append(f"  route: {' -> '.join(seg['route'])}")
        counts = seg.get("unit_candidate_counts")
        if counts is not None:
            shown = ["error" if c is None else c for c in counts]
            lines.append(
                f"  candidate set sizes: {shown} "
                f"(forced: {seg['forced_units']}, "
                f"keyspace ~10^{seg['keyspace_log10']})"
            )
        for err in seg.get("unit_errors", []):
            lines.append(
                f"  unit {err['unit']} {err['chunk']!r}: error: {err['error']}"
            )
        for flagged in seg.get("x_codes", []):
            lines.append(
                f"  unit {flagged['unit']} {flagged['chunk']!r}: code contains "
                f"{FLAGGED_KEY} (難), the kind of code that differs most across "
                "Cangjie generations"
            )
    if "total_keyspace_log10" in report:
        lines.append(
            f"total homophone keyspace ~10^{report['total_keyspace_log10']}"
        )
    lines.append(f"leaked chars (tier 2/3): {report['leaked_chars']}")
    if "leakage" in report:
        lines.append(
            f"leakage: {report['leakage']:.3f} "
            f"({report['leaked_chars']}/{report['plaintext_chars']} chars)"
        )
    if "decode_error" in report:
        lines.append(f"decode error: {report['decode_error']}")
    return "\n".join(lines)
