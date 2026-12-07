"""Run score-level Roman-numeral analysis on R2's 20 test chorales (step 2 of R7).

Writes one label file per chorale to ``results/labels/`` and a table to ``results/summary.md``:
harmonies, the share with no reading, the share of secondary functions, and cadences.
No accuracy is measured here; that needs labeled passages (step 3).

Usage::

    python experiments/romanalysis/run_chorales.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from musicai.analysis import analyze
from musicai.io import load_chorale

HERE = Path(__file__).parent
OUT = HERE / "results"
SPLIT = HERE.parent / "representation" / "results" / "split.json"


def main() -> None:
    names = json.loads(SPLIT.read_text())["test"]
    (OUT / "labels").mkdir(parents=True, exist_ok=True)
    lines = [
        "# Score-level Roman-numeral analysis (step 2)",
        "",
        "The 20 R2 test chorales. *Secondary* counts labels with a `/`; *no reading* is a",
        "harmony with no chord reading. Cadences are at fermatas (PAC, IAC, HC, PC, DC).",
        "",
        "| Chorale | Harmonies | No reading | Secondary | PAC | IAC | HC | PC | DC | Other |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    totals: Counter[str] = Counter()
    for name in names:
        labels = analyze(load_chorale(name))
        stem = name.replace("/", "_")
        (OUT / "labels" / f"{stem}.txt").write_text("\n".join(str(h) for h in labels) + "\n")
        n = len(labels)
        none = sum(h.numeral is None for h in labels)
        sec = sum(h.numeral is not None and "/" in str(h.numeral) for h in labels)
        cad = Counter(h.cadence.value for h in labels if h.cadence is not None)
        other = sum(cad.values()) - sum(cad[k] for k in ("PAC", "IAC", "HC", "PC", "DC"))
        totals.update({"n": n, "none": none, "sec": sec, "other": other})
        totals.update(cad)
        lines.append(
            f"| {name} | {n} | {none} | {sec} | {cad['PAC']} | {cad['IAC']} | {cad['HC']} | "
            f"{cad['PC']} | {cad['DC']} | {other} |"
        )
    lines.append(
        f"| **All 20** | {totals['n']} | {totals['none']} | {totals['sec']} | {totals['PAC']} | "
        f"{totals['IAC']} | {totals['HC']} | {totals['PC']} | {totals['DC']} | {totals['other']} |"
    )
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[-1:]))


if __name__ == "__main__":
    main()
