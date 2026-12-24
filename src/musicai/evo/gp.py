"""Typed genetic programming over the music algebra.

A GP program here is an expression tree of musical operations: ``concat(motif,
shift(retrograde(motif), -2))`` states a melody as a development of a motif. The function
set is the algebra itself: :meth:`Primitive.from_function` reads a function's type
annotations, so ``def shift(v: Voice, steps: int) -> Voice`` becomes a primitive taking a
voice and an int and returning a voice. Trees are only ever built and recombined in
type-correct ways, so every program can be evaluated.

:func:`motif_primitives` gives a set for developing a motif in a key (concatenation,
diatonic transposition and inversion, retrograde, augmentation and diminution, halves).
:class:`GeneticProgramming` evolves trees with no dependencies; :func:`to_deap` exports a
set to DEAP's typed GP.

For example:

>>> from musicai.score import Voice
>>> from musicai.theory import Key
>>> pset = motif_primitives(Key("C major"))
>>> tree = pset.parse("concat(motif, shift(retrograde(motif), -2))")
>>> str(tree.evaluate(motif=Voice("C4q D4q E4h")))
'C4q D4q E4h C4h B3q A3q'
>>> tree.depth, len(tree)
(4, 6)
"""

from __future__ import annotations

import inspect
import math
import random
import typing
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from musicai.evo.engine import _at_least, _unit_rate
from musicai.score.voice import Voice
from musicai.theory._immutable import is_int
from musicai.theory.key import Key

__all__ = [
    "GPConfig",
    "GPResult",
    "GeneticProgramming",
    "Primitive",
    "PrimitiveSet",
    "Terminal",
    "Tree",
    "motif_primitives",
    "to_deap",
]


@dataclass(frozen=True)
class Primitive:
    """A typed function node: its argument types and return type.

    Parameters
    ----------
    name : str
        The name used in printed trees.
    func : callable
        The function.
    args : tuple of type
        Argument types, in order.
    ret : type
        Return type.

    Examples
    --------
    >>> def double(v: Voice) -> Voice:
    ...     return v + v
    >>> p = Primitive.from_function(double)
    >>> p.name, p.args, p.ret
    ('double', (<class 'musicai.score.voice.Voice'>,), <class 'musicai.score.voice.Voice'>)
    """

    name: str
    func: Callable[..., Any] = field(compare=False)
    args: tuple[type, ...]
    ret: type

    @classmethod
    def from_function(cls, func: Callable[..., Any], name: str | None = None) -> Primitive:
        """Build a primitive from a function's type annotations.

        Parameters
        ----------
        func : callable
            A function whose parameters and return value are all annotated with classes.
        name : str, optional
            Defaults to the function's name.

        Returns
        -------
        Primitive
            The primitive.

        Raises
        ------
        TypeError
            If an annotation is missing or is not a class.

        Examples
        --------
        >>> def steps(a: int, b: int) -> int:
        ...     return a + b
        >>> Primitive.from_function(steps).args
        (<class 'int'>, <class 'int'>)
        """
        hints = typing.get_type_hints(func)
        params = list(inspect.signature(func).parameters)
        if "return" not in hints or any(p not in hints for p in params):
            msg = f"{func.__name__} needs annotations on every parameter and its return"
            raise TypeError(msg)
        ret = hints["return"]
        types = tuple(hints[p] for p in params)
        for t in (*types, ret):
            if not isinstance(t, type):
                msg = f"{func.__name__}: annotations must be classes, got {t!r}"
                raise TypeError(msg)
        return cls(name or func.__name__, func, types, ret)


@dataclass(frozen=True)
class Terminal:
    """A leaf: a constant, or a named input supplied when the tree is evaluated.

    Parameters
    ----------
    name : str
        The name used in printed trees.
    ret : type
        Its type.
    value : object, optional
        The constant (unused for an input).
    is_input : bool, default False
        Whether the value comes from :meth:`Tree.evaluate`'s keyword arguments.

    Examples
    --------
    >>> Terminal("2", int, 2).value, Terminal("motif", Voice, is_input=True).is_input
    (2, True)
    """

    name: str
    ret: type
    value: Any = None
    is_input: bool = False


