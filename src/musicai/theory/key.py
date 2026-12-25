"""Modes, scales, keys and scale degrees.

>>> from musicai.theory import Key, Pitch
>>> k = Key("D major")
>>> k.signature
2
>>> [str(n) for n in k.scale]
['D', 'E', 'F#', 'G', 'A', 'B', 'C#']
>>> k.degree_of(Pitch("G4"))
ScaleDegree(4)
>>> Key("c minor").spell(Fraction(71))     # the leading tone is B, not C-flat
Pitch('B4')
"""

from __future__ import annotations

import enum
import itertools
import math
import re
from bisect import bisect_right
from collections.abc import Iterator, Mapping, Sequence
from fractions import Fraction
from typing import TYPE_CHECKING

from musicai.theory._immutable import Immutable, Rational, as_fraction, as_int, is_int
from musicai.theory.duration import Offset
from musicai.theory.interval import Interval
from musicai.theory.pitch import Accidental, Pitch, PitchName, Spelling, Step

if TYPE_CHECKING:
    from musicai.theory.chord import Chord

__all__ = ["Key", "KeyMap", "Mode", "Scale", "ScaleDegree"]

_MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)
_DEGREE_FIFTHS = (0, 2, 4, -1, 1, 3, 5)


class Mode(enum.Enum):
    """The seven diatonic modes.

    Each member's value is its rotation of the major scale (major = 0, dorian = 1, ...).
    ``IONIAN`` and ``AEOLIAN`` are aliases of ``MAJOR`` and ``MINOR``.

    Examples
    --------
    >>> Mode.DORIAN.intervals[2]
    Interval('m3')
    >>> Mode.AEOLIAN is Mode.MINOR
    True
    >>> Mode.parse("lydian").signature_offset
    1
    """

    MAJOR = 0
    DORIAN = 1
    PHRYGIAN = 2
    LYDIAN = 3
    MIXOLYDIAN = 4
    MINOR = 5
    LOCRIAN = 6
    IONIAN = 0
    AEOLIAN = 5

    @property
    def intervals(self) -> tuple[Interval, ...]:
        """The mode's intervals above the tonic, from P1 to the seventh."""
        r = self.value
        base = _MAJOR_STEPS[r]
        return tuple(
            Interval.from_steps(k, (_MAJOR_STEPS[(r + k) % 7] - base) % 12) for k in range(7)
        )

    @property
    def signature_offset(self) -> int:
        """Key signature relative to the major key on the same tonic, in fifths."""
        return -_DEGREE_FIFTHS[self.value]

    @classmethod
    def parse(cls, text: str) -> Mode:
        """Parse a mode name (case-insensitive), including ``"ionian"`` and ``"aeolian"``.

        Parameters
        ----------
        text : str
            The mode name.

        Returns
        -------
        Mode
            The mode.

        Raises
        ------
        ValueError
            If the name is not a mode.

        Examples
        --------
        >>> Mode.parse("Minor")
        <Mode.MINOR: 5>
        """
        try:
            return cls[text.strip().upper()]
        except KeyError:
            msg = f"unknown mode {text!r}"
            raise ValueError(msg) from None


