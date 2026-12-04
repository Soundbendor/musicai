# Demo-ready examples

What a demo of MusicAI (a Streamlit app, a notebook, a talk) can show today, built only on the
package. Every item runs without music21 or a network connection: real Bach comes from
`musicai.examples`. Timings were measured on one server CPU core (2026-12-03); Streamlit Community
Cloud is slower, so keep live runs at or below these sizes.

Install: `pip install "musicai[render,moo] @ git+https://github.com/Soundbendor/musicai@<commit>"`.
The base package has no dependencies. `render` (Verovio) draws scores as SVG and `moo` (pymoo)
runs NSGA-II. Pin a commit or the `v0.8.0` tag: the API may change before 1.0.

## Built-in data (`musicai.examples`)

| Function | What it gives | Cost |
|---|---|---|
| `chorales()`, `chorale(name)` | Ten Bach chorales (SATB, keys, meters, fermatas). These are the ones every experiment holds out, so no bundled model has seen them. | instant |
| `bach_style()`, `bits(score)` | An n-gram style model fitted on the other 321 chorales; `bits` gives "Bach-likeness" in bits per token (lower is more Bach-like; real Bach scores about 3.0–3.7). | instant |
| `corrupt(score, kind, seed=)` | Bach with the lower voices damaged: `bass-octave`, `alto-step`, `chord-tone` or `random`. The melody and rhythm are kept. | instant |
| `archives()`, `archive(name)` | Precomputed MAP-Elites archives (BWV 269, BWV 281): many different good harmonizations of one melody, laid out by harmonic rhythm × motion, each with its score, numerals, fitness and violations. | instant (about 10 min each to compute) |
| `motifs()` | Six well-known motifs with keys (BACH, Beethoven 5, Ode to Joy, Frère Jacques, Old Hundredth, Dies irae) for GP and transformations. | instant |
| `musicai.evo.bach_prior()` | How often Bach follows one chord with another (Roman numerals). | instant |
| `to_dict`, `from_dict` | Scores as plain JSON data (for caching or sharing state). | instant |

## Explorations (eight, each one capability)

1. **Music arithmetic** (`musicai.theory`). Type `C4 + M3`, `E4 - C4`, `QUARTER + EIGHTH`
   and see exact, spelled answers. Spelling matters: `C#4 != Db4`, yet both sound at the same
   frequency (`TWELVE_TET.frequency(p)`). Intervals invert and compound; durations are exact
   fractions (triplets, dots). Live: instant.
2. **Hear the tuning** (`EqualTemperament`, `JustIntonation`, `WellTemperament`, `ScalaTuning`).
   Play one chord in equal temperament and in just intonation, and show the cents that differ.
   The app synthesizes sine tones from `tuning.frequency(pitch)`; MusicAI has no audio of its
   own. Live: instant.
3. **Analyze a chorale** (`Context(score)`: `verticalities`, `chords`, `harmonies`
   (non-chord tones removed), `functions`, `keys`; `RomanNumeral.analyze(chord, key)`).
   Step through BWV 269 and label each chord: Roman numeral, function, passing and neighbor
   tones. Render with `musicai.io.to_svg`. Live: under a second.
4. **Bach breaks the rules** (`chorale_rules()`, 19 rules; `RuleSet.evaluate(score)` returns a
   `Report`; its `.violations` property holds located `Violation`s with rule, offset, voices and
   message). Mark them on the score. Even Bach
   collects 2–33 per chorale, and each one can be read and judged. Live: well under a second.
5. **Spot the real Bach** (`corrupt` and `bits`). Show the real chorale beside a corrupted one,
   let the visitor guess, then reveal the style model's verdict. On all ten chorales the model
   ranks them in the same order: Bach (about 3.4 bits) < bass an octave up (4.5) < alto a step
   up (5.2) < wrong chord tones (8.0) < random (9.8). `bach_style().rules()` locates the
   surprising notes. Live: instant.
6. **Harmonize a melody live** (`GeneticAlgorithm`, `GAConfig`). Choose a chorale melody,
   then compare the note-by-note genome (`FixedRhythmVoices`) with chords first
   (`ProgressionVoicing(score, prior=bach_prior())`, `init="harmonic"`). Plot the fitness curve
   from `result.history` and show the result's violations and bits. Live: population 30 × 40
   generations takes 13 s (chords first) or 18 s (note by note); 60 × 100 takes 60–80 s.
   Show progress, or offer the small setting only.
7. **Many good answers** (`archive(name)`). Plot the 8 × 8 grid (slow to fast harmony, still
   to active voices), colored by fitness; click a cell to see and hear that harmonization and
   its chords. Precomputed, so instant.
8. **Rules or style? The trade-off** (`musicai.evo.pymoo.run` with `violations(rules)` and
   `surprisal(bach_style())`). Run NSGA-II and plot the Pareto front: fewer violations against
   more Bach-like. Click a point to see its score. Live: population 30 × 20 generations takes
   16 s for about 8 front points.
9. **Grow a melody from a motif** (`musicai.evo.gp`: `motif_primitives(key)`,
   `GeneticProgramming`). Pick a motif, write a program by hand (`pset.parse("concat(motif,
   invert(motif))")`) or evolve one toward a target (length, range, ending on the tonic), and
   show the program tree beside the music it makes. Live: about 2 s per run.

That is nine; 1 and 2, or 7 and 8, can share a page if eight is the target.

## Not for the demo

- Reproducing the 2011 GA (`musicai.evo.donnelly2011`, `musicai.evo.revisited`): Evolving
  Harmony covers that already.
- `musicai.io.load_chorale` and the full corpus: needs music21 (large) and is slow to parse.
  Use `musicai.examples` instead.
- Experiment-scale runs (population 100 × 300, MAP-Elites 1,500 × 20): minutes to hours.
  Precompute them offline and ship the results as data, as `archive()` does.

## Asking for more

To ask for more bundled data (archives for other chorales, say) or a helper a demo needs, open
an issue. The data is rebuilt with `tools/build_examples.py` and tested in
`tests/test_examples.py`.
