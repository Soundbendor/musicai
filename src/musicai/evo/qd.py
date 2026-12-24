"""Quality-diversity search: MAP-Elites over musical descriptors.

A genetic algorithm returns one best harmonization. MAP-Elites (Mouret and Clune 2015)
returns an archive: the space of *behaviors* is cut into a grid by a few descriptors
(how often the harmony changes, how much the lower voices move, how many chords are
sevenths) and each cell keeps the fittest harmonization that falls in it. The result is a
gallery of good but different harmonizations of the same melody.

:class:`MapElites` runs on either genome with MusicAI's own operators: each new candidate is
an archive elite, recombined with another elite (with probability ``crossover_rate``),
mutated once and repaired. It needs no dependencies.

For example:

>>> from musicai.score import Voice
>>> from musicai.fitness import chorale_rules
>>> from musicai.evo import ProgressionVoicing
>>> genome = ProgressionVoicing(Voice("E5q D5q C5q D5q E5h^"), key="C major")
>>> qd = MapElites(genome, chorale_rules(), [harmonic_rhythm(bins=4), motion(bins=4)], seed=0)
>>> archive = qd.run(iterations=20, batch=10)
>>> 0 < archive.coverage <= 1, len(archive) == len(archive.elites())
(True, True)
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from musicai.evo.engine import _Crossover, _Mutation, _Operator, _operators
from musicai.evo.genome import FixedRhythmVoices
from musicai.evo.progression import ProgressionVoicing
from musicai.fitness.context import Context
from musicai.score.score import Score
from musicai.theory._immutable import is_int

__all__ = [
    "Archive",
    "Descriptor",
    "Elite",
    "MapElites",
    "harmonic_rhythm",
    "motion",
    "sevenths",
]


@dataclass(frozen=True)
class Descriptor:
    """One axis of the behavior grid.

    Parameters
    ----------
    name : str
        A short name.
    func : callable
        ``func(context) -> float``, read from the analyzed score.
    low, high : float
        The range cut into bins (both finite); values outside, infinite ones included, are
        put in the first or last bin.
    bins : int
        The number of cells along this axis.

    Raises
    ------
    ValueError
        If ``bins`` is not a positive integer, a bound is not finite, or ``high`` is not
        above ``low``.

    Examples
    --------
    >>> d = Descriptor("notes", lambda ctx: float(len(ctx.verticalities)), 0, 8, 4)
    >>> d.bin(-1.0), d.bin(3.0), d.bin(100.0), d.bin(math.inf)
    (0, 1, 3, 3)
    """

    name: str
    func: Callable[[Context], float]
    low: float
    high: float
    bins: int

    def __post_init__(self) -> None:
        if not is_int(self.bins) or self.bins < 1 or not self.high > self.low:
            msg = f"need bins >= 1 and high > low, got {self.bins}, {self.low}, {self.high}"
            raise ValueError(msg)
        if not (math.isfinite(self.low) and math.isfinite(self.high)):
            msg = f"low and high must be finite, got {self.low}, {self.high}"
            raise ValueError(msg)

    def bin(self, value: float) -> int:
        """Return the cell index of a value along this axis.

        Parameters
        ----------
        value : float
            A descriptor value.

        Returns
        -------
        int
            In ``0 .. bins - 1``.

        Examples
        --------
        >>> Descriptor("x", lambda ctx: 0.0, 0, 1, 10).bin(0.55)
        5
        """
        if math.isnan(value) or value <= self.low:
            return 0
        if value >= self.high:
            return self.bins - 1
        k = math.floor((value - self.low) / (self.high - self.low) * self.bins)
        return min(max(k, 0), self.bins - 1)


def _changes(ctx: Context) -> float:
    hs = list(ctx.harmonies)
    if len(hs) < 2:
        return 0.0
    names = [None if h is None else frozenset(h.pitch_names) for h in hs]
    return sum(a != b for a, b in itertools.pairwise(names)) / (len(hs) - 1)


def harmonic_rhythm(bins: int = 8) -> Descriptor:
    """Return the share of verticalities where the harmony changes (0 to 1).

    Parameters
    ----------
    bins : int, default 8
        Cells along the axis.

    Returns
    -------
    Descriptor
        Named ``"harmonic-rhythm"``.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E5q E5q D5h") | Voice("C5q C5q B4h") | Voice("G4q G4q G4h")
    ...           | Voice("C3q C3q G2h"), key="C major")
    >>> harmonic_rhythm().func(Context(s))
    0.5
    """
    return Descriptor("harmonic-rhythm", _changes, 0.0, 1.0, bins)


def _motion(ctx: Context) -> float:
    steps = [abs(m.interval.semitones) for ms in ctx.motions[1:] for m in ms]
    return float(sum(steps) / len(steps)) if steps else 0.0


def motion(bins: int = 8, high: float = 6.0) -> Descriptor:
    """Return the mean size of the lower voices' melodic motions, in semitones.

    Parameters
    ----------
    bins : int, default 8
        Cells along the axis.
    high : float, default 6.0
        The top of the range (larger values share the last cell).

    Returns
    -------
    Descriptor
        Named ``"motion"``; 0 means the lower voices only repeat notes.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E5h D5h") | Voice("C5h B4h") | Voice("G4h G4h") | Voice("C3h G2h"))
    >>> round(motion().func(Context(s)), 3)
    2.0
    """
    return Descriptor("motion", _motion, 0.0, high, bins)


def _sevenths(ctx: Context) -> float:
    hs = [h for h in ctx.harmonies if h is not None and h.quality is not None]
    return sum(h.quality.is_seventh for h in hs if h.quality) / len(hs) if hs else 0.0


def sevenths(bins: int = 5, high: float = 0.5) -> Descriptor:
    """Return the share of identified harmonies that are seventh chords.

    Parameters
    ----------
    bins : int, default 5
        Cells along the axis.
    high : float, default 0.5
        The top of the range.

    Returns
    -------
    Descriptor
        Named ``"sevenths"``.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("F5h E5h") | Voice("B4h C5h") | Voice("D4h G4h") | Voice("G2h C3h"))
    >>> sevenths().func(Context(s))
    0.5
    """
    return Descriptor("sevenths", _sevenths, 0.0, high, bins)


@dataclass(frozen=True)
class Elite:
    """The occupant of one archive cell.

    Parameters
    ----------
    genotype : object
        Its genotype.
    fitness : float
        Its fitness.
    descriptors : tuple of float
        Its descriptor values, in archive order.
    found : int
        How many candidates had been evaluated when it entered the archive.

    Examples
    --------
    >>> Elite((), 0.9, (0.5, 2.0), 40).fitness
    0.9
    """

    genotype: Any
    fitness: float
    descriptors: tuple[float, ...]
    found: int


class Archive:
    """A grid of elites, one per cell of the descriptor space.

    Parameters
    ----------
    descriptors : sequence of Descriptor
        The axes.

    Raises
    ------
    ValueError
        If two descriptors share a name.

    Examples
    --------
    >>> a = Archive([Descriptor("x", lambda ctx: 0.0, 0, 1, 2)])
    >>> a.add(Elite("g", 0.5, (0.2,), 1)), a.add(Elite("h", 0.4, (0.1,), 2))
    (True, False)
    >>> len(a), a.coverage, a.qd_score
    (1, 0.5, 0.5)
    """

    def __init__(self, descriptors: Sequence[Descriptor]) -> None:
        self.descriptors = tuple(descriptors)
        names = [d.name for d in self.descriptors]
        repeated = sorted({n for n in names if names.count(n) > 1})
        if repeated:
            msg = f"descriptor names must be distinct, got {repeated} more than once"
            raise ValueError(msg)
        self._cells: dict[tuple[int, ...], Elite] = {}

    def cell(self, values: Sequence[float]) -> tuple[int, ...]:
        """Return the cell of some descriptor values.

        Parameters
        ----------
        values : sequence of float
            One value per descriptor.

        Returns
        -------
        tuple of int
            The cell's index along each axis.

        Examples
        --------
        >>> Archive([Descriptor("x", lambda ctx: 0.0, 0, 1, 4)]).cell([0.6])
        (2,)
        """
        return tuple(d.bin(v) for d, v in zip(self.descriptors, values, strict=True))

    def add(self, elite: Elite) -> bool:
        """Insert an elite if its cell is empty or holds a less fit one.

        Parameters
        ----------
        elite : Elite
            The candidate. One with a NaN fitness is never stored.

        Returns
        -------
        bool
            Whether it entered the archive.

        Examples
        --------
        >>> a = Archive([Descriptor("x", lambda ctx: 0.0, 0, 1, 1)])
        >>> a.add(Elite("g", 0.1, (0.0,), 1)), a.add(Elite("h", 0.2, (0.0,), 2))
        (True, True)
        """
        if math.isnan(elite.fitness):
            return False
        c = self.cell(elite.descriptors)
        old = self._cells.get(c)
        if old is None or elite.fitness > old.fitness:
            self._cells[c] = elite
            return True
        return False

    def elites(self) -> list[Elite]:
        """Return the elites, fittest first.

        Returns
        -------
        list of Elite
            All occupants.

        Examples
        --------
        >>> a = Archive([Descriptor("x", lambda ctx: 0.0, 0, 1, 2)])
        >>> _ = a.add(Elite("g", 0.1, (0.0,), 1)), a.add(Elite("h", 0.9, (0.9,), 2))
        >>> [e.genotype for e in a.elites()]
        ['h', 'g']
        """
        return sorted(self._cells.values(), key=lambda e: -e.fitness)

    def grid(self) -> dict[tuple[int, ...], Elite]:
        """Return the occupied cells and their elites.

        Returns
        -------
        dict of tuple of int to Elite
            A copy of the archive's cells.

        Examples
        --------
        >>> a = Archive([Descriptor("x", lambda ctx: 0.0, 0, 1, 2)])
        >>> _ = a.add(Elite("g", 0.1, (0.7,), 1))
        >>> list(a.grid())
        [(1,)]
        """
        return dict(self._cells)

    @property
    def coverage(self) -> float:
        """The share of cells that hold an elite."""
        return len(self._cells) / math.prod(d.bins for d in self.descriptors)

    @property
    def qd_score(self) -> float:
        """The sum of the elites' fitnesses (rewards both quality and coverage)."""
        return sum(e.fitness for e in self._cells.values())

    def __len__(self) -> int:
        return len(self._cells)

    def __iter__(self) -> Iterator[Elite]:
        return iter(self.elites())


