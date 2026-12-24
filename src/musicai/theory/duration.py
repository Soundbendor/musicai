"""Exact musical time: durations, offsets and how durations are written.

Time follows MusicAI's point/vector rule:

- :class:`Duration` is a *vector*: how long something lasts.
- :class:`Offset` is a *point*: where something starts on the score timeline.

Both are exact :class:`~fractions.Fraction` values in **whole-note units**, so a quarter note
is ``Duration(1, 4)`` and arithmetic reads like theory:

>>> from musicai.theory import QUARTER, EIGHTH, Duration
>>> QUARTER + EIGHTH == QUARTER.dotted() == Duration(3, 8)
True

A duration's *value* is separate from how it is *written*. :meth:`Duration.spell` returns the
:class:`NotatedValue` objects (note type, dots, tuplet) whose tied sum is the duration:

>>> [str(v) for v in (QUARTER + Duration(1, 16)).spell()]
['q', 's']
"""

from __future__ import annotations

import enum
import re
from fractions import Fraction
from typing import TYPE_CHECKING, ClassVar, overload

from musicai.theory._immutable import Immutable, Rational, as_fraction, as_int, is_exact

if TYPE_CHECKING:
    from musicai.theory.meter import Meter

__all__ = [
    "BREVE",
    "EIGHTH",
    "HALF",
    "LONGA",
    "MAXIMA",
    "QUARTER",
    "SIXTEENTH",
    "SIXTY_FOURTH",
    "THIRTY_SECOND",
    "WHOLE",
    "Duration",
    "NotatedValue",
    "NoteType",
    "Offset",
    "Tuplet",
]


# --------------------------------------------------------------------------- NoteType
class NoteType(enum.Enum):
    """The written note values, from maxima to 1024th.

    Each member's value is its exact length in whole notes.

    Attributes
    ----------
    musicxml : str
        The MusicXML ``<type>`` name (``"quarter"``, ``"16th"``, ``"breve"``, ...).
    abbreviation : str
        Short name used by :meth:`Duration.parse` and ``str(NotatedValue)``.

    Examples
    --------
    >>> NoteType.QUARTER.value
    Fraction(1, 4)
    >>> NoteType.QUARTER.duration
    Duration(1, 4)
    >>> NoteType.from_musicxml("16th")
    <NoteType.SIXTEENTH: Fraction(1, 16)>
    """

    _value_: Fraction
    musicxml: str
    abbreviation: str

    MAXIMA = (8, "maxima", "mx")
    LONGA = (4, "long", "l")
    BREVE = (2, "breve", "b")
    WHOLE = (1, "whole", "w")
    HALF = (Fraction(1, 2), "half", "h")
    QUARTER = (Fraction(1, 4), "quarter", "q")
    EIGHTH = (Fraction(1, 8), "eighth", "e")
    SIXTEENTH = (Fraction(1, 16), "16th", "s")
    THIRTY_SECOND = (Fraction(1, 32), "32nd", "t")
    SIXTY_FOURTH = (Fraction(1, 64), "64th", "64th")
    HUNDRED_TWENTY_EIGHTH = (Fraction(1, 128), "128th", "128th")
    TWO_HUNDRED_FIFTY_SIXTH = (Fraction(1, 256), "256th", "256th")
    FIVE_HUNDRED_TWELFTH = (Fraction(1, 512), "512th", "512th")
    THOUSAND_TWENTY_FOURTH = (Fraction(1, 1024), "1024th", "1024th")

    def __new__(cls, whole_notes: Rational, musicxml: str, abbreviation: str) -> NoteType:  # noqa: D102
        obj = object.__new__(cls)
        obj._value_ = Fraction(whole_notes)
        obj.musicxml = musicxml
        obj.abbreviation = abbreviation
        return obj

    def __repr__(self) -> str:
        return f"<NoteType.{self.name}: {self._value_!r}>"

    @property
    def duration(self) -> Duration:
        """The undotted, untupleted length of this note type."""
        return Duration(self._value_)

    @classmethod
    def from_musicxml(cls, name: str) -> NoteType:
        """Look up a note type by its MusicXML ``<type>`` name.

        Parameters
        ----------
        name : str
            For example ``"quarter"`` or ``"32nd"``.

        Returns
        -------
        NoteType
            The matching member.

        Raises
        ------
        ValueError
            If ``name`` is not a MusicXML note type.

        Examples
        --------
        >>> NoteType.from_musicxml("breve")
        <NoteType.BREVE: Fraction(2, 1)>
        """
        try:
            return _NOTETYPE_BY_TOKEN[name]
        except KeyError:
            msg = f"unknown note type {name!r}"
            raise ValueError(msg) from None


