"""Seeded fuzz (docs/10 §9.5, stdlib only).

**fuzz-gen/1.**  `fuzz_case` is §9.5's generator transcribed statement for
statement: a case is a function of the seed, this version, the registry
lists and the tables.  The procedure is versioned, so any change to it is
fuzz-gen/2.  `test_fuzz_gen_1_is_pinned_under_the_v2_registry` enforces
that: under the v2.0 registry lists it must reproduce the pinned cases.
A case passes when `encode(text, src, segments=segs)` returns (any
exception is a failure) and `decode(ciphertext, loads_key(dumps_key(key)))`
equals the normalized text, and (from M14) the trace/1 `text` of the same
pair equals it too and `unpack(pack(key))` equals the key (kp1, compared
as `dumps_key` text, so field order counts).  CI runs seeds 0-1999.
`KEYPATH_FUZZ_CASES=N` also runs seeds 10,000 … 10,000+N−1.  A failure
prints its seed, the case, and the version, registry lists and tables
that produced it.

**Tamper fuzz** (seed 777, 5,000 attempts): pick a challenge key or a
frozen-corpus key, then change it in one of three ways:

- set a random JSON path to one of §9.5's values (60%);
- delete a random path (20%);
- shift a random integer by +1, −1 or +2 (20%).

There is also a 20% chance of flipping one ciphertext character.  Only
`KeypathError` subclasses may escape `decode`.  The outcome counts are
informative (§9.5) and are never asserted.

**kp1 mutation fuzz** (M14): 10,000 mutations with
`random.Random(20260927)` of the six challenge kp1 strings (docs/10 §2.2)
in challenge order, case n mutating string n mod 6 by substituting a
base64url character, deleting one, or swapping two neighbours: every
effective mutation is refused with `KeyValidationError` (0 accepted), and
so is every single-bit flip of challenge-01's 23 decoded bytes.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from keypath import keycodec, registry, walk
from keypath.errors import EncodeError, KeypathError, KeyValidationError
from keypath.keyspec import dumps_key, loads_key
from keypath.normalize import normalize
from keypath.registry import SPACED
from keypath.tables import tables_dir, tables_sha256
from keypath.trace import trace
from keypath.walk import decode, encode
from v2_snapshot import V2_CHALLENGES, V2_HOPS, V2_LANGUAGES, V2_SURFACES

ROOT = Path(__file__).resolve().parent.parent

FUZZ_GEN = "fuzz-gen/1"
CI_SEEDS = range(2_000)
DEEP_FIRST_SEED = 10_000
CASES_ENV = "KEYPATH_FUZZ_CASES"


# ================================================================ fuzz-gen/1
# §9.5's code, unchanged in behaviour.  Changes from the printed text: it
# is wrapped in functions, VOCAB and REACH are computed once per run, and
# the file is read in a `with` block.

@lru_cache(maxsize=None)
def _vocab(root: str) -> dict[str, list[str]]:
    """VOCAB, keyed by the tables root it was read from."""

    def data_rows(name: str) -> list[str]:
        with open(Path(root) / name, encoding="utf-8") as handle:
            return [l.rstrip("\n") for l in handle if not l.startswith("#")]  # noqa: E741

    return {
        "zh": [l.split("\t")[0] for l in data_rows("zh_phrases.tsv")][:20000:7],  # noqa: E741
        "ja": [w for w in [l.split("\t")[1].split("/")[0] for l in data_rows("ja_skk.tsv")][:40000:13] if w]  # noqa: E501, E741
              + ["ひらがな", "です", "カタカナ", "ねこ"],
        "en": "the cat sleeps on a warm mat while dogs run and children laugh water fire moon sun king queen love book city".split(),  # noqa: E501
        "es": "el gato duerme niño pingüino canta corazón agua año señor café".split(),
        "ko": "안녕하세요 한국어 사랑 물 불 달 해 고양이 ㅋㅋㅋ 빠르다 역사".split(),
        "ru": "привет хорошо ёжик кот собака вода огонь луна солнце чай".split(),
        "vi": "tôi có gì người việt nam hòa hoà thủy thuỷ xoong đường".split(),
        "el": "καλημέρα θάλασσα γάτα φίλος ωραίος καΐκι προϊόν ΟΔΟΣ ψυχή σκύλος".split(),
    }


NOISE = list(" ,.!?-'0123456789") + ["\u3000", "é", "ß", "\U0001F600", "\u110F", "\u3165", "Ω", "й", "ㄅ"]  # noqa: E501


def routable(a: str, b: str) -> bool:
    try:
        walk._hop_langs(a, b)      # [] when a == b
        return True
    except EncodeError:
        return False


def reach() -> dict[str, list[str]]:
    """REACH[src]: registered languages, registry order, that encode can
    route to from src, src included."""
    return {s: [L for L in registry.LANGUAGES if routable(s, L)] for s in registry.LANGUAGES}


@dataclass(frozen=True)
class FuzzCase:
    seed: int
    source: str
    text: str
    norm: str
    segments: list[dict[str, Any]]


def fuzz_case(seed: int, VOCAB: dict[str, list[str]], REACH: dict[str, list[str]]) -> FuzzCase:  # noqa: N803
    rng = random.Random(seed); LANGS = list(registry.LANGUAGES)  # noqa: E702, N806
    src = rng.choice(LANGS); parts = []  # noqa: E702
    for _ in range(rng.randint(1, 6)):
        parts.append(rng.choice(NOISE) if rng.random() < 0.15 else rng.choice(VOCAB[src]))
        if src in SPACED and rng.random() < 0.8: parts.append(" ")  # noqa: E701
    text = "".join(parts); norm = normalize(text, src); segs = []; pos = 0  # noqa: E702
    while pos < len(norm):
        n = rng.randint(1, len(norm) - pos)
        route = rng.choice(REACH[src]) if rng.random() < 0.4 else src
        layout = rng.choice(registry.layouts_for(route))
        spec = {"length": n, "route": route, "layout": layout}
        if "inline" in registry.surface(route, layout).selector_modes and rng.random() < 0.3:
            spec["selector_mode"] = "inline"
        if (src, route, layout) == ("en", "zh", "zh_daqian") and rng.random() < 0.3:
            spec["translation_mode"] = "free"
        if route == src == "zh" and rng.random() < 0.3: spec["zh_segmentation"] = "lattice"  # noqa: E701
        segs.append(spec); pos += n  # noqa: E702
    return FuzzCase(seed, src, text, norm, segs)


def fuzz_cases(seeds: Iterable[int]) -> list[FuzzCase]:
    VOCAB = _vocab(str(tables_dir()))  # noqa: N806
    REACH = reach()  # noqa: N806
    return [fuzz_case(seed, VOCAB, REACH) for seed in seeds]


# ================================================================== running

def run_case(case: FuzzCase) -> str | None:
    """None if the case passes, else why it failed."""
    try:
        result = encode(case.text, case.source, segments=case.segments)
    except Exception as exc:
        return f"encode raised {type(exc).__name__}: {exc}"
    try:
        decoded = decode(result.ciphertext, loads_key(dumps_key(result.key)))
    except Exception as exc:
        return (f"decode raised {type(exc).__name__}: {exc} "
                f"(ciphertext {result.ciphertext!r})")
    if decoded != case.norm:
        return f"decoded {decoded!r}, not {case.norm!r} (ciphertext {result.ciphertext!r})"
    try:  # docs/10 §9.5, from M14
        traced = trace(result.ciphertext, loads_key(dumps_key(result.key)))["text"]
    except Exception as exc:
        return (f"trace raised {type(exc).__name__}: {exc} "
                f"(ciphertext {result.ciphertext!r})")
    if traced != case.norm:
        return f"traced {traced!r}, not {case.norm!r} (ciphertext {result.ciphertext!r})"
    try:  # docs/10 §9.5, from M14 (kp1 shipped)
        compact = keycodec.pack(result.key)
        round_trip = dumps_key(keycodec.unpack(compact))
    except Exception as exc:
        return f"kp1 round trip raised {type(exc).__name__}: {exc}"
    if round_trip != dumps_key(result.key):
        return f"unpack(pack(key)) is not the key (kp1 {compact})"
    return None


def context() -> str:
    """Everything a case is a function of, besides its seed."""
    return (
        f"{FUZZ_GEN}; languages {list(registry.LANGUAGES)}; "
        f"surfaces {[f'{a}/{b}' for a, b in registry.SURFACES]}; "
        f"hops {[f'{a}>{b}' for a, b in registry.HOPS]}; "
        f"tables {tables_dir()} (VERSIONS.md sha256 {tables_sha256()})"
    )


def failures(seeds: Iterable[int]) -> list[str]:
    out = []
    for case in fuzz_cases(seeds):
        why = run_case(case)
        if why is not None:
            out.append(
                f"seed {case.seed}: {why}\n"
                f"    source {case.source!r}, text {case.text!r}\n"
                f"    segments {json.dumps(case.segments, ensure_ascii=False)}"
            )
    return out


def _report(bad: Sequence[str], seeds: range) -> str:
    return (f"{len(bad)} of {len(seeds)} fuzz cases failed "
            f"(seeds {seeds.start}-{seeds.stop - 1}); {context()}\n" + "\n".join(bad))


def test_fuzz_gen_1_round_trips_seeds_0_to_1999() -> None:
    bad = failures(CI_SEEDS)
    assert not bad, _report(bad, CI_SEEDS)


def test_fuzz_gen_1_deep_run() -> None:
    """KEYPATH_FUZZ_CASES=N also runs seeds 10,000 … 10,000+N−1."""
    raw = os.environ.get(CASES_ENV, "")
    if not raw:
        pytest.skip(f"set {CASES_ENV}=N to run seeds {DEEP_FIRST_SEED:,} … {DEEP_FIRST_SEED:,}+N−1")
    try:
        n = int(raw)
    except ValueError:
        pytest.fail(f"{CASES_ENV} must be a non-negative integer, got {raw!r}")
    if n < 0:
        pytest.fail(f"{CASES_ENV} must be a non-negative integer, got {raw!r}")
    seeds = range(DEEP_FIRST_SEED, DEEP_FIRST_SEED + n)
    bad = failures(seeds)
    assert not bad, _report(bad, seeds)


# ------------------------------------------------ the procedure is pinned

# sha256 of one JSON line `[seed, source, text, segments]` per case for
# seeds 0-1999, computed under the v2.0 registry lists (builder-measured,
# DECISIONS 2026-09-28).  If fuzz_case changes this, the change is
# fuzz-gen/2: bump FUZZ_GEN and log it; never just re-pin it.
V2_CASES_SHA256 = "bc6b26a26378ed3b7775928f6f93e8a6fdc0edb8817c9523c35352f22b94cc5d"


def _case_line(case: FuzzCase) -> str:
    return json.dumps([case.seed, case.source, case.text, case.segments], ensure_ascii=False) + "\n"


def _v2_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Narrow the live registry to its v2.0 lists (registry order is
    append-only, docs/10 §1.3, so these are its first entries)."""
    monkeypatch.setattr(registry, "LANGUAGES", MappingProxyType(
        {code: registry.LANGUAGES[code] for code in V2_LANGUAGES}))
    monkeypatch.setattr(registry, "SURFACES", MappingProxyType(
        {pair: registry.SURFACES[pair] for pair in V2_SURFACES}))
    monkeypatch.setattr(registry, "HOPS", MappingProxyType(
        {pair: registry.HOPS[pair] for pair in V2_HOPS}))


