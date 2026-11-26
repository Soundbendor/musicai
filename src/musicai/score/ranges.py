"""Voice ranges: the span of pitches a voice may sing."""

from __future__ import annotations

from musicai.theory._immutable import Immutable
from musicai.theory.interval import Interval
from musicai.theory.key import Key
from musicai.theory.pitch import Pitch

__all__ = ["ALTO", "BASS", "SATB", "SOPRANO", "TENOR", "VoiceRange"]

_OCTAVE = Interval("P8")


def _as_pitch(p: Pitch | str) -> Pitch:
    return p if isinstance(p, Pitch) else Pitch(p)


class VoiceRange(Immutable):
    """The lowest and highest pitch a voice may sing, both included.

    Parameters
    ----------
    low, high : Pitch or str
        The limits.
    name : str, optional
        A label such as ``"alto"``.

    Raises
    ------
    ValueError
        If ``low`` is above ``high``.

    See Also
    --------
    SATB : The four chorale ranges.

    Notes
    -----
    Membership compares sounding pitch (``low <= p <= high`` by MIDI value), so an
    enharmonic spelling of a limit is inside the range.

    Examples
    --------
    >>> ALTO
    VoiceRange('G3', 'D5', name='alto')
    >>> Pitch("C5") in ALTO, Pitch("E5") in ALTO
    (True, False)
    >>> ALTO.clamp(Pitch("A5"))
    Pitch('A4')
    >>> [str(p) for p in VoiceRange("C4", "G4").pitches(Key("C major"))]
    ['C4', 'D4', 'E4', 'F4', 'G4']
    """

    __slots__ = ("_high", "_low", "_name")
    _low: Pitch
    _high: Pitch
    _name: str | None

    def __init__(self, low: Pitch | str, high: Pitch | str, *, name: str | None = None) -> None:
        lo, hi = _as_pitch(low), _as_pitch(high)
        if lo.semitones > hi.semitones:
            msg = f"range low {lo} is above high {hi}"
            raise ValueError(msg)
        self._set("_low", lo)
        self._set("_high", hi)
        self._set("_name", name)

    @property
    def low(self) -> Pitch:
        """The lowest pitch."""
        return self._low

    @property
    def high(self) -> Pitch:
        """The highest pitch."""
        return self._high

    @property
    def name(self) -> str | None:
        """The label, if any."""
        return self._name

    def clamp(self, pitch: Pitch) -> Pitch:
        """Return the pitch moved by whole octaves into the range, keeping its spelling.

        Parameters
        ----------
        pitch : Pitch
            Any pitch.

        Returns
        -------
        Pitch
            The pitch itself if it is in range, otherwise its lowest octave transposition
            at or above :attr:`low` (inside the range whenever the range spans an octave).

        Examples
        --------
        >>> BASS.clamp(Pitch("G4")), BASS.clamp(Pitch("C1"))
        (Pitch('G3'), Pitch('C3'))
        """
        p = pitch
        while p.semitones > self._high.semitones:
            p = p - _OCTAVE
        while p.semitones < self._low.semitones:
            p = p + _OCTAVE
        return p

    def pitches(self, key: Key, *, leading_tone: bool = True) -> tuple[Pitch, ...]:
        """Return the pitches of a key's scale inside the range, lowest first.

        Parameters
        ----------
        key : Key
            The key.
        leading_tone : bool, default True
            In a minor key, use the raised seventh degree (harmonic minor), as in
            common-practice harmony.

        Returns
        -------
        tuple of Pitch
            One pitch per scale step in the range.

        Examples
        --------
        >>> [str(p) for p in VoiceRange("E4", "A4").pitches(Key("a minor"))]
        ['E4', 'F4', 'G#4', 'A4']
        """
        names = list(key.scale.pitch_names)
        if leading_tone and key.mode.name == "MINOR":
            names[6] = key.tonic + Interval("M7")
        out: list[Pitch] = []
        for octave in range(self._low.octave - 1, self._high.octave + 2):
            for n in names:
                p = n.with_octave(octave)
                if p in self:
                    out.append(p)
        return tuple(sorted(out, key=lambda p: (p.semitones, p.diatonic_number)))

    def __contains__(self, item: object) -> bool:
        if isinstance(item, Pitch):
            return self._low.semitones <= item.semitones <= self._high.semitones
        return False

    def __eq__(self, other: object) -> bool:
        if isinstance(other, VoiceRange):
            return (self._low, self._high, self._name) == (other._low, other._high, other._name)
        return NotImplemented

    def __hash__(self) -> int:
        return hash((VoiceRange, self._low, self._high, self._name))

    def __repr__(self) -> str:
        name = "" if self._name is None else f", name={self._name!r}"
        return f"VoiceRange({str(self._low)!r}, {str(self._high)!r}{name})"

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_range, (self._low, self._high, self._name))


def _rebuild_range(low: Pitch, high: Pitch, name: str | None) -> VoiceRange:
    return VoiceRange(low, high, name=name)


#: Soprano range for chorale writing (generous textbook limits, checked against Bach).
SOPRANO = VoiceRange("C4", "A5", name="soprano")
#: Alto range.
ALTO = VoiceRange("G3", "D5", name="alto")
#: Tenor range.
TENOR = VoiceRange("C3", "A4", name="tenor")
#: Bass range.
BASS = VoiceRange("D2", "D4", name="bass")
#: The four chorale ranges, top to bottom.
SATB = (SOPRANO, ALTO, TENOR, BASS)
