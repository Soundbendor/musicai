# Pareto fronts: rule violations against style surprisal

NSGA-II, population 100, 300 generations, two seeds per chorale and genome. *Bits* is the mean over the five viewpoints of bits per token under the style model (lower is more Bach-like). Each cell is the lowest bits reached with at most that many chorale-rule violations, averaged over the ten test chorales and the seeds (runs whose front never gets that low in violations are left out of the mean; brackets count them, out of 20 runs per genome).

| Genome | Front size | ≤ 0 violations | ≤ 2 violations | ≤ 5 violations | ≤ 15 violations | Fewest violations |
|---|---|---|---|---|---|---|
| fixed | 10.8 | 3.81 [10] | 3.84 [3] | 3.76 [2] | 3.73 | 1.4 |
| progression | 8.8 | 3.55 [9] | 3.46 [1] | 3.38 | 3.33 | 0.7 |
| progression-AC | 12.1 | 3.42 [8] | 3.42 | 3.34 | 3.25 | 0.5 |
| progression-AC, 18-rule count | 12.1 | 3.41 [8] | 3.40 | 3.33 | 3.25 | 0.5 |

`progression-AC` counts all nineteen rules, `PhraseCadence` included (the other genomes count eighteen; the second row re-counts its fronts with eighteen). For the lowest-bits member at each level (nineteen-rule count): phrase-cadence failures, parallel fifths and octaves, and the tonic share of chosen chords, means over runs.

| Level | Runs | Bits | Cadence failures | Parallels | Tonic % |
|---|---|---|---|---|---|
| ≤ 0 | 12 | 3.42 | 0.0 | 0.0 | 47 |
| ≤ 2 | 20 | 3.42 | 0.3 | 0.7 | 44 |
| ≤ 5 | 20 | 3.34 | 0.5 | 1.7 | 44 |
| ≤ 15 | 20 | 3.25 | 0.9 | 5.1 | 44 |

For comparison (single-objective runs and Bach, from `experiments/style_fitness`):

| Source | Violations | Bits |
|---|---|---|
| Bach | 15.2 | 3.36 |
| GA: rules | 0.8 | 5.89 |
| GA: style | 14.0 | 4.50 |
| GA: prog-rules | 0.4 | 4.97 |
| GA: prog-style | 6.3 | 4.05 |

Mean seconds per run: fixed 1726, progression 1401, progression-AC 1614

<!-- Written by hand below; summarize keeps it. -->
The 20 progression runs were rerun after the duplicate fix (decision 71): the first
attempt deduplicated by genotype, and its fronts filled with copies of one score.

Paired by chorale and seed, the progression front reaches lower surprisal than the fixed
front at the same violation budget in 14 of 16 pairs at ≤ 2 violations, 17 of 18 at ≤ 5
and 20 of 20 at ≤ 15 (by 0.4 bits on average), and 3 of 5 at 0 violations, where only 5
pairs both get there.

## Reading

The fronts answer the question one weighted sum could not (`experiments/style_fitness`):
how much Bach-likeness each rule violation buys. With chords chosen first, NSGA-II finds
harmonizations at 3.38 bits with at most five violations, every run included, against
6.3 violations at 4.05 bits for the weighted GA with the same genome and budget, and
Bach's own 15.2 violations at 3.36 bits. The fronts are short (about nine points) and
fall steeply: the first few violations buy most of the gain, and past five they buy
little (3.38 → 3.33 bits at fifteen).

Two cautions. The weighted GA scored style through thresholded likelihood rules, while
NSGA-II minimizes mean bits directly, so the two are not optimizing the same number. And
reaching Bach's surprisal on the model that defines surprisal is partly the search
exploiting the model: the progression harmonizations get there with tonic-heavy, smooth
progressions (see the style-fitness reading), which an n-gram model rates as likely. A
held-out judge (a different model, or listeners) is needed before calling them more
Bach-like.

## Chords first with the Bach prior and the cadence rule (`progression-AC`, 2026-12-02)

Added after `experiments/progression_fixes`: the same NSGA-II runs with `bach_prior()`, a
harmonic start and nineteen rules. Compared with the plain chords-first fronts (eighteen-rule
count, paired by chorale and seed), the fronts are longer (12.1 points against 8.8) and
reach slightly lower surprisal: 3.33 against 3.38 bits at ≤ 5 violations (lower in 11 of 20
pairs, so about a tie) and 3.25 against 3.33 at ≤ 15 (15 of 20). Twelve of the twenty runs
reach zero violations.

What changes is the music rather than the numbers: at ≤ 5 violations the chosen members
have 0.5 phrase-cadence failures and 1.7 parallels per chorale, where the weighted GA with
the same genome, prior and rule had 7.0 parallels (`progression_fixes`, style-A+C). So
the Pareto search keeps the cadence fix without bringing parallels back, which the weighted
sum could not. The tonic share of these members is 44 percent, higher than the rules-only
A+C GA (39) and Bach (32): the style objective pulls back toward the tonic, which an n-gram
model rates as likely. As above, bits come from the model being optimized, so "at Bach's
3.36 bits" still needs an independent judge (`experiments/PLAN.md`, R1).
