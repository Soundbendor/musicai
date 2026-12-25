# Theory primer: points and vectors

MusicAI gives music an algebra. Every domain separates **points** (positions) from **vectors**
(distances):

| Domain | Point | Vector |
|---|---|---|
| Time | `Offset` | `Duration` |
| Pitch | `Pitch` (spelled, with octave) | `Interval` (spelled, signed) |
| Pitch class | `PitchClass` (mod 12) | `PCInterval` (mod 12) |
| Diatonic | `ScaleDegree` (in a key) | `int` (scale steps, mod 7) |

The rules are the same in every domain:

- point + vector → point
- point − point → vector
- vector ± vector → vector
- scalar × vector → vector
- point + point → `TypeError`

Every example on this page is run as a test.

```python
>>> from fractions import Fraction
>>> from musicai.theory import *
>>> Pitch("C4") + M3
Pitch('E4')
>>> Pitch("E4") - Pitch("C4")
Interval('M3')
>>> Pitch("C4") + Pitch("E4")
Traceback (most recent call last):
...
TypeError: unsupported operand type(s) for +: 'Pitch' and 'Pitch'

```

## Time

Durations are exact fractions in whole-note units. Floats are rejected, because a triplet
eighth (1/12) has no exact float.

```python
>>> QUARTER + EIGHTH == QUARTER.dotted() == Duration(3, 8)
True
>>> QUARTER * Fraction(2, 3)
Duration(1, 6)
>>> Duration.parse("q+s")
Duration(5, 16)

```

A `Duration` is a value. How it is *written* (note type, dots, tuplet, ties) is a separate
step, `spell()`, which can follow a meter:

```python
>>> [str(v) for v in Duration(5, 16).spell()]
['q', 's']
>>> [str(v) for v in Duration(1, 6).spell()]
['q(3:2)']
>>> m = Meter("4/4")
>>> [str(v) for v in m.spell(Duration(1, 2), Duration(1, 4))]   # half note on beat 2
['q', 'q']
>>> [m.beat_strength(Duration(k, 8)) for k in range(8)]
[0, 3, 2, 3, 1, 3, 2, 3]

```

## Pitch

Pitches are spelled, and spelling is identity:

```python
>>> Pitch("C4") + d4
Pitch('Fb4')
>>> Pitch("C#4") == Pitch("Db4")
False
>>> Pitch("C#4").is_enharmonic(Pitch("Db4"))
True
>>> ~M3                               # interval inversion
Interval('m6')

```

Adding a number to a pitch is ambiguous (semitones or scale steps?), so it raises. Say which
you mean:

```python
>>> Pitch("C4").transpose(3)                          # semitones, sharps by default
Pitch('D#4')
>>> Pitch("C4").transpose(3, spelling=Key("Bb major"))
Pitch('Eb4')
>>> Pitch("E4").transpose_diatonic(2, Key("C major"))  # scale steps
Pitch('G4')

```

## Quarter tones

Chromatic values are exact fractions of a semitone, so quarter-tone accidentals and neutral
intervals stay exact and spelled. In pitch names, `+` is a half sharp and `d` a half flat:

```python
>>> Pitch("C4") + n3                  # a neutral third
Pitch('Ed4')
>>> Pitch("Ed4").semitones, Pitch("Ed4").midi, Pitch("Ed4").cents_deviation
(Fraction(127, 2), 64, Fraction(-50, 1))

```

## Harmony

```python
>>> Key("c minor").chord("viio7")
Chord('B3 D4 F4 Ab4')
>>> RomanNumeral.analyze(Chord("B2 D3 F3 G3"), Key("C major"))
RomanNumeral('V65')
>>> RomanNumeral.analyze(Chord("Ab3 C4 Eb4 F#4"), Key("C major"))   # an augmented sixth
RomanNumeral('Ger65')
>>> PCSet([7, 11, 2, 5]).prime_form()
(0, 2, 5, 8)

```

Numeral signs: case gives the triad (`V` major, `v` minor), `o` diminished, `ø` half-diminished, `+`
augmented, `M` a major seventh, `+M` an augmented triad with a major seventh (`I+M7`). Figures give
the inversion (`6`, `64`, `7`, `65`, `43`, `42`), a prefix alters the root (`bVI`), and `/X` makes
the chord secondary (`V7/V`). The augmented sixths are `It6`, `Fr43` and `Ger65`.

## Tuning

Frequency is a separate concern: `pitch.frequency(tuning=...)`, with 12-tone equal temperament at
A4 = 440 Hz by default. Because spelling is kept, tunings that tell enharmonics apart work
properly:

```python
>>> round(Pitch("C4").frequency(), 3)
261.626
>>> mt = RegularTemperament.meantone()
>>> mt.frequency(Pitch("G#4")) < mt.frequency(Pitch("Ab4"))
True
>>> JustIntonation(Pitch("C4")).ratio(Pitch("A4"))
Fraction(5, 3)

```
