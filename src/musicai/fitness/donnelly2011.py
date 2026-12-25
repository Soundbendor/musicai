"""The fifteen fitness rules of Donnelly and Sheppard (2011).

The paper ("Evolving Four-Part Harmony Using Genetic Algorithms", EvoApplications
2011, LNCS 6625, pp. 273-282) composes four parts in C major from a single chord. Its
fitness is a weighted sum of fifteen rules in three groups, each rule scored
``(n - v) / n`` from its opportunities ``n`` and violations ``v``:

- **melody** (ten rules): opening chord, closing chord, final cadence, part range,
  leap height, leap resolution, voice crossing, voice range, repeating pitch and
  stepwise motion;
- **harmony** (three): parallel octaves, parallel fifths and vertical consonance;
- **rhythm** (two): rhythmic variation and note repetition.

Each group is normalized to ``[0, 1]`` and the groups are added, so fitness lies in
``[0, 3]``. :func:`donnelly2011_rules` builds that rule set.

The rules here follow the paper's text. Where it leaves a detail open, the choice made
is stated in the rule's Notes. They are kept apart from
:func:`~musicai.fitness.chorale_rules`, which are MusicAI's own rules, calibrated on
Bach.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import override

from musicai.fitness.context import Context, top_pitch
from musicai.fitness.core import Rule, RuleResult, RuleSet, Violation
from musicai.score.events import Note
from musicai.score.ranges import VoiceRange
from musicai.theory import Offset, Pitch

__all__ = [
    "PAPER_RANGES",
    "ClosingChord",
    "FinalCadence",
    "LeapHeight",
    "LeapResolution",
    "NoteRepetition",
    "OpeningChord",
    "ParallelFifths",
    "ParallelOctaves",
    "PartRange",
    "RepeatingPitch",
    "RhythmicVariation",
    "StepwiseMotion",
    "VerticalConsonance",
    "VoiceCrossing",
    "VoiceRange2011",
    "donnelly2011_rules",
]

#: The part ranges of the paper's Fig. 3: soprano E4-C6, alto G3-E5, tenor C3-G4 and
#: bass E2-E4.
PAPER_RANGES: tuple[VoiceRange, ...] = (
    VoiceRange(Pitch("E4"), Pitch("C6"), name="Soprano"),
    VoiceRange(Pitch("G3"), Pitch("E5"), name="Alto"),
    VoiceRange(Pitch("C3"), Pitch("G4"), name="Tenor"),
    VoiceRange(Pitch("E2"), Pitch("E4"), name="Bass"),
)

_TONIC = frozenset({0, 4, 7})  # pitch classes of the C-major triad
_STEP = (1, 2)  # semitones of a melodic step


def _notes(ctx: Context) -> Iterator[tuple[int, list[tuple[Offset, Note]]]]:
    """Yield each voice's index and its notes with their offsets (rests skipped)."""
    for k, voice in enumerate(ctx.voices):
        yield k, [(off, e) for off, e in voice.timed() if isinstance(e, Note)]


def _intervals(ctx: Context) -> Iterator[tuple[int, list[tuple[Offset, Fraction]]]]:
    """Yield each voice's index and its melodic intervals in semitones, with offsets."""
    for k, notes in _notes(ctx):
        yield (
            k,
            [(off, b.pitch.semitones - a.pitch.semitones) for (_, a), (off, b) in pairwise(notes)],
        )


def _two_note_opportunities(ctx: Context) -> int:
    """Return the paper's ``n`` for two-note rules: notes per part minus one, summed."""
    return sum(max(len(notes) - 1, 0) for _, notes in _notes(ctx))


def _note_count(ctx: Context) -> int:
    return sum(len(notes) for _, notes in _notes(ctx))


def _sounding(row: Sequence[Pitch | None]) -> list[Pitch]:
    return [p for p in row if p is not None]


def _is_tonic(row: Sequence[Pitch | None]) -> bool:
    ps = _sounding(row)
    return bool(ps) and all(p.semitones % 12 in _TONIC for p in ps)


def _runs(values: Sequence[object]) -> Iterator[int]:
    """Yield, for each position, the length of the run of equal values ending there."""
    run = 0
    for i, v in enumerate(values):
        run = run + 1 if i and v == values[i - 1] else 1
        yield run


