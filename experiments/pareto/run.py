"""Pareto fronts of rule violations against style surprisal (NSGA-II, both genomes).

For each of the ten test chorales of ``experiments/style_fitness``, NSGA-II evolves the
lower voices with two objectives, both minimized: the number of chorale-rule violations
(``violations(chorale_rules())``) and the mean surprisal, in bits per token, of the five
viewpoints of the style model fitted there (``surprisal(style)``). Each chorale is run
with ``FixedRhythmVoices`` and with ``ProgressionVoicing``, two seeds each, population 100
for 300 generations (the GA budget of the other experiments).

``progression-AC`` (tasks 40-59, added after ``experiments/progression_fixes``) is the
chords-first genome with the Bach numeral prior and harmonic start, and the violations
objective counts all nineteen rules (``PhraseCadence`` included). Its runs also record,
for every front member, the eighteen-rule count (comparable with the other genomes),
the phrase-cadence failures, the parallels and the tonic share of the chosen chords.

``summarize`` reads the fronts off at fixed numbers of violations: the lowest surprisal
reached with at most 0, 2, 5 and 15 violations, next to Bach's own harmonization and the
weighted-sum GA runs of ``experiments/style_fitness``.

Usage::

    python experiments/pareto/run.py --task 0          # 0-59
    python experiments/pareto/run.py summarize
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

from musicai.evo import HOLD, FixedRhythmVoices, ProgressionVoicing, bach_prior
from musicai.evo.pymoo import run, surprisal, violations
from musicai.fitness import ParallelPerfects, PhraseCadence, StyleModel, chorale_rules
from musicai.io import load_chorale, to_musicxml

HERE = Path(__file__).parent
OUT = HERE / "results"
STYLE = HERE.parent / "style_fitness" / "results"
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
GENOMES = {
    "fixed": FixedRhythmVoices,
    "progression": ProgressionVoicing,
    "progression-AC": ProgressionVoicing,
}
SEEDS = 2
LEVELS = (0, 2, 5, 15)
TONIC = {"I", "i"}
MARKER = "<!-- Written by hand below; summarize keeps it. -->"


def tasks():
    first = [(n, g, s) for n in TEST for g in ("fixed", "progression") for s in range(SEEDS)]
    return first + [(n, "progression-AC", s) for n in TEST for s in range(SEEDS)]


def details(solution):
    """Eighteen-rule violations, cadence failures, parallels and tonic share of a member."""
    rules18 = chorale_rules(aggregate="penalty", interior_cadences=False)
    numerals = [x for x in solution.genotype[0] if x != HOLD]
    return {
        "v18": len(rules18.evaluate(solution.score).violations),
        "cadence": len(PhraseCadence()(solution.score).violations),
        "parallels": len(ParallelPerfects()(solution.score).violations),
        "tonic": sum(x in TONIC for x in numerals) / max(1, len(numerals)),
    }


def one(task, population, generations):
    name, kind, seed = tasks()[task]
    style = StyleModel.load(STYLE / "style_model.json")
    ac = kind == "progression-AC"
    bach = load_chorale(name)
    genome = ProgressionVoicing(bach, prior=bach_prior()) if ac else GENOMES[kind](bach)
    objectives = {
        "violations": violations(chorale_rules(interior_cadences=ac)),
        "bits": surprisal(style),
    }
    t = time.time()
    front = run(
        genome,
        objectives,
        population=population,
        generations=generations,
        init="harmonic" if ac else "tonic",
        seed=seed,
    )
    row = {
        "chorale": name,
        "genome": kind,
        "seed": seed,
        "seconds": round(time.time() - t, 1),
        "evaluations": front.evaluations,
        "front": front.table(),
    }
    if ac:
        row["details"] = [details(m) for m in front]
    (OUT / "runs").mkdir(parents=True, exist_ok=True)
    (OUT / "runs" / f"{task:02d}.json").write_text(json.dumps(row))
    if seed == 0:
        (OUT / "scores").mkdir(exist_ok=True)
        stem = f"{name.split('/')[-1]}_{kind}"
        to_musicxml(front[0].score, OUT / "scores" / f"{stem}_fewest.musicxml")
        to_musicxml(front[-1].score, OUT / "scores" / f"{stem}_likeliest.musicxml")
    print(json.dumps({k: row[k] for k in ("chorale", "genome", "seed")}), len(front), flush=True)


def best_at(front, level):
    bits = [b for v, b in front if v <= level]
    return min(bits) if bits else math.nan


def _mean(xs):
    xs = [x for x in xs if not math.isnan(x)]
    return sum(xs) / len(xs) if xs else math.nan


def _ac_lines(rows):
    """What the A+C front members chosen at each level look like."""
    if not rows:
        return []
    out = [
        "",
        "`progression-AC` counts all nineteen rules, `PhraseCadence` included (the other "
        "genomes count eighteen; the second row re-counts its fronts with eighteen). For the "
        "lowest-bits member at each level (nineteen-rule count): phrase-cadence failures, "
        "parallel fifths and octaves, and the tonic share of chosen chords, means over runs.",
        "",
        "| Level | Runs | Bits | Cadence failures | Parallels | Tonic % |",
        "|---|---|---|---|---|---|",
    ]
    for level in LEVELS:
        picks = []
        for r in rows:
            ok = [i for i, (v, _) in enumerate(r["front"]) if v <= level]
            if ok:
                i = min(ok, key=lambda i: r["front"][i][1])
                picks.append((r["front"][i][1], r["details"][i]))
        if picks:
            out.append(
                f"| ≤ {level} | {len(picks)} | {_mean([b for b, _ in picks]):.2f} | "
                f"{_mean([d['cadence'] for _, d in picks]):.1f} | "
                f"{_mean([d['parallels'] for _, d in picks]):.1f} | "
                f"{100 * _mean([d['tonic'] for _, d in picks]):.0f} |"
            )
    return out


def summarize():
    style = StyleModel.load(STYLE / "style_model.json")
    labels = list(style.thresholds)
    fit = json.loads((STYLE / "fit.json").read_text())
    runs = [json.loads(p.read_text()) for p in sorted((OUT / "runs").glob("*.json"))]
    weighted = [json.loads(p.read_text()) for p in sorted((STYLE / "runs").glob("*.json"))]

    def mean_bits(row):
        return _mean([row["xent"][k] for k in labels])

    lines = [
        "# Pareto fronts: rule violations against style surprisal",
        "",
        "NSGA-II, population 100, 300 generations, two seeds per chorale and genome. "
        "*Bits* is the mean over the five viewpoints of bits per token under the style model "
        "(lower is more Bach-like). Each cell is the lowest bits reached with at most that "
        "many chorale-rule violations, averaged over the ten test chorales and the seeds "
        "(runs whose front never gets that low in violations are left out of the mean; "
        "brackets count them, out of 20 runs per genome).",
        "",
        "| Genome | Front size | "
        + " | ".join(f"≤ {v} violations" for v in LEVELS)
        + " | Fewest violations |",
        "|---|---|" + "---|" * len(LEVELS) + "---|",
    ]

    def front18(r):
        return [(d["v18"], b) for d, (_, b) in zip(r["details"], r["front"], strict=True)]

    variants = [(k, k, lambda r: r["front"]) for k in GENOMES]
    variants.append(("progression-AC", "progression-AC, 18-rule count", front18))
    for kind, label, front_of in variants:
        rows = [r for r in runs if r["genome"] == kind]
        if not rows:
            continue
        cells = []
        for level in LEVELS:
            vals = [best_at(front_of(r), level) for r in rows]
            missing = sum(math.isnan(v) for v in vals)
            cell = f"{_mean(vals):.2f}"
            cells.append(cell + (f" [{missing}]" if missing else ""))
        fewest = _mean([min(v for v, _ in front_of(r)) for r in rows])
        size = _mean([len(r["front"]) for r in rows])
        lines.append(f"| {label} | {size:.1f} | " + " | ".join(cells) + f" | {fewest:.1f} |")
    lines += _ac_lines([r for r in runs if r["genome"] == "progression-AC"])
    lines += [
        "",
        "For comparison (single-objective runs and Bach, from `experiments/style_fitness`):",
        "",
        "| Source | Violations | Bits |",
        "|---|---|---|",
        f"| Bach | {_mean([b['violations'] for b in fit['bach']]):.1f} | "
        f"{_mean([mean_bits(b) for b in fit['bach']]):.2f} |",
    ]
    for config in ("rules", "style", "prog-rules", "prog-style"):
        rows = [r for r in weighted if r["config"] == config]
        if rows:
            lines.append(
                f"| GA: {config} | {_mean([r['violations'] for r in rows]):.1f} | "
                f"{_mean([mean_bits(r) for r in rows]):.2f} |"
            )
    secs = {k: _mean([r["seconds"] for r in runs if r["genome"] == k]) for k in GENOMES}
    lines += ["", "Mean seconds per run: " + ", ".join(f"{k} {v:.0f}" for k, v in secs.items())]
    old = (OUT / "summary.md").read_text() if (OUT / "summary.md").exists() else ""
    notes = old[old.index(MARKER) :] if MARKER in old else MARKER + "\n"
    (OUT / "summary.md").write_text("\n".join(lines) + "\n\n" + notes)
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", nargs="?", default="run", choices=["run", "summarize"])
    ap.add_argument("--task", type=int)
    ap.add_argument("--population", type=int, default=100)
    ap.add_argument("--generations", type=int, default=300)
    args = ap.parse_args()
    if args.phase == "summarize":
        summarize()
    else:
        one(args.task, args.population, args.generations)


if __name__ == "__main__":
    main()
