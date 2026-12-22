"""The (language, layout) surface registry (docs/07 §2-§4).

Every language, surface and translation hop the cipher knows is listed
here once, in registration order; encode, decode, key validation and
analyze all resolve through these lookups, so a later layout is one new
surface module plus one line below.

- A language's default layout is its first registered surface (§3).
- A surface's route tail is fixed per (language, layout) (§2, §3).
- Each surface declares its layout-local alphabet (§4) and the tables it
  reads; each hop declares its tables (§1.5(b)).
- `SPACED` (re-exported from keypath.surfaces.base) is the one joiner
  constant (§3).
- Each layout's public keyboard picture (`keypath layouts`, §8) is its
  layout module's `INFO`; `LAYOUTS` lists them, one per registered layout.
- Every list is append-only (docs/10 §1.3): a surface's index in
  `_SURFACE_LIST` is its ordinal (kp1, the conformance kit's seeds).
  Surfaces from ordinal `STRICT_SELECTOR_ORDINAL` on (first registered in
  v2.1 or later) have their `selector_mode` checked by `validate_key`
  (docs/10 §2.1); the v2.0 surfaces keep ignoring it.

The lookups read the module-level mappings at call time, so tests may
register a surface temporarily by replacing `SURFACES` (monkeypatch).
"""
from __future__ import annotations

from types import MappingProxyType
from typing import Mapping, Sequence

from keypath.layouts import el_greek as _el_greek_layout
from keypath.layouts import en_identity as _en_identity_layout
from keypath.layouts import es_accent as _es_accent_layout
from keypath.layouts import ja_kana as _ja_kana_layout
from keypath.layouts import ja_romaji as _ja_romaji_layout
from keypath.layouts import ko_dubeolsik as _ko_dubeolsik_layout
from keypath.layouts import ru_jcuken as _ru_jcuken_layout
from keypath.layouts import vi_telex as _vi_telex_layout
from keypath.layouts import vi_vni as _vi_vni_layout
from keypath.layouts import zh_cangjie as _zh_cangjie_layout
from keypath.layouts import zh_daqian as _zh_daqian_layout
from keypath.layouts import zh_eten as _zh_eten_layout
from keypath.layouts import zh_jyutping as _zh_jyutping_layout
from keypath.layouts import zh_pinyin as _zh_pinyin_layout
from keypath.layouts import zh_quick as _zh_quick_layout
from keypath.layouts.keyboard import LayoutInfo
from keypath.surfaces import (
    el,
    el_greek,
    en,
    en_identity,
    es,
    es_accent,
    hops,
    ja,
    ja_kana,
    ja_romaji,
    ko,
    ko_dubeolsik,
    ru,
    ru_jcuken,
    vi,
    vi_telex,
    vi_vni,
    zh,
    zh_cangjie,
    zh_daqian,
    zh_eten,
    zh_jyutping,
    zh_ko_hanja,
    zh_pinyin,
    zh_quick,
)
from keypath.surfaces.base import (
    SPACED,
    EncodeOptions,
    Hop,
    Language,
    Surface,
    UnitCandidates,
    is_spaced,
)

__all__ = [
    "HOPS",
    "LANGUAGES",
    "LAYOUTS",
    "SPACED",
    "STRICT_SELECTOR_ORDINAL",
    "SURFACES",
    "EncodeOptions",
    "Hop",
    "Language",
    "LayoutInfo",
    "Surface",
    "UnitCandidates",
    "check_registry",
    "hop",
    "is_spaced",
    "language",
    "layout_info",
    "layouts_for",
    "registered_layouts",
    "split_route",
    "surface",
    "surface_ordinal",
    "surfaces_with_layout",
]

