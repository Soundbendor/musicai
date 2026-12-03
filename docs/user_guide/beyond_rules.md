# Style, trade-offs and variety

{doc}`harmonizing` evolves harmonizations against chorale rules. Rules say what to avoid;
they do not say what Bach would do, and a single fitness number hides the trade-offs between
them. This page covers the M4 additions that address this:

- **style models**: n-gram statistics learned from a corpus, used as fitness;
- **ProgressionVoicing**: a genome that chooses chords first and voices them second;
- **multi-objective search**: the whole trade-off between rules and style (pymoo);
- **MAP-Elites**: many good but different harmonizations of one melody;
- **typed genetic programming**: melodies written as developments of a motif.

## Style models

A {class}`~musicai.fitness.StyleModel` learns, for each *viewpoint* (a way of reading a score
as a sequence of symbols, such as scale degrees, melodic intervals, Roman numerals or
voicings), an interpolated n-gram model. It then sets a threshold for each viewpoint: the
90th percentile of held-out surprisal in cross-validation. Here it learns from four small
tunes:

```python
>>> from musicai.score import Score, Voice
>>> from musicai.fitness import StyleModel, ScaleDegrees, MelodicIntervals
>>> tunes = [Score([Voice(t)], key="C major") for t in [
...     "C4q D4q E4q F4q G4h E4h", "E4q D4q C4q D4q E4h C4h",
...     "G4q F4q E4q D4q C4w", "C4q E4q G4q E4q D4h C4h"]]
>>> style = StyleModel.fit(tunes, [ScaleDegrees(), MelodicIntervals()], order=2, folds=2)
>>> {k: round(v, 2) for k, v in style.thresholds.items()}
{'scale-degree': 4.39, 'melodic-interval': 5.22}

```

A stepwise tune is typical of this corpus; a tune with wide leaps is not:

```python
>>> plain = Score([Voice("C4q D4q E4q D4q C4w")], key="C major")
>>> odd = Score([Voice("C4q B4q F4q C5q D4w")], key="C major")
>>> {k: round(v, 2) for k, v in style.cross_entropy(plain).items()}
{'scale-degree': 1.25, 'melodic-interval': 1.93}
>>> {k: round(v, 2) for k, v in style.cross_entropy(odd).items()}
{'scale-degree': 3.03, 'melodic-interval': 5.23}

```

`style.rule_set()` turns the model into rules, one {class}`~musicai.fitness.Likelihood` per
viewpoint, so style violations are located and explained like rule violations:

```python
>>> for v in style.rule_set().evaluate(odd).violations:
...     print(v.offset, v.rule, "-", v.message)
@1/4 style-melodic-interval - unusual melodic-interval M7 (6.1 bits)
@1/4 style-scale-degree - unusual scale-degree 7 (6.4 bits)

```

{func}`~musicai.fitness.default_viewpoints` gives the five used for chorales: soprano-alto-tenor
scale degrees and melodic intervals, bass motion, Roman numerals and voicings. Fitted on 321
Bach chorales (`experiments/style_fitness`), Bach's own harmonizations score about 0.91 on
these rules. Adding them to the GA's fitness brings bass motion from 6.2 to 3.8 bits per note
(Bach: 2.7), but parallel fifths and octaves come back. This trade-off is what multi-objective
search makes visible.

## Choosing chords first

{class}`~musicai.evo.FixedRhythmVoices` evolves the three lower voices note by note.
{class}`~musicai.evo.ProgressionVoicing` evolves a Roman numeral for each melody note, plus a
voicing of that chord. Only chords that contain the melody note are offered, plus `"="`,
which holds the previous chord:

```python
>>> import random
>>> from musicai.evo import ProgressionVoicing, GeneticAlgorithm, GAConfig
>>> from musicai.fitness import chorale_rules
>>> genome = ProgressionVoicing(Voice("E5q D5q C5q D5q E5q D5q C5h^"), key="C major")
>>> genome.numerals(0)
('I', 'iii', 'vi')
>>> genome.numerals(1)
('ii', 'V', 'viio', 'V7', 'ii7', 'V/V', '=')

```

The same {class}`~musicai.evo.GeneticAlgorithm` runs it. Mutations change a numeral, revoice
a chord, change its inversion or smooth its voice leading:

```python
>>> result = GeneticAlgorithm(genome, chorale_rules(),
...                           GAConfig(population=40, generations=30), seed=0).run()
>>> result.genotype[0], result.fitness
(('I', 'viio', 'IV', 'ii', 'I', 'V', 'I'), 1.0)

```

