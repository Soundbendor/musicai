# MusicAI: a music-theoretic algebra for evolutionary computation

Status: design proposal, drafted 2026-11-25. M0–M3 are implemented (theory, score, io, fitness, evo); M4 is in progress. Decisions live in
[DECISIONS.md](DECISIONS.md), and this file reflects them.

## 1. Vision

MusicAI is a Python library that represents music the way theory and scores describe it, and makes
that representation **an algebra**: durations, pitches, intervals, keys and voices are typed values
with well-defined arithmetic. The algebra is designed so that **genetic algorithms and genetic
programming** can search over music directly. Variation operators and GP primitives are just the
algebra's operations, and fitness functions read theory-level structure (spelled chords, meter,
voice leading) rather than MIDI numbers.

It is meant first for Soundbendor lab projects and eventually for public release to the research
community, with documentation on the level of numpy or pandas.

**Niche.** Existing tools cover parsing (music21, partitura), MIDI (symusic, pretty_midi), tokens
(MidiTok) and rendering (Verovio, OSMD). None offers a music-aware toolkit for evolutionary
computation: published GA/GP music systems each rebuild their own genome and operators (usually
on top of DEAP, with "swap halves, shift a pitch" operators). MusicAI fills that gap and borrows
everything else.

**Not in scope.** No engraver, no MIDI parser and no tokenizer of our own. Those are adapters to
existing packages.

## 2. Design principles

1. **Close to theory and scores.** The primary objects are spelled pitches, notated durations, keys,
   meters and voices. Compact numeric views (numpy arrays, piano rolls, tokens) are *exports* for
   computation, not the core.
2. **Points vs vectors (affine structure).** Every domain separates *positions* from *distances*,
   and the type system enforces which arithmetic is meaningful:

   | Domain | Point (position) | Vector (distance) |
   |---|---|---|
   | Time | `Offset` | `Duration` |
   | Pitch | `Pitch` (spelled, with octave) | `Interval` (spelled, signed) |
   | Pitch class | `PitchClass` (Z12) | `PCInterval` (Z12) |
   | Diatonic | `ScaleDegree` (in a `Key`) | `Steps` (Z7) |

   Rules: point + vector → point; point − point → vector; vector ± vector → vector;
   scalar × vector → vector; point + point → `TypeError`. This is the principled balance between
   orthogonality and musical meaning: operations that are musically meaningless are type errors,
   not silent numbers.
3. **Exact arithmetic.** Time uses `fractions.Fraction`, never floats. Pitch and interval
   arithmetic is integer arithmetic on a (diatonic, chromatic) pair, so spelling is preserved by
   construction.
4. **Value vs spelling, in both domains.** A `Duration` is an exact rational, and how it is written
   (note type, dots, tuplet, ties) is a separate `spell()` step that may depend on meter. A `Pitch`
   is spelled, and its sounding value (`.midi`, `.frequency`) is a derived property.
5. **Rich, closed Enums.** Fixed concept sets are Enums with exact values and descriptive
   attributes (names, abbreviations, SMuFL glyphs). "No value" is `None`, never a `NONE` member.
6. **Immutable, hashable values everywhere.** Notes, chords, voices, parts and scores are frozen.
   Operations return new objects that share unchanged parts. Builders handle efficient
   construction. This makes GA copying free, fitness caching safe and duplicates detectable.
7. **Borrow, don't rebuild.** I/O, rendering, tokenization and search engines come from existing
   packages behind optional extras. The core depends only on the standard library.
8. **Documented laws.** Every algebraic law is written in the docs and checked by property-based
   tests.

## 3. Layer 1: `musicai.theory` (the algebra)

### 3.1 Time