def test_fuzz_gen_1_is_pinned_under_the_v2_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    _v2_registry(monkeypatch)
    # §9.5: with the six v2.0 languages every source reaches all six
    assert reach() == {src: list(V2_LANGUAGES) for src in V2_LANGUAGES}
    cases = fuzz_cases(CI_SEEDS)
    assert (cases[0].source, cases[0].text, cases[0].segments) == (
        "en", "9 runmat on ",
        [{"length": 5, "route": "en", "layout": "en_identity"},
         {"length": 3, "route": "zh", "layout": "ko_dubeolsik"},
         {"length": 3, "route": "en", "layout": "en_identity"},
         {"length": 1, "route": "en", "layout": "en_identity"}],
    )
    digest = hashlib.sha256("".join(map(_case_line, cases)).encode("utf-8")).hexdigest()
    assert digest == V2_CASES_SHA256


def test_reach_keeps_vi_native_only() -> None:
    """§9.5 (M15): "vi reaches only vi; no other source reaches vi" follows
    from the live registry through `routable`, with fuzz_case unchanged
    (the test above pins it).  Registering vi changed the cases the CI
    seeds draw (a case is a function of the registry lists): 270 of seeds
    0-1999 are vi-source, every segment routed to vi."""
    reach_now = reach()
    assert list(reach_now) == list(registry.LANGUAGES)
    assert reach_now["vi"] == ["vi"]
    assert all("vi" not in targets for src, targets in reach_now.items() if src != "vi")
    vi_cases = [case for case in fuzz_cases(CI_SEEDS) if case.source == "vi"]
    assert len(vi_cases) >= 100
    assert all(spec["route"] == "vi" for case in vi_cases for spec in case.segments)


