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

Nothing is implemented yet.
"""

__all__: list[str] = []
