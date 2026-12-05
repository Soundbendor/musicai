# Paired tests (20 chorales, seeds averaged per chorale)

Each row changes one thing, from *A* to *B*. *Median change*: B minus A over the chorales (negative is fewer violations or fewer bits, so better). *B lower*: chorales where B is lower. Wilcoxon signed-rank, two-sided, Holm-corrected over all 40 tests.

| Question | A | B | Measure | Median change | B lower | p (Holm) |
|---|---|---|---|---|---|---|
| genome, rules only | rules | prog-rules | Violations | -0.300 | 15/20 | 0.139 |
| genome, rules only | rules | prog-rules | Cadence | -0.150 | 13/20 | 0.914 |
| genome, rules only | rules | prog-rules | Fitness bits | -0.790 | 20/20 | 7.63e-05 * |
| genome, rules only | rules | prog-rules | J-ngram | -0.729 | 20/20 | 7.63e-05 * |
| genome, rules only | rules | prog-rules | J-net | -0.727 | 20/20 | 7.63e-05 * |
| genome, rules + style | style | prog-style | Violations | -5.650 | 20/20 | 7.63e-05 * |
| genome, rules + style | style | prog-style | Cadence | +0.150 | 7/20 | 1 |
| genome, rules + style | style | prog-style | Fitness bits | -0.436 | 20/20 | 7.63e-05 * |
| genome, rules + style | style | prog-style | J-ngram | -0.259 | 18/20 | 0.000219 * |
| genome, rules + style | style | prog-style | J-net | -0.173 | 15/20 | 0.116 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Violations | +0.100 | 4/20 | 0.166 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Cadence | -2.250 | 20/20 | 0.00175 * |
| prior + cadence rule, rules only | prog-rules | AC-rules | Fitness bits | +0.117 | 7/20 | 0.99 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-ngram | -0.035 | 12/20 | 0.99 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-net | -0.503 | 19/20 | 0.000294 * |
| prior + cadence rule, rules + style | prog-style | AC-style | Violations | +5.650 | 0/20 | 7.63e-05 * |
| prior + cadence rule, rules + style | prog-style | AC-style | Cadence | -2.100 | 20/20 | 0.00175 * |
| prior + cadence rule, rules + style | prog-style | AC-style | Fitness bits | +0.073 | 5/20 | 0.295 |
| prior + cadence rule, rules + style | prog-style | AC-style | J-ngram | -0.196 | 17/20 | 0.001 * |
| prior + cadence rule, rules + style | prog-style | AC-style | J-net | -0.647 | 20/20 | 7.63e-05 * |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Violations | -0.300 | 14/20 | 0.161 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Cadence | -1.250 | 19/20 | 0.00175 * |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Fitness bits | +0.033 | 7/20 | 0.99 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-ngram | -0.328 | 20/20 | 7.63e-05 * |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-net | -0.801 | 20/20 | 7.63e-05 * |
| style in fitness, chords first | prog-rules | prog-style | Violations | +5.200 | 0/20 | 0.00175 * |
| style in fitness, chords first | prog-rules | prog-style | Cadence | +0.050 | 9/20 | 1 |
| style in fitness, chords first | prog-rules | prog-style | Fitness bits | -0.987 | 20/20 | 7.63e-05 * |
| style in fitness, chords first | prog-rules | prog-style | J-ngram | -0.687 | 20/20 | 7.63e-05 * |
| style in fitness, chords first | prog-rules | prog-style | J-net | -0.428 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Violations | -0.600 | 14/20 | 0.99 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Cadence | -0.400 | 15/20 | 0.295 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Fitness bits | -0.614 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-ngram | -0.515 | 19/20 | 9.54e-05 * |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-net | -0.365 | 15/20 | 0.139 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Violations | -6.200 | 20/20 | 0.00175 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Cadence | +0.200 | 0/20 | 0.00403 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Fitness bits | -0.656 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-ngram | -0.610 | 20/20 | 7.63e-05 * |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-net | -0.386 | 19/20 | 9.54e-05 * |

\* p < 0.05 after correction.
