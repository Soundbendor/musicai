"""Spelled pitches: the *points* of pitch space.

A :class:`Pitch` is a written note name with an octave (C♯4, B♭3, E half-flat 4). It is
stored as a pair: its absolute **diatonic number** (which letter and octave) and its exact
**semitones** (the MIDI number, as a :class:`~fractions.Fraction` so that quarter tones are
exact). Intervals move pitches, and spelling is part of a pitch's identity:

>>> from musicai.theory import Pitch, M3, d4
>>> Pitch("C4") + M3
Pitch('E4')
>>> Pitch("C4") + d4                 # spelling is kept
Pitch('Fb4')
>>> Pitch("E4") - Pitch("C4")
Interval('M3')
>>> Pitch("C#4") == Pitch("Db4")     # no enharmonic equality
False
>>> Pitch("C#4").is_enharmonic(Pitch("Db4"))
True

Adding a number to a pitch is ambiguous (semitones or steps?), so it raises. Use
:meth:`Pitch.transpose`:

>>> Pitch("Eb4").transpose(3)
Pitch('Gb4')
"""

from __future__ import annotations

import enum
import math
import re
from fractions import Fraction
from typing import TYPE_CHECKING, NoReturn, Protocol, overload

from musicai.theory._immutable import Immutable, Rational, as_fraction, as_int, is_exact, is_int
from musicai.theory.interval import Interval

if TYPE_CHECKING:
    from musicai.theory.key import Key
    from musicai.theory.pitchclass import PitchClass
    from musicai.theory.tuning import Tuning

__all__ = ["Accidental", "Pitch", "PitchName", "Speller", "Spelling", "Step"]


# --------------------------------------------------------------------------- Step
class Step(enum.Enum):
    """The seven note letters.

    Steps are points on a cycle of seven: adding an int moves by diatonic steps (wrapping
    around), and subtracting two steps gives the number of steps up from one to the other.

    Attributes
    ----------
    index : int
        Position from C (C = 0, ..., B = 6).
    semitones : int
        Semitones of the natural note above C.
    fifths : int
        Position on the line of fifths (F = -1, C = 0, G = 1, ..., B = 5).

    Examples
    --------
    >>> Step.B + 1
    <Step.C: 'C'>
    >>> Step.C - Step.A
    2
    >>> Step.G.fifths
    1
    """

    _value_: str
    index: int
    semitones: int
    fifths: int

    C = ("C", 0, 0, 0)
    D = ("D", 1, 2, 2)
    E = ("E", 2, 4, 4)
    F = ("F", 3, 5, -1)
    G = ("G", 4, 7, 1)
    A = ("A", 5, 9, 3)
    B = ("B", 6, 11, 5)

    def __new__(cls, letter: str, index: int, semitones: int, fifths: int) -> Step:  # noqa: D102
        obj = object.__new__(cls)
        obj._value_ = letter
        obj.index = index
        obj.semitones = semitones
        obj.fifths = fifths
        return obj

    def __add__(self, steps: int) -> Step:
        if is_int(steps):
            return _STEPS[(self.index + steps) % 7]
        return NotImplemented

    @overload
    def __sub__(self, other: Step) -> int: ...
    @overload
    def __sub__(self, other: int) -> Step: ...
    def __sub__(self, other: Step | int) -> int | Step:
        if isinstance(other, Step):
            return (self.index - other.index) % 7
        if is_int(other):
            return _STEPS[(self.index - other) % 7]
        return NotImplemented


_STEPS = tuple(Step)
_STEP_BY_LETTER = {s.name: s for s in Step}
_STEPS_BY_FIFTHS = (Step.F, Step.C, Step.G, Step.D, Step.A, Step.E, Step.B)


