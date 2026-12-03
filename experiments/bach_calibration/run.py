"""Score every Bach chorale with the default chorale rules.

A rule that Bach breaks often is either a textbook rule he did not follow or an analysis
error; this table is how the M3 rules were calibrated. Writes ``summary.md`` here.

Usage::

    python experiments/bach_calibration/run.py
"""

from __future__ import annotations

import collections
import statistics
from pathlib import Path

from musicai.fitness import chorale_rules
from musicai.io import chorales, load_chorale

OUT = Path(__file__).parent


def main():
    rules = chorale_rules(interior_cadences=False)
    scores = collections.defaultdict(list)
    checked = collections.Counter()
    broken = collections.Counter()
    examples = collections.defaultdict(collections.Counter)
    fitness, skipped = [], []
    for name in chorales():
        s = load_chorale(name)
        if len(s.voices) != 4:
            skipped.append(name)
            continue
        rep = rules.evaluate(s)
        fitness.append(rep.fitness)
        for r in rep:
            scores[r.rule].append(r.score)
            checked[r.rule] += r.opportunities
            broken[r.rule] += len(r)
            for v in r:
                examples[r.rule][v.message.split(" between")[0]] += 1
    lines = [
        f"{len(fitness)} four-voice chorales ({len(skipped)} others skipped). "
        f"Fitness (ratio): mean {statistics.mean(fitness):.4f}, "
        f"median {statistics.median(fitness):.4f}, min {min(fitness):.4f}.",
        "",
        "| Rule | Checked | Broken | Broken % | Mean score | Most common |",
        "|---|---|---|---|---|---|",
    ]
    for rule in scores:
        pct = 100 * broken[rule] / checked[rule] if checked[rule] else 0.0
        common = "; ".join(f"{m} ({c})" for m, c in examples[rule].most_common(2))
        lines.append(
            f"| {rule} | {checked[rule]} | {broken[rule]} | {pct:.2f} | "
            f"{statistics.mean(scores[rule]):.4f} | {common} |"
        )
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
