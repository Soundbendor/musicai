# Paired tests (10 chorales, seeds averaged per chorale)

Each row changes one thing, from *A* to *B*. *Median change*: B minus A over the chorales (negative is fewer violations or fewer bits, so better). *B lower*: chorales where B is lower. Wilcoxon signed-rank, two-sided, Holm-corrected over all 40 tests.

| Question | A | B | Measure | Median change | B lower | p (Holm) |
|---|---|---|---|---|---|---|
| genome, rules only | rules | prog-rules | Violations | +0.000 | 4/10 | 1 |
| genome, rules only | rules | prog-rules | Cadence | -0.667 | 6/10 | 1 |
| genome, rules only | rules | prog-rules | Fitness bits | -0.756 | 10/10 | 0.0781 |
| genome, rules only | rules | prog-rules | J-ngram | -0.854 | 10/10 | 0.0781 |
| genome, rules only | rules | prog-rules | J-net | -0.668 | 10/10 | 0.0781 |
| genome, rules + style | style | prog-style | Violations | -4.833 | 8/10 | 0.146 |
| genome, rules + style | style | prog-style | Cadence | +0.000 | 3/10 | 1 |
| genome, rules + style | style | prog-style | Fitness bits | -0.364 | 9/10 | 0.0996 |
| genome, rules + style | style | prog-style | J-ngram | -0.394 | 8/10 | 0.146 |
| genome, rules + style | style | prog-style | J-net | -0.468 | 10/10 | 0.0781 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Violations | +0.000 | 2/10 | 1 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Cadence | -2.000 | 10/10 | 0.0781 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Fitness bits | -0.031 | 6/10 | 1 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-ngram | +0.082 | 3/10 | 1 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-net | -0.398 | 8/10 | 0.215 |
| prior + cadence rule, rules + style | prog-style | AC-style | Violations | +3.333 | 0/10 | 0.0781 |
| prior + cadence rule, rules + style | prog-style | AC-style | Cadence | -2.000 | 10/10 | 0.0781 |
| prior + cadence rule, rules + style | prog-style | AC-style | Fitness bits | -0.142 | 9/10 | 0.0898 |
| prior + cadence rule, rules + style | prog-style | AC-style | J-ngram | -0.287 | 9/10 | 0.0898 |
| prior + cadence rule, rules + style | prog-style | AC-style | J-net | -0.430 | 9/10 | 0.0898 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Violations | -0.333 | 7/10 | 0.703 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Cadence | -1.000 | 8/10 | 0.125 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Fitness bits | -0.060 | 7/10 | 1 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-ngram | -0.151 | 9/10 | 0.164 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-net | -0.331 | 9/10 | 0.0898 |
| style in fitness, chords first | prog-rules | prog-style | Violations | +10.500 | 0/10 | 0.0781 |
| style in fitness, chords first | prog-rules | prog-style | Cadence | +0.000 | 3/10 | 1 |
| style in fitness, chords first | prog-rules | prog-style | Fitness bits | -0.927 | 10/10 | 0.0781 |
| style in fitness, chords first | prog-rules | prog-style | J-ngram | -0.580 | 10/10 | 0.0781 |
| style in fitness, chords first | prog-rules | prog-style | J-net | -0.819 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Violations | -5.833 | 9/10 | 0.146 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Cadence | -1.000 | 9/10 | 0.0898 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Fitness bits | -0.719 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-ngram | -0.731 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-net | -0.574 | 9/10 | 0.0898 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Violations | -7.333 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Cadence | +0.333 | 0/10 | 0.312 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Fitness bits | -0.636 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-ngram | -0.575 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-net | -0.411 | 10/10 | 0.0781 |

\* p < 0.05 after correction.