# --------------------------------------------------------------------------- Accidental
class Accidental(enum.Enum):
    """Accidentals, from triple flat to triple sharp, including quarter tones.

    Each member's value is its exact alteration in semitones. The quarter-tone members use
    Stein–Zimmermann notation (the quarter-tone sharp is a sharp with one vertical stroke,
    the quarter-tone flat a reversed flat).

    Attributes
    ----------
    text : str
        ASCII spelling used in pitch names: ``"b"`` flat, ``"#"`` sharp, ``"x"`` double sharp,
        ``"bb"`` double flat, ``"+"`` half sharp, ``"#+"`` sesquisharp, ``"d"`` half flat,
        ``"db"`` sesquiflat.
    symbol : str
        Unicode symbol (quarter-tone signs from the Musical Symbols block).
    musicxml : str
        MusicXML ``<accidental>`` value.
    smufl : str
        SMuFL glyph name.

    Examples
    --------
    >>> Accidental.SHARP.value
    Fraction(1, 1)
    >>> Accidental.from_alter(Fraction(-1, 2))
    <Accidental.HALF_FLAT: Fraction(-1, 2)>
    >>> Accidental.parse("#+").musicxml
    'three-quarters-sharp'
    """

    _value_: Fraction
    text: str
    symbol: str
    musicxml: str
    smufl: str

    TRIPLE_FLAT = (-3, "bbb", "♭𝄫", "triple-flat", "accidentalTripleFlat")
    DOUBLE_FLAT = (-2, "bb", "𝄫", "flat-flat", "accidentalDoubleFlat")
    SESQUIFLAT = (
        Fraction(-3, 2),
        "db",
        "𝄳♭",
        "three-quarters-flat",
        "accidentalThreeQuarterTonesFlatZimmermann",
    )
    FLAT = (-1, "b", "♭", "flat", "accidentalFlat")
    HALF_FLAT = (Fraction(-1, 2), "d", "𝄳", "quarter-flat", "accidentalQuarterToneFlatStein")
    NATURAL = (0, "", "♮", "natural", "accidentalNatural")
    HALF_SHARP = (Fraction(1, 2), "+", "𝄲", "quarter-sharp", "accidentalQuarterToneSharpStein")
    SHARP = (1, "#", "♯", "sharp", "accidentalSharp")
    SESQUISHARP = (
        Fraction(3, 2),
        "#+",
        "♯𝄲",
        "three-quarters-sharp",
        "accidentalThreeQuarterTonesSharpStein",
    )
    DOUBLE_SHARP = (2, "x", "𝄪", "double-sharp", "accidentalDoubleSharp")
    TRIPLE_SHARP = (3, "#x", "♯𝄪", "triple-sharp", "accidentalTripleSharp")

    def __new__(  # noqa: D102
        cls, alter: Rational, text: str, symbol: str, musicxml: str, smufl: str
    ) -> Accidental:
        obj = object.__new__(cls)
        obj._value_ = Fraction(alter)
        obj.text = text
        obj.symbol = symbol
        obj.musicxml = musicxml
        obj.smufl = smufl
        return obj

    def __repr__(self) -> str:
        return f"<Accidental.{self.name}: {self._value_!r}>"

    @property
    def alter(self) -> Fraction:
        """Alteration in semitones (same as the member's value)."""
        return self._value_

    @property
    def is_microtonal(self) -> bool:
        """Whether this is a quarter-tone accidental."""
        return self._value_.denominator != 1

    @classmethod
    def from_alter(cls, alter: Rational) -> Accidental:
        """Return the accidental for an alteration in semitones.

        Parameters
        ----------
        alter : int or Fraction
            Semitones up (positive) or down (negative).

        Returns
        -------
        Accidental
            The matching accidental.

        Raises
        ------
        TypeError
            If ``alter`` is not an exact number (a ``float``, for example).
        ValueError
            If no accidental has that alteration (for example a third of a semitone).

        Examples
        --------
        >>> Accidental.from_alter(-2)
        <Accidental.DOUBLE_FLAT: Fraction(-2, 1)>
        """
        try:
            return _ACC_BY_ALTER[as_fraction(alter, what="alter")]
        except KeyError:
            msg = f"no accidental alters a pitch by {alter} semitones"
            raise ValueError(msg) from None

    @classmethod
    def parse(cls, text: str) -> Accidental:
        """Parse an accidental from ASCII or Unicode text.

        Besides each member's :attr:`text`, this accepts ``"##"``, ``"###"``, ``"n"``
        (natural) and the Unicode symbols.

        Parameters
        ----------
        text : str
            The accidental.

        Returns
        -------
        Accidental
            The parsed accidental.

        Raises
        ------
        ValueError
            If the text is not an accidental.

        Examples
        --------
        >>> Accidental.parse("♭")
        <Accidental.FLAT: Fraction(-1, 1)>
        """
        try:
            return _ACC_BY_TEXT[text]
        except KeyError:
            msg = f"unknown accidental {text!r}"
            raise ValueError(msg) from None


