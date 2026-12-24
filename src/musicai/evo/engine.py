"""A small, dependency-free genetic algorithm for MusicAI genomes."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from musicai.evo.genome import FixedRhythmVoices
from musicai.evo.operators import OnePoint, Repair, default_mutations
from musicai.evo.progression import (
    ProgressionOnePoint,
    ProgressionRepair,
    ProgressionVoicing,
    progression_mutations,
)
from musicai.score.score import Score

__all__ = ["GAConfig", "GenerationStats", "GeneticAlgorithm", "Individual", "Result"]


class _Operator(Protocol):
    """A mutation or repair: ``op(genome, genotype, rng) -> genotype``."""

    def __call__(self, genome: Any, g: Any, rng: random.Random, /) -> Any: ...


class _Mutation(_Operator, Protocol):
    @property
    def name(self) -> str: ...


class _Crossover(Protocol):
    def __call__(self, genome: Any, a: Any, b: Any, rng: random.Random, /) -> tuple[Any, Any]: ...


def _operators(
    genome: FixedRhythmVoices | ProgressionVoicing,
    mutations: Sequence[_Mutation] | None,
    crossover: _Crossover | None,
    repair: _Operator | str | None,
) -> tuple[tuple[_Mutation, ...], _Crossover, _Operator | None]:
    """Fill in a genome's default operators (shared by the GA and the pymoo adapter)."""
    progression = isinstance(genome, ProgressionVoicing)
    ops: tuple[_Mutation, ...]
    if mutations is not None:
        ops = tuple(mutations)
    elif progression:
        ops = progression_mutations()
    else:
        ops = default_mutations()
    if not ops:
        msg = "give at least one mutation operator"
        raise ValueError(msg)
    cx: _Crossover
    if crossover is not None:
        cx = crossover
    elif progression:
        cx = ProgressionOnePoint("bar")
    else:
        cx = OnePoint("bar")
    fix: _Operator | None
    if not isinstance(repair, str):
        fix = repair
    elif repair != "default":
        msg = f"repair must be an operator, None or 'default', got {repair!r}"
        raise ValueError(msg)
    elif progression:
        fix = ProgressionRepair()
    else:
        fix = Repair()
    return ops, cx, fix


@dataclass(frozen=True)
class GAConfig:
    """Settings of :class:`GeneticAlgorithm`.

    Parameters
    ----------
    population : int
        Individuals per generation.
    generations : int
        The most generations to run.
    tournament : int
        Tournament size for parent selection.
    crossover_rate : float
        Probability that a pair of parents is recombined (otherwise copied).
    mutations : int
        Mutation operators applied to each child.
    elitism : int
        Best individuals copied unchanged into the next generation (at most the whole
        population).
    adaptive : bool
        Self-adapt operator rates: each individual carries its own probabilities for
        choosing a mutation, inherited and perturbed log-normally (as operator
        probabilities evolved alongside the music in Donnelly and Sheppard 2011).
    tau : float
        Learning rate of the log-normal perturbation.
    min_rate : float
        Floor on any operator's probability before renormalizing.
    init : {"harmonic", "tonic", "random"}
        How to draw the first generation (the genome's method of that name, see
        :class:`FixedRhythmVoices` and :class:`ProgressionVoicing`).
    target : float
        Stop early once the best fitness reaches this.

    Raises
    ------
    ValueError
        If a count is out of range (population and tournament below 1, generations,
        mutations or elitism below 0), a rate is outside [0, 1] (``min_rate`` must be
        below 1), ``tau`` is negative or not finite, or ``init`` is unknown.

    Examples
    --------
    >>> GAConfig(population=50).generations
    200
    >>> GAConfig(tournament=0)
    Traceback (most recent call last):
    ...
    ValueError: tournament must be at least 1, got 0
    """

    population: int = 100
    generations: int = 200
    tournament: int = 3
    crossover_rate: float = 0.8
    mutations: int = 1
    elitism: int = 2
    adaptive: bool = True
    tau: float = 0.3
    min_rate: float = 0.02
    init: str = "harmonic"
    target: float = 1.0

    def __post_init__(self) -> None:
        _at_least(self, population=1, tournament=1, generations=0, mutations=0, elitism=0)
        _unit_rate(self, "crossover_rate")
        if not 0 <= self.min_rate < 1:
            msg = f"min_rate must be in [0, 1), got {self.min_rate}"
            raise ValueError(msg)
        if not 0 <= self.tau < math.inf:
            msg = f"tau must be non-negative and finite, got {self.tau}"
            raise ValueError(msg)
        if self.init not in ("harmonic", "tonic", "random"):
            msg = f"init must be 'harmonic', 'tonic' or 'random', got {self.init!r}"
            raise ValueError(msg)


