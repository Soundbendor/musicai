"""R1 step 1: split the training chorales and fit the two n-gram style models.

Half A trains the fitness model and numeral prior the searches use; half B trains the judges
(here the n-gram judge, J-ngram; ``train_net.py`` trains J-net on the same half). The ten
test chorales of the earlier experiments are in neither half. See ``PLAN.md``.

Usage::

    python experiments/judge/prepare.py --workers 4
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import random
from pathlib import Path

from musicai.evo import NumeralPrior
from musicai.fitness import StyleModel, default_viewpoints
from musicai.io import chorales, load_chorale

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
ORDER = 3  # as in experiments/style_fitness
SEED = 2026


def _load(name):
    try:
        s = load_chorale(name)
    except Exception:  # unreadable files are skipped, as in style_fitness
        return name, None
    return name, (s if len(s.voices) == 4 and s.key is not None else None)


def split(names, modes, seed=SEED):
    """Halve ``names`` at random within each mode, so both halves keep the mode mix."""
    rng = random.Random(seed)
    a, b = [], []
    for mode in sorted(set(modes.values())):
        group = sorted(n for n in names if modes[n] == mode)
        rng.shuffle(group)
        half = len(group) // 2
        a += group[:half]
        b += group[half:]
    return sorted(a), sorted(b)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.Pool(args.workers) as pool:
        loaded = dict(pool.map(_load, chorales()))
    train = {n: s for n, s in loaded.items() if s is not None and n not in TEST}
    modes = {n: s.key.mode.value for n, s in train.items()}
    a, b = split(list(train), modes)
    (OUT / "split.json").write_text(
        json.dumps({"seed": SEED, "test": TEST, "A": a, "B": b}, indent=1)
    )
    vps = default_viewpoints()
    for half, names, path in (("A", a, "style_A.json"), ("B", b, "ngram_B.json")):
        model = StyleModel.fit([train[n] for n in names], vps, order=ORDER, folds=5)
        model.save(OUT / path)
        print(f"half {half}: {len(names)} chorales -> {path}", flush=True)
    print({m: sum(modes[n] == m for n in a) for m in set(modes.values())}, "in A", flush=True)
    # The numeral prior is corpus knowledge too, so the searches get one from half A only.
    prior = NumeralPrior.fit([train[n] for n in a], errors="skip")
    prior.save(OUT / "prior_A.json")
    print(f"prior from half A: {prior!r}", flush=True)


if __name__ == "__main__":
    main()