_LANGUAGE_LIST: tuple[Language, ...] = (
    zh.LANGUAGE,
    ja.LANGUAGE,
    es.LANGUAGE,
    en.LANGUAGE,
    ko.LANGUAGE,  # M9 (docs/07 §6)
    ru.LANGUAGE,  # M10 (docs/07 §7)
    vi.LANGUAGE,  # M15 (docs/10 §3.2), ordinal 6
    el.LANGUAGE,  # M17 (docs/10 §3.2), ordinal 7
)

# docs/07 §3 table order within each language: its first row is the
# default.  Later rows are appended at the end (hanja conversion (zh,
# ko_dubeolsik) after (ko, ko_dubeolsik), then (ru, ru_jcuken), then
# docs/10 §1.3's appends), so zh's rows stay in registration order
# (zh_daqian, zh_pinyin, ko_dubeolsik, zh_cangjie, zh_quick, zh_eten,
# zh_jyutping) and ja's (ja_romaji, ja_kana), while the layouts listing and
# the demo's embedded lists only ever gain entries at the end.  A new
# language is appended with its first surface, which is its default layout
# (vi: vi_telex; el: el_greek).  M16 appends, in docs/10 §1.3's order, (zh,
# zh_eten), then (zh, zh_jyutping), then (ja, ja_kana); M17 (el, el_greek).
_SURFACE_LIST: tuple[Surface, ...] = (
    zh_daqian.SURFACE,
    zh_pinyin.SURFACE,  # M8 (docs/07 §5)
    ja_romaji.SURFACE,
    es_accent.SURFACE,
    en_identity.SURFACE,
    ko_dubeolsik.SURFACE,  # M9 (docs/07 §6)
    zh_ko_hanja.SURFACE,  # M9 hanja conversion (docs/07 §6)
    ru_jcuken.SURFACE,  # M10 (docs/07 §7)
    zh_cangjie.SURFACE,  # M13 (docs/10 §4.1), ordinal 8
    zh_quick.SURFACE,  # M13 (docs/10 §4.2), ordinal 9
    vi_telex.SURFACE,  # M15 (docs/10 §6), ordinal 10: vi's default layout
    vi_vni.SURFACE,  # M15 stretch (docs/10 §6), ordinal 11
    zh_eten.SURFACE,  # M16 (docs/10 §4.3), ordinal 12
    zh_jyutping.SURFACE,  # M16 (docs/10 §4.4), ordinal 13
    ja_kana.SURFACE,  # M16 (docs/10 §5), ordinal 14
    el_greek.SURFACE,  # M17 (docs/10 §7.1), ordinal 15: el's default layout
)

# docs/10 §1.5 (Amendment A): the one layout whose alphabet may hold a
# backslash (JIS kana's む).
BACKSLASH_LAYOUT = "ja_kana"

# docs/10 §2.1: surfaces at this ordinal and later (first registered in
# v2.1 or later) reject a key whose selector_mode is not one of theirs;
# ordinals 0-7 (v2.0) keep ignoring the mode on a keyed-only surface.
STRICT_SELECTOR_ORDINAL = 8

# One per registered layout, in the order surfaces first use them.
_LAYOUT_LIST: tuple[LayoutInfo, ...] = (
    _zh_daqian_layout.INFO,
    _zh_pinyin_layout.INFO,
    _ja_romaji_layout.INFO,
    _es_accent_layout.INFO,
    _en_identity_layout.INFO,
    _ko_dubeolsik_layout.INFO,
    _ru_jcuken_layout.INFO,
    _zh_cangjie_layout.INFO,  # M13
    _zh_quick_layout.INFO,  # M13
    _vi_telex_layout.INFO,  # M15
    _vi_vni_layout.INFO,  # M15 stretch
    _zh_eten_layout.INFO,  # M16
    _zh_jyutping_layout.INFO,  # M16
    _ja_kana_layout.INFO,  # M16
    _el_greek_layout.INFO,  # M17
)

