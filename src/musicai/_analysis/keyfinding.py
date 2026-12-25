"""Choose local keys from a score's sonorities.

A hidden Markov model over the 24 major and minor keys, one step per quarter note. A key is
scored by the pitch classes sounding, the chord read there, the chord at each fermata and at
the end, and its distance from the written key signature. Changing key costs more the farther
the new key is. The counts below come from 305 Bach chorales with the Roman numeral analyses
of the When-in-Rome corpus (https://github.com/MarkGotham/When-in-Rome, CC BY-SA 4.0, chorale
analyses by Dmitri Tymoczko). ``experiments/romanalysis/keyfind.py`` fits and scores them,
and its ``--tables`` option prints them as they stand here.
"""

from __future__ import annotations

import math
from fractions import Fraction

from musicai.fitness.context import Context
from musicai.theory import Key, Mode

# Pitch-class time (quarter notes) above the tonic, major then minor.
_PC = (
    (6110, 81, 3900, 25, 4864, 2975, 211, 6508, 122, 2605, 178, 2971),
    (3976, 40, 2942, 2712, 461, 1996, 120, 4688, 1100, 392, 622, 1882),
)
# Quarter notes per (degree in semitones, quality), major then minor.
# fmt: off
_CHORD = (
    {
        (0, 0): 3723, (0, 1): 6, (0, 3): 1, (0, 4): 43, (0, 6): 26, (0, 9): 158, (1, 2):
        11, (1, 8): 6, (2, 0): 42, (2, 1): 361, (2, 2): 1, (2, 4): 65, (2, 5): 337, (2,
        7): 1, (2, 9): 92, (3, 6): 1, (3, 8): 1, (4, 0): 63, (4, 1): 125, (4, 2): 6, (4,
        4): 11, (4, 5): 30, (4, 7): 4, (4, 8): 1, (4, 9): 69, (5, 0): 862, (5, 1): 6,
        (5, 3): 1, (5, 4): 2, (5, 6): 72, (5, 9): 21, (6, 2): 17, (6, 7): 4, (6, 8): 7,
        (6, 9): 1, (7, 0): 1698, (7, 1): 17, (7, 4): 366, (7, 5): 8, (7, 6): 1, (7, 9):
        105, (8, 0): 1, (8, 2): 2, (8, 8): 11, (9, 0): 29, (9, 1): 607, (9, 4): 13, (9,
        5): 54, (9, 7): 4, (9, 9): 53, (10, 0): 11, (10, 9): 2, (11, 0): 1, (11, 1): 2,
        (11, 2): 190, (11, 4): 1, (11, 5): 1, (11, 7): 38, (11, 8): 1, (11, 9): 19,
    },
    {
        (0, 0): 380, (0, 1): 2139, (0, 4): 32, (0, 5): 18, (0, 9): 139, (1, 0): 10, (1,
        4): 1, (1, 9): 1, (2, 0): 18, (2, 1): 38, (2, 2): 78, (2, 4): 22, (2, 5): 4, (2,
        7): 275, (2, 9): 61, (3, 0): 118, (3, 3): 37, (3, 4): 1, (3, 5): 1, (3, 6): 3,
        (3, 9): 38, (4, 1): 2, (4, 2): 9, (4, 7): 3, (4, 8): 9, (4, 9): 5, (5, 0): 94,
        (5, 1): 320, (5, 4): 72, (5, 5): 42, (5, 9): 19, (6, 0): 1, (6, 8): 44, (6, 9):
        3, (7, 0): 1323, (7, 1): 145, (7, 4): 180, (7, 5): 12, (7, 7): 3, (7, 9): 65,
        (8, 0): 227, (8, 4): 1, (8, 6): 23, (8, 9): 57, (9, 0): 1, (9, 1): 2, (9, 2):
        11, (9, 7): 21, (9, 8): 1, (9, 9): 8, (10, 0): 86, (10, 1): 2, (10, 3): 1, (10,
        4): 11, (10, 5): 2, (10, 6): 1, (10, 9): 2, (11, 2): 124, (11, 7): 1, (11, 8):
        97, (11, 9): 8,
    },
)
# fmt: on
# The chord under each fermata, major then minor.
# fmt: off
_FERMATA = (
    {
        (0, 0): 736, (0, 1): 1, (0, 4): 2, (0, 9): 50, (1, 8): 1, (2, 0): 2, (2, 1): 7,
        (4, 0): 10, (4, 1): 5, (5, 0): 37, (5, 9): 1, (6, 2): 1, (7, 0): 146, (7, 4): 5,
        (7, 9): 1, (8, 0): 1, (9, 0): 6, (9, 1): 23, (9, 4): 1, (10, 0): 1,
    },
    {
        (0, 0): 164, (0, 1): 266, (0, 4): 1, (0, 9): 39, (2, 0): 1, (2, 1): 1, (2, 4):
        1, (3, 0): 6, (5, 0): 5, (5, 1): 6, (6, 0): 1, (7, 0): 274, (7, 1): 12, (7, 4):
        10, (7, 9): 2, (8, 0): 18, (10, 0): 9, (10, 1): 1,
    },
)
# fmt: on
# The last chord, major then minor.
# fmt: off
_FINAL = (
    {
        (0, 0): 145, (0, 9): 3, (4, 0): 1, (7, 0): 2,
    },
    {
        (0, 0): 120, (0, 1): 9, (0, 9): 3, (7, 0): 22,
    },
)
# fmt: on

