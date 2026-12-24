"""Adapter: multi-objective search with pymoo (optional extra ``moo``).

A weighted sum of rule scores and style scores has to decide in advance how much a
parallel fifth is worth against a likelier bass line. Multi-objective search does not:
it returns the Pareto front, every harmonization that no other one beats on all
objectives at once, so the trade-off can be read off afterwards.

:func:`run` evolves a MusicAI genome with a pymoo algorithm (NSGA-II by default). Each
individual holds one MusicAI genotype (pymoo's object-valued variables); MusicAI's
operators do the sampling, crossover, mutation and repair, and duplicates are removed by
genotype. Objectives are functions of a score, all **minimized** (as in pymoo):
:func:`violations` and :func:`surprisal` build the usual two.

For example:

>>> from musicai.score import Voice
>>> from musicai.fitness import chorale_rules
>>> from musicai.evo import FixedRhythmVoices
>>> genome = FixedRhythmVoices(Voice("E5q D5q C5h^"), key="C major")
>>> front = run(genome, {"violations": violations(chorale_rules())},  # doctest: +SKIP
...             population=20, generations=10, seed=0)
>>> front[0].objectives["violations"]                                  # doctest: +SKIP
0.0
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from musicai.evo.engine import _Crossover, _Mutation, _Operator, _operators
from musicai.evo.genome import FixedRhythmVoices
from musicai.evo.progression import ProgressionVoicing
from musicai.fitness.core import RuleSet
from musicai.fitness.stats import StyleModel
from musicai.score.score import Score

__all__ = ["Front", "Solution", "run", "surprisal", "violations"]

Objective = Callable[[Score], float]


def _require() -> Any:
    try:
        import pymoo  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - depends on the environment
        msg = "pymoo is needed for this; install it with `pip install musicai[moo]`"
        raise ImportError(msg) from exc
    return pymoo


def violations(rules: RuleSet) -> Objective:
    """Return an objective counting a rule set's weighted violations (``Σ w·v``).

    Parameters
    ----------
    rules : RuleSet
        The rules.

    Returns
    -------
    callable
        ``score -> float``, the :attr:`~musicai.fitness.Report.penalty` (0 is best).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> from musicai.fitness import chorale_rules
    >>> parallel = Score(Voice("G4q A4q") | Voice("C4q D4q") | Voice("E3q F3q") | Voice("C3q D3q"))
    >>> violations(chorale_rules())(parallel) > 0
    True
    """

    def objective(score: Score) -> float:
        return rules.evaluate(score).penalty

    return objective


def surprisal(style: StyleModel, labels: Sequence[str] | None = None) -> Objective:
    """Return an objective giving a style model's mean surprisal over its viewpoints.

    Parameters
    ----------
    style : StyleModel
        The style model.
    labels : sequence of str, optional
        Which viewpoints to average (default all). Viewpoints with no tokens are skipped.

    Returns
    -------
    callable
        ``score -> float``, mean bits per token averaged over viewpoints (lower is more
        typical of the style).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> from musicai.fitness import ScaleDegrees
    >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
    >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
    >>> round(surprisal(style)(tunes[0]), 3)
    1.101
    """
    chosen = None if labels is None else tuple(labels)

    def objective(score: Score) -> float:
        bits = style.cross_entropy(score)
        values = [v for k, v in bits.items() if (chosen is None or k in chosen)]
        values = [v for v in values if not math.isnan(v)]
        return sum(values) / len(values) if values else math.inf

    return objective


@dataclass(frozen=True)
class Solution:
    """One member of a Pareto front.

    Parameters
    ----------
    score : Score
        The decoded score.
    genotype : object
        Its genotype.
    objectives : dict of str to float
        Its objective values (minimized).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> Solution(Score([Voice("C4w")]), (), {"violations": 0.0}).objectives
    {'violations': 0.0}
    """

    score: Score
    genotype: Any
    objectives: dict[str, float]


@dataclass(frozen=True)
class Front:
    """The non-dominated solutions of a run, sorted by the first objective.

    Parameters
    ----------
    solutions : tuple of Solution
        The Pareto front.
    names : tuple of str
        The objective names, in order.
    generations : int
        Generations run.
    evaluations : int
        Distinct genotypes evaluated.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> s = Solution(Score([Voice("C4w")]), (), {"a": 1.0, "b": 2.0})
    >>> front = Front((s,), ("a", "b"), 3, 10)
    >>> len(front), front.table()
    (1, [(1.0, 2.0)])
    """

    solutions: tuple[Solution, ...]
    names: tuple[str, ...]
    generations: int
    evaluations: int

    def __len__(self) -> int:
        return len(self.solutions)

    def __iter__(self) -> Iterator[Solution]:
        return iter(self.solutions)

    def __getitem__(self, i: int) -> Solution:
        return self.solutions[i]

    def table(self) -> list[tuple[float, ...]]:
        """Return the objective vectors, in front order.

        Returns
        -------
        list of tuple of float
            One tuple per solution, objectives in :attr:`names` order.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> s = Solution(Score([Voice("C4w")]), (), {"a": 1.0})
        >>> Front((s,), ("a",), 1, 1).table()
        [(1.0,)]
        """
        return [tuple(s.objectives[n] for n in self.names) for s in self.solutions]


def run(
    genome: FixedRhythmVoices | ProgressionVoicing,
    objectives: Mapping[str, Objective],
    *,
    population: int = 100,
    generations: int = 200,
    algorithm: str = "nsga2",
    mutations: Sequence[_Mutation] | None = None,
    crossover: _Crossover | None = None,
    repair: _Operator | str | None = "default",
    init: str = "harmonic",
    crossover_rate: float = 0.9,
    seed: int | None = None,
    verbose: bool = False,
) -> Front:
    """Run multi-objective search on a MusicAI genome and return the Pareto front.

    Parameters
    ----------
    genome : FixedRhythmVoices or ProgressionVoicing
        The representation.
    objectives : mapping of str to callable
        Named objectives, each ``score -> float``, all minimized. A score for which any
        objective is NaN is searched as the worst possible (a large penalty on every
        objective), so it never stops the run and never enters the front beside a score
        with finite values.
    population : int, default 100
        Population size.
    generations : int, default 200
        Generations to run.
    algorithm : {"nsga2", "nsga3"}, default "nsga2"
        The pymoo algorithm (NSGA-III uses Das-Dennis reference directions with about
        ``population`` points, and needs at least two objectives).
    mutations : sequence of Mutation, optional
        One is drawn uniformly per mutated child (default: the genome's defaults, as in
        :class:`~musicai.evo.GeneticAlgorithm`).
    crossover : Crossover, optional
        Default ``OnePoint("bar")`` (``ProgressionOnePoint("bar")``).
    repair : Repair, None or "default", default "default"
        Applied to every new genotype.
    init : {"harmonic", "tonic", "random"}, default "harmonic"
        The genome's initializer for the first generation.
    crossover_rate : float, default 0.9
        Probability that a mating recombines. Higher than :class:`~musicai.evo.GAConfig`'s 0.8 and
        :class:`~musicai.evo.qd.MapElites`'s 0.5, following pymoo's habit of recombining
        most matings; set it to compare methods on equal terms.
    seed : int, optional
        Seeds pymoo and MusicAI's operators.
    verbose : bool, default False
        Print pymoo's progress table.

    Returns
    -------
    Front
        The final non-dominated set.

    Raises
    ------
    ImportError
        If pymoo is not installed.
    ValueError
        For an unknown ``algorithm``, ``init`` or ``repair``, no objectives, NSGA-III with
        one objective, ``population`` or ``generations`` below 1, or a ``crossover_rate``
        outside [0, 1].

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.fitness import chorale_rules
    >>> genome = FixedRhythmVoices(Voice("E5q D5q C5h^"), key="C major")
    >>> objectives = {"violations": violations(chorale_rules()),
    ...               "spread": lambda s: float(len({str(p) for v in s.voices for p in v.pitches}))}
    >>> front = run(genome, objectives, population=20, generations=5, seed=1)  # doctest: +SKIP
    >>> front.names                                                              # doctest: +SKIP
    ('violations', 'spread')
    """
    _require()
    import numpy as np  # noqa: PLC0415
    from pymoo.core.crossover import Crossover  # noqa: PLC0415
    from pymoo.core.duplicate import HashDuplicateElimination  # noqa: PLC0415
    from pymoo.core.mutation import Mutation  # noqa: PLC0415
    from pymoo.core.problem import ElementwiseProblem  # noqa: PLC0415
    from pymoo.core.sampling import Sampling  # noqa: PLC0415
    from pymoo.optimize import minimize  # noqa: PLC0415

    names = tuple(objectives)
    if not names:
        msg = "give at least one objective"
        raise ValueError(msg)
    _check(population, generations, crossover_rate)
    funcs = tuple(objectives[n] for n in names)
    ops, cx, repair = _operators(genome, mutations, crossover, repair)
    if init not in ("harmonic", "tonic", "random"):
        msg = f"init must be 'harmonic', 'tonic' or 'random', got {init!r}"
        raise ValueError(msg)
    draw = getattr(genome, init)
    rng = random.Random(seed)
    cache: dict[Any, tuple[float, ...]] = {}
    scores: dict[Any, Score] = {}

    def decode(g: Any) -> Score:
        found = scores.get(g)
        if found is None:
            found = scores[g] = genome.decode(g)
        return found

    def same_score(x: Any) -> int:
        # Hash by the decoded score, not the genotype: several ProgressionVoicing genotypes
        # (a hold, or the same numeral repeated) decode to one score, and NSGA-II would
        # otherwise fill its population with copies of one harmonization. pymoo 0.6 also
        # applies this function to its own result, an int.
        return hash(decode(x.X[0])) if hasattr(x, "X") else int(x)

    def fix(g: Any) -> Any:
        return g if repair is None else repair(genome, g, rng)

    def evaluate(g: Any) -> tuple[float, ...]:
        found = cache.get(g)
        if found is None:
            score = decode(g)
            found = tuple(float(f(score)) for f in funcs)
            cache[g] = found
        return found

    class _Problem(ElementwiseProblem):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__(n_var=1, n_obj=len(names))

        def _evaluate(self, x: Any, out: dict[str, Any], *args: Any, **kwargs: Any) -> None:
            f = evaluate(x[0])
            # NaN would poison pymoo's sorting: such a score is worst on every objective.
            out["F"] = [_PENALTY] * len(f) if _has_nan(f) else list(f)

    class _Sampling(Sampling):  # type: ignore[misc]
        def _do(self, problem: Any, n_samples: int, *args: Any, **kwargs: Any) -> Any:
            x = np.empty((n_samples, 1), dtype=object)
            for i in range(n_samples):
                x[i, 0] = fix(draw(rng))
            return x

    class _Crossover(Crossover):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__(2, 2, prob=crossover_rate)

        def _do(self, problem: Any, x: Any, *args: Any, **kwargs: Any) -> Any:
            n = x.shape[1]
            y = np.empty((2, n, 1), dtype=object)
            for k in range(n):
                a, b = cx(genome, x[0, k, 0], x[1, k, 0], rng)
                y[0, k, 0], y[1, k, 0] = fix(a), fix(b)
            return y

    class _Mutation(Mutation):  # type: ignore[misc]
        def _do(self, problem: Any, x: Any, *args: Any, **kwargs: Any) -> Any:
            for i in range(len(x)):
                x[i, 0] = fix(rng.choice(ops)(genome, x[i, 0], rng))
            return x

    common = {
        "sampling": _Sampling(),
        "crossover": _Crossover(),
        "mutation": _Mutation(),
        "eliminate_duplicates": HashDuplicateElimination(func=same_score),
    }
    alg = _algorithm(algorithm, population, len(names), common)
    res = minimize(
        _Problem(), alg, ("n_gen", generations), seed=seed, verbose=verbose, copy_algorithm=False
    )
    seen: dict[Score, Solution] = {}
    for ind in res.opt:
        g = ind.X[0]
        score = decode(g)
        if score not in seen:  # one solution per distinct score
            f = evaluate(g)
            seen[score] = Solution(score, g, dict(zip(names, f, strict=True)))
    found = [s for s in seen.values() if not _has_nan(s.objectives.values())]
    sols = sorted(found or seen.values(), key=lambda s: tuple(s.objectives[n] for n in names))
    return Front(tuple(sols), names, generations, len(cache))


def _check(population: int, generations: int, crossover_rate: float) -> None:
    """Raise unless the run settings are usable."""
    for setting, count in (("population", population), ("generations", generations)):
        if count < 1:
            msg = f"{setting} must be at least 1, got {count}"
            raise ValueError(msg)
    if not 0 <= crossover_rate <= 1:
        msg = f"crossover_rate must be in [0, 1], got {crossover_rate}"
        raise ValueError(msg)


_PENALTY = 1e30  # stands in for a NaN objective: finite, so pymoo's arithmetic stays clean


def _has_nan(values: Iterable[float]) -> bool:
    return any(math.isnan(v) for v in values)


def _algorithm(name: str, population: int, n_obj: int, common: dict[str, Any]) -> Any:
    """Return the pymoo algorithm object."""
    if name == "nsga2":
        from pymoo.algorithms.moo.nsga2 import NSGA2  # noqa: PLC0415

        return NSGA2(pop_size=population, **common)
    if name == "nsga3":
        from pymoo.algorithms.moo.nsga3 import NSGA3  # noqa: PLC0415
        from pymoo.util.ref_dirs import get_reference_directions  # noqa: PLC0415

        partitions = _partitions(n_obj, population)
        dirs = get_reference_directions("das-dennis", n_obj, n_partitions=partitions)
        return NSGA3(ref_dirs=dirs, pop_size=population, **common)
    msg = f"algorithm must be 'nsga2' or 'nsga3', got {name!r}"
    raise ValueError(msg)


def _partitions(n_obj: int, population: int) -> int:
    """Return the most Das-Dennis partitions giving at most ``population`` directions."""
    if n_obj < 2:  # one direction whatever the partitions: the loop below would not end
        msg = f"nsga3 needs at least 2 objectives, got {n_obj}"
        raise ValueError(msg)
    p = 1
    while math.comb(p + 1 + n_obj - 1, n_obj - 1) <= population:
        p += 1
    return p