Node = Primitive | Terminal


@dataclass(frozen=True)
class Tree:
    """An immutable, typed expression tree.

    Parameters
    ----------
    node : Primitive or Terminal
        The root.
    children : tuple of Tree, default ()
        One subtree per argument of a primitive root.

    Examples
    --------
    >>> pset = motif_primitives(Key("C major"))
    >>> t = pset.parse("retrograde(motif)")
    >>> str(t), t.ret.__name__, t.depth
    ('retrograde(motif)', 'Voice', 2)
    """

    node: Node
    children: tuple[Tree, ...] = ()

    def __post_init__(self) -> None:
        want = len(self.node.args) if isinstance(self.node, Primitive) else 0
        if len(self.children) != want:
            msg = f"{self.node.name} takes {want} children, got {len(self.children)}"
            raise ValueError(msg)

    @property
    def ret(self) -> type:
        """The type the tree evaluates to."""
        return self.node.ret

    @property
    def depth(self) -> int:
        """The number of nodes on the longest root-to-leaf path."""
        return 1 + max((c.depth for c in self.children), default=0)

    def __len__(self) -> int:
        return 1 + sum(len(c) for c in self.children)

    def __str__(self) -> str:
        if not self.children:
            return self.node.name
        return f"{self.node.name}({', '.join(str(c) for c in self.children)})"

    def evaluate(self, **inputs: Any) -> Any:
        """Return the tree's value.

        Parameters
        ----------
        **inputs
            A value for every input terminal, by name.

        Returns
        -------
        object
            The value, of type :attr:`ret`.

        Raises
        ------
        KeyError
            If an input is missing.

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> str(pset.parse("shift(motif, 2)").evaluate(motif=Voice("C4q D4q")))
        'E4q F4q'
        """
        node = self.node
        if isinstance(node, Terminal):
            return inputs[node.name] if node.is_input else node.value
        return node.func(*(c.evaluate(**inputs) for c in self.children))

    def nodes(self) -> list[tuple[tuple[int, ...], Tree]]:
        """Return every subtree with its path from the root (a tuple of child indices).

        Returns
        -------
        list of (tuple of int, Tree)
            Preorder, the root first with path ``()``.

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> [p for p, _ in pset.parse("shift(motif, 2)").nodes()]
        [(), (0,), (1,)]
        """
        out: list[tuple[tuple[int, ...], Tree]] = [((), self)]
        for k, c in enumerate(self.children):
            out.extend(((k, *p), t) for p, t in c.nodes())
        return out

    def replace(self, path: Sequence[int], subtree: Tree) -> Tree:
        """Return a copy with the subtree at ``path`` replaced.

        Parameters
        ----------
        path : sequence of int
            Child indices from the root.
        subtree : Tree
            The new subtree (of the same type, for a well-typed result).

        Returns
        -------
        Tree
            The new tree.

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> t = pset.parse("shift(motif, 2)")
        >>> str(t.replace((1,), pset.parse("-1")))
        'shift(motif, -1)'
        """
        if not path:
            return subtree
        k, rest = path[0], path[1:]
        kids = list(self.children)
        kids[k] = kids[k].replace(rest, subtree)
        return Tree(self.node, tuple(kids))


