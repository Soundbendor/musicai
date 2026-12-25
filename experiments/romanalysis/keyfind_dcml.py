"""Score the chorale-trained key finder, unchanged, on the DCML corpora.

Tables and weights come from the When-in-Rome chorales only. DCML (CC BY-NC-SA) is read in
place for evaluation and nothing is fitted to it. Each quarter-note step gets the triad or
seventh that best covers its sounding pitch classes. Scores are time weighted.

    python experiments/romanalysis/keyfind_dcml.py [--shipped]

``--shipped`` scores with the package's weights instead of tuning them on the chorales.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
from bisect import bisect_right
from fractions import Fraction
from pathlib import Path

import numpy as np
from keyfind import (
    CACHE,
    NAMES,
    QUALITIES,
    SHIPPED,
    Piece,
    baselines,
    decode,
    fit_tables,
    score,
    terms,
    tune,
)

from musicai.io.dcml import read_table

# A local clone of the DCML Distant Listening Corpus: set MUSICAI_DCML_DIR to its root.
ROOT = Path(os.environ.get("MUSICAI_DCML_DIR", "DCML-DistantListeningCorpus"))
NUMERALS = ("i", "ii", "iii", "iv", "v", "vi", "vii")
SCALES = {0: (0, 2, 4, 5, 7, 9, 11), 1: (0, 2, 3, 5, 7, 8, 10)}
LETTERS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}

TEMPLATES = [
    (root, quality, [(root + i) % 12 for i in intervals])
    for intervals, quality in QUALITIES.items()
    for root in range(12)
]
MASKS = np.zeros((len(TEMPLATES), 12))
for n, (_, _, members) in enumerate(TEMPLATES):
    MASKS[n, members] = 1
SIZES = MASKS.sum(axis=1)
TABLES: dict[str, np.ndarray] = {}


def global_key(text: str) -> tuple[int, int]:
    """Return (tonic pitch class, mode) of a DCML global key such as ``f#`` or ``Bb``."""
    tonic = LETTERS[text[0].lower()] + text[1:].count("#") - text[1:].count("b")
    return tonic % 12, int(text[0].islower())


def local_key(text: str, key: tuple[int, int]) -> tuple[int, int]:
    """Return the key a DCML ``localkey`` numeral names; ``x/y`` is x in the key y."""
    for part in reversed(text.split("/")):
        accidentals, numeral = re.fullmatch(r"([#b]*)([ivIV]+)", part).groups()
        shift = accidentals.count("#") - accidentals.count("b")
        degree = NUMERALS.index(numeral.lower())
        key = ((key[0] + SCALES[key[1]][degree] + shift) % 12, int(numeral.islower()))
    return key


def step_chords(pcs: np.ndarray) -> list:
    """Return each step's best covering (root, quality), or ``None`` for thin steps."""
    # Reward covered sound, penalize uncovered sound and absent chord members.
    total = pcs.sum(axis=1, keepdims=True)
    share = pcs / np.where(total > 0, total, 1)
    absent = (share == 0).astype(float) @ MASKS.T
    value = 2 * share @ MASKS.T - 1 - 0.15 * absent - 0.01 * SIZES
    best = value.argmax(axis=1)
    enough = (pcs > 0).sum(axis=1) >= 2
    return [TEMPLATES[b][:2] if ok else None for b, ok in zip(best, enough, strict=True)]


def _onset(row: dict) -> Fraction | None:
    text = row.get("quarterbeats_all_endings")
    if text is None:
        return row.get("quarterbeats")
    return Fraction(text)


