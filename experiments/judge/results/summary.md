# R1: the searches judged by models they never saw

Ten test chorales, three seeds per configuration (`run.py`). *Fitness bits*: the half-A style model the searches optimized. *J-ngram*: the same kind of model fitted on half B. *J-net*: a transformer trained on half B (mean over seeds), bits per lower-voice note onset. Lower bits are more Bach-like. *Violations*: the eighteen rules of M4; *cadence*: `PhraseCadence` failures per chorale.

| Source | Runs | Violations | Cadence | Fitness bits | J-ngram | J-net |
|---|---|---|---|---|---|---|
| Bach | 10 |  |  | 3.51 | 3.44 | 1.74 |
| rules | 30 | 0.8 | 2.9 | 5.91 | 5.83 | 4.38 |
| style | 30 | 15.1 | 2.3 | 4.59 | 4.71 | 3.35 |
| prog-rules | 30 | 0.4 | 2.4 | 5.17 | 4.96 | 3.61 |
| prog-style | 30 | 9.9 | 2.4 | 4.23 | 4.38 | 2.77 |
| AC-rules | 30 | 0.6 | 0.0 | 5.14 | 5.04 | 3.24 |
| AC-style | 30 | 14.0 | 0.0 | 4.08 | 4.14 | 2.38 |
| pareto-prog | 30 | 4.8 | 1.5 | 3.49 | 3.64 | 2.29 |
| pareto-AC | 30 | 4.4 | 0.3 | 3.43 | 3.51 | 1.96 |

Rank agreement over the methods (Spearman): fitness bits against J-ngram 0.98, against J-net 0.98.