_NOTETYPE_BY_TOKEN: dict[str, NoteType] = {}
for _t in NoteType:
    _NOTETYPE_BY_TOKEN[_t.musicxml] = _t
    _NOTETYPE_BY_TOKEN[_t.abbreviation] = _t


# --------------------------------------------------------------------------- Tuplet
class Tuplet(Immutable):
    """A tuplet ratio: ``actual`` notes in the time of ``normal``.

    Parameters
    ----------
    actual : int
        Number of notes played (the 3 in a triplet).
    normal : int
        Number of notes whose time they take (the 2 in a triplet).

    Raises
    ------
    ValueError
        If either number is not positive.

    Examples
    --------
    >>> Tuplet(3, 2).ratio
    Fraction(2, 3)
    >>> str(Tuplet.TRIPLET)
    '3:2'
    """

    __slots__ = ("_actual", "_normal")
    _actual: int
    _normal: int

    TRIPLET: ClassVar[Tuplet]
    DUPLET: ClassVar[Tuplet]
    QUINTUPLET: ClassVar[Tuplet]
    SEXTUPLET: ClassVar[Tuplet]
    SEPTUPLET: ClassVar[Tuplet]

    def __init__(self, actual: int, normal: int) -> None:
        as_int(actual, what="actual")
        as_int(normal, what="normal")
        if actual <= 0 or normal <= 0:
            msg = f"tuplet numbers must be positive, got {actual}:{normal}"
            raise ValueError(msg)
        self._set("_actual", actual)
        self._set("_normal", normal)

    @property
    def actual(self) -> int:
        """Number of notes played."""
        return self._actual

    @property
    def normal(self) -> int:
        """Number of notes whose time they take."""
        return self._normal

    @property
    def ratio(self) -> Fraction:
        """Factor applied to each note's length: ``normal / actual``."""
        return Fraction(self._normal, self._actual)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Tuplet):
            return NotImplemented
        return (self._actual, self._normal) == (other._actual, other._normal)

    def __hash__(self) -> int:
        return hash((Tuplet, self._actual, self._normal))

    def __repr__(self) -> str:
        return f"Tuplet({self._actual}, {self._normal})"

    def __str__(self) -> str:
        return f"{self._actual}:{self._normal}"

    def __reduce__(self) -> tuple[type[Tuplet], tuple[int, int]]:
        return (Tuplet, (self._actual, self._normal))


Tuplet.TRIPLET = Tuplet(3, 2)
Tuplet.DUPLET = Tuplet(2, 3)
Tuplet.QUINTUPLET = Tuplet(5, 4)
Tuplet.SEXTUPLET = Tuplet(6, 4)
Tuplet.SEPTUPLET = Tuplet(7, 4)