class ScaleDegree(Immutable):
    """A scale degree (1–7), optionally altered, independent of any particular key.

    Scale degrees are points on a cycle of seven. Adding an int moves by scale steps, and
    subtracting two degrees gives the steps up from one to the other. A move lands on the
    plain degree of the scale, so the alteration is dropped. Adding 0 is no move and returns
    the degree unchanged.

    Parameters
    ----------
    number : int
        The degree, 1 to 7.
    alter : int or Fraction, default 0
        Chromatic alteration relative to the key's scale (``-1`` for ♭6, ``1`` for ♯4).

    Raises
    ------
    ValueError
        If ``number`` is outside 1 to 7.

    Examples
    --------
    >>> ScaleDegree(7) + 1
    ScaleDegree(1)
    >>> ScaleDegree(4, 1) + 1, ScaleDegree(4, 1) + 0
    (ScaleDegree(5), ScaleDegree(4, Fraction(1, 1)))
    >>> ScaleDegree(5) - ScaleDegree(1)
    4
    >>> str(ScaleDegree(6, -1))
    'b6'
    """

    __slots__ = ("_alter", "_number")
    _number: int
    _alter: Fraction

    def __init__(self, number: int, alter: Rational = 0) -> None:
        if not 1 <= as_int(number, what="number") <= 7:
            msg = f"scale degrees are 1 to 7, got {number}"
            raise ValueError(msg)
        self._set("_number", number)
        self._set("_alter", as_fraction(alter, what="alter"))

    @property
    def number(self) -> int:
        """The degree, 1 to 7."""
        return self._number

    @property
    def alter(self) -> Fraction:
        """Chromatic alteration relative to the key's scale."""
        return self._alter

    def __add__(self, steps: int) -> ScaleDegree:
        if is_int(steps):
            if steps == 0:
                return self
            return ScaleDegree((self._number - 1 + steps) % 7 + 1)
        return NotImplemented

    def __sub__(self, other: ScaleDegree) -> int:
        if isinstance(other, ScaleDegree):
            return (self._number - other._number) % 7
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, ScaleDegree):
            return (self._number, self._alter) == (other._number, other._alter)
        return NotImplemented

    def __hash__(self) -> int:
        return hash((ScaleDegree, self._number, self._alter))

    def __repr__(self) -> str:
        return f"ScaleDegree({self._number}{f', {self._alter!r}' if self._alter else ''})"

    def __str__(self) -> str:
        if not self._alter:
            return str(self._number)
        try:
            acc = Accidental.from_alter(self._alter).text
        except ValueError:  # beyond the named accidentals (audit finding T4)
            whole, rest = divmod(abs(self._alter), 1)
            if rest:
                return f"{self._number}{'+' if self._alter > 0 else ''}{self._alter}"
            acc = ("#" if self._alter > 0 else "b") * int(whole)
        return f"{acc}{self._number}"

    def __reduce__(self) -> tuple[type[ScaleDegree], tuple[int, Fraction]]:
        return (ScaleDegree, (self._number, self._alter))


