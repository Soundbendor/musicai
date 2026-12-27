# Paired tests (10 chorales, seeds averaged per chorale)

Each row changes one thing, from *A* to *B*. *Median change*: B minus A over the chorales (negative is fewer violations or fewer bits, so better). *B lower*: chorales where B is lower. Wilcoxon signed-rank, two-sided, Holm-corrected over all 40 tests.

| Question | A | B | Measure | Median change | B lower | p (Holm) |
|---|---|---|---|---|---|---|
| genome, rules only | rules | prog-rules | Violations | +0.000 | 4/10 | 1 |
| genome, rules only | rules | prog-rules | Cadence | +0.000 | 5/10 | 1 |
| genome, rules only | rules | prog-rules | Fitness bits | -0.835 | 10/10 | 0.0781 |
| genome, rules only | rules | prog-rules | J-ngram | -0.863 | 10/10 | 0.0781 |
| genome, rules only | rules | prog-rules | J-net | -0.938 | 10/10 | 0.0781 |
| genome, rules + style | style | prog-style | Violations | -6.167 | 9/10 | 0.352 |
| genome, rules + style | style | prog-style | Cadence | -0.333 | 6/10 | 1 |
| genome, rules + style | style | prog-style | Fitness bits | -0.206 | 8/10 | 0.352 |
| genome, rules + style | style | prog-style | J-ngram | -0.275 | 7/10 | 0.684 |
| genome, rules + style | style | prog-style | J-net | -0.426 | 10/10 | 0.0781 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Violations | +0.000 | 2/10 | 1 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Cadence | -2.333 | 10/10 | 0.0781 |
| prior + cadence rule, rules only | prog-rules | AC-rules | Fitness bits | -0.089 | 7/10 | 1 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-ngram | -0.012 | 5/10 | 1 |
| prior + cadence rule, rules only | prog-rules | AC-rules | J-net | -0.424 | 10/10 | 0.0781 |
| prior + cadence rule, rules + style | prog-style | AC-style | Violations | +4.000 | 1/10 | 0.684 |
| prior + cadence rule, rules + style | prog-style | AC-style | Cadence | -1.833 | 10/10 | 0.0781 |
| prior + cadence rule, rules + style | prog-style | AC-style | Fitness bits | -0.190 | 9/10 | 0.0898 |
| prior + cadence rule, rules + style | prog-style | AC-style | J-ngram | -0.329 | 9/10 | 0.0898 |
| prior + cadence rule, rules + style | prog-style | AC-style | J-net | -0.326 | 9/10 | 0.0898 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Violations | -0.667 | 8/10 | 0.859 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Cadence | -0.167 | 5/10 | 1 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | Fitness bits | -0.028 | 7/10 | 1 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-ngram | -0.064 | 6/10 | 1 |
| prior + cadence rule, NSGA-II | pareto-prog | pareto-AC | J-net | -0.311 | 9/10 | 0.0898 |
| style in fitness, chords first | prog-rules | prog-style | Violations | +8.833 | 0/10 | 0.0781 |
| style in fitness, chords first | prog-rules | prog-style | Cadence | -0.833 | 8/10 | 0.352 |
| style in fitness, chords first | prog-rules | prog-style | Fitness bits | -0.855 | 10/10 | 0.0781 |
| style in fitness, chords first | prog-rules | prog-style | J-ngram | -0.545 | 10/10 | 0.0781 |
| style in fitness, chords first | prog-rules | prog-style | J-net | -0.756 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Violations | -4.833 | 7/10 | 0.75 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Cadence | -0.667 | 7/10 | 0.352 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | Fitness bits | -0.823 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-ngram | -0.820 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II | prog-style | pareto-prog | J-net | -0.494 | 9/10 | 0.0898 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Violations | -7.000 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Cadence | +0.333 | 1/10 | 0.75 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | Fitness bits | -0.650 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-ngram | -0.528 | 10/10 | 0.0781 |
| weighted GA vs NSGA-II, A+C | AC-style | pareto-AC | J-net | -0.432 | 10/10 | 0.0781 |

\* p < 0.05 after correction.
