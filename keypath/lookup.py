"""The hunter's toolkit (docs/07 §8, docs/10 §8): `keypath layouts`,
`keypath lookup` and `keypath type`.

dCode-style helpers for the *mechanical* steps of a hand solve, and still
no solver: each answers a question about one hypothesis on a layout the
human already chose (docs/10 §8.1).  None searches splits, routes, layouts
or coherence, and lookup never reports which layouts accept a chunk, so
layout recognition (06 §4.1, 03 §2) stays a human gate.

- `describe_layouts` / `render_layouts`: every registered layout's pinned
  keyboard map (the picture a hint would point at), from the registry.
- `compare_layouts` / `render_comparison` (docs/10 §8.4): two layouts the
  human named, key by key: what each key alone means on each (the
  layouts' `legends`), in US key order, marking the keys whose legends
  differ.  It compares exactly the two it is given, never searches others.
- `lookup` / `render`: for each chunk and each surface typed on the
  layout, whether the chunk is a well-formed unit (else the violated
  rule), its reading (plus the surface's `romanize` rendering of it, if
  any: zh shows bopomofo / numbered pinyin, e.g. `ㄋㄧˇ / ni3`), the
  candidate-set size and the first N candidates as
  `rank:candidate`, where rank is the `homophone_index` a key would carry.
  The parse is the surface's `unit_candidates`, the very function
  `analyze` uses, so given the same selector mode the two agree.  A lone
  chunk implies its mode (ja: a trailing digit 1-9 is inline, else keyed);
  a digitless unit of an inline ja segment is a kana-identity unit, which
  only the segment's mode reveals, so `selector_mode` (CLI
  `--selector-mode`) lets the caller state it.
- `type_text` / `render_typed` (docs/10 §8.3): the forward question, "what
  would I type for this text on this keyboard?".  For each surface typed
  on the layout, that surface's own native encoder (the one `encode` runs
  for a hop-free segment) over the text normalized for its language, in
  keyed mode: every unit with its keys, `homophone_index` and candidate
  count, and every tier-3 literal, in order.  It never searches layouts
  or splits: the word split is the encoder's own (zh: greedy or lattice).

Like `keypath.analyze`, each command is a pure function returning plain
data plus a renderer.  Argument problems raise `UsageError` (a ValueError)
before any table is read, so a caller can tell them from table errors.
"""
from __future__ import annotations

import json
from typing import Any, Sequence

from keypath import registry
from keypath.errors import EncodeError, KeypathError, TableMismatchError
from keypath.layouts.keyboard import (
    US_KEY_ORDER,
    LayoutInfo,
    describe_alphabet,
    display_width,
    pad,
)
from keypath.normalize import normalize
from keypath.surfaces.base import EncodeOptions, Surface
from keypath.tables import pinned_table_paths

DEFAULT_TOP = 10
SELECTOR_MODES = ("keyed", "inline")
ZH_SEGMENTATIONS = ("greedy", "lattice")   # `type --zh-segmentation`, as encode's
INLINE_DIGITS = "123456789"   # 06 §4.2: a public selector picks candidate 1-9
_GLOSSES_SHOWN = 3            # render: glosses per candidate before "+n more"


class UsageError(ValueError):
    """A bad argument (unknown layout, no such surface, bad --top or
    selector mode): the CLI's exit-2 usage error.  Raised before any table
    is read, so any other ValueError comes from the data, not the caller."""


# ================================================================ layouts

def describe_layouts(layout: str | None = None) -> list[dict[str, Any]]:
    """Every registered layout (or just `layout`) in registration order:
    id, title, the surfaces typed on it, its §4 alphabet and its keyboard
    map lines.  Raises UsageError for an unregistered layout."""
    known = registry.registered_layouts()
    if layout is not None and layout not in known:
        raise UsageError(
            f"unknown layout {layout!r}; registered layouts: {', '.join(known)}"
        )
    out: list[dict[str, Any]] = []
    for layout_id in known if layout is None else (layout,):
        surfaces = registry.surfaces_with_layout(layout_id)
        info = registry.layout_info(layout_id)
        alphabet: set[str] = set()
        for surf in surfaces:
            alphabet |= surf.alphabet
        out.append({
            "layout": layout_id,
            "title": info.title if info is not None else "",
            "surfaces": [surf.name for surf in surfaces],
            "alphabet": describe_alphabet(alphabet),
            "map": _keyboard_map(info) if info is not None else [],
        })
    return out


def _keyboard_map(info: LayoutInfo) -> list[str]:
    """A layout's picture; a table error (its table missing from an older
    table set) costs only this picture, never the whole listing."""
    try:
        return info.keyboard_map()
    except TableMismatchError as exc:
        return [f"(keyboard map unavailable: {exc})"]