- **`Duration`**: a signed exact rational in **whole-note units** (quarter = 1/4, eighth = 1/8), so
  `QUARTER + EIGHTH == QUARTER.dotted() == Duration(3, 8)`.
  - Operators: `+ - (unary -) abs`, `* /` by int or `Fraction`, `Duration / Duration → Fraction`
    (ratio), `// %` (how many fit, and the remainder, used to split at barlines), and total
    ordering, hashing and `bool`.
  - Constructors and constants: `WHOLE, HALF, QUARTER, …`, `.dotted(n)`, `.tuplet(actual, normal)`,
    `Duration.parse("q.")`.
  - `spell(meter=None, offset=None) → tuple[NotatedValue, ...]`: the tied sequence of written
    values (for example 5/16 → quarter tied to sixteenth). The result is meter-aware when a meter
    and offset are given.
  - Negative durations exist because they are vectors (`Offset − Offset`). Events require a
    positive duration.
- **`NoteType`** (Enum): maxima … 2048th. Its value is an exact `Fraction`, with attributes for
  name, abbreviation, SMuFL note glyph and rest glyph.
- **`NotatedValue`**: a `NoteType`, a dot count and an optional `Tuplet(actual, normal)`. It is how
  a single written note looks, and `.duration` gives its exact value.
- **`Offset`**: a position on the score timeline in whole notes from the start. Adding a
  `Duration` gives an `Offset`, and subtracting two offsets gives a `Duration`.
- **`Meter`** / **`TimeSignature`**: the beat hierarchy (strong and weak positions, compound vs
  simple), with `beat_strength(offset)` and barline positions. A `MeterMap` handles meter changes
  and pickup measures.

### 3.2 Pitch

- **`Step`** (Enum C–B, with diatonic index 0–6, natural semitones and line-of-fifths position).
  Steps form a cycle of seven: `Step + int → Step`, `Step − Step → int`. Octave is a plain integer
  (scientific pitch notation, C4 is middle C), not an Enum.
- **`Accidental`** (Enum): triple flat … triple sharp **plus quarter tones** (decision 19): half
  flat, sesquiflat, half sharp and sesquisharp, in Stein–Zimmermann notation. Every member's value
  is its exact `Fraction` alteration, with ASCII text (decision 29), a Unicode symbol, the MusicXML
  name and the SMuFL glyph name. Further sets (72-EDO arrows, maqam, makam) can be added as extra
  members with the same interface.
- **`Pitch`**: stored as the pair (diatonic number, exact semitones as a `Fraction`).
  - `Pitch + Interval → Pitch` and `Pitch − Pitch → Interval`, with spelling preserved
    (`C4 + d4 == Fb4`). `Interval + Pitch` works too.
  - `Pitch + int` is a `TypeError` whose message points to `transpose` (3.3).
  - **Equality is spelled identity**: `C#4 != Db4`. Sounding comparison uses `p.is_enharmonic(q)`
    or `.semitones`.
  - **Ordering** is a total order consistent with `==`: by (semitones, diatonic number), so
    `B#3 < C4 < C#4 < Db4`.
  - `.semitones` is exact, `.midi` is the nearest key (an `int`) and `.cents_deviation` is the
    rest, for pitch-bend export (decisions 20 and 22). `.pitch_class` raises for microtonal pitches
    (decision 23). `.respell(step)`, `.frequency(tuning)` and `Pitch.from_midi(n, spelling)` are
    available.
- **`Interval`**: the pair (diatonic steps, exact semitones), with quality and number derived
  (M3, d5, A4, P12, descending `-P5`).
  - Addition is componentwise and therefore exact: `M3 + m3 == P5`, `n3 + n3 == P5`,
    `M2 * 3 == A4`. Any pair is allowed; only `.quality` and `.name` fail for unnameable ones.
  - `-i` is the descending interval and `~i` the inversion (`~M3 == m6`, `~A8 == d1`). `.simple`,
    `.is_compound`, `.is_consonant(perfect_fourth=False)`, `.is_perfect_consonance()`,
    `.is_enharmonic()` and `.cents` are available.
  - **`Quality`** (Enum): P, M, m, A, d, AA, dd, AAA, ddd, plus the quarter-tone qualities neutral
    (n), semi-augmented and semi-diminished (sA, sd), and sesqui-augmented and sesqui-diminished
    (SA, Sd) (decisions 21 and 28).
