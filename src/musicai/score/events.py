"""Events: notes, rests and chords with durations, the items a :class:`Voice` holds.

Events are immutable values. They know their length but not their position: a voice
derives every event's offset from the lengths before it.
"""

from __future__ import annotations

import enum
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Self, overload

from musicai.theory._immutable import Immutable, Rational, as_fraction, is_exact
from musicai.theory.chord import Chord
from musicai.theory.duration import Duration
from musicai.theory.interval import Interval
from musicai.theory.pitch import Pitch, Step

if TYPE_CHECKING:
    from musicai.score.voice import Voice

__all__ = ["Articulation", "ChordEvent", "Event", "Note", "Rest"]


class Articulation(enum.Enum):
    """Articulation marks on a note or chord.

    Each member's value is its MusicXML element name.

    Examples
    --------
    >>> Articulation.STACCATO.value
    'staccato'
    >>> Articulation("strong-accent")
    <Articulation.MARCATO: 'strong-accent'>
    """

    ACCENT = "accent"
    MARCATO = "strong-accent"
    STACCATO = "staccato"
    STACCATISSIMO = "staccatissimo"
    TENUTO = "tenuto"
    DETACHED_LEGATO = "detached-legato"
    SPICCATO = "spiccato"
    STRESS = "stress"
    UNSTRESS = "unstress"


def _as_duration(value: Duration | str | Rational) -> Duration:
    if isinstance(value, Duration):
        return value
    if isinstance(value, str):
        return Duration.parse(value)
    return Duration(as_fraction(value, what="duration"))


def _as_marks(marks: Iterable[object]) -> frozenset[Articulation]:
    out: set[Articulation] = set()
    for m in marks:
        if not isinstance(m, Articulation):
            msg = f"articulations must be Articulation members, got {m!r}"
            raise TypeError(msg)
        out.add(m)
    return frozenset(out)


def _token_duration(d: Duration) -> str:
    """Spell a duration as token letters, or as a fraction when it cannot be written.

    The fraction form keeps ``repr`` and ``str`` from raising (audit finding S2); it is
    accepted by ``Note("C4", "1365/4096")`` but not inside a voice token string.
    """
    try:
        return "+".join(str(v) for v in d.spell())
    except ValueError:
        return str(d.value)


class Event(Immutable):
    """Base class of everything a voice holds: something that lasts a positive duration.

    Subclasses are :class:`Note`, :class:`Rest` and :class:`ChordEvent`. Events support
    ``event + Interval`` (transpose; a rest is unchanged), ``event * k`` (scale the duration)
    and ``event + event`` (a two-event :class:`~musicai.score.Voice`).

    Examples
    --------
    >>> n = Note("C4", "q")
    >>> isinstance(n, Event), n.duration
    (True, Duration(1, 4))
    >>> n + Interval("P5")
    Note('G4', 'q')
    >>> n * 2
    Note('C4', 'h')
    """

    __slots__ = ("_duration",)
    _duration: Duration

    def _init_duration(self, duration: Duration | str | Rational) -> None:
        d = _as_duration(duration)
        if d.value <= 0:
            msg = f"an event's duration must be positive, got {d.value}"
            raise ValueError(msg)
        self._set("_duration", d)

    @property
    def duration(self) -> Duration:
        """How long the event lasts."""
        return self._duration

    @property
    def pitches(self) -> tuple[Pitch, ...]:
        """The pitches the event sounds, lowest first (empty for a rest)."""
        return ()

    @property
    def is_rest(self) -> bool:
        """Whether the event is a rest."""
        return False

    @property
    def token(self) -> str:
        """The event in :meth:`Voice.parse` syntax, such as ``"C#4q."`` or ``"rh"``."""
        raise NotImplementedError

    def with_duration(self, duration: Duration | str | Rational) -> Self:
        """Return a copy with a new duration and everything else unchanged.

        Parameters
        ----------
        duration : Duration, str, int or Fraction
            The new length (a string is parsed by :meth:`~musicai.theory.Duration.parse`).

        Returns
        -------
        Event
            The same kind of event.

        Examples
        --------
        >>> Note("A4", "q").with_duration("e.")
        Note('A4', 'e.')
        """
        raise NotImplementedError

    def transpose(self, by: Interval | Rational, **kwargs: object) -> Self:
        """Return the event moved by an interval, or by semitones with a spelling.

        Parameters
        ----------
        by : Interval, int or Fraction
            The interval, or a number of semitones.
        **kwargs
            Passed on to :meth:`~musicai.theory.Pitch.transpose` (``spelling=``).

        Returns
        -------
        Event
            The transposed event (a rest is returned unchanged).

        Examples
        --------
        >>> Note("C4", "q").transpose(3)
        Note('D#4', 'q')
        >>> from musicai.theory import Spelling
        >>> Note("C4", "q").transpose(3, spelling=Spelling.FLATS)
        Note('Eb4', 'q')
        """
        return self

    @overload
    def __add__(self, other: Interval) -> Self: ...
    @overload
    def __add__(self, other: Event) -> Voice: ...
    def __add__(self, other: Interval | Event) -> Self | Voice:
        if isinstance(other, Interval):
            return self.transpose(other)
        if isinstance(other, Event):
            from musicai.score.voice import Voice  # noqa: PLC0415

            return Voice([self, other])
        return NotImplemented

    def __sub__(self, other: Interval) -> Self:
        if isinstance(other, Interval):
            return self.transpose(-other)
        return NotImplemented

    def __mul__(self, other: Rational) -> Self:
        if is_exact(other):
            return self.with_duration(self._duration * other)
        return NotImplemented

    def __rmul__(self, other: Rational) -> Self:
        return self.__mul__(other)

    def _key(self) -> tuple[object, ...]:
        raise NotImplementedError

    def __eq__(self, other: object) -> bool:
        if type(self) is type(other):
            return self._key() == other._key()
        if isinstance(other, Event):
            return False
        return NotImplemented

    def __hash__(self) -> int:
        return hash((type(self), self._key()))


