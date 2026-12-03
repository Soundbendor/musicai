"""MAP-Elites archives of chorale harmonizations (the demo gallery).

For three short test chorales, MAP-Elites fills an 8 x 8 grid of harmonic rhythm (share of
verticalities where the harmony changes) by motion (mean size of the lower voices' moves,
0-6 semitones), keeping in each cell the harmonization with the best chorale-rule fitness
(``chorale_rules()``, ratio aggregate). Each chorale runs with both genomes, 1500 rounds of
20 candidates (30,000 evaluations, the GA budget of the other experiments).

``summarize`` writes ``results/summary.md`` (coverage, QD score, cells with no violations)
and ``results/gallery.json`` (for each run the cells, plus four contrasting violation-free
elites written as MusicXML in ``results/scores``).

Usage::

    python experiments/map_elites/run.py --task 0          # 0-5
    python experiments/map_elites/run.py summarize
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from musicai.evo import FixedRhythmVoices, ProgressionVoicing
from musicai.evo.qd import MapElites, harmonic_rhythm, motion
from musicai.fitness import chorale_rules
from musicai.io import load_chorale, to_musicxml

HERE = Path(__file__).parent
OUT = HERE / "results"
CHORALES = ["bach/bwv269", "bach/bwv281", "bach/bwv347"]
GENOMES = {"fixed": FixedRhythmVoices, "progression": ProgressionVoicing}


def tasks():
    return [(n, g) for n in CHORALES for g in GENOMES]


def one(task, iterations, batch):
    name, kind = tasks()[task]
    genome = GENOMES[kind](load_chorale(name))
    rules = chorale_rules(interior_cadences=False)
    counter = chorale_rules(aggregate="penalty", interior_cadences=False)
    qd = MapElites(genome, rules, [harmonic_rhythm(8), motion(8)], init="tonic", seed=task)
    t = time.time()
    archive = qd.run(iterations=iterations, batch=batch)
    cells = []
    for cell, elite in sorted(archive.grid().items()):
        score = genome.decode(elite.genotype)
        cells.append(
            {
                "cell": list(cell),
                "descriptors": list(elite.descriptors),
                "fitness": elite.fitness,
                "violations": len(counter.evaluate(score).violations),
                "found": elite.found,
                "numerals": list(elite.genotype[0]) if kind == "progression" else None,
            }
        )
    clean = [c for c in cells if c["violations"] == 0]
    picks = {}
    if clean:
        picks = {
            "slow-harmony": min(clean, key=lambda c: (c["descriptors"][0], -c["fitness"])),
            "fast-harmony": max(clean, key=lambda c: (c["descriptors"][0], c["fitness"])),
            "still": min(clean, key=lambda c: (c["descriptors"][1], -c["fitness"])),
            "active": max(clean, key=lambda c: (c["descriptors"][1], c["fitness"])),
        }
        (OUT / "scores").mkdir(parents=True, exist_ok=True)
        by_cell = {tuple(c): e for c, e in archive.grid().items()}
        stem = f"{name.split('/')[-1]}_{kind}"
        for label, c in picks.items():
            score = genome.decode(by_cell[tuple(c["cell"])].genotype)
            to_musicxml(score, OUT / "scores" / f"{stem}_{label}.musicxml")
    row = {
        "chorale": name,
        "genome": kind,
        "seconds": round(time.time() - t, 1),
        "evaluations": qd.evaluations,
        "coverage": archive.coverage,
        "qd_score": archive.qd_score,
        "clean_cells": len(clean),
        "cells": cells,
        "picks": {k: v["cell"] for k, v in picks.items()},
    }
    (OUT / "runs").mkdir(parents=True, exist_ok=True)
    (OUT / "runs" / f"{task}.json").write_text(json.dumps(row))
    print(json.dumps({k: v for k, v in row.items() if k != "cells"}), flush=True)


def summarize():
    runs = [json.loads(p.read_text()) for p in sorted((OUT / "runs").glob("*.json"))]
    lines = [
        "# MAP-Elites: harmonic rhythm x motion",
        "",
        "8 x 8 grid, 30,000 evaluations per run, fitness = chorale rules (ratio). *Clean "
        "cells* hold a harmonization with no chorale-rule violations.",
        "",
        "| Chorale | Genome | Cells filled | Clean cells | QD score | Seconds |",
        "|---|---|---|---|---|---|",
    ]
    lines.extend(
        f"| {r['chorale'].split('/')[-1]} | {r['genome']} | {len(r['cells'])} / 64 | "
        f"{r['clean_cells']} | {r['qd_score']:.2f} | {r['seconds']:.0f} |"
        for r in runs
    )
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    gallery = [{k: r[k] for k in ("chorale", "genome", "picks", "cells")} for r in runs]
    (OUT / "gallery.json").write_text(json.dumps(gallery, indent=1))
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", nargs="?", default="run", choices=["run", "summarize"])
    ap.add_argument("--task", type=int)
    ap.add_argument("--iterations", type=int, default=1500)
    ap.add_argument("--batch", type=int, default=20)
    args = ap.parse_args()
    if args.phase == "summarize":
        summarize()
    else:
        one(args.task, args.iterations, args.batch)


if __name__ == "__main__":
    main()
