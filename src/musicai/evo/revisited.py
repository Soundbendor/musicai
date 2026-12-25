"""Donnelly and Sheppard (2011), revisited: the same composer, judged and run differently.

:mod:`musicai.evo.donnelly2011` reproduces the 2011 GA as published. Reproducing it
showed its weaknesses (see ``docs/user_guide/reproducing_2011.md``): the pieces stay a
few notes long, runs stop after about eleven generations, and the operator
probabilities barely move. This module keeps the genome, the first chord, the eleven
mutation rules, crossover, duplication, inversion and the selection scheme, and
changes:

1. **Fitness** (:func:`~musicai.fitness.revisited.revisited_rules`): the fifteen 2011
   rules, plus MusicAI's voice-leading rules and three form rules (a target length,
   parts that end together, and a held final chord on a downbeat). Fitness lies in
   ``[0, 5]``.
2. **A fixed budget**: a run lasts a set number of generations, optionally stopping
   early when the best has not improved for a while.
3. **Operator credit, optional** (``Config(credit="matching")``). Instead of each child
   inheriting randomly perturbed probabilities, the population shares one set, updated
   every generation by *probability matching*: an operator's reward is the mean amount
   by which its children beat their parents, and its probability moves toward its
   share of the total reward, with a floor so no operator dies out. The mutation rules
   are credited the same way. The probabilities then do move (duplication rises from
   0.2 to about 0.4), but the music is no better than with the 2011 starting values
   held fixed (``experiments/revisited``), so credit is off by default.
4. **Parts stay in range**: after every mutation a pitch that left its part's range is
   moved to the nearest pitch in it (:meth:`FreeParts.clamp
   <musicai.evo.donnelly2011.FreeParts.clamp>`). The 2011 GA lets parts drift out.

>>> from musicai.evo.revisited import Config, run
>>> result = run(Config(population=30, generations=4), seed=0)
>>> result.generations, len(result.history[-1].operators)
(4, 4)
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from musicai.evo.donnelly2011 import (
    OPERATORS,
    Chromosome,
    FreeParts,
    MutationRule,
    _check_settings,
    crossover,
    duplication,
    inversion,
    mutation_rules,
)
from musicai.fitness.revisited import revisited_rules
from musicai.score.score import Score
from musicai.theory._immutable import is_int

__all__ = ["Config", "Generation", "Result", "match_probabilities", "run"]


@dataclass(frozen=True)
class Config:
    """Settings of :func:`run`.

    Parameters
    ----------
    population : int, default 300
        Individuals per generation.
    generations : int, default 80
        Generations to run after the first population.
    elite : float, default 0.1
        Fraction of the best copied unchanged into the next generation (at least one
        individual whenever it is above 0).
    cull : float, default 0.1
        Fraction of the weakest removed before breeding.
    tournament : int, default 2
        Tournament size.
    operator_rates : tuple of float, default (0.4, 0.2, 0.2, 0.2)
        Initial probabilities of mutation, crossover, inversion and duplication (the
        2011 values).
    credit : {"none", "matching"}, default "none"
        ``"matching"`` adapts the probabilities by probability matching; ``"none"``
        keeps them fixed.
    adaptation : float, default 0.3
        How far the probabilities move toward their targets each generation.
    floor : float, default 0.05
        The smallest probability any operator or rule can fall to (below 1/11, one
        over the number of mutation rules).
    patience : int or None, default None
        Stop early once the best fitness has not improved for this many generations.

    Raises
    ------
    ValueError
        If a setting is outside its range.

    Examples
    --------
    >>> Config().population, Config().credit
    (300, 'none')
    """

    population: int = 300
    generations: int = 80
    elite: float = 0.1
    cull: float = 0.1
    tournament: int = 2
    operator_rates: tuple[float, ...] = (0.4, 0.2, 0.2, 0.2)
    credit: str = "none"
    adaptation: float = 0.3
    floor: float = 0.05
    patience: int | None = None

    def __post_init__(self) -> None:
        if self.credit not in ("matching", "none"):
            msg = f"credit must be 'matching' or 'none', not {self.credit!r}"
            raise ValueError(msg)
        _check_settings(self)
        if not is_int(self.generations) or self.generations < 0:
            msg = f"generations must be a non-negative integer, got {self.generations}"
            raise ValueError(msg)
        if not 0 <= self.adaptation <= 1:
            msg = f"adaptation must be in [0, 1], got {self.adaptation}"
            raise ValueError(msg)
        most = max(len(OPERATORS), len(mutation_rules()))
        if not 0 <= self.floor < 1 / most:
            msg = f"floor must be in [0, 1/{most}), got {self.floor}"
            raise ValueError(msg)
        if self.patience is not None and (not is_int(self.patience) or self.patience < 1):
            msg = f"patience must be None or a positive integer, got {self.patience}"
            raise ValueError(msg)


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
        Operator probabilities used to breed the *next* generation.
    rules : tuple of float
        Mutation-rule probabilities, likewise.
    rewards : tuple of float
        Mean improvement over the parents of each operator's children in this
        generation (0 for generation 0).
    genotype : musicai.evo.donnelly2011.Chromosome
        The best chromosome.

    Examples
    --------
    >>> r = run(Config(population=20, generations=1), seed=1)
    >>> r.history[0].rewards
    (0.0, 0.0, 0.0, 0.0)
    """

    generation: int
    best: float
    mean: float
    operators: tuple[float, ...]
    rules: tuple[float, ...]
    rewards: tuple[float, ...]
    genotype: Chromosome = field(repr=False)


