# Reproducing Donnelly and Sheppard (2011)

"Evolving Four-Part Harmony Using Genetic Algorithms" (Patrick Donnelly and John Sheppard,
EvoApplications 2011, LNCS 6625, pp. 273–282) composes four-part music without any given
material. Every individual starts as one whole-note C-major chord. Melody, harmony and rhythm
all grow from that chord under mutation, crossover, duplication and inversion, and the
operators' probabilities evolve alongside the music. This page reproduces it with MusicAI.

Unlike {doc}`harmonizing`, nothing is held fixed: the four parts grow and shrink
independently, and the fitness is the paper's own.

## The algorithm

{mod}`musicai.evo.donnelly2011` follows Section 3 of the paper:

| | 2011 paper | MusicAI |
|---|---|---|
| Chromosome | four parts of `(MIDI pitch, duration 1–8 eighths)`, C major, no meter | {class}`~musicai.evo.donnelly2011.FreeParts`: spelled pitches, the same durations |
| First generation | one whole-note chord: bass C, upper parts C, E or G | the same, in a random octave within each range |
| Operators | mutation 0.4, crossover, inversion, duplication 0.2 each; one per child | the same |
| Mutation rules | eleven, chosen by per-individual probabilities (initially uniform), applied to every part | {func}`~musicai.evo.donnelly2011.mutation_rules` |
| Probabilities | each generation one entry moves by `U(−0.1, 0.1)`, then renormalize; crossover children average their parents | the same |
| Selection | drop the weakest 10%, copy the best 10%, breed the rest by tournaments of two | the same |
| Stopping | mean fitness changes by 0.01 or less | the same |
| Fitness | fifteen rules (ten melodic, three harmonic, two rhythmic), each `(n − v)/n`, group means summed: 0 to 3 | {func}`~musicai.fitness.donnelly2011.donnelly2011_rules` |

A run takes one call:

```python
>>> from musicai.evo.donnelly2011 import Config, run
>>> result = run(Config(population=50, max_generations=3), seed=0)
>>> result.generations, [p.name for p in result.best.parts]
(3, ['Soprano', 'Alto', 'Tenor', 'Bass'])

```

`Config()` is the paper's setup: a population of 1000.

The paper leaves some details open, such as the durations of inserted passing tones, how a
part's range is counted, and what "the last two chords" means when parts end at different
times. Each reading is stated in the docstrings and listed in `DECISIONS.md` (decision 59).
One reading changes the results: what a rule scores when it has nothing to check. A single
chord has no leaps and no parallel motion, so leap height, leap resolution, stepwise motion and
both parallel rules have `n = 0`. MusicAI's rules score that as 1 (nothing was broken).
Scoring it as 0 (nothing was earned) is the other natural reading. `donnelly2011_rules(empty=...)`
offers both.

## Results

`experiments/reproduce_2011/run.py` runs the paper's experiment: 100 trials of population 1000
for each reading (mean ± standard deviation):

| | Generations | Final mean fitness | Best fitness | Start: mean / best | Final crossover probability |
|---|---|---|---|---|---|
| paper | 11.06 | 2.668 | | 1.33 / 1.8 (Fig. 4a, one run) | about 0.97 |
| `empty=1` | 11.8 ± 2.7 | 2.662 ± 0.048 | 2.880 | 2.48 / 2.53 | 0.20 ± 0.02 |
| `empty=0` | 11.0 ± 3.0 | 2.630 ± 0.055 | 2.856 | 1.52 / 1.56 | 0.20 ± 0.02 |
| `empty=0`, step 0.5 | 11.5 ± 3.3 | 2.638 ± 0.061 | 2.857 | 1.52 / 1.56 | 0.21 ± 0.03 |

The two numbers the paper reports are reproduced: about eleven generations and a final mean
fitness of about 2.66. They are not a strong test, though. Both readings match them, so they
depend mostly on the stopping rule and the selection scheme, which are fully specified.

The start of a run tells the readings apart. With `empty=1` a single chord already scores 2.5,
higher than most longer pieces, so nothing rewards growth. With `empty=0` it scores about 1.5,
close to the paper's Fig. 4(a), and longer pieces score higher. `empty=0` is the better
reading of the paper, and its best compositions are longer (about five notes per part, against
four).

Here is one run (seed 0, `empty=0`), drawn like the paper's Fig. 4:

```{image} ../_static/reproduce-2011-run.svg
:alt: Two charts of one run. Left, the best fitness rises from 1.56 to 2.89 and the mean from 1.52 to 2.68 over 14 generations. Right, the four operator probabilities stay near their starting values, mutation 0.4 and the others 0.2.
:width: 100%
```

and its best composition:

```{image} ../_static/reproduce-2011-best.svg
:alt: The best composition of that run, two bars in four parts.
:width: 70%
```

### What does not reproduce

**Crossover does not take over.** In the paper, crossover held about 97% of the operator
probability at the end of a run, and its Fig. 4(b) shows it rising from 0.2 to 0.43 after one
generation and to 0.71 after two. Here the probabilities stay where they started. That is not a
tuning problem. As the paper describes it, every individual starts with the same probabilities,
and a child's can differ from its parent's by at most 0.1 in one entry (a little less after
renormalizing). After one generation the population mean can have risen by 0.1 at the most, so
the 0.43 of Fig. 4(b) cannot come from the procedure as described. The original program must
have done something more: a larger or repeated perturbation, different initial rates, or
credit given to the operator that produced a fit child.

Loosening the limit does not help either. With steps of up to 0.5 (the last row of the table),
crossover ends at 0.21. In about eleven generations, selection barely acts on the inherited
probabilities: which operator made a child matters much less to its fitness than the music it
inherited. For crossover to take over as in Fig. 4(b), an operator's success has to feed back
into the probabilities directly.

**The compositions stay short.** The excerpt in the paper's Fig. 5 runs to about eight bars;
the best compositions here have four or five notes per part. In about eleven generations a
lineage sees about eleven operators, and only some of them add notes (repeat, the splitting
rules, passing tones, duplication, and crossover between parents of different lengths). Longer pieces would need either more generations or a fitness that
rewards length, and the paper names neither.

The two results may share a cause: if crossover dominated, pieces would grow quickly, since
crossover with independent cut points can join most of one parent to most of another.

`experiments/reproduce_2011/results/summary.md` has the full tables, including every rule's
mean score and the final mutation-rule probabilities. {doc}`revisiting_2011` keeps the
composer and changes its fitness and run length, which doubles the length of its pieces.
