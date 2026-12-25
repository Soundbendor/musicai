"""Spelled chords, Roman numerals and cadence types.

>>> from musicai.theory import Chord, Key, RomanNumeral
>>> c = Chord("G3 B3 D4 F4")
>>> c.root, c.quality, c.figure
(PitchName('G'), <ChordQuality.DOMINANT_SEVENTH: 'dominant-seventh'>, '7')
>>> RomanNumeral.analyze(c, Key("C major"))
RomanNumeral('V7')
>>> Key("c minor").chord("viio7")
Chord('B3 D4 F4 Ab4')
"""

from __future__ import annotations

import enum
import re
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING

from musicai.theory._immutable import Immutable
from musicai.theory.interval import Interval
from musicai.theory.key import Key, Mode, ScaleDegree
from musicai.theory.pitch import Pitch, PitchName

if TYPE_CHECKING:
    from musicai.theory.pitchclass import PCSet

__all__ = ["Cadence", "Chord", "ChordQuality", "RomanNumeral"]


class ChordQuality(enum.Enum):
    """Tertian chord qualities: triads and seventh chords.

    Attributes
    ----------
    intervals : tuple of Interval
        Intervals of the chord tones above the root, in stacking order.
    symbol : str
        Lead-sheet suffix (``""``, ``"m"``, ``"°"``, ``"+"``, ``"7"``, ``"maj7"``, ...).

    Examples
    --------
    >>> ChordQuality.HALF_DIMINISHED_SEVENTH.intervals
    (Interval('P1'), Interval('m3'), Interval('d5'), Interval('m7'))
    >>> ChordQuality.MINOR.is_seventh
    False
    """

    _value_: str
    intervals: tuple[Interval, ...]
    symbol: str

    MAJOR = ("major", ("P1", "M3", "P5"), "")
    MINOR = ("minor", ("P1", "m3", "P5"), "m")
    DIMINISHED = ("diminished", ("P1", "m3", "d5"), "°")
    AUGMENTED = ("augmented", ("P1", "M3", "A5"), "+")
    DOMINANT_SEVENTH = ("dominant-seventh", ("P1", "M3", "P5", "m7"), "7")
    MAJOR_SEVENTH = ("major-seventh", ("P1", "M3", "P5", "M7"), "maj7")
    MINOR_SEVENTH = ("minor-seventh", ("P1", "m3", "P5", "m7"), "m7")
    HALF_DIMINISHED_SEVENTH = ("half-diminished-seventh", ("P1", "m3", "d5", "m7"), "ø7")
    DIMINISHED_SEVENTH = ("diminished-seventh", ("P1", "m3", "d5", "d7"), "°7")
    MINOR_MAJOR_SEVENTH = ("minor-major-seventh", ("P1", "m3", "P5", "M7"), "m(maj7)")
    AUGMENTED_MAJOR_SEVENTH = ("augmented-major-seventh", ("P1", "M3", "A5", "M7"), "+maj7")

    def __new__(cls, name: str, intervals: tuple[str, ...], symbol: str) -> ChordQuality:  # noqa: D102
        obj = object.__new__(cls)
        obj._value_ = name
        obj.intervals = tuple(Interval(i) for i in intervals)
        obj.symbol = symbol
        return obj

    @property
    def is_seventh(self) -> bool:
        """Whether this is a seventh chord."""
        return len(self.intervals) == 4


_BY_INTERVALS = {frozenset(q.intervals): q for q in ChordQuality}
#: Chords commonly written without their fifth (the fifth is the most often omitted tone).
_OMITTABLE_FIFTH = (
    ChordQuality.MAJOR,
    ChordQuality.MINOR,
    ChordQuality.DOMINANT_SEVENTH,
    ChordQuality.MAJOR_SEVENTH,
    ChordQuality.MINOR_SEVENTH,
)
_BY_INTERVALS_NO_FIFTH = {
    frozenset(i for i in q.intervals if i.steps != 4): q for q in _OMITTABLE_FIFTH
}

_TRIAD_FIGURES = ("", "6", "64")
_SEVENTH_FIGURES = ("7", "65", "43", "42")


