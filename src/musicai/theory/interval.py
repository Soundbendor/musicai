"""Spelled intervals: the *vectors* of pitch space.

An :class:`Interval` is a pair of numbers: the **diatonic steps** it spans (a third is 2 steps)
and its exact size in **semitones** (a :class:`~fractions.Fraction`, so quarter tones are
exact). Its quality and number (M3, d5, n3, P12) are derived from that pair, and interval
addition is just componentwise addition, so it is exact and keeps spelling:

>>> from musicai.theory import M3, m3, P5, Interval
>>> M3 + m3 == P5
True
>>> M3 + M3
Interval('A5')
>>> ~M3                        # inversion
Interval('m6')
>>> Interval("n3").semitones   # a neutral third
Fraction(7, 2)
"""

from __future__ import annotations

import enum
import re
from fractions import Fraction

from musicai.theory._immutable import Immutable, Rational, as_fraction, as_int, is_int

__all__ = [
    "A1",
    "A2",
    "A4",
    "A5",
    "A6",
    "M2",
    "M3",
    "M6",
    "M7",
    "M9",
    "M10",
    "M13",
    "P1",
    "P4",
    "P5",
    "P8",
    "P11",
    "P12",
    "P15",
    "Interval",
    "Quality",
    "d2",
    "d3",
    "d4",
    "d5",
    "d7",
    "d8",
    "m2",
    "m3",
    "m6",
    "m7",
    "m9",
    "m10",
    "m13",
    "n2",
    "n3",
    "n6",
    "n7",
]

#: Semitones of the major or perfect simple interval for 0..6 diatonic steps.
_REF = (0, 2, 4, 5, 7, 9, 11)
#: Simple step counts whose intervals are perfect (unison, fourth, fifth).
_PERFECT_STEPS = frozenset({0, 3, 4})
#: (simple steps, semitones) of the perfect and imperfect consonances.
_PERFECT_CONSONANCES = frozenset({(0, Fraction(0)), (4, Fraction(7))})
_CONSONANCES = _PERFECT_CONSONANCES | {
    (2, Fraction(3)),
    (2, Fraction(4)),
    (5, Fraction(8)),
    (5, Fraction(9)),
}


class Quality(enum.Enum):
    """Interval qualities, including quarter-tone qualities.

    Each member's value is its abbreviation. Two attributes give its distance in semitones
    from the reference interval: ``perfect_deviation`` for unisons, fourths, fifths and
    octaves (reference: perfect), and ``imperfect_deviation`` for seconds, thirds, sixths
    and sevenths (reference: major). ``None`` means the quality does not apply to that class
    (there is no major fifth or perfect third).

    The quarter-tone qualities sit halfway between their neighbours: **neutral** (``n``)
    between minor and major, **semi-augmented** (``sA``) and **semi-diminished** (``sd``)
    half a semitone beyond perfect (or beyond major and minor), and **sesqui-augmented**
    (``SA``) and **sesqui-diminished** (``Sd``) half a semitone beyond augmented and
    diminished.

    Attributes
    ----------
    perfect_deviation : Fraction or None
        Semitones from the perfect interval.
    imperfect_deviation : Fraction or None
        Semitones from the major interval.

    Examples
    --------
    >>> Quality.NEUTRAL.imperfect_deviation
    Fraction(-1, 2)
    >>> Quality.DIMINISHED.perfect_deviation, Quality.DIMINISHED.imperfect_deviation
    (Fraction(-1, 1), Fraction(-2, 1))
    >>> Quality("M")
    <Quality.MAJOR: 'M'>
    """

    _value_: str
    perfect_deviation: Fraction | None
    imperfect_deviation: Fraction | None

    TRIPLY_DIMINISHED = ("ddd", -3, -4)
    DOUBLY_DIMINISHED = ("dd", -2, -3)
    SESQUIDIMINISHED = ("Sd", Fraction(-3, 2), Fraction(-5, 2))
    DIMINISHED = ("d", -1, -2)
    SEMIDIMINISHED = ("sd", Fraction(-1, 2), Fraction(-3, 2))
    MINOR = ("m", None, -1)
    NEUTRAL = ("n", None, Fraction(-1, 2))
    PERFECT = ("P", 0, None)
    MAJOR = ("M", None, 0)
    SEMIAUGMENTED = ("sA", Fraction(1, 2), Fraction(1, 2))
    AUGMENTED = ("A", 1, 1)
    SESQUIAUGMENTED = ("SA", Fraction(3, 2), Fraction(3, 2))
    DOUBLY_AUGMENTED = ("AA", 2, 2)
    TRIPLY_AUGMENTED = ("AAA", 3, 3)

    def __new__(  # noqa: D102
        cls, abbreviation: str, perfect: Rational | None, imperfect: Rational | None
    ) -> Quality:
        obj = object.__new__(cls)
        obj._value_ = abbreviation
        obj.perfect_deviation = None if perfect is None else Fraction(perfect)
        obj.imperfect_deviation = None if imperfect is None else Fraction(imperfect)
        return obj

    @property
    def abbreviation(self) -> str:
        """Short name (``"M"``, ``"m"``, ``"P"``, ``"n"``, ``"sA"``, ...)."""
        return self._value_

    @property
    def is_microtonal(self) -> bool:
        """Whether this is a quarter-tone quality."""
        dev = self.perfect_deviation if self.perfect_deviation is not None else 0
        idev = self.imperfect_deviation if self.imperfect_deviation is not None else 0
        return dev.denominator != 1 or idev.denominator != 1


