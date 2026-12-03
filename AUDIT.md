# Audit (bug hunt after M4)

PI request 2026-12-01: after M4, build a very large set of unit tests to find problems, then fix
them. Tests live in `tests/audit/`; each finding below has an id, the test that shows it, a
severity and its status.

Severity: **bug** (wrong result or crash on valid input), **api** (surprising or inconsistent
behavior, undocumented limits), **nit** (messages, docs).

Summary: about 1,200 tests (many of them Hypothesis properties run 1,000 times each under the
`ci` profile) over every layer. The theory algebra, score layer, rules, genomes and searches
are correct on ordinary input: exhaustive tables (chords over 16 roots x 11 qualities in every
voicing, numerals in 26 keys, meter spelling and bar-location grids) and metamorphic tests
(rule results unchanged under transposition and under 4/4 to 4/2 time-scaling) all pass. The
findings sit at the edges: extreme spellings, music21 import quirks and one-pitch chords.
All are fixed or documented (decision 72); `tests/audit/test_audit_regressions.py` pins each
fix. All 371 chorales import identically before and after the fixes, so no M4 result
changes. Run with `bash logs/audit.sh` (ci profile, 4 workers).

A twelfth issue was found while summarizing M4 rather than by these tests: the pymoo
adapter deduplicated by genotype, so `ProgressionVoicing` fronts filled with copies of one
score (decision 71, fixed in 36720d1, test in `tests/test_pymoo.py`).

| Id | Layer | Severity | Finding | Test | Status |
|---|---|---|---|---|---|
| T1 | theory | nit | `JustIntonation(PitchName("C"))` fails with an unrelated `TypeError` (unsupported `-` between PitchName and Pitch) instead of saying the tonic must be a Pitch. | manual | fixed: takes a Pitch or str, else a TypeError asking for an octave |
| T2 | theory | api | `Scale.from_mode` accepts a tonic whose scale cannot be spelled (e.g. `D#+` major needs a 5/2-semitone accidental); the `ValueError` only appears later, on iteration. | `test_audit_theory.py::TestScale::test_seven_distinct_steps` | fixed: `Scale` and `Key` raise on construction |
| S1 | score | api | `ChordEvent` accepts a single pitch (its docstring says "several pitches"). Such a voice is not `is_monophonic`, and MusicXML/music21 round trips turn `<C4>w` into the note `C4w`. Either normalize one-pitch chords to notes or reject them. | `test_audit_score.py::TestVoiceStructure::test_notes_and_pitches` | fixed: `ChordEvent` needs two pitches; one-note music21 chords import as notes |
| I1 | io | bug | music21 import loses part of a chord: music21 10.5.2 stretches a whole rest to the full bar when a chord follows it in a bar longer than a whole note (5/4, 3/2, ...), and `_voice_from_stream` then drops the chord fragment it overlaps as "an overlap inside one voice". `C4w rl+w <C4 E4>w` in 5/4 comes back as `C4w rl+w+q <C4 E4>h.`. Our MusicXML is correct; the importer should clip a rest at the next event's start. | `test_audit_score.py::test_music21_round_trip` | fixed: the importer clips a rest at the next event |
| T3 | theory | bug | An interval between two valid pitches can have no quality name (beyond triply augmented or diminished, e.g. `Cbbb3` to `B#3`: 6 steps, 15 semitones). `Pitch - Pitch` returns it, but `str`/`.name` raise, so any rule that formats a message with it crashes (`chorale_rules().evaluate(Score([Voice("Cbbb3q B#3q")]))` raises). `str()` of a value should never raise. | `test_audit_fitness.py::test_rules_never_crash` | fixed: `AugmentedLeap` treats unnamed intervals as augmented |
| T4 | theory | bug | `str(ScaleDegree)` raises for alterations beyond ±3 (`Key("F# minor").degree_of(Pitch("Cbbb4"))`), which crashes the `scale-degree` viewpoint. | `test_audit_fitness.py::test_viewpoints_never_crash` | fixed: fallback spelling (`####2`, `2-7/2`) |
| T5 | theory | nit | `MeterMap.bar_start(0)` returns offset 0 when there is no pickup (bar 0 does not exist; bars are numbered from 1), so `bar_start(0) == bar_start(1)`. It should raise, or the docs should say so. | manual | documented (callers rely on it) |
| R1 | fitness | api | `CompleteChord`'s docstring says "an open fifth whose third is missing" counts against it, but the rule skips sonorities whose harmony is unidentified, and an open fifth is unidentified, so it never fires there (`harmony` flags it instead, "is not a chord"). Fix the docstring or count unidentified two-name sonorities. | `test_audit_rules.py::test_rule_case[complete-chord:C and G only]` | documented (Harmony flags open fifths) |
| I2 | io | api | A malformed file (music21 corpus `beethoven/opus59no2/movement2`, overfull bar 96, which music21 rescales) imports with durations such as 1365/4096 and 341/4096 (near 1/3 and 1/12), which cannot be written back: `to_musicxml` raises "duration 1/4096 is too short to write". 79 of 80 sampled corpus works (Mozart, Beethoven, Haydn, Palestrina, Josquin, Monteverdi, Joplin, ...) import and round-trip exactly. Snap imported durations to the nearest notatable value, or warn. | `logs/audit_corpus.py` | fixed: rescaled float durations snap to simple fractions |
| S2 | score | bug | `repr()`/`str()` of an event whose duration cannot be spelled raises (`Note.__repr__` spells the duration), so even printing the bad note in I2 fails. Fall back to the fraction (e.g. `Note('C4', '1365/4096')`). | manual | fixed: unwritable durations print as fractions |
| E1 | evo | nit | `donnelly2011.Result.history` has `generations + 1` entries (it includes the initial population as generation 0) while its docstring says "one entry per generation". Say so in the docstring. | `test_audit_2011.py::test_small_2011_run` | documented |