def _identify(names: tuple[PitchName, ...]) -> tuple[PitchName, ChordQuality] | None:
    for table in (_BY_INTERVALS, _BY_INTERVALS_NO_FIFTH):
        for root in names:
            q = table.get(frozenset(n - root for n in names))
            if q is not None:
                return root, q
    return None


class Chord(Immutable):
    """A set of simultaneous spelled pitches, with tertian analysis.

    Pitches are kept sorted from the bass up. :attr:`root`, :attr:`quality`,
    :attr:`inversion` and :attr:`figure` describe the chord when it is a tertian triad or
    seventh chord (complete, or missing its fifth), and are ``None`` otherwise.

    Parameters
    ----------
    pitches : iterable of Pitch or str
        The pitches, or one string of space-separated pitch names.

    See Also
    --------
    RomanNumeral : Chords as functions in a key.

    Examples
    --------
    >>> c = Chord("E4 G4 C5")
    >>> c.root, c.quality.name, c.inversion, c.figure
    (PitchName('C'), 'MAJOR', 1, '6')
    >>> Chord("C4 E4 Bb4").quality            # seventh chord without its fifth
    <ChordQuality.DOMINANT_SEVENTH: 'dominant-seventh'>
    >>> Chord("C4 E4 G4") + Interval("M2")
    Chord('D4 F#4 A4')
    """

    __slots__ = ("_analysis", "_pitches")
    _pitches: tuple[Pitch, ...]
    _analysis: tuple[PitchName, ChordQuality] | None

    def __init__(self, pitches: Iterable[Pitch | str] | str) -> None:
        items = pitches.split() if isinstance(pitches, str) else pitches
        ps = tuple(sorted(p if isinstance(p, Pitch) else Pitch(p) for p in items))
        if not ps:
            msg = "a chord needs at least one pitch"
            raise ValueError(msg)
        self._set("_pitches", ps)
        self._set("_analysis", _identify(self.pitch_names))

    @classmethod
    def from_root(
        cls, root: Pitch, quality: ChordQuality, inversion: int = 0, *, octave: int | None = None
    ) -> Chord:
        """Build a chord in close position from its root, quality and inversion.

        Parameters
        ----------
        root : Pitch
            The root (its octave places the chord unless ``octave`` is given).
        quality : ChordQuality
            The quality.
        inversion : int, default 0
            0 for root position, 1 for first inversion, and so on.
        octave : int, optional
            Octave of the bass note. The default puts the bass in the root's octave.

        Returns
        -------
        Chord
            The chord, stacked upward from the bass.

        Raises
        ------
        ValueError
            If ``inversion`` is out of range for the quality.

        Examples
        --------
        >>> Chord.from_root(Pitch("G3"), ChordQuality.DOMINANT_SEVENTH, 1)
        Chord('B3 D4 F4 G4')
        """
        n = len(quality.intervals)
        if not 0 <= inversion < n:
            msg = f"inversion must be 0 to {n - 1} for a {quality.value} chord, got {inversion}"
            raise ValueError(msg)
        names = [root.pitch_name + i for i in quality.intervals]
        order = names[inversion:] + names[:inversion]
        bass_octave = root.octave if octave is None else octave
        out = [order[0].with_octave(bass_octave)]
        for name in order[1:]:
            p = name.with_octave(out[-1].octave)
            while p <= out[-1]:
                p = name.with_octave(p.octave + 1)
            out.append(p)
        return cls(out)

    @property
    def pitches(self) -> tuple[Pitch, ...]:
        """The pitches, from the bass up."""
        return self._pitches

    @property
    def bass(self) -> Pitch:
        """The lowest pitch."""
        return self._pitches[0]

    @property
    def pitch_names(self) -> tuple[PitchName, ...]:
        """Distinct spelled pitch names, in order of first appearance from the bass up."""
        return tuple(dict.fromkeys(p.pitch_name for p in self._pitches))

    @property
    def pitch_class_set(self) -> PCSet | None:
        """The 12-tone pitch-class set, or ``None`` if a pitch is microtonal."""
        from musicai.theory.pitchclass import PCSet  # noqa: PLC0415

        if any(p.semitones.denominator != 1 for p in self._pitches):
            return None
        return PCSet(self._pitches)

    @property
    def root(self) -> PitchName | None:
        """The root of a tertian triad or seventh chord, or ``None``."""
        return self._analysis[0] if self._analysis else None

    @property
    def quality(self) -> ChordQuality | None:
        """The tertian quality, or ``None``."""
        return self._analysis[1] if self._analysis else None

    @property
    def inversion(self) -> int | None:
        """0 for root position, 1 for first inversion, ...; ``None`` if not tertian."""
        if self._analysis is None:
            return None
        return (self.bass.pitch_name - self._analysis[0]).steps // 2

    @property
    def figure(self) -> str | None:
        """Figured-bass inversion symbol: ``""``, ``"6"``, ``"64"``, ``"7"``, ``"65"``, ...."""
        if self._analysis is None:
            return None
        inv = self.inversion
        if inv is None:  # pragma: no cover - analysis implies an inversion
            return None
        return (_SEVENTH_FIGURES if self._analysis[1].is_seventh else _TRIAD_FIGURES)[inv]

    @property
    def is_complete(self) -> bool:
        """Whether every tone of the tertian quality is present."""
        q = self.quality
        return q is not None and len(self.pitch_names) == len(q.intervals)

    def __contains__(self, item: object) -> bool:
        if isinstance(item, Pitch):
            return item in self._pitches
        if isinstance(item, PitchName):
            return item in self.pitch_names
        return False

    def __iter__(self) -> Iterator[Pitch]:
        return iter(self._pitches)

    def __len__(self) -> int:
        return len(self._pitches)

    def __add__(self, other: Interval) -> Chord:
        if isinstance(other, Interval):
            return Chord(p + other for p in self._pitches)
        return NotImplemented

    def __sub__(self, other: Interval) -> Chord:
        if isinstance(other, Interval):
            return Chord(p - other for p in self._pitches)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Chord):
            return self._pitches == other._pitches
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Chord, self._pitches))

    def __repr__(self) -> str:
        return f"Chord({' '.join(str(p) for p in self._pitches)!r})"

    def __reduce__(self) -> tuple[type[Chord], tuple[tuple[Pitch, ...]]]:
        return (Chord, (self._pitches,))


