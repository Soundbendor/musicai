"""Verticalities: the vertical slices of a texture where something new is struck."""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Sequence
from fractions import Fraction
from typing import TYPE_CHECKING

from musicai.score.events import ChordEvent, Event
from musicai.theory._immutable import Immutable
from musicai.theory.chord import Chord
from musicai.theory.duration import Duration, Offset
from musicai.theory.pitch import Pitch

if TYPE_CHECKING:
    from musicai.score.voice import Voice
    from musicai.theory.key import Key, KeyMap
    from musicai.theory.meter import MeterMap

__all__ = ["Verticality"]


class Verticality(Immutable):
    """One vertical slice: what every voice is sounding between two consecutive onsets.

    A new verticality starts wherever any voice starts an event, so a repeated note in
    one voice starts a new slice even if the pitches are unchanged.

    Parameters
    ----------
    offset : Offset
        Where the slice starts.
    duration : Duration
        How long it lasts (until the next onset in any voice).
    events : sequence of Event or None
        What each voice is sounding (``None`` once a voice has ended).
    attacks : sequence of bool
        Whether each voice's event starts at ``offset`` (rather than being held over).
    beat_strength : int, optional
        Metric level of ``offset`` (0 is a downbeat), when a meter is known.
    key : Key, optional
        The key in force, when known.

    See Also
    --------
    Texture.verticalities, Score.verticalities : Where verticalities come from.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> t = Voice("E4h D4h") | Voice("C4q B3q B3h")
    >>> [v.chord for v in t.verticalities()]
    [Chord('C4 E4'), Chord('B3 E4'), Chord('B3 D4')]
    >>> s = t.verticalities()[1]
    >>> s.offset, s.attacks, s.pitches
    (Offset(1, 4), (False, True), (Pitch('E4'), Pitch('B3')))
    """

    __slots__ = ("_attacks", "_beat", "_duration", "_events", "_key", "_offset")
    _offset: Offset
    _duration: Duration
    _events: tuple[Event | None, ...]
    _attacks: tuple[bool, ...]
    _beat: int | None
    _key: Key | None

    def __init__(
        self,
        offset: Offset,
        duration: Duration,
        events: Sequence[Event | None],
        attacks: Sequence[bool],
        *,
        beat_strength: int | None = None,
        key: Key | None = None,
    ) -> None:
        if len(events) != len(attacks):
            msg = "events and attacks must have one entry per voice"
            raise ValueError(msg)
        self._set("_offset", offset)
        self._set("_duration", duration)
        self._set("_events", tuple(events))
        self._set("_attacks", tuple(bool(a) for a in attacks))
        self._set("_beat", beat_strength)
        self._set("_key", key)

    @property
    def offset(self) -> Offset:
        """Where the slice starts."""
        return self._offset

    @property
    def duration(self) -> Duration:
        """How long the slice lasts."""
        return self._duration

    @property
    def events(self) -> tuple[Event | None, ...]:
        """What each voice is sounding (``None`` after a voice ends)."""
        return self._events

    @property
    def attacks(self) -> tuple[bool, ...]:
        """Whether each voice strikes its event at :attr:`offset`."""
        return self._attacks

    @property
    def beat_strength(self) -> int | None:
        """Metric level of :attr:`offset` (0 is a downbeat), or ``None`` without a meter."""
        return self._beat

    @property
    def key(self) -> Key | None:
        """The key in force, or ``None`` when unknown."""
        return self._key

    @property
    def pitches(self) -> tuple[Pitch | None, ...]:
        """Each voice's sounding pitch (``None`` for a rest or an ended voice).

        Raises
        ------
        ValueError
            If a voice is sounding a :class:`ChordEvent` (use :attr:`sounding`).
        """
        out: list[Pitch | None] = []
        for e in self._events:
            if isinstance(e, ChordEvent):
                msg = "a voice holds a chord here; use .sounding for all of its pitches"
                raise ValueError(msg)
            out.append(e.pitches[0] if e is not None and e.pitches else None)
        return tuple(out)

    @property
    def sounding(self) -> tuple[tuple[Pitch, ...], ...]:
        """Each voice's sounding pitches (empty for a rest or an ended voice)."""
        return tuple(() if e is None else e.pitches for e in self._events)

    @property
    def chord(self) -> Chord | None:
        """All sounding pitches as a :class:`~musicai.theory.Chord`, or ``None`` if silent."""
        ps = [p for group in self.sounding for p in group]
        return Chord(ps) if ps else None

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Verticality):
            return self._tuple() == other._tuple()
        return NotImplemented

    def _tuple(self) -> tuple[object, ...]:
        return (self._offset, self._duration, self._events, self._attacks, self._beat, self._key)

    def __hash__(self) -> int:
        return hash((Verticality, self._tuple()))

    def __repr__(self) -> str:
        names = ", ".join("-" if not g else "/".join(p.name for p in g) for g in self.sounding)
        return f"<Verticality at {self._offset.value} for {self._duration.value}: {names}>"

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild, self._tuple())


def _rebuild(
    offset: Offset,
    duration: Duration,
    events: tuple[Event | None, ...],
    attacks: tuple[bool, ...],
    beat: int | None,
    key: Key | None,
) -> Verticality:
    return Verticality(offset, duration, events, attacks, beat_strength=beat, key=key)


def iter_verticalities(
    voices: Sequence[Voice],
    *,
    meter_map: MeterMap | None = None,
    key_map: KeyMap | None = None,
) -> Iterator[Verticality]:
    """Yield the verticalities of parallel voices (internal; used by Texture and Score)."""
    onsets: set[Fraction] = set()
    for v in voices:
        onsets.update(v._starts)
    times = sorted(onsets)
    idx = [0] * len(voices)
    for a, b in itertools.pairwise(times):
        events: list[Event | None] = []
        attacks: list[bool] = []
        for k, v in enumerate(voices):
            starts = v._starts
            while idx[k] + 1 < len(starts) and starts[idx[k] + 1] <= a:
                idx[k] += 1
            i = idx[k]
            if i < len(v._events) and starts[i] <= a:
                events.append(v._events[i])
                attacks.append(starts[i] == a)
            else:
                events.append(None)
                attacks.append(False)
        off = Offset(a)
        yield Verticality(
            off,
            Duration(b - a),
            events,
            attacks,
            beat_strength=None if meter_map is None else meter_map.beat_strength(off),
            key=None if key_map is None else key_map.key_at(off),
        )