def test_reach_gives_el_en_and_the_pivots_through_en() -> None:
    """§9.5 (M17): with el and the hops en>el, el>en registered, REACH gives
    el <-> en directly and every other source but vi reaches el through en
    (es→en→el, zh→en→el, ru→en→el, …); el reaches every language but vi.
    The CI seeds draw el-source cases, some routed off el."""
    reach_now = reach()
    assert reach_now["el"] == [lang for lang in registry.LANGUAGES if lang != "vi"]
    assert all("el" in targets for src, targets in reach_now.items() if src != "vi")
    assert walk._hop_langs("el", "en") == [("el", "en")]
    assert walk._hop_langs("en", "el") == [("en", "el")]
    for src in ("zh", "ja", "es", "ko", "ru"):
        assert walk._hop_langs(src, "el") == [(src, "en"), ("en", "el")], src
        assert walk._hop_langs("el", src) == [("el", "en"), ("en", src)], src
    el_cases = [case for case in fuzz_cases(CI_SEEDS) if case.source == "el"]
    assert len(el_cases) >= 100
    assert any(spec["route"] != "el" for case in el_cases for spec in case.segments)
    assert any(spec["route"] == "el" for case in fuzz_cases(CI_SEEDS)
               if case.source not in ("el", "vi") for spec in case.segments)