_NUMERALS = ("I", "II", "III", "IV", "V", "VI", "VII")
_RN_RE = re.compile(
    r"^(?P<acc>bb|b|##|#)?(?P<num>[IViv]+)(?P<sym>o|ø|/o|\+M|\+|M)?(?P<fig>7|65|43|42|2|64|6)?"
    r"(?:/(?P<sec>.+))?$"
)
_SLASHED_FIGURE_RE = re.compile(r"(\d*)/(\d+)$")  # "V6/4": figures take no slash
_ACC_ALTER = {"": 0, "b": -1, "bb": -2, "#": 1, "##": 2}
_SIXTH_RE = re.compile(r"^(?P<kind>It|Fr|Ger)(?P<fig>\d*)(?:/(?P<sec>.+))?$")
# Augmented sixths: figure, conventional root (degree, alteration), inversion, and the
# intervals above the bass, which is a minor sixth above the tonic.
_SIXTHS: dict[str, tuple[str, int, int, int, tuple[str, ...]]] = {
    "It": ("6", 4, 1, 1, ("P1", "M3", "A6")),
    "Fr": ("43", 2, 0, 2, ("P1", "M3", "A4", "A6")),
    "Ger": ("65", 4, 1, 1, ("P1", "M3", "P5", "A6")),
}
_SIXTH_BY_INTERVALS = {
    frozenset(Interval(i) for i in spec[4]): kind + spec[0] for kind, spec in _SIXTHS.items()
}


# Secondary targets are major and minor triads: a diminished triad is not tonicized.
_TARGET: dict[Mode, tuple[str | None, ...]] = {
    Mode.MAJOR: ("I", "ii", "iii", "IV", "V", "vi", None),
    Mode.MINOR: ("i", None, "III", "iv", "V", "VI", "VII"),
}
# Rank of a secondary reading: dominant (V) and leading-tone (viio) chords first.
_RELATION: dict[tuple[int, ChordQuality | None], int] = {
    (5, ChordQuality.DOMINANT_SEVENTH): 0,
    (5, ChordQuality.MAJOR): 0,
    (7, ChordQuality.DIMINISHED_SEVENTH): 1,
    (7, ChordQuality.HALF_DIMINISHED_SEVENTH): 1,
    (7, ChordQuality.DIMINISHED): 1,
}


