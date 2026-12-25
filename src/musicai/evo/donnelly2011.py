"""The genetic algorithm of Donnelly and Sheppard (2011), reproduced.

"Evolving Four-Part Harmony Using Genetic Algorithms" (EvoApplications 2011, LNCS 6625,
pp. 273-282) composes four parts in C major, melody, harmony and rhythm together,
starting from a single whole-note tonic chord. This module follows the paper's
Section 3:

- **Genome** (:class:`FreeParts`): four parts, each a variable-length tuple of
  ``(pitch, duration)`` with durations of 1 to 8 eighth notes and no time signature.
- **Operators**: mutation, cut-and-glue crossover, duplication and inversion. Each
  individual carries its own probabilities of choosing them (initially 0.4, 0.2, 0.2,
  0.2), and separately of choosing among the eleven mutation rules (initially
  uniform). A child's probabilities are its parent's, or the average of both parents'
  after crossover, with one entry moved by a uniform step in ``[-0.1, 0.1]`` and the
  distribution renormalized.
- **Mutation rules** (:func:`mutation_rules`): repeat, split, arpeggiate, leap, upper
  and lower neighbor, anticipation, delay, passing tones, delete and merge. A chosen
  rule is applied to one note (or pair of notes) in every part.
- **Selection**: the weakest 10% are removed, the best 10% are copied unchanged, and the
  rest of the next generation is bred from tournaments of two.
- **Stopping**: when the population's mean fitness changes by no more than 0.01.
- **Fitness**: :func:`musicai.fitness.donnelly2011.donnelly2011_rules`, in ``[0, 3]``.

Details the paper leaves open are settled in each class's Notes. :func:`run` is the
whole algorithm:

>>> from musicai.evo.donnelly2011 import Config, run
>>> result = run(Config(population=40, max_generations=5), seed=1)
>>> 0 < result.fitness <= 3, [p.name for p in result.best.parts]
(True, ['Soprano', 'Alto', 'Tenor', 'Bass'])
"""

from __future__ import annotations

import abc
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, ClassVar, override

from musicai.evo.genome import _triad_names
from musicai.fitness.donnelly2011 import PAPER_RANGES, donnelly2011_rules
from musicai.score.events import Note
from musicai.score.ranges import VoiceRange
from musicai.score.score import Part, Score
from musicai.score.voice import Voice
from musicai.theory import Duration, Key, Pitch
from musicai.theory._immutable import is_int

__all__ = [
    "OPERATORS",
    "Anticipation",
    "Arpeggiate",
    "Chromosome",
    "Config",
    "Delay",
    "DeleteNote",
    "FreeParts",
    "Generation",
    "Individual",
    "LowerNeighbor",
    "MergeNotes",
    "MutationRule",
    "PartGenes",
    "PassingTones",
    "RandomLeap",
    "RepeatNote",
    "Result",
    "Split",
    "UpperNeighbor",
    "crossover",
    "duplication",
    "inversion",
    "mutation_rules",
    "run",
]

#: One part: a tuple of ``(pitch, duration in units)``.
PartGenes = tuple[tuple[Pitch, int], ...]
#: A chromosome: one :data:`PartGenes` per part, top part first.
Chromosome = tuple[PartGenes, ...]

#: The four genetic operators, in the order of :attr:`Config.operator_rates`.
OPERATORS: tuple[str, ...] = ("mutation", "crossover", "inversion", "duplication")