class _Sounding(Event):
    """Shared state of events that sound: articulations, fermata and lyric (internal)."""

    __slots__ = ("_articulations", "_fermata", "_lyric")
    _articulations: frozenset[Articulation]
    _fermata: bool
    _lyric: str | None

    def _init_marks(
        self, articulations: Iterable[Articulation], fermata: bool, lyric: str | None
    ) -> None:
        self._set("_articulations", _as_marks(articulations))
        self._set("_fermata", bool(fermata))
        self._set("_lyric", lyric if lyric else None)

    @property
    def articulations(self) -> frozenset[Articulation]:
        """The articulation marks."""
        return self._articulations

    @property
    def fermata(self) -> bool:
        """Whether the event carries a fermata (a phrase end in chorales)."""
        return self._fermata

    @property
    def lyric(self) -> str | None:
        """The lyric syllable sung on this event, if any."""
        return self._lyric

    def _marks_repr(self) -> str:
        out = ""
        if self._articulations:
            names = ", ".join(
                f"Articulation.{a.name}" for a in sorted(self._articulations, key=lambda a: a.name)
            )
            out += f", articulations={{{names}}}"
        if self._fermata:
            out += ", fermata=True"
        if self._lyric is not None:
            out += f", lyric={self._lyric!r}"
        return out

    def _marks_key(self) -> tuple[object, ...]:
        return (self._articulations, self._fermata, self._lyric)


