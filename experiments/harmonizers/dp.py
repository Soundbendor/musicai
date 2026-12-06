"""R3 step 3: a rule-based baseline, dynamic programming over voicings with a beam.

One state per soprano note: a voicing of an allowed chord (``ProgressionVoicing``'s
numerals, no prior), or a repeat of the previous voicing (a hold). A transition costs the
violations that the new note adds under ``chorale_rules()``, measured on a window of the
last few notes with the same rule classes the searches use (nothing is re-implemented).
For each voicing only the best path is kept (Viterbi), and only the best ``--beam`` of
those go on, so the result is not a proven optimum. Ties are broken at random by seed.

Usage (``musicai`` env)::

    python experiments/harmonizers/dp.py --task 0       # 0-199: 20 chorales x 10 seeds
"""

from __future__ import annotations

import argparse
import itertools
import json
import pickle
import random
import sys
import time
from fractions import Fraction
from pathlib import Path

from musicai.evo import HOLD, ProgressionVoicing
from musicai.fitness import FinalCadence, OpeningChord, RuleSet, StyleModel, chorale_rules
from musicai.io import load_chorale
from musicai.score import Note, Part, Rest, Score, Voice
from musicai.theory import Duration

HERE = Path(__file__).parent
OUT = HERE / "results" / "dp"
R2 = HERE.parent / "representation" / "results"
sys.path.insert(0, str(HERE.parent / "judge"))
from run import measure  # noqa: E402

SEEDS = 10
NAMES = ("Alto", "Tenor", "Bass")
# rules that look at one sonority: used to prune voicings before the search
COLUMN_RULES = {
    "voice-ranges",
    "voice-crossing",
    "spacing",
    "harmony",
    "complete-chord",
    "six-four",
    "leading-tone-doubling",
}