## Second pass (2026-12-02): the numeral prior and the phrase-cadence rule

After decisions 75–76, `tests/audit/test_audit_progression_fixes.py` (70 tests) checks
`NumeralPrior` (probabilities sum to one, deterministic draws, JSON round trip, input
validation, fitting counts every position), `bach_prior()`, the genome with a prior, and
`PhraseCadence` (Bach's failure rate, bounds, transposition invariance, random scores of
one to four voices). The existing audit's transposition and robustness tests now include
the rule, since it is part of `chorale_rules()`.

| Id | Layer | Severity | Finding | Test | Status |
|---|---|---|---|---|---|
| F1 | fitness | bug | `PhraseCadence` treated the melody's last fermata as an interior phrase when the lower voices move on under it (27 of 351 chorales, e.g. BWV 38.6), so the final cadence was scored twice (`FinalCadence` owns it). `calibrate.py` had the same test. | `test_phrase_cadence_bounds_and_locations[bach/bwv38.6]` | fixed: the melody's last note is skipped; calibration rerun (Bach: 5 percent fail, was 6). GA outputs copy the melody's rhythm, so no GA result changes; Bach's row in `progression_fixes` is recomputed. |
| E2 | evo | api | `NumeralPrior` accepted NaN and infinite counts and an infinite smoothing, which make every probability NaN. | `test_bad_counts_are_rejected`, `test_bad_smoothing_is_rejected` | fixed: must be finite |

## Third pass (2026-12-02): edge cases

`tests/test_edges.py` (154 tests) starts from the lines no test reached and the boundaries
next to them: comparisons and arithmetic with foreign types, input validation, fallbacks,
one-note and empty melodies, tiny populations and degenerate settings. Coverage rose from
97 to 98 percent (uncovered lines 174 → 85).

| Id | Layer | Severity | Finding | Test | Status |
|---|---|---|---|---|---|
| E3 | evo | bug | `GAConfig` validated nothing: `tournament=0` crashed mid-run ("max() iterable argument is empty"); `crossover_rate=1.5`, negative `tau`, `min_rate` ≥ 1 and negative counts ran silently. `GPConfig` likewise. | `test_ga_config_rejects_bad_settings`, `test_gp_config_rejects_bad_settings` | fixed: checked on construction (elitism above the population is still clipped) |
| E4 | evo | api | `MapElites.run(batch=0)` returned an empty archive; negative iterations were ignored. | `test_map_elites_rejects_bad_budgets` | fixed: raises |
| F2 | fitness | api | `RuleSet` accepted NaN and infinite weights, so fitness became NaN. | `test_rule_weights_must_be_finite_and_non_negative` | fixed |
| T6 | theory | bug | `PitchClass` had `<` but not `<=`, `>`, `>=`. | `test_orderings_are_consistent` | fixed |
| T7 | theory | bug | `ScalaTuning` accepted a period of zero or below (nonsense frequencies) and let ratios such as `3/0` or `0/1` escape as `ZeroDivisionError` or "math domain error". | `test_scala_rejects_non_positive_period`, `test_scala_rejects_non_positive_ratios` | fixed: clear `ValueError` |
