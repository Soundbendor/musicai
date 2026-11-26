"""Reproduce the GA of Donnelly and Sheppard (2011): four parts grown from one chord.

Runs :func:`musicai.evo.donnelly2011.run` with the paper's settings (population 1000,
stop when the mean fitness changes by 0.01 or less) for 100 trials, under two readings
of the fitness:

* ``empty=1``: a rule with nothing to check (no leaps, no parallel motion) scores 1,
  MusicAI's default;
* ``empty=0``: such a rule scores 0, which fits the low start of the paper's Fig. 4(a).

A third configuration, ``empty=0 step=0.5``, lets the operator probabilities move five
times as far per child, to see whether crossover then comes to dominate as in Fig. 4(b).

The paper reports a mean of 11.06 generations, a final mean fitness of 2.668 out of 3,
and crossover holding about 97% of the operator probability at the end.

Usage::

    python experiments/reproduce_2011/run.py --trials 100 --workers 16
    python experiments/reproduce_2011/run.py --summarize
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import statistics
import time
from pathlib import Path

from musicai.evo.donnelly2011 import OPERATORS, Config, mutation_rules, run
from musicai.fitness.donnelly2011 import donnelly2011_rules
from musicai.io import to_musicxml

OUT = Path(__file__).parent / "results"
#: name -> (score of a rule with nothing to check, largest step of a probability)
CONFIGS = {"empty=1": (1.0, 0.1), "empty=0": (0.0, 0.1), "empty=0 step=0.5": (0.0, 0.5)}
PAPER = {"generations": 11.06, "final_mean": 2.668, "crossover": 0.97}
RULES = [m.name for m in mutation_rules()]


def _trial(job: tuple[str, int]) -> dict:
    config, seed = job
    empty, step = CONFIGS[config]
    rules = donnelly2011_rules(empty=empty)
    t = time.time()
    result = run(Config(step=step), fitness=rules, seed=seed)
    report = rules.evaluate(result.best)
    if seed < 3:
        OUT.joinpath("scores").mkdir(parents=True, exist_ok=True)
        tag = config.replace("=", "").replace(" ", "_")
        to_musicxml(result.best, OUT / "scores" / f"{tag}_seed{seed}.musicxml")
    last = result.history[-1]
    return {
        "config": config,
        "seed": seed,
        "seconds": round(time.time() - t, 1),
        "generations": result.generations,
        "evaluations": result.evaluations,
        "best": result.fitness,
        "final_mean": last.mean,
        "operators": dict(zip(OPERATORS, last.operators, strict=True)),
        "rules": dict(zip(RULES, last.rules, strict=True)),
        "curve": [[g.best, g.mean, *g.operators] for g in result.history],
        "rule_scores": {r.rule: s for r, s in zip(report.results, report.scores, strict=True)},
        "notes": [len(v) for v in result.best.voices],
        "parts": [str(v) for v in result.best.voices],
    }


def main() -> None:
    """Run the trials, or rebuild the summary."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trials", type=int, default=100)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--configs", nargs="*", default=list(CONFIGS), choices=list(CONFIGS))
    ap.add_argument("--summarize", action="store_true", help="only rebuild summary.md")
    args = ap.parse_args()
    if args.summarize:
        summarize(json.loads((OUT / "runs.json").read_text()))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(c, s) for c in args.configs for s in range(args.trials)]
    old = OUT / "runs.json"
    runs = (
        [r for r in json.loads(old.read_text()) if r["config"] not in args.configs]
        if old.exists()
        else []
    )
    with mp.Pool(args.workers) as pool:
        for r in pool.imap_unordered(_trial, jobs):
            runs.append(r)
            print(
                f"{r['config']} seed {r['seed']}: {r['generations']} gens, "
                f"mean {r['final_mean']:.3f}, best {r['best']:.3f}, "
                f"crossover {r['operators']['crossover']:.2f}, {r['seconds']}s",
                flush=True,
            )
    runs.sort(key=lambda r: (r["config"], r["seed"]))
    (OUT / "runs.json").write_text(json.dumps(runs, indent=1))
    summarize(runs)


def _m(xs: list[float]) -> str:
    sd = statistics.stdev(xs) if len(xs) > 1 else 0.0
    return f"{statistics.mean(xs):.3f} ± {sd:.3f}"


def summarize(runs: list[dict]) -> None:
    """Write ``summary.md``: the paper's numbers next to each configuration's."""
    by = {c: [r for r in runs if r["config"] == c] for c in CONFIGS}
    lines = [
        "| | Trials | Generations | Final mean fitness | Best fitness "
        "| Start mean | Start best | Final crossover rate |",
        "|---|---|---|---|---|---|---|---|",
        f"| paper | 100 | {PAPER['generations']} | {PAPER['final_mean']} | | 1.33 (Fig. 4a) "
        f"| 1.8 (Fig. 4a) | ~{PAPER['crossover']} |",
    ]
    for c, rs in by.items():
        if not rs:
            continue
        lines.append(
            f"| {c} | {len(rs)} | {_m([r['generations'] for r in rs])} "
            f"| {_m([r['final_mean'] for r in rs])} | {_m([r['best'] for r in rs])} "
            f"| {_m([r['curve'][0][1] for r in rs])} | {_m([r['curve'][0][0] for r in rs])} "
            f"| {_m([r['operators']['crossover'] for r in rs])} |"
        )
    lines += ["", "Final operator and mutation-rule probabilities (means):", ""]
    lines += ["| | " + " | ".join(OPERATORS) + " |", "|---" * (len(OPERATORS) + 1) + "|"]
    for c, rs in by.items():
        if rs:
            vals = [statistics.mean(r["operators"][o] for r in rs) for o in OPERATORS]
            lines.append(f"| {c} | " + " | ".join(f"{v:.2f}" for v in vals) + " |")
    lines += ["", "| | " + " | ".join(RULES) + " |", "|---" * (len(RULES) + 1) + "|"]
    for c, rs in by.items():
        if rs:
            vals = [statistics.mean(r["rules"][m] for r in rs) for m in RULES]
            lines.append(f"| {c} | " + " | ".join(f"{v:.2f}" for v in vals) + " |")
    names = list(next(iter(runs))["rule_scores"])
    lines += ["", "Mean rule scores of the best composition:", ""]
    lines += ["| Rule | " + " | ".join(c for c in by if by[c]) + " |"]
    lines += ["|---" * (1 + sum(1 for c in by if by[c])) + "|"]
    for n in names:
        vals = [statistics.mean(r["rule_scores"][n] for r in rs) for rs in by.values() if rs]
        lines.append(f"| {n} | " + " | ".join(f"{v:.3f}" for v in vals) + " |")
    lines += ["", "Notes per part in the best composition (mean):", ""]
    for c, rs in by.items():
        if rs:
            per = [statistics.mean(r["notes"][k] for r in rs) for k in range(4)]
            lines.append(f"- {c}: " + ", ".join(f"{x:.1f}" for x in per))
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
