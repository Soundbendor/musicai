"""Harmonizing Bach chorale sopranos with the M3 genome, operators and chorale rules.

For each chorale, the soprano is kept and alto, tenor and bass are evolved with
``FixedRhythmVoices``. Two configurations are compared, each with several seeds:

* ``ratio``: a first generation of tonic-triad chords (as in Donnelly and Sheppard
  2011), crossover at any note, self-adaptive operator rates, and the (n - v)/n rule
  scores averaged over rules.
* ``penalty``: the same GA with the count-based fitness 1 / (1 + Σ w·v), harmonic
  initialization and crossover at bar lines.

Every result is scored under both aggregates, next to Bach's own harmonization.

Usage::

    python experiments/chorale_harmonizer/run.py --chorales 10 --seeds 3 --workers 8
"""

from __future__ import annotations

import argparse
import collections
import json
import multiprocessing as mp
import time
from pathlib import Path

from musicai.evo import FixedRhythmVoices, GAConfig, GeneticAlgorithm, OnePoint
from musicai.fitness import chorale_rules
from musicai.io import chorales, load_chorale, to_musicxml

OUT = Path(__file__).parent / "results"

CONFIGS = {
    "ratio": {"aggregate": "ratio", "init": "tonic", "cut": "any"},
    "penalty": {"aggregate": "penalty", "init": "harmonic", "cut": "bar"},
}


def _counts(report):
    return {r.rule: len(r) for r in report}


def run_one(task):
    name, config, seed, pop, gens = task
    c = CONFIGS[config]
    bach = load_chorale(name)
    genome = FixedRhythmVoices(bach)
    rules = chorale_rules(aggregate=c["aggregate"], interior_cadences=False)
    ga = GeneticAlgorithm(
        genome,
        rules,
        GAConfig(population=pop, generations=gens, init=c["init"]),
        crossover=OnePoint(c["cut"]),
        seed=seed,
    )
    t = time.time()
    result = ga.run()
    ratio = chorale_rules(interior_cadences=False)
    penalty = chorale_rules(aggregate="penalty", interior_cadences=False)
    rep_r, rep_p = ratio.evaluate(result.best), penalty.evaluate(result.best)
    if seed == 0:
        OUT.joinpath("scores").mkdir(parents=True, exist_ok=True)
        to_musicxml(result.best, OUT / "scores" / f"{name.split('/')[-1]}_{config}.musicxml")
    return {
        "chorale": name,
        "config": config,
        "seed": seed,
        "notes": genome.length,
        "seconds": round(time.time() - t, 1),
        "evaluations": result.evaluations,
        "generations": len(result.history) - 1,
        "ratio": rep_r.fitness,
        "violations": len(rep_p.violations),
        "by_rule": _counts(rep_p),
        "curve": [round(h.best, 5) for h in result.history],
        "rates": dict(
            zip(result.operators, [round(x, 4) for x in result.history[-1].rates], strict=True)
        ),
    }


def bach_row(name):
    bach = load_chorale(name)
    genome = FixedRhythmVoices(bach)
    projected = genome.decode(genome.encode(bach))
    ratio = chorale_rules(interior_cadences=False)
    penalty = chorale_rules(aggregate="penalty", interior_cadences=False)
    full, proj = penalty.evaluate(bach), penalty.evaluate(projected)
    return {
        "chorale": name,
        "notes": genome.length,
        "ratio": ratio(bach),
        "violations": len(full.violations),
        "by_rule": _counts(full),
        "projected_ratio": ratio(projected),
        "projected_violations": len(proj.violations),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chorales", type=int, default=10)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--population", type=int, default=100)
    ap.add_argument("--generations", type=int, default=300)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--summarize", action="store_true", help="only rebuild summary.md")
    args = ap.parse_args()
    if args.summarize:
        bach = json.loads((OUT / "bach.json").read_text())
        runs = json.loads((OUT / "runs.json").read_text())
        summarize(bach, runs)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    names = [n for n in chorales() if len(load_chorale(n).voices) == 4][: args.chorales]
    tasks = [
        (n, c, s, args.population, args.generations)
        for n in names
        for c in CONFIGS
        for s in range(args.seeds)
    ]
    with mp.Pool(args.workers) as pool:
        bach = pool.map(bach_row, names)
        runs = []
        for row in pool.imap_unordered(run_one, tasks):
            runs.append(row)
            print(
                row["chorale"],
                row["config"],
                row["seed"],
                round(row["ratio"], 4),
                row["violations"],
                row["seconds"],
                flush=True,
            )
    (OUT / "bach.json").write_text(json.dumps(bach, indent=1))
    (OUT / "runs.json").write_text(json.dumps(runs, indent=1))
    summarize(bach, runs)