# --------------------------------------------------------------------------- NotatedValue
class NotatedValue(Immutable):
    """How one written note looks: a note type, dots and an optional tuplet.

    Parameters
    ----------
    note_type : NoteType
        The written note value.
    dots : int, default 0
        Number of augmentation dots (0 to 4).
    tuplet : Tuplet, optional
        The tuplet the note belongs to.

    Raises
    ------
    ValueError
        If ``dots`` is outside 0 to 4.

    Examples
    --------
    >>> v = NotatedValue(NoteType.QUARTER, dots=1)
    >>> v.duration
    Duration(3, 8)
    >>> str(NotatedValue(NoteType.EIGHTH, tuplet=Tuplet.TRIPLET))
    'e(3:2)'
    """

    __slots__ = ("_dots", "_note_type", "_tuplet")
    _note_type: NoteType
    _dots: int
    _tuplet: Tuplet | None

    MAX_DOTS: ClassVar[int] = 4

    def __init__(self, note_type: NoteType, dots: int = 0, tuplet: Tuplet | None = None) -> None:
        as_int(dots, what="dots")
        if not 0 <= dots <= self.MAX_DOTS:
            msg = f"dots must be between 0 and {self.MAX_DOTS}, got {dots}"
            raise ValueError(msg)
        self._set("_note_type", note_type)
        self._set("_dots", dots)
        self._set("_tuplet", tuplet)

    @property
    def note_type(self) -> NoteType:
        """The written note value."""
        return self._note_type

    @property
    def dots(self) -> int:
        """Number of augmentation dots."""
        return self._dots

    @property
    def tuplet(self) -> Tuplet | None:
        """The tuplet, or ``None``."""
        return self._tuplet

    @property
    def duration(self) -> Duration:
        """The exact length of this written note."""
        d = self._note_type.duration.dotted(self._dots)
        return d * self._tuplet.ratio if self._tuplet is not None else d

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, NotatedValue):
            return NotImplemented
        return (self._note_type, self._dots, self._tuplet) == (
            other._note_type,
            other._dots,
            other._tuplet,
        )

    def __hash__(self) -> int:
        return hash((NotatedValue, self._note_type, self._dots, self._tuplet))

    def __repr__(self) -> str:
        args = [f"NoteType.{self._note_type.name}"]
        if self._dots:
            args.append(f"dots={self._dots}")
        if self._tuplet is not None:
            args.append(f"tuplet={self._tuplet!r}")
        return f"NotatedValue({', '.join(args)})"

    def __str__(self) -> str:
        s = self._note_type.abbreviation + "." * self._dots
        return s + f"({self._tuplet})" if self._tuplet is not None else s

    def __reduce__(
        self,
    ) -> tuple[type[NotatedValue], tuple[NoteType, int, Tuplet | None]]:
        return (NotatedValue, (self._note_type, self._dots, self._tuplet))


# --------------------------------------------------------------------------- Duration
_FRACTION_RE = re.compile(r"^-?[0-9]+(?:/[0-9]+)?$")
_VALUE_RE = re.compile(r"^(?P<type>[a-z0-9]+?)(?P<dots>\.*)(?:\((?P<a>[0-9]+):(?P<n>[0-9]+)\))?$")


