"""Score the chorale-trained chord model, unchanged, on a sample of the DCML corpora.

DCML (CC BY-NC-SA) is read in place for evaluation and nothing is fitted to it. Each piece
is read from its notes and measures tables, one voice per (staff, voice).

    python experiments/romanalysis/eval_chords_dcml.py [--per-corpus N] [--only NAME ...]
"""

from __future__ import annotations

import argparse
import itertools
import json
from bisect import bisect_right
from fractions import Fraction
from pathlib import Path

from chordfind import show, tally
from eval_wir import fill_unread, predicted
from keyfind_dcml import ROOT, _onset, global_key, local_key

from musicai._analysis.chordfinding import WEIGHTS, find_chords
from musicai._analysis.keyfinding import find_keys
from musicai.fitness.context import Context
from musicai.io.dcml import read_table
from musicai.score import ChordEvent, Note, Verticality
from musicai.theory import Duration, Key, Meter, Offset, Pitch

# Whole corpora set aside: nothing is chosen by looking at their results.
HELD_OUT = (
    "c_schumann_lieder",
    "dvorak_silhouettes",
    "grieg_lyric_pieces",
    "jc_bach_sonatas",
    "pleyel_quartets",
    "scarlatti_sonatas",
    "schubert_winterreise",
    "tchaikovsky_seasons",
)


class Meters:
    """The meter map of a DCML piece, from the bar position of each note onset."""

    def __init__(self, marks: list[tuple[Fraction, str, Fraction]]) -> None:
        self.marks = marks  # (onset in quarters, time signature, position in whole notes)
        self.onsets = [m[0] for m in marks]
        self.meters = {m[1]: Meter(m[1]) for m in marks}
        self.names = list(self.meters)

    def locate(self, offset: Offset) -> tuple[int, Duration]:
        """Return the meter's index and the position in the bar."""
        t = offset.quarter_length
        on, name, position = self.marks[max(bisect_right(self.onsets, t) - 1, 0)]
        bar = self.meters[name].bar_duration.value
        return self.names.index(name), Duration((position + (t - on) / 4) % bar)

    def meter_at(self, index: int) -> Meter:
        """Return a meter by the index :meth:`locate` gives."""
        return self.meters[self.names[index]]

    def beat_strength(self, offset: Offset) -> int:
        """Return the metric level of a position."""
        index, position = self.locate(offset)
        return self.meter_at(index).beat_strength(position)


def sustain(rows: list[dict], meters: Meters) -> None:
    """Hold a note left by leap until its beat ends, as an arpeggio's chord tones sound on."""
    voices: dict[tuple, dict[Fraction, list[dict]]] = {}
    for r in rows:
        voices.setdefault((r["staff"], r["voice"]), {}).setdefault(_onset(r), []).append(r)
    for line in voices.values():
        for t, u in itertools.pairwise(sorted(line)):
            index, position = meters.locate(Offset(t / 4))
            beat = meters.meter_at(index).beat_duration.value
            end = t + (beat - position.value % beat) * 4
            for r in line[t]:
                if all(abs(int(r["midi"]) - int(n["midi"])) > 2 for n in line[u]):
                    r["duration_qb"] = max(r["duration_qb"], end - t)


class Piece(Context):
    """A :class:`Context` read from DCML tables."""

    def __init__(self, corpus: Path, name: str, *, pedal: bool = False) -> None:
        rows = [
            r
            for r in read_table(corpus / "notes" / f"{name}.notes.tsv")
            if _onset(r) is not None and r["duration_qb"]
        ]
        meters = Meters(
            sorted(
                {
                    _onset(r): (_onset(r), r["timesig"], Fraction(r["mn_onset"])) for r in rows
                }.values()
            )
        )
        if pedal:
            sustain(rows, meters)
        self.score = type("Score", (), {"meter_map": meters})()
        self.default_key = Key("C major")
        signatures = sorted(
            (on, int(r["keysig"]))
            for r in read_table(corpus / "measures" / f"{name}.measures.tsv")
            if (on := _onset(r)) is not None
        )
        self.voices = tuple(sorted({(int(r["staff"]), int(r["voice"])) for r in rows}))
        starting: dict[Fraction, list[dict]] = {}
        for r in rows:
            starting.setdefault(_onset(r), []).append(r)
        times = sorted(starting.keys() | {_onset(r) + r["duration_qb"] for r in rows})
        sounding: list[dict] = []
        out = []
        for t, stop in itertools.pairwise(times):
            sounding = [r for r in sounding if _onset(r) + r["duration_qb"] > t]
            new = starting.get(t, [])
            sounding += new
            events = []
            attacks = []
            for voice in self.voices:
                notes = [r for r in sounding if (int(r["staff"]), int(r["voice"])) == voice]
                pitches = sorted({Pitch(r["name"]) for r in notes}, key=lambda p: p.semitones)
                length = Duration((stop - t) / 4)
                if not pitches:
                    events.append(None)
                elif len(pitches) == 1:
                    events.append(Note(pitches[0], length))
                else:
                    events.append(ChordEvent(pitches, length))
                attacks.append(any(r in new and r.get("tied") not in ("0", "-1") for r in notes))
            index = bisect_right([s[0] for s in signatures], t) - 1
            key = Key.from_signature(signatures[max(index, 0)][1])
            out.append(
                Verticality(
                    Offset(t / 4),
                    Duration((stop - t) / 4),
                    events,
                    attacks,
                    beat_strength=meters.beat_strength(Offset(t / 4)),
                    key=key,
                )
            )
        self.__dict__["verticalities"] = tuple(out)
        self.__dict__["fermatas"] = ()


