"""Cache the When-in-Rome OpenScore Lieder pieces as chord-model training pieces.

The scores are CC0 and the analyses are When-in-Rome's (CC BY-SA 4.0), so the cache stays
under ``logs/``. Pieces whose measures do not line up with the analysis are dropped. Whole
composers are held out, chosen by a hash of the name.

    python experiments/romanalysis/lieder.py
"""

from __future__ import annotations

import hashlib
import pickle
from fractions import Fraction
from pathlib import Path

import music21
from eval_wir import WIR, fill_unread, predicted, sample

from musicai._analysis.chordfinding import slots
from musicai._analysis.keyfinding import find_keys
from musicai.fitness.context import Context
from musicai.io import from_music21

ROOT = WIR.parents[2] / "OpenScore-LiederCorpus"
OUT = Path(__file__).parent / "logs" / "lieder.pkl"


def held_out(composer: str) -> bool:
    """Return whether a composer is in the held-out fifth."""
    return int(hashlib.sha256(composer.encode()).hexdigest(), 16) % 5 == 0


def analysis(folder: Path, score: music21.stream.Score) -> list[tuple[Fraction, tuple]]:
    """Return the analysts' chords on the score's time axis."""
    starts: dict[int, Fraction] = {}
    for m in score.parts[0].getElementsByClass("Measure"):
        starts.setdefault(m.number, Fraction(m.offset))
    tree = music21.converter.parse(folder / "analysis.txt", format="romantext")
    out = []
    for rn in tree.recurse().getElementsByClass("RomanNumeral"):
        onset = starts[rn.measureNumber] + Fraction(rn.offset)
        out.append((onset, (rn.root().pitchClass, frozenset(p.pitchClass for p in rn.pitches))))
    return sorted(out, key=lambda e: e[0])


def main() -> None:
    """Write the cache."""
    out = []
    for folder in sorted(p.parent for p in ROOT.glob("*/*/*/analysis.txt")):
        composer = folder.parents[1].name
        try:
            m21 = music21.converter.parse(folder / "score.mxl")
            gold = analysis(folder, m21)
            ctx = Context(from_music21(m21))
            line = predicted(ctx)
            if not gold or not line:
                continue
            keep = [i for i, s in enumerate(slots(ctx, ctx.keys)) if s is not None]
            if len(keep) < 8:
                continue
            found = slots(ctx, find_keys(ctx))
            onsets = [t for t, _ in line]
            out.append(
                {
                    "name": f"{composer}/{folder.parent.name}/{folder.name}",
                    "test": held_out(composer),
                    "onsets": [onsets[i] for i in keep],
                    "slots": [found[i] for i in keep],
                    "gold": gold,
                    "old": line,
                }
            )
            fill_unread(line)
            sample(gold, gold[-1][0] + 1)
        except Exception as e:  # report and go on, the corpus is uneven
            print(f"skipped {folder}: {type(e).__name__}: {str(e)[:60]}", flush=True)
    OUT.write_bytes(pickle.dumps(out))
    print(f"cached {len(out)} pieces, {sum(p['test'] for p in out)} held out")


if __name__ == "__main__":
    main()
