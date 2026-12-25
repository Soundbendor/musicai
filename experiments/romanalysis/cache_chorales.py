"""Cache the chorales' sonorities and the When-in-Rome analyses for fast tuning runs.

One JSON line per chorale: the key signature, one row per verticality (onset in quarters,
pitch classes, bass, analyzer chord, on-beat flag), the time each of those sonorities stops
(``stops``, so a rest after it is silence), the fermata onsets and one row per analyzed
chord (onset, local key, chord root and pitch classes, applied-chord flag). The output is
derived from When-in-Rome (CC BY-SA 4.0), so it stays under ``logs/`` and is not committed.

    python experiments/romanalysis/cache_chorales.py
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import music21
from eval_wir import SPLIT, WIR, fill_unread, mismatched, predicted, sample

from musicai.fitness.context import Context
from musicai.io import load_chorale

OUT = Path(__file__).parent / "logs" / "chorales.jsonl"


def analysis_rows(folder: Path, name: str) -> list[list]:
    """Return the analysts' chords with their local keys on the score's time axis."""
    score = music21.corpus.parse(name)
    starts: dict[int, Fraction] = {}
    for m in score.parts[0].getElementsByClass("Measure"):
        starts.setdefault(m.number, Fraction(m.offset))
    analysis = music21.converter.parse(folder / "analysis.txt", format="romantext")
    out = []
    for rn in analysis.recurse().getElementsByClass("RomanNumeral"):
        onset = starts[rn.measureNumber] + Fraction(rn.offset)
        out.append(
            [
                float(onset),
                rn.key.tonic.pitchClass,
                rn.key.mode,
                rn.root().pitchClass,
                sorted({p.pitchClass for p in rn.pitches}),
                "/" in rn.figure,
                rn.figure,
            ]
        )
    return sorted(out, key=lambda r: r[0])


def main() -> None:
    """Write the cache."""
    held_out = set(json.loads(SPLIT.read_text())["test"])
    OUT.parent.mkdir(exist_ok=True)
    done = 0
    with OUT.open("w") as f:
        for folder in sorted(WIR.iterdir()):
            try:
                remote = json.loads((folder / "remote.json").read_text())
                name = "bach/" + remote["music21"][0].removesuffix(".mxl")
                ctx = Context(load_chorale(name))
                gold = analysis_rows(folder, name)
                line = predicted(ctx)
            except Exception as e:  # report and go on, the corpus is uneven
                print(f"skipped {folder.name}: {type(e).__name__}")
                continue
            truth = [(Fraction(r[0]), (r[3], frozenset(r[4]))) for r in gold]
            end = max(truth[-1][0], line[-1][0]) + 1
            if mismatched(ctx, sample(truth, end), sample(fill_unread(line), end)):
                continue
            rows, stops = [], []
            for v, (onset, label), beat in zip(ctx.verticalities, line, ctx.on_beat, strict=True):
                pitches = [p for e in v.events if e is not None for p in e.pitches]
                if not pitches:
                    continue
                bass = min(pitches, key=lambda p: p.semitones).midi % 12
                rows.append(
                    [
                        float(onset),
                        sorted({p.midi % 12 for p in pitches}),
                        bass,
                        None if label is None else [label[0], sorted(label[1])],
                        beat,
                    ]
                )
                stops.append(float(onset + Fraction(v.duration.quarter_length)))
            record = {
                "name": name,
                "test": name in held_out,
                "signature": str(ctx.keys[0]),
                "fermatas": [
                    float(ctx.verticalities[i].offset.quarter_length) for i in ctx.fermatas
                ],
                "rows": rows,
                "stops": stops,
                "gold": gold,
            }
            f.write(json.dumps(record) + "\n")
            done += 1
    print(f"cached {done} chorales")


if __name__ == "__main__":
    main()
