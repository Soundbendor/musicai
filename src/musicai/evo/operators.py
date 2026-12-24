"""Music-aware variation operators and repair for :class:`FixedRhythmVoices`.

Every operator is a small frozen object called as ``op(genome, genotype, rng)`` (mutation
and repair) or ``op(genome, a, b, rng)`` (crossover). Operators are pure: they return new
genotypes and never modify their arguments.
"""

from __future__ import annotations

import abc
import random
from dataclasses import dataclass
from typing import ClassVar, override

from musicai.evo.genome import FixedRhythmVoices, Genotype, _triad_names
from musicai.theory.chord import Chord
from musicai.theory.interval import Interval
from musicai.theory.pitch import Pitch, PitchName

__all__ = [
    "ChordTone",
    "Crossover",
    "Leap",
    "Mutation",
    "OnePoint",
    "RandomPitch",
    "Reharmonize",
    "Repair",
    "Repeat",
    "Step",
    "Swap",
    "VoiceExchange",
    "default_mutations",
]

_OCTAVE = Interval("P8")


def _with(g: Genotype, voice: int, i: int, pitch: Pitch) -> Genotype:
    row = g[voice]
    if row[i] == pitch:
        return g
    new = (*row[:i], pitch, *row[i + 1 :])
    return (*g[:voice], new, *g[voice + 1 :])


def _nearest(cands: tuple[Pitch, ...], target: Pitch) -> int:
    return min(range(len(cands)), key=lambda k: abs(cands[k].semitones - target.semitones))


def _sonority(genome: FixedRhythmVoices, g: Genotype, i: int) -> Chord:
    return Chord([genome.melody_pitches[i], *(row[i] for row in g)])


def _chord_tones(
    genome: FixedRhythmVoices, g: Genotype, i: int, rng: random.Random
) -> tuple[PitchName, ...]:
    """Return the chord tones at ``i``, or those of a random triad holding the melody."""
    c = _sonority(genome, g, i)
    if c.quality is not None:
        return tuple(dict.fromkeys(c.pitch_names))
    key, top = genome.key(i), genome.melody_pitches[i].pitch_name
    options = [d for d in range(1, 8) if top in _triad_names(key, d)]
    return _triad_names(key, rng.choice(options) if options else 1)


# ---------------------------------------------------------------- mutation
class Mutation(abc.ABC):
    """Base class of mutations: change one gene (or one position) of one genotype.

    Subclasses set :attr:`name` and implement ``__call__(genome, genotype, rng)``.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = FixedRhythmVoices(Voice("C5q D5q E5q"), key="C major")
    >>> g = genome.tonic(random.Random(0))
    >>> all(m(genome, g, random.Random(1)) is not None for m in default_mutations())
    True
    """

    #: Short identifier, used in operator-rate reports.
    name: ClassVar[str] = "mutation"

    @abc.abstractmethod
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        """Return a mutated copy of ``g``."""

    @staticmethod
    def _site(genome: FixedRhythmVoices, rng: random.Random) -> tuple[int, int]:
        return rng.randrange(genome.voices), rng.randrange(genome.length)


@dataclass(frozen=True)
class RandomPitch(Mutation):
    """Replace one pitch by a random candidate (any scale tone in range).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = FixedRhythmVoices(Voice("C5q D5q"), key="C major")
    >>> g = genome.tonic(random.Random(1))
    >>> RandomPitch()(genome, g, random.Random(2)) != g
    True
    """

    name = "random-pitch"

    @override
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        v, i = self._site(genome, rng)
        return _with(g, v, i, rng.choice(genome.candidates(v, i)))


@dataclass(frozen=True)
class Step(Mutation):
    """Move one pitch a scale step up or down.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Pitch
    >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major")
    >>> g = ((Pitch("E4"),), (Pitch("G3"),), (Pitch("C3"),))
    >>> moved = Step()(genome, g, random.Random(0))
    >>> sum(a != b for a, b in zip(g, moved))
    1
    """

    name = "step"

    @override
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        v, i = self._site(genome, rng)
        cands = genome.candidates(v, i)
        k = _nearest(cands, g[v][i]) + rng.choice((-1, 1))
        return _with(g, v, i, cands[min(max(k, 0), len(cands) - 1)])


