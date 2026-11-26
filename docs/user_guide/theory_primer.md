# Theory primer: points and vectors

:::{note}
This page describes the planned design for milestone M1. The code blocks are not runnable yet.
When M1 lands, they become tested `>>>` examples.
:::

MusicAI gives music an algebra. Every domain separates **points** (positions) from **vectors**
(distances):

| Domain | Point | Vector |
|---|---|---|
| Time | `Offset` | `Duration` |
| Pitch | `Pitch` (spelled, with octave) | `Interval` (spelled, signed) |
| Pitch class | `PitchClass` (mod 12) | `PCInterval` (mod 12) |
| Diatonic | `ScaleDegree` (in a key) | `Steps` (mod 7) |

The rules are the same in every domain:

- point + vector → point
- point − point → vector
- vector ± vector → vector
- scalar × vector → vector
- point + point → `TypeError`

So `C4 + E4` is an error, while `C4 + M3 == E4` and `E4 - C4 == M3`.

## Time

Durations are exact fractions in whole-note units:

```python
QUARTER + EIGHTH == QUARTER.dotted() == Duration(3, 8)
(QUARTER * Fraction(2, 3)).spell()  # a quarter-note triplet
(QUARTER + SIXTEENTH).spell()  # 5/16: a quarter tied to a sixteenth
```

A `Duration` is a value, and how it is *written* (note type, dots, tuplet, ties) is a separate
step, `spell()`.

## Pitch

Pitches are spelled, and spelling is identity:

```python
C4 + M3 == E4
C4 + d4 == Fb4  # spelling is preserved
~M3 == m6  # interval inversion
Cs4 != Db4  # no enharmonic equality
Cs4.is_enharmonic(Db4)  # True
C4.transpose(4, spelling=Spelling.SHARPS)
```

Chromatic values are exact fractions of a semitone, so quarter-tone accidentals and neutral
intervals (a neutral third is 3½ semitones) stay exact and spelled.

## Tuning

Frequency is a separate concern: `pitch.frequency(tuning=...)`, with 12-tone equal temperament at
A4 = 440 Hz by default. Because spelling is kept, tunings that tell enharmonics apart
(Pythagorean, meantone, well temperaments) work properly.
