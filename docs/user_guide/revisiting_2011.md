# Revisiting the 2011 GA

{doc}`reproducing_2011` rebuilds the composer of Donnelly and Sheppard (2011) as published.
It matches the paper's two headline numbers, and it also shows the weaknesses: the pieces
stay about five notes per part long, runs stop after about eleven generations, and
nothing rewards a cadence or a phrase. {mod}`musicai.evo.revisited` keeps the composer
itself (the genome, the first chord, the eleven mutation rules, crossover, duplication,
inversion and the selection scheme) and changes how it is judged and how long it runs.

## What changes

| | 2011 GA | Revisited GA |
|---|---|---|
| Fitness | fifteen rules in three groups, 0 to 3 | the same, plus eleven voice-leading rules and three form rules: five groups, 0 to 5 ({func}`~musicai.fitness.revisited.revisited_rules`) |
| Rules with nothing to check | score 1 (or 0 with `empty=0`) | score 0, so growth pays |
| Length of a run | until the mean fitness changes by 0.01 or less | a fixed number of generations (80 by default) |
| Population | 1000 | 300 |
| Operator probabilities | per piece, inherited and nudged at random | fixed at the 2011 starting values, or credited by success (optional) |

The voice-leading group is MusicAI's own chorale rules (harmony, spacing, hidden perfects,
complete chords, leading-tone resolution, leap size and recovery, augmented leaps, voice
overlap, crossing between adjacent parts and a V–I cadence). The form group comes from
{mod}`musicai.fitness.form`:

- {class}`~musicai.fitness.form.TargetLength`: the piece lasts four bars;
- {class}`~musicai.fitness.form.EndTogether`: all parts end together;
- {class}`~musicai.fitness.form.FinalDownbeat`: the last chord starts together, on a
  downbeat, and is held.

A run takes one call:

```python
>>> from musicai.evo.revisited import Config, run
>>> result = run(Config(population=40, generations=5), seed=0)
>>> result.generations, 0 < result.fitness <= 5
(5, True)

```

## Results

`experiments/revisited/run.py` runs 20 seeds of each composer and scores every best piece
on the same rules, the revisited ones, so the three can be compared on one scale
(mean ± standard deviation):

| | Generations | Pieces evaluated | Score (0 to 5) | Length (bars of 4/4) | Voice leading | Form |
|---|---|---|---|---|---|---|
| 2011 GA (`empty=0`) | 10.7 ± 3.7 | 9474 | 4.04 ± 0.17 | 2.0 ± 0.5 | 0.69 | 0.49 |
| Revisited GA | 80 | 21122 | 4.74 ± 0.09 | 3.8 ± 0.4 | 0.94 | 0.97 |
| Revisited GA, with operator credit | 80 | 21306 | 4.71 ± 0.08 | 3.9 ± 0.4 | 0.93 | 0.97 |

The revisited pieces are twice as long, close to the four-bar target, and they end
properly: the 2011 pieces seldom close on a held chord on a downbeat (0.07 on that rule
against 1.00) and often break hidden-perfect, leading-tone and leap-recovery rules that
the 2011 fitness does not check. The 2011 pieces do slightly better on the 2011 melody
rules (0.91 against 0.90), which a short piece has fewer chances to break.

Here is seed 0 of each:

```{image} ../_static/revisited-2011-best.svg
:alt: The best piece of the 2011 GA, seed 0: two bars in four parts.
:width: 60%
```

```{image} ../_static/revisited-best.svg
:alt: The best piece of the revisited GA, seed 0: four bars in four parts, with eighth-note figuration, ending on a C-major chord.
:width: 100%
```

### Operator credit does not help

With `Config(credit="matching")` the operator probabilities are shared by the population
and updated each generation by probability matching (see
{func}`~musicai.evo.revisited.match_probabilities`): each operator's reward is the mean
amount by which its children beat their parents. The probabilities do move. Duplication,
which lengthens a piece, rises from 0.2 to about 0.4, and inversion falls to about 0.1:

```{image} ../_static/revisited-run.svg
:alt: Two charts for seed 0. Left, the revisited GA's best fitness rises from 2.6 to 4.9 out of 5 and the mean from 2.5 to 4.3 over 80 generations. Right, with credit on, duplication rises to about 0.4 and inversion falls to about 0.06, while mutation and crossover stay between 0.2 and 0.3.
:width: 100%
```

The music is no better for it: 4.71 against 4.74, a difference smaller than its standard
error (0.03). Which operator made a child matters much less to its fitness than the music
the child inherits, which fits what the reproduction found for the 2011 scheme: selection
barely acts on inherited probabilities (see {doc}`reproducing_2011`). So credit is off by
default.

`experiments/revisited/results/summary.md` has the full tables.
