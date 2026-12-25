"""Voices: monophonic lines of events with an algebra of musical transformations."""

from __future__ import annotations

import itertools
from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator
from fractions import Fraction
from typing import TYPE_CHECKING, overload

from musicai.score.events import ChordEvent, Event, Note, Rest, _parse_event, _Sounding
from musicai.theory._immutable import Immutable, Rational, as_fraction, is_exact, is_int
from musicai.theory.chord import Chord
from musicai.theory.duration import Duration, Offset
from musicai.theory.interval import Interval
from musicai.theory.pitch import Accidental, Pitch

if TYPE_CHECKING:
    from musicai.score.texture import Texture
    from musicai.theory.key import Key

__all__ = ["Voice", "VoiceBuilder"]


def _as_voice(v: object, what: str = "expected a Voice or a voice string") -> Voice:
    """Return a voice from a ``Voice`` or a voice string (internal)."""
    if isinstance(v, Voice):
        return v
    if isinstance(v, str):
        return Voice.parse(v)
    msg = f"{what}, not {type(v).__name__}"
    raise TypeError(msg)


def _tokens(text: str) -> list[str]:
    """Split token text on spaces, keeping ``<...>`` chords together."""
    tokens: list[str] = []
    depth = 0
    for raw in text.split():
        if depth:
            tokens[-1] += " " + raw
        else:
            tokens.append(raw)
        depth += raw.count("<") - raw.count(">")
    return tokens


def _as_events(events: Iterable[object] | str) -> tuple[Event, ...]:
    items: Iterable[object] = _tokens(events) if isinstance(events, str) else events
    out: list[Event] = []
    for e in items:
        if isinstance(e, str):
            out.append(_parse_event(e))
        elif isinstance(e, Event):
            out.append(e)
        else:
            msg = f"a voice holds events, not {type(e).__name__}"
            raise TypeError(msg)
    return tuple(out)


def _map_pitches(event: Event, func: Callable[[Pitch], Pitch]) -> Event:
    if isinstance(event, Note):
        return event.with_pitch(func(event.pitch))
    if isinstance(event, ChordEvent):
        pitches = list(dict.fromkeys(func(p) for p in event.pitches))
        if len(pitches) > 1:
            return event._replace(chord=Chord(pitches))
        # Every pitch landed on one pitch: a chord of one pitch is a note.
        return Note(
            pitches[0],
            event.duration,
            articulations=event.articulations,
            fermata=event.fermata,
            lyric=event.lyric,
        )
    return event


def _clip(event: Event, length: Rational, *, has_start: bool, has_end: bool) -> Event:
    """Return the piece of ``event`` of the given length left by :meth:`Voice.between`.

    The lyric and articulations belong to the event's start and the fermata to its end,
    so a piece without that edge drops them (a fermata on a piece that is tied onward
    would mark a phrase end in the middle of a held note).
    """
    if has_start and has_end:
        return event
    piece = event.with_duration(Duration(length))
    if isinstance(piece, Rest):
        return piece if has_end or not piece.fermata else Rest(piece.duration)
    if not isinstance(piece, Note | ChordEvent):
        return piece
    changes: dict[str, object] = {}
    if not has_start:
        changes.update(articulations=(), lyric=None)
    if not has_end:
        changes["fermata"] = False
    return piece._replace(**changes)