def render_layouts(entries: Sequence[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for entry in entries:
        lines = [
            f"{entry['layout']}: {entry['title']}" if entry["title"] else entry["layout"],
            f"  surfaces: {', '.join(entry['surfaces'])}",
            f"  alphabet: {entry['alphabet']}",
        ]
        if entry["map"]:
            lines.extend("  " + line for line in entry["map"])
        else:
            lines.append("  (no keyboard map registered for this layout)")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


# ====================================================== layouts A B (§8.4)

MISSING_LEGEND = "·"   # a key the layout lacks (docs/10 §8.4)


def compare_layouts(first: str, second: str) -> dict[str, Any]:
    """`keypath layouts A B` (docs/10 §8.4): for every key in the union of
    the two layouts' legends (= their alphabets), in `US_KEY_ORDER`, what
    the key alone means on each (None where the layout lacks it) and
    whether the two differ (a key one layout lacks differs).  Raises
    UsageError for an unregistered layout, before any table is read."""
    known = registry.registered_layouts()
    for name in (first, second):
        if name not in known:
            raise UsageError(
                f"unknown layout {name!r}; registered layouts: {', '.join(known)}"
            )
    legends: list[dict[str, str]] = []
    for name in (first, second):
        info = registry.layout_info(name)
        assert info is not None  # check_registry: every layout has its INFO
        legends.append(dict(info.legends))
    a, b = legends
    union = set(a) | set(b)
    off_grid = sorted(union - set(US_KEY_ORDER))
    if off_grid:
        raise ValueError(f"legend keys not on the US keyboard: {off_grid}")
    rows = [
        {"key": key, "legends": [a.get(key), b.get(key)], "differs": a.get(key) != b.get(key)}
        for key in US_KEY_ORDER if key in union
    ]
    return {
        "layouts": [first, second],
        "rows": rows,
        "differ": sum(1 for row in rows if row["differs"]),
        "keys": len(rows),
    }


def render_comparison(report: dict[str, Any]) -> str:
    """docs/10 §8.4's lines: `key  legendA  legendB` per key (`·` where a
    layout lacks it; legendA padded to its column's display width, so the
    B column lines up), a trailing ` *` where the legends differ, then
    `N of M keys differ`."""
    shown = [[MISSING_LEGEND if legend is None else legend for legend in row["legends"]]
             for row in report["rows"]]
    width = max((display_width(a) for a, _b in shown), default=0)
    lines = [
        f"{row['key']}  {pad(a, width)}  {b}" + (" *" if row["differs"] else "")
        for row, (a, b) in zip(report["rows"], shown)
    ]
    lines.append(f"{report['differ']} of {report['keys']} keys differ")
    return "\n".join(lines)


# ================================================================= lookup

def lookup_surfaces(layout: str, language: str | None = None) -> tuple[Surface, ...]:
    """The surfaces typed on `layout`, narrowed to `language`.  Raises
    UsageError when there are none (a usage error, not an answer)."""
    surfaces = registry.surfaces_with_layout(layout)
    if not surfaces:
        raise UsageError(
            f"unknown layout {layout!r}; registered layouts: "
            f"{', '.join(registry.registered_layouts())}"
        )
    if language is None:
        return surfaces
    narrowed = tuple(s for s in surfaces if s.language == language)
    if not narrowed:
        raise UsageError(
            f"no surface ({language}, {layout}) is registered; surfaces on "
            f"{layout}: {', '.join(s.name for s in surfaces)}"
        )
    return narrowed


def chunk_selector_mode(surface: Surface, chunk: str) -> str:
    """The selector mode a lone chunk implies (§8): on a surface with an
    inline mode, a chunk ending in 1-9 is an inline unit; otherwise keyed."""
    if "inline" in surface.selector_modes and chunk[-1:] and chunk[-1] in INLINE_DIGITS:
        return "inline"
    return "keyed"


def _candidate(
    surface: Surface, rank: int, candidate: str, reading: str, gloss: bool
) -> dict[str, Any]:
    item: dict[str, Any] = {"rank": rank, "candidate": candidate}
    if gloss and surface.gloss is not None:
        item["gloss"] = list(surface.gloss(candidate, reading))
    return item


def lookup_unit(
    surface: Surface,
    chunk: str,
    *,
    top: int = DEFAULT_TOP,
    gloss: bool = False,
    selector_mode: str | None = None,
) -> dict[str, Any]:
    """One chunk on one surface.  `selector_mode` None infers it from the
    chunk (`chunk_selector_mode`); analyze-style callers may pass the
    segment's mode.  A TableMismatchError (e.g. the layout's table is not
    under this tables root) propagates: the chunk is not malformed."""
    mode = chunk_selector_mode(surface, chunk) if selector_mode is None else selector_mode
    entry: dict[str, Any] = {
        "surface": surface.name,
        "language": surface.language,
        "layout": surface.layout,
        "chunk": chunk,
        "selector_mode": mode,
        "well_formed": False,
        "error": None,
        "reading": None,
        "romanized": None,
        "size": None,
        "public_size": None,
        "identity": False,
        "selected": None,
        "selected_candidate": None,
        "candidates": [],
    }
    if gloss:
        entry["gloss_source"] = surface.gloss is not None
    try:
        parsed = surface.unit_candidates(chunk, mode)
    except TableMismatchError:
        raise  # the table is missing or unreadable: not a malformed chunk
    except KeypathError as exc:
        entry["error"] = str(exc)
        return entry
    entry.update({
        "well_formed": True,
        "reading": parsed.reading,
        "romanized": surface.romanize(parsed.reading) if surface.romanize else None,
        "size": len(parsed.candidates),
        "public_size": parsed.public_size,
        "identity": parsed.identity,
        "selected": parsed.selected,
        "candidates": [
            _candidate(surface, rank, c, parsed.reading, gloss)
            for rank, c in enumerate(parsed.candidates[:top])
        ],
    })
    if parsed.selected is not None:
        entry["selected_candidate"] = _candidate(
            surface, parsed.selected, parsed.candidates[parsed.selected], parsed.reading, gloss
        )
    return entry


@pinned_table_paths()
def lookup(
    chunks: Sequence[str],
    layout: str,
    *,
    language: str | None = None,
    top: int = DEFAULT_TOP,
    gloss: bool = False,
    selector_mode: str | None = None,
) -> dict[str, Any]:
    """`keypath lookup`: each chunk on each surface typed on `layout`
    (narrowed by `language`).  `selector_mode` None infers each chunk's mode;
    "keyed"/"inline" reads every chunk in that mode (every looked-up surface
    must support it).  Raises UsageError on a usage error (unknown layout,
    no such surface, negative `top`, unknown or unsupported selector
    mode), before any table is read."""
    if isinstance(top, bool) or not isinstance(top, int) or top < 0:
        raise UsageError(f"--top must be a non-negative integer, got {top!r}")
    surfaces = lookup_surfaces(layout, language)
    if selector_mode is not None:
        if selector_mode not in SELECTOR_MODES:
            raise UsageError(
                f"unknown selector mode {selector_mode!r} (one of: {', '.join(SELECTOR_MODES)})"
            )
        lacking = [s.name for s in surfaces if selector_mode not in s.selector_modes]
        if lacking:
            raise UsageError(
                f"{selector_mode} selector mode is not available on "
                f"{', '.join(lacking)}"
            )
    return {
        "layout": layout,
        "language": language,
        "top": top,
        "gloss": gloss,
        "chunks": [
            {
                "chunk": chunk,
                "surfaces": [
                    lookup_unit(s, chunk, top=top, gloss=gloss, selector_mode=selector_mode)
                    for s in surfaces
                ],
            }
            for chunk in chunks
        ],
    }


def all_well_formed(report: dict[str, Any]) -> bool:
    """Every chunk is a well-formed unit on at least one looked-up surface."""
    return all(
        any(entry["well_formed"] for entry in chunk["surfaces"])
        for chunk in report["chunks"]
    )


def _gloss_text(glosses: Sequence[str]) -> str:
    shown = "; ".join(glosses[:_GLOSSES_SHOWN])
    more = len(glosses) - _GLOSSES_SHOWN
    return f"{shown} (+{more} more)" if more > 0 else shown


def _item(item: dict[str, Any], selected: int | None) -> str:
    mark = "*" if item["rank"] == selected else ""
    return f"{mark}{item['rank']}:{item['candidate']}"


def _render_entry(entry: dict[str, Any], report: dict[str, Any]) -> list[str]:
    head = f"{entry['chunk']} · {entry['surface']} · well-formed: "
    if not entry["well_formed"]:
        return [head + "no", f"  violated rule: {entry['error']}"]
    selected = entry["selected"]
    if selected is not None:
        head += f"yes · inline selector {selected + 1}"
    else:
        head += "yes"
    reading = entry["reading"]
    if entry.get("romanized"):
        reading += f" / {entry['romanized']}"
    lines = [head, f"  reading: {reading}"]
    size = f"  candidates: {entry['size']}"
    if selected is not None:
        size += f" (public: 1 — the inline digit selects rank {selected})"
    elif entry["identity"]:
        size += " (identity: the unit is its reading; a key carries no homophone_index)"
    lines.append(size)
    items = entry["candidates"]
    hidden = entry["size"] - len(items)
    more = f"(+{hidden} more)" if hidden > 0 else ""
    glossed = bool(report["gloss"] and entry.get("gloss_source"))
    if report["gloss"] and not glossed:
        lines.append("  (no gloss dictionary for this surface)")
    if glossed:
        for item in items:
            lines.append(f"  {_item(item, selected)}  {_gloss_text(item['gloss']) or '—'}")
        if more:
            lines.append(f"  {more}")
    elif items or more:
        parts = [" ".join(_item(item, selected) for item in items), more]
        lines.append("  " + "  ".join(p for p in parts if p))
    if selected is not None:
        chosen = entry["selected_candidate"]
        line = f"  selected: {chosen['rank']}:{chosen['candidate']}"
        if "gloss" in chosen:
            line += f"  {_gloss_text(chosen['gloss']) or '—'}"
        lines.append(line)
    return lines


def render(report: dict[str, Any]) -> str:
    blocks: list[str] = []
    for chunk in report["chunks"]:
        for entry in chunk["surfaces"]:
            blocks.append("\n".join(_render_entry(entry, report)))
    return "\n\n".join(blocks)


# =================================================================== type

@pinned_table_paths()
def type_text(
    text: str,
    layout: str,
    *,
    language: str | None = None,
    zh_segmentation: str = "greedy",
) -> dict[str, Any]:
    """`keypath type` (docs/10 §8.3): `text` on each surface typed on
    `layout` (narrowed to `language`), by that surface's own native encoder
    in keyed mode (`type_on_surface`).  Raises UsageError (unknown layout,
    no such surface, unknown segmentation) before any table is read, and
    EncodeError for text that is not valid Unicode."""
    if zh_segmentation not in ZH_SEGMENTATIONS:
        raise UsageError(
            f"unknown zh segmentation {zh_segmentation!r} (one of: "
            f"{', '.join(ZH_SEGMENTATIONS)})"
        )
    surfaces = lookup_surfaces(layout, language)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise EncodeError(f"text is not valid Unicode: {exc}") from None
    return {
        "layout": layout,
        "language": language,
        "zh_segmentation": zh_segmentation,
        "surfaces": [
            type_on_surface(s, text, zh_segmentation=zh_segmentation) for s in surfaces
        ],
    }


def type_on_surface(
    surface: Surface, text: str, *, zh_segmentation: str = "greedy"
) -> dict[str, Any]:
    """The items `surface.encode_native` outputs for `normalize(text, its
    language)` in keyed mode — exactly the words `encode` records for a
    hop-free segment on this surface — in order:

    - a unit: {"text", "keys", "index", "size"}: the text the unit decodes
      to, its keystrokes, its `homophone_index` (None for a unit without
      one) and, when it has one, its candidate count (`unit_candidates`,
      the parse lookup and analyze share; else None);
    - a tier-3 literal: {"literal": text}.

    Implicit joiner spaces (spaced languages) are not items, as in a key."""
    normalized = normalize(text, surface.language)
    words, cipher_parts = surface.encode_native(
        normalized, EncodeOptions(selector_mode="keyed", zh_segmentation=zh_segmentation)
    )
    parts = iter(cipher_parts)
    items: list[dict[str, Any]] = []
    for word in words:
        if "literal" in word:
            items.append({"literal": word["literal"]["text"]})
            continue
        keys = next(parts)
        pos = 0
        for unit in word["units"]:
            chunk = keys[pos : pos + unit["len"]]
            pos += unit["len"]
            index = unit.get("homophone_index")
            items.append({
                "text": surface.decode_unit(chunk, unit, "keyed"),
                "keys": chunk,
                "index": index,
                "size": None if index is None
                else len(surface.unit_candidates(chunk, "keyed").candidates),
            })
    return {
        "surface": surface.name,
        "language": surface.language,
        "layout": surface.layout,
        "text": normalized,
        "items": items,
    }


def render_typed(report: dict[str, Any]) -> str:
    """docs/10 §8.3's lines: per surface a header `(language, layout)`, then
    `{unit text} {keys} {index}/{size}` per unit (`… -` for a unit without
    an index) and `(literal: {JSON string})` per tier-3 literal."""
    lines: list[str] = []
    for block in report["surfaces"]:
        lines.append(block["surface"])
        for item in block["items"]:
            if "literal" in item:
                lines.append(f"(literal: {json.dumps(item['literal'], ensure_ascii=False)})")
            elif item["index"] is None:
                lines.append(f"{item['text']} {item['keys']} -")
            else:
                lines.append(f"{item['text']} {item['keys']} {item['index']}/{item['size']}")
    return "\n".join(lines)
