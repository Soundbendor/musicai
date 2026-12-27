# Changelog

## Unreleased

- `analyze` labels augmented sixths (`It6`, `Fr43`, `Ger65`, and applied forms such as
  `Ger65/V`) when the chord is written as one and resolves to its dominant or a cadential
  six-four. The same sound spelled as a dominant seventh, or one that does not resolve, is
  still a seventh chord. An augmented sixth has no root and its numeral quality is `None`.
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

### Review fixes

A full review of the package fixed the items below. Seeded searches that use
`chorale_rules` can return a different (equally scored) result than before, because
some rules count differently. Searches with other fitness functions are unchanged.

**Theory**

- Fixed: diminished chords on the lowered or sharpened seventh degree of a minor key are labeled `bviio` and `#viio` and round-trip.
- Fixed: `RomanNumeral.candidates` names correct secondary targets in modal keys.
- Fixed: tunings can be pickled and copied. Their reprs show the reference pitch and frequency.
- Changed: `RegularTemperament` objects are equal only when they also agree on the exact fifth ratio. `ScalaTuning` and `JustIntonation` compare by value.
- Changed: `ScalaTuning` reads a one-line string as a file path.
- Changed: `JustIntonation(ratios=...)` requires `Interval` keys.
- Changed: `Key("C minor", Mode.MAJOR)` raises `ValueError`.
- Changed: non-integer arguments (floats, bools) raise `TypeError` in `PitchClass`, `PCInterval`, `PCSet`, `Pitch`, `Interval.from_steps`, `ScaleDegree`, `Tuplet`, `NotatedValue`, `TimeSignature`, `MeterMap` and `EqualTemperament`. `Accidental.from_alter` rejects floats.
- Changed: tuning frequencies and sizes must be positive finite numbers.
- Fixed: `Key.spell` keeps the key's own notes in keys with triple accidentals.
- Fixed: `Meter` and `MeterMap` reprs round-trip. `Duration.parse("3/0")` raises `ValueError`. `max_dots` is validated.
- Added: `Scale - Interval`.

**Score and file formats**

- MusicXML export: an accidental is shown on a struck note that follows a tie across the bar line. A fermata rest cut by a bar line gets one fermata. A zero-length score exports one whole-bar rest. Control characters are dropped. A lyric of only hyphens is a single syllable.
- music21 import: additive meters (`3+2/8`), a lone short bar (no longer a pickup), parts without measures, and plain streams are read correctly.
- `Score.bars`: bars past the end give an empty score. Negative bar numbers raise `ValueError`.
- `a + b` keeps the key of `b` when `a` has none.
- `Voice.merge_rests` no longer joins a rest onto a fermata rest.
- `Voice.delete` reports an out-of-range index clearly.
- A pickup bar longer than the music keeps its declared length.
- `musicai.io.midi` declares `__all__`.

**Fitness rules**

- `Spacing` now flags crossed adjacent voices that are more than the limit apart.
- `FinalCadence` accepts a plagal approach only from the chord on scale degree 4. Ii-I no longer passes.
- `PhraseEnding` no longer treats the melody's final fermata as an interior phrase ending.
- `SixFour` no longer counts a six-four that no other harmony follows.
- `FinalDownbeat` follows the meter map (pickups, meter changes) and names the right voice when a voice is empty.
- `RomanNumerals` keeps two chords that share a numeral across a key change as two tokens.
- `RuleSet(empty=...)` outside `[0, 1]`, a negative or NaN `Violation.severity`, and a non-positive `TargetLength` now raise `ValueError`.
- `Report.__str__` shows the score actually used for a rule with nothing to check.
- `NGramModel` is hashable and no longer divides by zero on an empty count table.
- `StyleModel.to_dict` and `save` write strict JSON (`null` for an infinite threshold or missing held-out value).

**Search engines**