- **`PitchName`**: a spelled pitch without an octave, such as F#. `PitchName + Interval`,
  `PitchName − PitchName` (ascending, within an octave), `.fifths`, `PitchName.from_fifths(f)` and
  `.with_octave(o)`.
- **`PitchClass`** / **`PCInterval`**: Z12 for set theory (12-TET only). T_n, I_n and M_k are
  the methods `transpose`, `invert` and `multiply` rather than operators, because a pitch class is
  a point (decision 32). **`PCSet`** has set operators, normal and prime forms (Rahn by default,
  Forte as an option; decision 33), the interval vector and the complement.

### 3.2a Tuning (decision 24)

Pitch spelling is notation, and frequency is a **`Tuning`**: `pitch.frequency(tuning=...)`, with
12-TET at A4 = 440 Hz as the default (`TWELVE_TET`). `Tuning` is a small protocol
(`frequency(pitch) → float`), so several systems sit behind one interface:

| Tuning | Notes |
|---|---|
| `EqualTemperament(divisions=12)` | The default. Any n-EDO (19, 24, 31, 53, 72…), mapped through the EDO's best fifth, so 19- and 31-EDO keep C♯ and D♭ apart. `strict=True` rejects pitches between steps. |
| `RegularTemperament(fifth_cents= or fifth_ratio=)` | Built from the line of fifths, so spelling matters (C♯ ≠ D♭). Presets: `pythagorean()` (exact `ratio()`), `meantone(comma=1/4, 1/3, 1/6, ...)`. |
| `WellTemperament(table)` | `from_fifths(tempering)` plus presets Werckmeister III, Kirnberger III, Vallotti and Young, computed from their comma fractions. Relevant to Bach performance practice. |
| `JustIntonation(tonic)` | 5-limit ratios from the *spelled* interval to the tonic, exact `ratio()`, with per-interval overrides. Adaptive JI is a later extension. |
| `ScalaTuning(scl, kbm)` | Scala `.scl` and `.kbm` files, the community standard with thousands of tunings. |

Spelled pitches are what let regular temperaments and just intonation work properly, an advantage
over MIDI-level tools. Quarter-tone accidentals take half of the tuning's chromatic semitone in
equal and regular temperaments; well temperaments and Scala tunings (12-key systems) raise for
microtonal pitches (decision 34). Frequency is a `float` because equal temperaments are irrational.

### 3.3 Transposition (one name, three meanings)

```python
p.transpose(M3)  # chromatic by spelled interval (same as p + M3)
p.transpose(4, spelling=key.Eb_major)  # by semitones, spelled to fit a key
p.transpose(4, spelling=Spelling.SHARPS)  # by semitones with a fixed spelling policy
p.transpose_diatonic(2, key=key.G_major)  # by scale steps within a key
```

Every pitched object (`Note`, `Chord`, `Voice`, `Part`, `Score`) has the same `transpose` and
`transpose_diatonic` methods.

### 3.4 Keys, scales, chords

- **`Mode`** (Enum: major, minor (natural, harmonic and melodic as `Scale` variants) and the church
  modes). **`Key`** is a tonic `PitchName` plus a `Mode`, with its signature, scale, `degree(n)` and
  `degree_of(pitch)`.
- **`ScaleDegree`** (a point: degree 1–7 with an optional alteration such as ♭6) and plain `int` steps (the
  vector, mod 7) cover diatonic arithmetic within a key.
- **`Chord`**: a spelled set of pitches with a root, quality (Enum), inversion and figured bass.
  **`RomanNumeral`** is a chord function relative to a `Key`, and `key.chord("V65")` builds a
  spelled `Chord`. **`Cadence`** (Enum): PAC, IAC, HC, DC, PC.

