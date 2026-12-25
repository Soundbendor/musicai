# Harmonizing chorales

This page evolves alto, tenor and bass parts for a given soprano: four-part chorale
harmonization. (Donnelly and Sheppard's 2011 GA, which composes all four parts from a single
chord, is reproduced separately in {doc}`reproducing_2011`.) It uses two layers:

- {mod}`musicai.fitness` checks a score against chorale-style rules and returns located,
  explainable violations;
- {mod}`musicai.evo` encodes harmonizations as genotypes, varies them with music-aware
  operators, and runs a genetic algorithm.

## Rules and reports

A rule counts the places it could be broken (its *opportunities*, `n`) and the violations it
finds (`v`). Its score is `(n - v) / n`. {func}`~musicai.fitness.chorale_rules` gives
nineteen rules, all weighted 1 (`interior_cadences=False` leaves out the last,
{class}`~musicai.fitness.PhraseCadence`, for the eighteen of the M3 and M4 experiments):

```python
>>> from musicai.score import Score, Voice
>>> from musicai.fitness import chorale_rules
>>> rules = chorale_rules()
>>> [r.name for r in rules][:6]
['range', 'leap-size', 'augmented-leap', 'leap-recovery', 'voice-crossing', 'voice-overlap']

```

Here is a I–IV–V–I cadence in C, written with a parallel octave between the soprano and bass
on the way into V:

```python
>>> s = Score(Voice("E5q F5q G5q E5q^") | Voice("C5q C5q B4q C5q^")
...           | Voice("G4q A4q D4q E4q^") | Voice("C3q F3q G3q C3q^"), key="C major")
>>> report = rules.evaluate(s)
>>> for v in report.violations:
...     print(v.offset, v.rule, "-", v.message)
@1/2 parallel-perfects - parallel octaves between voices 0 and 3
>>> round(report.fitness, 4), report.penalty
(0.9965, 1.0)

```

Each {class}`~musicai.fitness.Violation` records where it happens, which voices are involved
and why. A rule set is callable on a score, so it can be handed to a genetic algorithm as the
fitness function.

### How rules combine

`RuleSet(..., aggregate="ratio")` (the default) averages the rule scores `(n - v) / n`, the per-rule score of the 2011 paper.
`aggregate="penalty"` uses `1 / (1 + Σ w·v)` instead, so every violation costs the same:

```python
>>> round(chorale_rules(aggregate="penalty")(s), 4)
0.5

```

The difference matters for search. Under `"ratio"`, a rule with many opportunities makes each
of its violations cheap: in a 50-note chorale, the parallel-perfects rule checks about 250
voice-pair motions, so one parallel fifth costs about 0.0002 of total fitness, while one
violation of a two-opportunity rule such as the final cadence costs about 0.03. In practice the
two forms search about equally well (see below); they differ in which violations they let
survive.

### Non-chord tones

Bach's inner voices are full of passing tones and suspensions. The analysis
({class}`~musicai.fitness.Context`) sets aside passing and neighbor tones, suspensions on the
beat and anticipations off the beat before naming a chord, so figuration is not mistaken for
wrong harmony:

```python
>>> from musicai.fitness import Context
>>> sus = Score(Voice("C5q C5q B4h") | Voice("E4q D4q D4h") | Voice("G3q G3q G3h")
...             | Voice("C3q G2q G2h"), key="C major")
>>> ctx = Context(sus)
>>> ctx.chords[1], ctx.harmonies[1], ctx.nonchord[1]
(Chord('G2 G3 D4 C5'), Chord('G2 G3 D4 B4'), (0,))

```

The 4–3 suspension's C5 is read as an embellishment of the G-major chord that follows.

### Calibrating against Bach