@dataclass(frozen=True)
class Leap(Mutation):
    """Move one pitch by a consonant leap within the scale (third, fourth, fifth, sixth or octave).

    A leap that would leave the voice's range returns the genotype unchanged.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Pitch
    >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major")
    >>> g = ((Pitch("E4"),), (Pitch("G3"),), (Pitch("C3"),))
    >>> moved = Leap()(genome, g, random.Random(5))
    >>> [str(row[0]) for row in moved]
    ['E4', 'G3', 'F2']
    """

    name = "leap"
    _sizes: ClassVar[tuple[int, ...]] = (2, 3, 4, 5, 7)

    @override
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        v, i = self._site(genome, rng)
        cands = genome.candidates(v, i)
        k = _nearest(cands, g[v][i]) + rng.choice(self._sizes) * rng.choice((-1, 1))
        if not 0 <= k < len(cands):
            return g
        return _with(g, v, i, cands[k])


@dataclass(frozen=True)
class Repeat(Mutation):
    """Copy the previous note of the same voice (Donnelly and Sheppard's "repeat note").

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Pitch
    >>> genome = FixedRhythmVoices(Voice("C5h B4h"), key="C major")
    >>> g = ((Pitch("E4"), Pitch("D4")),) * 3
    >>> Repeat()(genome, g, random.Random(0))[1]
    (Pitch('E4'), Pitch('E4'))
    """

    name = "repeat"

    @override
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        if genome.length < 2:
            return g
        v = rng.randrange(genome.voices)
        i = rng.randrange(1, genome.length)
        return _with(g, v, i, g[v][i - 1])


@dataclass(frozen=True)
class ChordTone(Mutation):
    """Move one pitch to another tone of the chord sounding there (re-voicing).

    The chord is the position's sonority if it is a triad or seventh, otherwise a random
    diatonic triad holding the melody note. The new pitch is the chord tone closest to the
    old one, other than itself.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Pitch
    >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major")
    >>> g = ((Pitch("E4"),), (Pitch("G3"),), (Pitch("C3"),))
    >>> moved = ChordTone()(genome, g, random.Random(0))
    >>> sorted({str(p)[0] for row in moved for p in row}) <= ['C', 'E', 'G']
    True
    """

    name = "chord-tone"

    @override
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        v, i = self._site(genome, rng)
        tones = set(_chord_tones(genome, g, i, rng))
        cur = g[v][i]
        pool = [p for p in genome.candidates(v, i) if p.pitch_name in tones and p != cur]
        if not pool:
            return g
        best = min(abs(p.semitones - cur.semitones) for p in pool)
        near = [p for p in pool if abs(p.semitones - cur.semitones) == best]
        return _with(g, v, i, rng.choice(near))


@dataclass(frozen=True)
class Swap(Mutation):
    """Exchange the pitches of two adjacent free voices at one position (undoes a crossing).

    Not in :func:`default_mutations`, since :class:`Repair` already orders the voices.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Pitch
    >>> from musicai.score import ALTO, TENOR
    >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major", ranges=[ALTO, TENOR])
    >>> Swap()(genome, ((Pitch("G3"),), (Pitch("E4"),)), random.Random(0))
    ((Pitch('E4'),), (Pitch('G3'),))
    """

    name = "swap"

    @override
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        if genome.voices < 2:
            return g
        v = rng.randrange(genome.voices - 1)
        i = rng.randrange(genome.length)
        a, b = g[v][i], g[v + 1][i]
        return _with(_with(g, v, i, b), v + 1, i, a)