class MapElites:
    """MAP-Elites over a MusicAI genome.

    Parameters
    ----------
    genome : FixedRhythmVoices or ProgressionVoicing
        The representation.
    fitness : callable
        ``fitness(score) -> float``, larger is better (a ``RuleSet`` works directly).
    descriptors : sequence of Descriptor
        The behavior axes.
    mutations : sequence of Mutation, optional
        Mutation operators, one drawn uniformly per candidate (default: the genome's, as
        in :class:`~musicai.evo.GeneticAlgorithm`).
    crossover : Crossover, optional
        Default ``OnePoint("bar")`` (``ProgressionOnePoint("bar")``).
    repair : Repair, None or "default", default "default"
        Applied to every candidate.
    crossover_rate : float, default 0.5
        Probability that a candidate recombines two elites before mutation. Lower than
        the GA's 0.8: MAP-Elites mostly explores by mutating single elites, and elites
        from distant cells recombine poorly.
    init : {"harmonic", "tonic", "random"}, default "harmonic"
        The genome's initializer for the first candidates.
    seed : int, optional
        Seeds the search.

    Raises
    ------
    ValueError
        If no descriptor is given, two share a name, ``init`` or ``repair`` is unknown,
        ``mutations`` is empty, or ``crossover_rate`` is outside [0, 1].

    See Also
    --------
    musicai.evo.GeneticAlgorithm : A single best harmonization instead of an archive.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.fitness import chorale_rules
    >>> from musicai.evo import FixedRhythmVoices
    >>> genome = FixedRhythmVoices(Voice("C5q B4q C5h^"), key="C major")
    >>> qd = MapElites(genome, chorale_rules(), [motion(bins=3)], seed=1)
    >>> archive = qd.run(iterations=5, batch=8, initial=16)
    >>> qd.evaluations <= 16 + 5 * 8
    True
    """

    def __init__(
        self,
        genome: FixedRhythmVoices | ProgressionVoicing,
        fitness: Callable[[Score], float],
        descriptors: Sequence[Descriptor],
        *,
        mutations: Sequence[_Mutation] | None = None,
        crossover: _Crossover | None = None,
        repair: _Operator | str | None = "default",
        crossover_rate: float = 0.5,
        init: str = "harmonic",
        seed: int | None = None,
    ) -> None:
        if not descriptors:
            msg = "give at least one descriptor"
            raise ValueError(msg)
        if init not in ("harmonic", "tonic", "random"):
            msg = f"init must be 'harmonic', 'tonic' or 'random', got {init!r}"
            raise ValueError(msg)
        self.genome = genome
        self.fitness = fitness
        self.mutations, self.crossover, self.repair = _operators(
            genome, mutations, crossover, repair
        )
        if not 0 <= crossover_rate <= 1:
            msg = f"crossover_rate must be in [0, 1], got {crossover_rate}"
            raise ValueError(msg)
        self.crossover_rate = crossover_rate
        self.init = init
        self.rng = random.Random(seed)
        self.archive = Archive(descriptors)
        self._seen: set[Any] = set()  # genotypes evaluated
        self._offered: set[Any] = set()  # genotypes offered to the archive

    @property
    def evaluations(self) -> int:
        """Distinct genotypes evaluated so far."""
        return len(self._seen)

    def _fix(self, g: Any) -> Any:
        return g if self.repair is None else self.repair(self.genome, g, self.rng)

    def evaluate(self, genotype: Any) -> Elite:
        """Return a genotype's fitness and descriptors as an (unplaced) elite.

        Parameters
        ----------
        genotype : object
            A genotype of the genome.

        Returns
        -------
        Elite
            Its fitness, descriptor values and the evaluation count.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> from musicai.fitness import chorale_rules
        >>> from musicai.evo import FixedRhythmVoices
        >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major")
        >>> qd = MapElites(genome, chorale_rules(), [motion()], seed=0)
        >>> qd.evaluate(genome.tonic(random.Random(0))).descriptors
        (0.0,)
        """
        score = self.genome.decode(genotype)
        ctx = Context(score)
        values = tuple(float(d.func(ctx)) for d in self.archive.descriptors)
        self._seen.add(genotype)
        return Elite(genotype, float(self.fitness(score)), values, len(self._seen))

    def _offer(self, g: Any) -> None:
        # Tracked apart from ``_seen``: a genotype evaluated by hand has not been offered.
        if g not in self._offered:
            self._offered.add(g)
            self.archive.add(self.evaluate(g))

    def run(self, iterations: int = 1000, batch: int = 20, initial: int | None = None) -> Archive:
        """Fill the archive.

        Parameters
        ----------
        iterations : int, default 1000
            Rounds of ``batch`` new candidates.
        batch : int, default 20
            Candidates per round.
        initial : int, optional
            Candidates drawn from the initializer before the first round (default
            ``batch``).

        Returns
        -------
        Archive
            The archive (also kept as ``self.archive``, so ``run`` can be called again to
            continue).

        Raises
        ------
        ValueError
            If ``iterations`` is negative or ``batch`` or ``initial`` is below 1.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> from musicai.fitness import chorale_rules
        >>> from musicai.evo import FixedRhythmVoices
        >>> genome = FixedRhythmVoices(Voice("C5q B4q C5h^"), key="C major")
        >>> qd = MapElites(genome, chorale_rules(), [motion(bins=3)], seed=1)
        >>> len(qd.run(iterations=3, batch=5)) >= 1
        True
        """
        if iterations < 0 or batch < 1 or (initial is not None and initial < 1):
            msg = (
                f"need iterations >= 0, batch >= 1 and initial >= 1, "
                f"got {iterations}, {batch}, {initial}"
            )
            raise ValueError(msg)
        draw = getattr(self.genome, self.init)
        if not len(self.archive):
            for _ in range(batch if initial is None else initial):
                self._offer(self._fix(draw(self.rng)))
        for _ in range(iterations):
            elites = self.archive.elites()
            if not elites:  # nothing stored yet (every fitness so far was NaN): draw afresh
                for _ in range(batch):
                    self._offer(self._fix(draw(self.rng)))
                continue
            for _ in range(batch):
                g = self.rng.choice(elites).genotype
                if len(elites) > 1 and self.rng.random() < self.crossover_rate:
                    other = self.rng.choice(elites).genotype
                    g = self.crossover(self.genome, g, other, self.rng)[0]
                g = self.rng.choice(self.mutations)(self.genome, g, self.rng)
                self._offer(self._fix(g))
        return self.archive
