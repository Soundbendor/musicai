# Changelog

## 0.0.1.dev0 (unreleased)

- M0: repository scaffolding, CI, documentation skeleton and test setup.
- M1: the `musicai.theory` algebra: `Duration`, `Offset`, `NoteType`, `NotatedValue`, `Tuplet`;
  `TimeSignature`, `Meter`, `MeterMap`; `Pitch`, `PitchName`, `Step`, `Accidental` (with quarter
  tones), `Interval`, `Quality`, `Spelling`; `PitchClass`, `PCInterval`, `PCSet`; `Key`, `Mode`,
  `Scale`, `ScaleDegree`; `Chord`, `ChordQuality`, `RomanNumeral`, `Cadence`; tunings
  (`EqualTemperament`, `RegularTemperament`, `WellTemperament`, `JustIntonation`, `ScalaTuning`).
- M2: the `musicai.score` layer: `Note`, `Rest`, `ChordEvent`, `Articulation`; `Voice` (with its
  algebra) and `VoiceBuilder`; `Texture`; `Part`, `Score`, `ScoreBuilder`; derived `Measure`,
  `NotatedEvent`, `Tie` and `Verticality` views. `KeyMap` in `musicai.theory`. The `musicai.io`
  layer: built-in MusicXML export (beams, tuplets, ties, accidentals, lyrics), music21 import and
  export, the Bach chorale corpus, and Verovio rendering. All 371 chorales round-trip.