@dataclass(frozen=True)
class Reharmonize(Mutation):
    """Re-voice one whole position as a random diatonic triad holding the melody note.

    The bass moves to the nearest root; each other free voice moves to the nearest tone of
    the triad not yet sounding (or the nearest tone, once all three are present).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Chord, Pitch
    >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major")
    >>> g = ((Pitch("D4"),), (Pitch("B3"),), (Pitch("D3"),))
    >>> x = Reharmonize()(genome, g, random.Random(2))
    >>> Chord([Pitch("C5"), *(row[0] for row in x)])
    Chord('C3 G3 E4 C5')
    """

    name = "reharmonize"

    @override
    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        i = rng.randrange(genome.length)
        key, top = genome.key(i), genome.melody_pitches[i].pitch_name
        options = [d for d in range(1, 8) if top in _triad_names(key, d)]
        tones = _triad_names(key, rng.choice(options) if options else 1)
        out = g
        bass = genome.voices - 1
        roots = [p for p in genome.candidates(bass, i) if p.pitch_name == tones[0]]
        if roots:
            out = _with(
                out, bass, i, min(roots, key=lambda p: abs(p.semitones - g[bass][i].semitones))
            )
        covered = {top, out[bass][i].pitch_name}
        for v in range(bass):
            cur = g[v][i]
            pool = [p for p in genome.candidates(v, i) if p.pitch_name in tones]
            if not pool:
                continue
            fresh = [p for p in pool if p.pitch_name not in covered]
            pick = min(fresh or pool, key=lambda p: abs(p.semitones - cur.semitones))
            covered.add(pick.pitch_name)
            out = _with(out, v, i, pick)
        return out


def default_mutations() -> tuple[Mutation, ...]:
    """Return the standard mutation operators, in a fixed order.

    Returns
    -------
    tuple of Mutation
        :class:`RandomPitch`, :class:`Step`, :class:`Leap`, :class:`Repeat`,
        :class:`ChordTone` and :class:`Reharmonize`.

    Notes
    -----
    :class:`Swap` is left out: :class:`Repair` reorders the lower voices after every
    mutation, which undoes almost every swap. With self-adaptive rates, such a neutral
    operator is rewarded (its children are never worse) and took about 70% of the
    probability mass in the M3 experiment. Add it back when running without repair.

    Examples
    --------
    >>> [m.name for m in default_mutations()]
    ['random-pitch', 'step', 'leap', 'repeat', 'chord-tone', 'reharmonize']
    """
    return (RandomPitch(), Step(), Leap(), Repeat(), ChordTone(), Reharmonize())


# ---------------------------------------------------------------- crossover
_CUTS = frozenset({"any", "bar", "beat", "phrase"})


class Crossover(abc.ABC):
    """Base class of crossovers: two parents in, two children out.

    Subclasses set :attr:`name` and implement ``__call__(genome, a, b, rng)``.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = FixedRhythmVoices(Voice("C5h D5h"), key="C major")
    >>> a, b = genome.tonic(random.Random(0)), genome.tonic(random.Random(1))
    >>> len(OnePoint("any")(genome, a, b, random.Random(0)))
    2
    """

    name: ClassVar[str] = "crossover"

    @abc.abstractmethod
    def __call__(
        self, genome: FixedRhythmVoices, a: Genotype, b: Genotype, rng: random.Random
    ) -> tuple[Genotype, Genotype]:
        """Return two children of ``a`` and ``b``."""