# ---------------------------------------------------------------- melody
@dataclass(frozen=True)
class OpeningChord(Rule):
    """The first chord is a tonic chord (every sounding pitch is C, E or G).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> OpeningChord()(Score(Voice("E5w") | Voice("C4w"))).score
    1.0
    >>> OpeningChord()(Score(Voice("D5w") | Voice("C4w"))).score
    0.0
    """

    name = "opening-chord"
    description = "The first chord should be a tonic chord."

    @override
    def check(self, ctx: Context) -> RuleResult:
        if not ctx.verticalities:
            return self._result(0, ())
        ok = _is_tonic(ctx.pitches[0])
        found = [] if ok else [self._violation(Offset(0), (), "opens off the tonic chord")]
        return self._result(1, found)


@dataclass(frozen=True)
class ClosingChord(Rule):
    """The last chord is a tonic chord (every sounding pitch is C, E or G).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> ClosingChord()(Score(Voice("D5h C5h") | Voice("G3h C4h"))).score
    1.0
    """

    name = "closing-chord"
    description = "The final chord should be a tonic chord."

    @override
    def check(self, ctx: Context) -> RuleResult:
        if not ctx.verticalities:
            return self._result(0, ())
        ok = _is_tonic(ctx.pitches[-1])
        v = ctx.verticalities[-1]
        found = [] if ok else [self._violation(v.offset, (), "closes off the tonic chord")]
        return self._result(1, found)


@dataclass(frozen=True)
class FinalCadence(Rule):
    """The piece ends on an authentic cadence.

    The bass moves to C from a fifth above or a fourth below (from G), and every other
    part moves to its last note by step.

    Notes
    -----
    The "last two chords" are read as each part's last two notes, which is what the
    paper's chromosome (independent parts) makes available. There is one opportunity
    per part; a part with a single note fails.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("D5h C5h") | Voice("B4h C5h") | Voice("F4h E4h") | Voice("G3h C3h"))
    >>> FinalCadence()(s).score
    1.0
    >>> FinalCadence()(Score(Voice("E5h C5h") | Voice("G3h C3h"))).score
    0.5
    """

    name = "final-cadence"
    description = "The last two chords should form an authentic cadence."

    @override
    def check(self, ctx: Context) -> RuleResult:
        parts = list(_notes(ctx))
        found: list[Violation] = []
        for k, notes in parts:
            bass = k == len(parts) - 1
            if len(notes) < 2:
                found.append(self._violation(Offset(0), (k,), "no approach to the last note"))
                continue
            (_, a), (off, b) = notes[-2], notes[-1]
            move = b.pitch.semitones - a.pitch.semitones
            if bass:
                ok = b.pitch.semitones % 12 == 0 and move in (-7, 5)
                why = "bass does not close G-C"
            else:
                ok = abs(move) in _STEP
                why = "does not close by step"
            if not ok:
                found.append(self._violation(off, (k,), why))
        return self._result(len(parts), found)


@dataclass(frozen=True)
class PartRange(Rule):
    """No part spans more than a thirteenth (21 semitones).

    Parameters
    ----------
    largest : int, default 21
        The widest span allowed, in semitones.

    Notes
    -----
    The paper says "a 13th (octave and a fifth)"; the parts of its Fig. 3 span
    thirteenths, so 21 semitones is used. Opportunities are notes, as the paper gives
    for this rule; a note violates when another note of its part is more than a
    thirteenth away.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> PartRange()(Score([Voice("C4q A5q C4q")])).score
    1.0
    >>> len(PartRange()(Score([Voice("C4q C6q")])))
    2
    """

    largest: int = 21
    name = "part-range"
    description = "No part should span more than a 13th."

    @override
    def check(self, ctx: Context) -> RuleResult:
        found = []
        for k, notes in _notes(ctx):
            if not notes:
                continue
            st = [n.pitch.semitones for _, n in notes]
            lo, hi = min(st), max(st)
            for (off, n), s in zip(notes, st, strict=True):
                if s - lo > self.largest or hi - s > self.largest:
                    found.append(self._violation(off, (k,), f"{n.pitch} stretches the part"))
        return self._result(_note_count(ctx), found)