def _at_least(config: object, **minimums: int) -> None:
    """Raise if an integer setting of ``config`` is below its minimum."""
    for name, low in minimums.items():
        value = getattr(config, name)
        if value < low:
            msg = f"{name} must be at least {low}, got {value}"
            raise ValueError(msg)


def _unit_rate(config: object, name: str) -> None:
    """Raise unless a probability setting of ``config`` is in [0, 1]."""
    value = getattr(config, name)
    if not 0 <= value <= 1:
        msg = f"{name} must be in [0, 1], got {value}"
        raise ValueError(msg)


_MAX_EXP = 700.0  # math.exp overflows a little above 709


def _rank(ind: Individual) -> float:
    """Return the sort key of an individual: its fitness, with NaN below everything."""
    return -math.inf if math.isnan(ind.fitness) else ind.fitness


@dataclass(frozen=True)
class Individual:
    """A genotype, its fitness and (with self-adaptation) its operator rates.

    Parameters
    ----------
    genotype : object
        The genotype.
    fitness : float
        Its fitness.
    rates : tuple of float
        Its probabilities of choosing each mutation operator.

    Examples
    --------
    >>> Individual(((),), 0.5, (1.0,)).fitness
    0.5
    """

    genotype: Any
    fitness: float
    rates: tuple[float, ...]


@dataclass(frozen=True)
class GenerationStats:
    """Summary of one generation: best and mean fitness, and mean operator rates.

    Parameters
    ----------
    generation : int
        The generation (0 is the initial population).
    best, mean : float
        Best and mean fitness. Individuals with a NaN fitness are left out of both (each
        is NaN only when the whole generation is).
    rates : tuple of float
        Mean probability of each mutation operator across the population.

    Examples
    --------
    >>> GenerationStats(3, 0.9, 0.8, (0.5, 0.5)).best
    0.9
    """

    generation: int
    best: float
    mean: float
    rates: tuple[float, ...]


@dataclass(frozen=True)
class Result:
    """The outcome of a run.

    Parameters
    ----------
    best : Score
        The fittest score found.
    genotype : object
        Its genotype.
    fitness : float
        Its fitness.
    history : tuple of GenerationStats
        One entry per generation, the initial one first.
    evaluations : int
        Distinct genotypes evaluated (repeats are served from a cache). The count is the
        size of the algorithm's cache, so it includes genotypes passed to
        :meth:`GeneticAlgorithm.evaluate` by hand and those of earlier calls of
        :meth:`GeneticAlgorithm.run` on the same object.
    operators : tuple of str
        Names of the mutation operators, matching each entry of ``rates``.
    population : tuple of Individual
        The final generation, best first (individuals with a NaN fitness last).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.fitness import chorale_rules
    >>> genome = FixedRhythmVoices(Voice("C5h B4h C5w^"), key="C major")
    >>> r = GeneticAlgorithm(genome, chorale_rules(), GAConfig(population=10, generations=2),
    ...                      seed=0).run()
    >>> r.operators[:3], r.best.voices[0] == genome.melody
    (('random-pitch', 'step', 'leap'), True)
    """

    best: Score
    genotype: Any
    fitness: float
    history: tuple[GenerationStats, ...]
    evaluations: int
    operators: tuple[str, ...]
    population: tuple[Individual, ...] = field(repr=False)