# ---------------------------------------------------------------- genome
class FreeParts:
    """Four variable-length parts in one key, grown from a single chord.

    Parameters
    ----------
    ranges : sequence of VoiceRange, optional
        One range per part, top first (default the paper's Fig. 3,
        :data:`~musicai.fitness.donnelly2011.PAPER_RANGES`). The ranges bind the first
        chord and the leap rule only: the other mutation rules move by scale steps and
        can carry a part out of its range, as in the 2011 system (the fitness rules
        penalize it). :meth:`clamp` brings a chromosome back into range.
    key : Key or str, default "C major"
        The key of every pitch; mutation rules move within its scale.
    unit : Fraction, default 1/8
        The length of one duration unit (an eighth note).
    longest : int, default 8
        The longest note, in units (a whole note); at least 2.

    Raises
    ------
    ValueError
        If ``unit`` is not positive or ``longest`` is not an integer of at least 2.

    Examples
    --------
    >>> genome = FreeParts()
    >>> g = genome.initial(random.Random(0))
    >>> [len(p) for p in g], genome.length(g[0])
    ([1, 1, 1, 1], 8)
    >>> g[3]                       # the bass holds the tonic
    ((Pitch('C4'), 8),)
    >>> genome.decode(g).parts[3].voices[0]
    Voice('C4w')
    """

    def __init__(
        self,
        ranges: Sequence[VoiceRange] = PAPER_RANGES,
        *,
        key: Key | str = "C major",
        unit: Fraction = Fraction(1, 8),
        longest: int = 8,
    ) -> None:
        self.ranges = tuple(ranges)
        self.key = key if isinstance(key, Key) else Key(key)
        self.unit = Fraction(unit)
        if self.unit <= 0:
            msg = f"unit must be positive, got {unit}"
            raise ValueError(msg)
        if not is_int(longest) or longest < 2:
            msg = f"longest must be an integer of at least 2 units, got {longest}"
            raise ValueError(msg)
        self.longest = longest
        lo = min(r.low for r in self.ranges)
        hi = max(r.high for r in self.ranges)
        wide = VoiceRange(Pitch(f"C{lo.octave - 1}"), Pitch(f"C{hi.octave + 2}"), name="all")
        self.scale: tuple[Pitch, ...] = wide.pitches(self.key)
        self._index = {p.semitones: i for i, p in enumerate(self.scale)}
        self._tonic = _triad_names(self.key, 1)
        self._in_range = tuple(r.pitches(self.key) for r in self.ranges)

    def __repr__(self) -> str:
        return f"FreeParts({len(self.ranges)} parts in {self.key})"

    @property
    def parts(self) -> int:
        """The number of parts."""
        return len(self.ranges)

    def candidates(self, part: int) -> tuple[Pitch, ...]:
        """Return the scale pitches in a part's range, low to high.

        Parameters
        ----------
        part : int
            The part's index, top first.

        Returns
        -------
        tuple of Pitch
            The candidates.

        Examples
        --------
        >>> [str(p) for p in FreeParts().candidates(3)][:3]
        ['E2', 'F2', 'G2']
        """
        return self._in_range[part]

    def step(self, pitch: Pitch, steps: int) -> Pitch:
        """Return the scale pitch a number of scale steps from ``pitch``.

        Parameters
        ----------
        pitch : Pitch
            A scale pitch.
        steps : int
            Scale steps, up if positive.

        Returns
        -------
        Pitch
            The pitch reached (held at the ends of the scale).

        Examples
        --------
        >>> FreeParts().step(Pitch("B4"), 1), FreeParts().step(Pitch("C4"), -2)
        (Pitch('C5'), Pitch('A3'))
        """
        i = self._index[pitch.semitones] + steps
        return self.scale[max(0, min(i, len(self.scale) - 1))]

    def degree_distance(self, a: Pitch, b: Pitch) -> int:
        """Return the number of scale steps from ``a`` up to ``b`` (negative if down).

        Parameters
        ----------
        a, b : Pitch
            Scale pitches.

        Returns
        -------
        int
            The distance in scale steps.

        Examples
        --------
        >>> FreeParts().degree_distance(Pitch("C4"), Pitch("G4"))
        4
        """
        return self._index[b.semitones] - self._index[a.semitones]

    def clamp(self, genotype: Chromosome) -> Chromosome:
        """Return the chromosome with every pitch inside its part's range.

        A pitch above the range becomes the highest scale pitch in it, a pitch below
        becomes the lowest. The 2011 GA does not do this;
        :func:`musicai.evo.revisited.run` does, after every mutation.

        Parameters
        ----------
        genotype : Chromosome
            The chromosome.

        Returns
        -------
        Chromosome
            The clamped chromosome (the same object when nothing was out of range).

        Examples
        --------
        >>> genome = FreeParts()
        >>> g = genome.initial(random.Random(0))
        >>> high = (((Pitch("C7"), 8),), *g[1:])
        >>> genome.clamp(high)[0], genome.clamp(g) is g
        (((Pitch('C6'), 8),), True)
        """
        out = []
        changed = False
        for k, genes in enumerate(genotype):
            low, high = self._in_range[k][0], self._in_range[k][-1]
            part = []
            for p, d in genes:
                q = (
                    high
                    if p.semitones > high.semitones
                    else low
                    if p.semitones < low.semitones
                    else p
                )
                changed = changed or q is not p
                part.append((q, d))
            out.append(tuple(part))
        return tuple(out) if changed else genotype

    @staticmethod
    def length(part: PartGenes) -> int:
        """Return the total duration of a part, in units.

        Parameters
        ----------
        part : PartGenes
            The part.

        Returns
        -------
        int
            The sum of its durations.

        Examples
        --------
        >>> FreeParts.length(((Pitch("C4"), 3), (Pitch("D4"), 5)))
        8
        """
        return sum(d for _, d in part)

    def initial(self, rng: random.Random) -> Chromosome:
        """Return the paper's first individual: one whole-note tonic chord.

        The bass holds the tonic; each upper part takes a tonic-triad pitch chosen at
        random (with replacement), in a random octave within its range.

        Parameters
        ----------
        rng : random.Random
            The random source.

        Returns
        -------
        Chromosome
            One note of ``longest`` units per part.

        Examples
        --------
        >>> g = FreeParts().initial(random.Random(2))
        >>> {p.pitch_name.name for (p, _), in g} <= {"C", "E", "G"}
        True
        """
        out = []
        for k in range(self.parts):
            names = self._tonic[:1] if k == self.parts - 1 else self._tonic
            name = rng.choice(names)
            choices = [p for p in self.candidates(k) if p.pitch_name == name]
            out.append(((rng.choice(choices), self.longest),))
        return tuple(out)

    def decode(self, genotype: Chromosome) -> Score:
        """Return the score of a chromosome (in 4/4, for display; the genome has no meter).

        Parameters
        ----------
        genotype : Chromosome
            The chromosome.

        Returns
        -------
        Score
            One named part per gene tuple. Parts may differ in length.

        Examples
        --------
        >>> g = (((Pitch("E5"), 4), (Pitch("D5"), 2)), ((Pitch("C3"), 8),))
        >>> FreeParts(PAPER_RANGES[::3]).decode(g).voices
        (Voice('E5h D5q'), Voice('C3w'))
        """
        parts = [
            Part(
                Voice([Note(p, Duration(d * self.unit)) for p, d in genes]),
                name=r.name,
            )
            for genes, r in zip(genotype, self.ranges, strict=True)
        ]
        return Score(parts, meter="4/4", key=self.key)

    def encode(self, score: Score) -> Chromosome:
        """Return the chromosome of a score made of single notes in whole units.

        Parameters
        ----------
        score : Score
            One voice per part, notes only.

        Returns
        -------
        Chromosome
            The parts' pitches and durations.

        Raises
        ------
        ValueError
            If an event is not a single note, a duration is not a whole number of
            units or is longer than ``longest``, or a pitch is outside the key's scale
            (:attr:`scale`), where the mutation rules cannot move it.

        Examples
        --------
        >>> genome = FreeParts()
        >>> g = genome.initial(random.Random(4))
        >>> genome.encode(genome.decode(g)) == g
        True
        """
        out = []
        for v in score.voices:
            genes = []
            for e in v:
                units = e.duration.value / self.unit
                if not isinstance(e, Note) or units.denominator != 1:
                    msg = f"cannot encode {e!r} as a whole number of units"
                    raise ValueError(msg)
                if not 1 <= units <= self.longest:
                    msg = f"cannot encode {e!r}: {units} units is not in 1..longest={self.longest}"
                    raise ValueError(msg)
                if e.pitch.semitones not in self._index:
                    msg = (
                        f"cannot encode {e!r}: its pitch is not in the scale of {self.key} "
                        f"from {self.scale[0]} to {self.scale[-1]}"
                    )
                    raise ValueError(msg)
                genes.append((e.pitch, int(units)))
            out.append(tuple(genes))
        return tuple(out)