class Voice(Immutable):
    """A monophonic line: an immutable sequence of events, starting at offset 0.

    Offsets are *derived* from the durations (each event starts where the previous one
    ends), so no edit can leave the timeline inconsistent.

    Parameters
    ----------
    events : iterable of Event or str, or str
        The events, or text in token syntax (see :meth:`parse`).

    Raises
    ------
    TypeError
        If an item is not an event.

    See Also
    --------
    Texture : Voices in parallel (``v1 | v2``).

    Notes
    -----
    The voice algebra:

    ==========================  ================================================
    ``v + Interval``            transpose every pitch
    ``v1 + v2``, ``v + event``  concatenate
    ``v1 | v2``                 stack in parallel, giving a :class:`Texture`
    ``v * k``                   scale every duration by ``k`` (augmentation)
    ``v.repeat(n)``             repeat ``n`` times
    ``v.retrograde()``          reverse the order of events
    ``v.invert(axis)``          mirror pitches around ``axis``
    ``v[i]``, ``v[i:j]``        an event, or a sub-voice
    ``v.at(offset)``            the event sounding at an offset
    ``v.between(a, b)``         a time slice, clipping events at its edges
    ==========================  ================================================

    Laws (checked by property tests): ``(v + i) - i == v``, ``(v1 + v2).duration ==
    v1.duration + v2.duration``, ``(v * k).duration == v.duration * k``,
    ``v.retrograde().retrograde() == v`` and ``v.invert(a).invert(a) == v``.

    Examples
    --------
    >>> v = Voice("C4q D4e E4e F4h")
    >>> v.duration
    Duration(1, 1)
    >>> v + Interval("P5")
    Voice('G4q A4e B4e C5h')
    >>> v * Fraction(1, 2)
    Voice('C4e D4s E4s F4q')
    >>> v.offsets[2], v.at(Offset(1, 2))
    (Offset(3, 8), Note('F4', 'h'))
    >>> v.retrograde() + v.repeat(2)[:1]
    Voice('F4h E4e D4e C4q C4q')
    """

    __slots__ = ("_events", "_starts")
    _events: tuple[Event, ...]
    _starts: tuple[Fraction, ...]

    def __init__(self, events: Iterable[Event | str] | str = ()) -> None:
        evs = _as_events(events)
        self._set("_events", evs)
        self._set(
            "_starts",
            tuple(itertools.accumulate((e.duration.value for e in evs), initial=Fraction(0))),
        )

    # ---- constructors
    @classmethod
    def parse(cls, text: str) -> Voice:
        """Create a voice from space-separated event tokens.

        A note is a pitch name followed by a duration (``"C#4q."``, ``"Bb3e(3:2)"``,
        ``"G4h+e"``), a rest is ``r`` followed by a duration (``"rq"``), and a chord is
        pitch names in angle brackets followed by a duration (``"<C4 E4 G4>h"``). A
        trailing ``^`` adds a fermata. Durations use :meth:`~musicai.theory.Duration.parse` syntax.

        Parameters
        ----------
        text : str
            The tokens.

        Returns
        -------
        Voice
            The voice.

        Raises
        ------
        ValueError
            If a token cannot be parsed.

        Examples
        --------
        >>> Voice.parse("G4q G4q A4q. B4e rq <G3 D4>h^")
        Voice('G4q G4q A4q. B4e rq <G3 D4>h^')
        """
        return cls(_tokens(text))

    @staticmethod
    def builder() -> VoiceBuilder:
        """Return a :class:`VoiceBuilder` for building a voice by appending.

        Returns
        -------
        VoiceBuilder
            An empty builder.

        Examples
        --------
        >>> b = Voice.builder()
        >>> b.note("D4", "q").rest("q").note("F#4", "h")
        VoiceBuilder(3 events, 1)
        >>> b.build()
        Voice('D4q rq F#4h')
        """
        return VoiceBuilder()

    # ---- basic properties
    @property
    def events(self) -> tuple[Event, ...]:
        """The events, in time order."""
        return self._events

    @property
    def duration(self) -> Duration:
        """Total length of the voice."""
        return Duration(self._starts[-1])

    @property
    def offsets(self) -> tuple[Offset, ...]:
        """Where each event starts."""
        return tuple(Offset(s) for s in self._starts[:-1])

    @property
    def notes(self) -> tuple[Note, ...]:
        """The :class:`Note` events, in order (rests and chords skipped)."""
        return tuple(e for e in self._events if isinstance(e, Note))

    @property
    def pitches(self) -> tuple[Pitch, ...]:
        """Every sounding pitch in order (a chord contributes its pitches, lowest first)."""
        return tuple(p for e in self._events for p in e.pitches)

    @property
    def is_monophonic(self) -> bool:
        """Whether the voice holds no :class:`ChordEvent`."""
        return not any(isinstance(e, ChordEvent) for e in self._events)

    def timed(self) -> Iterator[tuple[Offset, Event]]:
        """Iterate over ``(offset, event)`` pairs.

        Yields
        ------
        tuple of (Offset, Event)
            Each event with its start.

        Examples
        --------
        >>> [(o.value, e.token) for o, e in Voice("C4q D4h").timed()]
        [(Fraction(0, 1), 'C4q'), (Fraction(1, 4), 'D4h')]
        """
        for s, e in zip(self._starts, self._events, strict=False):
            yield Offset(s), e

    # ---- lookup and slicing
    def index_at(self, offset: Offset) -> int | None:
        """Return the index of the event sounding at an offset.

        Events occupy half-open spans ``[start, end)``.

        Parameters
        ----------
        offset : Offset
            A position.

        Returns
        -------
        int or None
            The index, or ``None`` outside the voice.

        Examples
        --------
        >>> v = Voice("C4q D4h")
        >>> v.index_at(Offset(1, 4)), v.index_at(Offset(1)), v.index_at(Offset(0))
        (1, None, 0)
        """
        o = offset.value
        if o < 0 or o >= self._starts[-1]:
            return None
        return bisect_right(self._starts, o) - 1

    def at(self, offset: Offset) -> Event | None:
        """Return the event sounding at an offset.

        Parameters
        ----------
        offset : Offset
            A position.

        Returns
        -------
        Event or None
            The event whose span ``[start, end)`` contains ``offset``.

        Examples
        --------
        >>> Voice("C4q D4h").at(Offset(1, 2))
        Note('D4', 'h')
        """
        i = self.index_at(offset)
        return None if i is None else self._events[i]

    def between(self, start: Offset, end: Offset) -> Voice:
        """Return the part of the voice between two offsets, clipping events at the edges.

        Parameters
        ----------
        start, end : Offset
            The span ``[start, end)``.

        Returns
        -------
        Voice
            A voice starting at offset 0. A clipped event keeps its pitches. Its lyric
            and articulations stay only on a piece that holds the event's start, and its
            fermata only on a piece that holds the event's end.

        Raises
        ------
        ValueError
            If ``end`` is before ``start``.

        Examples
        --------
        >>> Voice("C4h D4h E4h").between(Offset(1, 4), Offset(1))
        Voice('C4q D4h')
        >>> v = Voice("C4w^")
        >>> v.between(Offset(0), Offset(1, 2)), v.between(Offset(1, 2), Offset(1))
        (Voice('C4h'), Voice('C4h^'))
        """
        a, b = start.value, end.value
        if b < a:
            msg = f"end {end!r} is before start {start!r}"
            raise ValueError(msg)
        out: list[Event] = []
        for s, e in zip(self._starts, self._events, strict=False):
            lo, hi = max(s, a), min(s + e.duration.value, b)
            if hi > lo:
                out.append(_clip(e, hi - lo, has_start=lo == s, has_end=hi == s + e.duration.value))
        return Voice(out)

    @overload
    def __getitem__(self, index: int) -> Event: ...
    @overload
    def __getitem__(self, index: slice) -> Voice: ...
    def __getitem__(self, index: int | slice) -> Event | Voice:
        if isinstance(index, slice):
            return Voice(self._events[index])
        return self._events[index]

    def __len__(self) -> int:
        return len(self._events)

    def __iter__(self) -> Iterator[Event]:
        return iter(self._events)

    def __reversed__(self) -> Iterator[Event]:
        return reversed(self._events)

    def __contains__(self, item: object) -> bool:
        return item in self._events

    def __bool__(self) -> bool:
        return bool(self._events)

    # ---- editing (each returns a new voice)
    def with_event(self, index: int, event: Event | str) -> Voice:
        """Return the voice with one event replaced.

        Parameters
        ----------
        index : int
            Position of the event (negative counts from the end).
        event : Event or str
            The replacement, or its token.

        Returns
        -------
        Voice
            The edited voice.

        Examples
        --------
        >>> Voice("C4q D4q E4q").with_event(1, "Eb4q")
        Voice('C4q Eb4q E4q')
        """
        evs = list(self._events)
        evs[index] = _as_events([event])[0]
        return Voice(evs)

    def insert(self, index: int, event: Event | str) -> Voice:
        """Return the voice with an event inserted before ``index``.

        Parameters
        ----------
        index : int
            Where to insert, as in :meth:`list.insert`.
        event : Event or str
            The event, or its token.

        Returns
        -------
        Voice
            The longer voice.

        Examples
        --------
        >>> Voice("C4q E4q").insert(1, "D4q")
        Voice('C4q D4q E4q')
        """
        evs = list(self._events)
        evs.insert(index, _as_events([event])[0])
        return Voice(evs)

    def delete(self, index: int) -> Voice:
        """Return the voice without the event at ``index``.

        Parameters
        ----------
        index : int
            Position of the event.

        Returns
        -------
        Voice
            The shorter voice.

        Examples
        --------
        >>> Voice("C4q D4q E4q").delete(-1)
        Voice('C4q D4q')
        """
        evs = list(self._events)
        if not is_int(index):
            msg = f"index must be an integer, not {index!r}"
            raise TypeError(msg)
        if not -len(evs) <= index < len(evs):
            msg = f"index {index} is out of range for a voice of {len(evs)} events"
            raise IndexError(msg)
        del evs[index]
        return Voice(evs)

    def map(self, func: Callable[[Event], Event]) -> Voice:
        """Return the voice with ``func`` applied to every event.

        Parameters
        ----------
        func : callable
            A function from event to event.

        Returns
        -------
        Voice
            The mapped voice.

        Examples
        --------
        >>> Voice("C4q D4q").map(lambda e: e * 2)
        Voice('C4h D4h')
        """
        return Voice(func(e) for e in self._events)

    def map_pitches(self, func: Callable[[Pitch], Pitch]) -> Voice:
        """Return the voice with ``func`` applied to every pitch (rests unchanged).

        Parameters
        ----------
        func : callable
            A function from pitch to pitch.

        Returns
        -------
        Voice
            The mapped voice, rhythm unchanged. Chord pitches that land on the same pitch
            count once, and a chord left with one pitch becomes a note.

        Examples
        --------
        >>> Voice("C4q rq E4q").map_pitches(lambda p: p.respell(p.step + 1))
        Voice('Dbb4q rq Fb4q')
        """
        return Voice(_map_pitches(e, func) for e in self._events)

    def padded(self, length: Duration) -> Voice:
        """Return the voice extended with a rest to at least ``length``.

        Parameters
        ----------
        length : Duration
            The minimum length.

        Returns
        -------
        Voice
            The voice, unchanged if it is already long enough.

        Examples
        --------
        >>> Voice("C4q").padded(Duration(1))
        Voice('C4q rh.')
        """
        gap = length.value - self._starts[-1]
        return self if gap <= 0 else Voice((*self._events, Rest(Duration(gap))))

    def merge_rests(self) -> Voice:
        """Return the voice with consecutive rests joined into one.

        Returns
        -------
        Voice
            The voice with consecutive rests joined. A rest with a fermata ends its group:
            the fermata stays at the end of the joined rest, and a rest after it is kept apart.

        Examples
        --------
        >>> Voice("C4q rq re re D4q").merge_rests()
        Voice('C4q rh D4q')
        >>> Voice("rq rq^ rq").merge_rests()
        Voice('rh^ rq')
        """
        out: list[Event] = []
        for e in self._events:
            prev = out[-1] if out else None
            if isinstance(e, Rest) and isinstance(prev, Rest) and not prev.fermata:
                out[-1] = Rest(prev.duration + e.duration, fermata=e.fermata)
            else:
                out.append(e)
        return Voice(out)

    # ---- transformations
    def transpose(self, by: Interval | Rational, **kwargs: object) -> Voice:
        """Return the voice moved by an interval, or by semitones with a spelling.

        Parameters
        ----------
        by : Interval, int or Fraction
            The interval, or a number of semitones.
        **kwargs
            Passed on to :meth:`~musicai.theory.Pitch.transpose` (``spelling=``).

        Returns
        -------
        Voice
            The transposed voice.

        Examples
        --------
        >>> from musicai.theory import Spelling
        >>> Voice("C4q E4q").transpose(1, spelling=Spelling.FLATS)
        Voice('Db4q F4q')
        """
        return Voice(e.transpose(by, **kwargs) for e in self._events)

    def transpose_diatonic(self, steps: int, key: Key, *, keep_alterations: bool = True) -> Voice:
        """Return the voice moved by scale steps within a key.

        Parameters
        ----------
        steps : int
            Number of scale steps (negative is down).
        key : Key
            The key whose scale is used.
        keep_alterations : bool, default True
            Keep each note's chromatic alteration relative to the key.

        Returns
        -------
        Voice
            The transposed voice.

        Examples
        --------
        >>> from musicai.theory import Key
        >>> Voice("C4q D4q E4q").transpose_diatonic(2, Key("C major"))
        Voice('E4q F4q G4q')
        """
        return self.map_pitches(
            lambda p: p.transpose_diatonic(steps, key, keep_alterations=keep_alterations)
        )

    def invert(self, axis: Pitch | str) -> Voice:
        """Return the chromatic inversion around ``axis``: every interval from it flips.

        Parameters
        ----------
        axis : Pitch or str
            The pitch that stays fixed.

        Returns
        -------
        Voice
            The inverted voice (spelled intervals are mirrored exactly).

        Examples
        --------
        >>> Voice("C4q E4q G4q").invert("C4")
        Voice('C4q Ab3q F3q')
        """
        ax = axis if isinstance(axis, Pitch) else Pitch(axis)
        return self.map_pitches(lambda p: ax + (ax - p))

    def invert_diatonic(self, axis: Pitch | str, key: Key) -> Voice:
        """Return the inversion within a key: scale steps from ``axis`` flip.

        A chromatic alteration relative to the key flips too (a raised note becomes a
        lowered one).

        Parameters
        ----------
        axis : Pitch or str
            The pitch that stays fixed.
        key : Key
            The key whose scale is used.

        Returns
        -------
        Voice
            The inverted voice.

        Examples
        --------
        >>> from musicai.theory import Key
        >>> Voice("C4q E4q G4q").invert_diatonic("C4", Key("C major"))
        Voice('C4q A3q F3q')
        """
        ax = axis if isinstance(axis, Pitch) else Pitch(axis)

        def flip(p: Pitch) -> Pitch:
            target = ax.transpose_diatonic(
                ax.diatonic_number - p.diatonic_number, key, keep_alterations=False
            )
            rel = p.alter - key.alter_of(p.step)
            return Pitch(
                target.step, target.octave, Accidental.from_alter(key.alter_of(target.step) - rel)
            )

        return self.map_pitches(flip)

    def retrograde(self) -> Voice:
        """Return the voice backwards.

        Returns
        -------
        Voice
            The events in reverse order.

        Examples
        --------
        >>> Voice("C4q D4e E4e").retrograde()
        Voice('E4e D4e C4q')
        """
        return Voice(reversed(self._events))

    def repeat(self, times: int) -> Voice:
        """Return the voice repeated ``times`` times.

        Parameters
        ----------
        times : int
            Number of repetitions (0 gives an empty voice).

        Returns
        -------
        Voice
            The repeated voice.

        Raises
        ------
        ValueError
            If ``times`` is negative.

        Examples
        --------
        >>> Voice("C4e D4e").repeat(3)
        Voice('C4e D4e C4e D4e C4e D4e')
        """
        if not is_int(times) or times < 0:
            msg = f"times must be a non-negative int, got {times!r}"
            raise ValueError(msg)
        return Voice(self._events * times)

    # ---- operators
    def __add__(self, other: object) -> Voice:
        if isinstance(other, Interval):
            return Voice(e + other for e in self._events)
        if isinstance(other, Voice):
            return Voice(self._events + other._events)
        if isinstance(other, Event):
            return Voice((*self._events, other))
        return NotImplemented

    def __radd__(self, other: object) -> Voice:
        if isinstance(other, Event):
            return Voice((other, *self._events))
        return NotImplemented

    def __sub__(self, other: Interval) -> Voice:
        if isinstance(other, Interval):
            return self + (-other)
        return NotImplemented

    def __mul__(self, other: Rational) -> Voice:
        if is_exact(other):
            k = as_fraction(other, what="factor")
            if k <= 0:
                msg = f"durations can only be scaled by a positive number, got {k}"
                raise ValueError(msg)
            return Voice(e * k for e in self._events)
        return NotImplemented

    def __rmul__(self, other: Rational) -> Voice:
        return self.__mul__(other)

    def __or__(self, other: object) -> Texture:
        from musicai.score.texture import Texture  # noqa: PLC0415

        if isinstance(other, Voice):
            return Texture([self, other])
        if isinstance(other, Texture):
            return Texture([self, *other.voices])
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Voice):
            return self._events == other._events
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Voice, self._events))

    def __str__(self) -> str:
        return " ".join(e.token for e in self._events)

    def __repr__(self) -> str:
        plain = all(
            not (isinstance(e, _Sounding) and (e.articulations or e.lyric)) for e in self._events
        )
        if plain:
            return f"Voice({str(self)!r})"
        return f"Voice({list(self._events)!r})"

    def __reduce__(self) -> tuple[type[Voice], tuple[tuple[Event, ...]]]:
        return (Voice, (self._events,))