class Scale(Immutable):
    """A spelled scale: a tonic and the intervals of its degrees above the tonic.

    Parameters
    ----------
    tonic : PitchName or str
        The first degree.
    intervals : sequence of Interval
        Ascending intervals above the tonic within one octave, starting with P1.

    Raises
    ------
    ValueError
        If the intervals do not start with P1 or do not ascend within an octave, or a
        degree needs an accidental beyond the named ones (a scale on ``D#+``, say).

    Examples
    --------
    >>> s = Scale.harmonic_minor("A")
    >>> [str(n) for n in s]
    ['A', 'B', 'C', 'D', 'E', 'F', 'G#']
    >>> s.degree(7), s.degree(8)
    (PitchName('G#'), PitchName('A'))
    >>> [str(p) for p in Scale.major("Eb").pitches(4)][:3]
    ['Eb4', 'F4', 'G4']
    """

    __slots__ = ("_intervals", "_tonic")
    _tonic: PitchName
    _intervals: tuple[Interval, ...]

    def __init__(self, tonic: PitchName | str, intervals: Sequence[Interval]) -> None:
        t = tonic if isinstance(tonic, PitchName) else PitchName(tonic)
        ivs = tuple(intervals)
        if not ivs or ivs[0] != Interval("P1"):
            msg = "a scale's intervals start with P1"
            raise ValueError(msg)
        if any(not (a < b) for a, b in itertools.pairwise(ivs)) or ivs[-1] >= Interval("P8"):
            msg = "a scale's intervals must ascend within one octave"
            raise ValueError(msg)
        try:  # spell every degree now, not on first use (audit finding T2)
            for i in ivs:
                t + i
        except ValueError as exc:
            msg = f"the scale on {t} cannot be spelled: {exc}"
            raise ValueError(msg) from None
        self._set("_tonic", t)
        self._set("_intervals", ivs)

    @classmethod
    def from_mode(cls, tonic: PitchName | str, mode: Mode) -> Scale:
        """Return the diatonic scale of a mode.

        Parameters
        ----------
        tonic : PitchName or str
            The tonic.
        mode : Mode
            The mode.

        Returns
        -------
        Scale
            The scale.

        Examples
        --------
        >>> [str(n) for n in Scale.from_mode("D", Mode.DORIAN)]
        ['D', 'E', 'F', 'G', 'A', 'B', 'C']
        """
        return cls(tonic, mode.intervals)

    @classmethod
    def major(cls, tonic: PitchName | str) -> Scale:
        """Return the major scale on a tonic.

        Parameters
        ----------
        tonic : PitchName or str
            The tonic.

        Returns
        -------
        Scale
            The major scale.

        Examples
        --------
        >>> Scale.major("F").degree(4)
        PitchName('Bb')
        """
        return cls.from_mode(tonic, Mode.MAJOR)

    @classmethod
    def natural_minor(cls, tonic: PitchName | str) -> Scale:
        """Return the natural minor scale on a tonic.

        Parameters
        ----------
        tonic : PitchName or str
            The tonic.

        Returns
        -------
        Scale
            The natural minor scale.

        Examples
        --------
        >>> Scale.natural_minor("C").degree(3)
        PitchName('Eb')
        """
        return cls.from_mode(tonic, Mode.MINOR)

    @classmethod
    def harmonic_minor(cls, tonic: PitchName | str) -> Scale:
        """Return the harmonic minor scale (natural minor with a raised seventh).

        Parameters
        ----------
        tonic : PitchName or str
            The tonic.

        Returns
        -------
        Scale
            The harmonic minor scale.

        Examples
        --------
        >>> Scale.harmonic_minor("D").degree(7)
        PitchName('C#')
        """
        ivs = list(Mode.MINOR.intervals)
        ivs[6] = Interval("M7")
        return cls(tonic, ivs)

    @classmethod
    def melodic_minor(cls, tonic: PitchName | str) -> Scale:
        """Return the ascending melodic minor scale (raised sixth and seventh).

        Parameters
        ----------
        tonic : PitchName or str
            The tonic.

        Returns
        -------
        Scale
            The melodic minor scale.

        Examples
        --------
        >>> [str(n) for n in Scale.melodic_minor("A")][5:]
        ['F#', 'G#']
        """
        ivs = list(Mode.MINOR.intervals)
        ivs[5] = Interval("M6")
        ivs[6] = Interval("M7")
        return cls(tonic, ivs)

    @property
    def tonic(self) -> PitchName:
        """The first degree."""
        return self._tonic

    @property
    def intervals(self) -> tuple[Interval, ...]:
        """Intervals of the degrees above the tonic."""
        return self._intervals

    @property
    def pitch_names(self) -> tuple[PitchName, ...]:
        """The spelled degrees."""
        return tuple(self._tonic + i for i in self._intervals)

    def degree(self, n: int) -> PitchName:
        """Return the ``n``-th degree (1-based; wraps beyond the octave).

        Parameters
        ----------
        n : int
            The degree number (1 is the tonic; 8 is the tonic again).

        Returns
        -------
        PitchName
            The degree's pitch name.

        Raises
        ------
        ValueError
            If ``n`` is less than 1.

        Examples
        --------
        >>> Scale.major("G").degree(7)
        PitchName('F#')
        """
        if n < 1:
            msg = f"degrees start at 1, got {n}"
            raise ValueError(msg)
        return self._tonic + self._intervals[(n - 1) % len(self._intervals)]

    def index(self, name: PitchName | Pitch) -> int | None:
        """Return the 1-based degree number of a spelled note, or ``None`` if absent.

        Parameters
        ----------
        name : PitchName or Pitch
            The note to look up (spelling matters).

        Returns
        -------
        int or None
            The degree number.

        Examples
        --------
        >>> s = Scale.major("C")
        >>> s.index(PitchName("G")), s.index(PitchName("F#"))
        (5, None)
        """
        pn = name.pitch_name if isinstance(name, Pitch) else name
        names = self.pitch_names
        return names.index(pn) + 1 if pn in names else None

    def pitches(self, octave: int) -> tuple[Pitch, ...]:
        """Return the scale as ascending pitches starting from the tonic in ``octave``.

        Parameters
        ----------
        octave : int
            Octave of the tonic.

        Returns
        -------
        tuple of Pitch
            One octave of the scale.

        Examples
        --------
        >>> [str(p) for p in Scale.major("A").pitches(3)][-2:]
        ['F#4', 'G#4']
        """
        root = self._tonic.with_octave(octave)
        return tuple(root + i for i in self._intervals)

    def __contains__(self, item: object) -> bool:
        if isinstance(item, Pitch):
            return item.pitch_name in self.pitch_names
        if isinstance(item, PitchName):
            return item in self.pitch_names
        return False

    def __iter__(self) -> Iterator[PitchName]:
        return iter(self.pitch_names)

    def __len__(self) -> int:
        return len(self._intervals)

    def __add__(self, other: Interval) -> Scale:
        if isinstance(other, Interval):
            return Scale(self._tonic + other, self._intervals)
        return NotImplemented

    def __sub__(self, other: Interval) -> Scale:
        if isinstance(other, Interval):
            return Scale(self._tonic - other, self._intervals)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Scale):
            return (self._tonic, self._intervals) == (other._tonic, other._intervals)
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Scale, self._tonic, self._intervals))

    def __repr__(self) -> str:
        ivs = ", ".join(str(i) for i in self._intervals)
        return f"<Scale on {self._tonic}: {ivs}>"

    def __reduce__(self) -> tuple[type[Scale], tuple[PitchName, tuple[Interval, ...]]]:
        return (Scale, (self._tonic, self._intervals))