# ============================================================== tamper fuzz

TAMPER_SEED = 777
TAMPER_ATTEMPTS = 5_000
TAMPER_VALUES: tuple[Any, ...] = (
    0, 1, -1, 2, 10**6, 1.5, True, None, "", "x", [], {}, "zh", "keyed", "inline",
    "translate:en>zh", [0, 1, "a"], {"tier": 1, "index": 0},
)
TAMPER_SHIFTS = (1, -1, 2)
# A flipped ciphertext character is a symbol of some registered alphabet
# or one of these, which no alphabet has (U+0663 is a digit to str.isdigit).
FLIP_OUTSIDERS = (" ", "é", "\u0663", "\U0001F600")

Path_ = tuple[str | int, ...]


def tamper_cases() -> list[tuple[str, str, dict[str, Any]]]:
    """(id, ciphertext, key): every shipped challenge, then the frozen
    v1.0 corpus, in that order."""
    cases = []
    for folder in sorted((ROOT / "puzzles").glob("challenge-*")):
        cases.append((
            folder.name,
            (folder / "ciphertext.txt").read_text(encoding="utf-8"),
            json.loads((folder / "key.json").read_text(encoding="utf-8")),
        ))
    corpus = json.loads(
        (ROOT / "tests" / "golden" / "keys-v1.0" / "corpus.json").read_text(encoding="utf-8"))
    for case in corpus["cases"]:
        cases.append((case["id"], case["ciphertext"], case["key"]))
    return cases