class GeneticAlgorithm:
    """A generational GA with tournament selection, elitism and self-adaptive mutation.

    Parameters
    ----------
    genome : FixedRhythmVoices or ProgressionVoicing
        The representation.
    fitness : callable
        ``fitness(score) -> float``, larger is better (a
        :class:`~musicai.fitness.RuleSet` works directly).
    config : GAConfig, optional
        Settings.
    mutations : sequence of Mutation, optional
        Mutation operators (default :func:`~musicai.evo.default_mutations`, or
        :func:`~musicai.evo.progression_mutations` for a ``ProgressionVoicing``).
    crossover : Crossover, optional
        Default ``OnePoint("bar")`` (``ProgressionOnePoint("bar")``).
    repair : Repair, None or "default", optional
        Applied to every child; by default ``Repair()`` (``ProgressionRepair()``).
        ``None`` disables repair.
    seed : int or None, optional
        Seed for a private :class:`random.Random`, so runs are reproducible.

    See Also
    --------
    musicai.evo.deap : The same genome and operators on DEAP.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.fitness import chorale_rules
    >>> genome = FixedRhythmVoices(Voice("E4q D4q C4h^"), key="C major")
    >>> ga = GeneticAlgorithm(genome, chorale_rules(), GAConfig(population=20, generations=5),
    ...                       seed=1)
    >>> result = ga.run()
    >>> len(result.history), 0 <= result.fitness <= 1
    (6, True)
    """

    def __init__(
        self,
        genome: FixedRhythmVoices | ProgressionVoicing,
        fitness: Callable[[Score], float],
        config: GAConfig | None = None,
        *,
        mutations: Sequence[_Mutation] | None = None,
        crossover: _Crossover | None = None,
        repair: _Operator | str | None = "default",
        seed: int | None = None,
    ) -> None:
        self.genome = genome
        self.fitness = fitness
        self.config = config or GAConfig()
        self.mutations, self.crossover, self.repair = _operators(
            genome, mutations, crossover, repair
        )
        self.rng = random.Random(seed)
        self._cache: dict[Hashable, float] = {}

    # ---------------------------------------------------------------- pieces
    def evaluate(self, genotype: Any) -> float:
        """Return the fitness of a genotype (cached).

        Parameters
        ----------
        genotype : object
            A genotype of the genome.

        Returns
        -------
        float
            ``fitness(genome.decode(genotype))``.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> from musicai.fitness import chorale_rules
        >>> genome = FixedRhythmVoices(Voice("C5w"), key="C major")
        >>> ga = GeneticAlgorithm(genome, chorale_rules(), seed=0)
        >>> x = genome.tonic(random.Random(0))
        >>> ga.evaluate(x) == chorale_rules()(genome.decode(x))
        True
        """
        f = self._cache.get(genotype)
        if f is None:
            f = float(self.fitness(self.genome.decode(genotype)))
            self._cache[genotype] = f
        return f

    def _initial(self) -> Any:
        init = self.config.init
        if init == "harmonic":
            g = self.genome.harmonic(self.rng)
        elif init == "tonic":
            g = self.genome.tonic(self.rng)
        elif init == "random":
            g = self.genome.random(self.rng)
        else:
            msg = f"init must be 'harmonic', 'tonic' or 'random', got {init!r}"
            raise ValueError(msg)
        return self._repaired(g)

    def _repaired(self, g: Any) -> Any:
        return g if self.repair is None else self.repair(self.genome, g, self.rng)

    def _select(self, pop: Sequence[Individual]) -> Individual:
        k = min(self.config.tournament, len(pop))
        return max(self.rng.sample(pop, k), key=_rank)

    def _perturb(self, rates: tuple[float, ...]) -> tuple[float, ...]:
        if not self.config.adaptive:
            return rates
        tau, lo = self.config.tau, self.config.min_rate
        # The exponent is capped so a very large tau cannot overflow math.exp.
        raw = [max(r * math.exp(min(tau * self.rng.gauss(0, 1), _MAX_EXP)), lo) for r in rates]
        total = sum(raw)
        if not 0 < total < math.inf:  # every rate underflowed to 0, or the sum overflowed
            return rates
        return tuple(r / total for r in raw)

    def _mutate(self, g: Any, rates: tuple[float, ...]) -> Any:
        for _ in range(self.config.mutations):
            op = self.rng.choices(self.mutations, weights=rates)[0]
            g = op(self.genome, g, self.rng)
        return g

    def _child(self, g: Any, rates: tuple[float, ...]) -> Individual:
        rates = self._perturb(rates)
        g = self._repaired(self._mutate(g, rates))
        return Individual(g, self.evaluate(g), rates)

    @staticmethod
    def _stats(gen: int, pop: Sequence[Individual]) -> GenerationStats:
        n = len(pop)
        rates = tuple(sum(ind.rates[j] for ind in pop) / n for j in range(len(pop[0].rates)))
        finite = [ind.fitness for ind in pop if not math.isnan(ind.fitness)]
        mean = sum(finite) / len(finite) if finite else math.nan
        return GenerationStats(gen, pop[0].fitness, mean, rates)

    # ---------------------------------------------------------------- loop
    def run(self, callback: Callable[[GenerationStats], object] | None = None) -> Result:
        """Run the GA.

        Parameters
        ----------
        callback : callable, optional
            Called with each generation's :class:`GenerationStats` (for logging).

        Returns
        -------
        Result
            The best score found and the run's history.

        Notes
        -----
        A NaN fitness never stops the run: such an individual ranks below every other, loses
        every tournament against a finite one, is never kept as an elite and is the returned
        best only when the whole final generation is NaN.

        A second call continues from the first: the random stream goes on where it stopped
        and the fitness cache is kept, so ``Result.evaluations`` counts both runs. Build a new
        :class:`GeneticAlgorithm` for an independent run.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> from musicai.fitness import chorale_rules
        >>> genome = FixedRhythmVoices(Voice("E5q D5q C5h^"), key="C major")
        >>> ga = GeneticAlgorithm(genome, chorale_rules(), GAConfig(population=20, generations=10),
        ...                       seed=0)
        >>> log = []
        >>> result = ga.run(callback=log.append)
        >>> log[-1].best == result.fitness >= log[0].best
        True
        """
        cfg = self.config
        uniform = tuple(1 / len(self.mutations) for _ in self.mutations)
        pop = []
        for _ in range(cfg.population):
            g = self._initial()
            pop.append(Individual(g, self.evaluate(g), self._perturb(uniform)))
        pop.sort(key=_rank, reverse=True)
        history = [self._stats(0, pop)]
        if callback is not None:
            callback(history[-1])
        for gen in range(1, cfg.generations + 1):
            if pop[0].fitness >= cfg.target:
                break
            nxt = [ind for ind in pop[: cfg.elitism] if not math.isnan(ind.fitness)]
            while len(nxt) < cfg.population:
                a, b = self._select(pop), self._select(pop)
                if self.rng.random() < cfg.crossover_rate:
                    ga, gb = self.crossover(self.genome, a.genotype, b.genotype, self.rng)
                else:
                    ga, gb = a.genotype, b.genotype
                nxt.append(self._child(ga, a.rates))
                if len(nxt) < cfg.population:
                    nxt.append(self._child(gb, b.rates))
            pop = sorted(nxt, key=_rank, reverse=True)
            history.append(self._stats(gen, pop))
            if callback is not None:
                callback(history[-1])
        best = pop[0]
        return Result(
            best=self.genome.decode(best.genotype),
            genotype=best.genotype,
            fitness=best.fitness,
            history=tuple(history),
            evaluations=len(self._cache),
            operators=tuple(m.name for m in self.mutations),
            population=tuple(pop),
        )
