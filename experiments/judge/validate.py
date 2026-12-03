"""R1 step 3: check that each judge prefers Bach to corrupted Bach (``PLAN.md``, step 4).

On the ten test chorales, the lower voices are corrupted in four ways, keeping the melody
and every rhythm:

* ``bass-octave``: the bass an octave higher (where it stays in range of the tokens);
* ``chord-tone``: each lower note replaced by another tone sounding at that moment, in the
  same voice's octave (wrong voicing, right harmony);
* ``alto-step``: the alto a whole step higher (wrong notes in one voice);
* ``random``: each lower note a random pitch in its voice's range.

Every judge scores Bach and each corruption: J-net (each trained seed, bits of note onsets
in the lower voices), J-ngram (n-gram style model on half B) and, for reference, the
half-A fitness model. A judge passes if it rates Bach better than every corruption on at
least nine of the ten chorales, and rates ``random`` the worst on average.

Usage (``musicai-judge`` env, one GPU)::

    python experiments/judge/validate.py
"""

from __future__ import annotations

import json
import random
import statistics
from pathlib import Path

import torch
from net import judge_bits, load

from musicai.fitness import Context, StyleModel
from musicai.io import load_chorale
from musicai.score import Note, Score, Voice
from musicai.score.ranges import SATB
from musicai.theory import Interval, Offset, Pitch

HERE = Path(__file__).parent
OUT = HERE / "results"
CORRUPTIONS = ("bass-octave", "chord-tone", "alto-step", "random")


def _rebuild(score: Score, lower: list[Voice]) -> Score:
    return Score([score.voices[0], *lower], meter=score.meter_map, key=score.key_map)


def _map_notes(voice: Voice, f) -> Voice:
    return Voice(
        [
            Note(f(e), e.duration, fermata=e.fermata) if isinstance(e, Note) else e
            for e in voice.events
        ]
    )


def corrupt(score: Score, kind: str, rng: random.Random) -> Score:
    _, a, t, b = score.voices
    if kind == "bass-octave":
        return _rebuild(score, [a, t, _map_notes(b, lambda n: n.pitch + Interval("P8"))])
    if kind == "alto-step":
        return _rebuild(score, [_map_notes(a, lambda n: n.pitch + Interval("M2")), t, b])
    if kind == "random":
        out = []
        for voice, rng_ in zip((a, t, b), SATB[1:], strict=True):
            lo, hi = int(rng_.low.semitones), int(rng_.high.semitones)
            out.append(_map_notes(voice, lambda n, lo=lo, hi=hi: _midi(rng.randint(lo, hi))))
        return _rebuild(score, out)
    if kind == "chord-tone":
        ctx = Context(score)
        sounding = [
            (v.offset, {p.pitch_class.value for p in ps if p is not None})
            for v, ps in zip(ctx.verticalities, ctx.pitches, strict=True)
        ]

        def other_tone(n: Note, at) -> Pitch:
            pcs = next((pc for o, pc in reversed(sounding) if o <= at), set())
            choices = sorted(pcs - {n.pitch.pitch_class.value}) or [n.pitch.pitch_class.value]
            pc = rng.choice(choices)
            base = int(n.pitch.semitones)
            return _midi(
                min(
                    (base + d for d in range(-6, 6) if (base + d) % 12 == pc),
                    key=lambda m: abs(m - base),
                )
            )

        out = []
        for voice in (a, t, b):
            events, offset = [], Offset(0)
            for e in voice.events:
                events.append(
                    Note(other_tone(e, offset), e.duration, fermata=e.fermata)
                    if isinstance(e, Note)
                    else e
                )
                offset = offset + e.duration
            out.append(Voice(events))
        return _rebuild(score, out)
    raise ValueError(kind)


def _midi(m: int) -> Pitch:
    names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    return Pitch(f"{names[m % 12]}{m // 12 - 1}")


def ngram_bits(model: StyleModel, score: Score) -> float:
    x = model.cross_entropy(Context(score))
    return sum(x.values()) / len(x)


def main() -> None:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    split = json.loads((OUT / "split.json").read_text())
    nets = {
        p.stem.replace("jnet_", "J-net "): load(str(p), device)
        for p in sorted(OUT.glob("jnet_seed*.pt"))
    }
    ngrams = {
        "J-ngram (B)": StyleModel.load(OUT / "ngram_B.json"),
        "fitness model (A)": StyleModel.load(OUT / "style_A.json"),
    }
    rows = []
    for name in split["test"]:
        bach = load_chorale(name)
        rng = random.Random(name)
        versions = {"bach": bach} | {k: corrupt(bach, k, rng) for k in CORRUPTIONS}
        for version, score in versions.items():
            row = {"chorale": name, "version": version}
            for label, net in nets.items():
                r = judge_bits(net, score, device)
                row[label] = None if r is None else r["onsets"]
            for label, m in ngrams.items():
                row[label] = ngram_bits(m, score)
            rows.append(row)
        print(name, flush=True)
    judges = [*nets, *ngrams]
    lines = [
        "# Judge validation: Bach against corrupted Bach (ten test chorales)",
        "",
        "Mean bits (lower is more Bach-like). *Wins*: chorales where Bach scores better than "
        "every corruption. J-net counts note onsets of the alto, tenor and bass.",
        "",
        "| Judge | Bach | " + " | ".join(CORRUPTIONS) + " | Wins | Passes |",
        "|---|---|" + "---|" * len(CORRUPTIONS) + "---|---|",
    ]
    verdict = {}
    for j in judges:
        mean = {
            v: statistics.mean(r[j] for r in rows if r["version"] == v and r[j] is not None)
            for v in ("bach", *CORRUPTIONS)
        }
        wins = 0
        for name in split["test"]:
            by = {r["version"]: r[j] for r in rows if r["chorale"] == name}
            if all(by[c] is not None and by["bach"] < by[c] for c in CORRUPTIONS):
                wins += 1
        passes = wins >= 9 and mean["random"] == max(mean.values())
        verdict[j] = passes
        lines.append(
            f"| {j} | {mean['bach']:.3f} | "
            + " | ".join(f"{mean[c]:.3f}" for c in CORRUPTIONS)
            + f" | {wins}/10 | {'yes' if passes else 'no'} |"
        )
    (OUT / "validation.json").write_text(json.dumps({"rows": rows, "passes": verdict}, indent=1))
    (OUT / "validation.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