def json_paths(node: Any, prefix: Path_ = ()) -> list[Path_]:
    """Every path below `node`, depth first (object members in order,
    array items by index)."""
    paths: list[Path_] = []
    children: Iterable[tuple[str | int, Any]]
    if isinstance(node, dict):
        children = node.items()
    elif isinstance(node, list):
        children = enumerate(node)
    else:
        return paths
    for step, child in children:
        paths.append(prefix + (step,))
        paths.extend(json_paths(child, prefix + (step,)))
    return paths


def _at(node: Any, path: Path_) -> Any:
    for step in path:
        node = node[step]
    return node


def mutate(
    rng: random.Random,
    cases: Sequence[tuple[str, str, dict[str, Any]]],
    flip_pool: Sequence[str],
) -> tuple[str, str, dict[str, Any], str]:
    """One attempt: (case id, ciphertext, key, what was done)."""
    case_id, ciphertext, original = rng.choice(cases)
    key = copy.deepcopy(original)
    roll = rng.random()
    if roll < 0.6:
        path = rng.choice(json_paths(key))
        value = copy.deepcopy(rng.choice(TAMPER_VALUES))
        _at(key, path[:-1])[path[-1]] = value
        what = f"set {list(path)} to {value!r}"
    elif roll < 0.8:
        path = rng.choice(json_paths(key))
        del _at(key, path[:-1])[path[-1]]
        what = f"delete {list(path)}"
    else:
        integers = [p for p in json_paths(key)
                    if isinstance(_at(key, p), int) and not isinstance(_at(key, p), bool)]
        if integers:
            path = rng.choice(integers)
            delta = rng.choice(TAMPER_SHIFTS)
            _at(key, path[:-1])[path[-1]] += delta
            what = f"shift {list(path)} by {delta:+d}"
        else:
            what = "shift (no integer)"
    if rng.random() < 0.2 and ciphertext:
        pos = rng.randrange(len(ciphertext))
        char = rng.choice([c for c in flip_pool if c != ciphertext[pos]])
        ciphertext = ciphertext[:pos] + char + ciphertext[pos + 1:]
        what += f", ciphertext[{pos}] -> {char!r}"
    return case_id, ciphertext, key, what


def test_tamper_fuzz_lets_only_keypath_errors_escape() -> None:
    cases = tamper_cases()
    originals = {cid: (ct, json.dumps(key, ensure_ascii=False)) for cid, ct, key in cases}
    alphabet = sorted({ch for s in registry.SURFACES.values() for ch in s.alphabet})
    flip_pool = alphabet + [c for c in FLIP_OUTSIDERS if c not in alphabet]
    rng = random.Random(TAMPER_SEED)
    outcomes: Counter[str] = Counter()
    escapes: list[str] = []
    for attempt in range(TAMPER_ATTEMPTS):
        case_id, ciphertext, key, what = mutate(rng, cases, flip_pool)
        if (ciphertext, json.dumps(key, ensure_ascii=False)) != originals[case_id]:
            outcomes["effective"] += 1
        try:
            decode(ciphertext, key)
            outcomes["decoded"] += 1
        except KeypathError as exc:
            outcomes[type(exc).__name__] += 1
        except Exception as exc:  # the failure this test exists for
            escapes.append(f"attempt {attempt} (seed {TAMPER_SEED}) on {case_id}: {what}: "
                           f"{type(exc).__name__}: {exc}")
    assert not escapes, f"{len(escapes)} non-KeypathError escapes:\n" + "\n".join(escapes)
    assert outcomes["effective"] > 0, "the tamper fuzz changed nothing"