@dataclass(frozen=True)
class LeapHeight(Rule):
    """No leap is larger than a ninth (14 semitones).

    Parameters
    ----------
    largest : int, default 14
        The largest leap allowed, in semitones.

    Notes
    -----
    As in every 2011 rule a rest does not break the melody: the leap is measured
    between the notes on either side of it. A chord event inside a voice counts as its
    highest pitch.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in LeapHeight()(Score([Voice("C4q E5q")]))]
    ['leap of 16 semitones']
    """

    largest: int = 14
    name = "leap-height"
    description = "Leaps should be no more than a 9th."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for k, voice in enumerate(ctx.voices):
            line = [(off, p) for off, e in voice.timed() if (p := top_pitch(e)) is not None]
            n += max(len(line) - 1, 0)
            for (_, a), (off, b) in pairwise(line):
                d = abs(b.semitones - a.semitones)
                if d > self.largest:
                    found.append(self._violation(off, (k,), f"leap of {d} semitones"))
        return self._result(n, found)


@dataclass(frozen=True)
class LeapResolution(Rule):
    """A leap larger than a major sixth is followed by a step in the other direction.

    Parameters
    ----------
    largest : int, default 9
        Leaps larger than this many semitones must resolve.

    Notes
    -----
    A leap that ends a part has nothing to resolve to and is not counted.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> LeapResolution()(Score([Voice("C4q B4q A4q")])).score
    1.0
    >>> len(LeapResolution()(Score([Voice("C4q B4q C5q")])))
    1
    """

    largest: int = 9
    name = "leap-resolution"
    description = "Leaps larger than a major sixth should resolve by step the other way."

    @override
    def check(self, ctx: Context) -> RuleResult:
        found = []
        for k, ivs in _intervals(ctx):
            for (off, d), (_, nxt) in pairwise(ivs):
                if abs(d) > self.largest and not (abs(nxt) in _STEP and nxt * d < 0):
                    found.append(self._violation(off, (k,), "leap not resolved by step"))
        return self._result(_two_note_opportunities(ctx), found)


@dataclass(frozen=True)
class VoiceCrossing(Rule):
    """No lower part sounds above a higher part.

    Opportunities are the pairs of sounding parts at each verticality.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> len(VoiceCrossing()(Score(Voice("C4h E5h") | Voice("E4h C5h"))))
    1
    """

    name = "voice-crossing"
    description = "A lower part should not sound above an upper part."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for v, row in zip(ctx.verticalities, ctx.pitches, strict=True):
            for i in range(len(row)):
                for j in range(i + 1, len(row)):
                    hi, lo = row[i], row[j]
                    if hi is None or lo is None:
                        continue
                    n += 1
                    if lo.semitones > hi.semitones:
                        found.append(self._violation(v.offset, (i, j), "parts cross"))
        return self._result(n, found)


@dataclass(frozen=True)
class VoiceRange2011(Rule):
    """Every note lies in its part's range (the paper's Fig. 3, :data:`PAPER_RANGES`).

    Parameters
    ----------
    ranges : sequence of VoiceRange
        One range per part, top part first.

    Notes
    -----
    Opportunities are the notes of the parts that have a range. A part beyond the last
    range is not checked and not counted.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> len(VoiceRange2011()(Score([Voice("D4q E4q")])))
    1
    """

    ranges: tuple[VoiceRange, ...] = PAPER_RANGES
    name = "voice-range"
    description = "Each part should stay in its range."

    @override
    def check(self, ctx: Context) -> RuleResult:
        count, found = 0, []
        for k, notes in _notes(ctx):
            if k >= len(self.ranges):
                continue
            r = self.ranges[k]
            count += len(notes)
            for off, n in notes:
                if n.pitch not in r:
                    found.append(self._violation(off, (k,), f"{n.pitch} outside {r.name}"))
        return self._result(count, found)


@dataclass(frozen=True)
class RepeatingPitch(Rule):
    """No part plays the same pitch more than three times in a row.

    Every note after the third of a run is a violation; opportunities are notes.

    Parameters
    ----------
    longest : int, default 3
        The longest run of one pitch allowed.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> len(RepeatingPitch()(Score([Voice("C4q C4q C4q C4q C4q")])))
    2
    """

    longest: int = 3
    name = "repeating-pitch"
    description = "No part should repeat a pitch more than three times in a row."

    @override
    def check(self, ctx: Context) -> RuleResult:
        found = []
        for k, notes in _notes(ctx):
            runs = _runs([n.pitch.semitones for _, n in notes])
            for (off, n), run in zip(notes, runs, strict=True):
                if run > self.longest:
                    found.append(self._violation(off, (k,), f"{n.pitch} repeated {run} times"))
        return self._result(_note_count(ctx), found)


