"""Measures: the bar-by-bar written view of a score, derived from its meter map.

Scores store sounding events on one continuous timeline. Bars, ties and written note
values are *derived*: :meth:`Score.measures` cuts the timeline at the bar lines of the
:class:`~musicai.theory.MeterMap` and writes each piece with :meth:`~musicai.theory.Meter.spell`.
"""

from __future__ import annotations

import enum
from collections.abc import Sequence
from fractions import Fraction
from typing import TYPE_CHECKING

from musicai.score.events import Event, Rest
from musicai.theory._immutable import Immutable
from musicai.theory.duration import Duration, NotatedValue, Offset

if TYPE_CHECKING:
    from musicai.score.voice import Voice
    from musicai.theory.key import Key, KeyMap
    from musicai.theory.meter import Meter, MeterMap

__all__ = ["Measure", "NotatedEvent", "Tie"]


class Tie(enum.Enum):
    """Where a written piece sits in a chain of tied values.

    Examples
    --------
    >>> Tie.START.value
    'start'
    """

    START = "start"
    CONTINUE = "continue"
    STOP = "stop"


class NotatedEvent(Immutable):
    """One written value of an event in a measure: a note head, rest or chord to engrave.

    Parameters
    ----------
    event : Event
        The sounding event this piece belongs to.
    value : NotatedValue
        The written value (note type, dots, tuplet).
    position : Duration
        Where the piece starts, from the bar's notional start (in a pickup bar, from the
        start of a full bar).
    tie : Tie, optional
        The piece's place in a tie chain, or ``None`` if the event is written as one value.

    Notes
    -----
    Engravers should put lyrics and articulations on the first piece of a tied chain
    (``tie`` is ``None`` or ``START``) and a fermata on the last (``None`` or ``STOP``).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> m = Score([Voice("C4q D4w rh.")], meter="4/4").measures()[0]
    >>> [(e.event.token, str(e.value), e.tie and e.tie.value) for e in m.voices[0]]
    [('C4q', 'q', None), ('D4w', 'q', 'start'), ('D4w', 'h', 'continue')]
    """

    __slots__ = ("_event", "_position", "_tie", "_value")
    _event: Event
    _value: NotatedValue
    _position: Duration
    _tie: Tie | None

    def __init__(
        self, event: Event, value: NotatedValue, position: Duration, tie: Tie | None = None
    ) -> None:
        self._set("_event", event)
        self._set("_value", value)
        self._set("_position", position)
        self._set("_tie", tie)

    @property
    def event(self) -> Event:
        """The sounding event."""
        return self._event

    @property
    def value(self) -> NotatedValue:
        """The written value."""
        return self._value

    @property
    def position(self) -> Duration:
        """Start of the piece within the bar."""
        return self._position

    @property
    def tie(self) -> Tie | None:
        """Place in a tie chain, if tied."""
        return self._tie

    @property
    def is_first(self) -> bool:
        """Whether this is the first written piece of its event."""
        return self._tie in (None, Tie.START)

    @property
    def is_last(self) -> bool:
        """Whether this is the last written piece of its event."""
        return self._tie in (None, Tie.STOP)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, NotatedEvent):
            return self._tuple() == other._tuple()
        return NotImplemented

    def _tuple(self) -> tuple[object, ...]:
        return (self._event, self._value, self._position, self._tie)

    def __hash__(self) -> int:
        return hash((NotatedEvent, self._tuple()))

    def __repr__(self) -> str:
        tie = f", {self._tie}" if self._tie else ""
        return f"<NotatedEvent {self._event.token} as {self._value} at {self._position}{tie}>"

    def __reduce__(self) -> tuple[object, ...]:
        return (NotatedEvent, self._tuple())