class Note(_Sounding):
    """A single pitch held for a duration.

    Parameters
    ----------
    pitch : Pitch or str
        The pitch, or its name (``"F#4"``).
    duration : Duration, str, int or Fraction
        The length; strings are parsed by :meth:`~musicai.theory.Duration.parse`
        (``"q."``, ``"e(3:2)"``).
    articulations : iterable of Articulation, optional
        Articulation marks.
    fermata : bool, default False
        Whether the note carries a fermata.
    lyric : str, optional
        A lyric syllable.

    Raises
    ------
    ValueError
        If the duration is not positive.

    See Also
    --------
    Rest, ChordEvent : The other events.

    Notes
    -----
    Notes do not store ties. A tie in a score is notation for one longer sounding note,
    and :meth:`Score.measures` writes ties wherever a note crosses a bar line or needs
    more than one written value.

    Examples
    --------
    >>> Note("Bb3", "h.")
    Note('Bb3', 'h.')
    >>> Note("G4", "q", fermata=True).fermata
    True
    >>> Note("C5", "e") - Interval("m3")
    Note('A4', 'e')
    """

    __slots__ = ("_pitch",)
    _pitch: Pitch

    def __init__(
        self,
        pitch: Pitch | str,
        duration: Duration | str | Rational,
        *,
        articulations: Iterable[Articulation] = (),
        fermata: bool = False,
        lyric: str | None = None,
    ) -> None:
        self._set("_pitch", pitch if isinstance(pitch, Pitch) else Pitch(pitch))
        self._init_duration(duration)
        self._init_marks(articulations, fermata, lyric)

    @property
    def pitch(self) -> Pitch:
        """The pitch."""
        return self._pitch

    @property
    def pitches(self) -> tuple[Pitch, ...]:
        """The pitch, as a one-element tuple."""
        return (self._pitch,)

    @property
    def token(self) -> str:
        """The note in :meth:`Voice.parse` syntax (fermata as a trailing ``^``)."""
        return f"{self._pitch.name}{_token_duration(self._duration)}" + (
            "^" if self._fermata else ""
        )

    def _replace(self, **changes: object) -> Note:
        kw: dict[str, object] = {
            "pitch": self._pitch,
            "duration": self._duration,
            "articulations": self._articulations,
            "fermata": self._fermata,
            "lyric": self._lyric,
        }
        kw.update(changes)
        return Note(**kw)  # type: ignore[arg-type]

    def with_duration(self, duration: Duration | str | Rational) -> Note:
        """Return the note with a new duration.

        Parameters
        ----------
        duration : Duration, str, int or Fraction
            The new length.

        Returns
        -------
        Note
            The note, re-timed.

        Examples
        --------
        >>> Note("E4", "q", fermata=True).with_duration("h")
        Note('E4', 'h', fermata=True)
        """
        return self._replace(duration=_as_duration(duration))

    def with_pitch(self, pitch: Pitch | str) -> Note:
        """Return the note with a new pitch.

        Parameters
        ----------
        pitch : Pitch or str
            The new pitch.

        Returns
        -------
        Note
            The note, re-pitched.

        Examples
        --------
        >>> Note("E4", "q").with_pitch("Eb4")
        Note('Eb4', 'q')
        """
        return self._replace(pitch=pitch if isinstance(pitch, Pitch) else Pitch(pitch))

    def transpose(self, by: Interval | Rational, **kwargs: object) -> Note:
        """Return the note moved by an interval, or by semitones with a spelling.

        Parameters
        ----------
        by : Interval, int or Fraction
            The interval, or a number of semitones.
        **kwargs
            Passed on to :meth:`~musicai.theory.Pitch.transpose` (``spelling=``).

        Returns
        -------
        Note
            The transposed note.

        Examples
        --------
        >>> Note("F4", "q").transpose(Interval("-M2"))
        Note('Eb4', 'q')
        """
        return self._replace(pitch=self._pitch.transpose(by, **kwargs))  # type: ignore[arg-type]

    def _key(self) -> tuple[object, ...]:
        return (self._pitch, self._duration, *self._marks_key())

    def __repr__(self) -> str:
        return (
            f"Note({self._pitch.name!r}, {_token_duration(self._duration)!r}{self._marks_repr()})"
        )

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_note, (self._pitch, self._duration, *self._marks_key()))


def _rebuild_note(
    pitch: Pitch,
    duration: Duration,
    articulations: frozenset[Articulation],
    fermata: bool,
    lyric: str | None,
) -> Note:
    return Note(pitch, duration, articulations=articulations, fermata=fermata, lyric=lyric)