class Harmonizer:
    def __init__(self, template, *, beam, columns, window, seed):
        self.t = template
        self.genome = ProgressionVoicing(template)
        self.melody = list(template.voices[0])
        self.notes = [k for k, e in enumerate(self.melody) if isinstance(e, Note)]
        self.beam, self.columns, self.window = beam, columns, window
        self.rng = random.Random(seed)
        every = chorale_rules(aggregate="penalty")
        pairs = list(zip(every.rules, every.weights, strict=True))
        # keyed by (window holds the first note, window holds the last note)
        self.rules = {
            (opening, final): RuleSet(
                [
                    (r, w)
                    for r, w in pairs
                    if (opening or not isinstance(r, OpeningChord))
                    and (final or not isinstance(r, FinalCadence))
                ],
                aggregate="penalty",
            )
            for opening in (False, True)
            for final in (False, True)
        }
        self.column = RuleSet(
            [(r, w) for r, w in pairs if r.name in COLUMN_RULES], aggregate="penalty"
        )

    def score(self, start, columns):
        """Notes ``start .. start + len(columns) - 1`` under their voicings, after a rest."""
        first, last = self.notes[start], self.notes[start + len(columns) - 1]
        before = sum((Fraction(e.duration.value) for e in self.melody[:first]), Fraction(0))
        lead = [Rest(Duration(before))] if before else []
        lower = [list(lead) for _ in NAMES]
        it = iter(columns)
        for e in self.melody[first : last + 1]:
            if isinstance(e, Note):
                for v, p in enumerate(next(it)):
                    lower[v].append(Note(p, e.duration, fermata=e.fermata))
            else:
                for part in lower:
                    part.append(e)
        t = self.t
        parts = [t.parts[0].with_voices([Voice(lead + self.melody[first : last + 1])])]
        parts += [Part(Voice(ev), name=n) for ev, n in zip(lower, NAMES, strict=True)]
        return Score(parts, meter=t.meter_map, key=t.key_map, metadata=dict(t.metadata))

    def cost(self, rules, start, columns):
        return rules.evaluate(self.score(start, columns)).penalty

    def voicings(self, i):
        """The best ``columns`` voicings of note ``i`` by the one-sonority rules."""
        g, top = self.genome, self.genome.melody_pitches[i]
        found = {}
        for numeral in g.numerals(i):
            if numeral == HOLD:
                continue
            tones = g.chord_tones(numeral, i)
            needed = {*tones[:2], *tones[3:4]}
            pools = [g.candidates(v, i, numeral) for v in range(g.voices)]
            for column in itertools.product(*pools):
                heights = [top.semitones, *(p.semitones for p in column)]
                if any(a < b for a, b in itertools.pairwise(heights)):
                    continue
                if needed <= {top.pitch_name, *(p.pitch_name for p in column)}:
                    found[column] = None
        ranked = [(self.cost(self.column, i, [c]), self.rng.random(), c) for c in found]
        return [c for _, _, c in sorted(ranked, key=lambda r: r[:2])[: self.columns]]

    def run(self):
        n = len(self.notes)
        beam = [(0.0, 0.0, [])]  # cost, tie-break, voicings so far
        for i in range(n):
            options = self.voicings(i)
            start = max(0, i - self.window + 1)
            old = self.rules[start == 0, False]
            rules = self.rules[start == 0, i == n - 1]
            best = {}
            for total, _, path in beam:
                tail = path[start:]
                base = self.cost(old, start, tail) if tail else 0.0
                held = [path[-1]] if path and path[-1] not in options else []
                for c in [*options, *held]:
                    new = total + self.cost(rules, start, [*tail, c]) - base
                    item = (new, self.rng.random(), [*path, c])
                    if c not in best or item[:2] < best[c][:2]:
                        best[c] = item
            beam = sorted(best.values(), key=lambda r: r[:2])[: self.beam]
        # choose among the survivors by the whole-score penalty (windows are approximate)
        full = [(self.cost(self.rules[True, True], 0, p), r, p) for _, r, p in beam]
        penalty, _, path = min(full, key=lambda r: r[:2])
        rows = tuple(tuple(c[v] for c in path) for v in range(len(NAMES)))
        if n < self.genome.length:  # a timing test
            return self.score(0, path), penalty
        return self.genome.base.decode(rows), penalty


def tasks():
    split = json.loads((R2 / "split.json").read_text())
    return [(n, s) for n in split["test"] for s in range(SEEDS)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", type=int, required=True)
    ap.add_argument("--beam", type=int, default=20)
    ap.add_argument("--columns", type=int, default=80)
    ap.add_argument("--window", type=int, default=4)
    ap.add_argument("--notes", type=int, help="first notes only (timing tests; not saved)")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    name, seed = tasks()[a.task]
    t = time.time()
    h = Harmonizer(load_chorale(name), beam=a.beam, columns=a.columns, window=a.window, seed=seed)
    if a.notes:
        for i in range(a.notes):
            print(len(h.voicings(i)), end=" ")
        print(f"voicings, {(time.time() - t) / a.notes:.2f} s per note")
        h.notes = h.notes[: a.notes]
        h.melody = h.melody[: h.notes[-1] + 1]
        t = time.time()
    score, penalty = h.run()
    if a.notes:
        print(f"search {(time.time() - t) / a.notes:.2f} s per note, penalty {penalty}")
        return
    row = {"task": a.task, "chorale": name, "seed": seed, "penalty19": penalty}
    row.update(measure(score, StyleModel.load(R2 / "style_A.json")), seconds=round(time.time() - t))
    row["beam"], row["columns"], row["window"] = a.beam, a.columns, a.window
    for sub in ("runs", "scores"):
        (a.out / sub).mkdir(parents=True, exist_ok=True)
    (a.out / "runs" / f"{a.task:03d}.json").write_text(json.dumps(row))
    (a.out / "scores" / f"{a.task:03d}.pkl").write_bytes(pickle.dumps(score))
    print(json.dumps(row))


if __name__ == "__main__":
    main()