def summarize(bach, runs):
    by = collections.defaultdict(list)
    for r in runs:
        by[r["chorale"], r["config"]].append(r)
    lines = [
        "| Chorale | Notes | Bach ratio | Bach viol. | Bach proj. viol. "
        "| ratio-run ratio | ratio-run viol. | penalty-run ratio | penalty-run viol. |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    tot = collections.defaultdict(list)
    for b in bach:
        n = b["chorale"]
        row = [
            n.split("/")[-1],
            str(b["notes"]),
            f"{b['ratio']:.3f}",
            str(b["violations"]),
            str(b["projected_violations"]),
        ]
        tot["bach_ratio"].append(b["ratio"])
        tot["bach_v"].append(b["violations"])
        tot["proj_v"].append(b["projected_violations"])
        for c in CONFIGS:
            rs = by[n, c]
            mr = sum(r["ratio"] for r in rs) / len(rs)
            mv = sum(r["violations"] for r in rs) / len(rs)
            tot[c + "_ratio"].append(mr)
            tot[c + "_v"].append(mv)
            row += [f"{mr:.3f}", f"{mv:.1f}"]
        lines.append("| " + " | ".join(row) + " |")
    m = {k: sum(v) / len(v) for k, v in tot.items()}
    lines.append(
        f"| **mean** | | {m['bach_ratio']:.3f} | {m['bach_v']:.1f} | {m['proj_v']:.1f} "
        f"| {m['ratio_ratio']:.3f} | {m['ratio_v']:.1f} "
        f"| {m['penalty_ratio']:.3f} | {m['penalty_v']:.1f} |"
    )
    rule_tot = {c: collections.Counter() for c in CONFIGS}
    for r in runs:
        rule_tot[r["config"]].update(r["by_rule"])
    bach_rules = collections.Counter()
    for b in bach:
        bach_rules.update(b["by_rule"])
    n_runs = {c: sum(1 for r in runs if r["config"] == c) for c in CONFIGS}
    lines += [
        "",
        "Mean violations per chorale, by rule:",
        "",
        "| Rule | Bach | ratio | penalty |",
        "|---|---|---|---|",
    ]
    for rule in bach[0]["by_rule"]:
        lines.append(
            f"| {rule} | {bach_rules[rule] / len(bach):.1f} | "
            + " | ".join(f"{rule_tot[c][rule] / n_runs[c]:.1f}" for c in CONFIGS)
            + " |"
        )
    lines += [
        "",
        "| Config | Runs | Runs with no violations | Mean generations | Mean seconds "
        "| Final operator rates |",
        "|---|---|---|---|---|---|",
    ]
    for c in CONFIGS:
        rs = [r for r in runs if r["config"] == c]
        zero = sum(r["violations"] == 0 for r in rs)
        gens = sum(r["generations"] for r in rs) / len(rs)
        secs = sum(r["seconds"] for r in rs) / len(rs)
        ops = rs[0]["rates"].keys()
        rates = ", ".join(f"{op} {sum(r['rates'][op] for r in rs) / len(rs):.2f}" for op in ops)
        lines.append(f"| {c} | {len(rs)} | {zero} | {gens:.0f} | {secs:.0f} | {rates} |")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