class Rest(Event):
    """Silence for a duration.

    Parameters
    ----------
    duration : Duration, str, int or Fraction
        The length.
    fermata : bool, default False
        Whether the rest carries a fermata.

    Raises
    ------
    ValueError
        If the duration is not positive.

    Examples
    --------
    >>> Rest("h")
    Rest('h')
    >>> Rest("q") + Interval("P5")         # transposing a rest changes nothing
    Rest('q')
    >>> Rest("q").is_rest
    True
    """

    __slots__ = ("_fermata",)
    _fermata: bool

    def __init__(self, duration: Duration | str | Rational, *, fermata: bool = False) -> None:
        self._init_duration(duration)
        self._set("_fermata", bool(fermata))

    @property
    def fermata(self) -> bool:
        """Whether the rest carries a fermata."""
        return self._fermata

    @property
    def is_rest(self) -> bool:
        """Always ``True``."""
        return True

    @property
    def token(self) -> str:
        """The rest in :meth:`Voice.parse` syntax (``"r"`` plus the duration)."""
        return f"r{_token_duration(self._duration)}" + ("^" if self._fermata else "")

    def with_duration(self, duration: Duration | str | Rational) -> Rest:
        """Return the rest with a new duration.

        Parameters
        ----------
        duration : Duration, str, int or Fraction
            The new length.

        Returns
        -------
        Rest
            The re-timed rest.

        Examples
        --------
        >>> Rest("q").with_duration("w")
        Rest('w')
        """
        return Rest(_as_duration(duration), fermata=self._fermata)

    def _key(self) -> tuple[object, ...]:
        return (self._duration, self._fermata)

    def __repr__(self) -> str:
        extra = ", fermata=True" if self._fermata else ""
        return f"Rest({_token_duration(self._duration)!r}{extra})"

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_rest, (self._duration, self._fermata))


def _rebuild_rest(duration: Duration, fermata: bool) -> Rest:
    return Rest(duration, fermata=fermata)


def _spellings(pitch: Pitch) -> list[Pitch]:
    """Return the other spellings of a pitch, the simplest accidentals first."""
    out = []
    for step in Step:
        try:
            other = pitch.respell(step)
        except ValueError:
            continue
        if other != pitch:
            out.append(other)
    return sorted(out, key=lambda p: abs(p.semitones - Pitch(p.step, octave=p.octave).semitones))


class ChordEvent(_Sounding):
    """Several pitches struck together and held for one duration.

    Parameters
    ----------
    chord : Chord, iterable of Pitch or str, or str
        The pitches, as a :class:`~musicai.theory.Chord` or anything ``Chord`` accepts
        (``"C4 E4 G4"``).
    duration : Duration, str, int or Fraction
        The length.
    articulations : iterable of Articulation, optional
        Articulation marks.
    fermata : bool, default False
        Whether the chord carries a fermata.
    lyric : str, optional
        A lyric syllable.

    Raises
    ------
    ValueError
        If the duration is not positive or there are fewer than two different pitches
        (a single pitch is a :class:`Note`).

    Notes
    -----
    A pitch given more than once is kept once, without a warning: imported files spell a
    unison between two voices on one staff as a chord with a doubled pitch. Only exact
    repeats are dropped, so an enharmonic pair such as ``"C#4 Db4"`` stays two pitches.

    Examples
    --------
    >>> c = ChordEvent("C4 E4 G4", "h")
    >>> c
    ChordEvent('C4 E4 G4', 'h')
    >>> c.chord.quality.name
    'MAJOR'
    >>> (c + Interval("M2")).pitches
    (Pitch('D4'), Pitch('F#4'), Pitch('A4'))
    >>> ChordEvent("C4 C4 G4", "h")
    ChordEvent('C4 G4', 'h')
    """

    __slots__ = ("_chord",)
    _chord: Chord

    def __init__(
        self,
        chord: Chord | Iterable[Pitch | str] | str,
        duration: Duration | str | Rational,
        *,
        articulations: Iterable[Articulation] = (),
        fermata: bool = False,
        lyric: str | None = None,
    ) -> None:
        c = chord if isinstance(chord, Chord) else Chord(chord)
        distinct = tuple(dict.fromkeys(c.pitches))
        if len(distinct) < len(c.pitches):
            c = Chord(distinct)
        if len(distinct) < 2:
            # A one-pitch chord is a note; allowing it made such voices non-monophonic and
            # broke round trips through MusicXML (audit finding S1).
            msg = (
                f"a ChordEvent needs at least two different pitches, got {len(distinct)}; "
                "use a Note"
            )
            raise ValueError(msg)
        self._set("_chord", c)
        self._init_duration(duration)
        self._init_marks(articulations, fermata, lyric)

    @property
    def chord(self) -> Chord:
        """The chord."""
        return self._chord

    @property
    def pitches(self) -> tuple[Pitch, ...]:
        """The chord's pitches, lowest first."""
        return self._chord.pitches

    @property
    def token(self) -> str:
        """The chord in :meth:`Voice.parse` syntax (``"<C4 E4 G4>h"``)."""
        names = " ".join(p.name for p in self._chord.pitches)
        return f"<{names}>{_token_duration(self._duration)}" + ("^" if self._fermata else "")

    def _replace(self, **changes: object) -> ChordEvent:
        kw: dict[str, object] = {
            "chord": self._chord,
            "duration": self._duration,
            "articulations": self._articulations,
            "fermata": self._fermata,
            "lyric": self._lyric,
        }
        kw.update(changes)
        return ChordEvent(**kw)  # type: ignore[arg-type]

    def with_duration(self, duration: Duration | str | Rational) -> ChordEvent:
        """Return the chord with a new duration.

        Parameters
        ----------
        duration : Duration, str, int or Fraction
            The new length.

        Returns
        -------
        ChordEvent
            The re-timed chord.

        Examples
        --------
        >>> ChordEvent("G3 B3 D4", "q").with_duration("h")
        ChordEvent('G3 B3 D4', 'h')
        """
        return self._replace(duration=_as_duration(duration))

    def transpose(self, by: Interval | Rational, **kwargs: object) -> ChordEvent:
        """Return the chord with every pitch moved by an interval or by semitones.

        Parameters
        ----------
        by : Interval, int or Fraction
            The interval, or a number of semitones.
        **kwargs
            Passed on to :meth:`~musicai.theory.Pitch.transpose` (``spelling=``).

        Returns
        -------
        ChordEvent
            The transposed chord.

        Examples
        --------
        >>> ChordEvent("C4 E4 G4", "q").transpose(Interval("m3"))
        ChordEvent('Eb4 G4 Bb4', 'q')
        """
        new: list[Pitch] = []
        for p in self._chord.pitches:
            q = p.transpose(by, **kwargs)  # type: ignore[arg-type]
            if q in new:
                # Respelling merged two enharmonic pitches (Bbb and Cbbb both become A):
                # spell this one on another letter so that every pitch of the chord stays.
                q = next((r for r in _spellings(q) if r not in new), q)
            new.append(q)
        return self._replace(chord=Chord(new))

    def _key(self) -> tuple[object, ...]:
        return (self._chord, self._duration, *self._marks_key())

    def __repr__(self) -> str:
        names = " ".join(p.name for p in self._chord.pitches)
        return f"ChordEvent({names!r}, {_token_duration(self._duration)!r}{self._marks_repr()})"

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_chord_event, (self._chord, self._duration, *self._marks_key()))