def _in_key(names: Iterable[PitchName], key: Key) -> bool:
    """Return True if every pitch name is a degree of the key (minor may raise degree 7)."""
    for name in names:
        d = key.degree_of(name)
        if d.alter == 0:
            continue
        if key.mode is Mode.MINOR and d.number == 7 and d.alter == 1:
            continue
        return False
    return True


def _target(key: Key, number: int) -> str | None:
    """Return the diatonic triad on a degree of ``key`` as a secondary target, if it can be one.

    A diminished triad cannot be tonicized and gives ``None``.
    """
    if key.mode in _TARGET:
        return _TARGET[key.mode][number - 1]
    names = key.scale.pitch_names
    root = names[number - 1]
    third = (names[(number + 1) % 7] - root).semitones % 12
    fifth = (names[(number + 3) % 7] - root).semitones % 12
    numeral = _NUMERALS[number - 1]
    if fifth != 7:
        return None
    return numeral if third == 4 else numeral.lower()


class RomanNumeral(Immutable):
    """A Roman-numeral chord function, independent of any particular key.

    The numeral's case gives the triad quality (upper major, lower minor), ``o`` diminished,
    ``ø`` (or ``/o``) half-diminished, ``+`` augmented, ``M`` a major seventh and ``+M`` an
    augmented triad with a major seventh (``I+M7``). Figures give the inversion (``6``, ``64``
    for triads; ``7``, ``65``, ``43``, ``42`` or ``2`` for seventh chords), written without a
    slash (``V64``, not ``V6/4``). An accidental prefix alters the root (``bVI``), and ``/X``
    makes it secondary (``V7/V``).

    The three augmented sixths are written ``It6``, ``Fr43`` and ``Ger65``, as in RomanText
    and the When-in-Rome corpus. Each has the lowered sixth degree in the bass and the raised
    fourth degree above it. Their :attr:`quality` is ``None`` (they are not tertian
    qualities), :attr:`augmented_sixth` names the kind, and :attr:`degree` and
    :attr:`inversion` follow the figure: ``It6`` and ``Ger65`` are first inversions on the
    raised fourth degree, ``Fr43`` a second inversion on the second degree. They can be
    secondary (``Ger65/V``) but cannot be a target.

    A quality sign wins over the case of the numeral: ``Io`` and ``io`` are both diminished,
    ``i+`` and ``I+`` both augmented, and ``Iø7`` is half-diminished. Case matters only where
    no sign fixes the third (``V`` and ``v``, ``IM7`` and ``iM7``).

    Two numerals are equal when they name the same chord function, however they are written:
    ``V2`` equals ``V42`` and ``viiø7`` equals ``vii/o7``. :attr:`figure` and ``str`` keep the
    text as written.

    In minor keys the root comes from the natural minor scale, except that a diminished or
    half-diminished chord on the seventh degree uses the raised leading tone (``viio7`` in C
    minor is built on B).

    Parameters
    ----------
    figure : str
        The numeral, such as ``"V65"``, ``"viio7"``, ``"bVI"`` or ``"V7/V"``.

    Raises
    ------
    ValueError
        If the numeral cannot be parsed.

    Examples
    --------
    >>> rn = RomanNumeral("V65/V")
    >>> rn.chord(Key("C major"))
    Chord('F#3 A3 C4 D4')
    >>> RomanNumeral("bVI").root(Key("C major"))
    PitchName('Ab')
    >>> RomanNumeral("iv6").quality, RomanNumeral("iv6").inversion
    (<ChordQuality.MINOR: 'minor'>, 1)
    >>> RomanNumeral("V2") == RomanNumeral("V42"), RomanNumeral("V2").figure
    (True, 'V2')
    >>> RomanNumeral("Ger65").chord(Key("C major"))
    Chord('Ab3 C4 Eb4 F#4')
    """

    __slots__ = ("_alter", "_degree", "_figure", "_inversion", "_quality", "_secondary", "_sixth")
    _figure: str
    _degree: int
    _alter: int
    _quality: ChordQuality | None
    _inversion: int
    _secondary: RomanNumeral | None
    _sixth: str | None

    def __init__(self, figure: str) -> None:
        slashed = _SLASHED_FIGURE_RE.search(figure.strip())
        if slashed is not None:
            upper_fig, lower_fig = slashed.groups()
            msg = (
                f"cannot parse Roman numeral {figure!r}: write figures without a slash "
                f"({upper_fig + lower_fig!r}, not {upper_fig + '/' + lower_fig!r})"
            )
            raise ValueError(msg)
        sixth = _SIXTH_RE.match(figure.strip())
        if sixth is not None:
            self._init_sixth(figure.strip(), sixth)
            return
        m = _RN_RE.match(figure.strip())
        if m is None or m["num"].upper() not in _NUMERALS:
            msg = f"cannot parse Roman numeral {figure!r}"
            raise ValueError(msg)
        num, sym, fig = m["num"], m["sym"] or "", m["fig"] or ""
        upper = num.isupper()
        if num not in {n if upper else n.lower() for n in _NUMERALS}:
            msg = f"mixed-case numeral in {figure!r}"
            raise ValueError(msg)
        fig = "42" if fig == "2" else fig
        seventh = fig in _SEVENTH_FIGURES or sym in {"ø", "/o", "M", "+M"}
        quality = _numeral_quality(upper, sym, seventh, figure)
        figures = _SEVENTH_FIGURES if seventh else _TRIAD_FIGURES
        if fig == "" and seventh:
            fig = "7"
        if fig not in figures:
            msg = f"figure {fig!r} does not fit a {quality.value} chord in {figure!r}"
            raise ValueError(msg)
        self._set("_figure", figure.strip())
        self._set("_degree", _NUMERALS.index(num.upper()) + 1)
        self._set("_alter", _ACC_ALTER[m["acc"] or ""])
        self._set("_quality", quality)
        self._set("_inversion", figures.index(fig))
        self._set("_secondary", self._parse_target(m["sec"], figure))
        self._set("_sixth", None)

    def _init_sixth(self, figure: str, m: re.Match[str]) -> None:
        """Fill the fields of an augmented sixth (``It6``, ``Fr43``, ``Ger65``)."""
        kind = m["kind"]
        fig, degree, alter, inversion, _ = _SIXTHS[kind]
        if m["fig"] != fig:
            msg = f"cannot parse Roman numeral {figure!r}: write {kind + fig!r}"
            raise ValueError(msg)
        self._set("_figure", figure)
        self._set("_degree", degree)
        self._set("_alter", alter)
        self._set("_quality", None)
        self._set("_inversion", inversion)
        self._set("_secondary", self._parse_target(m["sec"], figure))
        self._set("_sixth", kind)

    @staticmethod
    def _parse_target(text: str | None, figure: str) -> RomanNumeral | None:
        """Parse the part after ``/``; an augmented sixth cannot be a target."""
        if not text:
            return None
        target = RomanNumeral(text)
        if target.augmented_sixth is not None:
            msg = f"an augmented sixth cannot be a secondary target in {figure!r}"
            raise ValueError(msg)
        return target

    @classmethod
    def analyze(
        cls, chord: Chord | None, key: Key, *, secondary: bool = False
    ) -> RomanNumeral | None:
        """Name a chord's function in a key, including secondary functions.

        A chord whose pitches all belong to ``key`` is named diatonically. Otherwise the
        chord is read as a secondary function: it is named in the scale of each other degree
        of ``key``, and the best reading is written ``numeral/target`` (``V7/V``, ``viio6/ii``).
        Readings are ranked: a dominant (``V``) or leading-tone (``viio``) chord in the
        tonicized key first, then the other diatonic functions. Only major and minor triads
        of ``key`` are targets (no ``V/viio``).

        An augmented sixth with the lowered sixth degree of ``key`` in the bass is named
        ``It6``, ``Fr43`` or ``Ger65``, with or without ``secondary``. With ``secondary``,
        one built on another degree's key is named ``Ger65/V`` and so on.

        Parameters
        ----------
        chord : Chord or None
            The chord. ``None`` (as in :attr:`musicai.fitness.Context.harmonies`, where no
            chord reading exists) gives ``None``.
        key : Key
            The key.
        secondary : bool, default False
            If true, chords outside ``key`` are read as secondary functions. The default keeps
            the chord-first genome and the fitness code unchanged; diatonic readings (with
            chromatic roots such as ``bVI``) are the same either way.

        Returns
        -------
        RomanNumeral or None
            The best numeral, or ``None`` if there is no chord or it is neither a supported
            tertian chord nor an augmented sixth. Use :meth:`candidates` for all readings.

        Examples
        --------
        >>> RomanNumeral.analyze(Chord("D4 F4 A4 C5"), Key("C major"))
        RomanNumeral('ii7')
        >>> RomanNumeral.analyze(Chord("B3 D4 F4 Ab4"), Key("c minor"))
        RomanNumeral('viio7')
        >>> RomanNumeral.analyze(Chord("D4 F#4 A4 C5"), Key("C major"), secondary=True)
        RomanNumeral('V7/V')
        >>> RomanNumeral.analyze(Chord("E4 G#4 B4 D5"), Key("C major"), secondary=True)
        RomanNumeral('V7/vi')
        >>> RomanNumeral.analyze(Chord("E3 G#3 B3"), Key("e minor"), secondary=True)
        RomanNumeral('I')
        >>> RomanNumeral.analyze(Chord("Ab3 C4 Eb4 F#4"), Key("C major"))
        RomanNumeral('Ger65')
        >>> RomanNumeral.analyze(None, Key("C major")) is None
        True
        """
        if chord is None:
            return None
        if chord.quality is None:
            sixth = _sixth_figure(chord, key)
            if sixth is not None:
                return cls(sixth)
            found = cls.candidates(chord, key) if secondary else []
            return found[0] if found else None
        if not secondary or _in_key(chord.pitch_names, key):
            return cls._diatonic(chord, key)
        if chord.root == key.tonic and not chord.quality.is_seventh:
            # A triad on the tonic with a chromatic third (Picardy, or the major tonic of a minor
            # key) is the tonic, not a secondary dominant.
            return cls._diatonic(chord, key)
        found = cls.candidates(chord, key)
        return found[0] if found else cls._diatonic(chord, key)

    @classmethod
    def candidates(cls, chord: Chord | None, key: Key) -> list[RomanNumeral]:
        """All secondary readings of a chord in ``key``, best first (empty if none).

        A chord inside ``key`` has no secondary reading and gives an empty list. So does an
        augmented sixth of ``key`` itself. An augmented sixth of another degree's key gives
        one reading (``Ger65/V``).

        Parameters
        ----------
        chord : Chord or None
            The chord to read. ``None`` gives an empty list.
        key : Key
            The key the chord appears in.

        Returns
        -------
        list of RomanNumeral
            Secondary readings such as ``V7/V``, best first.

        Examples
        --------
        >>> [str(r) for r in RomanNumeral.candidates(Chord("D4 F#4 A4 C5"), Key("C major"))]
        ['V7/V', 'VII7/iii']
        """
        if chord is None or _in_key(chord.pitch_names, key):
            return []
        tertian = chord.quality is not None
        if not tertian and _sixth_figure(chord, key) is not None:
            return []
        scored: list[tuple[int, int, RomanNumeral]] = []
        for number in range(2, 8):
            target = _target(key, number)
            if target is None:
                continue
            local = Key(key.degree(number), Mode.MAJOR if target[0].isupper() else Mode.MINOR)
            if not tertian:
                sixth = _sixth_figure(chord, local)
                if sixth is not None:
                    scored.append((2, number, cls(f"{sixth}/{target}")))
                continue
            if not _in_key(chord.pitch_names, local):
                continue
            reading = cls._diatonic(chord, local)
            if reading is None or reading.degree.alter != 0:
                continue
            rank = _RELATION.get((reading.degree.number, reading.quality), 2)
            text = f"{reading.figure}/{target}"
            scored.append((rank, number, cls(text)))
        scored.sort(key=lambda item: (item[0], item[1]))
        return [item[2] for item in scored]

    @classmethod
    def _diatonic(cls, chord: Chord, key: Key) -> RomanNumeral | None:
        """Name a chord by its root's degree in ``key`` (chromatic roots allowed, no secondary)."""
        if chord.root is None or chord.quality is None or chord.inversion is None:
            return None
        q = chord.quality
        spec = _QUALITY_SPELLING.get(q)
        if spec is None:
            return None
        upper, sym = spec
        deg = key.degree_of(chord.root)
        alter = deg.alter
        if key.mode is Mode.MINOR and deg.number == 7 and sym in {"o", "ø"}:
            alter -= (
                1  # a diminished vii in minor is written from the raised degree, as root() reads it
            )
        if alter.denominator != 1 or abs(alter) > 2:
            return None
        acc = {0: "", -1: "b", -2: "bb", 1: "#", 2: "##"}[int(alter)]
        num = _NUMERALS[deg.number - 1]
        num = num if upper else num.lower()
        figures = _SEVENTH_FIGURES if q.is_seventh else _TRIAD_FIGURES
        fig = figures[chord.inversion]
        return cls(f"{acc}{num}{sym}{fig}")

    @property
    def figure(self) -> str:
        """The numeral as written."""
        return self._figure

    @property
    def degree(self) -> ScaleDegree:
        """The root's scale degree, with any accidental prefix as its alteration."""
        return ScaleDegree(self._degree, self._alter)

    @property
    def quality(self) -> ChordQuality | None:
        """The chord quality, or ``None`` for an augmented sixth."""
        return self._quality

    @property
    def augmented_sixth(self) -> str | None:
        """``"It"``, ``"Fr"`` or ``"Ger"`` for an augmented sixth, otherwise ``None``."""
        return self._sixth

    @property
    def inversion(self) -> int:
        """0 for root position, 1 for first inversion, ...."""
        return self._inversion

    @property
    def secondary(self) -> RomanNumeral | None:
        """The tonicized function after ``/``, or ``None``."""
        return self._secondary

    def local_key(self, key: Key) -> Key:
        """Return the key this numeral is read in (the tonicized key if secondary).

        Parameters
        ----------
        key : Key
            The home key.

        Returns
        -------
        Key
            ``key`` itself, or the key of the secondary target.

        Examples
        --------
        >>> RomanNumeral("V7/ii").local_key(Key("C major"))
        Key('D minor')
        """
        if self._secondary is None:
            return key
        target = self._secondary
        major = target.quality is not None and target.quality.intervals[1] == Interval("M3")
        return Key(target.root(key), Mode.MAJOR if major else Mode.MINOR)

    def root(self, key: Key) -> PitchName:
        """Return the chord's root in a key.

        Parameters
        ----------
        key : Key
            The home key.

        Returns
        -------
        PitchName
            The root.

        Examples
        --------
        >>> RomanNumeral("V/V").root(Key("Bb major"))
        PitchName('C')
        """
        k = self.local_key(key)
        alter = self._alter
        if (
            k.mode is Mode.MINOR
            and self._degree == 7
            and self._quality
            in {
                ChordQuality.DIMINISHED,
                ChordQuality.DIMINISHED_SEVENTH,
                ChordQuality.HALF_DIMINISHED_SEVENTH,
            }
        ):
            alter += 1
        return k.pitch_name_of(ScaleDegree(self._degree, alter))

    def chord(self, key: Key, *, octave: int = 3) -> Chord:
        """Build the chord in close position in a key.

        Parameters
        ----------
        key : Key
            The home key.
        octave : int, default 3
            Octave of the bass note.

        Returns
        -------
        Chord
            The chord, stacked upward from the bass.

        Examples
        --------
        >>> RomanNumeral("I64").chord(Key("G major"))
        Chord('D3 G3 B3')
        """
        if self._sixth is not None:
            bass = (self.local_key(key).tonic + Interval("m6")).with_octave(octave)
            return Chord([bass + Interval(i) for i in _SIXTHS[self._sixth][4]])
        assert self._quality is not None  # only an augmented sixth has no quality
        root = self.root(key).with_octave(octave)
        return Chord.from_root(root, self._quality, self._inversion, octave=octave)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, RomanNumeral):
            return self._fields() == other._fields()
        return NotImplemented

    def __hash__(self) -> int:
        return hash((RomanNumeral, self._fields()))

    def _fields(self) -> tuple[object, ...]:
        """Return the parsed fields that equality and hashing compare (not the text)."""
        return (
            self._degree,
            self._alter,
            self._quality,
            self._inversion,
            self._secondary,
            self._sixth,
        )

    def __repr__(self) -> str:
        return f"RomanNumeral({self._figure!r})"

    def __str__(self) -> str:
        return self._figure

    def __reduce__(self) -> tuple[type[RomanNumeral], tuple[str]]:
        return (RomanNumeral, (self._figure,))