def load(corpus: Path, name: str) -> Piece:
    """Build one DCML piece from its notes, measures and harmonies tables."""
    notes = [
        (on, on + r["duration_qb"], int(r["midi"]) % 12)
        for r in read_table(corpus / "notes" / f"{name}.notes.tsv")
        if (on := _onset(r)) is not None and r["duration_qb"]
    ]
    steps = math.ceil(max(stop for _, stop, _ in notes))
    pcs = np.zeros((steps, 12))
    for on, stop, pc in notes:
        for step in range(int(on), math.ceil(stop)):
            pcs[step, pc] += float(min(stop, step + 1) - max(on, step))
    labels = sorted(
        (float(on), local_key(r["localkey"], global_key(r["globalkey"])))
        for r in read_table(corpus / "harmonies" / f"{name}.harmonies.tsv")
        if (on := _onset(r)) is not None and r.get("localkey") and r.get("globalkey")
    )
    onsets = [on for on, _ in labels]
    keys = [labels[max(bisect_right(onsets, step) - 1, 0)][1] for step in range(steps)]
    marks = sorted(
        (float(on), int(r["keysig"]))
        for r in read_table(corpus / "measures" / f"{name}.measures.tsv")
        if (on := _onset(r)) is not None
    )
    starts = [on for on, _ in marks]
    return Piece(
        f"{corpus.name}/{name}",
        # Doubled notes count once, as in the four-voice training data.
        np.minimum(pcs, 1.0),
        step_chords(pcs),
        np.array([t + 12 * m for t, m in keys]),
        np.array([marks[max(bisect_right(starts, s) - 1, 0)][1] for s in range(steps)]),
        [],
    )


def main() -> None:
    """Report per corpus and overall."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--shipped", action="store_true", help="use the package's weights")
    args = parser.parse_args()
    chorales = [Piece.from_record(json.loads(line)) for line in CACHE.read_text().splitlines()]
    dev = [p for p in chorales if not p.test]
    tables = fit_tables(dev)
    TABLES.update(tables)
    weights = SHIPPED if args.shipped else tune(dev, tables)
    print("weights", dict(zip(NAMES, weights, strict=True)))
    corpora = load_corpora()
    report("chorale weights", corpora, weights)
    # The cost of changing key depends on the texture. Choose it on every other corpus and
    # score the rest, so no corpus is both chosen on and scored.
    names = sorted(corpora)
    for half, other in ((names[::2], names[1::2]), (names[1::2], names[::2])):
        pieces = [p for n in half for p in corpora[n]]
        parts = [terms(p, tables) for p in pieces]
        best = None
        for change in (6, 12, 24, 48, 96):
            trial = (*weights[:4], float(change), *weights[5:])
            s = score(pieces, [decode(t, trial) for t in parts])
            got = s["key"] + s["mirex"]
            ratio = s["change_ratio"]
            print(f"  change={change}: key={s['key']:.3f} ratio={ratio:.2f}", flush=True)
            if best is None or got > best[0]:
                best = (got, trial)
        report(f"change={best[1][4]:g}", {n: corpora[n] for n in other}, best[1])


def load_corpora() -> dict[str, list[Piece]]:
    """Load every DCML corpus that has harmony tables."""
    out = {}
    for corpus in sorted(p for p in ROOT.iterdir() if (p / "harmonies").is_dir()):
        pieces = []
        for path in sorted((corpus / "harmonies").glob("*.harmonies.tsv")):
            try:
                pieces.append(load(corpus, path.name.removesuffix(".harmonies.tsv")))
            except Exception as e:  # report and go on, the corpora are uneven
                print(f"  skipped {corpus.name}/{path.name}: {type(e).__name__}")
        if pieces:
            out[corpus.name] = pieces
    return out


def report(title: str, corpora: dict[str, list[Piece]], weights: tuple[float, ...]) -> None:
    """Print per corpus and overall scores."""
    everything, paths = [], []
    print(f"== {title}")
    print(f"{'corpus':34s}pieces  baseline  key    tonic  mirex  changes(found/true)")
    for name, pieces in corpora.items():
        got = [decode(terms(p, TABLES), weights) for p in pieces]
        s = score(pieces, got)
        base = baselines(pieces)["signature + final"]["key"]
        print(
            f"{name:34s}{len(pieces):6d}  {base:8.3f}  {s['key']:.3f}  {s['tonic']:.3f}"
            f"  {s['mirex']:.3f}  {s['change_ratio']:.2f}",
            flush=True,
        )
        everything += pieces
        paths += got
    print(f"all {len(everything)} pieces")
    print("  baseline", baselines(everything)["signature + final"])
    print("  model   ", score(everything, paths))


if __name__ == "__main__":
    main()
