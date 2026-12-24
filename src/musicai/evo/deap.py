"""Adapter: run MusicAI genomes and operators on DEAP (optional extra ``evo``).

DEAP individuals are mutable lists, so the adapter stores a genotype as a list of
voices (each a list of :class:`~musicai.theory.Pitch`) and converts to and from MusicAI's
immutable genotypes around every operator. DEAP's own algorithms draw from Python's global
:mod:`random` module, which :func:`run` seeds.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from typing import Any

from musicai.evo.engine import _operators
from musicai.evo.genome import FixedRhythmVoices, Genotype
from musicai.evo.operators import Crossover, Mutation, Repair
from musicai.score.score import Score

__all__ = ["run", "toolbox"]

_FITNESS = "MusicAIFitness"
_INDIVIDUAL = "MusicAIIndividual"


def _require() -> Any:
    try:
        import deap  # noqa: PLC0415
        from deap import algorithms, base, creator, tools  # noqa: F401, PLC0415
    except ImportError as exc:  # pragma: no cover - depends on the environment
        msg = "DEAP is needed for this; install it with `pip install musicai[evo]`"
        raise ImportError(msg) from exc
    return deap


def _classes() -> tuple[Any, Any]:
    deap = _require()
    creator, base = deap.creator, deap.base
    if not hasattr(creator, _FITNESS):
        creator.create(_FITNESS, base.Fitness, weights=(1.0,))
    if not hasattr(creator, _INDIVIDUAL):
        creator.create(_INDIVIDUAL, list, fitness=getattr(creator, _FITNESS))
    return getattr(creator, _FITNESS), getattr(creator, _INDIVIDUAL)


def _geno(ind: Sequence[Sequence[Any]]) -> Genotype:
    return tuple(tuple(v) for v in ind)


def toolbox(
    genome: FixedRhythmVoices,
    fitness: Callable[[Score], float],
    *,
    mutations: Sequence[Mutation] | None = None,
    crossover: Crossover | None = None,
    repair: Repair | str | None = "default",
    tournament: int = 3,
    init: str = "harmonic",
    rng: random.Random | None = None,
) -> Any:
    """Return a DEAP toolbox wired to a MusicAI genome, fitness and operators.

    Parameters
    ----------
    genome : FixedRhythmVoices
        The representation. Only the fixed-rhythm genome is supported (the adapter serves
        the 2011 reproduction); use :class:`~musicai.evo.GeneticAlgorithm` for
        :class:`~musicai.evo.ProgressionVoicing`.
    fitness : callable
        ``fitness(score) -> float`` (maximized).
    mutations : sequence of Mutation, optional
        One is drawn uniformly per call of ``toolbox.mutate`` (default
        :func:`~musicai.evo.default_mutations`).
    crossover : Crossover, optional
        Default ``OnePoint("bar")``.
    repair : Repair, None or "default", default "default"
        Applied after every operator (``"default"`` is ``Repair()``, as in
        :class:`~musicai.evo.GeneticAlgorithm`).
    tournament : int, default 3
        Tournament size of ``toolbox.select``.
    init : {"harmonic", "tonic", "random"}, default "harmonic"
        How ``toolbox.individual`` draws genotypes.
    rng : random.Random, optional
        Random source of the MusicAI operators.

    Returns
    -------
    deap.base.Toolbox
        With ``individual``, ``population``, ``evaluate``, ``mate``, ``mutate``, ``select``
        and ``decode`` (individual to :class:`~musicai.score.Score`) registered.

    Raises
    ------
    ImportError
        If DEAP is not installed.
    ValueError
        If ``mutations`` is empty, ``tournament`` is below 1, or ``init`` or ``repair`` is
        unknown.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.fitness import chorale_rules
    >>> genome = FixedRhythmVoices(Voice("E4q D4q C4h^"), key="C major")
    >>> tb = toolbox(genome, chorale_rules(), rng=random.Random(0))  # doctest: +SKIP
    >>> ind = tb.individual()                                       # doctest: +SKIP
    >>> 0 <= tb.evaluate(ind)[0] <= 1                               # doctest: +SKIP
    True
    """
    deap = _require()
    _, individual_cls = _classes()
    rng = rng or random.Random()
    ops, cx, fixer = _operators(genome, mutations, crossover, repair)
    if tournament < 1:
        msg = f"tournament must be at least 1, got {tournament}"
        raise ValueError(msg)
    cache: dict[Genotype, float] = {}
    draw = {"harmonic": genome.harmonic, "tonic": genome.tonic, "random": genome.random}
    if init not in draw:
        msg = f"init must be one of {sorted(draw)}, got {init!r}"
        raise ValueError(msg)

    def fix(g: Genotype) -> Genotype:
        return g if fixer is None else fixer(genome, g, rng)

    def make() -> Any:
        return individual_cls([list(v) for v in fix(draw[init](rng))])

    def evaluate(ind: Any) -> tuple[float]:
        g = _geno(ind)
        if g not in cache:
            cache[g] = float(fitness(genome.decode(g)))
        return (cache[g],)

    def mate(a: Any, b: Any) -> tuple[Any, Any]:
        ga, gb = cx(genome, _geno(a), _geno(b), rng)
        a[:] = [list(v) for v in fix(ga)]
        b[:] = [list(v) for v in fix(gb)]
        return a, b

    def mutate(ind: Any) -> tuple[Any]:
        g = rng.choice(ops)(genome, _geno(ind), rng)
        ind[:] = [list(v) for v in fix(g)]
        return (ind,)

    tb = deap.base.Toolbox()
    tb.register("individual", make)
    tb.register("population", deap.tools.initRepeat, list, tb.individual)
    tb.register("evaluate", evaluate)
    tb.register("mate", mate)
    tb.register("mutate", mutate)
    tb.register("select", deap.tools.selTournament, tournsize=tournament)
    tb.register("decode", lambda ind: genome.decode(_geno(ind)))
    return tb


def run(
    genome: FixedRhythmVoices,
    fitness: Callable[[Score], float],
    *,
    population: int = 100,
    generations: int = 200,
    cxpb: float = 0.8,
    mutpb: float = 0.9,
    seed: int | None = None,
    verbose: bool = False,
    **kwargs: Any,
) -> tuple[Score, float, Any]:
    """Run DEAP's ``eaSimple`` on a MusicAI genome.

    Parameters
    ----------
    genome : FixedRhythmVoices
        The representation. Only the fixed-rhythm genome is supported (the adapter serves
        the 2011 reproduction); use :class:`~musicai.evo.GeneticAlgorithm` for
        :class:`~musicai.evo.ProgressionVoicing`.
    fitness : callable
        ``fitness(score) -> float`` (maximized).
    population, generations : int
        Population size and number of generations.
    cxpb, mutpb : float
        DEAP's crossover and mutation probabilities.
    seed : int, optional
        Seeds both Python's global :mod:`random` (used by DEAP) and the operators.
    verbose : bool, default False
        Print DEAP's per-generation log.
    **kwargs
        Passed to :func:`toolbox`.

    Returns
    -------
    best : Score
        The best score found (DEAP hall of fame).
    fitness : float
        Its fitness.
    logbook : deap.tools.Logbook
        Per-generation statistics (``max``, ``avg``).

    Raises
    ------
    ImportError
        If DEAP is not installed.
    ValueError
        If ``population`` is below 1, ``generations`` is negative, ``cxpb`` or ``mutpb`` is
        outside [0, 1], or :func:`toolbox` rejects a setting.

    Notes
    -----
    A seeded run calls ``random.seed(seed)``: it resets Python's global random state, so
    code that draws from :mod:`random` afterward is affected.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.fitness import chorale_rules
    >>> genome = FixedRhythmVoices(Voice("E4q D4q C4h^"), key="C major")
    >>> best, f, log = run(genome, chorale_rules(), population=20, generations=3,
    ...                    seed=0)                                  # doctest: +SKIP
    >>> len(log)                                                    # doctest: +SKIP
    4
    """
    deap = _require()
    if population < 1:
        msg = f"population must be at least 1, got {population}"
        raise ValueError(msg)
    if generations < 0:
        msg = f"generations must be at least 0, got {generations}"
        raise ValueError(msg)
    for name, rate in (("cxpb", cxpb), ("mutpb", mutpb)):
        if not 0 <= rate <= 1:
            msg = f"{name} must be in [0, 1], got {rate}"
            raise ValueError(msg)
    if seed is not None:
        random.seed(seed)
    tb = toolbox(genome, fitness, rng=random.Random(seed), **kwargs)
    pop = tb.population(n=population)
    hof = deap.tools.HallOfFame(1)
    stats = deap.tools.Statistics(lambda ind: ind.fitness.values[0])
    stats.register("max", max)
    stats.register("avg", lambda xs: sum(xs) / len(xs))
    _, log = deap.algorithms.eaSimple(
        pop, tb, cxpb, mutpb, generations, stats=stats, halloffame=hof, verbose=verbose
    )
    best = hof[0]
    return tb.decode(best), float(best.fitness.values[0]), log