class PrimitiveSet:
    """The typed primitives and terminals that trees are built from.

    Parameters
    ----------
    ret : type
        The type a whole program must return.

    Examples
    --------
    >>> pset = PrimitiveSet(int)
    >>> def add(a: int, b: int) -> int:
    ...     return a + b
    >>> pset.add_function(add)
    >>> pset.add_terminal(1)
    >>> pset.parse("add(1, add(1, 1))").evaluate()
    3
    """

    def __init__(self, ret: type) -> None:
        self.ret = ret
        self._prims: dict[type, list[Primitive]] = {}
        self._terms: dict[type, list[Terminal]] = {}
        self._names: dict[str, Node] = {}

    def _register(self, node: Node) -> None:
        if node.name in self._names:
            msg = f"name {node.name!r} is already used"
            raise ValueError(msg)
        self._names[node.name] = node

    def add_primitive(self, primitive: Primitive) -> None:
        """Add a primitive.

        Parameters
        ----------
        primitive : Primitive
            The primitive (its name must be new, and it must take at least one argument).

        Raises
        ------
        ValueError
            For a name already in use, or a primitive with no arguments (a constant: use
            :meth:`add_terminal`).

        Examples
        --------
        >>> pset = PrimitiveSet(int)
        >>> pset.add_primitive(Primitive("neg", lambda a: -a, (int,), int))
        >>> [p.name for p in pset.primitives(int)]
        ['neg']
        """
        if not primitive.args:
            msg = (
                f"primitive {primitive.name!r} takes no arguments; "
                "add a constant with add_terminal instead"
            )
            raise ValueError(msg)
        self._register(primitive)
        self._prims.setdefault(primitive.ret, []).append(primitive)

    def add_function(self, func: Callable[..., Any], name: str | None = None) -> None:
        """Add a function as a primitive, typed by its annotations.

        Parameters
        ----------
        func : callable
            An annotated function (see :meth:`Primitive.from_function`).
        name : str, optional
            Defaults to the function's name.

        Examples
        --------
        >>> def neg(a: int) -> int:
        ...     return -a
        >>> pset = PrimitiveSet(int)
        >>> pset.add_function(neg)
        >>> pset.primitives(int)[0].args
        (<class 'int'>,)
        """
        self.add_primitive(Primitive.from_function(func, name))

    def add_terminal(self, value: Any, ret: type | None = None, name: str | None = None) -> None:
        """Add a constant leaf.

        Parameters
        ----------
        value : object
            The constant.
        ret : type, optional
            Its type (default ``type(value)``).
        name : str, optional
            Its printed name (default ``str(value)``).

        Examples
        --------
        >>> pset = PrimitiveSet(Fraction)
        >>> pset.add_terminal(Fraction(1, 2))
        >>> [t.name for t in pset.terminals(Fraction)]
        ['1/2']
        """
        self._add_leaf(Terminal(name or str(value), ret or type(value), value))

    def add_input(self, name: str, ret: type) -> None:
        """Add a named input, supplied to :meth:`Tree.evaluate`.

        Parameters
        ----------
        name : str
            The keyword it is passed as.
        ret : type
            Its type.

        Examples
        --------
        >>> pset = PrimitiveSet(Voice)
        >>> pset.add_input("motif", Voice)
        >>> pset.parse("motif").evaluate(motif=Voice("C4q"))
        Voice('C4q')
        """
        self._add_leaf(Terminal(name, ret, is_input=True))

    def _add_leaf(self, t: Terminal) -> None:
        self._register(t)
        self._terms.setdefault(t.ret, []).append(t)

    def primitives(self, ret: type) -> list[Primitive]:
        """Return the primitives returning ``ret``.

        Parameters
        ----------
        ret : type
            A type.

        Returns
        -------
        list of Primitive
            In the order added.

        Examples
        --------
        >>> [p.name for p in motif_primitives(Key("C major")).primitives(int)]
        ['add', 'negate']
        """
        return list(self._prims.get(ret, []))

    def terminals(self, ret: type) -> list[Terminal]:
        """Return the terminals of type ``ret``.

        Parameters
        ----------
        ret : type
            A type.

        Returns
        -------
        list of Terminal
            In the order added.

        Examples
        --------
        >>> [t.name for t in motif_primitives(Key("C major")).terminals(Voice)]
        ['motif']
        """
        return list(self._terms.get(ret, []))

    def parse(self, text: str) -> Tree:
        """Read a tree written as nested calls, such as ``concat(motif, retrograde(motif))``.

        Parameters
        ----------
        text : str
            The expression; names are those of the set's nodes.

        Returns
        -------
        Tree
            The tree.

        Raises
        ------
        ValueError
            For an unknown name, a wrong number of arguments, or a type mismatch.

        Examples
        --------
        >>> str(motif_primitives(Key("C major")).parse(" augment( motif , x2 ) "))
        'augment(motif, x2)'
        """
        tree, rest = self._parse("".join(text.split()))
        if rest:
            msg = f"unexpected text {rest!r}"
            raise ValueError(msg)
        return tree

    def _parse(self, s: str) -> tuple[Tree, str]:
        k = 0
        while k < len(s) and s[k] not in "(),":
            k += 1
        name, rest = s[:k], s[k:]
        node = self._names.get(name)
        if node is None:
            msg = f"unknown name {name!r}"
            raise ValueError(msg)
        if isinstance(node, Terminal):
            return Tree(node), rest
        if not rest.startswith("("):
            msg = f"{name} needs arguments"
            raise ValueError(msg)
        rest = rest[1:]
        kids = []
        while True:
            child, rest = self._parse(rest)
            kids.append(child)
            if rest.startswith(","):
                rest = rest[1:]
                continue
            if rest.startswith(")"):
                rest = rest[1:]
                break
            msg = f"expected ',' or ')' in {s!r}"
            raise ValueError(msg)
        if tuple(c.ret for c in kids) != node.args:
            msg = f"{name} takes {[t.__name__ for t in node.args]}"
            raise ValueError(msg)
        return Tree(node, tuple(kids)), rest

    def generate(self, ret: type, rng: random.Random, depth: int, *, full: bool = False) -> Tree:
        """Return a random tree of a type, no deeper than ``depth``.

        Parameters
        ----------
        ret : type
            The tree's type.
        rng : random.Random
            The random source.
        depth : int
            The largest depth (1 is a single terminal).
        full : bool, default False
            Grow every branch to ``depth`` where the types allow ("full"); otherwise
            choose among primitives and terminals at each node ("grow").

        Returns
        -------
        Tree
            A well-typed tree.

        Raises
        ------
        ValueError
            If no tree of that type fits in ``depth``.

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> t = pset.generate(Voice, random.Random(1), 3)
        >>> t.ret is Voice and t.depth <= 3
        True
        """
        prims = [p for p in self.primitives(ret) if depth > 1 and self._fits(p, depth - 1)]
        terms = self.terminals(ret)
        if not prims and not terms:
            msg = f"no tree of type {ret.__name__} fits in depth {depth}"
            raise ValueError(msg)
        use_prim = bool(prims) and (
            not terms or full or rng.random() < len(prims) / (len(prims) + len(terms))
        )
        if not use_prim:
            return Tree(rng.choice(terms))
        p = rng.choice(prims)
        return Tree(p, tuple(self.generate(t, rng, depth - 1, full=full) for t in p.args))

    def _fits(self, p: Primitive, depth: int) -> bool:
        return all(self._minimum(t) <= depth for t in p.args)

    def _minimum(self, ret: type, seen: frozenset[type] = frozenset()) -> float:
        """Return the smallest depth of a tree of type ``ret``."""
        if self._terms.get(ret):
            return 1
        if ret in seen:
            return math.inf
        best = math.inf
        for p in self._prims.get(ret, []):
            best = min(best, 1 + max((self._minimum(t, seen | {ret}) for t in p.args), default=0))
        return best


