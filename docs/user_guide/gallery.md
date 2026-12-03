# Gallery: one chorale, six harmonizations

This page shows what the searches of {doc}`beyond_rules` write for one melody, the
soprano of *Aus meines Herzens Grunde* (BWV 269), and compares the methods across the
ten held-out test chorales. Every score below comes from the saved results of the
experiments in `experiments/` (seed 0) and is regenerated with
`python docs/scripts/make_figures.py gallery`. Only the first four bars are shown.

## Bach

```{image} ../_static/bwv269-opening.svg
:alt: The first four bars of BWV 269 as Bach harmonized it.
```

## A genetic algorithm with the chorale rules

`FixedRhythmVoices` copies the soprano's rhythm into the lower voices and searches their
pitches note by note, scored by the 18 chorale rules ({doc}`harmonizing`). It breaks
almost no rules, but its lines leap more than Bach's and its harmonies change at random.

```{image} ../_static/gallery-rules.svg
:alt: BWV 269 harmonized by the GA with chorale rules only.
```

## Adding the style model

Adding the five style rules (n-gram models of Bach's scale degrees, intervals, bass
motion, Roman numerals and voicings) makes the lines more Bach-like, but parallel fifths
and octaves come back: under one weighted sum a parallel costs less than an unlikely bass
line.

```{image} ../_static/gallery-style.svg
:alt: BWV 269 harmonized by the GA with chorale rules and the style model.
```

## Choosing chords first

`ProgressionVoicing` picks a Roman numeral for each melody note and then a voicing from
that chord's tones, so every vertical is a chord by construction. With the rules alone:

```{image} ../_static/gallery-prog-rules.svg
:alt: BWV 269 harmonized with the progression genome and chorale rules.
```

and with the style model added:

```{image} ../_static/gallery-prog-style.svg
:alt: BWV 269 harmonized with the progression genome, chorale rules and style.
```

Both keep close to the tonic (about 45 percent of chords, Bach about 21). In this chorale
they also keep the bass high, median G3 against Bach's B2: smooth voicing holds the
register of the first chord, and no rule asks for a low bass. Across the ten test
chorales the difference is smaller, a minor third (median F3 against D3).

## A diverse archive

MAP-Elites keeps the best harmonization for each combination of harmonic rhythm (how often
the chord changes) and lower-voice motion. Two violation-free elites from the same run,
one with slow harmony (a chord change on about one note in four) and one with fast (about
two in three):

```{image} ../_static/gallery-slow.svg
:alt: The MAP-Elites elite with slow harmonic rhythm.
```

```{image} ../_static/gallery-fast.svg
:alt: The MAP-Elites elite with fast harmonic rhythm.
```

## The whole trade-off

NSGA-II keeps every harmonization that no other one beats on both rule violations and
style surprisal (mean bits per token over the five viewpoints), so it shows what each
violation buys instead of fixing an exchange rate in advance. For this chorale the
chords-first front (orange) gets below Bach's surprisal with three violations; every
single-objective run (gray squares) is beaten by some point on a front.

```{image} ../_static/gallery-pareto.svg
:alt: Pareto fronts for BWV 269, with the single-objective GA runs and Bach marked.
```

## Comparison

Means over the ten held-out test chorales (three seeds for the GAs, two for NSGA-II).
*Bits* is mean bits per token under the style model, lower being more Bach-like. NSGA-II
returns a front, so its row gives the fewest violations reached and the lowest bits with at
most five violations (two of the twenty note-by-note runs never get that low and are left
out).

| Method | Genome | Violations | Bits |
|---|---|---|---|
| Bach | | 15.2 | 3.36 |
| GA, chorale rules | note by note | 0.8 | 5.89 |
| GA, rules + style | note by note | 14.0 | 4.50 |
| GA, chorale rules | chords first | 0.4 | 4.97 |
| GA, rules + style | chords first | 6.3 | 4.05 |
| NSGA-II, rules vs style | note by note | 1.4 fewest | 3.76 at ≤ 5 |
| NSGA-II, rules vs style | chords first | 0.7 fewest | 3.38 at ≤ 5 |
| NSGA-II, rules vs style | chords first, Bach prior and cadence rule | 0.5 fewest | 3.33 at ≤ 5 |

MAP-Elites (three chorales, 30,000 evaluations each) is not a single answer, so it is
measured by coverage: the chords-first archives fill 16 to 26 of 64 cells, 7 to 18 of them
without violations, against 11 to 18 and 0 to 14 for note by note, and only they reach the
cell of Bach's own harmonization.

The last NSGA-II row (added after M4, `experiments/pareto`) uses {func}`~musicai.evo.bach_prior`
and {class}`~musicai.fitness.PhraseCadence`, counting violations with the eighteen rules of
the other rows: its fronts end almost every phrase on a cadence and keep parallels low
(1.7 per chorale at five violations), at slightly lower surprisal.

Choosing chords first wins on every row. Its weakness is visible in the scores above rather
than in the numbers: too much tonic, too few dominants and a somewhat high bass. Bits are measured
by the same model the searches optimized, so low bits are not yet proof of Bach-likeness;
a held-out judge comes next (see `experiments/*/results/summary.md` for the full readings).