### 3.5 Other Enums (closed sets)

`Clef`, `Barline`, `Dynamic`, `Articulation`, `Ornament`, `Fermata`, `TieType`, `StemDirection`,
`VoiceRange` (SATB ranges: soprano C4–G5 and so on, configurable). Each has exact values and
attributes, and each is documented with a table in the docs.

## 4. Layer 2: `musicai.score`

- **Events**: `Note(pitch, duration, tie=None, articulations=(), …)`, `Rest(duration)` and
  `ChordEvent(chord, duration)`. All are frozen.
- **`Voice`**: a monophonic line, an immutable sequence of events. Offsets are derived (cumulative)
  rather than stored, so editing one event can never leave the timeline inconsistent.
- **Voice algebra** (decided, see DECISIONS.md):

  | Expression | Meaning |
  |---|---|
  | `v + Interval` | transpose |
  | `v1 + v2` | concatenate (sequence) |
  | `v1 \| v2` | stack in parallel, giving a `Texture` |
  | `v * k` | scale durations by `k` (augmentation or diminution, `k` an int or `Fraction`) |
  | `v.repeat(n)` | repetition |
  | `v.retrograde()` | retrograde (`reversed(v)` iterates events backwards, decision 42) |
  | `v.invert(axis)` / `v.invert_diatonic(axis, key)` | inversion |
  | `v[i]`, `v.at(offset)`, `v.between(a, b)` | event, event sounding at an offset, time slice |

- **`Texture`** (voices in parallel, from `v1 | v2`), **`Part`** (a named instrument or voice that
  may hold several voices) and **`Score`** (parts, `KeyMap`, `MeterMap`, metadata; decision 43).
  `score.bars(a, b)` cuts at bar lines and `score1 + score2` joins at one (decision 44). **Measures are a view, not storage**:
  `score.measures(3, 5)` derives bars from the `MeterMap`, including pickups, splitting and tying
  across barlines through `Duration.spell`. This removes a whole class of slicing bugs.
- **`score.verticalities()`**: the vertical slices where the sounding pitches change, each giving a
  spelled `Chord`, its offset and its beat strength. Harmony fitness is built on this.
- **Builders**: `Voice.builder()` and `Score.builder()` accept appends efficiently and then
  `.build()` a frozen object.

## 5. Layer 3: `musicai.evo` (the new contribution)

- **Genome protocol**: `encode(score) → genotype`, `decode(genotype) → Score`, plus metadata about
  which operators apply. Planned genomes:
  - `FixedRhythmVoices`: alto, tenor and bass pitches on the soprano's rhythm (the chorale
    baseline; implemented in M3, decision 54).
  - `ProgressionVoicing`: a Roman-numeral progression plus a voicing choice per chord (search the
    harmony, then the voices).
  - `EventList`: variable-length events for melody generation.
  - `GPTree`: expression trees over the algebra, for genetic programming.
- **Music-aware variation operators**:
  - Mutation: step within the key, leap by a consonant interval, swap chord inversion, re-voice
    (move an inner voice to another chord tone), change the Roman numeral but keep the bass.
    M3 has random pitch, step, leap, repeat, chord tone, swap (not in the default set) and
    reharmonize (decision 55).
  - Crossover: cut at cadences, at barlines, or at strong beats only (M3: any note, beat, bar
    or phrase end, plus whole-voice exchange).
  - Repair: clamp to `VoiceRange`, fix spacing over an octave, uncross voices (M3: ranges and
    voice order; spacing is left to fitness).
- **Typed GP primitive set**: generated from the type-annotated algebra (`Voice → Voice`,
  `(Voice, Interval) → Voice`, `(Voice, Fraction) → Voice`, …). The music algebra *is* the GP
  function set, so typed GP never builds an ill-typed program.
