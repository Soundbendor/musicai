"""Statistical (style) fitness for the chorale harmonizer.

Three phases:

``fit``
    Loads the four-voice Bach chorales, holds out the ten used by
    ``experiments/chorale_harmonizer`` (the test set), compares n-gram orders 1-5 by
    cross-validated and held-out cross-entropy, and saves a style model of the chosen
    order fitted to the training chorales (``results/style_model.json``), and scores the
    ten test chorales (Bach's own harmonizations).

``ga``
    One task of the comparison: a chorale, a configuration and a seed (tasks 0-59 with
    ``FixedRhythmVoices``, 60-119 the same with ``ProgressionVoicing``). ``rules`` is the
    harmonizer's ``ratio`` configuration (the 18 chorale rules); ``style`` adds the five
    ``Likelihood`` rules of the style model, each with weight 1, to the same rule set. The
    GA settings are the harmonizer's (population 100, 300 generations, tonic start,
    crossover at any note).

``summarize``
    Builds ``results/summary.md`` from the outputs of the other two.

Usage::

    python experiments/style_fitness/run.py fit --workers 4
    python experiments/style_fitness/run.py ga --task 0          # 0-59
    python experiments/style_fitness/run.py summarize
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import multiprocessing as mp
import time
from pathlib import Path

from musicai.evo import (
    FixedRhythmVoices,
    GAConfig,
    GeneticAlgorithm,
    OnePoint,
    ProgressionOnePoint,
    ProgressionVoicing,
)
from musicai.fitness import (
    Context,
    RuleSet,
    StyleModel,
    chorale_rules,
    default_viewpoints,
)
from musicai.io import chorales, load_chorale, to_musicxml

HERE = Path(__file__).parent
OUT = HERE / "results"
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
CONFIGS = ("rules", "style")
# Added after the first 60 runs: the same two fitnesses with the ProgressionVoicing genome.
PROG_CONFIGS = ("prog-rules", "prog-style")
SEEDS = 3
ORDERS = (1, 2, 3, 4, 5)
ORDER = 3


def _load(name):
    try:
        s = load_chorale(name)
    except Exception as e:  # report and skip unreadable files
        return name, None, repr(e)
    return name, (s if len(s.voices) == 4 else None), None


def fit(workers):
    OUT.mkdir(parents=True, exist_ok=True)
    t = time.time()
    with mp.Pool(workers) as pool:
        loaded = pool.map(_load, chorales())
    scores = {n: s for n, s, _ in loaded if s is not None}
    errors = {n: e for n, _, e in loaded if e is not None}
    train = [s for n, s in scores.items() if n not in TEST]
    test = [scores[n] for n in TEST]
    print(
        f"loaded {len(scores)} four-voice chorales ({len(errors)} errors) "
        f"in {time.time() - t:.0f}s; {len(train)} train, {len(test)} test",
        flush=True,
    )

    vps = default_viewpoints()
    train_ctx = [Context(s) for s in train]
    test_ctx = [Context(s) for s in test]
    orders = {}
    for order in ORDERS:
        t = time.time()
        style = StyleModel.fit(train, vps, order=order, folds=5)
        row = {"cv": style.heldout}
        row["test"] = {
            vp.label: style.model(vp.label).cross_entropy(
                [s for c in test_ctx for s in vp.symbols(c)]
            )
            for vp in vps
        }
        orders[order] = row
        print(
            f"order {order}: {time.time() - t:.0f}s",
            {k: round(v, 3) for k, v in row["test"].items()},
            flush=True,
        )
        if order == ORDER:
            style.save(OUT / "style_model.json")
            chosen = style

    vocab = {vp.label: len(chosen.model(vp.label).vocabulary) for vp in vps}
    tokens = {vp.label: sum(len(s) for c in train_ctx for s in vp.symbols(c)) for vp in vps}
    bach = [score_row(n, scores[n], chosen) for n in TEST]
    (OUT / "fit.json").write_text(
        json.dumps(
            {
                "n_train": len(train),
                "errors": errors,
                "orders": orders,
                "order": ORDER,
                "thresholds": chosen.thresholds,
                "vocabulary": vocab,
                "tokens": tokens,
                "bach": bach,
            },
            indent=1,
        )
    )


def score_row(name, score, style):
    rules = RuleSet([*chorale_rules(interior_cadences=False), *style.rules()])
    report = rules.evaluate(score)
    chorale = chorale_rules(aggregate="penalty", interior_cadences=False).evaluate(score)
    return {
        "chorale": name,
        "violations": len(chorale.violations),
        "by_rule": {r.rule: len(r) for r in chorale if len(r)},
        "style_violations": {r.rule: len(r) for r in report if r.rule.startswith("style-")},
        "style_scores": {r.rule: r.score for r in report if r.rule.startswith("style-")},
        "xent": style.cross_entropy(score),
    }


def tasks():
    first = [(n, c, s) for n in TEST for c in CONFIGS for s in range(SEEDS)]
    return first + [(n, c, s) for n in TEST for c in PROG_CONFIGS for s in range(SEEDS)]


def ga(task, population, generations):
    name, config, seed = tasks()[task]
    style = StyleModel.load(OUT / "style_model.json")
    bach = load_chorale(name)
    progression = config.startswith("prog-")
    genome = ProgressionVoicing(bach) if progression else FixedRhythmVoices(bach)
    rules = chorale_rules(interior_cadences=False)
    if config.endswith("style"):
        rules = RuleSet([*rules, *style.rules()])
    alg = GeneticAlgorithm(
        genome,
        rules,
        GAConfig(population=population, generations=generations, init="tonic"),
        crossover=ProgressionOnePoint("any") if progression else OnePoint("any"),
        seed=seed,
    )
    t = time.time()
    result = alg.run()
    row = score_row(name, result.best, style)
    row.update(
        config=config,
        seed=seed,
        seconds=round(time.time() - t, 1),
        evaluations=result.evaluations,
        fitness=result.history[-1].best,
    )
    if progression:
        row["numerals"] = list(result.genotype[0])
    runs = OUT / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{task:02d}.json").write_text(json.dumps(row, indent=1))
    if seed == 0:
        (OUT / "scores").mkdir(exist_ok=True)
        to_musicxml(result.best, OUT / "scores" / f"{name.split('/')[-1]}_{config}.musicxml")
    print(json.dumps(row), flush=True)


def _mean(xs):
    xs = [x for x in xs if not math.isnan(x)]
    return sum(xs) / len(xs) if xs else math.nan


def summarize():
    info = json.loads((OUT / "fit.json").read_text())
    labels = list(info["thresholds"])
    lines = [
        "# Style fitness: results",
        "",
        f"Style model: n-grams of order {info['order']}, fitted to {info['n_train']} "
        "four-voice chorales (the ten test chorales held out), thresholds at the 90th "
        "percentile of 5-fold held-out surprisal.",
        "",
        "## Choosing the order",
        "",
        "Mean bits per token: 5-fold cross-validation on the training chorales / the ten "
        "test chorales.",
        "",
        "| Order | " + " | ".join(labels) + " |",
        "|---|" + "---|" * len(labels),
    ]
    for order, row in info["orders"].items():
        cells = [f"{row['cv'][k]:.2f} / {row['test'][k]:.2f}" for k in labels]
        lines.append(f"| {order} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "| Viewpoint | Vocabulary | Training tokens | Threshold (bits) |",
        "|---|---|---|---|",
    ]
    for k in labels:
        lines.append(
            f"| {k} | {info['vocabulary'][k]} | {info['tokens'][k]} | {info['thresholds'][k]:.2f} |"
        )
    runs = [json.loads(p.read_text()) for p in sorted((OUT / "runs").glob("*.json"))]
    groups = {"Bach": info["bach"]}
    for c in CONFIGS + PROG_CONFIGS:
        groups[f"GA: {c}"] = [r for r in runs if r["config"] == c]
    lines += [
        "",
        "## Harmonizations",
        "",
        "Mean over the ten test chorales (and three seeds for the GA). *Violations* counts "
        "chorale-rule violations; the other columns are mean bits per token under the "
        "style model (lower is more Bach-like).",
        "",
        "| Source | Runs | Violations | " + " | ".join(labels) + " | Style rule score |",
        "|---|---|---|" + "---|" * len(labels) + "---|",
    ]
    for g, rows in groups.items():
        if not rows:
            continue
        cells = [f"{_mean([r['xent'][k] for r in rows]):.2f}" for k in labels]
        style_score = _mean([_mean(list(r["style_scores"].values())) for r in rows])
        lines.append(
            f"| {g} | {len(rows)} | {_mean([r['violations'] for r in rows]):.1f} | "
            + " | ".join(cells)
            + f" | {style_score:.3f} |"
        )
    if runs:
        secs = collections.defaultdict(list)
        for r in runs:
            secs[r["config"]].append(r["seconds"])
        lines += [
            "",
            "Mean seconds per run: "
            + ", ".join(f"{c} {_mean(v):.0f}" for c, v in secs.items())
            + ".",
        ]
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["fit", "ga", "summarize"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--task", type=int)
    ap.add_argument("--population", type=int, default=100)
    ap.add_argument("--generations", type=int, default=300)
    args = ap.parse_args()
    if args.phase == "fit":
        fit(args.workers)
    elif args.phase == "ga":
        ga(args.task, args.population, args.generations)
    else:
        summarize()


if __name__ == "__main__":
    main()
