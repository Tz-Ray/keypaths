"""`keypath trace` (docs/10 §8.6): one (ciphertext, key) walked back
exactly as `keypath.walk.decode` walks it, as data (trace/1) and as text.

- `trace(ciphertext, key)` returns the trace/1 object.  It first runs
  `decode`, so it fails exactly where decode fails, then walks the key
  again recording every step: per unit the keys and their ciphertext
  offset, the reading, the candidate-set size and head (all from the
  ciphertext and the tables), the key's `homophone_index`, the public
  selector, the output and the keyed choice; per word its hop chain
  (each record and the size of the list it indexes) or its tier-2 patch;
  literals verbatim.  The text it rebuilds must equal decode's.
- `render(obj)` is the text form: every value marked by where it comes
  from (the legend line), with bits per keyed choice and the key size.
- `key_bits(obj)` is that key size: Σ log₂(n) over every unit choice and
  chain `count`, plus 8 × `residualBytes` (docs/07 §10, docs/09).

No solver (docs/10 §8.1): a trace needs the key, reads only the surfaces
and hops the key names, and lists candidates in table order.  It never
compares layouts or orders alternatives.

`READING_OPTION`, `unit_choice` and `Choice` moved here from
`scripts/analysis.py` unchanged (docs/10 §8.6), so the keyed-choice rule
ships in the package; the analysis script imports them from here.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any

from keypath import mockmt, registry
from keypath.surfaces.base import Surface, is_spaced
from keypath.tables import pinned_table_paths
from keypath.walk import _join_segment_parts, _parse_route, decode

FORMAT = "trace/1"
HEAD = 4  # a unit's `head`: its first ≤ 4 candidates
LEGEND = (
    "(from the ciphertext and the tables: keys, readings, set sizes; "
    "from the key: unit lengths, #indices, hop records, literals)"
)

SurfaceKey = tuple[str, str]


# ============================================================ keyed choices
# Moved from scripts/analysis.py unchanged (docs/10 §8.6).

@dataclass(frozen=True)
class Choice:
    """One keyed choice: an index into an ordered set of size n."""

    kind: str   # "homophone" | "hop"
    where: str  # the surface's or the hop's name
    n: int
    index: int

    @property
    def bits(self) -> float:
        return math.log2(self.n)


# Surfaces whose keyed units may also leave the index out and decode to
# their reading itself (ja: the kana; zh demands the index).  There the key
# chooses among the reading's candidates AND the reading: a set of n + 1,
# the reading placed last (index n), so it is never rank 0.  A reading with
# no candidates (a kana run that is no SKK reading) has only itself: no
# choice.  (M12 final review; tests/test_analysis.py proves the decoder
# behaviour this encodes.)
# docs/10 §5, §8.6: (ja, ja_kana) is ja_romaji with another keystroke edge,
# so its keyed units have the same option (M16).
READING_OPTION: frozenset[SurfaceKey] = frozenset({("ja", "ja_romaji"), ("ja", "ja_kana")})


def unit_choice(surface: Surface, chunk: str, unit: dict[str, Any],
                selector_mode: str) -> Choice | None:
    """The keyed choice one unit records, or None if it records none."""
    reading_option = (selector_mode == "keyed"
                      and (surface.language, surface.layout) in READING_OPTION)
    if "homophone_index" in unit:
        parsed = surface.unit_candidates(chunk, selector_mode)
        n = len(parsed.candidates) + (1 if reading_option else 0)
        return Choice("homophone", surface.name, n, unit["homophone_index"])
    if reading_option:
        parsed = surface.unit_candidates(chunk, selector_mode)
        if not parsed.identity:  # the key chose the reading over its candidates
            n = len(parsed.candidates)
            return Choice("homophone", surface.name, n + 1, n)
    return None


# ================================================================== trace/1

@pinned_table_paths()
def trace(ciphertext: str, key: dict[str, Any]) -> dict[str, Any]:
    """The trace/1 object of one (ciphertext, key) (docs/10 §8.6).

    Raises whatever `decode` raises for this pair: the walk is decode's."""
    text = decode(ciphertext, key)  # validates the key and the whole walk
    joiner = " " if is_spaced(key["source_language"]) else ""
    leaked = 0      # 06 §6: characters in tier-2 patches and tier-3 literals
    residual = 0    # UTF-8 bytes of the same texts
    pos = 0
    rebuilt: list[str] = []
    segments: list[dict[str, Any]] = []
    for si, segment in enumerate(key["segments"]):
        hops, surface = _parse_route(segment, si)
        mode = segment["selector_mode"]
        start = pos
        words: list[dict[str, Any]] = []
        parts: list[tuple[str, str]] = []
        for word in segment["words"]:
            if "literal" in word:
                literal = word["literal"]["text"]
                leaked += len(literal)
                residual += len(literal.encode("utf-8"))
                words.append({"literal": literal})
                parts.append(("verbatim", literal))
                continue
            units: list[dict[str, Any]] = []
            outs: list[str] = []
            for unit in word["units"]:
                chunk = ciphertext[pos : pos + unit["len"]]
                traced_unit = _unit(surface, chunk, pos, unit, mode)
                units.append(traced_unit)
                outs.append(traced_unit["out"])
                pos += unit["len"]
            current = "".join(outs)
            translation = word.get("translation")
            if translation is not None and translation.get("tier") == 2:
                back = mockmt.translate_zh_to_en(current)
                patch = [list(span) for span in translation["patch"]]
                source = mockmt.apply_patch(back, patch)
                leaked += sum(len(span[2]) for span in patch)
                residual += sum(len(span[2].encode("utf-8")) for span in patch)
                words.append({
                    "source": source, "chain": [], "units": units,
                    "tier2": {"engine": translation["engine"], "back": back, "patch": patch},
                })
                parts.append(("verbatim", source))
                continue
            records = _records(word)
            chain: list[dict[str, Any]] = []
            for pair, record in zip(reversed(hops), reversed(records)):
                candidates = registry.HOPS[pair].edge.backward(current)
                chain.insert(0, {"lang": pair[1], "word": current,
                                 "index": record["index"], "count": len(candidates)})
                current = candidates[record["index"]]
            words.append({"source": current, "chain": chain, "units": units})
            parts.append(("word", current))
        entry: dict[str, Any] = {
            "language": surface.language,
            "layout": surface.layout,
            "selector": mode,
            "hops": [f"{a}>{b}" for a, b in hops],
            "words": words,
            "span": [start, pos],
        }
        if "hint" in segment:
            entry["hint"] = segment["hint"]
        segments.append(entry)
        rebuilt.append(_join_segment_parts(parts, joiner))
    if "".join(rebuilt) != text or pos != len(ciphertext):
        raise AssertionError(
            f"trace rebuilt {''.join(rebuilt)!r} from {pos} of {len(ciphertext)} "
            f"ciphertext characters; decode gives {text!r}"
        )
    return {
        "format": FORMAT,
        "source": key["source_language"],
        "text": text,
        "ciphertext": ciphertext,
        "leak": [leaked, len(text)],
        "residualBytes": residual,
        "segments": segments,
    }


