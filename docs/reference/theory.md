# Music theory (`musicai.theory`)

```{eval-rst}
.. automodule:: musicai.theory
   :no-members:

.. currentmodule:: musicai.theory

Time
----

.. autosummary::
   :toctree: generated

   Duration
   Offset
   NoteType
   NotatedValue
   Tuplet

Meter
-----

.. autosummary::
   :toctree: generated

   TimeSignature
   TimeSymbol
   Meter
   MeterMap

Pitch and intervals
-------------------

.. autosummary::
   :toctree: generated

   Pitch
   PitchName
   Step
   Accidental
   Interval
   Quality
   Spelling
   Speller

Pitch classes and sets
----------------------

.. autosummary::
   :toctree: generated

   PitchClass
   PCInterval
   PCSet

Keys and scales
---------------

.. autosummary::
   :toctree: generated

   Key
   KeyMap
   Mode
   Scale
   ScaleDegree

Chords
------

.. autosummary::
   :toctree: generated

   Chord
   ChordQuality
   RomanNumeral
   Cadence

Tuning
------

.. autosummary::
   :toctree: generated

   Tuning
   EqualTemperament
   RegularTemperament
   WellTemperament
   JustIntonation
   ScalaTuning
```

## Constants

**Durations.** `MAXIMA`, `LONGA`, `BREVE`, `WHOLE`, `HALF`, `QUARTER`, `EIGHTH`, `SIXTEENTH`,
`THIRTY_SECOND` and `SIXTY_FOURTH` are the undotted {class}`~musicai.theory.Duration` of each
{class}`~musicai.theory.NoteType`.

**Intervals.** `P1 A1 d2 m2 n2 M2 A2 d3 m3 n3 M3 d4 P4 A4 d5 P5 A5 m6 n6 M6 A6 d7 m7 n7 M7 d8 P8`
and the compounds `m9 M9 m10 M10 P11 P12 m13 M13 P15` are
{class}`~musicai.theory.Interval` constants (`n` is neutral).

**Tuning.** `TWELVE_TET` is 12-tone equal temperament at A4 = 440 Hz, the default for
{meth}`Pitch.frequency <musicai.theory.Pitch.frequency>`.