Every rule was checked against Bach's own harmonizations. A rule that Bach breaks often is
either a textbook rule he did not follow or a sign of an analysis error, and several rules
were narrowed this way.
`experiments/bach_calibration/run.py` produces the full table. Over the 351 four-voice
chorales, Bach scores a mean of 0.951 (`"ratio"`). He breaks most rules at under 3% of their
opportunities, with these exceptions:

| Rule | Opportunities broken by Bach |
|---|---|
| leap-recovery (leaps over a fifth change direction) | 29% |
| six-four (on-beat six-fours are cadential, pedal or passing) | 29% |
| opening-chord (opens on the tonic) | 11% |
| seventh-resolution | 8% |
| phrase-ending (root-position triads at fermatas) | 8% |
| final-cadence | 6% |
| phrase-cadence (cadential root motion into each interior phrase ending; vi–V half cadences fail) | 5% |

## The genome

{class}`~musicai.evo.FixedRhythmVoices` keeps the soprano fixed and gives every other voice one
pitch per soprano note, on the soprano's rhythm. A genotype is a tuple of pitch tuples, one
per free voice:

```python
>>> import random
>>> from musicai.evo import FixedRhythmVoices
>>> genome = FixedRhythmVoices(Voice("E5q D5q C5h^"), key="C major")
>>> genome.length, genome.voices
(3, 3)
>>> g = genome.harmonic(random.Random(1))
>>> [len(row) for row in g], g[2][0] in genome.candidates(2, 0)
([3, 3, 3], True)
>>> [p.name for p in genome.decode(g).parts]
['Soprano', 'Alto', 'Tenor', 'Bass']

```

Pitches come from the local key's scale (harmonic minor in minor keys) within each voice's
range ({data}`~musicai.score.SATB`). Rests and fermatas follow the soprano.

## Operators

Mutations change one gene or one position. Each is a small immutable object called as
`op(genome, genotype, rng)`:

| Operator | Effect |
|---|---|
| `RandomPitch` | any scale tone in range |
| `Step` | a scale step up or down |
| `Leap` | a third, fourth, fifth, sixth or octave within the scale |
| `Repeat` | copy the previous note |
| `ChordTone` | another tone of the chord sounding there |
| `Swap` | exchange two adjacent voices at one position (not in the default set) |
| `Reharmonize` | re-voice one position as a diatonic triad holding the melody note |

Crossovers cut at any note, a beat, a bar line or a phrase end (`OnePoint(at=...)`), or
exchange whole voices (`VoiceExchange`). `Repair` moves pitches into range and removes
crossings among the lower voices.

## The genetic algorithm

{class}`~musicai.evo.GeneticAlgorithm` is a generational GA with tournament selection,
elitism, a fitness cache and self-adaptive operator rates. Each individual carries its own
probabilities of choosing each mutation, inherited and perturbed log-normally, as the
operator probabilities evolved alongside the music in the 2011 paper (with a different
perturbation; see {doc}`reproducing_2011`). It needs no
dependencies and is reproducible from a seed:

```python
>>> from musicai.evo import GeneticAlgorithm, GAConfig
>>> ga = GeneticAlgorithm(genome, chorale_rules(aggregate="penalty"),
...                       GAConfig(population=30, generations=20), seed=0)
>>> result = ga.run()
>>> result.fitness
1.0
>>> [str(v) for v in result.best.voices]
['E5q D5q C5h^', 'G4q F4q G4h^', 'G3q D4q E4h^', 'C3q B2q C3h^']

```

That is I6–ii6–I, with no violations. The rules do not prefer it to many other
zero-violation answers, though: they say what is wrong, not what is typical. Fitness from
corpus statistics (milestone M4) is meant to add that preference.

To harmonize a whole chorale, build the genome from the chorale itself. Its soprano, meter,
keys and title are kept:

```python
from musicai.io import load_chorale, to_svg

bach = load_chorale(1)  # BWV 269
genome = FixedRhythmVoices(bach)
ga = GeneticAlgorithm(
    genome, chorale_rules(aggregate="penalty"), GAConfig(population=100, generations=300), seed=0
)
result = ga.run(callback=lambda s: print(s.generation, s.best))
print(chorale_rules().evaluate(result.best))
svg = to_svg(result.best)
```

