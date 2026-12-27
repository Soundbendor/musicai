# Paired tests (20 chorales, seeds averaged per chorale)

Each row changes one thing, from *A* to *B*. *Median change*: B minus A over the chorales (negative is fewer violations or fewer bits, so better). *B lower*: chorales where B is lower. Wilcoxon signed-rank, two-sided, Holm-corrected over all 40 tests.

| Question | A | B | Measure | Median change | B lower | p (Holm) |
|---|---|---|---|---|---|---|
| genome, rules only | rules | prog-rules | Violations | -0.300 | 15/20 | 0.0354 * |
| genome, rules only | rules | prog-rules | Cadence | -0.250 | 12/20 | 1 |
| genome, rules only | rules | prog-rules | Fitness bits | -0.824 | 20/20 | 7.63e-05 * |
| genome, rules only | rules | prog-rules | J-ngram | -0.738 | 20/20 | 7.63e-05 * |
| genome, rules only | rules | prog-rules | J-net | -0.816 | 20/20 | 7.63e-05 * |
| genome, rules + style | style | prog-style | Violations | -6.200 | 20/20 | 0.00167 * |
| genome, rules + style | style | prog-style | Cadence | +0.500 | 6/20 | 0.16 |
| genome, rules + style | style | prog-style | Fitness bits | -0.484 | 20/20 | 7.63e-05 * |
| genome, rules + style | style | prog-style | J-ngram | -0.294 | 18/20 | 0.000381 * |
| genome, rules + style | style | prog-style | J-net | -0.164 | 14/20 | 0.16 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Violations | +0.150 | 4/20 | 0.16 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Cadence | -2.600 | 20/20 | 0.00167 * |
| prior + cadence rule, rules only | prog-rules | AC-rules | Fitness bits | +0.052 | 7/20 | 0.632 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-ngram | -0.034 | 12/20 | 1 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-net | -0.376 | 19/20 | 8.77e-05 * |
| prior + cadence rule, rules + style | prog-style | AC-style | Violations | +4.550 | 0/20 | 7.63e-05 * |
| prior + cadence rule, rules + style | prog-style | AC-style | Cadence | -2.600 | 20/20 | 0.00167 * |
| prior + cadence rule, rules + style | prog-style | AC-style | Fitness bits | +0.072 | 7/20 | 0.446 |
| prior + cadence rule, rules + style | prog-style | AC-style | J-ngram | -0.204 | 18/20 | 0.0002 * |
| prior + cadence rule, rules + style | prog-style | AC-style | J-net | -0.643 | 20/20 | 7.63e-05 * |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Violations | -0.200 | 15/20 | 0.333 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Cadence | -1.300 | 19/20 | 0.00211 * |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Fitness bits | +0.066 | 9/20 | 1 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-ngram | -0.342 | 20/20 | 7.63e-05 * |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-net | -0.732 | 20/20 | 7.63e-05 * |
| style in fitness, chords first | prog-rules | prog-style | Violations | +4.650 | 0/20 | 7.63e-05 * |
| style in fitness, chords first | prog-rules | prog-style | Cadence | -0.200 | 12/20 | 1 |
| style in fitness, chords first | prog-rules | prog-style | Fitness bits | -1.016 | 20/20 | 7.63e-05 * |
| style in fitness, chords first | prog-rules | prog-style | J-ngram | -0.716 | 20/20 | 7.63e-05 * |
| style in fitness, chords first | prog-rules | prog-style | J-net | -0.376 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Violations | -0.100 | 11/20 | 1 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Cadence | -0.650 | 15/20 | 0.16 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Fitness bits | -0.641 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-ngram | -0.473 | 19/20 | 8.77e-05 * |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-net | -0.354 | 16/20 | 0.0549 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Violations | -4.800 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Cadence | +0.400 | 0/20 | 0.00428 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Fitness bits | -0.658 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-ngram | -0.573 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-net | -0.358 | 20/20 | 7.63e-05 * |

\* p < 0.05 after correction.