_QUALITIES = {
    (0, 4, 7): 0,
    (0, 3, 7): 1,
    (0, 3, 6): 2,
    (0, 4, 8): 3,
    (0, 4, 7, 10): 4,
    (0, 3, 7, 10): 5,
    (0, 4, 7, 11): 6,
    (0, 3, 6, 10): 7,
    (0, 3, 6, 9): 8,
}
_OTHER = len(_QUALITIES)
# Weights on each term, tuned on the chorales.
_W_PC, _W_CHORD, _W_FERMATA, _W_FINAL = 2.0, 1.0, 1.0, 0.5
_W_DISTANCE, _W_MODE, _W_SIGNATURE = 2.0, 2.0, 0.5
CHANGE_COST = 6.0

# A key state is tonic pitch class + 12 * mode (0 major, 1 minor).
_STATES = [(k % 12, k // 12) for k in range(24)]
_FIFTHS = [(((t + 3 * m) * 7) + 5) % 12 - 5 for t, m in _STATES]


def _circle(a: int, b: int) -> int:
    return min((a - b) % 12, (b - a) % 12)


def _log_table(counts: dict[tuple[int, int], int]) -> dict[tuple[int, int], float]:
    # Add-one smoothing over every (degree, quality).
    total = sum(counts.values()) + 12 * (_OTHER + 1)
    return {
        (d, q): math.log((counts.get((d, q), 0) + 1) / total)
        for d in range(12)
        for q in range(_OTHER + 1)
    }


_LOG_PC = [[math.log((v + 1) / (sum(row) + 12)) for v in row] for row in _PC]
_LOG_CHORD = [_log_table(c) for c in _CHORD]
_LOG_FERMATA = [_log_table(c) for c in _FERMATA]
_LOG_FINAL = [_log_table(c) for c in _FINAL]


# What a minor key written with a Dorian signature costs on top of its distance.
_DORIAN_COST = 0.5


def _signature_cost(written: int) -> list[float]:
    # Per key state: the distance in fifths from the key's own signature to the written one.
    costs = []
    for fifths, (_, minor) in zip(_FIFTHS, _STATES, strict=True):
        cost = float(_circle(fifths, written))
        if minor:
            # A Dorian signature has one flat fewer than the minor key it stands for.
            cost = min(cost, _circle(fifths + 1, written) + _DORIAN_COST)
        costs.append(cost)
    return costs


def _label(pitch_classes: frozenset[int], root: int) -> tuple[int, int]:
    intervals = tuple(sorted((p - root) % 12 for p in pitch_classes))
    return root, _QUALITIES.get(intervals, _OTHER)


def _spell(state: int, written: int) -> Key:
    mode = _STATES[state][1]
    # Of the enharmonic spellings, take the one nearest the written signature.
    fifths = min(
        (f for f in (_FIFTHS[state] - 12, _FIFTHS[state], _FIFTHS[state] + 12) if abs(f) <= 7),
        key=lambda f: abs(f - written),
    )
    return Key.from_signature(fifths, Mode.MINOR if mode else Mode.MAJOR)


def _steps(
    ctx: Context, onsets: list[Fraction], sounding: list[tuple[int, Fraction]]
) -> tuple[list[list[float]], list[tuple[int, int] | None], list[int]]:
    # Per quarter note: time on each pitch class, the main chord and the written signature.
    # A sonority counts for its own length: it stops at the next verticality, so a rest is
    # silence, and the last one sounds as long as it is written. The tables above were
    # fitted with this counting (experiments/romanalysis/keyfind.py), so the two must change
    # together.
    stops = [
        onset + Fraction(ctx.verticalities[i].duration.quarter_length) for i, onset in sounding
    ]
    steps = math.ceil(max(stops))
    time = [[0.0] * 12 for _ in range(steps)]
    weight: list[dict[tuple[int, int], float]] = [{} for _ in range(steps)]
    written = [ctx.keys[0].signature] * steps
    for (i, onset), stop in zip(sounding, stops, strict=True):
        events = ctx.verticalities[i].events
        pcs = {p.midi % 12 for e in events if e is not None for p in e.pitches}
        chord = ctx.harmonies[i]
        label = None
        if chord is not None and chord.root is not None:
            root = next(p.midi % 12 for p in chord.pitches if p.pitch_name == chord.root)
            label = _label(frozenset(p.midi % 12 for p in chord.pitches), root)
        for step in range(int(onset), math.ceil(stop)):
            span = float(min(stop, Fraction(step + 1)) - max(onset, Fraction(step)))
            written[step] = ctx.keys[i].signature
            for p in pcs:
                time[step][p] += span
            if label is not None:
                weight[step][label] = weight[step].get(label, 0.0) + span
    chords = [max(w, key=w.__getitem__) if w else None for w in weight]
    return time, chords, written


def _emissions(
    time: list[list[float]],
    chords: list[tuple[int, int] | None],
    written: list[int],
    fermatas: set[int],
) -> list[list[float]]:
    steps = len(chords)
    costs = {w: _signature_cost(w) for w in set(written)}
    emit = []
    for step in range(steps):
        chord_label = chords[step]
        row = []
        for k, (tonic, mode) in enumerate(_STATES):
            value = _W_PC * sum(time[step][(tonic + d) % 12] * _LOG_PC[mode][d] for d in range(12))
            if chord_label is not None:
                degree = ((chord_label[0] - tonic) % 12, chord_label[1])
                value += _W_CHORD * _LOG_CHORD[mode][degree]
                if step in fermatas:
                    value += _W_FERMATA * _LOG_FERMATA[mode][degree]
                if step == steps - 1:
                    value += _W_FINAL * _LOG_FINAL[mode][degree]
            row.append(value - _W_SIGNATURE * costs[written[step]][k])
        emit.append(row)

    return emit


def _search(emit: list[list[float]], change_cost: float) -> list[int]:
    # Viterbi over the 24 keys.
    move = [
        [
            0.0
            if j == k
            else -(
                change_cost
                + _W_DISTANCE * _circle(_FIFTHS[j], _FIFTHS[k])
                + _W_MODE * (_STATES[j][1] != _STATES[k][1])
            )
            for j in range(24)
        ]
        for k in range(24)
    ]
    score = emit[0]
    back = []
    for row in emit[1:]:
        best = []
        for k in range(24):
            totals = [score[j] + move[k][j] for j in range(24)]
            best.append(totals.index(max(totals)))
        score = [score[j] + move[k][j] + row[k] for k, j in enumerate(best)]
        back.append(best)
    path = [score.index(max(score))]
    for best in reversed(back):
        path.append(best[path[-1]])
    path.reverse()
    return path


def find_keys(ctx: Context, change_cost: float = CHANGE_COST) -> tuple[Key, ...]:
    """Return the most probable key at each verticality of ``ctx``."""
    onsets = [Fraction(v.offset.quarter_length) for v in ctx.verticalities]
    sounding = [
        (i, onset)
        for i, (v, onset) in enumerate(zip(ctx.verticalities, onsets, strict=True))
        if any(e is not None and e.pitches for e in v.events)
    ]
    if not sounding:
        return ctx.keys
    time, chords, written = _steps(ctx, onsets, sounding)
    fermatas = {int(onsets[i]) for i in ctx.fermatas if int(onsets[i]) < len(chords)}
    path = _search(_emissions(time, chords, written, fermatas), change_cost)
    return tuple(
        _spell(path[min(int(onset), len(path) - 1)], ctx.keys[i].signature)
        for i, onset in enumerate(onsets)
    )
