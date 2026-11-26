"""Compare the revisited GA with the 2011 GA, on one yardstick.

Configurations (each run for ``--trials`` seeds):

* ``revisited``: :func:`musicai.evo.revisited.run` with its defaults (population 300,
  80 generations, operator probabilities fixed at the 2011 starting values);
* ``revisited + credit``: the same, with the probabilities adapted by probability
  matching;
* ``2011``: :func:`musicai.evo.donnelly2011.run` as published (population 1000, stop
  when the mean settles), with the ``empty=0`` reading of its fitness.

Every best composition is also scored with
:func:`musicai.fitness.revisited.revisited_rules`, so the three can be compared on one
scale (0 to 5), along with its length and rule groups.

Usage::

    python experiments/revisited/run.py --trials 20 --workers 8
    python experiments/revisited/run.py --task 7 --trials 20   # one trial (a Slurm array task)
    python experiments/revisited/run.py --collect              # merge one-trial files
    python experiments/revisited/run.py --summarize
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import statistics
import time
from pathlib import Path

from musicai.evo import donnelly2011, revisited
from musicai.fitness.donnelly2011 import donnelly2011_rules
from musicai.fitness.revisited import revisited_rules
from musicai.io import to_musicxml

OUT = Path(__file__).parent / "results"
CONFIGS = ("revisited", "revisited + credit", "2011")
GROUPS = {"melody": (0, 10), "harmony": (10, 13), "rhythm": (13, 15),
          "voice leading": (15, 26), "form": (26, 29)}  # fmt: skip


def _trial(job: tuple[str, int]) -> dict:
    config, seed = job
    t = time.time()
    if config == "2011":
        r = donnelly2011.run(fitness=donnelly2011_rules(empty=0), seed=seed)
        curve = [[g.best, g.mean, *g.operators] for g in r.history]
    else:
        credit = "matching" if config == "revisited + credit" else "none"
        r = revisited.run(revisited.Config(credit=credit), seed=seed)
        curve = [[g.best, g.mean, *g.operators] for g in r.history]
    yard = revisited_rules()
    report = yard.evaluate(r.best)
    s = report.scores
    w = yard.weights
    groups = {k: sum(w[n] * s[n] for n in range(i, j)) for k, (i, j) in GROUPS.items()}
    if seed < 3:
        OUT.joinpath("scores").mkdir(parents=True, exist_ok=True)
        tag = config.replace(" + ", "_").replace(" ", "_")
        to_musicxml(r.best, OUT / "scores" / f"{tag}_seed{seed}.musicxml")
    return {
        "config": config,
        "seed": seed,
        "seconds": round(time.time() - t, 1),
        "generations": r.generations,
        "evaluations": r.evaluations,
        "fitness": r.fitness,
        "yardstick": report.fitness,
        "groups": groups,
        "length": float(max(v.duration.value for v in r.best.voices)),
        "notes": [len(v) for v in r.best.voices],
        "curve": curve,
        "parts": [str(v) for v in r.best.voices],
    }


def main() -> None:
    """Run the trials, or rebuild the summary."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--configs", nargs="*", default=list(CONFIGS), choices=list(CONFIGS))
    ap.add_argument("--summarize", action="store_true", help="only rebuild summary.md")
    ap.add_argument("--task", type=int, help="run job number TASK alone, into results/trials/")
    ap.add_argument("--collect", action="store_true", help="merge results/trials/ into runs.json")
    args = ap.parse_args()
    jobs = [(c, s) for c in args.configs for s in range(args.trials)]
    if args.task is not None:
        r = _trial(jobs[args.task])
        OUT.joinpath("trials").mkdir(parents=True, exist_ok=True)
        name = f"{r['config'].replace(' + ', '_').replace(' ', '_')}_{r['seed']}.json"
        (OUT / "trials" / name).write_text(json.dumps(r))
        return
    if args.collect:
        runs = [json.loads(f.read_text()) for f in sorted((OUT / "trials").glob("*.json"))]
        runs.sort(key=lambda r: (r["config"], r["seed"]))
        (OUT / "runs.json").write_text(json.dumps(runs, indent=1))
        summarize(runs)
        return
    if args.summarize:
        summarize(json.loads((OUT / "runs.json").read_text()))
        return
    OUT.mkdir(parents=True, exist_ok=True)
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
                f"{r['config']} seed {r['seed']}: {r['generations']} gens, yardstick "
                f"{r['yardstick']:.3f}, length {r['length']}, {r['seconds']}s",
                flush=True,
            )
    runs.sort(key=lambda r: (r["config"], r["seed"]))
    (OUT / "runs.json").write_text(json.dumps(runs, indent=1))
    summarize(runs)


def _m(xs: list[float], d: int = 3) -> str:
    sd = statistics.stdev(xs) if len(xs) > 1 else 0.0
    return f"{statistics.mean(xs):.{d}f} ± {sd:.{d}f}"


def summarize(runs: list[dict]) -> None:
    """Write ``summary.md``: each configuration on the revisited yardstick."""
    by = {c: [r for r in runs if r["config"] == c] for c in CONFIGS}
    by = {c: rs for c, rs in by.items() if rs}
    lines = [
        "| | Trials | Generations | Evaluations | Yardstick (0-5) | Length (whole notes) "
        "| " + " | ".join(GROUPS) + " |",
        "|---" * (6 + len(GROUPS)) + "|",
    ]
    for c, rs in by.items():
        lines.append(
            f"| {c} | {len(rs)} | {_m([r['generations'] for r in rs], 1)} "
            f"| {statistics.mean(r['evaluations'] for r in rs):.0f} "
            f"| {_m([r['yardstick'] for r in rs])} | {_m([r['length'] for r in rs], 2)} | "
            + " | ".join(f"{statistics.mean(r['groups'][g] for r in rs):.3f}" for g in GROUPS)
            + " |"
        )
    lines += ["", "Mean operator probabilities (mutation, crossover, inversion, duplication):", ""]
    for c, rs in by.items():
        if c == "2011":
            continue
        for g in (1, 5, 10, 20, 40, 80):
            vals = [statistics.mean(r["curve"][g][2 + k] for r in rs) for k in range(4)]
            lines.append(f"- {c}, generation {g}: " + ", ".join(f"{v:.2f}" for v in vals))
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