_KEY_RE = re.compile(r"^\s*(?P<tonic>[A-Ga-g][^\s]*)\s*(?P<mode>[A-Za-z]+)?\s*$")


class Key(Immutable):
    """A key: a tonic and a mode.

    A key is also a :class:`~musicai.theory.Speller`: :meth:`spell` chooses the spelling of a
    pitch given in semitones that best fits the key.

    Parameters
    ----------
    tonic : PitchName or str
        The tonic, or a full key name such as ``"D major"``, ``"f# minor"`` or ``"Bb"``
        (a lowercase tonic letter with no mode means minor). With a :class:`PitchName`,
        ``mode`` gives the mode.
    mode : Mode, default Mode.MAJOR
        The mode, when ``tonic`` is a :class:`PitchName` or a bare tonic name.

    Raises
    ------
    ValueError
        If the name cannot be parsed.

    Examples
    --------
    >>> Key("f# minor")
    Key('F# minor')
    >>> Key("Eb").signature, Key("e").mode
    (-3, <Mode.MINOR: 5>)
    >>> Key.from_signature(-2)
    Key('Bb major')
    >>> Key("A minor").relative, Key("A minor").parallel
    (Key('C major'), Key('A major'))
    >>> Key("D major") + Interval("m3")      # transposition
    Key('F major')
    """

    __slots__ = ("_mode", "_tonic")
    _tonic: PitchName
    _mode: Mode

    def __init__(self, tonic: PitchName | str, mode: Mode | None = None) -> None:
        if isinstance(tonic, PitchName):
            t, md = tonic, mode or Mode.MAJOR
        else:
            m = _KEY_RE.match(tonic)
            if m is None:
                msg = f"cannot parse key {tonic!r}"
                raise ValueError(msg)
            t = PitchName(m["tonic"])
            if m["mode"]:
                md = Mode.parse(m["mode"])
                if mode is not None and mode is not md:
                    msg = f"key {tonic!r} names the mode {md.name.lower()}, but mode is {mode!r}"
                    raise ValueError(msg)
            elif mode is not None:
                md = mode
            else:
                md = Mode.MINOR if m["tonic"][0].islower() else Mode.MAJOR
        Scale.from_mode(t, md)  # raises now if the scale cannot be spelled (audit T2)
        self._set("_tonic", t)
        self._set("_mode", md)

    @classmethod
    def from_signature(cls, fifths: int, mode: Mode = Mode.MAJOR) -> Key:
        """Return the key with a given signature and mode.

        Parameters
        ----------
        fifths : int
            Sharps (positive) or flats (negative) in the signature.
        mode : Mode, default Mode.MAJOR
            The mode.

        Returns
        -------
        Key
            The key.

        Examples
        --------
        >>> Key.from_signature(3, Mode.MINOR)
        Key('F# minor')
        """
        return cls(PitchName.from_fifths(fifths - mode.signature_offset), mode)

    @property
    def tonic(self) -> PitchName:
        """The tonic."""
        return self._tonic

    @property
    def mode(self) -> Mode:
        """The mode."""
        return self._mode

    @property
    def signature(self) -> int:
        """Sharps (positive) or flats (negative) in the key signature."""
        return self._tonic.fifths + self._mode.signature_offset

    @property
    def scale(self) -> Scale:
        """The key's diatonic scale (natural minor for minor keys)."""
        return Scale.from_mode(self._tonic, self._mode)

    @property
    def relative(self) -> Key:
        """The relative major of a minor key, or the relative minor of any other mode."""
        target = Mode.MAJOR if self._mode is Mode.MINOR else Mode.MINOR
        return Key.from_signature(self.signature, target)

    @property
    def parallel(self) -> Key:
        """The key on the same tonic in the other of major and minor."""
        return Key(self._tonic, Mode.MINOR if self._mode is Mode.MAJOR else Mode.MAJOR)

    def alter_of(self, step: Step) -> Fraction:
        """Return the key signature's alteration of a letter.

        Parameters
        ----------
        step : Step
            The letter.

        Returns
        -------
        Fraction
            ``1`` if the signature sharpens it, ``-1`` if it flattens it, otherwise ``0``.

        Examples
        --------
        >>> Key("D major").alter_of(Step.F), Key("D major").alter_of(Step.G)
        (Fraction(1, 1), Fraction(0, 1))
        """
        s = self.signature
        return Fraction(math.ceil(Fraction(s - 1 - step.fifths, 7)))

    def degree(self, n: int) -> PitchName:
        """Return the ``n``-th degree of the key's scale (1-based; wraps).

        Parameters
        ----------
        n : int
            The degree number.

        Returns
        -------
        PitchName
            The degree's pitch name.

        Examples
        --------
        >>> Key("Bb major").degree(4)
        PitchName('Eb')
        """
        return self.scale.degree(n)

    def degree_of(self, note: Pitch | PitchName) -> ScaleDegree:
        """Return the scale degree of a spelled note, with any chromatic alteration.

        Parameters
        ----------
        note : Pitch or PitchName
            The note.

        Returns
        -------
        ScaleDegree
            Its degree in this key (F♯ in C major is ♯4).

        Examples
        --------
        >>> Key("C major").degree_of(PitchName("F#"))
        ScaleDegree(4, Fraction(1, 1))
        >>> Key("a minor").degree_of(PitchName("G#"))
        ScaleDegree(7, Fraction(1, 1))
        """
        pn = note.pitch_name if isinstance(note, Pitch) else note
        number = (pn.step - self._tonic.step) + 1
        return ScaleDegree(number, pn.alter - self.alter_of(pn.step))

    def pitch_name_of(self, degree: ScaleDegree) -> PitchName:
        """Return the spelled note of a scale degree in this key.

        Parameters
        ----------
        degree : ScaleDegree
            The degree, possibly altered.

        Returns
        -------
        PitchName
            The note.

        Examples
        --------
        >>> Key("G major").pitch_name_of(ScaleDegree(6, -1))
        PitchName('Eb')
        """
        step = self._tonic.step + (degree.number - 1)
        return PitchName(step, Accidental.from_alter(self.alter_of(step) + degree.alter))

    def chord(self, numeral: str, *, octave: int = 3) -> Chord:
        """Build the chord of a Roman numeral in this key, in close position.

        Parameters
        ----------
        numeral : str
            A Roman numeral such as ``"V65"`` or ``"viio7/V"``.
        octave : int, default 3
            Octave of the bass note.

        Returns
        -------
        Chord
            The chord.

        Examples
        --------
        >>> Key("D major").chord("V7")
        Chord('A3 C#4 E4 G4')
        """
        from musicai.theory.chord import RomanNumeral  # noqa: PLC0415

        return RomanNumeral(numeral).chord(self, octave=octave)

    def spell(self, semitones: Fraction) -> Pitch:
        """Spell a pitch given in semitones to fit this key.

        Diatonic notes take the key's spelling. Chromatic notes take the spelling closest to
        the key on the line of fifths (centred on the key's notes; one fifth sharper for
        minor keys, so leading tones are raised), preferring fewer accidentals and then the
        sharper spelling. Quarter tones follow :attr:`Spelling.SHARPS` in sharp and natural
        keys and :attr:`Spelling.FLATS` in flat keys.

        Parameters
        ----------
        semitones : Fraction
            The MIDI number (whole or half semitones).

        Returns
        -------
        Pitch
            The spelled pitch.

        Examples
        --------
        >>> k = Key("Bb major")
        >>> [k.spell(Fraction(n)).name for n in (63, 66, 69)]
        ['Eb4', 'F#4', 'A4']
        >>> Key("a minor").spell(Fraction(68))
        Pitch('G#4')
        """
        n = as_fraction(semitones, what="semitones")
        s = self.signature
        if n.denominator != 1:
            return (Spelling.SHARPS if s >= 0 else Spelling.FLATS).spell(n)
        for name in self.scale.pitch_names:
            if (name.pitch_class.value - int(n)) % 12 == 0:
                return Pitch._from_parts(name.step, n, name.alter)
        center = s + 2 + (1 if self._mode is Mode.MINOR else 0)
        best: tuple[tuple[int, int, int], Step, int] | None = None
        for step in Step:
            alter = (int(n) - step.semitones + 6) % 12 - 6
            if abs(alter) > 2:
                continue
            fifths = step.fifths + 7 * alter
            score = (abs(fifths - center), abs(alter), -fifths)
            if best is None or score < best[0]:
                best = (score, step, alter)
        if best is None:  # pragma: no cover - every semitone has a spelling within two
            msg = f"cannot spell {n} semitones"
            raise ValueError(msg)
        return Pitch._from_parts(best[1], n, Fraction(best[2]))

    def __add__(self, other: Interval) -> Key:
        if isinstance(other, Interval):
            return Key(self._tonic + other, self._mode)
        return NotImplemented

    def __sub__(self, other: Interval) -> Key:
        if isinstance(other, Interval):
            return Key(self._tonic - other, self._mode)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Key):
            return (self._tonic, self._mode) == (other._tonic, other._mode)
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Key, self._tonic, self._mode))

    def __repr__(self) -> str:
        return f"Key({str(self)!r})"

    def __str__(self) -> str:
        return f"{self._tonic} {self._mode.name.lower()}"

    def __reduce__(self) -> tuple[type[Key], tuple[PitchName, Mode]]:
        return (Key, (self._tonic, self._mode))