def _unit(surface: Surface, chunk: str, at: int, unit: dict[str, Any],
          mode: str) -> dict[str, Any]:
    parsed = surface.unit_candidates(chunk, mode)
    choice = unit_choice(surface, chunk, unit, mode)
    return {
        "keys": chunk,
        "at": at,
        "reading": parsed.reading,
        "count": len(parsed.candidates),
        "head": list(parsed.candidates[:HEAD]),
        "index": unit.get("homophone_index"),
        "selected": parsed.selected,
        "out": surface.decode_unit(chunk, unit, mode),
        "choice": None if choice is None else choice.n,
    }


def _records(word: dict[str, Any]) -> list[dict[str, Any]]:
    if "translations" in word:
        return list(word["translations"])
    if "translation" in word:
        return [word["translation"]]
    return []


# ================================================================ the text

def _bits(n: int | None) -> float:
    return math.log2(n) if n else 0.0


def key_bits(obj: dict[str, Any]) -> tuple[float, float, int]:
    """(total, index bits, residual bits) of a trace/1 object: Σ log₂(n)
    over every unit `choice` and chain `count`, and 8 × `residualBytes`
    (docs/10 §8.6; docs/09's key size)."""
    index = math.fsum(
        _bits(n)
        for segment in obj["segments"]
        for word in segment["words"] if "literal" not in word
        for n in [c["count"] for c in word["chain"]] + [u["choice"] for u in word["units"]]
    )
    residual = 8 * obj["residualBytes"]
    return index + residual, index, residual


def _choice_text(unit: dict[str, Any]) -> str:
    if unit["index"] is not None:
        return f"#{unit['index']} of {unit['count']}"
    if unit["selected"] is not None:
        return f"selector {unit['selected'] + 1} of {unit['count']}"
    if unit["choice"] is not None:
        return f"kana of {unit['count']}"  # a keyed ja unit left at its kana
    return "identity"


def render(obj: dict[str, Any]) -> str:
    """The text form of a trace/1 object (docs/10 §8.6)."""
    lines = [LEGEND]
    for i, segment in enumerate(obj["segments"], 1):
        head = f"segment {i} · ({segment['language']}, {segment['layout']}) · {segment['selector']}"
        if segment["hops"]:
            head += " · hops " + " ".join(segment["hops"])
        lines.append(head)
        surface = registry.surface(segment["language"], segment["layout"])
        if surface is None:
            raise ValueError(
                f"segment {i}: no surface ({segment['language']}, {segment['layout']})")
        for j, word in enumerate(segment["words"], 1):
            if "literal" in word:
                lines.append(f"  literal: {json.dumps(word['literal'], ensure_ascii=False)}")
                continue
            lines.append(f"  word {j}: {word['source']}")
            if "tier2" in word:
                tier2 = word["tier2"]
                lines.append(f"    {tier2['engine']}: {tier2['back']} → patch → {word['source']}")
            chain = word["chain"]
            before = [word["source"]] + [step["word"] for step in chain]
            for k in reversed(range(len(chain))):  # decode order
                step = chain[k]
                lines.append(
                    f"    {segment['hops'][k]}: {step['word']} → #{step['index']} of "
                    f"{step['count']} → {before[k]} ({_bits(step['count']):.2f} bits)"
                )
            for unit in word["units"]:
                reading = unit["reading"]
                romanized = surface.romanize(reading) if surface.romanize else None
                if romanized:
                    reading += f" / {romanized}"
                lines.append(
                    f"    {unit['keys']} → {reading} → {_choice_text(unit)} → {unit['out']} "
                    f"({_bits(unit['choice']):.2f} bits)"
                )
    total, index, residual = key_bits(obj)
    lines.append(f"key bits {total:.2f} = index {index:.2f} + residual {residual}")
    return "\n".join(lines)