@dataclass(frozen=True)
class Result:
    """The outcome of :func:`run`.

    Parameters
    ----------
    best : Score
        The fittest composition.
    genotype : musicai.evo.donnelly2011.Chromosome
        Its chromosome.
    fitness : float
        Its fitness.
    history : tuple of Generation
        One entry per generation, starting with the initial population (generation 0),
        so it has ``generations + 1`` entries.
    evaluations : int
        Distinct chromosomes evaluated.

    Examples
    --------
    >>> r = run(Config(population=20, generations=2), seed=0)
    >>> r.generations, r.fitness == r.history[-1].best
    (2, True)
    """

    best: Score
    genotype: Chromosome
    fitness: float
    history: tuple[Generation, ...]
    evaluations: int

    @property
    def generations(self) -> int:
        """Generations run after the first population."""
        return len(self.history) - 1


def match_probabilities(
    rates: Sequence[float], rewards: Sequence[float], adaptation: float, floor: float
) -> tuple[float, ...]:
    """Move probabilities toward each option's share of the reward.

    The target of option ``k`` is ``floor + (1 - K * floor) * q_k / sum(q)`` for ``K``
    options with mean rewards ``q``; each probability moves the fraction
    ``adaptation`` of the way to its target. With no reward at all, the probabilities
    are unchanged.

    Parameters
    ----------
    rates : sequence of float
        Current probabilities (summing to 1).
    rewards : sequence of float
        Mean reward of each option (non-negative).
    adaptation : float
        Step toward the target, in ``[0, 1]``.
    floor : float
        Smallest target probability, below ``1 / K``.

    Returns
    -------
    tuple of float
        The new probabilities, summing to 1.

    Raises
    ------
    ValueError
        If a reward is negative or not finite, ``adaptation`` is outside ``[0, 1]``, or
        ``floor`` is negative or above ``1 / K``.

    Examples
    --------
    >>> [round(p, 3) for p in match_probabilities([0.5, 0.5], [3.0, 1.0], 1.0, 0.1)]
    [0.7, 0.3]
    >>> match_probabilities([0.5, 0.5], [0.0, 0.0], 1.0, 0.1)
    (0.5, 0.5)
    """
    if not all(0 <= q < math.inf for q in rewards):
        msg = f"every reward must be non-negative and finite, got {tuple(rewards)}"
        raise ValueError(msg)
    if not 0 <= adaptation <= 1:
        msg = f"adaptation must be in [0, 1], got {adaptation}"
        raise ValueError(msg)
    if not 0 <= floor * len(rates) <= 1:
        msg = f"floor must be in [0, 1/{len(rates)}], got {floor}"
        raise ValueError(msg)
    total = sum(rewards)
    if total <= 0:
        return tuple(rates)
    share = 1 - len(rates) * floor
    return tuple(
        p + adaptation * (floor + share * q / total - p)
        for p, q in zip(rates, rewards, strict=True)
    )