class Duration(Immutable):
    """A length of musical time: an exact rational number of whole notes.

    ``Duration`` is a *vector* in MusicAI's point/vector algebra. Durations add and subtract,
    scale by exact numbers, and divide into ratios. Adding a duration to an :class:`Offset`
    moves the offset. Floats are rejected so that triplets and other tuplets stay exact.

    Parameters
    ----------
    numerator : int, Fraction or Duration, default 0
        The length in whole notes, or the numerator of that length.
    denominator : int, default 1
        The denominator of the length.

    Raises
    ------
    TypeError
        If an argument is a float or another inexact type.

    See Also
    --------
    Offset : A position on the timeline.
    NotatedValue : How a duration is written.

    Notes
    -----
    Algebraic laws (checked by property tests): ``+`` is associative and commutative with
    identity ``Duration(0)``, every duration has an inverse ``-d``, scalar multiplication
    distributes over ``+``, and ``(a // b) * b + a % b == a``.

    Examples
    --------
    >>> from musicai.theory import Duration, QUARTER, EIGHTH, HALF
    >>> Duration(3, 8)
    Duration(3, 8)
    >>> QUARTER + EIGHTH
    Duration(3, 8)
    >>> HALF / QUARTER
    Fraction(2, 1)
    >>> QUARTER * Fraction(2, 3)       # a triplet quarter
    Duration(1, 6)
    >>> sum([QUARTER, QUARTER, HALF])
    Duration(1, 1)
    """

    __slots__ = ("_value",)
    _value: Fraction

    def __init__(self, numerator: Rational | Duration = 0, denominator: Rational = 1) -> None:
        if isinstance(numerator, Duration):
            numerator = numerator._value
        self._set("_value", as_fraction(numerator, denominator, what="Duration"))

    # ---- constructors
    @classmethod
    def parse(cls, text: str) -> Duration:
        """Parse a duration from text.

        Accepted forms are a fraction of a whole note (``"3/8"``), a written value with
        optional dots and tuplet (``"q."``, ``"e(3:2)"``, ``"quarter"``, ``"16th"``), or
        several of these tied with ``+`` (``"q+s"``).

        Parameters
        ----------
        text : str
            The text to parse.

        Returns
        -------
        Duration
            The parsed duration.

        Raises
        ------
        ValueError
            If the text is not a valid duration.

        Examples
        --------
        >>> Duration.parse("q.")
        Duration(3, 8)
        >>> Duration.parse("e(3:2)")
        Duration(1, 12)
        >>> Duration.parse("h+e")
        Duration(5, 8)
        >>> Duration.parse("3/8")
        Duration(3, 8)
        """
        total = Duration(0)
        for raw in text.split("+"):
            part = raw.strip()
            if _FRACTION_RE.match(part):
                try:
                    total += Duration(Fraction(part))
                except ZeroDivisionError:
                    msg = f"cannot parse duration {part!r}: zero denominator"
                    raise ValueError(msg) from None
                continue
            m = _VALUE_RE.match(part)
            if m is None or m["type"] not in _NOTETYPE_BY_TOKEN:
                msg = f"cannot parse duration {text!r}"
                raise ValueError(msg)
            tup = Tuplet(int(m["a"]), int(m["n"])) if m["a"] else None
            total += NotatedValue(_NOTETYPE_BY_TOKEN[m["type"]], len(m["dots"]), tup).duration
        return total

    @classmethod
    def from_quarter_length(cls, quarter_length: Rational) -> Duration:
        """Create a duration from a length in quarter notes (music21's unit).

        Parameters
        ----------
        quarter_length : int or Fraction
            Length in quarter notes.

        Returns
        -------
        Duration
            The same length in whole-note units.

        Examples
        --------
        >>> Duration.from_quarter_length(Fraction(3, 2))
        Duration(3, 8)
        """
        return cls(as_fraction(quarter_length, what="quarter_length") / 4)

    # ---- properties
    @property
    def value(self) -> Fraction:
        """The length in whole notes, as an exact fraction."""
        return self._value

    @property
    def quarter_length(self) -> Fraction:
        """The length in quarter notes (music21's unit)."""
        return self._value * 4

    @property
    def is_dyadic(self) -> bool:
        """Whether the length is writable without tuplets (denominator a power of two)."""
        den = self._value.denominator
        return den & (den - 1) == 0

    # ---- derived durations
    def dotted(self, dots: int = 1) -> Duration:
        """Return this duration with augmentation dots added.

        Each dot adds half of the previous added value, so ``n`` dots multiply the length by
        ``2 - 1/2**n``.

        Parameters
        ----------
        dots : int, default 1
            Number of dots (non-negative).

        Returns
        -------
        Duration
            The dotted length.

        Raises
        ------
        ValueError
            If ``dots`` is negative.

        Examples
        --------
        >>> QUARTER.dotted()
        Duration(3, 8)
        >>> QUARTER.dotted(2)
        Duration(7, 16)
        """
        if dots < 0:
            msg = f"dots must be non-negative, got {dots}"
            raise ValueError(msg)
        return Duration(self._value * (2 - Fraction(1, 2**dots)))

    def tuplet(self, actual: int | Tuplet, normal: int | None = None) -> Duration:
        """Return the length of this value inside a tuplet.

        Parameters
        ----------
        actual : int or Tuplet
            A :class:`Tuplet`, or the number of notes played.
        normal : int, optional
            The number of notes whose time they take. Required when ``actual`` is an int.

        Returns
        -------
        Duration
            ``self * normal / actual``.

        Examples
        --------
        >>> EIGHTH.tuplet(3, 2)
        Duration(1, 12)
        >>> EIGHTH.tuplet(Tuplet.QUINTUPLET)
        Duration(1, 10)
        """
        if isinstance(actual, Tuplet):
            t = actual
        elif normal is None:
            msg = "normal is required when actual is an int"
            raise TypeError(msg)
        else:
            t = Tuplet(actual, normal)
        return Duration(self._value * t.ratio)

    def spell(
        self,
        *,
        max_dots: int = 2,
        meter: Meter | None = None,
        offset: Duration | None = None,
    ) -> tuple[NotatedValue, ...]:
        """Write this duration as a tied sequence of note values.

        Without a meter, the duration is written from its binary digits: each run of
        consecutive note values becomes one dotted note (up to ``max_dots`` dots), so
        7/16 is a double-dotted quarter and 5/16 a quarter tied to a sixteenth. Lengths
        beyond a maxima use repeated maximas.

        A duration that needs a tuplet (its denominator is not a power of two) uses the
        standard ratio ``actual:normal``, where ``actual`` is the odd part of the denominator
        and ``normal`` is the largest power of two below it (3:2, 5:4, 7:4, 9:8, ...).

        With a ``meter`` and the ``offset`` where the note starts within its bar, the note is
        also split at the bar line and at the meter's main group boundaries (the half bar in
        4/4, each dotted-quarter beat in 6/8), and each piece starts with the largest value
        aligned to its position. See :meth:`musicai.theory.Meter.spell`.

        Parameters
        ----------
        max_dots : int, default 2
            Maximum dots on any one value.
        meter : Meter, optional
            The meter, for meter-aware spelling.
        offset : Duration, optional
            Start position within the bar. Required with ``meter``.

        Returns
        -------
        tuple of NotatedValue
            Values whose durations sum to this duration, in order, to be tied together.

        Raises
        ------
        ValueError
            If the duration is not positive or is shorter than any writable value.

        Examples
        --------
        >>> [str(v) for v in Duration(3, 8).spell()]
        ['q.']
        >>> [str(v) for v in Duration(5, 16).spell()]
        ['q', 's']
        >>> [str(v) for v in Duration(1, 12).spell()]
        ['e(3:2)']
        >>> [str(v) for v in Duration(7, 16).spell(max_dots=1)]
        ['q.', 's']
        """
        _check_max_dots(max_dots)
        if meter is not None:
            if offset is None:
                msg = "offset (position within the bar) is required with meter"
                raise TypeError(msg)
            return meter.spell(self, offset, max_dots=max_dots)
        return _spell_free(self._value, max_dots)

    # ---- arithmetic
    def __add__(self, other: Duration) -> Duration:
        if isinstance(other, Duration):
            return Duration(self._value + other._value)
        return NotImplemented

    def __radd__(self, other: int) -> Duration:
        # Supports sum(durations), whose start value is the int 0.
        if type(other) is int and other == 0:
            return self
        return NotImplemented

    def __sub__(self, other: Duration) -> Duration:
        if isinstance(other, Duration):
            return Duration(self._value - other._value)
        return NotImplemented

    def __neg__(self) -> Duration:
        return Duration(-self._value)

    def __pos__(self) -> Duration:
        return self

    def __abs__(self) -> Duration:
        return Duration(abs(self._value))

    def __mul__(self, other: Rational) -> Duration:
        if is_exact(other):
            return Duration(self._value * other)
        return NotImplemented

    def __rmul__(self, other: Rational) -> Duration:
        return self.__mul__(other)

    @overload
    def __truediv__(self, other: Duration) -> Fraction: ...
    @overload
    def __truediv__(self, other: Rational) -> Duration: ...
    def __truediv__(self, other: Duration | Rational) -> Fraction | Duration:
        if isinstance(other, Duration):
            return self._value / other._value
        if is_exact(other):
            return Duration(self._value / other)
        return NotImplemented

    def __floordiv__(self, other: Duration) -> int:
        if isinstance(other, Duration):
            return self._value // other._value
        return NotImplemented

    def __mod__(self, other: Duration) -> Duration:
        if isinstance(other, Duration):
            return Duration(self._value % other._value)
        return NotImplemented

    def __divmod__(self, other: Duration) -> tuple[int, Duration]:
        if isinstance(other, Duration):
            q, r = divmod(self._value, other._value)
            return int(q), Duration(r)
        return NotImplemented

    # ---- comparison and hashing
    def __eq__(self, other: object) -> bool:
        if isinstance(other, Duration):
            return self._value == other._value
        return NotImplemented

    def __lt__(self, other: Duration) -> bool:
        if isinstance(other, Duration):
            return self._value < other._value
        return NotImplemented

    def __le__(self, other: Duration) -> bool:
        if isinstance(other, Duration):
            return self._value <= other._value
        return NotImplemented

    def __gt__(self, other: Duration) -> bool:
        if isinstance(other, Duration):
            return self._value > other._value
        return NotImplemented

    def __ge__(self, other: Duration) -> bool:
        if isinstance(other, Duration):
            return self._value >= other._value
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Duration, self._value))

    def __bool__(self) -> bool:
        return self._value != 0

    def __float__(self) -> float:
        return float(self._value)

    def __repr__(self) -> str:
        v = self._value
        return f"Duration({v.numerator}, {v.denominator})"

    def __str__(self) -> str:
        return str(self._value)

    def __reduce__(self) -> tuple[type[Duration], tuple[int, int]]:
        return (Duration, (self._value.numerator, self._value.denominator))