- Fixed: `musicai.evo.pymoo.run(algorithm="nsga3")` with one objective no longer hangs. It raises `ValueError`.
- Fixed: a fitness or objective that returns NaN no longer wins or stops a search. The GA ranks it last and
  never keeps it as an elite, a MAP-Elites archive never stores it, and the pymoo adapter keeps it out of the front.
- Fixed: `Descriptor.bin` accepts infinite and very large values.
- Fixed: `MapElites.run` after a manual `MapElites.evaluate` call no longer skips that genotype or fails on an
  empty archive.
- Fixed: `Repair` keeps every pitch inside ranges narrower than an octave.
- Fixed: a very large `GAConfig.tau` no longer overflows in the middle of a run.
- Changed: `FixedRhythmVoices` rejects an empty `ranges` and a range with no pitch of the key. `ranges` may be an iterator.
- Changed: `OnePoint` checks `at` on construction. `MapElites` checks `crossover_rate`. `Archive` rejects duplicate
  descriptor names and `Descriptor` rejects infinite bounds.
- Changed: the DEAP and pymoo adapters check `population`, `generations` and their rates, and the DEAP adapter
  accepts `repair="default"` like the other engines.
- Docs: `Result.evaluations` and repeated `GeneticAlgorithm.run` calls are described. `deap.run` notes that it
  reseeds the global `random`.

**GP, progressions and the 2011 system**

- GP: a best tree that cannot be evaluated gives `value=None`. Failing or NaN scores rank last. Subtree mutation no longer raises on deep types. `Tree` checks arity. `GPConfig` checks `init_depth`. `GP` checks that every input has a value. Zero-argument primitives are rejected. `to_deap` orders inputs as documented.
- Progression: inverted sevenths encode as the seventh chord. `NumeralPrior.from_dict`, `probability`, `choose`, `root`, the vocabulary and leading holds are validated. A free voice with no chord tone in range raises a clear `ValueError`.
- 2011 and revisited GA: `Config` and `FreeParts` validate their settings. `encode` rejects durations and pitches the genome cannot hold. NaN fitness ranks last.
- Revisited GA: at least one elite is kept whenever `elite > 0`. `match_probabilities` validates its arguments.

**Analysis and DCML tools**

- Fixed: `analyze` no longer fails on sonorities with double flats or sharps, keeps all alternative readings, and does not call a cadence on a secondary dominant's target.
- Fixed: chord finding in dorian, phrygian, aeolian and locrian keys uses the minor weights.
- Fixed: `analyze` and `local_keys` reject a `change_cost` that is negative, infinite or not a number.
- Fixed: DCML labels are carried over barlines in `attach`, `spans`, `frames` and MIDI lyrics. `read_score_marks` reads D.C. And formatted text.
- Fixed: `read_table` reads files with a byte order mark and reports the file and line of a bad row.
- Fixed: `dcml_export` validates tempos, hop, span kinds and `appoggiatura_fraction`, keeps very short durations exact, and sorts tempo maps.
- Changed: `write_manifest` rejects a setting named `limits`.

**Project**

- Docs: reference pages for `musicai.analysis`, the DCML export and token matching.
- Experiments: corpus locations come from `MUSICAI_WIR_DIR` and `MUSICAI_DCML_DIR`.
- Packaging: the sdist no longer ships `experiments/`.

### Behavior changes after the review

These follow from the review and change behavior or seeded results.

**Theory**

- `RomanNumeral` equality and hashing compare the chord function, not the text: `V2` equals
  `V42` and `viiø7` equals `vii/o7`. `figure` keeps the text as written.
- New numeral sign `+M` for the augmented major seventh chord (`I+M7`). `RomanNumeral.analyze`
  now labels these chords.
- A quality sign wins over the numeral's case (`Iø7` is accepted, as `Io7` already was).
  A slashed figure such as `V6/4` raises with a hint to write `V64`.