def _sixth_figure(chord: Chord, key: Key) -> str | None:
    """Return ``"It6"``, ``"Fr43"`` or ``"Ger65"`` if ``chord`` is that augmented sixth of ``key``.

    The lowered sixth degree (a minor sixth above the tonic) must be in the bass.
    """
    bass = chord.bass.pitch_name
    if bass != key.tonic + Interval("m6"):
        return None
    return _SIXTH_BY_INTERVALS.get(frozenset(n - bass for n in chord.pitch_names))


_QUALITY_SPELLING: dict[ChordQuality, tuple[bool, str]] = {
    ChordQuality.MAJOR: (True, ""),
    ChordQuality.MINOR: (False, ""),
    ChordQuality.DIMINISHED: (False, "o"),
    ChordQuality.AUGMENTED: (True, "+"),
    ChordQuality.DOMINANT_SEVENTH: (True, ""),
    ChordQuality.MINOR_SEVENTH: (False, ""),
    ChordQuality.MAJOR_SEVENTH: (True, "M"),
    ChordQuality.MINOR_MAJOR_SEVENTH: (False, "M"),
    ChordQuality.HALF_DIMINISHED_SEVENTH: (False, "ø"),
    ChordQuality.DIMINISHED_SEVENTH: (False, "o"),
    ChordQuality.AUGMENTED_MAJOR_SEVENTH: (True, "+M"),
}


