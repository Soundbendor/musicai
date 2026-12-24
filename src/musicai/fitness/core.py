"""Violations, rule results, rule sets and fitness reports."""

from __future__ import annotations

import abc
import math
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from musicai.fitness.context import Context
from musicai.score.score import Score
from musicai.theory.duration import Offset

__all__ = ["Report", "Rule", "RuleResult", "RuleSet", "Violation"]


@dataclass(frozen=True, slots=True)
class Violation:
    """One located breach of a rule.

    Parameters
    ----------
    rule : str
        The rule's :attr:`Rule.name`.
    offset : Offset
        Where it happens.
    voices : tuple of int
        Which voices (0 is the top voice).
    message : str
        A short explanation, such as ``"parallel fifths"``.
    severity : float
        How much it counts (1 is one full violation). Not negative.

    Raises
    ------
    ValueError
        If ``severity`` is negative or NaN.

    Examples
    --------
    >>> v = Violation("leap-size", Offset(1, 2), (3,), "leap of a M9")
    >>> v.offset, v.voices, v.severity
    (Offset(1, 2), (3,), 1.0)
    """

    rule: str
    offset: Offset
    voices: tuple[int, ...]
    message: str
    severity: float = 1.0

    def __post_init__(self) -> None:
        if not self.severity >= 0:
            msg = f"severity must be non-negative, got {self.severity!r}"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class RuleResult:
    """What one rule found in one score.

    The score of a rule is ``(n - v) / n`` (Donnelly and Sheppard 2011), where ``n`` is the
    number of places the rule could be broken (:attr:`opportunities`) and ``v`` the total
    severity of the violations found, capped at ``n``. A rule with no opportunities scores 1.

    Parameters
    ----------
    rule : str
        The rule's name.
    opportunities : int
        The number of places checked.
    violations : tuple of Violation
        What was found, in time order.

    Examples
    --------
    >>> r = RuleResult("leap-size", 10, (Violation("leap-size", Offset(0), (0,), "leap"),))
    >>> r.score, len(r)
    (0.9, 1)
    """

    rule: str
    opportunities: int
    violations: tuple[Violation, ...] = ()

    @property
    def score(self) -> float:
        """The fraction of opportunities kept, in ``[0, 1]``."""
        if self.opportunities <= 0:
            return 1.0
        v = min(sum(x.severity for x in self.violations), self.opportunities)
        return (self.opportunities - v) / self.opportunities

    def __len__(self) -> int:
        return len(self.violations)

    def __iter__(self) -> Iterator[Violation]:
        return iter(self.violations)


class Rule(abc.ABC):
    """Base class of fitness rules.

    A rule inspects a :class:`Context` and returns a :class:`RuleResult`: how many places
    it checked and which of them break it. Subclasses set :attr:`name` and
    :attr:`description` and implement :meth:`check`. Calling a rule on a score is a
    shortcut for ``rule.check(Context(score))``.

    See Also
    --------
    RuleSet : Weighted rules combined into one fitness.

    Examples
    --------
    A rule that flags every note above C5:

    >>> from dataclasses import dataclass
    >>> from musicai.score import Voice
    >>> @dataclass(frozen=True)
    ... class NoHighNotes(Rule):
    ...     name = "no-high-notes"
    ...     def check(self, ctx):
    ...         notes = [(o, e) for v in ctx.voices for o, e in v.timed() if e.pitches]
    ...         high = [self._violation(o, (0,), "too high") for o, e in notes
    ...                 if e.pitches[0].midi > 72]
    ...         return self._result(len(notes), high)
    >>> NoHighNotes()(Score([Voice("C5q D5q")])).score
    0.5
    """

    #: Short kebab-case identifier, used in reports and violations. Subclasses set it on
    #: the class; a rule built from parameters, such as
    #: :class:`~musicai.fitness.stats.Likelihood`, may set it per instance.
    name: str = "rule"
    #: One-line statement of the rule.
    description: str = ""

    @abc.abstractmethod
    def check(self, ctx: Context) -> RuleResult:
        """Return what this rule finds in an analyzed score.

        Parameters
        ----------
        ctx : Context
            The analysis.

        Returns
        -------
        RuleResult
            Opportunities and violations.

        Examples
        --------
        >>> from musicai.fitness import Context, VoiceCrossing
        >>> from musicai.score import Voice
        >>> ctx = Context(Score(Voice("C4h E4h") | Voice("E4h C4h")))
        >>> r = VoiceCrossing().check(ctx)
        >>> r.opportunities, [v.message for v in r]
        (2, ['voices 0 and 1 cross'])
        """

    def __call__(self, score: Score) -> RuleResult:
        """Return ``self.check(Context(score))``."""
        return self.check(Context(score))

    def _result(self, opportunities: int, violations: Iterable[Violation]) -> RuleResult:
        vs = sorted(violations, key=lambda v: (v.offset, v.voices))
        return RuleResult(self.name, opportunities, tuple(vs))

    def _violation(
        self, offset: Offset, voices: tuple[int, ...], message: str, severity: float = 1.0
    ) -> Violation:
        return Violation(self.name, offset, voices, message, severity)