def _rebuild_chord_event(
    chord: Chord,
    duration: Duration,
    articulations: frozenset[Articulation],
    fermata: bool,
    lyric: str | None,
) -> ChordEvent:
    return ChordEvent(chord, duration, articulations=articulations, fermata=fermata, lyric=lyric)


_TOKEN_RE = re.compile(
    r"^(?:(?P<rest>[rR])|<(?P<chord>[^>]+)>|(?P<pitch>[A-Ga-g][^\d<>^-]*-?\d+))"
    r"(?P<dur>[^^]+)(?P<fermata>\^)?$"
)


def _parse_event(token: str) -> Event:
    """Parse one event in :meth:`Voice.parse` syntax.

    Parameters
    ----------
    token : str
        A note (``"F#4q."``), a rest (``"rh"``) or a chord (``"<C4 E4 G4>w"``), with an
        optional trailing ``^`` for a fermata.

    Returns
    -------
    Event
        The parsed event.

    Raises
    ------
    ValueError
        If the token cannot be parsed.

    Examples
    --------
    >>> _parse_event("Eb4e.")
    Note('Eb4', 'e.')
    >>> _parse_event("<G3 B3 D4>h^")
    ChordEvent('G3 B3 D4', 'h', fermata=True)
    """
    m = _TOKEN_RE.match(token.strip())
    if m is None:
        msg = f"cannot parse event {token!r}"
        raise ValueError(msg)
    dur = Duration.parse(m["dur"])
    fermata = m["fermata"] is not None
    if m["rest"]:
        return Rest(dur, fermata=fermata)
    if m["chord"]:
        return ChordEvent(m["chord"], dur, fermata=fermata)
    return Note(m["pitch"], dur, fermata=fermata)