@dataclass(frozen=True)
class StepwiseMotion(Rule):
    """At least half of each part's melodic intervals are steps.

    Notes
    -----
    There is one opportunity per part with at least one interval. A repeated pitch is
    not a step.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> StepwiseMotion()(Score(Voice("C5q D5q G5q") | Voice("C4q G4q C4q"))).score
    0.5
    """

    name = "stepwise-motion"
    description = "At least half of each part's intervals should be steps."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for k, ivs in _intervals(ctx):
            if not ivs:
                continue
            n += 1
            steps = sum(abs(d) in _STEP for _, d in ivs)
            if 2 * steps < len(ivs):
                msg = f"{steps} of {len(ivs)} intervals are steps"
                found.append(self._violation(ivs[0][0], (k,), msg))
        return self._result(n, found)


# ---------------------------------------------------------------- harmony
def _parallels(rule: Rule, ctx: Context, semitones: int, what: str) -> RuleResult:
    """Count pairs of moving parts and flag those that keep the interval ``semitones``.

    The interval is the higher-numbered part subtracted from the lower-numbered one,
    modulo 12, with no reordering by pitch (the 2011 definition).
    """
    n, found = 0, []
    rows = ctx.pitches
    for t in range(1, len(rows)):
        a, b = rows[t - 1], rows[t]
        for i in range(len(b)):
            for j in range(i + 1, len(b)):
                pa, qa, pb, qb = a[i], a[j], b[i], b[j]
                if pa is None or qa is None or pb is None or qb is None:
                    continue
                if pa.semitones == pb.semitones or qa.semitones == qb.semitones:
                    continue  # both parts must move to new notes
                n += 1
                before = (pa.semitones - qa.semitones) % 12
                after = (pb.semitones - qb.semitones) % 12
                if before == after == semitones:
                    off = ctx.verticalities[t].offset
                    found.append(rule._violation(off, (i, j), f"parallel {what}"))
    return rule._result(n, found)


@dataclass(frozen=True)
class ParallelOctaves(Rule):
    """No two parts move in octaves (or unisons) to new notes.

    Opportunities are pairs of parts that both move between consecutive verticalities.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> len(ParallelOctaves()(Score(Voice("C5h D5h") | Voice("C4h D4h"))))
    1
    """

    name = "parallel-octaves"
    description = "No two parts should move in parallel octaves."

    @override
    def check(self, ctx: Context) -> RuleResult:
        return _parallels(self, ctx, 0, "octaves")


@dataclass(frozen=True)
class ParallelFifths(Rule):
    """No two parts move in perfect fifths (7 semitones, or compound) to new notes.

    Notes
    -----
    The interval is measured from the lower part of the score up to the upper part,
    by part order and not by pitch, as in the 2011 definition. Where two parts cross,
    a fifth therefore reads as a fourth and is not flagged, and a fourth reads as a
    fifth and is. :class:`~musicai.fitness.ParallelPerfects` orders the two pitches
    first.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> len(ParallelFifths()(Score(Voice("G4h A4h") | Voice("C4h D4h"))))
    1
    """

    name = "parallel-fifths"
    description = "No two parts should move in parallel fifths."

    @override
    def check(self, ctx: Context) -> RuleResult:
        return _parallels(self, ctx, 7, "fifths")


@dataclass(frozen=True)
class VerticalConsonance(Rule):
    """No two sounding parts form a second, fourth or seventh.

    Notes
    -----
    Intervals are classed by their spelled size, so F-B (an augmented fourth) is
    dissonant and B-F (a diminished fifth) is not. Opportunities are the pairs of
    sounding parts at each verticality.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in VerticalConsonance()(Score(Voice("F4w") | Voice("C4w")))]
    ['P4 between parts 0 and 1']
    """

    name = "vertical-consonance"
    description = "No two parts should form a second, fourth or seventh."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for v, row in zip(ctx.verticalities, ctx.pitches, strict=True):
            for i in range(len(row)):
                for j in range(i + 1, len(row)):
                    p, q = row[i], row[j]
                    if p is None or q is None:
                        continue
                    n += 1
                    hi, lo = (p, q) if p.semitones >= q.semitones else (q, p)
                    iv = (hi - lo).simple
                    if abs(iv.number) in (2, 4, 7):
                        msg = f"{iv} between parts {i} and {j}"
                        found.append(self._violation(v.offset, (i, j), msg))
        return self._result(n, found)


