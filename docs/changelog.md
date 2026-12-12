# Changelog

## Unreleased

- `analyze` reads each chord in context (`context=True`). On 21 held-out chorales the chord
  matches the analyst's 92% of the time (81% before). Broken chords are heard as chords. On
  piano, quartet and song movements by composers held out from development, the chord root
  matches 79% of the time (48% before), though chords still change more often than an
  analyst would write them. The chord weights are fitted on chorales and art songs together.
- New `musicai.analysis.local_keys`, which chooses local keys from the notes and chords.
  `analyze` now uses it, so numerals follow modulations. `analyze(score, modulate=False)`
  gives the earlier behavior. On 21 held-out Bach chorales the key matches the analyst's 88%
  of the time (50% before). Fitted to chorales, so other textures score lower.

- Change: `musicai.analysis.analyze` continues the previous harmony through a sonority with no
  chord reading, in place of a harmony with no numeral. On 305 Bach chorales this raises
  agreement with the When-in-Rome analyses from 84.2% to 85.6% (root), 76.7% to 77.9% (chord).

## 0.8.2 (2026-12-05)

- Fix: `RomanNumeral.analyze(None, key)` raised `AttributeError`; it now returns `None`, so
  the entries of `Context.harmonies` (which are `None` where no chord reading exists) can
  be passed to it directly.
- Docs: `Context.harmonies` says when an entry is `None`.

## 0.8.1 (2026-12-04)

- Fix: the `"Beethoven 5"` motif in `musicai.examples.motifs()` opened with a maxima rest
  (`r8`) instead of an eighth rest; it is now `re G4e G4e G4e Eb4h`.
- Docs: a tour of the built-in examples in the user guide.

## 0.8.0 (2026-12-03, preliminary release)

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
  phrase endings) returning located `Violation`s; `RuleSet` with ratio, penalty or sum
  aggregates; `Report`; `Context`. The `musicai.evo` layer: the `FixedRhythmVoices` genome; seven
  mutations, `OnePoint` and `VoiceExchange` crossover, `Repair`; a dependency-free
  `GeneticAlgorithm` with self-adaptive operator rates; a DEAP adapter (extra `evo`).
  `VoiceRange` and the `SATB` ranges in `musicai.score`. `load_chorale` reads modal keys from the
  final bass note.
  A reproduction of Donnelly and Sheppard (2011), which grows four parts from one chord:
  `musicai.fitness.donnelly2011` (its fifteen rules, scored out of 3) and
  `musicai.evo.donnelly2011` (the `FreeParts` genome, eleven mutation rules, crossover,
  duplication, inversion and the paper's GA); `RuleSet(empty=...)` sets the score of a rule
  with nothing to check.
  A revisited version of that GA (`musicai.evo.revisited`, `musicai.fitness.revisited`): the
  2011 rules plus voice-leading and form rules (`musicai.fitness.form`: `TargetLength`,
  `EndTogether`, `FinalDownbeat`), a fixed budget, and optional operator credit by
  probability matching.
- M4 (in progress): style models in `musicai.fitness` (`musicai.fitness.stats`): viewpoints
  (`ScaleDegrees`, `MelodicIntervals`, `Durations`, `RomanNumerals`, `Voicings`), a
  Witten-Bell-smoothed `NGramModel`, and `StyleModel`, fitted to a corpus with thresholds
  calibrated by cross-validation, saved as JSON, and turned into located `Likelihood` rules
  that mix with the chorale rules in a `RuleSet`. `Rule.name` may now be set per instance.
  The `ProgressionVoicing` genome (`musicai.evo.progression`): a Roman numeral (or a hold) and
  a voicing of its chord per melody note, with `default_numerals`, voice-led `voice()`, and
  its operators `ChangeNumeral`, `Revoice`, `Invert`, `SmoothVoicing`, `ProgressionOnePoint`
  and `ProgressionRepair`. `GeneticAlgorithm` runs either genome and picks matching default
  operators; `Individual.genotype` and `Result.genotype` are typed `Any`.
  A pymoo adapter (`musicai.evo.pymoo`, extra `moo`): NSGA-II or NSGA-III over either genome
  with MusicAI's operators, objectives `violations` and `surprisal`, returning a `Front` of
  non-dominated `Solution`s.
  Quality diversity (`musicai.evo.qd`): a dependency-free `MapElites` over either genome, with
  an `Archive` grid and descriptors `harmonic_rhythm`, `motion` and `sevenths`.
  Typed genetic programming (`musicai.evo.gp`): primitives typed from function annotations,
  `motif_primitives` (concatenation, diatonic shift and inversion, retrograde, augmentation,
  halves), a dependency-free `GeneticProgramming` loop and `to_deap` export.
  The pymoo adapter deduplicates its population and front by decoded score, not genotype.
- `NumeralPrior` (a corpus-fitted bias for `ProgressionVoicing`'s chord choices, saved as
  JSON) and the `PhraseCadence` rule (cadential root motion at interior phrase endings,
  in any key) (`experiments/progression_fixes`).
- `chorale_rules()` now includes `PhraseCadence` (nineteen rules); `interior_cadences=False`
  gives the eighteen of the M3 and M4 experiments, which now pass it. `bach_prior()` returns
  the bundled prior fitted to the training chorales; `ProgressionVoicing` stays neutral
  without one.
- `HarmonicFunction` (was `Function`, still importable with a warning); `PhraseCadence`
  accepts deceptive cadences; `GAConfig`, `GPConfig`, `MapElites.run` and `RuleSet` weights
  are validated; `PitchClass` has full ordering; `ScalaTuning` rejects non-positive periods
  and ratios. 154 edge-case tests (`tests/test_edges.py`).
- `musicai.examples`: ten bundled Bach chorales (no music21 needed), the Bach style model
  and `bits()`, controlled corruptions of Bach, precomputed MAP-Elites archives, motifs, and
  `to_dict`/`from_dict` for scores as plain data. `DEMOS.md` lists what a demo can show.
- Version 0.8.0, the first tagged preliminary release (the API may change before 1.0).
- Second audit pass (70 tests on the prior and cadence rule): `PhraseCadence` skips the
  melody's final note even when lower voices move under it; `NumeralPrior` rejects NaN and
  infinite values.
- Audit (1,208 bug-hunt tests in `tests/audit/`). Changes: a
  `ChordEvent` needs at least two pitches; `Scale` and `Key` reject unspellable tonics when
  constructed; `JustIntonation` accepts a pitch string; `str` and `repr` of scale degrees and
  events no longer raise past the named accidentals and durations; the augmented-leap rule
  handles intervals with no quality name; the music21 importer keeps chords after rests that
  music21 stretches, imports one-note chords as notes, and snaps rescaled float durations.
- Python 3.12 is supported.
- Faster: exact numbers convert to `Fraction` without revalidation (evaluating a rule set is
  about a third faster).
- `to_svg` works from any thread (Verovio's font path was set only for the importing
  thread).