- **Adapters (optional extras)**: DEAP (GA and typed GP), pymoo (multi-objective, NSGA-II/III) and
  pyribs (MAP-Elites and other quality-diversity methods). MusicAI supplies the genome, operators
  and evaluators, and the engines run the loop. A small built-in GA with self-adaptive operator
  rates runs without any engine (decision 56).

## 6. Layer 4: `musicai.fitness`

- **Rules (chorale style)**: parallel and hidden 5ths/8ves, voice crossing and overlap, spacing,
  range, doubling (for example the leading tone), leading-tone and seventh resolution, cadence type
  at fermatas, and melodic leaps. Each rule returns located, typed `Violation`s (which voices, which
  beat, how severe), so fitness is explainable and can be shown on the rendered score. M3 has 18
  such rules, with non-chord-tone analysis and scopes calibrated on all of Bach's chorales
  (decisions 50–53).
- **Statistics**: n-gram and HMM models over viewpoint sequences (scale degree, interval, Roman
  numeral, bass motion) trained on the chorale corpus, in the spirit of multiple viewpoints. These
  give log-likelihood fitness and also baselines. M4 has n-grams (decisions 63–65): a
  `StyleModel` of five viewpoints (scale degree, melodic interval, bass motion, Roman numeral,
  voicing), each an interpolated Witten–Bell trigram model, whose `Likelihood` rules flag events
  more surprising than 90% of the corpus's own held-out events. HMMs, linked viewpoints and
  combined predictions are later extensions.
- **Learned models (optional extras)**: transformer likelihood via MidiTok tokens, and embedding
  distance or novelty via CLaMP 3.
- **Composition**: weighted sums (M3: the mean of `(n − v)/n`, the 2011 grouped sum, or a
  violation-count penalty), lexicographic ordering, or multi-objective vectors for pymoo (`Report.scores`).
  Fitness descriptors double as MAP-Elites behaviour descriptors.

## 7. Layer 5: `musicai.io` (borrowed)

| Need | Backend |
|---|---|
| MusicXML export | built in (standard library, from `score.measures()`; decision 45) |
| MusicXML import, Bach chorale corpus | music21 (`corpus.chorales`) |
| MusicXML, MEI, kern | partitura |
| MIDI | symusic |
| Rendering (SVG, notebooks, docs) | Verovio (via MusicXML or MEI) |
| Tokens | MidiTok |
| Compact arrays | `score.to_numpy()`, `to_pianoroll()` (built in, numpy optional) |

Round trips (import → MusicAI → export) are tested against the chorale corpus.

## 8. Demo: Bach chorale harmonization

1. Given a chorale soprano, evolve alto, tenor and bass with `FixedRhythmVoices`, using
   rule-based fitness (an updated version of Donnelly & Sheppard 2011, `donnelly2011evolving`).
2. Add corpus statistics to the fitness, and compare the result with Bach's harmonization side by
   side (Verovio, with violations highlighted).
3. Run multi-objective search (rules vs style) with NSGA-II, and MAP-Elites over descriptors
   (voice-motion activity, harmonic rhythm, dissonance), showing a diverse archive of
   harmonizations.
4. Compare against published harmonizers on held-out chorales. This is the EvoMUSART paper.

## 9. Documentation and quality (the numpy/pandas standard)

- **Docs**: Sphinx with the pydata-sphinx-theme and numpydoc docstrings, organized as Getting
  started, User guide, API reference and a gallery (sphinx-gallery), with scores rendered inline
  through Verovio. There will be a theory primer page explaining the point/vector algebra, and a
  "coming from music21" page.
- **Tests**: every docstring example runs (doctest), algebra laws are checked with Hypothesis
  (`(p + i) - i == p`, associativity and commutativity of `Duration +`, `~~i == i`,
  `(a - b) + b == a` for offsets, `spell(d)` summing to `d`), and corpus round trips. CI runs on
  GitHub Actions.
- **Engineering**: Python ≥ 3.12, fully type-annotated (mypy/pyright strict on the core), ruff,
  `pyproject.toml` (hatch), and a stdlib-only core with extras `[io]`, `[render]`, `[evo]`,
  `[fitness]` and `[all]`.