def run(  # noqa: PLR0915 - one loop, kept together to read like the 2011 GA
    config: Config | None = None,
    *,
    genome: FreeParts | None = None,
    fitness: Callable[[Score], float] | None = None,
    seed: int | None = None,
    callback: Callable[[Generation], object] | None = None,
) -> Result:
    """Run the revisited GA.

    Parameters
    ----------
    config : Config, optional
        Settings (default ``Config()``).
    genome : musicai.evo.donnelly2011.FreeParts, optional
        Default ``FreeParts()``: C major, the 2011 ranges.
    fitness : callable, optional
        ``fitness(score) -> float`` (default
        :func:`~musicai.fitness.revisited.revisited_rules`).
    seed : int, optional
        Seed of a private :class:`random.Random`.
    callback : callable, optional
        Called with each :class:`Generation`, for example to show a run as it goes;
        if it returns ``True`` the run stops.

    Returns
    -------
    Result
        The best composition and the run's history.

    Examples
    --------
    >>> log = []
    >>> r = run(Config(population=30, generations=3), seed=2, callback=log.append)
    >>> len(log), log[-1].best == r.fitness
    (4, True)
    """
    cfg = config or Config()
    genome = genome or FreeParts()
    fitness = fitness or revisited_rules()
    rng = random.Random(seed)
    rules: tuple[MutationRule, ...] = mutation_rules()
    cache: dict[Chromosome, float] = {}

    def evaluate(g: Chromosome) -> float:
        f = cache.get(g)
        if f is None:
            f = float(fitness(genome.decode(g)))
            if math.isnan(f):  # a NaN would sort anywhere: rank it last
                f = -math.inf
            cache[g] = f
        return f

    ops = tuple(cfg.operator_rates)
    rs = tuple(1 / len(rules) for _ in rules)
    pop = sorted((genome.initial(rng) for _ in range(cfg.population)), key=lambda g: -evaluate(g))
    history: list[Generation] = []

    def record(gen: int, rewards: Sequence[float]) -> bool:
        mean = sum(evaluate(g) for g in pop) / len(pop)
        history.append(Generation(gen, evaluate(pop[0]), mean, ops, rs, tuple(rewards), pop[0]))
        return callback is not None and callback(history[-1]) is True

    stop = record(0, [0.0] * len(OPERATORS))
    n_elite = max(1, round(cfg.elite * cfg.population)) if cfg.elite > 0 else 0
    n_keep = cfg.population - round(cfg.cull * cfg.population)
    since = 0
    for gen in range(1, cfg.generations + 1):
        if stop:
            break
        survivors = pop[:n_keep]

        def select(survivors: Sequence[Chromosome] = survivors) -> Chromosome:
            k = min(cfg.tournament, len(survivors))
            return max(rng.sample(survivors, k), key=evaluate)

        gains: dict[str, list[float]] = {o: [] for o in OPERATORS}
        rule_gains: list[list[float]] = [[] for _ in rules]
        nxt = list(pop[:n_elite])
        while len(nxt) < cfg.population:
            a = select()
            op = rng.choices(OPERATORS, weights=ops)[0]
            k = -1
            if op == "crossover":
                b = select()
                kids: tuple[Chromosome, ...] = crossover(genome, a, b, rng)
                base = max(evaluate(a), evaluate(b))
            else:
                if op == "mutation":
                    k = rng.choices(range(len(rules)), weights=rs)[0]
                    kids = (genome.clamp(rules[k](genome, a, rng)),)
                elif op == "inversion":
                    kids = (inversion(genome, a, rng),)
                else:
                    kids = (duplication(genome, a, rng),)
                base = evaluate(a)
            for c in kids[: cfg.population - len(nxt)]:
                gain = max(0.0, evaluate(c) - base)
                gains[op].append(gain)
                if k >= 0:
                    rule_gains[k].append(gain)
                nxt.append(c)
        best = evaluate(pop[0])
        pop = sorted(nxt, key=lambda g: -evaluate(g))
        rewards = [sum(v) / len(v) if v else 0.0 for v in gains.values()]
        if cfg.credit == "matching":
            ops = match_probabilities(ops, rewards, cfg.adaptation, cfg.floor)
            rule_rewards = [sum(v) / len(v) if v else 0.0 for v in rule_gains]
            rs = match_probabilities(rs, rule_rewards, cfg.adaptation, cfg.floor)
        stop = record(gen, rewards)
        since = 0 if evaluate(pop[0]) > best else since + 1
        if cfg.patience is not None and since >= cfg.patience:
            break

    return Result(
        best=genome.decode(pop[0]),
        genotype=pop[0],
        fitness=evaluate(pop[0]),
        history=tuple(history),
        evaluations=len(cache),
    )