def _split_at(part: PartGenes, t: int) -> tuple[PartGenes, PartGenes]:
    """Split a part at time ``t`` (units), cutting a note that straddles it."""
    head: list[tuple[Pitch, int]] = []
    pos = 0
    for k, (p, d) in enumerate(part):
        if pos + d <= t:
            head.append((p, d))
            pos += d
            continue
        if pos < t:
            head.append((p, t - pos))
            return tuple(head), ((p, pos + d - t), *part[k + 1 :])
        return tuple(head), part[k:]
    return tuple(head), ()


# ---------------------------------------------------------------- mutation rules
class MutationRule(abc.ABC):
    """A mutation rule of the paper, applied to one note or pair in every part.

    Subclasses implement ``_apply`` for one part; :meth:`apply` runs it on one part and
    calling the rule runs it on every part of a chromosome.

    Examples
    --------
    >>> g = ((((Pitch("C5"), 8),),) * 4)
    >>> [len(p) for p in RepeatNote()(FreeParts(), g, random.Random(0))]
    [2, 2, 2, 2]
    """

    name: ClassVar[str]

    @abc.abstractmethod
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes: ...

    def apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        """Return one part with the rule applied (or unchanged when it cannot apply).

        Parameters
        ----------
        genome : FreeParts
            The genome (scale, ranges, units).
        part : int
            The part's index.
        genes : PartGenes
            The part.
        rng : random.Random
            The random source.

        Returns
        -------
        PartGenes
            The new part.

        Examples
        --------
        >>> Split().apply(FreeParts(), 0, ((Pitch("C5"), 3),), random.Random(0))
        ((Pitch('C5'), 1), (Pitch('C5'), 2))
        """
        return self._apply(genome, part, genes, rng)

    def __call__(self, genome: FreeParts, g: Chromosome, rng: random.Random) -> Chromosome:
        """Apply the rule to every part of ``g``."""
        return tuple(self.apply(genome, k, genes, rng) for k, genes in enumerate(g))

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def __eq__(self, other: object) -> bool:
        return type(self) is type(other)

    def __hash__(self) -> int:
        return hash(type(self))