@dataclass(frozen=True)
class Report:
    """The result of evaluating a score against a :class:`RuleSet`.

    Parameters
    ----------
    results : tuple of RuleResult
        One per rule, in rule-set order.
    weights : tuple of float
        The matching weights.
    aggregate : {"ratio", "penalty", "sum"}
        How :attr:`fitness` combines the rules (see :class:`RuleSet`).
    empty : float, default 1.0
        The score given to a rule that found nothing to check (see :class:`RuleSet`).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.fitness import chorale_rules
    >>> s = Score(Voice("C5h B4h C5w") | Voice("E4h D4h E4w") | Voice("G3h G3h G3w")
    ...           | Voice("C3h G2h C3w"), key="C major")
    >>> report = chorale_rules().evaluate(s)
    >>> round(report.fitness, 3), len(report.violations)
    (1.0, 0)
    """

    results: tuple[RuleResult, ...]
    weights: tuple[float, ...]
    aggregate: str = "ratio"
    empty: float = 1.0

    @property
    def fitness(self) -> float:
        """The combined fitness (larger is better).

        With ``aggregate="ratio"`` the weighted mean of the rule scores and with
        ``"penalty"`` ``1 / (1 + penalty)``, both in ``[0, 1]``; with ``"sum"`` the
        :attr:`weighted_sum`, in ``[0, Σ w]``.
        """
        if self.aggregate == "penalty":
            return 1 / (1 + self.penalty)
        if self.aggregate == "sum":
            return self.weighted_sum
        total = sum(self.weights)
        if total == 0:
            return 1.0
        return self.weighted_sum / total

    @property
    def penalty(self) -> float:
        """``Σ w_i · v_i``: the weighted total severity of all violations."""
        return sum(
            w * sum(v.severity for v in r.violations)
            for w, r in zip(self.weights, self.results, strict=True)
        )

    @property
    def weighted_sum(self) -> float:
        """``Σ w_i · score_i``, the unnormalized total of Donnelly and Sheppard (2011)."""
        return sum(w * s for w, s in zip(self.weights, self.scores, strict=True))

    @property
    def scores(self) -> tuple[float, ...]:
        """Each rule's score, in rule-set order (a vector for multi-objective search)."""
        return tuple(r.score if r.opportunities else self.empty for r in self.results)

    @property
    def violations(self) -> tuple[Violation, ...]:
        """All violations, in time order."""
        vs = [v for r in self.results for v in r.violations]
        return tuple(sorted(vs, key=lambda v: (v.offset, v.rule, v.voices)))

    def __getitem__(self, rule: str) -> RuleResult:
        for r in self.results:
            if r.rule == rule:
                return r
        raise KeyError(rule)

    def __iter__(self) -> Iterator[RuleResult]:
        return iter(self.results)

    def __len__(self) -> int:
        return len(self.results)

    def __str__(self) -> str:
        width = max((len(r.rule) for r in self.results), default=4)
        lines = [f"{'rule':<{width}}  weight  checked  broken  score"]
        rows = zip(self.weights, self.results, self.scores, strict=True)
        for w, r, score in rows:
            lines.append(
                f"{r.rule:<{width}}  {w:>6g}  {r.opportunities:>7}  {len(r):>6}  {score:.3f}"
            )
        lines.append(f"{'fitness':<{width}}  {'':>6}  {'':>7}  {'':>6}  {self.fitness:.3f}")
        return "\n".join(lines)


