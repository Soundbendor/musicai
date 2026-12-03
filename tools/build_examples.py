"""Build the data behind ``musicai.examples`` from the music21 corpus.

Writes ``src/musicai/examples/data/chorales.json`` (the ten held-out test chorales as plain
data), ``bach_style.json.gz`` (the style model fitted on every other four-voice chorale)
and, with ``--only archives``, ``archives.json.gz`` (MAP-Elites archives for two of the
ten, about half an hour). Needs the ``io`` extra (music21); run it through Slurm.

Usage::

    python tools/build_examples.py --workers 4
    python tools/build_examples.py --only archives   # just the MAP-Elites archives
"""

from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing as mp
from pathlib import Path

from musicai.evo import ProgressionVoicing, bach_prior
from musicai.evo.qd import MapElites, harmonic_rhythm, motion
from musicai.examples import chorale, from_dict, to_dict
from musicai.fitness import StyleModel, chorale_rules, default_viewpoints
from musicai.io import chorales, load_chorale

DATA = Path(__file__).resolve().parents[1] / "src" / "musicai" / "examples" / "data"
# The ten chorales every experiment holds out (experiments/judge/prepare.py).
TEST = [
    "bach/bwv153.1",
    "bach/bwv17.7",
    "bach/bwv248.12-2",
    "bach/bwv267",
    "bach/bwv269",
    "bach/bwv281",
    "bach/bwv347",
    "bach/bwv38.6",
    "bach/bwv40.8",
    "bach/bwv86.6",
]


def _load(name):
    try:
        s = load_chorale(name)
    except Exception:  # unreadable files are skipped, as in the experiments
        return name, None
    return name, (s if len(s.voices) == 4 and s.key is not None else None)


def _same(a, b):
    return (
        [str(v) for v in a.voices] == [str(v) for v in b.voices]
        and a.meter_map == b.meter_map
        and a.key_map == b.key_map
        and [p.name for p in a.parts] == [p.name for p in b.parts]
    )


ARCHIVES = ["bwv269", "bwv281"]
ARCHIVE_SETTINGS = {"iterations": 1500, "batch": 20, "bins": 8, "init": "harmonic", "seed": 0}


def build_archive(name):
    """MAP-Elites over harmonic rhythm x motion with the chords-first genome and prior."""
    a = ARCHIVE_SETTINGS
    genome = ProgressionVoicing(chorale(name), prior=bach_prior())
    rules = chorale_rules()
    counter = chorale_rules(aggregate="penalty")
    descriptors = [harmonic_rhythm(a["bins"]), motion(a["bins"])]
    qd = MapElites(genome, rules, descriptors, init=a["init"], seed=a["seed"])
    grid = qd.run(iterations=a["iterations"], batch=a["batch"]).grid()
    cells = []
    for cell, elite in sorted(grid.items()):
        score = genome.decode(elite.genotype)
        cells.append(
            {
                "cell": list(cell),
                "descriptors": list(elite.descriptors),
                "fitness": elite.fitness,
                "violations": len(counter.evaluate(score).violations),
                "numerals": list(elite.genotype[0]),
                "score": to_dict(score),
            }
        )
    return {
        "descriptors": [d.name for d in descriptors],
        "settings": a,
        "evaluations": qd.evaluations,
        "cells": cells,
    }


def main():
    """Build the chorales and style model, or only the archives."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", choices=["archives"])
    args = ap.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    if args.only == "archives":
        archives = {}
        for name in ARCHIVES:
            archives[name] = build_archive(name)
            print(f"{name}: {len(archives[name]['cells'])} elites", flush=True)
        blob = json.dumps(archives, separators=(",", ":")).encode()
        (DATA / "archives.json.gz").write_bytes(gzip.compress(blob, 9, mtime=0))
        return
    out = {}
    for name in TEST:
        score = load_chorale(name)
        d = to_dict(score)
        if not _same(from_dict(d), score):
            raise SystemExit(f"{name} does not survive to_dict/from_dict")
        out[name.removeprefix("bach/")] = d
    (DATA / "chorales.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{len(out)} chorales -> chorales.json", flush=True)

    with mp.Pool(args.workers) as pool:
        loaded = dict(pool.map(_load, chorales()))
    train = [s for n, s in loaded.items() if s is not None and n not in TEST]
    style = StyleModel.fit(train, default_viewpoints(), order=3, folds=5)
    blob = json.dumps(style.to_dict(), separators=(",", ":")).encode()
    (DATA / "bach_style.json.gz").write_bytes(gzip.compress(blob, 9, mtime=0))
    print(f"style model from {len(train)} chorales -> bach_style.json.gz", flush=True)


if __name__ == "__main__":
    main()
