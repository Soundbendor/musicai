"""Meter: time signatures, metric hierarchy and the bar structure of a timeline.

- :class:`TimeSignature` is what is written at the start of a bar (``3/4``, ``6/8``,
  ``3+2+2/8``, common and cut time).
- :class:`Meter` is the metric hierarchy it implies: bar, beat groups, beats and
  subdivisions. It gives each position a *beat strength* and writes durations
  meter-aware (:meth:`Meter.spell`).
- :class:`MeterMap` lays bars out on a score timeline, with an optional pickup bar and meter
  changes.

>>> from musicai.theory import Meter, Duration
>>> m = Meter("4/4")
>>> [m.beat_strength(Duration(k, 8)) for k in range(8)]
[0, 3, 2, 3, 1, 3, 2, 3]
>>> [str(v) for v in m.spell(Duration(1, 2), Duration(1, 4))]   # a half note on beat 2
['q', 'q']
"""

from __future__ import annotations

import enum
import itertools
import re
from bisect import bisect_right
from collections.abc import Mapping
from fractions import Fraction

from musicai.theory._immutable import Immutable, as_int
from musicai.theory.duration import (
    Duration,
    NotatedValue,
    Offset,
    _candidates,
    _check_max_dots,
    _spell_free,
)

__all__ = ["Meter", "MeterMap", "TimeSignature", "TimeSymbol"]

_MIN_GRID = Fraction(1, 1024)


class TimeSymbol(enum.Enum):
    """How a time signature is displayed.

    Examples
    --------
    >>> TimeSignature.parse("C").symbol
    <TimeSymbol.COMMON: 'common'>
    """

    NORMAL = "normal"
    COMMON = "common"
    CUT = "cut"
    SINGLE_NUMBER = "single-number"


_TS_RE = re.compile(r"^\s*(?P<num>[0-9]+(?:\s*\+\s*[0-9]+)*)\s*/\s*(?P<den>[0-9]+)\s*$")


class TimeSignature(Immutable):
    """A written time signature.

    Parameters
    ----------
    numerator : int or tuple of int
        Beats per bar, or the parts of an additive numerator (``(3, 2, 2)`` for 3+2+2/8).
    denominator : int
        The beat unit as a note-value denominator (4 = quarter). Must be a power of two.
    symbol : TimeSymbol, default TimeSymbol.NORMAL
        Display form.

    Raises
    ------
    ValueError
        If a number is not positive or the denominator is not a power of two.

    Examples
    --------
    >>> ts = TimeSignature(6, 8)
    >>> ts.bar_duration
    Duration(3, 4)
    >>> ts.is_compound
    True
    >>> str(TimeSignature((3, 2, 2), 8))
    '3+2+2/8'
    """

    __slots__ = ("_denominator", "_parts", "_symbol")
    _parts: tuple[int, ...]
    _denominator: int
    _symbol: TimeSymbol

    def __init__(
        self,
        numerator: int | tuple[int, ...],
        denominator: int,
        symbol: TimeSymbol = TimeSymbol.NORMAL,
    ) -> None:
        parts = (numerator,) if isinstance(numerator, int) else tuple(numerator)
        for p in parts:
            as_int(p, what="numerator")
        as_int(denominator, what="denominator")
        given: object = symbol
        if not isinstance(given, TimeSymbol):
            msg = f"symbol must be a TimeSymbol, not {type(symbol).__name__} ({symbol!r})"
            raise TypeError(msg)
        if not parts or any(p <= 0 for p in parts):
            msg = f"numerator parts must be positive, got {numerator!r}"
            raise ValueError(msg)
        if denominator <= 0 or denominator & (denominator - 1):
            msg = f"denominator must be a positive power of two, got {denominator}"
            raise ValueError(msg)
        self._set("_parts", parts)
        self._set("_denominator", denominator)
        self._set("_symbol", symbol)

    @classmethod
    def parse(cls, text: str) -> TimeSignature:
        """Parse ``"3/4"``, ``"3+2+2/8"``, ``"C"`` (common time) or ``"C|"`` (cut time).

        Parameters
        ----------
        text : str
            The time signature.

        Returns
        -------
        TimeSignature
            The parsed signature.

        Raises
        ------
        ValueError
            If the text is not a time signature.

        Examples
        --------
        >>> TimeSignature.parse("C|")
        TimeSignature(2, 2, symbol=TimeSymbol.CUT)
        """
        t = text.strip()
        if t == "C":
            return cls(4, 4, TimeSymbol.COMMON)
        if t in {"C|", "¢"}:
            return cls(2, 2, TimeSymbol.CUT)
        m = _TS_RE.match(t)
        if m is None:
            msg = f"cannot parse time signature {text!r}"
            raise ValueError(msg)
        parts = tuple(int(p) for p in m["num"].split("+"))
        return cls(parts[0] if len(parts) == 1 else parts, int(m["den"]))

    @property
    def numerator(self) -> int:
        """Total beats per bar (the sum of an additive numerator)."""
        return sum(self._parts)

    @property
    def parts(self) -> tuple[int, ...]:
        """The numerator's additive parts (a 1-tuple for an ordinary signature)."""
        return self._parts

    @property
    def denominator(self) -> int:
        """The beat unit as a note-value denominator."""
        return self._denominator

    @property
    def symbol(self) -> TimeSymbol:
        """Display form."""
        return self._symbol

    @property
    def is_additive(self) -> bool:
        """Whether the numerator has several parts (3+2+2/8)."""
        return len(self._parts) > 1

    @property
    def is_compound(self) -> bool:
        """Whether beats divide in three (6/8, 9/8, 12/8, 6/4, ...)."""
        n = self.numerator
        return not self.is_additive and n % 3 == 0 and n > 3

    @property
    def bar_duration(self) -> Duration:
        """Length of a full bar."""
        return Duration(self.numerator, self._denominator)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TimeSignature):
            return NotImplemented
        return (self._parts, self._denominator, self._symbol) == (
            other._parts,
            other._denominator,
            other._symbol,
        )

    def __hash__(self) -> int:
        return hash((TimeSignature, self._parts, self._denominator, self._symbol))

    def __repr__(self) -> str:
        num = self._parts[0] if len(self._parts) == 1 else self._parts
        sym = (
            "" if self._symbol is TimeSymbol.NORMAL else f", symbol=TimeSymbol.{self._symbol.name}"
        )
        return f"TimeSignature({num}, {self._denominator}{sym})"

    def __str__(self) -> str:
        return "+".join(map(str, self._parts)) + f"/{self._denominator}"

    def __reduce__(
        self,
    ) -> tuple[type[TimeSignature], tuple[int | tuple[int, ...], int, TimeSymbol]]:
        num = self._parts[0] if len(self._parts) == 1 else self._parts
        return (TimeSignature, (num, self._denominator, self._symbol))