_QUALITY_BY_ABBR = {q.value: q for q in Quality}
_BY_PERFECT = {q.perfect_deviation: q for q in Quality if q.perfect_deviation is not None}
_BY_IMPERFECT = {q.imperfect_deviation: q for q in Quality if q.imperfect_deviation is not None}

_INTERVAL_RE = re.compile(
    r"^(?P<sign>[-+]?)(?P<q>AAA|ddd|AA|dd|SA|sA|Sd|sd|A|d|P|M|m|n)(?P<n>\d+)$"
)


class Interval(Immutable):
    """A spelled interval: diatonic steps plus an exact size in semitones.

    ``Interval`` is the *vector* type of pitch space. ``Pitch + Interval`` is a ``Pitch``,
    ``Pitch - Pitch`` is an ``Interval``, and intervals add, subtract, negate and multiply by
    integers. Spelling is kept: an augmented fourth and a diminished fifth are different
    intervals with the same size.

    Parameters
    ----------
    spec : str or Quality
        A name such as ``"M3"``, ``"-P5"`` (descending), ``"P12"`` or ``"n3"``, or a
        :class:`Quality` when ``number`` is given.
    number : int, optional
        The interval number (3 for a third; negative for descending). Required with a
        :class:`Quality`, not allowed with a name.

    Raises
    ------
    ValueError
        If the name cannot be parsed or the quality does not fit the number (a major fifth).
    TypeError
        If the arguments do not match one of the two forms.

    See Also
    --------
    Interval.from_steps : Build an interval from steps and semitones.
    Pitch : The point type that intervals move.

    Notes
    -----
    Laws (checked by property tests): ``+`` is associative and commutative with identity
    ``P1``, ``i + (-i) == P1``, ``(p + i) - p == i`` for any pitch ``p``, and
    ``~~i == i.simple`` for ascending intervals.

    Direction follows the diatonic steps, and the semitones only for unisons, so a
    diminished unison (one semitone down, no step) is read as a descending augmented
    unison. Inversion (``~``) uses the steps alone, so ``~A8 == d1`` and ``~d1 == A8``.

    Examples
    --------
    >>> Interval("M3")
    Interval('M3')
    >>> Interval(Quality.PERFECT, 5).semitones
    Fraction(7, 1)
    >>> Interval("-m3").steps, Interval("-m3").semitones
    (-2, Fraction(-3, 1))
    >>> Interval("A4").is_enharmonic(Interval("d5"))
    True
    >>> Interval("A4") == Interval("d5")
    False
    """

    __slots__ = ("_semitones", "_steps")
    _steps: int
    _semitones: Fraction

    def __init__(self, spec: str | Quality, number: int | None = None) -> None:
        if isinstance(spec, str) and number is None:
            steps, semis = _parse_interval(spec)
        elif isinstance(spec, Quality) and isinstance(number, int):
            steps, semis = _from_quality(spec, number)
        else:
            msg = "use Interval('M3') or Interval(Quality.MAJOR, 3)"
            raise TypeError(msg)
        self._set("_steps", steps)
        self._set("_semitones", semis)

    @classmethod
    def from_steps(cls, steps: int, semitones: Rational) -> Interval:
        """Build an interval from its diatonic steps and size in semitones.

        Any combination is allowed. Only :attr:`quality` and :attr:`name` fail for intervals
        that have no quality name (such as four times augmented).

        Parameters
        ----------
        steps : int
            Diatonic steps (2 for a third, negative for descending).
        semitones : int or Fraction
            Exact size in semitones.

        Returns
        -------
        Interval
            The interval.

        Examples
        --------
        >>> Interval.from_steps(2, 4)
        Interval('M3')
        >>> Interval.from_steps(4, Fraction(15, 2))
        Interval('sA5')
        """
        obj = cls.__new__(cls)
        obj._set("_steps", as_int(steps, what="steps"))
        obj._set("_semitones", as_fraction(semitones, what="semitones"))
        return obj

    # ---- components
    @property
    def steps(self) -> int:
        """Diatonic steps spanned (0 for a unison, 2 for a third; negative if descending)."""
        return self._steps

    @property
    def semitones(self) -> Fraction:
        """Exact size in semitones (negative if descending)."""
        return self._semitones

    @property
    def cents(self) -> Fraction:
        """Size in cents in 12-tone equal temperament (100 per semitone)."""
        return self._semitones * 100

    @property
    def direction(self) -> int:
        """``1`` ascending, ``-1`` descending, ``0`` for the perfect unison."""
        if self._steps:
            return 1 if self._steps > 0 else -1
        return (self._semitones > 0) - (self._semitones < 0)

    @property
    def is_descending(self) -> bool:
        """Whether the interval goes down."""
        return self.direction < 0

    def _ascending(self) -> tuple[int, Fraction]:
        if self.is_descending:
            return -self._steps, -self._semitones
        return self._steps, self._semitones

    @property
    def number(self) -> int:
        """Generic interval number, always positive (3 for a third, 8 for an octave)."""
        return abs(self._steps) + 1

    @property
    def quality(self) -> Quality:
        """The interval's quality.

        Raises
        ------
        ValueError
            If the interval has no quality name.
        """
        steps, semis = self._ascending()
        simple, octaves = steps % 7, steps // 7
        dev = semis - (_REF[simple] + 12 * octaves)
        table = _BY_PERFECT if simple in _PERFECT_STEPS else _BY_IMPERFECT
        try:
            return table[dev]
        except KeyError:
            msg = f"{self._steps} steps and {self._semitones} semitones have no quality name"
            raise ValueError(msg) from None

    @property
    def name(self) -> str:
        """The interval's name, such as ``"M3"``, ``"-P5"`` or ``"n3"``."""
        sign = "-" if self.is_descending else ""
        return f"{sign}{self.quality.abbreviation}{self.number}"

    @property
    def simple(self) -> Interval:
        """The interval reduced to within an octave (a tenth becomes a third; octaves stay)."""
        steps, semis = self._steps, self._semitones
        sign = -1 if self.is_descending else 1
        while abs(steps) > 7:
            steps -= 7 * sign
            semis -= 12 * sign
        return Interval.from_steps(steps, semis)

    @property
    def is_compound(self) -> bool:
        """Whether the interval is larger than an octave."""
        return abs(self._steps) > 7

    # ---- predicates
    def is_enharmonic(self, other: Interval) -> bool:
        """Return whether two intervals have the same size (A4 and d5, for example).

        Parameters
        ----------
        other : Interval
            The interval to compare with.

        Returns
        -------
        bool
            ``True`` if both span the same number of semitones.

        Examples
        --------
        >>> Interval("A2").is_enharmonic(Interval("m3"))
        True
        """
        return self._semitones == other._semitones

    def is_perfect_consonance(self) -> bool:
        """Return whether this is a unison, fifth or octave (perfect), simple or compound.

        Returns
        -------
        bool
            ``True`` for P1, P5 and P8 and their compounds.

        Examples
        --------
        >>> Interval("P12").is_perfect_consonance()
        True
        >>> Interval("P4").is_perfect_consonance()
        False
        """
        steps, semis = self._ascending()
        return (steps % 7, semis - 12 * (steps // 7)) in _PERFECT_CONSONANCES

    def is_consonant(self, *, perfect_fourth: bool = False) -> bool:
        """Return whether the interval is consonant in common-practice harmony.

        Consonances are the perfect unison, fifth and octave and the major and minor thirds
        and sixths, simple or compound. The perfect fourth is dissonant above the bass in
        common-practice style, so it counts only when ``perfect_fourth=True``.

        Parameters
        ----------
        perfect_fourth : bool, default False
            Whether to count the perfect fourth as consonant.

        Returns
        -------
        bool
            ``True`` for a consonance.

        Examples
        --------
        >>> Interval("m6").is_consonant(), Interval("A4").is_consonant()
        (True, False)
        >>> Interval("P4").is_consonant(perfect_fourth=True)
        True
        """
        steps, semis = self._ascending()
        pair = (steps % 7, semis - 12 * (steps // 7))
        return pair in _CONSONANCES or (perfect_fourth and pair == (3, Fraction(5)))

    # ---- arithmetic
    def __add__(self, other: Interval) -> Interval:
        if isinstance(other, Interval):
            return Interval.from_steps(
                self._steps + other._steps, self._semitones + other._semitones
            )
        return NotImplemented

    def __sub__(self, other: Interval) -> Interval:
        if isinstance(other, Interval):
            return Interval.from_steps(
                self._steps - other._steps, self._semitones - other._semitones
            )
        return NotImplemented

    def __neg__(self) -> Interval:
        return Interval.from_steps(-self._steps, -self._semitones)

    def __pos__(self) -> Interval:
        return self

    def __abs__(self) -> Interval:
        return -self if self.is_descending else self

    def __invert__(self) -> Interval:
        # Inversion reads direction from the diatonic steps alone, so that the augmented
        # octave and the diminished unison invert into each other.
        s = self.simple
        if s._steps < 0:
            return -(~(-s))
        return Interval.from_steps(7 - s._steps, 12 - s._semitones)

    def __mul__(self, other: int) -> Interval:
        if is_int(other):
            return Interval.from_steps(self._steps * other, self._semitones * other)
        return NotImplemented

    def __rmul__(self, other: int) -> Interval:
        return self.__mul__(other)

    # ---- comparison
    def _key(self) -> tuple[Fraction, int]:
        return (self._semitones, self._steps)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Interval):
            return self._key() == other._key()
        return NotImplemented

    def __lt__(self, other: Interval) -> bool:
        if isinstance(other, Interval):
            return self._key() < other._key()
        return NotImplemented

    def __le__(self, other: Interval) -> bool:
        if isinstance(other, Interval):
            return self._key() <= other._key()
        return NotImplemented

    def __gt__(self, other: Interval) -> bool:
        if isinstance(other, Interval):
            return self._key() > other._key()
        return NotImplemented

    def __ge__(self, other: Interval) -> bool:
        if isinstance(other, Interval):
            return self._key() >= other._key()
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Interval, self._steps, self._semitones))

    def __repr__(self) -> str:
        try:
            return f"Interval({self.name!r})"
        except ValueError:
            return f"Interval.from_steps({self._steps}, {self._semitones!r})"

    def __str__(self) -> str:
        try:
            return self.name
        except ValueError:
            return f"({self._steps} steps, {self._semitones} semitones)"

    def __reduce__(self) -> tuple[object, tuple[int, Fraction]]:
        return (Interval.from_steps, (self._steps, self._semitones))


def _from_quality(quality: Quality, number: int) -> tuple[int, Fraction]:
    if number == 0:
        msg = "interval numbers start at 1 (unison)"
        raise ValueError(msg)
    steps = abs(number) - 1
    simple, octaves = steps % 7, steps // 7
    perfect = simple in _PERFECT_STEPS
    dev = quality.perfect_deviation if perfect else quality.imperfect_deviation
    if dev is None:
        kind = "unisons, fourths, fifths and octaves" if perfect else "this interval number"
        msg = f"quality {quality.name.lower()} does not apply to {kind} ({abs(number)})"
        raise ValueError(msg)
    semis = _REF[simple] + 12 * octaves + dev
    return (-steps, -semis) if number < 0 else (steps, semis)


def _parse_interval(text: str) -> tuple[int, Fraction]:
    m = _INTERVAL_RE.match(text.strip())
    if m is None:
        msg = f"cannot parse interval {text!r}"
        raise ValueError(msg)
    n = int(m["n"])
    return _from_quality(_QUALITY_BY_ABBR[m["q"]], -n if m["sign"] == "-" else n)


# --------------------------------------------------------------------------- constants
P1 = Interval("P1")
A1 = Interval("A1")
d2 = Interval("d2")
m2 = Interval("m2")
n2 = Interval("n2")
M2 = Interval("M2")
A2 = Interval("A2")
d3 = Interval("d3")
m3 = Interval("m3")
n3 = Interval("n3")
M3 = Interval("M3")
d4 = Interval("d4")
P4 = Interval("P4")
A4 = Interval("A4")
d5 = Interval("d5")
P5 = Interval("P5")
A5 = Interval("A5")
m6 = Interval("m6")
n6 = Interval("n6")
M6 = Interval("M6")
A6 = Interval("A6")
d7 = Interval("d7")
m7 = Interval("m7")
n7 = Interval("n7")
M7 = Interval("M7")
d8 = Interval("d8")
P8 = Interval("P8")
m9 = Interval("m9")
M9 = Interval("M9")
m10 = Interval("m10")
M10 = Interval("M10")
P11 = Interval("P11")
P12 = Interval("P12")
m13 = Interval("m13")
M13 = Interval("M13")
P15 = Interval("P15")