class Measure(Immutable):
    """One bar of a score as it is written: meter, key and the written pieces of each voice.

    Parameters
    ----------
    number : int
        Bar number (0 is a pickup).
    offset : Offset
        Where the bar's music starts on the score's timeline.
    duration : Duration
        How much music the bar holds (shorter than a full bar for a pickup or a short last bar).
    meter : Meter
        The bar's meter.
    key : Key, optional
        The key at the start of the bar.
    voices : sequence of sequence of NotatedEvent
        The written pieces of each voice of the score, in score voice order.
    key_changes : sequence of (Duration, Key), optional
        Key changes inside the bar, each as the position in the bar and the new key, in
        time order. A change on the bar line is the next bar's ``key``, not listed here.

    Raises
    ------
    ValueError
        If a key change does not lie strictly inside the bar, or the positions do not rise.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> from musicai.theory import Duration
    >>> s = Score([Voice("G4q C5h B4q C5h.")], meter="3/4", pickup=Duration(1, 4))
    >>> [(m.number, str(m.duration)) for m in s.measures()]
    [(0, '1/4'), (1, '3/4'), (2, '3/4')]
    >>> [str(e.value) for e in s.measures()[1].voices[0]]
    ['h', 'q']

    A key change inside a bar:

    >>> from musicai.theory import KeyMap, Offset
    >>> s = Score(["F#4h F4h"], key=KeyMap("G major", changes={Offset(1, 2): "C major"}))
    >>> s.measures()[0].key, s.measures()[0].key_changes
    (Key('G major'), ((Duration(1, 2), Key('C major')),))
    """

    __slots__ = (
        "_duration",
        "_key",
        "_key_changes",
        "_meter",
        "_number",
        "_offset",
        "_voices",
    )
    _number: int
    _offset: Offset
    _duration: Duration
    _meter: Meter
    _key: Key | None
    _voices: tuple[tuple[NotatedEvent, ...], ...]
    _key_changes: tuple[tuple[Duration, Key], ...]

    def __init__(
        self,
        number: int,
        offset: Offset,
        duration: Duration,
        meter: Meter,
        key: Key | None,
        voices: Sequence[Sequence[NotatedEvent]],
        key_changes: Sequence[tuple[Duration, Key]] = (),
    ) -> None:
        changes = tuple((pos, k) for pos, k in key_changes)
        last = Duration(0)
        for pos, _ in changes:
            if not last < pos < duration:
                msg = (
                    f"key changes must rise and lie inside the bar (0 to {duration.value}), "
                    f"got position {pos.value}"
                )
                raise ValueError(msg)
            last = pos
        self._set("_number", number)
        self._set("_offset", offset)
        self._set("_duration", duration)
        self._set("_meter", meter)
        self._set("_key", key)
        self._set("_voices", tuple(tuple(v) for v in voices))
        self._set("_key_changes", changes)

    @property
    def number(self) -> int:
        """Bar number (0 is a pickup)."""
        return self._number

    @property
    def offset(self) -> Offset:
        """Start of the bar's music on the timeline."""
        return self._offset

    @property
    def duration(self) -> Duration:
        """How much music the bar holds."""
        return self._duration

    @property
    def meter(self) -> Meter:
        """The meter."""
        return self._meter

    @property
    def key(self) -> Key | None:
        """The key at the start of the bar."""
        return self._key

    @property
    def key_changes(self) -> tuple[tuple[Duration, Key], ...]:
        """Key changes inside the bar, as ``(position in the bar, key)`` pairs in time order."""
        return self._key_changes

    @property
    def voices(self) -> tuple[tuple[NotatedEvent, ...], ...]:
        """The written pieces of each voice."""
        return self._voices

    @property
    def is_pickup(self) -> bool:
        """Whether this is a pickup (anacrusis) bar."""
        return self._number == 0

    @property
    def is_complete(self) -> bool:
        """Whether the bar holds a full bar of music."""
        return self._duration == self._meter.bar_duration

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Measure):
            return self._tuple() == other._tuple()
        return NotImplemented

    def _tuple(self) -> tuple[object, ...]:
        return (
            self._number,
            self._offset,
            self._duration,
            self._meter,
            self._key,
            self._voices,
            self._key_changes,
        )

    def __hash__(self) -> int:
        return hash((Measure, self._tuple()))

    def __repr__(self) -> str:
        return f"<Measure {self._number} ({self._meter}) at {self._offset.value}>"

    def __reduce__(self) -> tuple[object, ...]:
        return (Measure, self._tuple())


def _notate_voice(
    voice: Voice, meter_map: MeterMap, ends: Sequence[Fraction], first_bar: int
) -> list[list[NotatedEvent]]:
    """Cut one voice at the bar lines and spell each piece (internal)."""
    out: list[list[NotatedEvent]] = [[] for _ in ends]
    for start, event in zip(voice._starts, voice._events, strict=False):
        end = start + event.duration.value
        pieces: list[tuple[int, NotatedValue, Duration]] = []
        s = start
        while s < end:
            bar, pos = meter_map.locate(Offset(s))
            k = bar - first_bar
            piece_end = min(end, ends[k])
            meter = meter_map.meter_at(bar)
            p = pos
            for v in meter.spell(Duration(piece_end - s), pos):
                pieces.append((k, v, p))
                p = p + v.duration
            s = piece_end
        tied = len(pieces) > 1 and not isinstance(event, Rest)
        for n, (k, v, p) in enumerate(pieces):
            tie = None
            if tied:
                tie = Tie.START if n == 0 else Tie.STOP if n == len(pieces) - 1 else Tie.CONTINUE
            out[k].append(NotatedEvent(event, v, p, tie))
    return out


def notate(
    voices: Sequence[Voice],
    meter_map: MeterMap,
    key_map: KeyMap | None,
    length: Duration,
) -> tuple[Measure, ...]:
    """Write voices as measures (internal; see :meth:`Score.measures`)."""
    pickup = meter_map.pickup
    if pickup and Duration(0) < length < pickup:
        # Music shorter than the pickup: bar 0 keeps its declared length, padded with a rest.
        length = pickup
    n_bars = meter_map.bar_count(length)
    first = 0 if meter_map.pickup else 1
    starts = [meter_map.bar_start(b).value for b in range(first, first + n_bars)]
    ends = [*starts[1:], length.value]
    ends = [min(e, length.value) for e in ends]
    per_voice = [_notate_voice(v.padded(length), meter_map, ends, first) for v in voices]
    out: list[Measure] = []
    for k in range(n_bars):
        bar = first + k
        off = Offset(starts[k])
        out.append(
            Measure(
                bar,
                off,
                Duration(ends[k] - starts[k]),
                meter_map.meter_at(bar),
                None if key_map is None else key_map.key_at(off),
                [pv[k] for pv in per_voice],
                [
                    (Duration(o.value - starts[k]), key)
                    for o, key in (() if key_map is None else key_map.changes)
                    if starts[k] < o.value < ends[k]
                ],
            )
        )
    return tuple(out)
