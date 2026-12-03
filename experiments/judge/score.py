"""R1 step 5: score every rerun and Bach with every judge, and summarize.

Judges (``PLAN.md``): J-net (mean over the trained seeds, bits of lower-voice note onsets),
J-ngram (the n-gram style model of half B). For reference, the half-A fitness model's bits
as the searches saw them. Writes ``results/judged.json`` and ``results/summary.md``.

Usage (``musicai-judge`` env, one GPU)::

    python experiments/judge/score.py
"""

from __future__ import annotations

import json
import math
import pickle
import statistics
from pathlib import Path

import torch
from net import judge_bits, load
from run import CONFIGS
from validate import ngram_bits

from musicai.fitness import StyleModel
from musicai.io import load_chorale

HERE = Path(__file__).parent
OUT = HERE / "results"


def _mean(xs):
    xs = [x for x in xs if x is not None and not math.isnan(x)]
    return statistics.mean(xs) if xs else math.nan


def _rank(values):
    order = sorted(values, key=lambda k: values[k])
    return {k: i + 1 for i, k in enumerate(order)}


def spearman(a, b):
    keys = sorted(a)
    ra, rb = _rank(a), _rank(b)
    n = len(keys)
    d2 = sum((ra[k] - rb[k]) ** 2 for k in keys)
    return 1 - 6 * d2 / (n * (n * n - 1))


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    nets = [load(str(p), device) for p in sorted(OUT.glob("jnet_seed*.pt"))]
    ngram_b = StyleModel.load(OUT / "ngram_B.json")
    style_a = StyleModel.load(OUT / "style_A.json")
    split = json.loads((OUT / "split.json").read_text())

    def judge(score):
        per_seed = [judge_bits(n, score, device) for n in nets]
        onsets = [r["onsets"] for r in per_seed if r is not None]
        return {
            "jnet": _mean(onsets),
            "jnet_seeds": onsets,
            "ngram_B": ngram_bits(ngram_b, score),
            "bits_A": ngram_bits(style_a, score),
        }

    rows = [{"config": "Bach", "chorale": n, **judge(load_chorale(n))} for n in split["test"]]
    for path in sorted((OUT / "runs").glob("*.json")):
        run = json.loads(path.read_text())
        with (OUT / "scores" / f"{run['task']:03d}.pkl").open("rb") as f:
            score = pickle.load(f)
        rows.append({**run, **judge(score)})
    (OUT / "judged.json").write_text(json.dumps(rows))

    labels = ["Bach", *CONFIGS]
    means = {}
    for c in labels:
        sel = [r for r in rows if r["config"] == c]
        if sel:
            means[c] = {
                k: _mean([r.get(k) for r in sel])
                for k in ("violations", "cadence_failures", "bits_A", "ngram_B", "jnet")
            }
            means[c]["n"] = len(sel)
    lines = [
        "# R1: the searches judged by models they never saw",
        "",
        "Ten test chorales, three seeds per configuration (`run.py`). *Fitness bits*: the "
        "half-A style model the searches optimized. *J-ngram*: the same kind of model fitted "
        "on half B. *J-net*: a transformer trained on half B (mean over seeds), bits per "
        "lower-voice note onset. Lower bits are more Bach-like. *Violations*: the eighteen "
        "rules of M4; *cadence*: `PhraseCadence` failures per chorale.",
        "",
        "| Source | Runs | Violations | Cadence | Fitness bits | J-ngram | J-net |",
        "|---|---|---|---|---|---|---|",
    ]
    for c, m in means.items():
        v = "" if c == "Bach" and math.isnan(m["violations"]) else f"{m['violations']:.1f}"
        cad = "" if math.isnan(m["cadence_failures"]) else f"{m['cadence_failures']:.1f}"
        lines.append(
            f"| {c} | {m['n']} | {v} | {cad} | {m['bits_A']:.2f} | {m['ngram_B']:.2f} | "
            f"{m['jnet']:.2f} |"
        )
    methods = {c: m for c, m in means.items() if c != "Bach"}
    if len(methods) >= 3:
        fa = {c: m["bits_A"] for c, m in methods.items()}
        lines += [
            "",
            "Rank agreement over the methods (Spearman): fitness bits against J-ngram "
            f"{spearman(fa, {c: m['ngram_B'] for c, m in methods.items()}):.2f}, against "
            f"J-net {spearman(fa, {c: m['jnet'] for c, m in methods.items()}):.2f}.",
        ]
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