# ---------------------------------------------------------------- the motif set


def motif_primitives(
    key: Key,
    *,
    steps: Sequence[int] = (-4, -3, -2, -1, 1, 2, 3, 4),
    factors: Sequence[Fraction] = (Fraction(1, 2), Fraction(2)),
    input_name: str = "motif",
) -> PrimitiveSet:
    """Return a primitive set for developing a motif in a key.

    Voice primitives: ``concat`` (one after the other), ``shift`` (diatonic transposition
    by scale steps), ``invert`` (diatonic inversion around the first note), ``retrograde``,
    ``augment`` (durations times a factor), ``head`` and ``tail`` (first and second half of
    the events). Step primitives: ``add`` and ``negate``. Terminals: the motif (an input),
    the given step counts and duration factors (named ``x2``, ``x1/2``, ...).

    Parameters
    ----------
    key : Key
        The key for diatonic transposition and inversion.
    steps : sequence of int, default (-4, -3, -2, -1, 1, 2, 3, 4)
        Step-count terminals.
    factors : sequence of Fraction, default (1/2, 2)
        Duration-factor terminals.
    input_name : str, default "motif"
        The name of the motif input.

    Returns
    -------
    PrimitiveSet
        A set whose programs return a :class:`~musicai.score.Voice`.

    Examples
    --------
    >>> pset = motif_primitives(Key("G major"))
    >>> m = Voice("G4q A4q B4h")
    >>> str(pset.parse("concat(invert(motif), augment(tail(motif), x1/2))").evaluate(motif=m))
    'G4q F#4q E4h A4e B4q'
    """

    def concat(a: Voice, b: Voice) -> Voice:
        return a + b

    def shift(v: Voice, n: int) -> Voice:
        return v.transpose_diatonic(n, key)

    def invert(v: Voice) -> Voice:
        ps = v.pitches
        return v.invert_diatonic(ps[0], key) if ps else v

    def retrograde(v: Voice) -> Voice:
        return v.retrograde()

    def augment(v: Voice, k: Fraction) -> Voice:
        return v * k

    def head(v: Voice) -> Voice:
        return v[: max(1, len(v) // 2)]

    def tail(v: Voice) -> Voice:
        return v[len(v) // 2 :] if len(v) > 1 else v

    def add(a: int, b: int) -> int:
        return a + b

    def negate(a: int) -> int:
        return -a

    pset = PrimitiveSet(Voice)
    for f in (concat, shift, invert, retrograde, augment, head, tail, add, negate):
        pset.add_function(f)
    pset.add_input(input_name, Voice)
    for n in steps:
        pset.add_terminal(int(n), int)
    for k in factors:
        pset.add_terminal(Fraction(k), Fraction, name=f"x{Fraction(k)}")
    return pset


# ---------------------------------------------------------------- the GP loop


@dataclass(frozen=True)
class GPConfig:
    """Settings of :class:`GeneticProgramming`.

    Parameters
    ----------
    population : int
        Trees per generation.
    generations : int
        Generations to run.
    tournament : int
        Tournament size.
    crossover_rate : float
        Probability that a child comes from subtree crossover (otherwise mutation).
    elitism : int
        Best trees copied unchanged.
    init_depth : tuple of int
        Depth range of the first generation (ramped half-and-half): two integers with
        ``1 <= low <= high`` and ``low <= max_depth``. Depths above ``max_depth`` are
        clipped to it.
    max_depth : int
        Children deeper than this are replaced by their first parent.

    Examples
    --------
    >>> GPConfig().max_depth
    7
    """

    population: int = 200
    generations: int = 50
    tournament: int = 5
    crossover_rate: float = 0.8
    elitism: int = 2
    init_depth: tuple[int, int] = (2, 5)
    max_depth: int = 7

    def __post_init__(self) -> None:
        _at_least(self, population=1, tournament=1, generations=0, elitism=0, max_depth=1)
        _unit_rate(self, "crossover_rate")
        depths = tuple(self.init_depth)
        if (
            len(depths) != 2
            or not all(is_int(d) for d in depths)
            or not 1 <= depths[0] <= depths[1]
            or depths[0] > self.max_depth
        ):
            msg = (
                "init_depth must be two integers (low, high) with "
                f"1 <= low <= high and low <= max_depth, got {self.init_depth}"
            )
            raise ValueError(msg)


# What a tree or a fitness function may raise on a bad tree: it then scores ``-inf``.
_FAILURES = (ValueError, TypeError, ArithmeticError, LookupError)


@dataclass(frozen=True)
class GPResult:
    """The outcome of a GP run.

    Parameters
    ----------
    best : Tree
        The fittest tree.
    value : object
        Its value (``None`` if even the best tree fails to evaluate).
    fitness : float
        Its fitness.
    history : tuple of float
        The best fitness of each generation (the first generation first).
    evaluations : int
        Distinct trees evaluated by the :class:`GeneticProgramming` object so far (the count
        carries over when ``run`` is called again).

    Examples
    --------
    >>> t = Tree(Terminal("x", int, 1))
    >>> GPResult(t, 1, 0.5, (0.5,), 1).value
    1
    """

    best: Tree
    value: Any
    fitness: float
    history: tuple[float, ...]
    evaluations: int


class GeneticProgramming:
    """A strongly typed GP: tournament selection, subtree crossover and mutation.

    Fitness is computed from a tree's value (``fitness(tree.evaluate(**inputs))``); a tree
    whose evaluation raises an error gets ``-inf``. Mutation replaces a random subtree by a
    new random tree of the same type (subtree mutation) or a node by another node of the
    same signature (point mutation), with equal probability.

    Parameters
    ----------
    pset : PrimitiveSet
        The primitives.
    fitness : callable
        ``fitness(value) -> float``, larger is better.
    inputs : mapping of str to object
        The input values.
    config : GPConfig, optional
        Settings.
    seed : int, optional
        Seeds the run.

    Examples
    --------
    >>> pset = motif_primitives(Key("C major"))
    >>> target = 2  # whole notes
    >>> gp = GeneticProgramming(pset, lambda v: -abs(float(v.duration) - target),
    ...                         {"motif": Voice("C4q D4q E4h")},
    ...                         GPConfig(population=30, generations=10), seed=0)
    >>> result = gp.run()
    >>> result.fitness == 0
    True
    """

    def __init__(
        self,
        pset: PrimitiveSet,
        fitness: Callable[[Any], float],
        inputs: Mapping[str, Any],
        config: GPConfig | None = None,
        *,
        seed: int | None = None,
    ) -> None:
        self.pset = pset
        self.fitness = fitness
        self.inputs = dict(inputs)
        missing = [
            n.name
            for n in pset._names.values()
            if isinstance(n, Terminal) and n.is_input and n.name not in self.inputs
        ]
        if missing:
            msg = f"inputs has no value for {', '.join(map(repr, missing))}"
            raise ValueError(msg)
        self.config = config or GPConfig()
        self.rng = random.Random(seed)
        self._cache: dict[Tree, float] = {}

    def evaluate(self, tree: Tree) -> float:
        """Return a tree's fitness (cached; ``-inf`` if it fails to evaluate or is NaN).

        Parameters
        ----------
        tree : Tree
            The tree.

        Returns
        -------
        float
            The fitness.

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> gp = GeneticProgramming(pset, lambda v: float(len(v)), {"motif": Voice("C4q D4q")})
        >>> gp.evaluate(pset.parse("concat(motif, motif)"))
        4.0
        """
        try:
            f = self._cache.get(tree)
        except TypeError:  # an unhashable terminal value: score it without the cache
            return self._score(tree)
        if f is None:
            f = self._cache[tree] = self._score(tree)
        return f

    def _score(self, tree: Tree) -> float:
        try:
            f = float(self.fitness(tree.evaluate(**self.inputs)))
        except _FAILURES:
            return -math.inf
        return -math.inf if math.isnan(f) else f

    def _initial(self, k: int) -> Tree:
        lo, hi = self.config.init_depth
        depth = min(lo + k % (hi - lo + 1), self.config.max_depth)
        return self.pset.generate(self.pset.ret, self.rng, depth, full=k % 2 == 0)

    def mutate(self, tree: Tree) -> Tree:
        """Return a mutated copy of a tree (subtree or point mutation).

        Parameters
        ----------
        tree : Tree
            The parent.

        Returns
        -------
        Tree
            A well-typed child.

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> gp = GeneticProgramming(pset, len, {"motif": Voice("C4q")}, seed=2)
        >>> gp.mutate(pset.parse("shift(motif, 2)")).ret is Voice
        True
        """
        path, sub = self.rng.choice(tree.nodes())
        if self.rng.random() < 0.5:
            depth = max(1, self.config.max_depth - len(path))
            # At most 3 deep, unless the smallest tree of this type is deeper.
            limit = max(min(depth, 3), self.pset._minimum(sub.ret))
            if limit == math.inf:  # pragma: no cover - ``sub`` itself has this type
                return tree
            new = self.pset.generate(sub.ret, self.rng, int(limit))
            return tree.replace(path, new)
        node = sub.node
        if isinstance(node, Terminal):
            options: list[Node] = [t for t in self.pset.terminals(node.ret) if t != node]
        else:
            options = [
                p for p in self.pset.primitives(node.ret) if p.args == node.args and p != node
            ]
        if not options:
            return tree
        return tree.replace(path, Tree(self.rng.choice(options), sub.children))

    def crossover(self, a: Tree, b: Tree) -> Tree:
        """Return ``a`` with one subtree replaced by a subtree of ``b`` of the same type.

        Parameters
        ----------
        a, b : Tree
            The parents.

        Returns
        -------
        Tree
            The child (``a`` itself if no types match or the child would be deeper than
            ``max_depth``).

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> gp = GeneticProgramming(pset, len, {"motif": Voice("C4q")}, seed=0)
        >>> a, b = pset.parse("retrograde(motif)"), pset.parse("shift(motif, 3)")
        >>> str(gp.crossover(a, b)) in {"retrograde(motif)", "shift(motif, 3)",
        ...                              "retrograde(shift(motif, 3))"}
        True
        """
        donors: dict[type, list[Tree]] = {}
        for _, t in b.nodes():
            donors.setdefault(t.ret, []).append(t)
        sites = [(p, t) for p, t in a.nodes() if t.ret in donors]
        if not sites:
            return a
        path, sub = self.rng.choice(sites)
        child = a.replace(path, self.rng.choice(donors[sub.ret]))
        return child if child.depth <= self.config.max_depth else a

    def _select(self, pop: Sequence[tuple[float, Tree]]) -> Tree:
        k = min(self.config.tournament, len(pop))
        return max(self.rng.sample(list(pop), k), key=lambda x: x[0])[1]

    def run(self) -> GPResult:
        """Run the GP.

        Returns
        -------
        GPResult
            The best tree and the run's history.

        Examples
        --------
        >>> pset = motif_primitives(Key("C major"))
        >>> gp = GeneticProgramming(pset, lambda v: float(len(v)), {"motif": Voice("C4q")},
        ...                         GPConfig(population=10, generations=3, max_depth=4), seed=0)
        >>> r = gp.run()
        >>> len(r.history), r.best.depth <= 4
        (4, True)
        """
        cfg = self.config
        trees = [self._initial(k) for k in range(cfg.population)]
        pop = sorted(((self.evaluate(t), t) for t in trees), key=lambda x: -x[0])
        history = [pop[0][0]]
        for _ in range(cfg.generations):
            nxt = [t for _, t in pop[: cfg.elitism]]
            while len(nxt) < cfg.population:
                a = self._select(pop)
                if self.rng.random() < cfg.crossover_rate:
                    child = self.crossover(a, self._select(pop))
                else:
                    child = self.mutate(a)
                nxt.append(child if child.depth <= cfg.max_depth else a)
            pop = sorted(((self.evaluate(t), t) for t in nxt), key=lambda x: -x[0])
            history.append(pop[0][0])
        best_f, best = pop[0]
        try:
            value = best.evaluate(**self.inputs)
        except _FAILURES:
            value = None
        return GPResult(best, value, best_f, tuple(history), len(self._cache))


# ---------------------------------------------------------------- DEAP


def to_deap(pset: PrimitiveSet, name: str = "MAIN") -> Any:
    """Return the set as a ``deap.gp.PrimitiveSetTyped`` (optional extra ``evo``).

    Inputs become DEAP's arguments (``ARG0``, ... renamed to the input names), in the order
    they were added.

    Parameters
    ----------
    pset : PrimitiveSet
        The set.
    name : str, default "MAIN"
        DEAP's name for the set.

    Returns
    -------
    deap.gp.PrimitiveSetTyped
        The typed primitive set.

    Raises
    ------
    ImportError
        If DEAP is not installed.

    Examples
    --------
    >>> dset = to_deap(motif_primitives(Key("C major")))  # doctest: +SKIP
    >>> dset.ret is Voice                                  # doctest: +SKIP
    True
    """
    try:
        from deap import gp  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - depends on the environment
        msg = "DEAP is needed for this; install it with `pip install musicai[evo]`"
        raise ImportError(msg) from exc
    inputs = [t for t in pset._names.values() if isinstance(t, Terminal) and t.is_input]
    dset = gp.PrimitiveSetTyped(name, [t.ret for t in inputs], pset.ret)
    dset.renameArguments(**{f"ARG{k}": t.name for k, t in enumerate(inputs)})
    for prims in pset._prims.values():
        for p in prims:
            dset.addPrimitive(p.func, list(p.args), p.ret, name=p.name)
    for terms in pset._terms.values():
        for t in terms:
            if not t.is_input:
                dset.addTerminal(t.value, t.ret, name=t.name)
    return dset