def _default_groups(n_beats: int) -> tuple[int, ...]:
    if n_beats <= 3:
        return (n_beats,)
    if n_beats % 2 == 0:
        return (2,) * (n_beats // 2)
    return (3,) + (2,) * ((n_beats - 3) // 2)


class Meter(Immutable):
    """The metric hierarchy of a time signature.

    Levels, strongest first:

    0. the downbeat;
    1. the starts of beat *groups* (the half bar in 4/4 and 12/8, each part of 3+2+2/8), when
       the bar has more than one group of several beats;
    2. the beats (quarters in 4/4, dotted quarters in 6/8);
    3. and below: beat divisions (halves of a simple beat, thirds of a compound beat), then
       repeated halving.

    The first level whose grid contains a position is its :meth:`beat_strength` (0 strongest).

    Parameters
    ----------
    time_signature : TimeSignature or str
        The time signature, or text for :meth:`TimeSignature.parse`.
    groups : tuple of int, optional
        Beats per group, overriding the default grouping (for example ``(2, 3)`` for 5/4
        felt as 2+3). The default is pairs for an even number of beats over three, ``3+2+...``
        for an odd number, and one group otherwise. Additive signatures group by their parts.

    Raises
    ------
    ValueError
        If ``groups`` does not add up to the number of beats.

    Examples
    --------
    >>> m = Meter("6/8")
    >>> m.beat_duration
    Duration(3, 8)
    >>> [m.beat_strength(Duration(k, 8)) for k in range(6)]
    [0, 2, 2, 1, 2, 2]
    >>> Meter("3+2+2/8").group_starts
    (Duration(0, 1), Duration(3, 8), Duration(5, 8))
    """

    __slots__ = ("_beat", "_group_starts", "_levels", "_ts")
    _ts: TimeSignature
    _beat: Duration
    _group_starts: tuple[Duration, ...]
    _levels: tuple[frozenset[Fraction] | Fraction, ...]

    def __init__(
        self,
        time_signature: TimeSignature | str,
        groups: tuple[int, ...] | None = None,
    ) -> None:
        ts = (
            time_signature
            if isinstance(time_signature, TimeSignature)
            else TimeSignature.parse(time_signature)
        )
        unit = Fraction(1, ts.denominator)
        if ts.is_additive:
            beat = unit
            beat_groups = ts.parts if groups is None else groups
            n_beats = ts.numerator
        else:
            beat = 3 * unit if ts.is_compound else unit
            n_beats = ts.numerator // 3 if ts.is_compound else ts.numerator
            beat_groups = _default_groups(n_beats) if groups is None else groups
        if sum(beat_groups) != n_beats or any(g <= 0 for g in beat_groups):
            msg = f"groups {beat_groups} do not add up to {n_beats} beats"
            raise ValueError(msg)
        starts: list[Fraction] = []
        acc = Fraction(0)
        for g in beat_groups:
            starts.append(acc)
            acc += g * beat
        levels: list[frozenset[Fraction] | Fraction] = [frozenset({Fraction(0)})]
        if len(beat_groups) > 1 and any(g > 1 for g in beat_groups):
            levels.append(frozenset(starts))
        levels.append(beat)
        sub = beat / 3 if ts.is_compound else beat / 2
        while sub >= _MIN_GRID:
            levels.append(sub)
            sub /= 2
        self._set("_ts", ts)
        self._set("_beat", Duration(beat))
        self._set("_group_starts", tuple(Duration(s) for s in starts))
        self._set("_levels", tuple(levels))

    @property
    def time_signature(self) -> TimeSignature:
        """The time signature."""
        return self._ts

    @property
    def bar_duration(self) -> Duration:
        """Length of a full bar."""
        return self._ts.bar_duration

    @property
    def beat_duration(self) -> Duration:
        """Length of one beat (a dotted value in compound meters)."""
        return self._beat

    @property
    def beats_per_bar(self) -> int:
        """Number of beats in a full bar."""
        return int(self.bar_duration / self._beat)

    @property
    def group_starts(self) -> tuple[Duration, ...]:
        """Positions where beat groups start."""
        return self._group_starts

    @property
    def is_compound(self) -> bool:
        """Whether beats divide in three."""
        return self._ts.is_compound

    def _check_position(self, position: Duration) -> Fraction:
        p = position.value
        if not 0 <= p < self.bar_duration.value:
            msg = f"position {p} is outside the bar [0, {self.bar_duration.value})"
            raise ValueError(msg)
        return p

    def beat_strength(self, position: Duration) -> int:
        """Return the metric level of a position in the bar (0 is the downbeat).

        Positions off every grid (for example inside a tuplet) get ``len(levels)``, weaker
        than any grid position.

        Parameters
        ----------
        position : Duration
            Position from the start of the bar.

        Returns
        -------
        int
            The metric level; smaller is stronger.

        Raises
        ------
        ValueError
            If the position is outside the bar.

        Examples
        --------
        >>> m = Meter("3/4")
        >>> [m.beat_strength(Duration(k, 4)) for k in range(3)]
        [0, 1, 1]
        """
        p = self._check_position(position)
        for level, grid in enumerate(self._levels):
            if isinstance(grid, frozenset):
                if p in grid:
                    return level
            elif p % grid == 0:
                return level
        return len(self._levels)

    def is_beat(self, position: Duration) -> bool:
        """Whether a position falls on a beat.

        Parameters
        ----------
        position : Duration
            Position from the start of the bar.

        Returns
        -------
        bool
            ``True`` on a beat.

        Examples
        --------
        >>> Meter("6/8").is_beat(Duration(3, 8))
        True
        """
        return self._check_position(position) % self._beat.value == 0

    def _boundaries(self) -> list[Fraction]:
        # The first level below the bar: group starts if present, otherwise beats.
        if len(self._levels) > 1 and isinstance(self._levels[1], frozenset):
            return sorted(self._levels[1])
        beat = self._beat.value
        n = int(self.bar_duration.value / beat)
        return [k * beat for k in range(n)]

    def spell(
        self, duration: Duration, offset: Duration, *, max_dots: int = 2
    ) -> tuple[NotatedValue, ...]:
        """Write a duration that starts at ``offset`` in the bar, meter-aware.

        Rules, applied piece by piece:

        - a note never crosses a bar line (it is split and tied into the next bar);
        - a note that starts *off* a level-1 boundary (group start, or beat when there are no
          groups) is split at the next such boundary, so the half bar in 4/4 and each beat in
          6/8 stay visible (tuplets are exempt, so a quarter-note triplet may cross beat 3);
        - each piece is the largest value that fits and is *aligned*: its undotted value
          divides the distance from the last boundary, and a dotted value is aligned to twice
          its undotted value;
        - pieces that need tuplets fall back to :meth:`Duration.spell` without a meter.

        These are basic engraving rules. Beaming and finer conventions belong to renderers.

        Parameters
        ----------
        duration : Duration
            The length to write (positive).
        offset : Duration
            Where it starts, from the start of the bar.
        max_dots : int, default 2
            Maximum dots on any one value.

        Returns
        -------
        tuple of NotatedValue
            Values to tie together, in order. They may continue into following bars.

        Raises
        ------
        ValueError
            If ``duration`` is not positive or ``offset`` is outside the bar.

        Examples
        --------
        >>> m = Meter("4/4")
        >>> [str(v) for v in m.spell(Duration(3, 8), Duration(1, 8))]
        ['e', 'q']
        >>> [str(v) for v in m.spell(Duration(3, 4), Duration(0))]
        ['h.']
        >>> [str(v) for v in Meter("6/8").spell(Duration(1, 4), Duration(1, 4))]
        ['e', 'e']
        """
        _check_max_dots(max_dots)
        if duration.value <= 0:
            msg = f"only positive durations can be written, got {duration.value}"
            raise ValueError(msg)
        pos = self._check_position(offset)
        bar = self.bar_duration.value
        bounds = self._boundaries()
        cands = _candidates(max_dots)
        remaining = duration.value
        out: list[NotatedValue] = []
        while remaining > 0:
            i = bisect_right(bounds, pos) - 1
            seg_start = bounds[i]
            on_boundary = pos == seg_start
            # Tuplets are not split at beat groups (a quarter-note triplet may cross beat 3).
            tuplet = not (Duration(remaining).is_dyadic and Duration(pos).is_dyadic)
            seg_end = bar if on_boundary or tuplet or i + 1 == len(bounds) else bounds[i + 1]
            piece = min(remaining, seg_end - pos)
            rel = pos - seg_start
            chosen = None
            if Duration(piece).is_dyadic and Duration(rel).is_dyadic:
                for size, t, d in cands:
                    align = t.value * (2 if d else 1)
                    if size <= piece and rel % align == 0:
                        chosen = (size, NotatedValue(t, d))
                        break
            if chosen is None:
                out.extend(_spell_free(piece, max_dots))
                step = piece
            else:
                step = chosen[0]
                out.append(chosen[1])
            pos += step
            remaining -= step
            if pos >= bar:
                pos -= bar
        return tuple(out)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Meter):
            return NotImplemented
        return self._ts == other._ts and self._group_starts == other._group_starts

    def __hash__(self) -> int:
        return hash((Meter, self._ts, self._group_starts))

    def _groups(self) -> tuple[int, ...]:
        beat = self._beat.value
        starts = [s.value for s in self._group_starts] + [self.bar_duration.value]
        return tuple(int((b - a) / beat) for a, b in itertools.pairwise(starts))

    def _plain_text(self) -> str | None:
        """Return the text that rebuilds this meter, or None when it needs more than text."""
        ts = self._ts
        text = next((t for t in (str(ts), "C", "C|") if TimeSignature.parse(t) == ts), None)
        return text if text is not None and Meter(text) == self else None

    def __repr__(self) -> str:
        text = self._plain_text()
        if text is not None:
            return f"Meter({text!r})"
        ts = self._ts
        first = next(
            (repr(t) for t in (str(ts), "C", "C|") if TimeSignature.parse(t) == ts), repr(ts)
        )
        if Meter(ts) == self:
            return f"Meter({first})"
        return f"Meter({first}, groups={self._groups()!r})"

    def __str__(self) -> str:
        return str(self._ts)

    def __reduce__(self) -> tuple[type[Meter], tuple[TimeSignature, tuple[int, ...]]]:
        return (Meter, (self._ts, self._groups()))


class MeterMap(Immutable):
    """Bars on a score timeline: a meter, an optional pickup and meter changes.

    Bars are numbered from 1 for the first full bar. A pickup (anacrusis) is bar 0, and its
    notes sit at the *end* of a notional full bar. Bar 0 is a legal bar number even with no
    pickup (it is then empty). Negative bar numbers raise ``ValueError`` in every method.

    A meter change is any change of the :class:`Meter`, including its display symbol:
    ``4/4`` followed by ``C`` is kept as a change, because a score that prints the new
    signature must write it back out. A change to the very same meter is dropped.

    Parameters
    ----------
    meter : Meter or str
        The opening meter.
    pickup : Duration, optional
        Length of the pickup bar, shorter than a full bar.
    changes : mapping of int to Meter or str, optional
        Meter changes, keyed by the bar number where each new meter starts (2 or later).

    Raises
    ------
    ValueError
        If the pickup is not shorter than a bar or a change is placed before bar 2.

    Examples
    --------
    >>> mm = MeterMap("3/4", pickup=Duration(1, 4))
    >>> mm.locate(Offset(0))          # the pickup beat is beat 3 of bar 0
    (0, Duration(1, 2))
    >>> mm.locate(Offset(1, 4))
    (1, Duration(0, 1))
    >>> mm.bar_start(2)
    Offset(1, 1)
    >>> mm.beat_strength(Offset(1, 4))
    0
    """

    __slots__ = ("_meters", "_pickup", "_starts")
    _pickup: Duration
    _meters: tuple[tuple[int, Meter], ...]
    _starts: tuple[Fraction, ...]

    def __init__(
        self,
        meter: Meter | str,
        *,
        pickup: Duration | None = None,
        changes: Mapping[int, Meter | str] | None = None,
    ) -> None:
        first = meter if isinstance(meter, Meter) else Meter(meter)
        p = pickup if pickup is not None else Duration(0)
        if not Duration(0) <= p < first.bar_duration:
            msg = f"pickup {p} must be shorter than a bar of {first.time_signature}"
            raise ValueError(msg)
        entries: list[tuple[int, Meter]] = [(1, first)]
        for bar in changes or {}:
            as_int(bar, what="changes bar number")
        for bar, m in sorted((changes or {}).items()):
            if bar < 2:
                msg = f"meter changes start at bar 2 or later, got bar {bar}"
                raise ValueError(msg)
            mm = m if isinstance(m, Meter) else Meter(m)
            if mm != entries[-1][1]:  # a "change" to the meter in force is not a change
                entries.append((bar, mm))
        starts: list[Fraction] = []
        pos = p.value
        prev_bar = 1
        for k, (bar, _) in enumerate(entries):
            if k:
                pos += (bar - prev_bar) * entries[k - 1][1].bar_duration.value
            starts.append(pos)
            prev_bar = bar
        self._set("_pickup", p)
        self._set("_meters", tuple(entries))
        self._set("_starts", tuple(starts))

    @property
    def pickup(self) -> Duration:
        """Length of the pickup bar (zero if none)."""
        return self._pickup

    @staticmethod
    def _check_bar(bar: int) -> int:
        """Return ``bar`` if it is an int of 0 or more (0 is the pickup), else raise."""
        if as_int(bar, what="bar") < 0:
            msg = f"bar numbers are non-negative, got {bar}"
            raise ValueError(msg)
        return bar

    def meter_at(self, bar: int) -> Meter:
        """Return the meter in force in a bar.

        Parameters
        ----------
        bar : int
            Bar number (0 is the pickup).

        Returns
        -------
        Meter
            The meter of that bar.

        Raises
        ------
        ValueError
            If ``bar`` is negative.

        Examples
        --------
        >>> MeterMap("4/4", changes={3: "3/4"}).meter_at(3)
        Meter('3/4')
        """
        self._check_bar(bar)
        k = max(0, bisect_right([b for b, _ in self._meters], bar) - 1)
        return self._meters[k][1]

    def bar_start(self, bar: int) -> Offset:
        """Return where a bar starts on the timeline.

        Parameters
        ----------
        bar : int
            Bar number (0 is the pickup and starts at offset 0; with no pickup, bar 0 is
            empty and starts where bar 1 does).

        Returns
        -------
        Offset
            The bar's start.

        Raises
        ------
        ValueError
            If ``bar`` is negative.

        Examples
        --------
        >>> MeterMap("4/4", changes={3: "3/4"}).bar_start(4)
        Offset(11, 4)
        """
        if self._check_bar(bar) == 0:
            return Offset(0)
        k = bisect_right([b for b, _ in self._meters], bar) - 1
        b0, m = self._meters[k]
        return Offset(self._starts[k] + (bar - b0) * m.bar_duration.value)

    def locate(self, offset: Offset) -> tuple[int, Duration]:
        """Return the bar number and position within the bar of an offset.

        Parameters
        ----------
        offset : Offset
            A timeline position (non-negative).

        Returns
        -------
        tuple of (int, Duration)
            Bar number and position from the bar's notional start. In the pickup bar the
            position is measured from the start of a full bar, so the pickup's last note
            lands just before the downbeat.

        Raises
        ------
        ValueError
            If the offset is negative.

        Examples
        --------
        >>> MeterMap("6/8").locate(Offset(7, 8))
        (2, Duration(1, 8))
        """
        o = offset.value
        if o < 0:
            msg = f"offset must be non-negative, got {o}"
            raise ValueError(msg)
        if o < self._pickup.value:
            first = self._meters[0][1]
            return 0, Duration(first.bar_duration.value - self._pickup.value + o)
        k = bisect_right(list(self._starts), o) - 1
        b0, m = self._meters[k]
        n, pos = divmod(o - self._starts[k], m.bar_duration.value)
        return b0 + int(n), Duration(pos)

    def beat_strength(self, offset: Offset) -> int:
        """Return the metric level of a timeline position (0 is a downbeat).

        Parameters
        ----------
        offset : Offset
            A timeline position.

        Returns
        -------
        int
            The metric level; smaller is stronger.

        Examples
        --------
        >>> mm = MeterMap("3/4")
        >>> mm.beat_strength(Offset(3, 4)), mm.beat_strength(Offset(1))
        (0, 1)
        """
        bar, pos = self.locate(offset)
        return self.meter_at(bar).beat_strength(pos)

    @property
    def changes(self) -> tuple[tuple[int, Meter], ...]:
        """The meter changes after the opening, as ``(bar, meter)`` pairs."""
        return self._meters[1:]

    def bar_at(self, offset: Offset) -> int:
        """Return the number of the bar that contains an offset.

        Parameters
        ----------
        offset : Offset
            A timeline position (non-negative).

        Returns
        -------
        int
            The bar number (0 is the pickup).

        Examples
        --------
        >>> mm = MeterMap("3/4", pickup=Duration(1, 4))
        >>> mm.bar_at(Offset(0)), mm.bar_at(Offset(1, 2)), mm.bar_at(Offset(1))
        (0, 1, 2)
        """
        return self.locate(offset)[0]

    def bar_count(self, length: Duration) -> int:
        """Return how many bars, counting the pickup, are needed to hold ``length`` of music.

        Parameters
        ----------
        length : Duration
            The length of music from offset 0.

        Returns
        -------
        int
            Number of bars, including a partial last bar and the pickup if there is one.

        Examples
        --------
        >>> MeterMap("4/4", pickup=Duration(1, 4)).bar_count(Duration(9, 4))
        3
        """
        if length.value <= 0:
            return 0
        bar, pos = self.locate(Offset(length.value))
        last = bar if pos else bar - 1
        return last + (1 if self._pickup else 0)

    def starting_at(self, bar: int) -> MeterMap:
        """Return the map for the music from the start of ``bar`` on.

        Parameters
        ----------
        bar : int
            The bar that becomes the first bar (0 keeps the pickup).

        Returns
        -------
        MeterMap
            A map whose bar 1 is the given bar, with later changes renumbered.

        Raises
        ------
        ValueError
            If ``bar`` is negative.

        Examples
        --------
        >>> MeterMap("4/4", changes={3: "3/4"}).starting_at(2)
        MeterMap('4/4', changes={2: '3/4'})
        """
        if self._check_bar(bar) == 0:
            return self
        changes = {b - bar + 1: m for b, m in self._meters if b > bar}
        return MeterMap(self.meter_at(bar), changes=changes)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MeterMap):
            return NotImplemented
        return (self._pickup, self._meters) == (other._pickup, other._meters)

    def __hash__(self) -> int:
        return hash((MeterMap, self._pickup, self._meters))

    def __repr__(self) -> str:
        def arg(m: Meter) -> str:
            text = m._plain_text()
            return repr(m) if text is None else repr(text)

        changes = ", ".join(f"{b}: {arg(m)}" for b, m in self._meters[1:])
        extra = f", pickup={self._pickup!r}" if self._pickup else ""
        extra += f", changes={{{changes}}}" if changes else ""
        return f"MeterMap({arg(self._meters[0][1])}{extra})"

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_metermap, (self._meters[0][1], self._pickup, dict(self._meters[1:])))


def _rebuild_metermap(meter: Meter, pickup: Duration, changes: dict[int, Meter]) -> MeterMap:
    return MeterMap(meter, pickup=pickup, changes=changes)