_ACC_BY_ALTER: dict[Fraction, Accidental] = {a.alter: a for a in Accidental}
_ACC_BY_TEXT: dict[str, Accidental] = {}
for _a in Accidental:
    _ACC_BY_TEXT[_a.text] = _a
    _ACC_BY_TEXT[_a.symbol] = _a
_ACC_BY_TEXT.update({"##": Accidental.DOUBLE_SHARP, "###": Accidental.TRIPLE_SHARP})
_ACC_BY_TEXT.update(
    {"n": Accidental.NATURAL, "♯♯": Accidental.DOUBLE_SHARP, "♭♭": Accidental.DOUBLE_FLAT}
)


# --------------------------------------------------------------------------- Speller
class Speller(Protocol):
    """Anything that can choose a spelling for a pitch given only its size in semitones.

    :class:`Spelling` policies and :class:`~musicai.theory.Key` objects are spellers, and
    so is any user class with a ``spell(semitones)`` method.

    Examples
    --------
    >>> from musicai.theory import Key
    >>> [s.spell(Fraction(66)).name for s in (Spelling.SHARPS, Spelling.FLATS, Key("Db"))]
    ['F#4', 'Gb4', 'Gb4']
    """

    def spell(self, semitones: Fraction) -> Pitch:
        """Return a spelled pitch with exactly ``semitones`` (a MIDI number).

        Parameters
        ----------
        semitones : Fraction
            The MIDI number (60 is middle C).

        Returns
        -------
        Pitch
            The spelled pitch.

        Examples
        --------
        >>> Spelling.FLATS.spell(Fraction(70))
        Pitch('Bb4')
        """
        ...


_SHARP_TABLE = (
    (Step.C, 0),
    (Step.C, 1),
    (Step.D, 0),
    (Step.D, 1),
    (Step.E, 0),
    (Step.F, 0),
    (Step.F, 1),
    (Step.G, 0),
    (Step.G, 1),
    (Step.A, 0),
    (Step.A, 1),
    (Step.B, 0),
)
_FLAT_TABLE = (
    (Step.C, 0),
    (Step.D, -1),
    (Step.D, 0),
    (Step.E, -1),
    (Step.E, 0),
    (Step.F, 0),
    (Step.G, -1),
    (Step.G, 0),
    (Step.A, -1),
    (Step.A, 0),
    (Step.B, -1),
    (Step.B, 0),
)
_HALF = Fraction(1, 2)


class Spelling(enum.Enum):
    """Fixed spelling policies for pitches given as semitones.

    ``SHARPS`` spells black keys as sharps (C♯, D♯, F♯, G♯, A♯); ``FLATS`` as flats (D♭, E♭,
    G♭, A♭, B♭). Quarter tones are spelled from the natural or sharp below (``SHARPS``:
    half sharp, sesquisharp) or the natural or flat above (``FLATS``: half flat, sesquiflat).
    For spelling that follows a key, use a :class:`~musicai.theory.Key` instead.

    Examples
    --------
    >>> Spelling.FLATS.spell(Fraction(61))
    Pitch('Db4')
    >>> Spelling.SHARPS.spell(Fraction(121, 2))
    Pitch('C+4')
    """

    SHARPS = "sharps"
    FLATS = "flats"

    def spell(self, semitones: Fraction) -> Pitch:
        """Return the pitch with exactly ``semitones``, spelled by this policy.

        Parameters
        ----------
        semitones : Fraction
            The MIDI number (60 is middle C), whole or half semitones.

        Returns
        -------
        Pitch
            The spelled pitch.

        Raises
        ------
        ValueError
            If ``semitones`` is not a whole or half semitone.

        Examples
        --------
        >>> Spelling.SHARPS.spell(Fraction(70))
        Pitch('A#4')
        """
        n = as_fraction(semitones, what="semitones")
        base = math.floor(n)
        frac = n - base
        if frac not in (0, _HALF):
            msg = f"{n} semitones is not a whole or half semitone"
            raise ValueError(msg)
        if self is Spelling.SHARPS:
            step, alter = _SHARP_TABLE[base % 12]
            alter_f = alter + frac
        else:
            step, alter = _FLAT_TABLE[(base + (1 if frac else 0)) % 12]
            alter_f = alter - frac
        return Pitch._from_parts(step, n, Fraction(alter_f))