@dataclass(frozen=True)
class OnePoint(Crossover):
    """Cut both parents at the same melody note and exchange the tails (all voices together).

    Parameters
    ----------
    at : {"bar", "beat", "phrase", "any"}, default "bar"
        Where cuts may fall (see :meth:`FixedRhythmVoices.cut_points`); falls back to any
        note when the melody offers no such point.

    Raises
    ------
    ValueError
        If ``at`` is not one of the four names.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = FixedRhythmVoices(Voice("C5h D5h E5h F5h"), key="C major")
    >>> a, b = genome.tonic(random.Random(1)), genome.tonic(random.Random(2))
    >>> c, d = OnePoint("bar")(genome, a, b, random.Random(0))
    >>> c[0] == a[0][:2] + b[0][2:]
    True
    """

    at: str = "bar"
    name = "one-point"

    def __post_init__(self) -> None:
        if self.at not in _CUTS:
            msg = f"at must be one of {sorted(_CUTS)}, got {self.at!r}"
            raise ValueError(msg)

    @override
    def __call__(
        self, genome: FixedRhythmVoices, a: Genotype, b: Genotype, rng: random.Random
    ) -> tuple[Genotype, Genotype]:
        points = genome.cut_points(self.at) or genome.cut_points("any")
        if not points:
            return a, b
        c = rng.choice(points)
        return (
            tuple(x[:c] + y[c:] for x, y in zip(a, b, strict=True)),
            tuple(y[:c] + x[c:] for x, y in zip(a, b, strict=True)),
        )


@dataclass(frozen=True)
class VoiceExchange(Crossover):
    """Exchange whole voices: each free voice of a child comes from either parent.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = FixedRhythmVoices(Voice("C5h D5h"), key="C major")
    >>> a, b = genome.tonic(random.Random(0)), genome.tonic(random.Random(1))
    >>> c, d = VoiceExchange()(genome, a, b, random.Random(0))
    >>> all({x, y} == {p, q} for x, y, p, q in zip(c, d, a, b))
    True
    """

    name = "voice-exchange"

    @override
    def __call__(
        self, genome: FixedRhythmVoices, a: Genotype, b: Genotype, rng: random.Random
    ) -> tuple[Genotype, Genotype]:
        picks = [rng.random() < 0.5 for _ in a]
        return (
            tuple(y if p else x for x, y, p in zip(a, b, picks, strict=True)),
            tuple(x if p else y for x, y, p in zip(a, b, picks, strict=True)),
        )


# ---------------------------------------------------------------- repair
@dataclass(frozen=True)
class Repair:
    """Push a genotype back toward well-formed four-part writing.

    Parameters
    ----------
    ranges : bool, default True
        Move out-of-range pitches by octaves into their voice's range. A range narrower
        than an octave may hold no octave of the pitch: it then takes the nearest pitch
        the voice may sing there (:meth:`FixedRhythmVoices.candidates`).
    order : bool, default True
        At each position, reorder the free voices' pitches from high to low (removing
        crossings among them), and drop a free voice an octave when it sits above the
        melody and the lower octave is in range.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Pitch
    >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major")
    >>> crossed = ((Pitch("E3"),), (Pitch("G4"),), (Pitch("C3"),))
    >>> Repair()(genome, crossed, random.Random(0))
    ((Pitch('G4'),), (Pitch('E3'),), (Pitch('C3'),))
    """

    ranges: bool = True
    order: bool = True

    def __call__(self, genome: FixedRhythmVoices, g: Genotype, rng: random.Random) -> Genotype:
        """Return the repaired genotype (``rng`` is unused; it keeps the operator signature)."""
        cols = [list(col) for col in zip(*g, strict=True)]
        rs = genome.ranges
        for i, col in enumerate(cols):
            if self.order:
                col.sort(key=lambda p: -p.semitones)
                top = genome.melody_pitches[i]
                for v, p in enumerate(col):
                    if p.semitones > top.semitones and (p - _OCTAVE) in rs[v]:
                        col[v] = p - _OCTAVE
                col.sort(key=lambda p: -p.semitones)
            if self.ranges:
                for v, p in enumerate(col):
                    q = rs[v].clamp(p)
                    if q not in rs[v]:  # only when the range is narrower than an octave
                        q = min(
                            genome.candidates(v, i),
                            key=lambda c: (abs(c.semitones - p.semitones), c.semitones),
                        )
                    col[v] = q
        return tuple(tuple(col[v] for col in cols) for v in range(genome.voices))