- Augmented sixths have numerals: `It6`, `Fr43` and `Ger65` parse, build their chord, and
  `RomanNumeral.analyze` returns them (`Ab C Eb F#` in C major is `Ger65`, it was `None`), also
  as secondary chords (`Ger65/V`). `RomanNumeral.quality` is `None` for them and the new
  `RomanNumeral.augmented_sixth` names the kind.
- `RomanNumeral.candidates` no longer lists a diminished triad as a secondary target (no
  `VII/iio`, no `V/viio`).
- `Chord.pitch_class_set` is `None` for a microtonal chord. It raised before.
- `ScaleDegree + 0` keeps the alteration.
- `MeterMap.meter_at` and `MeterMap.starting_at` raise `ValueError` for a negative bar, as
  `bar_start` does. Bar 0 is the pickup in all three.

**Score and file formats**

- `to_musicxml` writes a key change that falls inside a bar. `Measure.key_changes` lists them.
- `Voice.between` and `Score.bars`: a clipped note keeps its lyric and articulations only on the
  piece with its start, and its fermata only on the piece with its end.
- `ChordEvent` keeps a repeated pitch once. A chord of one repeated pitch is rejected, and
  `from_music21` reads it as a note.
- Transposing a `ChordEvent` by semitones keeps two enharmonic pitches apart (B double flat
  and C triple flat stay two pitches) where respelling used to merge them.
- `VoiceBuilder.rest()` takes `fermata=` (keyword-only).
- The `musicai.io` page says that `musicai.io.ariatokens` needs ariautils from GitHub.

**Fitness**

- `musicai.fitness` exports `TargetLength`, `EndTogether`, `FinalDownbeat`, `revisited_rules`
  and `donnelly2011_rules`.
- `chorale_rules` takes a keyword `empty` (the score of a rule with nothing to check).
- A viewpoint that names a voice the score does not have raises `ValueError` (it was skipped
  silently). Use `0` and `-1` for the top and bottom voice of any score.
- `LeapSize`, `donnelly2011.LeapHeight` and the melodic viewpoints read a chord event inside a
  voice as its highest pitch. New `Context.melodies`.
- `donnelly2011.VoiceRange2011` counts only the parts it has a range for.
- `donnelly2011.ParallelFifths` documents that the interval is read by part order, so crossed
  parts are not reordered.
- The bundled `bach_style` model was refitted after the Roman-numeral viewpoint fix. Its mean on
  the held-out chorales moved from 3.3624 to 3.3626 bits.

**Search**

- `ProgressionVoicing` no longer voices a chord without its root: initializers, `voice()`,
  `Revoice` and `Invert` keep the root in the melody or a lower voice whenever a voice's range
  holds it. Where one voice cannot take the root in order, the nearest ordered column with the
  root is used before any voice crosses. Seeded results change.
- `bach_prior()` was refitted with the current encoding (an inverted seventh chord counts as a
  seventh chord), on the same 319 chorales. Seeded results that use the prior change.
- `musicai.evo.revisited` keeps every part in its range after a mutation (`FreeParts.clamp`,
  new). The 2011 GA is unchanged, and its drift out of range is documented.
- `donnelly2011.Config` documents that a population below 5 keeps no elite.
- `progression.START` is exported.

**Analysis and DCML tools**

- `write_manifest` takes its file path as a positional-only argument, so a setting can be named
  `path`.
- The private key and chord models moved to `musicai._analysis`. Public names and results are
  unchanged.
- Key finding (`local_keys`, `analyze`) counts a sonority for its written length. A rest is
  silence (the notes before it were counted through the rest), and the last sonority counts
  as long as it lasts (it counted one quarter note). The count tables were fitted again with
  this counting and the weights are unchanged. Local keys can differ in pieces with rests or
  a long last chord. Held-out chorales score the same (key 0.878).
- Every public function and class of `musicai.analysis`, `musicai.io.dcml`,
  `musicai.io.dcml_export`, `musicai.io.ariatokens` and `musicai.examples` has an Examples
  section, and the reference lists all 13 export constants.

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
