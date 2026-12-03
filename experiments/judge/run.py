"""R1 step 4: rerun the key searches with the half-A fitness model (``PLAN.md``, step 5).

Every configuration of M4 and ``progression_fixes`` that matters for the comparison, on
the ten test chorales, three seeds each, with the M4 settings (population 100, 300
generations, crossover anywhere). Style comes from ``style_A.json`` and the numeral prior
from ``prior_A.json``, both fitted on half A only; the judges never saw half A.

Every result is saved as a pickled ``Score`` (for the judges) and MusicXML (to look at).
NSGA-II runs save the front member with the lowest surprisal at most five violations,
which is how the gallery compares methods.

Usage::

    python experiments/judge/run.py --task 0       # 0-239
    # then score.py scores every result with the judges
"""

from __future__ import annotations

import argparse
import json
import pickle
import time
from pathlib import Path

from musicai.evo import (
    FixedRhythmVoices,
    GAConfig,
    GeneticAlgorithm,
    NumeralPrior,
    OnePoint,
    ProgressionOnePoint,
    ProgressionVoicing,
)
from musicai.fitness import Context, PhraseCadence, RuleSet, StyleModel, chorale_rules
from musicai.io import load_chorale, to_musicxml

HERE = Path(__file__).parent
OUT = HERE / "results"
# name: (genome, init, prior, interior cadences, style, search)
CONFIGS = {
    "rules": ("fixed", "tonic", False, False, False, "ga"),
    "style": ("fixed", "tonic", False, False, True, "ga"),
    "prog-rules": ("prog", "tonic", False, False, False, "ga"),
    "prog-style": ("prog", "tonic", False, False, True, "ga"),
    "AC-rules": ("prog", "harmonic", True, True, False, "ga"),
    "AC-style": ("prog", "harmonic", True, True, True, "ga"),
    "pareto-prog": ("prog", "tonic", False, False, True, "nsga2"),
    "pareto-AC": ("prog", "harmonic", True, True, True, "nsga2"),
}
SEEDS = 3
LEVEL = 5  # NSGA-II: the lowest-bits member with at most this many violations


def tasks():
    split = json.loads((OUT / "split.json").read_text())
    return [(n, c, s) for c in CONFIGS for n in split["test"] for s in range(SEEDS)]


def measure(score, style):
    """What the fitness side sees: eighteen-rule violations, cadence failures, bits."""
    rules18 = chorale_rules(aggregate="penalty", interior_cadences=False)
    x = style.cross_entropy(Context(score))
    return {
        "violations": len(rules18.evaluate(score).violations),
        "cadence_failures": len(PhraseCadence()(score).violations),
        "bits_A": sum(x.values()) / len(x),
    }


def one(task, population, generations):
    name, config, seed = tasks()[task]
    kind, init, use_prior, cadences, use_style, search = CONFIGS[config]
    style = StyleModel.load(OUT / "style_A.json")
    bach = load_chorale(name)
    prior = NumeralPrior.load(OUT / "prior_A.json") if use_prior else None
    if kind == "fixed":
        genome = FixedRhythmVoices(bach)
        crossover = OnePoint("any")
    else:
        genome = ProgressionVoicing(bach, prior=prior)
        crossover = ProgressionOnePoint("any")
    rules = chorale_rules(interior_cadences=cadences)
    t = time.time()
    if search == "ga":
        fitness = RuleSet([*rules, *style.rules()]) if use_style else rules
        result = GeneticAlgorithm(
            genome,
            fitness,
            GAConfig(population=population, generations=generations, init=init),
            crossover=crossover,
            seed=seed,
        ).run()
        best, extra = result.best, {"evaluations": result.evaluations}
    else:
        from musicai.evo.pymoo import run, surprisal, violations  # noqa: PLC0415

        front = run(
            genome,
            {"violations": violations(rules), "bits": surprisal(style)},
            population=population,
            generations=generations,
            init=init,
            crossover=crossover,
            seed=seed,
        )
        ok = [m for m in front if m.objectives["violations"] <= LEVEL] or [front[0]]
        best = min(ok, key=lambda m: m.objectives["bits"]).score
        extra = {"evaluations": front.evaluations, "front": front.table()}
    row = {"task": task, "chorale": name, "config": config, "seed": seed}
    row.update(measure(best, style), seconds=round(time.time() - t, 1), **extra)
    for sub in ("runs", "scores"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    (OUT / "runs" / f"{task:03d}.json").write_text(json.dumps(row))
    with (OUT / "scores" / f"{task:03d}.pkl").open("wb") as f:
        pickle.dump(best, f)
    to_musicxml(best, OUT / "scores" / f"{task:03d}.musicxml")
    print(json.dumps({k: row[k] for k in ("chorale", "config", "seed", "violations")}), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("phase", nargs="?", default="run", choices=["run"])
    ap.add_argument("--task", type=int, required=True)
    ap.add_argument("--population", type=int, default=100)
    ap.add_argument("--generations", type=int, default=300)
    a = ap.parse_args()
    one(a.task, a.population, a.generations)


if __name__ == "__main__":
    main()
