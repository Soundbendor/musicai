"""Score chorale harmony labels against the When-in-Rome analyses (R7 step 3).

Time-weighted agreement of chord root and chord pitch classes, plus chord-change
precision and recall, for the analyzer's per-verticality chords and for merging rules.
The 20 R2 test chorales are held out unless ``--test`` is given.

    python experiments/romanalysis/eval_wir.py [--test] [--limit N]

Reads When-in-Rome (CC BY-SA 4.0) in place from the shared datasets folder.
"""

from __future__ import annotations

import argparse
import json
import os
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import music21

from musicai.fitness.context import Context
from musicai.io import load_chorale

# A local clone of the When-in-Rome corpus: set MUSICAI_WIR_DIR to its root.
WIR = (
    Path(os.environ.get("MUSICAI_WIR_DIR", "When-in-Rome"))
    / "Corpus"
    / "Early_Choral"
    / "Bach,_Johann_Sebastian"
    / "Chorales"
)
SPLIT = Path(__file__).parent.parent / "representation" / "results" / "split.json"
STEP = Fraction(1, 8)  # sampling grid in quarter notes

Label = tuple[int, frozenset[int]] | None  # root pitch class, chord pitch classes
Timeline = list[tuple[Fraction, Label]]  # (onset in quarters, label), in time order
Rule = Callable[[Timeline], Timeline]


def gold(folder: Path, name: str) -> Timeline:
    """Return the analysts' chords on the time axis of the music21 score ``name``."""
    score = music21.corpus.parse(name)
    starts: dict[int, Fraction] = {}
    for m in score.parts[0].getElementsByClass("Measure"):
        starts.setdefault(m.number, Fraction(m.offset))
    analysis = music21.converter.parse(folder / "analysis.txt", format="romantext")
    out: Timeline = []
    for rn in analysis.recurse().getElementsByClass("RomanNumeral"):
        onset = starts[rn.measureNumber] + Fraction(rn.offset)
        pcs = frozenset(p.pitchClass for p in rn.pitches)
        out.append((onset, (rn.root().pitchClass, pcs)))
    out.sort(key=lambda e: e[0])
    return out


def predicted(ctx: Context) -> Timeline:
    """Return the analyzer's chord at each verticality."""
    out: Timeline = []
    for v, chord in zip(ctx.verticalities, ctx.harmonies, strict=True):
        label = None
        if chord is not None and chord.root is not None:
            pcs = frozenset(p.midi % 12 for p in chord.pitches)
            label = (next(p.midi % 12 for p in chord.pitches if p.pitch_name == chord.root), pcs)
        out.append((v.offset.quarter_length, label))
    return out


def hold_offbeat(line: Timeline) -> Timeline:
    """Let only chords starting on a quarter-note beat change the harmony."""
    out: Timeline = []
    for t, label in line:
        out.append((t, label if t.denominator == 1 or not out else out[-1][1]))
    return out


def hold_offbeat_related(line: Timeline) -> Timeline:
    """Off the beat, keep the previous chord if the new one is unread or shares its root."""
    out: Timeline = []
    for t, new in line:
        label = new
        if t.denominator != 1 and out:
            prev = out[-1][1]
            if label is None or (prev is not None and prev[0] == label[0]):
                label = prev
        out.append((t, label))
    return out


def fill_unread(line: Timeline) -> Timeline:
    """Keep the previous chord wherever there is no reading."""
    out: Timeline = []
    for t, label in line:
        out.append((t, label if label is not None or not out else out[-1][1]))
    return out


RULES: dict[str, Rule] = {
    "current": lambda line: line,
    "fill_unread": fill_unread,
    "hold_offbeat_related": hold_offbeat_related,
    "hold_offbeat_related+fill": lambda line: fill_unread(hold_offbeat_related(line)),
    "hold_offbeat": hold_offbeat,
    "hold_offbeat+fill": lambda line: fill_unread(hold_offbeat(line)),
}


def mismatched(ctx: Context, want: list[Label], got: list[Label]) -> str | None:
    """Return why an analysis does not fit its score, or ``None`` if it does."""
    if len(ctx.voices) != 4:
        return "extra instrument parts"
    shifts = Counter((g[0] - w[0]) % 12 for g, w in zip(got, want, strict=True) if g and w)
    if shifts.most_common(1)[0][0] != 0:
        return "analysis in another key"
    return None


def sample(line: Timeline, end: Fraction) -> list[Label]:
    """Return the label sounding at each grid point before ``end``."""
    onsets = [t for t, _ in line]
    out = []
    for k in range(int(end / STEP)):
        i = bisect_right(onsets, k * STEP) - 1
        out.append(line[i][1] if i >= 0 else None)
    return out


def changes(line: Timeline) -> set[Fraction]:
    """Return the onsets where the chord's pitch classes change."""
    out = set()
    prev: Label = None
    for t, label in line:
        if label is not None and (prev is None or label[1] != prev[1]):
            out.add(t)
        prev = label if label is not None else prev
    return out


def main() -> None:
    """Print one row of agreement figures per rule."""
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--test", action="store_true", help="score the held-out chorales")
    args.add_argument("--limit", type=int, default=0)
    opts = args.parse_args()
    held_out = set(json.loads(SPLIT.read_text())["test"])

    tally = {r: dict.fromkeys(("n", "root", "pcs", "hit", "pred", "gold"), 0) for r in RULES}
    done = skipped = 0
    excluded: Counter[str] = Counter()
    for folder in sorted(WIR.iterdir()):
        remote = folder / "remote.json"
        if not remote.exists() or not (folder / "analysis.txt").exists():
            continue
        name = "bach/" + json.loads(remote.read_text())["music21"][0].removesuffix(".mxl")
        if (name in held_out) != opts.test:
            continue
        if opts.limit and done >= opts.limit:
            break
        try:
            ctx = Context(load_chorale(name))
            truth = gold(folder, name)
            line = predicted(ctx)
        except Exception as e:  # report and go on, the corpus is uneven
            print(f"skipped {folder.name} {name}: {type(e).__name__}: {str(e)[:80]}")
            skipped += 1
            continue
        end = max(truth[-1][0], line[-1][0]) + 1
        want = sample(truth, end)
        reason = mismatched(ctx, want, sample(line, end))
        if reason:
            excluded[reason] += 1
            continue
        want_changes = changes(truth)
        for rule, f in RULES.items():
            got_line = f(line)
            t = tally[rule]
            for g, w in zip(sample(got_line, end), want, strict=True):
                if w is None:
                    continue
                t["n"] += 1
                t["root"] += g is not None and g[0] == w[0]
                t["pcs"] += g is not None and g[1] == w[1]
            got_changes = changes(got_line)
            t["hit"] += len(got_changes & want_changes)
            t["pred"] += len(got_changes)
            t["gold"] += len(want_changes)
        done += 1

    print(f"{done} chorales scored, {skipped} skipped, excluded: {dict(excluded)}")
    print("rule | root | chord | change precision | change recall | changes pred/gold")
    for rule, t in tally.items():
        print(
            f"{rule} | {t['root'] / t['n']:.3f} | {t['pcs'] / t['n']:.3f} | "
            f"{t['hit'] / t['pred']:.3f} | {t['hit'] / t['gold']:.3f} | "
            f"{t['pred'] / t['gold']:.2f}"
        )


if __name__ == "__main__":
    main()
