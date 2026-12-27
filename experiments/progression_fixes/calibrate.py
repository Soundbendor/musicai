"""Calibrate the functional and bass-register rules on Bach (and compare M4 outputs).

Run: ``python experiments/progression_fixes/calibrate.py`` (needs the ``io`` extra).
Prints, for Bach's four-voice chorales and for saved M4 harmonizations: the share of
harmony changes by function pair, interior-cadence approaches, and bass percentiles.
"""

import collections
import glob
import itertools
import statistics
import sys
from pathlib import Path

from music21 import converter

from musicai.fitness.context import Context, HarmonicFunction
from musicai.io import chorales, from_music21, load_chorale
from musicai.score import Score

ROOT = Path(__file__).resolve().parents[1]
F = {
    HarmonicFunction.TONIC: "T",
    HarmonicFunction.DOMINANT: "D",
    HarmonicFunction.SUBDOMINANT: "S",
    HarmonicFunction.OTHER: "O",
}


def changes(ctx):
    """Successive distinct harmonies as (index, function) over full verticalities."""
    out, prev = [], None
    for i, (h, f) in enumerate(zip(ctx.harmonies, ctx.functions, strict=True)):
        if not ctx.full[i] or h is None:
            continue
        sig = (h.root, h.quality)
        if sig != prev:
            out.append((i, F[f]))
            prev = sig
    return out


DIMINISHED = {"diminished", "diminished-seventh", "half-diminished-seventh"}


def cadence_kind(prev, last):  # noqa: PLR0911
    """Classify the approach to a phrase-final chord by root motion (key-independent)."""
    if prev is None or last is None or prev.root is None or last.root is None:
        return "none"
    d = (last.root.pitch_class.value - prev.root.pitch_class.value) % 12
    if d == 5:
        return "authentic"  # root falls a fifth: V(7) -> I in the key of the final chord
    if prev.quality is not None and prev.quality.value in DIMINISHED and d == 1:
        return "leading-tone"
    if d == 7:
        return "plagal-or-half"  # IV -> I, or I -> V
    if d == 2 and last.quality is not None and last.quality.value == "major":
        return "half-from-IV"  # IV -> V
    if d == 10 and last.quality is not None and last.quality.value == "major":
        return "half-from-vi"
    return "other"


def stats(scores):
    pairs, cad, funcs = collections.Counter(), collections.Counter(), collections.Counter()
    basses = []
    kinds = collections.Counter()
    for s in scores:
        ctx = Context(s)
        ch = changes(ctx)
        funcs.update(f for _, f in ch)
        pairs.update((a, b) for (_, a), (_, b) in itertools.pairwise(ch))
        idx = [i for i, _ in ch]
        attacks = [j for j, v in enumerate(ctx.verticalities) if v.attacks and v.attacks[0]]
        final = attacks[-1] if attacks else None  # the melody's last note: the final cadence
        for i in ctx.fermatas:
            if i in (ctx.last_full, final) or not ctx.full[i]:
                continue
            k = max((j for j in range(len(idx)) if idx[j] <= i), default=None)
            if k is None or k == 0:
                continue
            cad[(ch[k - 1][1], ch[k][1])] += 1
            kinds[cadence_kind(ctx.harmonies[idx[k - 1]], ctx.harmonies[idx[k]])] += 1
        basses += [float(p.semitones) for p in s.voices[-1].pitches]
    return pairs, cad, basses, funcs, kinds


def report(label, scores):
    pairs, cad, basses, funcs, kinds = stats(scores)
    tot = sum(pairs.values())
    d_out = sum(v for (a, _), v in pairs.items() if a == "D")
    print(f"== {label}: {len(scores)} scores, {tot} harmony changes")
    print("  functions:", {k: round(100 * v / sum(funcs.values())) for k, v in funcs.most_common()})
    print("  D->S share of D moves: %.1f%%" % (100 * pairs[("D", "S")] / max(d_out, 1)))
    print("  pairs:", {f"{a}{b}": round(100 * v / tot, 1) for (a, b), v in pairs.most_common(10)})
    ct = sum(cad.values())
    top = {f"{a}{b}": round(100 * v / ct) for (a, b), v in cad.most_common(8)} if ct else ""
    print("  interior cadences:", ct, top)
    kt = sum(kinds.values())
    print("  cadence kinds:", {k: round(100 * v / kt) for k, v in kinds.most_common()})
    above = [100 * sum(b > k for b in basses) / len(basses) for k in (57, 58)]
    print(f"  bass above A3 (57): {above[0]:.1f}%, above Bb3: {above[1]:.1f}%")
    q = statistics.quantiles(basses, n=20)
    med = statistics.median(basses)
    print(f"  bass median {med:.0f}, p75 {q[14]:.0f}, p90 {q[17]:.0f}, p95 {q[18]:.0f} (MIDI)")


def main():
    bach = []
    for n in chorales():
        s = load_chorale(n)
        if len(s.voices) == 4:
            bach.append(s)
    report("Bach", bach)
    for cfg in ("prog-rules", "prog-style", "rules", "style"):
        out = []
        for f in sorted(glob.glob(str(ROOT / f"style_fitness/results/scores/*_{cfg}.musicxml"))):
            name = "bach/" + Path(f).name.rsplit("_", 1)[0]
            ref = load_chorale(name)
            s = from_music21(converter.parse(f))
            out.append(Score(s.parts, meter=ref.meter_map, key=ref.key_map))
        report(f"GA {cfg}", out)
    sys.stdout.flush()


if __name__ == "__main__":
    main()