class RuleSet:
    """Weighted rules combined into one fitness.

    Parameters
    ----------
    rules : mapping of Rule to float, or iterable of Rule or (Rule, float)
        The rules and their weights (1 when not given).
    aggregate : {"ratio", "penalty", "sum"}, default "ratio"
        ``"ratio"`` is the weighted mean of the rule scores ``(n - v) / n``.
        ``"penalty"`` is ``1 / (1 + Σ w_i · v_i)``, which charges every violation the
        same however many places its rule checked. ``"sum"`` is ``Σ w_i · score_i``,
        the unnormalized total of Donnelly and Sheppard (2011).
    empty : float, default 1.0
        The score of a rule that found nothing to check (``n = 0``). The default treats
        it as unbroken; 0 withholds credit until there is something to judge.

    Raises
    ------
    ValueError
        If two rules share a name, a weight is negative, ``aggregate`` is unknown, or
        ``empty`` is outside ``[0, 1]``.

    See Also
    --------
    chorale_rules : The default chorale rule set.

    Notes
    -----
    Calling a rule set on a score returns :attr:`Report.fitness`, so a rule set can be
    passed directly as the fitness function of a genetic algorithm.

    Under ``"ratio"`` a rule with many opportunities makes each violation cheap: one
    parallel fifth among 200 checked voice-pair motions lowers that rule's score by 0.005,
    and the total by a sixteenth of that. A GA can then trade parallels for gains
    elsewhere. ``"penalty"`` removes that trade.

    Examples
    --------
    >>> from musicai.fitness import LeapSize, VoiceCrossing
    >>> rules = RuleSet({LeapSize(): 2, VoiceCrossing(): 1})
    >>> [r.name for r in rules], rules.weights
    (['leap-size', 'voice-crossing'], (2.0, 1.0))
    """

    def __init__(
        self,
        rules: Mapping[Rule, float] | Iterable[Rule | tuple[Rule, float]],
        *,
        aggregate: str = "ratio",
        empty: float = 1.0,
    ) -> None:
        if aggregate not in ("ratio", "penalty", "sum"):
            msg = f"aggregate must be 'ratio', 'penalty' or 'sum', got {aggregate!r}"
            raise ValueError(msg)
        self._aggregate = aggregate
        self._empty = float(empty)
        if not 0.0 <= self._empty <= 1.0:
            msg = f"empty must be between 0 and 1, got {empty!r}"
            raise ValueError(msg)
        items: list[tuple[Rule, float]] = []
        source: Iterable[object] = list(rules.items()) if isinstance(rules, Mapping) else rules
        for item in source:
            rule: object
            weight: float
            if isinstance(item, Rule):
                rule, weight = item, 1.0
            elif isinstance(item, tuple) and len(item) == 2:
                rule, weight = item
            else:
                msg = f"a rule set holds rules, not {type(item).__name__}"
                raise TypeError(msg)
            if not isinstance(rule, Rule):
                msg = f"a rule set holds rules, not {type(rule).__name__}"
                raise TypeError(msg)
            if not 0 <= weight < math.inf:
                msg = f"weight of {rule.name} must be non-negative and finite, got {weight}"
                raise ValueError(msg)
            items.append((rule, float(weight)))
        names = [r.name for r, _ in items]
        if len(set(names)) != len(names):
            msg = f"rule names must be unique, got {names}"
            raise ValueError(msg)
        self._rules = tuple(r for r, _ in items)
        self._weights = tuple(w for _, w in items)

    @property
    def rules(self) -> tuple[Rule, ...]:
        """The rules."""
        return self._rules

    @property
    def weights(self) -> tuple[float, ...]:
        """The weights."""
        return self._weights

    @property
    def aggregate(self) -> str:
        """How rule results combine into the fitness (``"ratio"``, ``"penalty"`` or ``"sum"``)."""
        return self._aggregate

    @property
    def empty(self) -> float:
        """The score of a rule that found nothing to check."""
        return self._empty

    def with_weight(self, name: str, weight: float) -> RuleSet:
        """Return a copy with one rule's weight changed (0 switches it off).

        Parameters
        ----------
        name : str
            The rule's name.
        weight : float
            The new weight.

        Returns
        -------
        RuleSet
            The new rule set.

        Raises
        ------
        KeyError
            If no rule has that name.

        Examples
        --------
        >>> from musicai.fitness import chorale_rules
        >>> rules = chorale_rules().with_weight("leap-recovery", 0)
        >>> rules.weights[3]
        0.0
        """
        if name not in {r.name for r in self._rules}:
            raise KeyError(name)
        return RuleSet(
            [
                (r, weight if r.name == name else w)
                for r, w in zip(self._rules, self._weights, strict=True)
            ],
            aggregate=self._aggregate,
            empty=self._empty,
        )

    def evaluate(self, score: Score) -> Report:
        """Check every rule against a score.

        Parameters
        ----------
        score : Score
            The score.

        Returns
        -------
        Report
            Per-rule results and the combined fitness.

        Examples
        --------
        >>> from musicai.fitness import LeapSize, ParallelPerfects
        >>> from musicai.score import Voice
        >>> rules = RuleSet([LeapSize(), ParallelPerfects()], aggregate="penalty")
        >>> report = rules.evaluate(Score(Voice("G4q A4q") | Voice("C4q D4q")))
        >>> report.penalty, report.fitness
        (1.0, 0.5)
        """
        ctx = Context(score)
        results = tuple(r.check(ctx) for r in self._rules)
        return Report(results, self._weights, self._aggregate, self._empty)

    def __call__(self, score: Score) -> float:
        """Return ``self.evaluate(score).fitness``."""
        return self.evaluate(score).fitness

    def __iter__(self) -> Iterator[Rule]:
        return iter(self._rules)

    def __len__(self) -> int:
        return len(self._rules)

    def __repr__(self) -> str:
        inner = ", ".join(
            f"{r.name}: {w:g}" for r, w in zip(self._rules, self._weights, strict=True)
        )
        return f"RuleSet({{{inner}}})"