def gold(corpus: Path, name: str) -> list:
    """Return the annotators' chords on the quarter-note axis."""
    out = []
    for r in read_table(corpus / "harmonies" / f"{name}.harmonies.tsv"):
        on = _onset(r)
        if on is None:
            continue
        label = None
        if r.get("chord_tones") and r.get("root") is not None:
            tonic = local_key(r["localkey"], global_key(r["globalkey"]))[0]
            tones = [int(x) for x in r["chord_tones"].split(",")]
            label = (
                (tonic + 7 * int(r["root"])) % 12,
                frozenset((tonic + 7 * x) % 12 for x in tones),
            )
        out.append((on, label))
    return sorted(out, key=lambda e: e[0])


def reading(ctx: Context, chords: tuple) -> list:
    """Return a (onset, label) line for a chord per verticality."""
    line = []
    for v, chord in zip(ctx.verticalities, chords, strict=True):
        label = None
        if chord is not None and chord.root is not None:
            root = next(p.midi % 12 for p in chord.pitches if p.pitch_name == chord.root)
            label = (int(root), frozenset(int(p.midi % 12) for p in chord.pitches))
        line.append((v.offset.quarter_length, label))
    return fill_unread(line)


def main() -> None:
    """Print per corpus and overall figures for the rules and the model."""
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--per-corpus", type=int, default=3)
    args.add_argument("--only", nargs="*")
    args.add_argument("--weights", type=Path, help="JSON weights in place of the shipped ones")
    args.add_argument("--pedal", action="store_true", help="hold notes left by leap")
    args.add_argument("--change-cost", type=float, default=48.0)
    args.add_argument("--test", action="store_true", help="score the held-out corpora")
    opts = args.parse_args()
    weights = json.loads(opts.weights.read_text()) if opts.weights else WEIGHTS
    fields = ("n", "root", "pcs", "hit", "pred", "gold", "missed7", "added7")
    total = {m: dict.fromkeys(fields, 0) for m in ("rules", "model")}
    done = 0
    for corpus in sorted(p for p in ROOT.iterdir() if (p / "harmonies").is_dir()):
        wanted = corpus.name in opts.only if opts.only else (corpus.name in HELD_OUT) == opts.test
        if not wanted:
            continue
        paths = sorted((corpus / "harmonies").glob("*.harmonies.tsv"))
        picked = paths[:: max(len(paths) // opts.per_corpus, 1)][: opts.per_corpus]
        mine = {m: dict.fromkeys(fields, 0) for m in total}
        for path in picked:
            name = path.name.removesuffix(".harmonies.tsv")
            try:
                ctx = Piece(corpus, name, pedal=opts.pedal)
                truth = gold(corpus, name)
                lines = {
                    "rules": fill_unread(predicted(ctx)),
                    "model": reading(
                        ctx, find_chords(ctx, find_keys(ctx, opts.change_cost), weights)
                    ),
                }
                end = max(truth[-1][0], lines["rules"][-1][0]) + 1
            except Exception as e:  # report and go on, the corpora are uneven
                print(f"  skipped {corpus.name}/{name}: {type(e).__name__}: {str(e)[:80]}")
                continue
            for method, line in lines.items():
                t = mine[method]
                tally(mine[method], line, truth, end)
            done += 1
        for method, t in mine.items():
            if t["n"] and t["pred"] and t["gold"]:
                show(f"{corpus.name} {method}", t)
            for k in fields:
                total[method][k] += t[k]
    print(f"== all, {done} pieces")
    for method, t in total.items():
        show(method, t)


if __name__ == "__main__":
    main()