Left to itself the genome draws every allowed chord equally often, and the search settles
on the tonic. {func}`~musicai.evo.bach_prior` gives a {class}`~musicai.evo.NumeralPrior`
fitted to Bach's chorales, which makes each chord choice follow the chord before it as
Bach's do (V goes to I far more often than to IV). With the harmonic initializer it halves
the tonic share on held-out chorales, and {class}`~musicai.fitness.PhraseCadence`, part of
{func}`~musicai.fitness.chorale_rules`, makes every phrase end on a cadence
(`experiments/progression_fixes`):

```python
>>> from musicai.evo import bach_prior
>>> biased = ProgressionVoicing(Voice("E5q D5q C5q D5q E5q D5q C5h^"), key="C major",
...                             prior=bach_prior())
>>> result = GeneticAlgorithm(biased, chorale_rules(),
...                           GAConfig(population=40, generations=30, init="harmonic"),
...                           seed=0).run()
>>> result.fitness
1.0

```

## Trade-offs: Pareto fronts

{func}`musicai.evo.pymoo.run` (extra `moo`) runs NSGA-II on either genome with MusicAI's
operators. All objectives are minimized. It returns the *Pareto front*: every harmonization
that no other one beats on all objectives at once. With the rule count and the style model's
mean surprisal as objectives:

```python
>>> from musicai.evo.pymoo import run, violations, surprisal
>>> front = run(genome, {"violations": violations(chorale_rules()),     # doctest: +SKIP
...                      "bits": surprisal(style)}, population=30, generations=20, seed=0)
>>> [(v, round(b, 2)) for v, b in front.table()][:5]                     # doctest: +SKIP
[(1.0, 2.79), (3.0, 2.78), (5.0, 2.64), (7.0, 2.32), (8.0, 2.29)]

```

Reading along the front shows the trade-off: each step that makes the parts more typical of
the corpus costs more rule violations. No single weighted sum has to set that exchange rate in
advance. `experiments/pareto` runs this on ten test chorales with the Bach style model.

## Variety: MAP-Elites

A GA returns one answer. {class}`~musicai.evo.qd.MapElites` keeps an archive. A few
*descriptors* cut the space of behaviors into a grid: {func}`~musicai.evo.qd.harmonic_rhythm`
(how often the harmony changes), {func}`~musicai.evo.qd.motion` (how far the lower voices
move) and {func}`~musicai.evo.qd.sevenths` (how many chords are sevenths). Each cell keeps the
fittest harmonization that falls in it:

```python
>>> from musicai.evo.qd import MapElites, harmonic_rhythm, motion
>>> qd = MapElites(genome, chorale_rules(), [harmonic_rhythm(4), motion(4)], seed=0)
>>> archive = qd.run(iterations=50, batch=10)
>>> len(archive), archive.coverage
(6, 0.375)
>>> for e in archive.elites()[:3]:
...     print(archive.cell(e.descriptors), round(e.fitness, 3), e.genotype[0])
(3, 2) 0.996 ('I', 'viio', 'I', 'viio', 'vi', 'V/V', 'vi')
(3, 1) 0.99 ('I', 'viio', 'I', 'V7', 'vi', 'V/V', 'vi')
(2, 1) 0.989 ('I', '=', 'ii7', 'ii', 'vi', 'V/V', 'vi')

```

The result is a gallery: a harmonization with a slow harmonic rhythm next to one with a fast
one, still lower parts next to active ones, each as good as the search could make it in its
cell. `experiments/map_elites` fills 8 × 8 archives for three chorales.

## Motifs: typed genetic programming

{mod}`musicai.evo.gp` evolves *programs*: expression trees over the algebra's own operations.
A function's type annotations make it a typed primitive, so trees are only ever built and
recombined in type-correct ways. {func}`~musicai.evo.gp.motif_primitives` gives a set for
developing a motif in a key:

```python
>>> from musicai.theory import Key
>>> from musicai.evo.gp import motif_primitives, GeneticProgramming, GPConfig
>>> pset = motif_primitives(Key("C major"))
>>> tree = pset.parse("concat(motif, shift(motif, -1))")
>>> tree.evaluate(motif=Voice("E4q G4q C5h"))
Voice('E4q G4q C5h D4q F4q B4h')

```

That is a sequence: the motif, then the motif a step lower. {class}`~musicai.evo.gp.GeneticProgramming`
searches for programs whose result scores well. Here it searches for a development lasting
exactly three whole notes:

```python
>>> gp = GeneticProgramming(pset, lambda v: -abs(float(v.duration) - 3),
...                         {"motif": Voice("C4q D4q E4h")},
...                         GPConfig(population=40, generations=15), seed=1)
>>> result = gp.run()
>>> result.fitness == 0, float(result.value.duration)
(True, 3.0)

```

Any fitness on a voice works here: a style model's surprisal, rules on the melody, or a
target contour. {func}`~musicai.evo.gp.to_deap` exports the primitive set to DEAP's typed GP.

The {doc}`gallery` shows what each of these searches writes for one chorale, and compares
them on the ten held-out test chorales.