LANGUAGES: Mapping[str, Language] = MappingProxyType(
    {lang.code: lang for lang in _LANGUAGE_LIST}
)
SURFACES: Mapping[tuple[str, str], Surface] = MappingProxyType(
    {(s.language, s.layout): s for s in _SURFACE_LIST}
)
HOPS: Mapping[tuple[str, str], Hop] = MappingProxyType(
    {(h.source, h.target): h for h in hops.HOPS}
)
LAYOUTS: Mapping[str, LayoutInfo] = MappingProxyType(
    {info.id: info for info in _LAYOUT_LIST}
)

HOP_PREFIX = "translate:"


def language(code: object) -> Language | None:
    return LANGUAGES.get(code) if isinstance(code, str) else None


def surface(language_code: object, layout: object) -> Surface | None:
    if not isinstance(language_code, str) or not isinstance(layout, str):
        return None
    return SURFACES.get((language_code, layout))


def surface_ordinal(language_code: object, layout: object) -> int | None:
    """The surface's index in registration order (docs/10 §1.3), or None
    for an unregistered pair."""
    if surface(language_code, layout) is None:
        return None
    return list(SURFACES).index((language_code, layout))


def hop(source: str, target: str) -> Hop | None:
    return HOPS.get((source, target))


def layouts_for(language_code: str) -> tuple[str, ...]:
    """The layouts registered for a language, default first."""
    return tuple(layout for (lang, layout) in SURFACES if lang == language_code)


def registered_layouts() -> tuple[str, ...]:
    """Every layout some surface is typed on, in first-registration order."""
    return tuple(dict.fromkeys(layout for (_lang, layout) in SURFACES))


def layout_info(layout: str) -> LayoutInfo | None:
    """The layout's keyboard picture record (docs/07 §8), if registered."""
    return LAYOUTS.get(layout)


def surfaces_with_layout(layout: str) -> tuple[Surface, ...]:
    """Every surface typed on `layout` (several languages may share one)."""
    return tuple(s for (_lang, lay), s in SURFACES.items() if lay == layout)


def split_route(route: Sequence[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(leading translate:* steps, the surface tail)."""
    i = 0
    while i < len(route) and route[i].startswith(HOP_PREFIX):
        i += 1
    return tuple(route[:i]), tuple(route[i:])


def check_registry() -> None:
    """Internal consistency; raises AssertionError naming the problem."""
    for (lang, layout), surf in SURFACES.items():
        assert (surf.language, surf.layout) == (lang, layout), (lang, layout)
        assert lang in LANGUAGES, f"surface {surf.name}: unregistered language"
        assert surf.route_tail and not any(
            step.startswith(HOP_PREFIX) for step in surf.route_tail
        ), f"surface {surf.name}: bad route tail {surf.route_tail}"
        # docs/10 §1.5 (Amendment A, M16): no space in any alphabet; a
        # backslash only in ja_kana's (む)
        assert surf.alphabet and " " not in surf.alphabet, surf.name
        assert "\\" not in surf.alphabet or surf.layout == BACKSLASH_LAYOUT, (
            f"surface {surf.name}: backslash in the alphabet (only {BACKSLASH_LAYOUT} may have it)"
        )
        assert "keyed" in surf.selector_modes, surf.name
    for code, lang in LANGUAGES.items():
        assert lang.code == code
        layouts = layouts_for(code)
        assert layouts and layouts[0] == lang.default_layout, (
            f"language {code}: default layout {lang.default_layout!r} is not its "
            f"first registered surface ({layouts})"
        )
    assert tuple(LAYOUTS) == registered_layouts(), (
        f"LAYOUTS {tuple(LAYOUTS)} must list exactly the surfaces' layouts, "
        f"in order: {registered_layouts()}"
    )
    for layout_id, info in LAYOUTS.items():
        assert info.id == layout_id, (info.id, layout_id)
    for (a, b), h in HOPS.items():
        assert (h.source, h.target) == (a, b)
        assert a in LANGUAGES and b in LANGUAGES, h.name
        assert h.edge.name == h.name, (h.edge.name, h.name)


check_registry()