# --------------------------------------------------------------------------- spelling helpers
def _candidates(max_dots: int) -> list[tuple[Fraction, NoteType, int]]:
    out = [(t.value * (2 - Fraction(1, 2**d)), t, d) for t in NoteType for d in range(max_dots + 1)]
    out.sort(key=lambda c: c[0], reverse=True)
    return out


def _tuplet_for(value: Fraction) -> Tuplet | None:
    odd = value.denominator
    while odd % 2 == 0:
        odd //= 2
    if odd == 1:
        return None
    return Tuplet(odd, 1 << (odd.bit_length() - 1))


_SMALLEST = NoteType.THOUSAND_TWENTY_FOURTH.value
_LARGEST = NoteType.MAXIMA.value
_BY_VALUE = {t.value: t for t in NoteType}


def _check_max_dots(max_dots: int) -> None:
    """Raise unless ``max_dots`` is an int a :class:`NotatedValue` can carry."""
    as_int(max_dots, what="max_dots")
    if not 0 <= max_dots <= NotatedValue.MAX_DOTS:
        msg = f"max_dots must be between 0 and {NotatedValue.MAX_DOTS}, got {max_dots}"
        raise ValueError(msg)


def _runs(value: Fraction, max_dots: int, top: Fraction) -> list[NotatedValue]:
    """Spell a dyadic ``value < 2 * top`` from its binary digits, one dotted note per run."""
    out: list[NotatedValue] = []
    run: list[Fraction] = []
    p = top
    rem = value
    while p >= _SMALLEST:
        if rem >= p:
            rem -= p
            run.append(p)
            if len(run) == max_dots + 1:
                out.append(NotatedValue(_BY_VALUE[run[0]], len(run) - 1))
                run = []
        elif run:
            out.append(NotatedValue(_BY_VALUE[run[0]], len(run) - 1))
            run = []
        p /= 2
    if run:
        out.append(NotatedValue(_BY_VALUE[run[0]], len(run) - 1))
    if rem:
        msg = f"duration {value} is too short to write"
        raise ValueError(msg)
    return out


