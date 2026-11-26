"""Music-theory algebra: the core of MusicAI (milestone M1).

Each domain separates *points* (positions) from *vectors* (distances):

=============  ===============  ===================
Domain         Point            Vector
=============  ===============  ===================
Time           ``Offset``       ``Duration``
Pitch          ``Pitch``        ``Interval``
Pitch class    ``PitchClass``   ``PCInterval``
Diatonic       ``ScaleDegree``  ``int`` (steps)
=============  ===============  ===================

Point + vector is a point, point - point is a vector, vector +/- vector is a vector, and
scalar * vector is a vector. Point + point raises :class:`TypeError`.

Examples
--------
>>> from musicai.theory import QUARTER, EIGHTH, Offset
>>> QUARTER + EIGHTH == QUARTER.dotted()
True
>>> Offset(0) + QUARTER
Offset(1, 4)
"""

from musicai.theory.chord import (
    Cadence,
    Chord,
    ChordQuality,
    RomanNumeral,
)
from musicai.theory.duration import (
    BREVE,
    EIGHTH,
    HALF,
    LONGA,
    MAXIMA,
    QUARTER,
    SIXTEENTH,
    SIXTY_FOURTH,
    THIRTY_SECOND,
    WHOLE,
    Duration,
    NotatedValue,
    NoteType,
    Offset,
    Tuplet,
)
from musicai.theory.interval import (
    A1,
    A2,
    A4,
    A5,
    A6,
    M2,
    M3,
    M6,
    M7,
    M9,
    M10,
    M13,
    P1,
    P4,
    P5,
    P8,
    P11,
    P12,
    P15,
    Interval,
    Quality,
    d2,
    d3,
    d4,
    d5,
    d7,
    d8,
    m2,
    m3,
    m6,
    m7,
    m9,
    m10,
    m13,
    n2,
    n3,
    n6,
    n7,
)
from musicai.theory.key import (
    Key,
    KeyMap,
    Mode,
    Scale,
    ScaleDegree,
)
from musicai.theory.meter import (
    Meter,
    MeterMap,
    TimeSignature,
    TimeSymbol,
)
from musicai.theory.pitch import (
    Accidental,
    Pitch,
    PitchName,
    Speller,
    Spelling,
    Step,
)
from musicai.theory.pitchclass import (
    PCInterval,
    PCSet,
    PitchClass,
)
from musicai.theory.tuning import (
    TWELVE_TET,
    EqualTemperament,
    JustIntonation,
    RegularTemperament,
    ScalaTuning,
    Tuning,
    WellTemperament,
)

__all__ = [
    "A1",
    "A2",
    "A4",
    "A5",
    "A6",
    "BREVE",
    "EIGHTH",
    "HALF",
    "LONGA",
    "M2",
    "M3",
    "M6",
    "M7",
    "M9",
    "M10",
    "M13",
    "MAXIMA",
    "P1",
    "P4",
    "P5",
    "P8",
    "P11",
    "P12",
    "P15",
    "QUARTER",
    "SIXTEENTH",
    "SIXTY_FOURTH",
    "THIRTY_SECOND",
    "TWELVE_TET",
    "WHOLE",
    "Accidental",
    "Cadence",
    "Chord",
    "ChordQuality",
    "Duration",
    "EqualTemperament",
    "Interval",
    "JustIntonation",
    "Key",
    "KeyMap",
    "Meter",
    "MeterMap",
    "Mode",
    "NotatedValue",
    "NoteType",
    "Offset",
    "PCInterval",
    "PCSet",
    "Pitch",
    "PitchClass",
    "PitchName",
    "Quality",
    "RegularTemperament",
    "RomanNumeral",
    "ScalaTuning",
    "Scale",
    "ScaleDegree",
    "Speller",
    "Spelling",
    "Step",
    "TimeSignature",
    "TimeSymbol",
    "Tuning",
    "Tuplet",
    "WellTemperament",
    "d2",
    "d3",
    "d4",
    "d5",
    "d7",
    "d8",
    "m2",
    "m3",
    "m6",
    "m7",
    "m9",
    "m10",
    "m13",
    "n2",
    "n3",
    "n6",
    "n7",
]