# ---------------------------------------------------------------- rhythm
_TYPES: dict[Fraction, str] = {
    Fraction(1, 8): "eighth",
    Fraction(1, 4): "quarter",
    Fraction(1, 2): "half",
    Fraction(1): "whole",
}


@dataclass(frozen=True)
class RhythmicVariation(Rule):
    """The piece has at least one eighth, quarter, half and whole note.

    Notes
    -----
    "Each note duration type, from the eighth note to the whole note" is read as the
    four plain types; dotted and other lengths count toward none. Four opportunities,
    one per type.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> RhythmicVariation()(Score([Voice("C4e C4e C4q C4h C4w")])).score
    1.0
    >>> [v.message for v in RhythmicVariation()(Score([Voice("C4w")]))]
    ['no eighth notes', 'no quarter notes', 'no half notes']
    """

    name = "rhythmic-variation"
    description = "The piece should use every duration from the eighth to the whole note."

    @override
    def check(self, ctx: Context) -> RuleResult:
        present = {n.duration.value for _, notes in _notes(ctx) for _, n in notes}
        found = [
            self._violation(Offset(0), (), f"no {name} notes")
            for d, name in _TYPES.items()
            if d not in present
        ]
        return self._result(len(_TYPES), found)


@dataclass(frozen=True)
class NoteRepetition(Rule):
    """No part has more than three notes of the same duration in a row.

    Every note after the third of a run is a violation; opportunities are notes.

    Parameters
    ----------
    longest : int, default 3
        The longest run of one duration allowed.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> len(NoteRepetition()(Score([Voice("C4q D4q E4q F4q G4h")])))
    1
    """

    longest: int = 3
    name = "note-repetition"
    description = "No part should repeat a duration more than three times in a row."

    @override
    def check(self, ctx: Context) -> RuleResult:
        found = []
        for k, notes in _notes(ctx):
            runs = _runs([n.duration.value for _, n in notes])
            for (off, _), run in zip(notes, runs, strict=True):
                if run > self.longest:
                    found.append(self._violation(off, (k,), f"duration repeated {run} times"))
        return self._result(_note_count(ctx), found)


# ---------------------------------------------------------------- the set
def donnelly2011_rules(*, empty: float = 1.0) -> RuleSet:
    """Return the fitness of Donnelly and Sheppard (2011), in ``[0, 3]``.

    The ten melodic rules are weighted 1/10, the three harmonic rules 1/3 and the two
    rhythmic rules 1/2, and combined with ``aggregate="sum"``, so each group adds at
    most 1.

    Parameters
    ----------
    empty : float, default 1.0
        The score of a rule with nothing to check, such as leap height in a single
        chord. The paper does not say; its Fig. 4(a) starts lower than the default
        allows, which fits 0 better (see ``experiments/reproduce_2011``).

    Returns
    -------
    RuleSet
        Fifteen rules: melody, then harmony, then rhythm.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> rules = donnelly2011_rules()
    >>> len(rules), rules.aggregate
    (15, 'sum')
    >>> s = Score(Voice("E4w") | Voice("C4w") | Voice("G3w") | Voice("C3w"))
    >>> round(rules(s), 3), round(donnelly2011_rules(empty=0)(s), 3)
    (2.469, 1.503)
    """
    melody: list[Rule] = [
        OpeningChord(),
        ClosingChord(),
        FinalCadence(),
        PartRange(),
        LeapHeight(),
        LeapResolution(),
        VoiceCrossing(),
        VoiceRange2011(),
        RepeatingPitch(),
        StepwiseMotion(),
    ]
    harmony: list[Rule] = [ParallelOctaves(), ParallelFifths(), VerticalConsonance()]
    rhythm: list[Rule] = [RhythmicVariation(), NoteRepetition()]
    groups = (melody, harmony, rhythm)
    return RuleSet(
        [(r, 1 / len(g)) for g in groups for r in g],
        aggregate="sum",
        empty=empty,
    )