# --------------------------------------------------------------------------- Pitch
_PITCH_RE = re.compile(r"^(?P<step>[A-Ga-g])(?P<acc>[^\d-]*)(?P<octave>-?\d+)$")


class Pitch(Immutable):
    """A spelled pitch: a note letter, an accidental and an octave.

    ``Pitch`` is the *point* type of pitch space. It moves by :class:`Interval` and the
    difference of two pitches is an :class:`Interval`. Octaves use scientific pitch notation
    (C4 is middle C, MIDI 60).

    Equality is **spelled identity**: C♯4 and D♭4 are different pitches. Use
    :meth:`is_enharmonic` or :attr:`midi` to compare by sound. Ordering is by size first and
    letter second, so B♯3 < C4 < C♯4 < D♭4, which is a total order consistent with ``==``.

    Parameters
    ----------
    step : Step or str
        The note letter, or a full pitch name such as ``"C#4"`` when ``octave`` is omitted.
    octave : int, optional
        The octave (scientific pitch notation). Required unless ``step`` is a full name.
    accidental : Accidental, default Accidental.NATURAL
        The accidental.

    Raises
    ------
    ValueError
        If a name cannot be parsed.

    See Also
    --------
    PitchName : A spelled pitch without an octave.
    Interval : The vector type that moves pitches.

    Notes
    -----
    Pitch names use ASCII accidentals: ``b`` flat, ``#`` sharp, ``x`` double sharp, ``bb``
    double flat, ``+`` half sharp, ``#+`` sesquisharp, ``d`` half flat and ``db`` sesquiflat
    (so ``"Ed4"`` is E half-flat 4). Unicode accidentals are accepted too.

    Laws (checked by property tests): ``(p + i) - i == p``, ``(p + i) - p == i`` and
    ``(p + i).step == p.step + i.steps``.

    Examples
    --------
    >>> Pitch("C#4")
    Pitch('C#4')
    >>> Pitch(Step.B, 3, Accidental.FLAT).midi
    58
    >>> Pitch("Ed4").semitones          # E half-flat: a quarter tone below E4
    Fraction(127, 2)
    >>> sorted([Pitch("Db4"), Pitch("C#4"), Pitch("B#3"), Pitch("C4")])
    [Pitch('B#3'), Pitch('C4'), Pitch('C#4'), Pitch('Db4')]
    """

    __slots__ = ("_dia", "_semi")
    _dia: int
    _semi: Fraction

    def __init__(
        self,
        step: Step | str,
        octave: int | None = None,
        accidental: Accidental = Accidental.NATURAL,
    ) -> None:
        if isinstance(step, str) and octave is None:
            m = _PITCH_RE.match(step.strip())
            if m is None:
                msg = f"cannot parse pitch {step!r}"
                raise ValueError(msg)
            st = _STEP_BY_LETTER[m["step"].upper()]
            accidental = Accidental.parse(m["acc"])
            octave = int(m["octave"])
        elif octave is None:
            msg = "octave is required unless step is a full pitch name such as 'C#4'"
            raise TypeError(msg)
        else:
            as_int(octave, what="octave")
            st = step if isinstance(step, Step) else _step_of(step)
        self._set("_dia", octave * 7 + st.index)
        self._set("_semi", Fraction(12 * (octave + 1) + st.semitones) + accidental.alter)

    @classmethod
    def _make(cls, dia: int, semi: Fraction) -> Pitch:
        obj = cls.__new__(cls)
        obj._set("_dia", dia)
        obj._set("_semi", semi)
        return obj

    @classmethod
    def _from_parts(cls, step: Step, semitones: Fraction, alter: Fraction) -> Pitch:
        """Build from a letter, exact semitones and the alteration, which fix the octave."""
        octave = (semitones - alter - step.semitones) / 12 - 1
        if octave.denominator != 1:
            msg = f"{step.name} altered by {alter} cannot have {semitones} semitones"
            raise ValueError(msg)
        return cls._make(int(octave) * 7 + step.index, semitones)

    @classmethod
    def from_midi(cls, midi: Rational, spelling: Speller | None = None) -> Pitch:
        """Create a pitch from a MIDI number (whole or half semitones).

        Parameters
        ----------
        midi : int or Fraction
            The MIDI number (60 is middle C). Half semitones give quarter-tone pitches.
        spelling : Speller, optional
            How to spell it: a :class:`Spelling` policy or a :class:`~musicai.theory.Key`.
            The default is :attr:`Spelling.SHARPS`.

        Returns
        -------
        Pitch
            The spelled pitch.

        Examples
        --------
        >>> Pitch.from_midi(61)
        Pitch('C#4')
        >>> Pitch.from_midi(61, Spelling.FLATS)
        Pitch('Db4')
        """
        speller = Spelling.SHARPS if spelling is None else spelling
        return speller.spell(as_fraction(midi, what="midi"))

    # ---- components
    @property
    def step(self) -> Step:
        """The note letter."""
        return _STEPS[self._dia % 7]

    @property
    def octave(self) -> int:
        """The octave in scientific pitch notation (C4 is middle C)."""
        return self._dia // 7

    @property
    def alter(self) -> Fraction:
        """Alteration from the natural note, in semitones."""
        return self._semi - (12 * (self.octave + 1) + self.step.semitones)

    @property
    def accidental(self) -> Accidental:
        """The accidental.

        Raises
        ------
        ValueError
            If the alteration has no accidental (beyond triple sharp or flat).
        """
        return Accidental.from_alter(self.alter)

    @property
    def diatonic_number(self) -> int:
        """Absolute diatonic position: ``octave * 7 + step.index`` (C4 is 28)."""
        return self._dia

    @property
    def semitones(self) -> Fraction:
        """Exact size as a MIDI number (60 is middle C; quarter tones are halves)."""
        return self._semi

    @property
    def midi(self) -> int:
        """Nearest MIDI key number (quarter tones round up). See :attr:`cents_deviation`."""
        return math.floor(self._semi + _HALF)

    @property
    def cents_deviation(self) -> Fraction:
        """Cents above (positive) or below the :attr:`midi` key, for pitch-bend export."""
        return (self._semi - self.midi) * 100

    @property
    def name(self) -> str:
        """The pitch name, such as ``"C#4"`` or ``"Ed4"``."""
        return f"{self.step.name}{self.accidental.text}{self.octave}"

    @property
    def pitch_name(self) -> PitchName:
        """The pitch without its octave."""
        return PitchName(self.step, self.accidental)

    @property
    def pitch_class(self) -> PitchClass:
        """The 12-tone pitch class (C = 0).

        Raises
        ------
        ValueError
            If the pitch is microtonal.
        """
        from musicai.theory.pitchclass import PitchClass  # noqa: PLC0415

        return PitchClass.from_semitones(self._semi)

    # ---- comparisons by sound
    def is_enharmonic(self, other: Pitch) -> bool:
        """Return whether two pitches sound the same in 12-tone equal temperament.

        Parameters
        ----------
        other : Pitch
            The pitch to compare with.

        Returns
        -------
        bool
            ``True`` if both have the same semitones (C♯4 and D♭4, for example).

        Examples
        --------
        >>> Pitch("B#3").is_enharmonic(Pitch("C4"))
        True
        """
        return self._semi == other._semi

    # ---- transposition
    def transpose(self, by: Interval | Rational, *, spelling: Speller | None = None) -> Pitch:
        """Transpose by an interval, or by a number of semitones.

        Parameters
        ----------
        by : Interval, int or Fraction
            An :class:`Interval` (spelling follows the interval, like ``pitch + interval``), or
            a number of semitones (whole or half).
        spelling : Speller, optional
            For a number of semitones: how to spell the result, a :class:`Spelling` policy or
            a :class:`~musicai.theory.Key`. The default follows this pitch: flats if it is
            flatted, otherwise sharps. Not allowed with an interval.

        Returns
        -------
        Pitch
            The transposed pitch.

        Raises
        ------
        TypeError
            If ``spelling`` is given with an interval, or ``by`` is not a number or interval.

        Examples
        --------
        >>> from musicai.theory import M3
        >>> Pitch("C4").transpose(M3)
        Pitch('E4')
        >>> Pitch("C4").transpose(1), Pitch("Bb3").transpose(1)
        (Pitch('C#4'), Pitch('B3'))
        >>> Pitch("C4").transpose(3, spelling=Spelling.FLATS)
        Pitch('Eb4')
        >>> Pitch("C4").transpose(Fraction(1, 2))
        Pitch('C+4')
        """
        if isinstance(by, Interval):
            if spelling is not None:
                msg = "spelling applies only to transposition by semitones"
                raise TypeError(msg)
            return self + by
        if not is_exact(by):
            msg = f"transpose by an Interval or a number of semitones, not {type(by).__name__}"
            raise TypeError(msg)
        speller = spelling
        if speller is None:
            speller = Spelling.FLATS if self.alter < 0 else Spelling.SHARPS
        return speller.spell(self._semi + by)

    def transpose_diatonic(self, steps: int, key: Key, *, keep_alterations: bool = True) -> Pitch:
        """Move by scale steps within a key.

        Parameters
        ----------
        steps : int
            Scale steps up (positive) or down (negative).
        key : Key
            The key whose scale gives the steps.
        keep_alterations : bool, default True
            If this pitch is chromatically altered relative to the key (F♯ in C major), keep
            the same alteration on the new step (G♯). If ``False``, snap to the key's scale.

        Returns
        -------
        Pitch
            The moved pitch.

        Examples
        --------
        >>> from musicai.theory import Key
        >>> Pitch("D4").transpose_diatonic(2, Key("Bb major"))
        Pitch('F4')
        >>> Pitch("F#4").transpose_diatonic(1, Key("C major"))
        Pitch('G#4')
        >>> Pitch("F#4").transpose_diatonic(1, Key("C major"), keep_alterations=False)
        Pitch('G4')
        """
        deviation = self.alter - key.alter_of(self.step) if keep_alterations else Fraction(0)
        dia = self._dia + steps
        new_step = _STEPS[dia % 7]
        octave = dia // 7
        alter = key.alter_of(new_step) + deviation
        return Pitch._make(dia, Fraction(12 * (octave + 1) + new_step.semitones) + alter)

    def respell(self, step: Step) -> Pitch:
        """Return the same sounding pitch spelled with another letter.

        Parameters
        ----------
        step : Step
            The letter to use.

        Returns
        -------
        Pitch
            The respelled pitch.

        Raises
        ------
        ValueError
            If no accidental can spell the pitch on that letter.

        Examples
        --------
        >>> Pitch("C#4").respell(Step.D)
        Pitch('Db4')
        >>> Pitch("C4").respell(Step.B)
        Pitch('B#3')
        """
        octave = round((self._semi - step.semitones) / 12) - 1
        p = Pitch._make(octave * 7 + step.index, self._semi)
        p.accidental  # noqa: B018 -- raises ValueError if unspellable
        return p

    def frequency(self, tuning: Tuning | None = None) -> float:
        """Return the frequency in hertz.

        Parameters
        ----------
        tuning : Tuning, optional
            The tuning system. The default is 12-tone equal temperament with A4 = 440 Hz.

        Returns
        -------
        float
            Frequency in Hz.

        Examples
        --------
        >>> round(Pitch("A4").frequency(), 3)
        440.0
        >>> round(Pitch("C4").frequency(), 3)
        261.626
        """
        from musicai.theory.tuning import TWELVE_TET  # noqa: PLC0415

        return (tuning or TWELVE_TET).frequency(self)

    # ---- arithmetic
    def __add__(self, other: Interval) -> Pitch:
        _reject_number(other)
        if isinstance(other, Interval):
            return Pitch._make(self._dia + other.steps, self._semi + other.semitones)
        return NotImplemented

    def __radd__(self, other: Interval) -> Pitch:
        _reject_number(other)
        if isinstance(other, Interval):
            return self + other
        return NotImplemented

    @overload
    def __sub__(self, other: Pitch) -> Interval: ...
    @overload
    def __sub__(self, other: Interval) -> Pitch: ...
    def __sub__(self, other: Pitch | Interval) -> Interval | Pitch:
        _reject_number(other)
        if isinstance(other, Pitch):
            return Interval.from_steps(self._dia - other._dia, self._semi - other._semi)
        if isinstance(other, Interval):
            return Pitch._make(self._dia - other.steps, self._semi - other.semitones)
        return NotImplemented

    # ---- comparison
    def _key(self) -> tuple[Fraction, int]:
        return (self._semi, self._dia)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Pitch):
            return self._key() == other._key()
        return NotImplemented

    def __lt__(self, other: Pitch) -> bool:
        if isinstance(other, Pitch):
            return self._key() < other._key()
        return NotImplemented

    def __le__(self, other: Pitch) -> bool:
        if isinstance(other, Pitch):
            return self._key() <= other._key()
        return NotImplemented

    def __gt__(self, other: Pitch) -> bool:
        if isinstance(other, Pitch):
            return self._key() > other._key()
        return NotImplemented

    def __ge__(self, other: Pitch) -> bool:
        if isinstance(other, Pitch):
            return self._key() >= other._key()
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Pitch, self._dia, self._semi))

    def __repr__(self) -> str:
        try:
            return f"Pitch({self.name!r})"
        except ValueError:
            return f"<Pitch {self.step.name} octave {self.octave} alter {self.alter}>"

    def __str__(self) -> str:
        try:
            return self.name
        except ValueError:
            return repr(self)

    def __reduce__(self) -> tuple[object, tuple[int, Fraction]]:
        return (Pitch._make, (self._dia, self._semi))