class VoiceBuilder:
    """A mutable helper that collects events and then builds a frozen :class:`Voice`.

    Appending is amortized constant time, unlike repeated ``voice + event``.

    Examples
    --------
    >>> b = VoiceBuilder()
    >>> for name in ["C4", "D4", "E4"]:
    ...     _ = b.note(name, "e")
    >>> b.rest("e.").chord("C4 E4 G4", "s")
    VoiceBuilder(5 events, 5/8)
    >>> b.build()
    Voice('C4e D4e E4e re. <C4 E4 G4>s')
    """

    def __init__(self) -> None:
        self._events: list[Event] = []
        self._length = Fraction(0)

    def append(self, event: Event | str) -> VoiceBuilder:
        """Append an event (or its token) and return the builder.

        Parameters
        ----------
        event : Event or str
            The event.

        Returns
        -------
        VoiceBuilder
            ``self``, for chaining.

        Examples
        --------
        >>> VoiceBuilder().append("G4q").append(Rest("q")).build()
        Voice('G4q rq')
        """
        e = _as_events([event])[0]
        self._events.append(e)
        self._length += e.duration.value
        return self

    def extend(self, events: Iterable[Event | str]) -> VoiceBuilder:
        """Append several events and return the builder.

        Parameters
        ----------
        events : iterable of Event or str
            The events.

        Returns
        -------
        VoiceBuilder
            ``self``, for chaining.

        Examples
        --------
        >>> VoiceBuilder().extend(Voice("C4q D4q")).extend(["E4h"]).build()
        Voice('C4q D4q E4h')
        """
        for e in events:
            self.append(e)
        return self

    def note(
        self, pitch: Pitch | str, duration: Duration | str | Rational, **kwargs: object
    ) -> VoiceBuilder:
        """Append a :class:`Note` and return the builder.

        Parameters
        ----------
        pitch : Pitch or str
            The pitch.
        duration : Duration, str, int or Fraction
            The length.
        **kwargs
            Passed on to :class:`Note` (``fermata=``, ``lyric=``, ``articulations=``).

        Returns
        -------
        VoiceBuilder
            ``self``, for chaining.

        Examples
        --------
        >>> VoiceBuilder().note("A4", "h", fermata=True).build()
        Voice('A4h^')
        """
        return self.append(Note(pitch, duration, **kwargs))  # type: ignore[arg-type]

    def rest(self, duration: Duration | str | Rational, *, fermata: bool = False) -> VoiceBuilder:
        """Append a :class:`Rest` and return the builder.

        Parameters
        ----------
        duration : Duration, str, int or Fraction
            The length.
        fermata : bool, default False
            Whether the rest carries a fermata.

        Returns
        -------
        VoiceBuilder
            ``self``, for chaining.

        Examples
        --------
        >>> VoiceBuilder().rest("w").build()
        Voice('rw')
        >>> VoiceBuilder().note("C4", "h").rest("h", fermata=True).build()
        Voice('C4h rh^')
        """
        return self.append(Rest(duration, fermata=fermata))

    def chord(
        self,
        pitches: Chord | Iterable[Pitch | str] | str,
        duration: Duration | str | Rational,
        **kwargs: object,
    ) -> VoiceBuilder:
        """Append a :class:`ChordEvent` and return the builder.

        Parameters
        ----------
        pitches : Chord, iterable of Pitch or str, or str
            The chord.
        duration : Duration, str, int or Fraction
            The length.
        **kwargs
            Passed on to :class:`ChordEvent`.

        Returns
        -------
        VoiceBuilder
            ``self``, for chaining.

        Examples
        --------
        >>> VoiceBuilder().chord("G3 B3 D4", "h").build()
        Voice('<G3 B3 D4>h')
        """
        return self.append(ChordEvent(pitches, duration, **kwargs))  # type: ignore[arg-type]

    @property
    def duration(self) -> Duration:
        """Total length so far."""
        return Duration(self._length)

    def __len__(self) -> int:
        return len(self._events)

    def build(self) -> Voice:
        """Return the frozen voice (the builder can keep being used).

        Returns
        -------
        Voice
            A voice holding the events appended so far.

        Examples
        --------
        >>> VoiceBuilder().note("C4", "w").build().duration
        Duration(1, 1)
        """
        return Voice(self._events)

    def __repr__(self) -> str:
        return f"VoiceBuilder({len(self._events)} events, {self._length})"
