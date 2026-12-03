"""R2: R1's pipeline on a fresh split, with twenty test chorales and ten seeds (``PLAN.md``).

R2 reuses R1's scripts in ``experiments/judge`` unchanged and points them at
``experiments/representation/results``. The ten R1 test chorales stay test chorales; ten
more are drawn from the training pool, so the halves A and B, every model fitted on them
and the J-net judges are new.

Usage (``musicai-judge`` env for ``prepare``, ``train``, ``validate``, ``score``; either
env for ``run``)::

    python experiments/representation/r2.py prepare --workers 4
    python experiments/representation/r2.py train --seed 0          # 0-2, one GPU each
    python experiments/representation/r2.py validate
    python experiments/representation/r2.py run --task 0            # 0-1599
    python experiments/representation/r2.py score
    python experiments/representation/stats.py experiments/representation/results
"""

from __future__ import annotations

import importlib
import json
import multiprocessing as mp
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "results"
sys.path.insert(0, str(HERE.parent / "judge"))

SEED = 2027  # R1 used 2026
NEW_TEST = 10
SEEDS = 10


def prepare(workers: int) -> None:
    """Draw ten more test chorales, split the rest into halves, fit the models."""
    import prepare as base  # noqa: PLC0415
    from net import grid  # noqa: PLC0415

    from musicai.evo import NumeralPrior  # noqa: PLC0415
    from musicai.fitness import StyleModel, default_viewpoints  # noqa: PLC0415
    from musicai.io import chorales  # noqa: PLC0415

    OUT.mkdir(parents=True, exist_ok=True)
    names = list(chorales())
    with mp.Pool(workers) as pool:
        loaded = dict(pool.map(base._load, names))
    pool_ = sorted(n for n, s in loaded.items() if s is not None and n not in base.TEST)
    # New test chorales must also fit J-net's grid, so every judge can score them.
    candidates = [n for n in pool_ if grid(loaded[n]) is not None]
    new = sorted(random.Random(SEED).sample(candidates, NEW_TEST))
    test = [*base.TEST, *new]
    train = {n: loaded[n] for n in pool_ if n not in new}
    modes = {n: s.key.mode.value for n, s in train.items()}
    a, b = base.split(list(train), modes, seed=SEED)
    (OUT / "split.json").write_text(
        json.dumps({"seed": SEED, "test": test, "new_test": new, "A": a, "B": b}, indent=1)
    )
    print(f"{len(test)} test ({len(new)} new), {len(a)} in A, {len(b)} in B", flush=True)
    vps = default_viewpoints()
    for half, group, path in (("A", a, "style_A.json"), ("B", b, "ngram_B.json")):
        model = StyleModel.fit([train[n] for n in group], vps, order=base.ORDER, folds=5)
        model.save(OUT / path)
        print(f"half {half}: {len(group)} chorales -> {path}", flush=True)
    prior = NumeralPrior.fit([train[n] for n in a], errors="skip")
    prior.save(OUT / "prior_A.json")
    print(f"prior from half A: {prior!r}", flush=True)


def _validation_table() -> None:
    """Rewrite R1's validation table for twenty chorales (pass: Bach wins on 90%)."""
    from validate import CORRUPTIONS  # noqa: PLC0415

    saved = json.loads((OUT / "validation.json").read_text())
    rows = saved["rows"]
    test = json.loads((OUT / "split.json").read_text())["test"]
    judges = [k for k in rows[0] if k not in ("chorale", "version")]
    lines = [
        f"# Judge validation: Bach against corrupted Bach ({len(test)} test chorales)",
        "",
        "Mean bits (lower is more Bach-like). *Wins*: chorales where Bach scores better than "
        "every corruption; a judge passes with wins on at least 90% of the chorales and "
        "`random` rated worst. J-net counts note onsets of the alto, tenor and bass.",
        "",
        "| Judge | Bach | " + " | ".join(CORRUPTIONS) + " | Wins | Passes |",
        "|---|---|" + "---|" * len(CORRUPTIONS) + "---|---|",
    ]
    verdict = {}
    for j in judges:
        mean = {
            v: statistics.mean(r[j] for r in rows if r["version"] == v and r[j] is not None)
            for v in ("bach", *CORRUPTIONS)
        }
        wins = 0
        for name in test:
            by = {r["version"]: r[j] for r in rows if r["chorale"] == name}
            if all(by[c] is not None and by["bach"] < by[c] for c in CORRUPTIONS):
                wins += 1
        verdict[j] = wins >= 0.9 * len(test) and mean["random"] == max(mean.values())
        lines.append(
            f"| {j} | {mean['bach']:.3f} | "
            + " | ".join(f"{mean[c]:.3f}" for c in CORRUPTIONS)
            + f" | {wins}/{len(test)} | {'yes' if verdict[j] else 'no'} |"
        )
    (OUT / "validation.json").write_text(json.dumps({"rows": rows, "passes": verdict}, indent=1))
    (OUT / "validation.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in ("prepare", "train", "validate", "run", "score"):
        sys.exit(__doc__)
    step, rest = sys.argv[1], sys.argv[2:]
    if step == "prepare":
        workers = int(rest[rest.index("--workers") + 1]) if "--workers" in rest else 4
        prepare(workers)
        return
    module = importlib.import_module("train_net" if step == "train" else step)
    module.OUT = OUT  # R1's scripts read and write OUT; R2 has its own
    if step == "run":
        module.SEEDS = SEEDS  # tasks() reads it: 8 configurations x 20 chorales x 10 seeds
    sys.argv = [f"{step}.py", *rest]
    module.main()
    if step == "validate":
        _validation_table()
    if step == "score":
        summary = OUT / "summary.md"
        summary.write_text(
            summary.read_text().replace(
                "Ten test chorales, three seeds per configuration",
                f"Twenty test chorales, {SEEDS} seeds per configuration",
            )
        )


if __name__ == "__main__":
    main()
