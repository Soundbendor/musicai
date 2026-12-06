"""R3: summary tables and paired tests from ``results/judged.json``.

Seeds are averaged per chorale. Primary family: ``AC-rules`` and ``pareto-AC`` against
each baseline, on violations and J-net (paired Wilcoxon over the 20 chorales,
Holm-corrected), for harmonizations as written; repeated without the chorales that have
a sister setting in half A or B.

Usage (``musicai`` env)::

    python experiments/harmonizers/compare.py
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from scipy.stats import wilcoxon

HERE = Path(__file__).parent
OUT = HERE / "results"
sys.path.insert(0, str(HERE.parent / "representation"))
from stats import holm  # noqa: E402

MEASURES = {
    "violations": "Violations",
    "cadence_failures": "Cadence",
    "bits_A": "Fitness bits",
    "ngram_B": "J-ngram",
    "jnet": "J-net",
}
OURS = ("AC-rules", "pareto-AC")
BASELINES = ("DP", "DeepBach-A", "Coconet-A")
TESTED = ("violations", "jnet")


def per_chorale(rows):
    """{(form, source): {chorale: {measure: mean over seeds}}}."""
    values = defaultdict(list)
    for r in rows:
        for m in MEASURES:
            if r[m] is not None and not math.isnan(r[m]):
                values[r["form"], r["source"], r["chorale"], m].append(r[m])
    out = defaultdict(lambda: defaultdict(dict))
    for (form, source, chorale, m), v in values.items():
        out[form, source][chorale][m] = statistics.mean(v)
    return out


def table(data, form, chorales):
    sources = [s for f, s in data if f == form]
    lines = ["| Source | " + " | ".join(MEASURES.values()) + " |", "|---" * 6 + "|"]
    for s in sources:
        cells = []
        for m in MEASURES:
            v = [data[form, s][c][m] for c in chorales if m in data[form, s].get(c, {})]
            cell = f"{statistics.mean(v):.2f}" if v else ""
            cells.append(cell + (f" ({len(v)})" if v and len(v) < len(chorales) else ""))
        lines.append(f"| {s} | " + " | ".join(cells) + " |")
    return lines


def tests(data, chorales):
    results = []
    for ours in OURS:
        for other in BASELINES:
            for m in TESTED:
                a, b = data["written", ours], data["written", other]
                pairs = [(a[c][m], b[c][m]) for c in chorales if m in a[c] and m in b[c]]
                d = [x - y for x, y in pairs]
                p = float(wilcoxon(d).pvalue) if any(d) else 1.0
                lower = sum(x < 0 for x in d)
                results.append((ours, other, m, statistics.mean(d), lower, len(d), p))
    lines = [
        "| Ours | Baseline | Measure | Ours - baseline | Ours lower | Holm p |",
        "|---|---|---|---|---|---|",
    ]
    for r, q in zip(results, holm([r[-1] for r in results]), strict=True):
        lines.append(
            f"| {r[0]} | {r[1]} | {MEASURES[r[2]]} | {r[3]:+.2f} | {r[4]}/{r[5]} | {q:.2g} |"
        )
    return lines


def main():
    data = per_chorale(json.loads((OUT / "judged.json").read_text()))
    chorales = sorted(data["written", "Bach"])
    sisters = json.loads((OUT / "sisters.json").read_text())
    alone = [c for c in chorales if not sisters[c]]
    lines = ["# R3: harmonizers on the same sopranos", ""]
    lines.append("Means over chorales, seeds averaged. Lower is better. (n) marks fewer chorales.")
    for title, form, chosen in (
        ("As written, all 20", "written", chorales),
        ("Lower voices homorhythmic, all 20", "homorhythmic", chorales),
        (f"As written, {len(alone)} without a sister setting", "written", alone),
    ):
        lines += ["", f"## {title}", "", *table(data, form, chosen)]
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    out = ["# R3: paired tests (Wilcoxon over chorales, Holm over each table's 12)"]
    for title, chosen in (("All 20", chorales), (f"{len(alone)} without sisters", alone)):
        out += ["", f"## {title}", "", *tests(data, chosen)]
    (OUT / "stats.md").write_text("\n".join(out) + "\n")
    print("\n".join([*lines, "", *out]))


if __name__ == "__main__":
    main()
