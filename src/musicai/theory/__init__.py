"""Music-theory algebra: the core of MusicAI (milestone M1).

Each domain separates *points* (positions) from *vectors* (distances):

=============  ===============  ===================
Domain         Point            Vector
=============  ===============  ===================
Time           ``Offset``       ``Duration``
Pitch          ``Pitch``        ``Interval``
Pitch class    ``PitchClass``   ``PCInterval``
Diatonic       ``ScaleDegree``  ``Steps``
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
from musicai.theory.meter import Meter, MeterMap, TimeSignature, TimeSymbol

__all__ = [
    "BREVE",
    "EIGHTH",
    "HALF",
    "LONGA",
    "MAXIMA",
    "QUARTER",
    "SIXTEENTH",
    "SIXTY_FOURTH",
    "THIRTY_SECOND",
    "WHOLE",
    "Duration",
    "Meter",
    "MeterMap",
    "NotatedValue",
    "NoteType",
    "Offset",
    "TimeSignature",
    "TimeSymbol",
    "Tuplet",
]