def _spell_free(value: Fraction, max_dots: int) -> tuple[NotatedValue, ...]:
    if value <= 0:
        msg = f"only positive durations can be written, got {value}"
        raise ValueError(msg)
    tup = _tuplet_for(value)
    v = value / tup.ratio if tup is not None else value
    n_max, rest = divmod(v, _LARGEST)
    parts: list[NotatedValue] = []
    if n_max and max_dots and rest >= _LARGEST / 2:
        # Fold the last maxima into a dotted maxima with the leading digits of the rest.
        parts += [NotatedValue(NoteType.MAXIMA)] * (int(n_max) - 1)
        parts += _runs(rest + _LARGEST, max_dots, _LARGEST)
    else:
        parts += [NotatedValue(NoteType.MAXIMA)] * int(n_max)
        if rest:
            parts += _runs(rest, max_dots, _LARGEST / 2)
    if tup is None:
        return tuple(parts)
    return tuple(NotatedValue(p.note_type, p.dots, tup) for p in parts)


# --------------------------------------------------------------------------- Offset
class Offset(Immutable):
    """A position on the score timeline, in whole notes from the start.

    ``Offset`` is a *point* in MusicAI's point/vector algebra. Adding or subtracting a
    :class:`Duration` moves an offset, and subtracting two offsets gives the
    :class:`Duration` between them. Adding two offsets is meaningless and raises
    :class:`TypeError`.

    Parameters
    ----------
    numerator : int, Fraction or Offset, default 0
        The position in whole notes, or its numerator.
    denominator : int, default 1
        The denominator of the position.

    Raises
    ------
    TypeError
        If an argument is a float or another inexact type.

    Notes
    -----
    Laws: ``(o + d) - d == o``, ``(b - a) + a == b`` and ``o + Duration(0) == o``.
    Offsets may be negative (for example inside a pickup bar measured from bar 1).

    Examples
    --------
    >>> from musicai.theory import Offset, QUARTER
    >>> start = Offset(1, 2)
    >>> start + QUARTER
    Offset(3, 4)
    >>> Offset(1) - start
    Duration(1, 2)
    >>> start + start
    Traceback (most recent call last):
    ...
    TypeError: unsupported operand type(s) for +: 'Offset' and 'Offset'
    """

    __slots__ = ("_value",)
    _value: Fraction

    def __init__(self, numerator: Rational | Offset = 0, denominator: Rational = 1) -> None:
        if isinstance(numerator, Offset):
            numerator = numerator._value
        self._set("_value", as_fraction(numerator, denominator, what="Offset"))

    @property
    def value(self) -> Fraction:
        """The position in whole notes from the start, as an exact fraction."""
        return self._value

    @property
    def quarter_length(self) -> Fraction:
        """The position in quarter notes (music21's unit)."""
        return self._value * 4

    def __add__(self, other: Duration) -> Offset:
        if isinstance(other, Duration):
            return Offset(self._value + other.value)
        return NotImplemented

    def __radd__(self, other: Duration) -> Offset:
        if isinstance(other, Duration):
            return Offset(other.value + self._value)
        return NotImplemented

    @overload
    def __sub__(self, other: Offset) -> Duration: ...
    @overload
    def __sub__(self, other: Duration) -> Offset: ...
    def __sub__(self, other: Offset | Duration) -> Duration | Offset:
        if isinstance(other, Offset):
            return Duration(self._value - other._value)
        if isinstance(other, Duration):
            return Offset(self._value - other.value)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Offset):
            return self._value == other._value
        return NotImplemented

    def __lt__(self, other: Offset) -> bool:
        if isinstance(other, Offset):
            return self._value < other._value
        return NotImplemented

    def __le__(self, other: Offset) -> bool:
        if isinstance(other, Offset):
            return self._value <= other._value
        return NotImplemented

    def __gt__(self, other: Offset) -> bool:
        if isinstance(other, Offset):
            return self._value > other._value
        return NotImplemented

    def __ge__(self, other: Offset) -> bool:
        if isinstance(other, Offset):
            return self._value >= other._value
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Offset, self._value))

    def __repr__(self) -> str:
        v = self._value
        return f"Offset({v.numerator}, {v.denominator})"

    def __str__(self) -> str:
        return f"@{self._value}"

    def __reduce__(self) -> tuple[type[Offset], tuple[int, int]]:
        return (Offset, (self._value.numerator, self._value.denominator))


# --------------------------------------------------------------------------- constants
MAXIMA = NoteType.MAXIMA.duration
LONGA = NoteType.LONGA.duration
BREVE = NoteType.BREVE.duration
WHOLE = NoteType.WHOLE.duration
HALF = NoteType.HALF.duration
QUARTER = NoteType.QUARTER.duration
EIGHTH = NoteType.EIGHTH.duration
SIXTEENTH = NoteType.SIXTEENTH.duration
THIRTY_SECOND = NoteType.THIRTY_SECOND.duration
SIXTY_FOURTH = NoteType.SIXTY_FOURTH.duration