_SEVENTH_BY_SYMBOL = {
    ("o", True): ChordQuality.DIMINISHED_SEVENTH,
    ("o", False): ChordQuality.DIMINISHED_SEVENTH,
    ("ø", True): ChordQuality.HALF_DIMINISHED_SEVENTH,
    ("ø", False): ChordQuality.HALF_DIMINISHED_SEVENTH,
    ("/o", True): ChordQuality.HALF_DIMINISHED_SEVENTH,
    ("/o", False): ChordQuality.HALF_DIMINISHED_SEVENTH,
    ("+M", True): ChordQuality.AUGMENTED_MAJOR_SEVENTH,
    ("+M", False): ChordQuality.AUGMENTED_MAJOR_SEVENTH,
    ("M", True): ChordQuality.MAJOR_SEVENTH,
    ("M", False): ChordQuality.MINOR_MAJOR_SEVENTH,
    ("", True): ChordQuality.DOMINANT_SEVENTH,
    ("", False): ChordQuality.MINOR_SEVENTH,
}
_TRIAD_BY_SYMBOL = {"o": ChordQuality.DIMINISHED, "+": ChordQuality.AUGMENTED}


def _numeral_quality(upper: bool, sym: str, seventh: bool, figure: str) -> ChordQuality:
    if not seventh:
        default = ChordQuality.MAJOR if upper else ChordQuality.MINOR
        return _TRIAD_BY_SYMBOL.get(sym, default)
    try:
        return _SEVENTH_BY_SYMBOL[(sym, upper)]
    except KeyError:
        msg = f"unsupported seventh-chord numeral {figure!r}"
        raise ValueError(msg) from None


class Cadence(enum.Enum):
    """Common-practice cadence types.

    Each member's value is its usual abbreviation.

    Attributes
    ----------
    description : str
        A one-line definition.

    Examples
    --------
    >>> Cadence.PERFECT_AUTHENTIC.value
    'PAC'
    >>> Cadence("HC").description
    'ends on V'
    """

    _value_: str
    description: str

    PERFECT_AUTHENTIC = ("PAC", "V(7)–I in root position, tonic in the soprano")
    IMPERFECT_AUTHENTIC = ("IAC", "V(7)–I without the conditions of a perfect authentic cadence")
    HALF = ("HC", "ends on V")
    PHRYGIAN_HALF = ("PHC", "iv6–V in minor, the bass falling by half step")
    DECEPTIVE = ("DC", "V(7)–vi (or another substitute for I)")
    PLAGAL = ("PC", "IV–I")

    def __new__(cls, abbreviation: str, description: str) -> Cadence:  # noqa: D102
        obj = object.__new__(cls)
        obj._value_ = abbreviation
        obj.description = description
        return obj
