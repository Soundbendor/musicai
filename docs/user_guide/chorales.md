# The Bach chorales

MusicAI's demonstration task is four-part harmonization in the style of the Bach chorales. The
371 chorales in the music21 corpus load as MusicAI scores (this needs the `io` extra,
`pip install musicai[io]`; ten of them are also bundled with the base package, see
{doc}`built_in`):

```python
from musicai.io import chorales, load_chorale

names = chorales()  # 371 corpus names, in Riemenschneider order
s = load_chorale(1)  # by number, or load_chorale("bwv269")
print(s)
# <Score 'bwv269': 4 parts, 22 bars, 3/4, G major>
print([p.name for p in s.parts])
# ['Soprano', 'Alto', 'Tenor', 'Bass']
print(s["Soprano"].voice[:6])
# G4q G4h D5q B4q. A4e
```

Import keeps the written music. Tied notes become one longer note and consecutive rests one rest
(both are re-derived when the score is written out), grace notes are dropped and repeats are not
expanded. The key comes from the file, or, when the file gives only a key signature, from the
mode whose tonic is the final bass note (so a Dorian chorale on D with no sharps or flats is
read as D Dorian).

## Rendering

{meth}`Score.to_svg <musicai.score.Score.to_svg>` engraves a score with Verovio (the `render`
extra), and in a Jupyter notebook a score displays itself. The opening of chorale 1, as written by
MusicAI's MusicXML export:

```python
s.bars(0, 4).to_svg()
```

```{image} ../_static/bwv269-opening.svg
:alt: The opening of BWV 269 in four staves, engraved by Verovio from MusicAI's MusicXML export.
:width: 100%
```

## Harmony, slice by slice

{meth}`Score.verticalities <musicai.score.Score.verticalities>` gives one slice per change of
sound, with the key and beat strength attached, so Roman-numeral analysis is a short loop:

```python
from musicai.theory import RomanNumeral

for v in s.verticalities()[:6]:
    rn = RomanNumeral.analyze(v.chord, v.key)
    print(v.offset.value, v.beat_strength, [p.name for p in v.pitches], rn and rn.figure)
# 0 1 ['G4', 'D4', 'B3', 'G2'] I
# 1/4 0 ['G4', 'D4', 'B3', 'G3'] I
# 1/2 1 ['G4', 'E4', 'C4', 'E3'] IV6
# 5/8 2 ['G4', 'E4', 'B3', 'E3'] vi
# 3/4 1 ['D5', 'D4', 'A3', 'F#3'] V6
# 1 0 ['B4', 'D4', 'G3', 'G3'] I
```

## Round trips

Every chorale survives a full round trip, music21 → MusicAI → MusicXML → music21 → MusicAI,
with identical parts, meter map and key map. This is checked for all 371 chorales in CI
(`tests/test_corpus.py`, run with `MUSICAI_CORPUS=1`).
