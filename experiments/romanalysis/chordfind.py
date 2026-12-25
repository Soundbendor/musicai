"""Fit and score the context-aware chord model on the When-in-Rome chorales.

Weights are fitted with an averaged structured perceptron. Without ``--test`` the dev
chorales are scored by 5-fold cross-validation; with it, a model fitted on all dev
chorales scores the held-out ones. Reads ``logs/chorales.jsonl`` (``cache_chorales.py``).

    python experiments/romanalysis/chordfind.py [--test] [--epochs N] [--save PATH]
"""

from __future__ import annotations

import argparse
import json
import pickle
import random
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from eval_wir import changes, fill_unread, predicted, sample

from musicai._analysis.chordfinding import Slot, decode, pcs_of, slots, transition
from musicai._analysis.keyfinding import find_keys
from musicai.fitness.context import Context
from musicai.io import load_chorale

LOGS = Path(__file__).parent / "logs"
CACHE = LOGS / "chordfind.pkl"


def extract() -> list[dict]:
    """Return each cached chorale's slots, analyst chords and rule-based reading."""
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    out = []
    for text in (LOGS / "chorales.jsonl").read_text().splitlines():
        record = json.loads(text)
        ctx = Context(load_chorale(record["name"]))
        line = slots(ctx, find_keys(ctx))
        gold = [(Fraction(r[0]), (r[3], frozenset(r[4]))) for r in record["gold"]]
        old = predicted(ctx)
        onsets = [t for t, _ in old]
        keep = [i for i, s in enumerate(line) if s is not None]
        out.append(
            {
                "name": record["name"],
                "test": record["test"],
                "onsets": [onsets[i] for i in keep],
                "slots": [line[i] for i in keep],
                "gold": gold,
                "old": old,
            }
        )
    CACHE.write_bytes(pickle.dumps(out))
    return out


def oracle(piece: dict) -> list[int]:
    """Return the candidate nearest the analyst's chord at each slot."""
    onsets = piece["onsets"]
    end = max(piece["gold"][-1][0], onsets[-1]) + 1
    grid = sample(piece["gold"], end)
    out = []
    for t, slot in zip(onsets, piece["slots"], strict=True):
        want = grid[min(int(t * 8), len(grid) - 1)]

        def fit(k: int, want=want, slot=slot) -> tuple[bool, bool, float]:
            label = slot.candidates[k]
            if want is None:
                return False, False, 0.0
            pcs = pcs_of(label)
            overlap = len(pcs & want[1]) / len(pcs | want[1])
            return pcs == want[1], label[0] == want[0], overlap

        out.append(max(range(len(slot.candidates)), key=fit))
    return out


def features(line: list[Slot], path: list[int]) -> list[str]:
    """Return every feature a path uses."""
    out: list[str] = []
    for n, (slot, k) in enumerate(zip(line, path, strict=True)):
        out.extend(slot.local[k])
        if n:
            prev = line[n - 1].candidates[path[n - 1]]
            out.extend(transition(prev, slot.candidates[k], slot))
    return out


def train(pieces: list[dict], epochs: int) -> dict[str, float]:
    """Fit weights with an averaged structured perceptron."""
    weights: defaultdict[str, float] = defaultdict(float)
    summed: defaultdict[str, float] = defaultdict(float)
    targets = [oracle(p) for p in pieces]
    order = list(range(len(pieces)))
    rng = random.Random(0)
    seen = 1
    for _ in range(epochs):
        rng.shuffle(order)
        for n in order:
            line = pieces[n]["slots"]
            got = decode(line, weights)
            if got != targets[n]:
                for names, sign in ((features(line, targets[n]), 1), (features(line, got), -1)):
                    for name in names:
                        weights[name] += sign
                        summed[name] += sign * seen
            seen += 1
    return {f: w - summed[f] / seen for f, w in weights.items()}


def score(pieces: list[dict], weights: dict[str, float] | None) -> dict[str, int]:
    """Count agreement with the analysts (``None`` weights scores the rule-based reading)."""
    t = dict.fromkeys(("n", "root", "pcs", "hit", "pred", "gold", "missed7", "added7"), 0)
    for piece in pieces:
        if weights is None:
            line = fill_unread(piece["old"])
        else:
            path = decode(piece["slots"], weights)
            line = [
                (onset, (slot.candidates[k][0], pcs_of(slot.candidates[k])))
                for onset, slot, k in zip(piece["onsets"], piece["slots"], path, strict=True)
            ]
        end = max(piece["gold"][-1][0], piece["old"][-1][0]) + 1
        tally(t, line, piece["gold"], end)
    return t


def tally(t: dict[str, int], line: list, gold: list, end: Fraction) -> None:
    """Add one piece's agreement between a reading and the analyst's to ``t``."""
    for g, w in zip(sample(line, end), sample(gold, end), strict=True):
        if w is None:
            continue
        t["n"] += 1
        t["root"] += g is not None and g[0] == w[0]
        t["pcs"] += g is not None and g[1] == w[1]
        if g is not None and g[0] == w[0]:
            t["missed7"] += g[1] < w[1]
            t["added7"] += w[1] < g[1]
    got, want = changes(line), changes([e for e in gold if e[1] is not None])
    t["hit"] += len(got & want)
    t["pred"] += len(got)
    t["gold"] += len(want)


def show(name: str, t: dict[str, int]) -> None:
    """Print one row of figures."""
    print(
        f"{name} | root {t['root'] / t['n']:.3f} | chord {t['pcs'] / t['n']:.3f} | "
        f"change P {t['hit'] / t['pred']:.3f} R {t['hit'] / t['gold']:.3f} | "
        f"pred/gold {t['pred'] / t['gold']:.2f} | 7th missed {t['missed7'] / t['n']:.3f} "
        f"added {t['added7'] / t['n']:.3f}",
        flush=True,
    )


def main() -> None:
    """Fit, score and optionally save the weights."""
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--test", action="store_true")
    args.add_argument("--epochs", type=int, default=8)
    args.add_argument("--save", type=Path)
    opts = args.parse_args()
    pieces = extract()
    dev = [p for p in pieces if not p["test"]]
    if opts.test:
        held = [p for p in pieces if p["test"]]
        weights = train(dev, opts.epochs)
        show(f"rules ({len(held)} held out)", score(held, None))
        show("model", score(held, weights))
    else:
        show(f"rules ({len(dev)} dev)", score(dev, None))
        total: dict[str, int] = defaultdict(int)
        for fold in range(5):
            weights = train([p for i, p in enumerate(dev) if i % 5 != fold], opts.epochs)
            for k, v in score(dev[fold::5], weights).items():
                total[k] += v
        show(f"model, 5-fold, {opts.epochs} epochs", total)
    if opts.save:
        opts.save.write_text(json.dumps(train(dev, opts.epochs), sort_keys=True))


if __name__ == "__main__":
    main()
