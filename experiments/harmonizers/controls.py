"""R3 step 2: sister settings, and what each score conversion does to Bach.

Writes ``results/sisters.json`` (training chorales whose soprano nearly matches a test
soprano: interval sequence of changing pitches, ``difflib`` ratio >= 0.9),
``results/controls.md`` and pickled control scores in ``results/controls/``.

Usage (``musicai`` env)::

    python experiments/harmonizers/controls.py
"""

from __future__ import annotations

import difflib
import json
import pickle
import statistics
import sys
from pathlib import Path

from convert import columns, from_columns, homorhythmic, piano_roll

from musicai.fitness import Context, StyleModel
from musicai.io import load_chorale
from musicai.score import Note

HERE = Path(__file__).parent
OUT = HERE / "results"
R2 = HERE.parent / "representation" / "results"
sys.path.insert(0, str(HERE.parent / "judge"))
import itertools

from run import measure  # noqa: E402

CONTROLS = {
    "Bach": lambda s: s,
    "respelled": lambda s: from_columns(s, columns(s)),
    "piano-roll": lambda s: from_columns(s, piano_roll(s, columns(s))),
    "homorhythmic": homorhythmic,
}


def contour(score):
    pitches = [int(e.pitches[0].semitones) for e in score.voices[0].events if isinstance(e, Note)]
    changing = [p for i, p in enumerate(pitches) if i == 0 or p != pitches[i - 1]]
    return [b - a for a, b in itertools.pairwise(changing)]


def main():
    split = json.loads((R2 / "split.json").read_text())
    style = StyleModel.load(R2 / "style_A.json")
    ngram = StyleModel.load(R2 / "ngram_B.json")
    train = {n: (half, contour(load_chorale(n))) for half in "AB" for n in split[half]}
    sisters, rows = {}, {c: [] for c in CONTROLS}
    (OUT / "controls").mkdir(parents=True, exist_ok=True)
    for name in split["test"]:
        bach = load_chorale(name)
        me = contour(bach)
        hits = []
        for other, (half, c) in train.items():
            r = difflib.SequenceMatcher(None, me, c, autojunk=False).ratio()
            if r >= 0.9:
                hits.append({"chorale": other, "half": half, "ratio": round(r, 3)})
        sisters[name] = sorted(hits, key=lambda h: -h["ratio"])
        for label, make in CONTROLS.items():
            score = make(bach)
            row = measure(score, style)
            x = ngram.cross_entropy(Context(score))
            row["ngram_B"] = sum(x.values()) / len(x)
            rows[label].append(row)
            path = OUT / "controls" / f"{label}-{name.split('/')[-1]}.pkl"
            path.write_bytes(pickle.dumps(score))
    (OUT / "sisters.json").write_text(json.dumps(sisters, indent=1))
    with_a = [n for n, h in sisters.items() if any(x["half"] == "A" for x in h)]
    with_b = [n for n, h in sisters.items() if any(x["half"] == "B" for x in h)]
    lines = [
        "# R3 controls: conversions applied to Bach (20 test chorales, means)",
        "",
        "| Version | Violations | Cadence | Fitness bits | J-ngram |",
        "|---|---|---|---|---|",
    ]
    for label, rs in rows.items():
        m = {
            k: statistics.mean(r[k] for r in rs)
            for k in ("violations", "cadence_failures", "bits_A", "ngram_B")
        }
        lines.append(
            f"| {label} | {m['violations']:.1f} | {m['cadence_failures']:.1f} | "
            f"{m['bits_A']:.2f} | {m['ngram_B']:.2f} |"
        )
    lines += [
        "",
        f"Test chorales with a sister setting in A: {len(with_a)} ({', '.join(with_a)}).",
        f"In B: {len(with_b)} ({', '.join(with_b)}).",
    ]
    (OUT / "controls.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
