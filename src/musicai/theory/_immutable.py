"""Shared helpers for MusicAI's immutable value types (internal)."""

from __future__ import annotations

import numbers
from fractions import Fraction
from typing import Any, NoReturn, Self, cast

#: Exact numeric types accepted wherever MusicAI needs a rational number.
type Rational = int | Fraction


class Immutable:
    """Base class for frozen, slotted value objects.

    Subclasses declare ``__slots__``, assign them once in ``__init__`` through
    :meth:`_set`, and implement ``__reduce__`` so that pickling and copying work.
    """

    __slots__ = ()

    def _set(self, name: str, value: object) -> None:
        object.__setattr__(self, name, value)

    def __setattr__(self, name: str, value: object) -> NoReturn:
        msg = f"{type(self).__name__} objects are immutable"
        raise AttributeError(msg)

    def __delattr__(self, name: str) -> NoReturn:
        msg = f"{type(self).__name__} objects are immutable"
        raise AttributeError(msg)

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> Self:
        return self


def as_fraction(value: object, denominator: object = 1, *, what: str = "value") -> Fraction:
    """Convert an exact rational input to a :class:`~fractions.Fraction`.

    Floats are rejected because they cannot represent most musical durations
    (a triplet eighth is 1/12) exactly.

    Parameters
    ----------
    value : int or Fraction
        The numerator, or the whole value.
    denominator : int or Fraction, default 1
        The denominator.
    what : str, default "value"
        Name used in error messages.

    Returns
    -------
    Fraction
        ``value / denominator``.

    Raises
    ------
    TypeError
        If either argument is not an exact rational number (``float`` included).
    ZeroDivisionError
        If ``denominator`` is zero.
    """
    # Fast path: the common exact cases skip validation and normalization.
    if type(denominator) is int and denominator == 1:
        if type(value) is Fraction:
            return value
        if type(value) is int:
            return Fraction(value)
    for x in (value, denominator):
        if isinstance(x, bool) or not isinstance(x, numbers.Rational):
            msg = f"{what} must be an int or Fraction, not {type(x).__name__}" + (
                " (floats are inexact; use Fraction)" if isinstance(x, float) else ""
            )
            raise TypeError(msg)
    return Fraction(cast("numbers.Rational", value)) / Fraction(
        cast("numbers.Rational", denominator)
    )


def is_int(value: object) -> bool:
    """Return whether ``value`` is an int (not a bool)."""
    return isinstance(value, int) and not isinstance(value, bool)


def is_exact(value: object) -> bool:
    """Return whether ``value`` is an exact rational scalar (an int or Fraction, not a bool)."""
    return isinstance(value, int | Fraction) and not isinstance(value, bool)


def as_int(value: object, *, what: str = "value") -> int:
    """Return ``value`` when it is an int, else raise.

    Bools, floats and text are rejected: a count, octave, degree or bar number
    that is silently truncated or coerced hides a caller's mistake.

    Parameters
    ----------
    value : int
        The value to check.
    what : str, default "value"
        Name used in the error message.

    Returns
    -------
    int
        ``value`` unchanged.

    Raises
    ------
    TypeError
        If ``value`` is not an int (``bool`` included).
    """
    if not is_int(value):
        msg = f"{what} must be an int, not {type(value).__name__} ({value!r})"
        raise TypeError(msg)
    return cast("int", value)