def _pick(genes: PartGenes, rng: random.Random) -> int:
    return rng.randrange(len(genes))


def _same_pitch_pairs(genes: PartGenes) -> list[int]:
    return [i for i in range(len(genes) - 1) if genes[i][0] == genes[i + 1][0]]


def _replace(
    genes: PartGenes, i: int, new: Sequence[tuple[Pitch, int]], width: int = 1
) -> PartGenes:
    return (*genes[:i], *new, *genes[i + width :])


class RepeatNote(MutationRule):
    """1. Repeat: the note is repeated with the same pitch and duration.

    Examples
    --------
    >>> RepeatNote().apply(FreeParts(), 0, ((Pitch("C5"), 4),), random.Random(0))
    ((Pitch('C5'), 4), (Pitch('C5'), 4))
    """

    name = "repeat"

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        i = _pick(genes, rng)
        return _replace(genes, i, [genes[i], genes[i]])


class Split(MutationRule):
    """2. Split: the note becomes two of the same pitch, each half as long.

    Notes
    -----
    An odd duration splits into its floor half and the rest; a note of one unit cannot
    split.

    Examples
    --------
    >>> Split().apply(FreeParts(), 0, ((Pitch("C5"), 8),), random.Random(0))
    ((Pitch('C5'), 4), (Pitch('C5'), 4))
    """

    name = "split"

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        i = _pick(genes, rng)
        p, d = genes[i]
        if d < 2:
            return genes
        return _replace(genes, i, [(p, d // 2), (p, d - d // 2)])


class Arpeggiate(MutationRule):
    """3. Arpeggiate: split in two, the second note a third or fifth above.

    Examples
    --------
    >>> Arpeggiate().apply(FreeParts(), 0, ((Pitch("C5"), 8),), random.Random(0))
    ((Pitch('C5'), 4), (Pitch('G5'), 4))
    """

    name = "arpeggiate"

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        i = _pick(genes, rng)
        p, d = genes[i]
        if d < 2:
            return genes
        q = genome.step(p, rng.choice((2, 4)))
        return _replace(genes, i, [(p, d // 2), (q, d - d // 2)])


class RandomLeap(MutationRule):
    """4. Leap: the note moves to a random scale pitch in the part's range.

    Examples
    --------
    >>> g = RandomLeap().apply(FreeParts(), 3, ((Pitch("C3"), 8),), random.Random(0))
    >>> g[0][0] in FreeParts().candidates(3), g[0][1]
    (True, 8)
    """

    name = "leap"

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        i = _pick(genes, rng)
        return _replace(genes, i, [(rng.choice(genome.candidates(part)), genes[i][1])])


class _Neighbor(MutationRule):
    direction: ClassVar[int]

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        pairs = _same_pitch_pairs(genes)
        if not pairs:
            return genes
        i = rng.choice(pairs) + 1
        p, d = genes[i]
        return _replace(genes, i, [(genome.step(p, self.direction), d)])


class UpperNeighbor(_Neighbor):
    """5. Upper neighbor: of two equal consecutive pitches, the second moves a step up.

    Notes
    -----
    The pair is chosen among the part's equal-pitch pairs; with none, the part is
    unchanged.

    Examples
    --------
    >>> UpperNeighbor().apply(FreeParts(), 0, ((Pitch("C5"), 4),) * 2, random.Random(0))
    ((Pitch('C5'), 4), (Pitch('D5'), 4))
    """

    name = "upper-neighbor"
    direction = 1


class LowerNeighbor(_Neighbor):
    """6. Lower neighbor: of two equal consecutive pitches, the second moves a step down.

    Examples
    --------
    >>> LowerNeighbor().apply(FreeParts(), 0, ((Pitch("C5"), 4),) * 2, random.Random(0))
    ((Pitch('C5'), 4), (Pitch('B4'), 4))
    """

    name = "lower-neighbor"
    direction = -1


class Anticipation(MutationRule):
    """7. Anticipation: split into a short and a long note (1:3) of the same pitch.

    Notes
    -----
    The short note gets a quarter of the duration (at least one unit).

    Examples
    --------
    >>> Anticipation().apply(FreeParts(), 0, ((Pitch("C5"), 4),), random.Random(0))
    ((Pitch('C5'), 1), (Pitch('C5'), 3))
    """

    name = "anticipation"
    _short_first: ClassVar[bool] = True

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        i = _pick(genes, rng)
        p, d = genes[i]
        if d < 2:
            return genes
        short = max(1, d // 4)
        lengths = (short, d - short) if self._short_first else (d - short, short)
        return _replace(genes, i, [(p, lengths[0]), (p, lengths[1])])


class Delay(Anticipation):
    """8. Delay: split into a long and a short note (3:1) of the same pitch.

    Examples
    --------
    >>> Delay().apply(FreeParts(), 0, ((Pitch("C5"), 8),), random.Random(0))
    ((Pitch('C5'), 6), (Pitch('C5'), 2))
    """

    name = "delay"
    _short_first = False


class PassingTones(MutationRule):
    """9. Passing tones: scale steps are inserted between two consecutive notes.

    Notes
    -----
    The paper does not give the inserted notes' durations; each is one unit (an
    eighth), so the part grows. Notes a step or less apart are left alone.

    Examples
    --------
    >>> genes = ((Pitch("C5"), 4), (Pitch("F5"), 4))
    >>> [str(p) for p, _ in PassingTones().apply(FreeParts(), 0, genes, random.Random(0))]
    ['C5', 'D5', 'E5', 'F5']
    """

    name = "passing-tones"

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        if len(genes) < 2:
            return genes
        i = rng.randrange(len(genes) - 1)
        a, b = genes[i][0], genes[i + 1][0]
        gap = genome.degree_distance(a, b)
        if abs(gap) < 2:
            return genes
        sign = 1 if gap > 0 else -1
        fill = [(genome.step(a, sign * k), 1) for k in range(1, abs(gap))]
        return _replace(genes, i + 1, fill, width=0)


class DeleteNote(MutationRule):
    """10. Delete: the note is removed (a part keeps at least one note).

    Examples
    --------
    >>> DeleteNote().apply(FreeParts(), 0, ((Pitch("C5"), 4), (Pitch("D5"), 2)),
    ...                    random.Random(0))
    ((Pitch('C5'), 4),)
    """

    name = "delete-note"

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        if len(genes) < 2:
            return genes
        i = _pick(genes, rng)
        return _replace(genes, i, [])


class MergeNotes(MutationRule):
    """11. Merge: two equal consecutive pitches become one note (at most a whole note).

    When the two notes together are longer than ``FreeParts.longest``, the merged note
    is cut to that length, so the part becomes shorter (in the example, 12 units become
    8).

    Examples
    --------
    >>> MergeNotes().apply(FreeParts(), 0, ((Pitch("C5"), 6),) * 2, random.Random(0))
    ((Pitch('C5'), 8),)
    """

    name = "merge-notes"

    @override
    def _apply(
        self, genome: FreeParts, part: int, genes: PartGenes, rng: random.Random
    ) -> PartGenes:
        pairs = _same_pitch_pairs(genes)
        if not pairs:
            return genes
        i = rng.choice(pairs)
        p = genes[i][0]
        d = min(genes[i][1] + genes[i + 1][1], genome.longest)
        return _replace(genes, i, [(p, d)], width=2)


def mutation_rules() -> tuple[MutationRule, ...]:
    """Return the paper's eleven mutation rules, in its order.

    Returns
    -------
    tuple of MutationRule
        Repeat, split, arpeggiate, leap, upper and lower neighbor, anticipation, delay,
        passing tones, delete and merge. Only the leap rule looks at the part's range:
        arpeggiate and the step rules can move a part out of it.

    Examples
    --------
    >>> [m.name for m in mutation_rules()][:4]
    ['repeat', 'split', 'arpeggiate', 'leap']
    """
    return (
        RepeatNote(),
        Split(),
        Arpeggiate(),
        RandomLeap(),
        UpperNeighbor(),
        LowerNeighbor(),
        Anticipation(),
        Delay(),
        PassingTones(),
        DeleteNote(),
        MergeNotes(),
    )


# ---------------------------------------------------------------- other operators
def _span(genome: FreeParts, g: Chromosome) -> int:
    return max(genome.length(p) for p in g)


def crossover(
    genome: FreeParts, a: Chromosome, b: Chromosome, rng: random.Random
) -> tuple[Chromosome, Chromosome]:
    """Cut-and-glue crossover at time points ``i`` in ``a`` and ``j`` in ``b``.

    The children are ``a[:i] + b[j:]`` and ``b[:j] + a[i:]``, cut at the same points in
    every part; a cut through a note splits it.

    Parameters
    ----------
    genome : FreeParts
        The genome.
    a, b : Chromosome
        The parents.
    rng : random.Random
        The random source.

    Returns
    -------
    tuple of Chromosome
        Two children.

    Examples
    --------
    >>> genome = FreeParts()
    >>> a = ((((Pitch("C5"), 8),),) * 4)
    >>> b = ((((Pitch("E5"), 8),),) * 4)
    >>> c, d = crossover(genome, a, b, random.Random(0))
    >>> [str(p) for p, _ in c[0]], [genome.length(p) for p in c] == [8] * 4
    (['C5', 'E5'], False)
    """
    i = rng.randint(1, max(_span(genome, a) - 1, 1))
    j = rng.randint(1, max(_span(genome, b) - 1, 1))
    c, d = [], []
    for pa, pb in zip(a, b, strict=True):
        ah, at = _split_at(pa, i)
        bh, bt = _split_at(pb, j)
        c.append(ah + bt or pa[:1])
        d.append(bh + at or pb[:1])
    return tuple(c), tuple(d)


def duplication(genome: FreeParts, g: Chromosome, rng: random.Random) -> Chromosome:
    """Repeat the span from ``i`` to ``j`` (``i < j < i + 8`` units) in every part.

    Parameters
    ----------
    genome : FreeParts
        The genome.
    g : Chromosome
        The chromosome.
    rng : random.Random
        The random source.

    Returns
    -------
    Chromosome
        The new chromosome.

    Examples
    --------
    >>> genome = FreeParts()
    >>> g = (((Pitch("C5"), 4), (Pitch("D5"), 4)),) * 4
    >>> [genome.length(p) > 8 for p in duplication(genome, g, random.Random(1))]
    [True, True, True, True]
    """
    i = rng.randrange(_span(genome, g))
    j = rng.randint(i + 1, i + genome.longest - 1)
    out = []
    for p in g:
        head, rest = _split_at(p, i)
        mid, tail = _split_at(rest, j - i)
        out.append(head + mid + mid + tail)
    return tuple(out)


def inversion(genome: FreeParts, g: Chromosome, rng: random.Random) -> Chromosome:
    """Reverse the notes between time points ``i < j`` in every part.

    Parameters
    ----------
    genome : FreeParts
        The genome.
    g : Chromosome
        The chromosome.
    rng : random.Random
        The random source.

    Returns
    -------
    Chromosome
        The new chromosome.

    Examples
    --------
    >>> genome = FreeParts()
    >>> g = (((Pitch("C5"), 2), (Pitch("D5"), 2), (Pitch("E5"), 4)),) * 4
    >>> sorted(str(p) for p, _ in inversion(genome, g, random.Random(2))[0])
    ['C5', 'D5', 'E5']
    """
    span = _span(genome, g)
    i = rng.randrange(span)
    j = rng.randint(i + 1, span)
    out = []
    for p in g:
        head, rest = _split_at(p, i)
        mid, tail = _split_at(rest, j - i)
        out.append(head + mid[::-1] + tail)
    return tuple(out)


# ---------------------------------------------------------------- the GA
@dataclass(frozen=True)
class Config:
    """Settings of :func:`run`; the defaults are the paper's.

    Parameters
    ----------
    population : int, default 1000
        Individuals per generation.
    elite : float, default 0.1
        Fraction of the best copied unchanged into the next generation. The count is
        ``round(elite * population)``, so a population below 5 keeps no elite and can
        lose its best (:mod:`musicai.evo.revisited` always keeps one).
    cull : float, default 0.1
        Fraction of the weakest removed before breeding.
    tournament : int, default 2
        Tournament size.
    operator_rates : tuple of float, default (0.4, 0.2, 0.2, 0.2)
        Initial probabilities of mutation, crossover, inversion and duplication.
    step : float, default 0.1
        Largest change made to one probability per child.
    tolerance : float, default 0.01
        Stop when the mean fitness changes by no more than this.
    max_generations : int, default 200
        A cap the paper does not need (its runs stopped after 11 generations on
        average).
    min_generations : int, default 1
        Generations to run before the tolerance is checked.

    Raises
    ------
    ValueError
        If a count is too small, a fraction is outside its range, ``cull`` leaves no
        one to breed from, ``operator_rates`` is not four non-negative numbers with a
        positive sum, or ``step`` is negative.

    Examples
    --------
    >>> Config().population, Config().operator_rates
    (1000, (0.4, 0.2, 0.2, 0.2))
    """

    population: int = 1000
    elite: float = 0.1
    cull: float = 0.1
    tournament: int = 2
    operator_rates: tuple[float, ...] = (0.4, 0.2, 0.2, 0.2)
    step: float = 0.1
    tolerance: float = 0.01
    max_generations: int = 200
    min_generations: int = 1

    def __post_init__(self) -> None:
        _check_settings(self)
        if not 0 <= self.step < math.inf:
            msg = f"step must be non-negative and finite, got {self.step}"
            raise ValueError(msg)
        if not is_int(self.max_generations) or self.max_generations < 0:
            msg = f"max_generations must be a non-negative integer, got {self.max_generations}"
            raise ValueError(msg)


def _check_settings(config: Any) -> None:
    """Raise unless the settings shared with ``musicai.evo.revisited.Config`` are usable."""
    for name in ("population", "tournament"):
        value = getattr(config, name)
        if not is_int(value) or value < 1:
            msg = f"{name} must be a positive integer, got {value}"
            raise ValueError(msg)
    if not 0 <= config.elite <= 1:
        msg = f"elite must be in [0, 1], got {config.elite}"
        raise ValueError(msg)
    if not 0 <= config.cull < 1 or round(config.cull * config.population) >= config.population:
        msg = (
            f"cull must be in [0, 1) and leave someone to breed from, got {config.cull} "
            f"for a population of {config.population}"
        )
        raise ValueError(msg)
    rates = tuple(config.operator_rates)
    if len(rates) != len(OPERATORS) or not all(0 <= r < math.inf for r in rates) or sum(rates) <= 0:
        msg = (
            f"operator_rates must be {len(OPERATORS)} non-negative numbers with a positive "
            f"sum, got {config.operator_rates}"
        )
        raise ValueError(msg)


@dataclass(frozen=True)
class Individual:
    """A chromosome with its fitness and its operator and mutation-rule probabilities.

    Parameters
    ----------
    genotype : Chromosome
        The chromosome.
    fitness : float
        Its fitness.
    operators : tuple of float
        Probabilities of mutation, crossover, inversion and duplication.
    rules : tuple of float
        Probabilities of each mutation rule.

    Examples
    --------
    >>> Individual(((),), 2.5, (1.0,), (1.0,)).fitness
    2.5
    """

    genotype: Chromosome
    fitness: float
    operators: tuple[float, ...]
    rules: tuple[float, ...]


@dataclass(frozen=True)
class Generation:
    """Summary of one generation.

    Parameters
    ----------
    generation : int
        Its number (0 is the first population).
    best, mean : float
        Best and mean fitness.
    operators : tuple of float
        Mean operator probabilities over the population.
    rules : tuple of float
        Mean mutation-rule probabilities over the population.
    genotype : Chromosome, optional
        The best chromosome (empty if not recorded).

    Examples
    --------
    >>> Generation(0, 1.8, 1.3, (0.4, 0.2, 0.2, 0.2), ()).mean
    1.3
    """

    generation: int
    best: float
    mean: float
    operators: tuple[float, ...]
    rules: tuple[float, ...]
    genotype: Chromosome = field(default=(), repr=False)


@dataclass(frozen=True)
class Result:
    """The outcome of :func:`run`.

    Parameters
    ----------
    best : Score
        The fittest composition.
    genotype : Chromosome
        Its chromosome.
    fitness : float
        Its fitness, in ``[0, 3]``.
    history : tuple of Generation
        One entry per generation, starting with the initial population (generation 0),
        so it has ``generations + 1`` entries.
    evaluations : int
        Distinct chromosomes evaluated.
    population : tuple of Individual
        The final population, best first.

    Examples
    --------
    >>> r = run(Config(population=20, max_generations=2), seed=0)
    >>> r.generations <= 2, len(r.population)
    (True, 20)
    """

    best: Score
    genotype: Chromosome
    fitness: float
    history: tuple[Generation, ...]
    evaluations: int
    population: tuple[Individual, ...] = field(repr=False)

    @property
    def generations(self) -> int:
        """Generations run after the first population."""
        return len(self.history) - 1


def _perturb(rates: Sequence[float], step: float, rng: random.Random) -> tuple[float, ...]:
    """Move one probability by ``U(-step, step)`` (not below 0) and renormalize."""
    out = list(rates)
    k = rng.randrange(len(out))
    out[k] = max(0.0, out[k] + rng.uniform(-step, step))
    total = sum(out)
    if total <= 0:
        return tuple(1 / len(out) for _ in out)
    return tuple(r / total for r in out)


def _mean(rows: Sequence[Sequence[float]]) -> tuple[float, ...]:
    return tuple(sum(col) / len(rows) for col in zip(*rows, strict=True))


def run(  # noqa: PLR0915 - one loop, kept together to read like the paper
    config: Config | None = None,
    *,
    genome: FreeParts | None = None,
    fitness: Callable[[Score], float] | None = None,
    seed: int | None = None,
    callback: Callable[[Generation], object] | None = None,
) -> Result:
    """Run the GA of Donnelly and Sheppard (2011).

    Parameters
    ----------
    config : Config, optional
        Settings (default: the paper's).
    genome : FreeParts, optional
        Default ``FreeParts()``: C major, the paper's ranges.
    fitness : callable, optional
        ``fitness(score) -> float`` (default
        :func:`~musicai.fitness.donnelly2011.donnelly2011_rules`).
    seed : int, optional
        Seed of a private :class:`random.Random`.
    callback : callable, optional
        Called with each :class:`Generation`. Its return value is ignored (the run stops
        by ``tolerance`` or ``max_generations`` only).

    Returns
    -------
    Result
        The best composition and the run's history.

    Examples
    --------
    >>> log = []
    >>> r = run(Config(population=30, max_generations=3), seed=2, callback=log.append)
    >>> log[0].operators, log[-1].best == r.fitness
    ((0.4, 0.2, 0.2, 0.2), True)
    """
    cfg = config or Config()
    genome = genome or FreeParts()
    fitness = fitness or donnelly2011_rules()
    rng = random.Random(seed)
    rules = mutation_rules()
    cache: dict[Chromosome, float] = {}

    def evaluate(g: Chromosome) -> float:
        f = cache.get(g)
        if f is None:
            f = float(fitness(genome.decode(g)))
            if math.isnan(f):  # a NaN would sort anywhere: rank it last
                f = -math.inf
            cache[g] = f
        return f

    def stats(gen: int, pop: Sequence[Individual]) -> Generation:
        return Generation(
            gen,
            pop[0].fitness,
            sum(i.fitness for i in pop) / len(pop),
            _mean([i.operators for i in pop]),
            _mean([i.rules for i in pop]),
            pop[0].genotype,
        )

    def child(g: Chromosome, ops: Sequence[float], rs: Sequence[float]) -> Individual:
        return Individual(g, evaluate(g), _perturb(ops, cfg.step, rng), _perturb(rs, cfg.step, rng))

    uniform = tuple(1 / len(rules) for _ in rules)
    pop = []
    for _ in range(cfg.population):
        g = genome.initial(rng)
        pop.append(Individual(g, evaluate(g), tuple(cfg.operator_rates), uniform))
    pop.sort(key=lambda i: -i.fitness)
    history = [stats(0, pop)]
    if callback is not None:
        callback(history[-1])

    n_elite = round(cfg.elite * cfg.population)
    n_keep = cfg.population - round(cfg.cull * cfg.population)
    for gen in range(1, cfg.max_generations + 1):
        survivors = pop[:n_keep]

        def select(survivors: Sequence[Individual] = survivors) -> Individual:
            k = min(cfg.tournament, len(survivors))
            return max(rng.sample(survivors, k), key=lambda i: i.fitness)

        nxt = list(pop[:n_elite])
        while len(nxt) < cfg.population:
            a = select()
            op = rng.choices(OPERATORS, weights=a.operators)[0]
            if op == "crossover":
                b = select()
                ops = _mean([a.operators, b.operators])
                rs = _mean([a.rules, b.rules])
                c, d = crossover(genome, a.genotype, b.genotype, rng)
                nxt.append(child(c, ops, rs))
                if len(nxt) < cfg.population:
                    nxt.append(child(d, ops, rs))
                continue
            if op == "mutation":
                rule = rng.choices(rules, weights=a.rules)[0]
                g = rule(genome, a.genotype, rng)
            elif op == "inversion":
                g = inversion(genome, a.genotype, rng)
            else:
                g = duplication(genome, a.genotype, rng)
            nxt.append(child(g, a.operators, a.rules))
        pop = sorted(nxt, key=lambda i: -i.fitness)
        history.append(stats(gen, pop))
        if callback is not None:
            callback(history[-1])
        if gen >= cfg.min_generations and (
            abs(history[-1].mean - history[-2].mean) <= cfg.tolerance
        ):
            break

    best = pop[0]
    return Result(
        best=genome.decode(best.genotype),
        genotype=best.genotype,
        fitness=best.fitness,
        history=tuple(history),
        evaluations=len(cache),
        population=tuple(pop),
    )