## 10. Lessons from the 2022–23 code (ideas only, nothing reused)

| Problem in the old code | Fix in this design |
|---|---|
| Durations were floats (`0.000244141`), so triplets were inexact | `Fraction` everywhere (3.1) |
| Arithmetic dropped the type (`Step + Step → int`, `Pitch − Pitch → semitones`) | Closed point/vector algebra (2.2) |
| `Pitch + int` was ambiguous | `TypeError`, with explicit `transpose` variants (3.3) |
| Mutable objects with setters recomputing state | Frozen values and builders (2.6) |
| Enum members mixed value, name and glyphs, with `NONE` members | Exact values, descriptive attributes, `None` (2.5) |
| `Octave` as an Enum | Plain integer |
| Stored measures, so slicing and barline bugs | Measures derived from `MeterMap` (4) |
| A hand-written MusicXML parser that failed on most examples | Borrowed I/O (7) |
| A hand-written engraver (pyglet) | Verovio (7) |
| Imports only worked from inside the package, so tests and app broke | Proper `src/` package, CI from day one (9) |
| A MIDI loader that was only a stub | symusic adapter (7) |

The old repo is kept read-only for reference at `reference/musicai-2023/`.

## 11. Milestones

All milestones are built here, with no fixed timeline and no student project attached (decision 18). A student could later take a self-contained layer such as `fitness` or a demo.

| | Scope | Done when |
|---|---|---|
| M0 | Repo, `pyproject`, CI, docs skeleton, Hypothesis setup | Empty package builds, docs publish |
| M1 | `theory`: Duration/Offset/NotatedValue/spell, Pitch/Interval/PitchClass, Key/Scale/Chord/RomanNumeral, Enums | Laws pass property tests, theory primer written (**done 2026-11-25**) |
| M2 | `score`: events, Voice algebra, Part/Score, MeterMap, verticalities, builders; `io`: music21 chorale import, MusicXML export, Verovio render | All chorales round-trip (**done 2026-11-26**: 371/371) |
| M3 | `evo` + rule fitness: FixedRhythmVoices, operators, repair, DEAP adapter | 2011 GA reproduced (**done 2026-11-26**: the paper's GA from one chord, 100 trials at population 1000: 11.0 generations and final mean fitness 2.63, against the paper's 11.06 and 2.668; its crossover takeover (Fig. 4b) does not follow from the published procedure. The fixed-soprano harmonizer is the codebase demo: 10 chorales, 0.8 violations per chorale against Bach's 15.2. A revisited GA (2011 rules plus voice-leading and form rules, fixed budget) scores 4.74 of 5 against the 2011 GA's 4.04 on the same rules, with pieces twice as long; operator credit does not help. See `experiments/reproduce_2011`, `experiments/revisited`, `experiments/chorale_harmonizer`) |
| M4 | Statistical fitness, pymoo and pyribs adapters, ProgressionVoicing, GP primitives | Demo gallery and comparison table (**done 2026-12-01**: n-gram style models, `ProgressionVoicing`, a pymoo adapter, a built-in MAP-Elites in place of pyribs (decision 69) and typed GP. Choosing chords first wins everywhere: 0.4 violations per chorale with the rules, NSGA-II fronts at 3.38 bits with ≤ 5 violations against Bach's 3.36 at 15.2, and MAP-Elites archives that reach Bach's region. Weakness: tonic-heavy progressions and a somewhat high bass (a minor third above Bach on average). Gallery in `docs/user_guide/gallery.md`; readings in `experiments/{style_fitness,pareto,map_elites}`. A 1,208-test audit followed (`AUDIT.md`, decision 72)) |
| M5 | Release: API review, PyPI `musicai`, docs site, JOSS and EvoMUSART submissions | v1.0 |

## 12. Open questions

None at present. Repository, license and duration units were settled in decisions 15–17.
