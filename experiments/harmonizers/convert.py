"""R3: turn sixteenth-grid lower voices (a model's output) into scores, and controls.

A *column* is one lower voice sampled every sixteenth: ``(semitones or None, onset)`` per
step. ``from_columns`` puts three columns under a chorale's soprano. Every baseline's
output goes through it, so applying it to Bach's own columns measures what the
conversion costs.
"""

from __future__ import annotations

from fractions import Fraction

from musicai.evo import FixedRhythmVoices
from musicai.score import Note, Part, Rest, Score, Voice
from musicai.theory import Duration, Key, Offset, Pitch

STEPS = 16  # per whole note
BEAT = 4  # steps per quarter-note beat
NAMES = ("Alto", "Tenor", "Bass")

# a step's pitch is a MIDI number, or a spelled pitch name to keep as written
Column = list[tuple[int | str | None, bool]]


def columns(score: Score) -> list[Column]:
    """Sample the three lower voices of a score on the sixteenth grid."""
    out: list[Column] = []
    for voice in score.voices[1:]:
        col: Column = []
        for e in voice.events:
            steps = Fraction(e.duration.value) * STEPS
            if steps.denominator != 1:
                raise ValueError("event off the sixteenth grid")
            midi = int(e.pitches[0].semitones) if isinstance(e, Note) else None
            col += [(midi, k == 0) for k in range(int(steps))]
        out.append(col)
    return out


def _step(offset: Offset) -> int:
    return int(Fraction(offset.value) * STEPS)


def piano_roll(score: Score, cols: list[Column]) -> list[Column]:
    """Forget articulation: a repeated pitch is restruck only on a beat (Coconet's case)."""
    mm = score.meter_map
    out = []
    for col in cols:
        new: Column = []
        for i, (p, _) in enumerate(col):
            _, within = mm.locate(Offset(Fraction(i, STEPS)))
            beat = int(Fraction(within.value) * STEPS) % BEAT == 0
            new.append((p, i == 0 or p != col[i - 1][0] or beat))
        out.append(new)
    return out


def from_columns(template: Score, cols: list[Column], *, respell: bool = True) -> Score:
    """Return the template's soprano over three lower-voice columns.

    Pitches are spelled by the key in force (``Key.spell``); with ``respell=False`` the
    template's own pitch of the same height is used where there is one (testing only).
    """
    soprano = template.voices[0]
    total = sum(int(Fraction(e.duration.value) * STEPS) for e in soprano.events)
    fermatas: set[int] = set()
    for offset, e in soprano.timed():
        if getattr(e, "fermata", False):
            fermatas.add(_step(offset))
    own = {}
    if not respell:
        for v in template.voices[1:]:
            for e in v.events:
                if isinstance(e, Note):
                    own[int(e.pitches[0].semitones)] = e.pitches[0]
    parts = [template.parts[0].with_voices([soprano])]
    for raw, name in zip(cols, NAMES, strict=True):
        col = (raw + [(None, False)] * total)[:total]
        events = []
        start = 0
        for i in range(1, total + 1):
            if i < total and col[i][0] == col[start][0] and not col[i][1]:
                continue
            midi = col[start][0]
            length = Duration(Fraction(i - start, STEPS))
            held = any(start <= f < i for f in fermatas)
            if midi is None:
                events.append(Rest(length, fermata=held))
            else:
                key = template.key_map.key_at(Offset(Fraction(start, STEPS)))
                pitch = _pitch(midi, key, own)
                events.append(Note(pitch, length, fermata=held))
            start = i
        parts.append(Part(Voice(events), name=name))
    return Score(
        parts, meter=template.meter_map, key=template.key_map, metadata=dict(template.metadata)
    )


def _pitch(value: int | str, key: Key, own: dict[int, Pitch]) -> Pitch:
    if isinstance(value, str):
        return Pitch(value)
    return own.get(value) or key.spell(Fraction(value))


def homorhythmic(score: Score) -> Score:
    """Return the lower voices sampled at each soprano onset (our genomes' rhythm)."""
    genome = FixedRhythmVoices(score)
    return genome.decode(genome.encode(score))