The same genome and operators also run on DEAP (`pip install musicai[evo]`):

```python
from musicai.evo import deap as adapter

best, fitness, log = adapter.run(genome, chorale_rules(), population=100, generations=300, seed=0)
```

DEAP's algorithms draw from Python's global `random` module, so a seeded `adapter.run` calls
`random.seed(seed)` for you, and code that draws from `random` afterward is affected. If you
build your own loop from `adapter.toolbox(..., rng=random.Random(seed))`, call
`random.seed(seed)` yourself as well. The `rng` covers only MusicAI's operators, and DEAP's
selection does not use it.

## Harmonizing ten chorales

`experiments/chorale_harmonizer/run.py` takes the
sopranos of ten chorales (BWV 269, 347, 153.1, 86.6, 267, 281, 17.7, 40.8, 248.12-2 and 38.6;
26 to 82 notes), evolves alto, tenor and bass, and scores each result next to Bach's own
harmonization. Two configurations run three seeds each, with a population of 100 for up to 300
generations, stopping early at zero violations:

- **ratio**: a first generation of tonic-triad chords, crossover at any note, and the
  averaged `(n - v) / n` rule fitness;
- **penalty**: the same GA with `aggregate="penalty"`, harmonic initialization and crossover
  at bar lines.

| | Violations per chorale | Runs with none | Mean generations | Mean time |
|---|---|---|---|---|
| Bach | 15.2 | 0 of 10 | | |
| ratio | 0.8 | 19 of 30 | 198 | 14 min |
| penalty | 1.2 | 10 of 30 | 241 | 16 min |

Both configurations break far fewer rules than Bach. That is expected: Bach crosses and
overlaps voices, spaces them widely and leaves chords incomplete when the line calls for it,
and the rules count each of those as a violation. The evolved harmonizations do not sound like
Bach: they satisfy the rules, which is all the rules ask. The remaining violations fall
mostly where the two aggregates predict. Under `"ratio"` they are overlaps and spacing, rules
with hundreds of opportunities; under `"penalty"` they are the opening chord, the final cadence and
the phrase endings, rules with one or two opportunities each.

Here is the opening of BWV 269 as Bach wrote it, and as evolved (penalty configuration, seed 0,
no violations):

```{image} ../_static/bwv269-opening.svg
:alt: The opening of BWV 269 as Bach harmonized it.
:width: 100%
```

```{image} ../_static/bwv269-evolved.svg
:alt: The opening of BWV 269 with alto, tenor and bass evolved by the genetic algorithm.
:width: 100%
```

The evolved bass leaps more than Bach's, and the inner voices hold notes he would have moved:
nothing in the rules prefers a stepwise bass or active inner parts. The statistical fitness of
milestone M4 is meant to supply that preference.

Self-adaptation also tells something about the operators. Averaged over the final
populations, the rates were:

| Operator | ratio | penalty |
|---|---|---|
| random-pitch | 0.09 | 0.08 |
| step | 0.07 | 0.13 |
| leap | 0.13 | 0.10 |
| repeat | 0.38 | 0.40 |
| chord-tone | 0.07 | 0.08 |
| reharmonize | 0.26 | 0.20 |

Late in a run most mutations make an individual worse, so the rates drift toward operators that
often change nothing. Repeat (copy the previous note) is a no-op wherever a voice already
repeats, and rose from 1/6 to about 0.4. An earlier run that included `Swap`, which `Repair`
usually undoes, gave it about 70% of the rate mass, which is why it is no longer in the default
set. Reharmonize, the one operator that changes a whole chord at once, is the only other
operator to gain.

`results/summary.md` has the per-chorale and per-rule tables, and `results/scores/` the evolved
harmonizations as MusicXML.
