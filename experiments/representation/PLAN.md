# R2: representation over rules (how to encode harmony for search)

PI choice 2026-12-02 (decision 79): run after R1, on a fresh split with twenty test
chorales and ten seeds. See `experiments/PLAN.md` for the question and venue (EvoMUSART).

## Question

How much does the genome (note by note, chords first, chords first with a corpus prior)
matter compared with the fitness function and the search, judged by models the search
never saw?

## Design

1. **A fresh split** (`r2.py prepare`, seed 2027). The ten R1 test chorales stay test
   chorales, and ten more are drawn at random from the training pool (only chorales that
   fit J-net's grid, so every judge can score them). The remaining chorales are halved by
   mode into A and B, as in R1. Drawing the new ten from R1's halves would leak: from A,
   the fitness model would have learned the pieces it harmonizes; from B, the judges
   would have learned the pieces they score.
2. **Fitness side on A, judges on B**, exactly as in R1: the style model and numeral prior
   on A; J-ngram and J-net (three seeds) on B (`r2.py train`).
3. **Validate the judges** on the twenty test chorales (`r2.py validate`): Bach must beat
   every corruption on at least 90% of the chorales, with `random` rated worst.
4. **Rerun R1's eight configurations** (`r2.py run`): 8 configurations × 20 chorales ×
   10 seeds = 1,600 tasks on `share`, with the M4 settings (population 100, 300
   generations). Submitted after R1's results are read, in case they change the list.
5. **Score and test** (`r2.py score`, then `stats.py`): every result and Bach under the
   fitness model, J-ngram and J-net; then paired Wilcoxon signed-rank tests over the
   twenty chorales (seeds averaged per chorale), Holm-corrected, for pairs that change
   one thing each: genome, prior + cadence rule, style in the fitness, and weighted GA
   against NSGA-II.

MAP-Elites is left to R4: it returns an archive, not one harmonization to compare.

## Code

`r2.py` runs R1's scripts in `experiments/judge` unchanged, pointed at
`experiments/representation/results` (they read and write a module-level `OUT`), with
ten seeds for `run`. Its own code is the new split and a validation table for twenty
chorales. `stats.py` also reads R1's results.

Jobs: `logs/r2_prepare.sbatch`, `logs/r2_jnet.sbatch`, `logs/r2_gpu.sbatch validate|score`,
`logs/r2_run.sbatch` (two arrays of 800).

## Outcomes

- **Shows what it claims** if the genome comparisons hold under J-net with Holm-corrected
  significance on twenty chorales.
- **Weaker** if they hold only under the fitness model (that is R1's question, asked again
  with more data).
