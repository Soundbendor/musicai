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
- M3: the `musicai.fitness` layer: 18 chorale rules (range, leaps, crossing, overlap, spacing,
  parallel and hidden perfects, harmony with non-chord-tone analysis, complete chords, six-four
  chords, leading-tone doubling and resolution, seventh resolution, opening chord, final cadence,
  phrase endings) returning located `Violation`s; `RuleSet` with the 2011 ratio or a penalty
  aggregate; `Report`; `Context`. The `musicai.evo` layer: the `FixedRhythmVoices` genome; seven
  mutations, `OnePoint` and `VoiceExchange` crossover, `Repair`; a dependency-free
  `GeneticAlgorithm` with self-adaptive operator rates; a DEAP adapter (extra `evo`).
  `VoiceRange` and the `SATB` ranges in `musicai.score`. `load_chorale` reads modal keys from the
  final bass note.