def _check_offset(value: object, what: str) -> None:
    """Raise ``TypeError`` unless ``value`` is an :class:`Offset`."""
    if not isinstance(value, Offset):
        msg = f"{what} must be an Offset, not {type(value).__name__} ({value!r})"
        raise TypeError(msg)


class KeyMap(Immutable):
    """Keys on a score timeline: an opening key and key changes at offsets.

    Parameters
    ----------
    key : Key or str
        The opening key.
    changes : mapping of Offset to Key or str, optional
        Key changes, keyed by the offset where each new key starts (after 0).

    Raises
    ------
    ValueError
        If a change is placed at or before offset 0.

    See Also
    --------
    MeterMap : Bars and meters on the same timeline.

    Examples
    --------
    >>> km = KeyMap("G major", changes={Offset(4): "D major"})
    >>> km.key_at(Offset(1)), km.key_at(Offset(4))
    (Key('G major'), Key('D major'))
    >>> km + Interval("M2")
    KeyMap('A major', changes={Offset(4, 1): 'E major'})
    """

    __slots__ = ("_entries",)
    _entries: tuple[tuple[Offset, Key], ...]

    def __init__(
        self, key: Key | str, *, changes: Mapping[Offset, Key | str] | None = None
    ) -> None:
        entries: list[tuple[Offset, Key]] = [(Offset(0), key if isinstance(key, Key) else Key(key))]
        for off in changes or {}:
            _check_offset(off, "changes offset")
        for off, k in sorted((changes or {}).items()):
            if off <= Offset(0):
                msg = f"key changes must come after offset 0, got {off!r}"
                raise ValueError(msg)
            kk = k if isinstance(k, Key) else Key(k)
            if kk != entries[-1][1]:
                entries.append((off, kk))
        self._set("_entries", tuple(entries))

    @property
    def key(self) -> Key:
        """The opening key."""
        return self._entries[0][1]

    @property
    def changes(self) -> tuple[tuple[Offset, Key], ...]:
        """The key changes after the opening, as ``(offset, key)`` pairs in time order."""
        return self._entries[1:]

    def key_at(self, offset: Offset) -> Key:
        """Return the key in force at an offset.

        Parameters
        ----------
        offset : Offset
            A timeline position.

        Returns
        -------
        Key
            The latest key starting at or before ``offset``.

        Examples
        --------
        >>> KeyMap("F major", changes={Offset(2): "C major"}).key_at(Offset(3, 2))
        Key('F major')
        """
        _check_offset(offset, "offset")
        k = max(0, bisect_right([o for o, _ in self._entries], offset) - 1)
        return self._entries[k][1]

    def shifted(self, start: Offset) -> KeyMap:
        """Return the map re-based so that ``start`` becomes offset 0.

        Parameters
        ----------
        start : Offset
            The new origin.

        Returns
        -------
        KeyMap
            The key at ``start`` followed by the later changes, moved earlier.

        Examples
        --------
        >>> KeyMap("F major", changes={Offset(2): "C major"}).shifted(Offset(1)).changes
        ((Offset(1, 1), Key('C major')),)
        """
        _check_offset(start, "start")
        later = {Offset(0) + (o - start): k for o, k in self._entries if o > start}
        return KeyMap(self.key_at(start), changes=later)

    def scaled(self, factor: Rational) -> KeyMap:
        """Return the map with every change offset multiplied by ``factor``.

        Parameters
        ----------
        factor : int or Fraction
            A positive scale factor.

        Returns
        -------
        KeyMap
            The scaled map.

        Raises
        ------
        ValueError
            If ``factor`` is not positive.

        Examples
        --------
        >>> KeyMap("C major", changes={Offset(1): "G major"}).scaled(2).changes
        ((Offset(2, 1), Key('G major')),)
        """
        f = as_fraction(factor, what="factor")
        if f <= 0:
            msg = f"factor must be positive, got {f}"
            raise ValueError(msg)
        return KeyMap(self.key, changes={Offset(o.value * f): k for o, k in self.changes})

    def __add__(self, other: Interval) -> KeyMap:
        if isinstance(other, Interval):
            return KeyMap(self.key + other, changes={o: k + other for o, k in self.changes})
        return NotImplemented

    def __sub__(self, other: Interval) -> KeyMap:
        if isinstance(other, Interval):
            return self + (-other)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, KeyMap):
            return self._entries == other._entries
        return NotImplemented

    def __hash__(self) -> int:
        return hash((KeyMap, self._entries))

    def __repr__(self) -> str:
        if not self.changes:
            return f"KeyMap({str(self.key)!r})"
        ch = ", ".join(f"{o!r}: {str(k)!r}" for o, k in self.changes)
        return f"KeyMap({str(self.key)!r}, changes={{{ch}}})"

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_keymap, (self.key, dict(self.changes)))


def _rebuild_keymap(key: Key, changes: dict[Offset, Key]) -> KeyMap:
    return KeyMap(key, changes=changes)
