"""Twelve-tone pitch classes and pitch-class sets (post-tonal set theory).

Pitch classes are points on a cycle of twelve (C = 0, C♯/D♭ = 1, ..., B = 11), and
:class:`PCInterval` is the matching vector. These types are defined for 12-tone equal
temperament only: spelling and quarter tones are dropped, and microtonal pitches raise.

>>> from musicai.theory import PCSet
>>> PCSet([0, 4, 7]).prime_form()
(0, 3, 7)
>>> PCSet([0, 4, 7]).interval_vector
(0, 0, 1, 1, 1, 0)
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from typing import Literal, Protocol, cast, overload

from musicai.theory._immutable import Immutable, Rational, as_fraction, as_int, is_int

__all__ = ["PCInterval", "PCSet", "PitchClass"]

type NormalFormMethod = Literal["rahn", "forte"]

_DIGITS = "0123456789TE"


class PitchClass(Immutable):
    """A 12-tone pitch class (C = 0, ..., B = 11).

    Parameters
    ----------
    value : int
        Any integer; it is reduced mod 12.

    See Also
    --------
    PCInterval : The vector type.
    PCSet : Sets of pitch classes.

    Examples
    --------
    >>> PitchClass(14)
    PitchClass(2)
    >>> PitchClass(11) + PCInterval(3)
    PitchClass(2)
    >>> PitchClass(2) - PitchClass(11)
    PCInterval(3)
    >>> PitchClass(4).invert(), PitchClass(4).multiply(7)
    (PitchClass(8), PitchClass(4))
    """

    __slots__ = ("_n",)
    _n: int

    def __init__(self, value: int) -> None:
        self._set("_n", as_int(value, what="PitchClass value") % 12)

    @classmethod
    def from_semitones(cls, semitones: Rational) -> PitchClass:
        """Return the pitch class of a size in semitones (a MIDI number).

        Parameters
        ----------
        semitones : int or Fraction
            Whole semitones.

        Returns
        -------
        PitchClass
            ``semitones mod 12``.

        Raises
        ------
        ValueError
            If ``semitones`` is not a whole number (a microtonal pitch).

        Examples
        --------
        >>> PitchClass.from_semitones(61)
        PitchClass(1)
        """
        f = as_fraction(semitones, what="semitones")
        if f.denominator != 1:
            msg = f"{f} semitones is microtonal and has no 12-tone pitch class"
            raise ValueError(msg)
        return cls(int(f))

    @property
    def value(self) -> int:
        """The pitch class as an integer 0–11."""
        return self._n

    def transpose(self, n: int) -> PitchClass:
        """Apply :math:`T_n` (transpose by ``n`` semitones).

        Parameters
        ----------
        n : int
            Semitones.

        Returns
        -------
        PitchClass
            ``self + n`` mod 12.

        Examples
        --------
        >>> PitchClass(10).transpose(5)
        PitchClass(3)
        """
        return PitchClass(self._n + n)

    def invert(self, n: int = 0) -> PitchClass:
        """Apply :math:`I_n`: invert around 0, then transpose by ``n`` (``n - self``).

        Parameters
        ----------
        n : int, default 0
            Transposition after inversion.

        Returns
        -------
        PitchClass
            ``n - self`` mod 12.

        Examples
        --------
        >>> PitchClass(3).invert(), PitchClass(3).invert(7)
        (PitchClass(9), PitchClass(4))
        """
        return PitchClass(n - self._n)

    def multiply(self, k: int) -> PitchClass:
        """Apply the multiplicative operation :math:`M_k` (``k * self`` mod 12).

        :math:`M_5` and :math:`M_7` map the chromatic scale to the circle of fourths and
        fifths.

        Parameters
        ----------
        k : int
            The multiplier.

        Returns
        -------
        PitchClass
            ``k * self`` mod 12.

        Examples
        --------
        >>> [PitchClass(i).multiply(7).value for i in range(4)]
        [0, 7, 2, 9]
        """
        return PitchClass(self._n * k)

    def __add__(self, other: PCInterval) -> PitchClass:
        if isinstance(other, PCInterval):
            return PitchClass(self._n + other.value)
        return NotImplemented

    def __radd__(self, other: PCInterval) -> PitchClass:
        return self.__add__(other)

    @overload
    def __sub__(self, other: PitchClass) -> PCInterval: ...
    @overload
    def __sub__(self, other: PCInterval) -> PitchClass: ...
    def __sub__(self, other: PitchClass | PCInterval) -> PCInterval | PitchClass:
        if isinstance(other, PitchClass):
            return PCInterval(self._n - other._n)
        if isinstance(other, PCInterval):
            return PitchClass(self._n - other.value)
        return NotImplemented

    def __index__(self) -> int:
        return self._n

    def __int__(self) -> int:
        return self._n

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PitchClass):
            return self._n == other._n
        return NotImplemented

    def __lt__(self, other: PitchClass) -> bool:
        if isinstance(other, PitchClass):
            return self._n < other._n
        return NotImplemented

    def __le__(self, other: PitchClass) -> bool:
        if isinstance(other, PitchClass):
            return self._n <= other._n
        return NotImplemented

    def __gt__(self, other: PitchClass) -> bool:
        if isinstance(other, PitchClass):
            return self._n > other._n
        return NotImplemented

    def __ge__(self, other: PitchClass) -> bool:
        if isinstance(other, PitchClass):
            return self._n >= other._n
        return NotImplemented

    def __hash__(self) -> int:
        return hash((PitchClass, self._n))

    def __repr__(self) -> str:
        return f"PitchClass({self._n})"

    def __str__(self) -> str:
        return _DIGITS[self._n]

    def __reduce__(self) -> tuple[type[PitchClass], tuple[int]]:
        return (PitchClass, (self._n,))


class PCInterval(Immutable):
    """An ordered pitch-class interval: semitones up, mod 12.

    Parameters
    ----------
    value : int
        Any integer; it is reduced mod 12.

    Examples
    --------
    >>> PCInterval(5) + PCInterval(9)
    PCInterval(2)
    >>> -PCInterval(5)
    PCInterval(7)
    >>> PCInterval(9).interval_class
    3
    """

    __slots__ = ("_n",)
    _n: int

    def __init__(self, value: int) -> None:
        self._set("_n", as_int(value, what="PCInterval value") % 12)

    @property
    def value(self) -> int:
        """The interval as an integer 0–11."""
        return self._n

    @property
    def interval_class(self) -> int:
        """The unordered interval class, 0–6 (an interval and its inversion share one)."""
        return min(self._n, 12 - self._n)

    def __add__(self, other: PCInterval) -> PCInterval:
        if isinstance(other, PCInterval):
            return PCInterval(self._n + other._n)
        return NotImplemented

    def __sub__(self, other: PCInterval) -> PCInterval:
        if isinstance(other, PCInterval):
            return PCInterval(self._n - other._n)
        return NotImplemented

    def __neg__(self) -> PCInterval:
        return PCInterval(-self._n)

    def __invert__(self) -> PCInterval:
        return PCInterval(-self._n)

    def __mul__(self, other: int) -> PCInterval:
        if is_int(other):
            return PCInterval(self._n * other)
        return NotImplemented

    def __rmul__(self, other: int) -> PCInterval:
        return self.__mul__(other)

    def __int__(self) -> int:
        return self._n

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PCInterval):
            return self._n == other._n
        return NotImplemented

    def __hash__(self) -> int:
        return hash((PCInterval, self._n))

    def __repr__(self) -> str:
        return f"PCInterval({self._n})"

    def __reduce__(self) -> tuple[type[PCInterval], tuple[int]]:
        return (PCInterval, (self._n,))


class _HasPitchClass(Protocol):
    @property
    def pitch_class(self) -> PitchClass: ...


def _as_pc(x: int | PitchClass | _HasPitchClass) -> int:
    if isinstance(x, PitchClass):
        return x.value
    if is_int(x):
        return cast("int", x) % 12
    if isinstance(x, (bool, float, str)):
        msg = f"PCSet member must be an int, PitchClass or pitch, not {type(x).__name__} ({x!r})"
        raise TypeError(msg)
    return cast("_HasPitchClass", x).pitch_class.value


def _rotations(pcs: list[int]) -> Iterator[list[int]]:
    for i in range(len(pcs)):
        yield pcs[i:] + [p + 12 for p in pcs[:i]]


def _packing_key(r: Sequence[int], method: NormalFormMethod) -> tuple[int, ...]:
    t = [x - r[0] for x in r]
    name: str = method
    if name == "rahn":
        return tuple(reversed(t[1:]))
    if name == "forte":
        return (t[-1], *t[1:-1])
    msg = f"method must be 'rahn' or 'forte', got {method!r}"
    raise ValueError(msg)


class PCSet(Immutable):
    """An unordered set of pitch classes.

    Parameters
    ----------
    members : iterable, optional
        Integers, :class:`PitchClass` objects, or anything with a ``pitch_class`` (pitches
        and pitch names).

    Notes
    -----
    Normal and prime forms use Rahn's algorithm by default, as in Straus's *Introduction to
    Post-Tonal Theory*: the smallest span, then the smallest interval from the first pitch
    class to the second-to-last, then to the third-to-last, and so on. ``method="forte"``
    breaks span ties from the left instead (first to second, first to third, ...), as in
    Forte's *The Structure of Atonal Music*. The two differ for a handful of set classes
    (5-20 and 6-31 among them).

    Examples
    --------
    >>> from musicai.theory import Pitch
    >>> s = PCSet([Pitch("E4"), Pitch("G4"), Pitch("C5")])
    >>> s
    PCSet({0, 4, 7})
    >>> s.normal_form()
    (PitchClass(0), PitchClass(4), PitchClass(7))
    >>> (s + PCInterval(2)).prime_form() == s.prime_form()
    True
    >>> PCSet([0, 1, 4]) | PCSet([4, 7])
    PCSet({0, 1, 4, 7})
    """

    __slots__ = ("_pcs",)
    _pcs: frozenset[int]

    def __init__(self, members: Iterable[int | PitchClass | _HasPitchClass] = ()) -> None:
        self._set("_pcs", frozenset(_as_pc(m) for m in members))

    @classmethod
    def _of(cls, ints: Iterable[int]) -> PCSet:
        obj = cls.__new__(cls)
        obj._set("_pcs", frozenset(i % 12 for i in ints))
        return obj

    @property
    def values(self) -> tuple[int, ...]:
        """Members as sorted integers."""
        return tuple(sorted(self._pcs))

    def transpose(self, n: int) -> PCSet:
        """Apply :math:`T_n` to every member.

        Parameters
        ----------
        n : int
            Semitones.

        Returns
        -------
        PCSet
            The transposed set.

        Examples
        --------
        >>> PCSet([0, 4, 7]).transpose(5)
        PCSet({0, 5, 9})
        """
        as_int(n, what="n")
        return PCSet._of(p + n for p in self._pcs)

    def invert(self, n: int = 0) -> PCSet:
        """Apply :math:`I_n` to every member.

        Parameters
        ----------
        n : int, default 0
            Transposition after inversion.

        Returns
        -------
        PCSet
            The inverted set.

        Examples
        --------
        >>> PCSet([0, 4, 7]).invert()
        PCSet({0, 5, 8})
        """
        as_int(n, what="n")
        return PCSet._of(n - p for p in self._pcs)

    def multiply(self, k: int) -> PCSet:
        """Apply :math:`M_k` to every member.

        Parameters
        ----------
        k : int
            The multiplier.

        Returns
        -------
        PCSet
            The mapped set.

        Examples
        --------
        >>> PCSet([0, 1, 2]).multiply(7)
        PCSet({0, 2, 7})
        """
        as_int(k, what="k")
        return PCSet._of(p * k for p in self._pcs)

    def complement(self) -> PCSet:
        """Return the pitch classes not in this set.

        Returns
        -------
        PCSet
            The complement within the 12 pitch classes.

        Examples
        --------
        >>> len(PCSet([0, 2, 4, 5, 7, 9, 11]).complement())
        5
        """
        return PCSet._of(set(range(12)) - self._pcs)

    def normal_form(self, method: NormalFormMethod = "rahn") -> tuple[PitchClass, ...]:
        """Return the set's normal form: its most compact ascending ordering.

        Parameters
        ----------
        method : {"rahn", "forte"}, default "rahn"
            Tie-breaking rule (see Notes on the class).

        Returns
        -------
        tuple of PitchClass
            The normal form.

        Examples
        --------
        >>> [pc.value for pc in PCSet([7, 11, 2, 5]).normal_form()]
        [11, 2, 5, 7]
        """
        if not self._pcs:
            return ()
        best = min(
            _rotations(sorted(self._pcs)),
            key=lambda r: (_packing_key(r, method), r[0] % 12),
        )
        return tuple(PitchClass(x) for x in best)

    def prime_form(self, method: NormalFormMethod = "rahn") -> tuple[int, ...]:
        """Return the set class's prime form, transposed to start on 0.

        Parameters
        ----------
        method : {"rahn", "forte"}, default "rahn"
            Tie-breaking rule (see Notes on the class).

        Returns
        -------
        tuple of int
            The prime form, such as ``(0, 3, 7)`` for major and minor triads.

        Examples
        --------
        >>> PCSet([7, 11, 2, 5]).prime_form()
        (0, 2, 5, 8)
        """
        if not self._pcs:
            return ()
        forms: list[list[int]] = []
        for s in (self, self.invert()):
            nf = [pc.value for pc in s.normal_form(method)]
            forms.append([(x - nf[0]) % 12 for x in nf])
        a, b = forms
        return tuple(a if _packing_key(a, method) <= _packing_key(b, method) else b)

    @property
    def interval_vector(self) -> tuple[int, int, int, int, int, int]:
        """Counts of interval classes 1–6 between all pairs of members."""
        v = [0] * 6
        members = sorted(self._pcs)
        for i, a in enumerate(members):
            for b in members[i + 1 :]:
                ic = min((b - a) % 12, (a - b) % 12)
                v[ic - 1] += 1
        return (v[0], v[1], v[2], v[3], v[4], v[5])

    # ---- set protocol
    def __contains__(self, item: object) -> bool:
        if isinstance(item, int | PitchClass):
            return _as_pc(item) in self._pcs
        pc = getattr(item, "pitch_class", None)
        return isinstance(pc, PitchClass) and pc.value in self._pcs

    def __iter__(self) -> Iterator[PitchClass]:
        return (PitchClass(p) for p in sorted(self._pcs))

    def __len__(self) -> int:
        return len(self._pcs)

    def __or__(self, other: PCSet) -> PCSet:
        if isinstance(other, PCSet):
            return PCSet._of(self._pcs | other._pcs)
        return NotImplemented

    def __and__(self, other: PCSet) -> PCSet:
        if isinstance(other, PCSet):
            return PCSet._of(self._pcs & other._pcs)
        return NotImplemented

    def __sub__(self, other: PCSet) -> PCSet:
        if isinstance(other, PCSet):
            return PCSet._of(self._pcs - other._pcs)
        return NotImplemented

    def __xor__(self, other: PCSet) -> PCSet:
        if isinstance(other, PCSet):
            return PCSet._of(self._pcs ^ other._pcs)
        return NotImplemented

    def __le__(self, other: PCSet) -> bool:
        if isinstance(other, PCSet):
            return self._pcs <= other._pcs
        return NotImplemented

    def __lt__(self, other: PCSet) -> bool:
        if isinstance(other, PCSet):
            return self._pcs < other._pcs
        return NotImplemented

    def __add__(self, other: PCInterval) -> PCSet:
        if isinstance(other, PCInterval):
            return self.transpose(other.value)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PCSet):
            return self._pcs == other._pcs
        return NotImplemented

    def __hash__(self) -> int:
        return hash((PCSet, self._pcs))

    def __repr__(self) -> str:
        inner = ", ".join(map(str, sorted(self._pcs)))
        return f"PCSet({{{inner}}})" if inner else "PCSet()"

    def __str__(self) -> str:
        return "[" + "".join(_DIGITS[p] for p in sorted(self._pcs)) + "]"

    def __reduce__(self) -> tuple[type[PCSet], tuple[tuple[int, ...]]]:
        return (PCSet, (self.values,))
