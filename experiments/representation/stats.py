"""Paired tests between configurations, per chorale, for R1 or R2 (``PLAN.md``).

Reads ``judged.json`` (written by ``score.py``), averages each configuration over its
seeds on every chorale, and compares planned pairs of configurations with a two-sided
Wilcoxon signed-rank test over the chorales. p-values are Holm-corrected across every
test in the file (all pairs and all measures). Writes ``stats.md`` next to the input.

Usage (``musicai`` env)::

    python experiments/representation/stats.py experiments/judge/results
    python experiments/representation/stats.py experiments/representation/results
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from scipy.stats import wilcoxon

MEASURES = {
    "violations": "Violations",
    "cadence_failures": "Cadence",
    "bits_A": "Fitness bits",
    "ngram_B": "J-ngram",
    "jnet": "J-net",
}
# (question, first, second): each pair changes one thing.
PAIRS = [
    ("genome, rules only", "rules", "prog-rules"),
    ("genome, rules + style", "style", "prog-style"),
    ("prior + cadence rule, rules only", "prog-rules", "AC-rules"),
    ("prior + cadence rule, rules + style", "prog-style", "AC-style"),
    ("prior + cadence rule, NSGA-II", "pareto-prog", "pareto-AC"),
    ("style in fitness, chords first", "prog-rules", "prog-style"),
    ("weighted GA vs NSGA-II", "prog-style", "pareto-prog"),
    ("weighted GA vs NSGA-II, A+C", "AC-style", "pareto-AC"),
]


def per_chorale(rows: list[dict]) -> dict[str, dict[str, dict[str, float]]]:
    """config -> measure -> chorale -> mean over seeds (NaNs dropped)."""
    acc: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        for m in MEASURES:
            x = r.get(m)
            if x is not None and not math.isnan(x):
                acc[r["config"]][m][r["chorale"]].append(x)
    return {
        c: {m: {n: statistics.mean(xs) for n, xs in by.items()} for m, by in ms.items()}
        for c, ms in acc.items()
    }


def holm(ps: list[float]) -> list[float]:
    order = sorted(range(len(ps)), key=ps.__getitem__)
    out, running = [math.nan] * len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = running
    return out


def main() -> None:
    results = Path(sys.argv[1] if len(sys.argv) > 1 else "experiments/judge/results")
    rows = json.loads((results / "judged.json").read_text())
    table = per_chorale(rows)
    tests = []
    for question, a, b in PAIRS:
        if a not in table or b not in table:
            continue
        for m in MEASURES:
            common = sorted(set(table[a].get(m, {})) & set(table[b].get(m, {})))
            if len(common) < 5:
                continue
            d = [table[b][m][n] - table[a][m][n] for n in common]
            p = 1.0 if all(x == 0 for x in d) else float(wilcoxon(d).pvalue)
            tests.append(
                {
                    "question": question,
                    "a": a,
                    "b": b,
                    "measure": m,
                    "n": len(common),
                    "median": statistics.median(d),
                    "lower": sum(x < 0 for x in d),
                    "p": p,
                }
            )
    for t, q in zip(tests, holm([t["p"] for t in tests]), strict=True):
        t["p_holm"] = q
    chorales = {r["chorale"] for r in rows if r["config"] != "Bach"}
    lines = [
        f"# Paired tests ({len(chorales)} chorales, seeds averaged per chorale)",
        "",
        "Each row changes one thing, from *A* to *B*. *Median change*: B minus A over the "
        "chorales (negative is fewer violations or fewer bits, so better). *B lower*: "
        "chorales where B is lower. Wilcoxon signed-rank, two-sided, Holm-corrected over "
        f"all {len(tests)} tests.",
        "",
        "| Question | A | B | Measure | Median change | B lower | p (Holm) |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in tests:
        star = " *" if t["p_holm"] < 0.05 else ""
        lines.append(
            f"| {t['question']} | {t['a']} | {t['b']} | {MEASURES[t['measure']]} | "
            f"{t['median']:+.3f} | {t['lower']}/{t['n']} | {t['p_holm']:.3g}{star} |"
        )
    lines += ["", "\\* p < 0.05 after correction."]
    (results / "stats.json").write_text(json.dumps(tests, indent=1))
    (results / "stats.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
