"""Fixing the chords-first genome's harmony: a Bach prior (A) and a cadence rule (C).

M4 found that ``ProgressionVoicing`` harmonizations lean on the tonic (about 45 percent
of chords against Bach's 21) and rarely approach a phrase ending from its dominant
(``calibrate.py``: 39 to 56 percent of interior cadences have no cadential root motion,
Bach 5 percent). Two fixes, tested apart and together:

A. A :class:`~musicai.evo.NumeralPrior` fitted to the training chorales biases the
   genome's chord choices toward Bach's progressions (with a harmonic start, since a
   tonic start would undo it; ``harm`` is the harmonic start without the prior).
C. :class:`~musicai.fitness.PhraseCadence` is added to the fitness.

Phases::

    python experiments/progression_fixes/run.py fit --workers 4   # the prior + Bach rows
    python experiments/progression_fixes/run.py ga --task 0       # tasks 0-209
    python experiments/progression_fixes/run.py summarize

The GA settings are M4's (population 100, 300 generations, crossover at any note); the
style model is the one fitted in ``experiments/style_fitness``.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import multiprocessing as mp
import statistics
import time
from pathlib import Path

from musicai.evo import (
    HOLD,
    GAConfig,
    GeneticAlgorithm,
    NumeralPrior,
    ProgressionOnePoint,
    ProgressionVoicing,
)
from musicai.fitness import (
    Context,
    PhraseCadence,
    RuleSet,
    StyleModel,
    chorale_rules,
)
from musicai.fitness.context import HarmonicFunction
from musicai.io import chorales, load_chorale, to_musicxml

HERE = Path(__file__).parent
OUT = HERE / "results"
STYLE = HERE.parent / "style_fitness" / "results" / "style_model.json"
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
# name: (init, prior, cadence rule, style rules)
CONFIGS = {
    "base": ("tonic", False, False, False),
    "harm": ("harmonic", False, False, False),
    "A": ("harmonic", True, False, False),
    "C": ("tonic", False, True, False),
    "A+C": ("harmonic", True, True, False),
    "style-base": ("tonic", False, False, True),
    "style-A+C": ("harmonic", True, True, True),
}
SEEDS = 3
TONIC = {"I", "i"}
MARKER = "<!-- Written by hand below; summarize keeps it. -->"
DOMINANT = {"V", "V7", "viio", "viio7"}


def _load(name):
    try:
        s = load_chorale(name)
    except Exception:  # unreadable files are skipped, as in style_fitness
        return name, None
    return name, (s if len(s.voices) == 4 else None)


def fit(workers):
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.Pool(workers) as pool:
        loaded = dict(pool.map(_load, chorales()))
    train = [s for n, s in loaded.items() if s is not None and n not in TEST]
    prior = NumeralPrior.fit(train, errors="skip")
    used = sum(1 for _ in _encodable(train))
    prior.save(OUT / "numeral_prior.json")
    style = StyleModel.load(STYLE)
    bach = []
    for n in TEST:
        s = loaded[n]
        row = measure(s, style)
        row["chorale"] = n
        row["numerals"] = list(ProgressionVoicing(s).encode(s)[0])
        bach.append(row)
    (OUT / "bach.json").write_text(
        json.dumps({"n_train": len(train), "n_prior": used, "bach": bach}, indent=1)
    )
    print(f"prior from {used} of {len(train)} training chorales: {prior!r}", flush=True)


def _encodable(scores):
    for s in scores:
        try:
            ProgressionVoicing(s).encode(s)
        except ValueError:
            continue
        yield s


def measure(score, style):
    """Violations, cadences, functions, bass register and style bits of one score."""
    ctx = Context(score)
    chorale = chorale_rules(aggregate="penalty", interior_cadences=False).evaluate(score)
    cad = PhraseCadence().check(ctx)
    funcs = collections.Counter()
    prev = None
    for i, h in enumerate(ctx.harmonies):
        if not ctx.full[i] or h is None or (h.root, h.quality) == prev:
            continue
        prev = (h.root, h.quality)
        funcs[ctx.functions[i].value] += 1
    xent = style.cross_entropy(ctx)
    return {
        "violations": len(chorale.violations),
        "by_rule": {r.rule: len(r) for r in chorale if len(r)},
        "cadence_violations": len(cad.violations),
        "cadences": cad.opportunities,
        "functions": dict(funcs),
        "bass_median": statistics.median(float(p.semitones) for p in score.voices[-1].pitches),
        "xent": xent,
        "bits": sum(xent.values()) / len(xent),
    }


def tasks():
    return [(n, c, s) for c in CONFIGS for n in TEST for s in range(SEEDS)]


def ga(task, population, generations):
    name, config, seed = tasks()[task]
    init, use_prior, cadence, use_style = CONFIGS[config]
    style = StyleModel.load(STYLE)
    bach = load_chorale(name)
    prior = NumeralPrior.load(OUT / "numeral_prior.json") if use_prior else None
    genome = ProgressionVoicing(bach, prior=prior)
    rules = list(chorale_rules(interior_cadences=cadence))
    if use_style:
        rules += list(style.rules())
    alg = GeneticAlgorithm(
        genome,
        RuleSet(rules),
        GAConfig(population=population, generations=generations, init=init),
        crossover=ProgressionOnePoint("any"),
        seed=seed,
    )
    t = time.time()
    result = alg.run()
    row = measure(result.best, style)
    row.update(
        chorale=name,
        config=config,
        seed=seed,
        seconds=round(time.time() - t, 1),
        evaluations=result.evaluations,
        fitness=result.history[-1].best,
        numerals=list(result.genotype[0]),
    )
    runs = OUT / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{task:03d}.json").write_text(json.dumps(row, indent=1))
    if seed == 0:
        (OUT / "scores").mkdir(exist_ok=True)
        stem = f"{name.split('/')[-1]}_{config}"
        to_musicxml(result.best, OUT / "scores" / f"{stem}.musicxml")
    print(json.dumps({k: row[k] for k in ("chorale", "config", "seed", "violations")}), flush=True)


def _mean(xs):
    xs = [x for x in xs if not (isinstance(x, float) and math.isnan(x))]
    return sum(xs) / len(xs) if xs else math.nan


def shares(numeral_lists):
    """Percent of sounding chords (holds left out) that are tonic and dominant."""
    c = collections.Counter(n for ns in numeral_lists for n in ns if n != HOLD)
    total = sum(c.values()) or 1
    tonic = 100 * sum(v for k, v in c.items() if k in TONIC) / total
    dominant = 100 * sum(v for k, v in c.items() if k in DOMINANT) / total
    holds = sum(n == HOLD for ns in numeral_lists for n in ns)
    return tonic, dominant, 100 * holds / max(1, sum(len(ns) for ns in numeral_lists))


def _row(label, rows):
    tonic, dominant, holds = shares([r["numerals"] for r in rows])
    cad = sum(r["cadence_violations"] for r in rows) / max(1, sum(r["cadences"] for r in rows))
    fn = collections.Counter()
    for r in rows:
        fn.update(r["functions"])
    ft = sum(fn.values()) or 1
    return (
        f"| {label} | {len(rows)} | {_mean([r['violations'] for r in rows]):.1f} | "
        f"{100 * cad:.0f} | {tonic:.0f} | {dominant:.0f} | {holds:.0f} | "
        f"{100 * fn[HarmonicFunction.TONIC.value] / ft:.0f} / "
        f"{100 * fn[HarmonicFunction.DOMINANT.value] / ft:.0f}"
        f" | {_mean([r['bass_median'] for r in rows]):.1f}"
        f" | {_mean([r['bits'] for r in rows]):.2f} |"
    )


def summarize():
    bach = json.loads((OUT / "bach.json").read_text())
    runs = [json.loads(p.read_text()) for p in sorted((OUT / "runs").glob("*.json"))]
    lines = [
        "# Fixing the chords-first harmony: Bach prior (A) and phrase-cadence rule (C)",
        "",
        f"Prior fitted to the {bach['n_prior']} of {bach['n_train']} training chorales the "
        "genome can encode; ten held-out test chorales, "
        "three seeds each; GA as in M4 (population 100, 300 generations). Columns: chorale-rule "
        "violations per chorale (the 18 rules); *Cadence fail* = percent of interior phrase "
        "endings without cadential root motion (`PhraseCadence`); *Tonic* and *Dominant* = "
        "percent of chosen chords (holds left out) that are I/i and V/V7/vii°; *Holds* = "
        "percent of melody notes holding the chord; *T / D* = tonic and dominant shares of "
        "harmony changes as the fitness context analyzes them; *Bass* = median bass pitch "
        "(MIDI; 50 = D3); *Bits* = mean bits per token under the style model.",
        "",
        "| Source | Runs | Violations | Cadence fail | Tonic | Dominant | Holds | T / D | Bass "
        "| Bits |",
        "|---|---|---|---|---|---|---|---|---|---|",
        _row("Bach", bach["bach"]),
    ]
    for c in CONFIGS:
        rows = [r for r in runs if r["config"] == c]
        if rows:
            lines.append(_row(c, rows))
    secs = {c: _mean([r["seconds"] for r in runs if r["config"] == c]) for c in CONFIGS}
    lines += ["", "Mean seconds per run: " + ", ".join(f"{c} {v:.0f}" for c, v in secs.items())]
    old = (OUT / "summary.md").read_text() if (OUT / "summary.md").exists() else ""
    notes = old[old.index(MARKER) :] if MARKER in old else MARKER + "\n"
    (OUT / "summary.md").write_text("\n".join(lines) + "\n\n" + notes)
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--workers", type=int, default=4)
    g = sub.add_parser("ga")
    g.add_argument("--task", type=int, required=True)
    g.add_argument("--population", type=int, default=100)
    g.add_argument("--generations", type=int, default=300)
    sub.add_parser("summarize")
    a = ap.parse_args()
    if a.cmd == "fit":
        fit(a.workers)
    elif a.cmd == "ga":
        ga(a.task, a.population, a.generations)
    else:
        summarize()


if __name__ == "__main__":
    main()