def _step_of(letter: str) -> Step:
    try:
        return _STEP_BY_LETTER[letter.upper()]
    except KeyError:
        msg = f"unknown note letter {letter!r}"
        raise ValueError(msg) from None


def _reject_number(other: object) -> None:
    if is_exact(other):
        _ambiguous()


def _ambiguous() -> NoReturn:
    msg = (
        "adding a number to a pitch is ambiguous; use pitch + Interval, "
        "pitch.transpose(semitones) or pitch.transpose_diatonic(steps, key)"
    )
    raise TypeError(msg)


# --------------------------------------------------------------------------- PitchName
_NAME_RE = re.compile(r"^(?P<step>[A-Ga-g])(?P<acc>[^\d]*)$")


class PitchName(Immutable):
    """A spelled pitch without an octave, such as F♯ or B♭.

    Adding an :class:`Interval` moves the name (octaves drop out), and subtracting two names
    gives the interval from the second to the first that ascends in letter steps (0 to 6).
    Its size in semitones follows the accidentals and can be negative: ``C - C#`` is a
    descending augmented unison, written as a unison of -1 semitones.

    Parameters
    ----------
    step : Step or str
        The note letter, or a full name such as ``"F#"`` when ``accidental`` is omitted.
    accidental : Accidental, optional
        The accidental (default natural).

    Raises
    ------
    ValueError
        If a name cannot be parsed.

    Examples
    --------
    >>> from musicai.theory import M3, P5
    >>> PitchName("D") + M3
    PitchName('F#')
    >>> PitchName("C") - PitchName("A")
    Interval('m3')
    >>> PitchName("Bb").fifths
    -2
    >>> PitchName("F#").with_octave(4)
    Pitch('F#4')
    """

    __slots__ = ("_alter", "_step")
    _step: Step
    _alter: Fraction

    def __init__(self, step: Step | str, accidental: Accidental | None = None) -> None:
        if isinstance(step, str) and accidental is None:
            m = _NAME_RE.match(step.strip())
            if m is None:
                msg = f"cannot parse pitch name {step!r}"
                raise ValueError(msg)
            st = _STEP_BY_LETTER[m["step"].upper()]
            acc = Accidental.parse(m["acc"])
        else:
            st = step if isinstance(step, Step) else _step_of(step)
            acc = accidental or Accidental.NATURAL
        self._set("_step", st)
        self._set("_alter", acc.alter)

    @classmethod
    def from_fifths(cls, fifths: int) -> PitchName:
        """Return the pitch name at a position on the line of fifths (C = 0, G = 1, F = -1).

        Parameters
        ----------
        fifths : int
            Position on the line of fifths.

        Returns
        -------
        PitchName
            The pitch name.

        Raises
        ------
        ValueError
            If the position needs more than a triple sharp or flat.

        Examples
        --------
        >>> PitchName.from_fifths(6), PitchName.from_fifths(-3)
        (PitchName('F#'), PitchName('Eb'))
        """
        step = _STEPS_BY_FIFTHS[(fifths + 1) % 7]
        return cls(step, Accidental.from_alter((fifths + 1) // 7))

    @property
    def step(self) -> Step:
        """The note letter."""
        return self._step

    @property
    def alter(self) -> Fraction:
        """Alteration in semitones."""
        return self._alter

    @property
    def accidental(self) -> Accidental:
        """The accidental."""
        return Accidental.from_alter(self._alter)

    @property
    def name(self) -> str:
        """The name, such as ``"F#"``."""
        return self._step.name + self.accidental.text

    @property
    def fifths(self) -> int:
        """Position on the line of fifths (C = 0, G = 1, F = -1, F♯ = 6, B♭ = -2).

        Raises
        ------
        ValueError
            If the pitch name is microtonal.
        """
        if self._alter.denominator != 1:
            msg = f"{self.name} is microtonal and has no place on the line of fifths"
            raise ValueError(msg)
        return self._step.fifths + 7 * int(self._alter)

    @property
    def chroma(self) -> Fraction:
        """Semitones above C within the octave, in ``[0, 12)``."""
        return (self._step.semitones + self._alter) % 12

    @property
    def pitch_class(self) -> PitchClass:
        """The 12-tone pitch class (C = 0).

        Raises
        ------
        ValueError
            If the pitch name is microtonal.
        """
        from musicai.theory.pitchclass import PitchClass  # noqa: PLC0415

        return PitchClass.from_semitones(self.chroma)

    def with_octave(self, octave: int) -> Pitch:
        """Return this name as a pitch in a given octave.

        Parameters
        ----------
        octave : int
            The octave (scientific pitch notation).

        Returns
        -------
        Pitch
            The pitch.

        Examples
        --------
        >>> PitchName("Cb").with_octave(4).midi
        59
        """
        dia = octave * 7 + self._step.index
        return Pitch._make(dia, Fraction(12 * (octave + 1) + self._step.semitones) + self._alter)

    def is_enharmonic(self, other: PitchName) -> bool:
        """Return whether two names sound the same (F♯ and G♭).

        Parameters
        ----------
        other : PitchName
            The name to compare with.

        Returns
        -------
        bool
            ``True`` if both have the same chroma.

        Examples
        --------
        >>> PitchName("F#").is_enharmonic(PitchName("Gb"))
        True
        """
        return self.chroma == other.chroma

    def __add__(self, other: Interval) -> PitchName:
        if isinstance(other, Interval):
            return (self.with_octave(4) + other).pitch_name
        return NotImplemented

    def __radd__(self, other: Interval) -> PitchName:
        return self.__add__(other)

    @overload
    def __sub__(self, other: PitchName) -> Interval: ...
    @overload
    def __sub__(self, other: Interval) -> PitchName: ...
    def __sub__(self, other: PitchName | Interval) -> Interval | PitchName:
        if isinstance(other, PitchName):
            steps = (self._step.index - other._step.index) % 7
            natural = (self._step.semitones - other._step.semitones) % 12
            return Interval.from_steps(steps, natural + self._alter - other._alter)
        if isinstance(other, Interval):
            return (self.with_octave(4) - other).pitch_name
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PitchName):
            return (self._step, self._alter) == (other._step, other._alter)
        return NotImplemented

    def __hash__(self) -> int:
        return hash((PitchName, self._step, self._alter))

    def __repr__(self) -> str:
        return f"PitchName({self.name!r})"

    def __str__(self) -> str:
        return self.name

    def __reduce__(self) -> tuple[type[PitchName], tuple[Step, Accidental]]:
        return (PitchName, (self._step, self.accidental))
