# Voices and scores

The {mod}`musicai.score` layer builds musical lines and pieces from the theory types. Every object
is immutable: operations return new objects, and unchanged parts are shared rather than copied.
This makes copying an individual in a genetic algorithm free and makes fitness caching safe.

## Events

A {class}`~musicai.score.Note` is a pitch held for a duration, a {class}`~musicai.score.Rest` is
silence, and a {class}`~musicai.score.ChordEvent` is several pitches struck together. Durations
can be given as text in {meth}`Duration.parse <musicai.theory.Duration.parse>` syntax:

```python
>>> from musicai.score import Note, Rest, ChordEvent, Voice, Score, Part
>>> from musicai.theory import Interval, Key, Offset, Duration
>>> Note("F#4", "q.")
Note('F#4', 'q.')
>>> Note("C4", "q") + Interval("M3")
Note('E4', 'q')
>>> Note("C4", "q") * 2
Note('C4', 'h')
>>> ChordEvent("G3 B3 D4", "h", fermata=True).chord.quality.name
'MAJOR'

```

Events do not store ties. A tie is notation for one longer note, and it is written back when the
score is laid out in bars (see [Measures](#measures) below).

## Voices

A {class}`~musicai.score.Voice` is a monophonic line. Its offsets are derived from the durations,
so no edit can leave the timeline inconsistent. Voices are most easily written as tokens: a pitch
and a duration (`C#4q.`), `r` and a duration for a rest, `<...>` for a chord, and a trailing `^`
for a fermata.

```python
>>> v = Voice("C4q D4e E4e F4h")
>>> v.duration, v.offsets[3]
(Duration(1, 1), Offset(1, 2))
>>> v.at(Offset(3, 4))
Note('F4', 'h')

```

The voice algebra uses the same operators as the theory types:

| Expression | Meaning |
|---|---|
| `v + Interval` | transpose |
| `v1 + v2` | concatenate |
| `v1 \| v2` | stack in parallel, giving a {class}`~musicai.score.Texture` |
| `v * k` | scale every duration (augmentation and diminution) |
| `v.repeat(n)`, `v.retrograde()` | repetition, retrograde |
| `v.invert(axis)`, `v.invert_diatonic(axis, key)` | chromatic and diatonic inversion |
| `v[i]`, `v[i:j]`, `v.between(a, b)` | an event, a sub-voice, a time slice |

```python
>>> v + Interval("P5")
Voice('G4q A4e B4e C5h')
>>> v * Duration(1, 2).value
Voice('C4e D4s E4s F4q')
>>> v.invert_diatonic("C4", Key("C major"))
Voice('C4q B3e A3e G3h')
>>> v.retrograde() + v
Voice('F4h E4e D4e C4q C4q D4e E4e F4h')

```

These laws hold for every voice and are checked by property tests: `(v + i) - i == v`,
`(v1 + v2).duration == v1.duration + v2.duration`, `(v * k).duration == v.duration * k`,
`v.retrograde().retrograde() == v` and `v.invert(a).invert(a) == v`.

## Textures and scores

`v1 | v2` stacks voices into a {class}`~musicai.score.Texture`. A
{class}`~musicai.score.Score` adds named {class}`~musicai.score.Part` objects, a meter map (with
pickup and meter changes), a key map and metadata.

```python
>>> canon = Voice("C4q D4q E4h").repeat(2) | (Voice("rh") + Voice("C3q D3q E3h"))
>>> canon[1]
Voice('rh C3q D3q E3h')
>>> s = Score(
...     [Part("G4q E5h D5q C5h B4h", name="Soprano"), Part("G3q C3h G3q A3h G3h", name="Bass")],
...     meter="3/4", pickup=Duration(1, 4), key="C major", title="Example",
... )
>>> s
<Score 'Example': 2 parts, 4 bars, 3/4, C major>
>>> s["Bass"].voice.pitches[:2]
(Pitch('G3'), Pitch('C3'))
>>> (s + Interval("M2")).key
Key('D major')

```

Scores can be cut at bar lines and joined again, which is how crossover at bar lines works:

```python
>>> s.bars(1, 1)["Soprano"].voice
Voice('E5h D5q')
>>> s.bars(0, 1) + s.bars(2) == s
True

```

## Verticalities

{meth}`Score.verticalities <musicai.score.Score.verticalities>` slices the score wherever any
voice starts a note. Each {class}`~musicai.score.Verticality` gives what every voice is sounding,
which voices attack, the beat strength and the key. Harmony and voice-leading fitness functions
are built on these slices.

```python
>>> for v in s.verticalities()[:3]:
...     print(v.offset.value, v.beat_strength, v.attacks, v.chord)
0 1 (True, True) Chord('G3 G4')
1/4 0 (True, True) Chord('C3 E5')
3/4 1 (True, True) Chord('G3 D5')

```

## Measures

Bars are not stored. {meth}`Score.measures <musicai.score.Score.measures>` cuts the timeline at the
bar lines of the meter map, writes each piece with
{meth}`Meter.spell <musicai.theory.Meter.spell>` and ties pieces that belong to one note:

```python
>>> m1, m2 = Score(["C4h. D4h. E4h"], meter="4/4").measures()
>>> [(str(e.value), e.tie and e.tie.value) for e in m1.voices[0]]
[('h.', None), ('q', 'start')]
>>> [(str(e.value), e.tie and e.tie.value) for e in m2.voices[0]]
[('h', 'stop'), ('h', None)]

```

The measure view is what the MusicXML writer uses, so any score, however it was built or edited,
is written with correct bars and ties.