# =========================================================== kp1 mutation fuzz

KP1_MUTATION_SEED = 20260927
KP1_MUTATIONS = 10_000
# The six challenge strings of docs/10 §2.2, in challenge order: the pack
# at v2.0 (docs/10 §1.9; later challenges append their own lines).
KP1_CHALLENGES = tuple(
    json.loads(line)["kp1"]
    for line in (ROOT / "tests" / "golden" / "kp1.jsonl").read_text(encoding="utf-8").splitlines()
    if json.loads(line)["source"] in {f"puzzles/{name}/key.json" for name in V2_CHALLENGES}
)
# A list in code-point order: never sample from the frozenset.
KP1_ALPHABET = sorted(keycodec.BASE64URL_ALPHABET)


def kp1_mutation(rng: random.Random, n: int) -> tuple[str, str, str]:
    """Case n: (original, mutated, what was done) — string n mod 6 with one
    base64url character substituted or deleted, or two neighbours swapped
    (the `kp1.` prefix is left alone)."""
    original = KP1_CHALLENGES[n % len(KP1_CHALLENGES)]
    body = original[len(keycodec.PREFIX):]
    op = rng.choice(("substitute", "delete", "swap"))
    if op == "substitute":
        i = rng.randrange(len(body))
        char = rng.choice([c for c in KP1_ALPHABET if c != body[i]])
        body = body[:i] + char + body[i + 1:]
        what = f"substitute {char!r} at {i}"
    elif op == "delete":
        i = rng.randrange(len(body))
        body = body[:i] + body[i + 1:]
        what = f"delete at {i}"
    else:
        i = rng.randrange(len(body) - 1)
        body = body[:i] + body[i + 1] + body[i] + body[i + 2:]
        what = f"swap {i}, {i + 1}"
    return original, keycodec.PREFIX + body, what


def test_kp1_mutation_fuzz_accepts_nothing() -> None:
    assert len(KP1_CHALLENGES) == 6
    accepted = keycodec.accepted_digests()
    for s in KP1_CHALLENGES:  # the originals do unpack
        keycodec.unpack(s, accepted)
    rng = random.Random(KP1_MUTATION_SEED)
    effective = 0
    bad: list[str] = []
    for n in range(KP1_MUTATIONS):
        original, mutated, what = kp1_mutation(rng, n)
        if mutated == original:
            continue  # a swap of two equal characters
        effective += 1
        try:
            keycodec.unpack(mutated, accepted)
            bad.append(f"case {n}: {what} of {original} was ACCEPTED: {mutated}")
        except KeyValidationError:
            pass
        except Exception as exc:  # the failure this test exists for
            bad.append(f"case {n}: {what}: {type(exc).__name__}: {exc}")
    assert not bad, (f"{len(bad)} of {effective} effective kp1 mutations (seed "
                     f"{KP1_MUTATION_SEED}) were not refused:\n" + "\n".join(bad))
    assert effective > 9_000


def test_every_single_bit_flip_of_challenge_01_is_refused() -> None:
    original = KP1_CHALLENGES[0]
    data = base64.urlsafe_b64decode(original[len(keycodec.PREFIX):] + "==")
    assert len(data) == 23
    accepted = keycodec.accepted_digests()
    flips = 0
    for i in range(len(data)):
        for bit in range(8):
            flipped = bytearray(data)
            flipped[i] ^= 1 << bit
            s = keycodec.PREFIX + base64.urlsafe_b64encode(bytes(flipped)).rstrip(b"=").decode()
            with pytest.raises(KeyValidationError):
                keycodec.unpack(s, accepted)
            flips += 1
    assert flips == 184
