# R1: the searches judged by models they never saw

Ten test chorales, three seeds per configuration (`run.py`). *Fitness bits*: the half-A style model the searches optimized. *J-ngram*: the same kind of model fitted on half B. *J-net*: a transformer trained on half B (mean over seeds), bits per lower-voice note onset. Lower bits are more Bach-like. *Violations*: the eighteen rules of M4; *cadence*: `PhraseCadence` failures per chorale.

| Source | Runs | Violations | Cadence | Fitness bits | J-ngram | J-net |
|---|---|---|---|---|---|---|
| Bach | 10 |  |  | 3.51 | 3.44 | 1.74 |
| rules | 30 | 0.8 | 3.0 | 5.91 | 5.81 | 4.43 |
| style | 30 | 14.9 | 2.1 | 4.52 | 4.64 | 3.22 |
| prog-rules | 30 | 0.3 | 2.9 | 5.18 | 4.99 | 3.54 |
| prog-style | 30 | 8.2 | 2.0 | 4.31 | 4.43 | 2.81 |
| AC-rules | 30 | 0.8 | 0.0 | 5.09 | 5.01 | 3.17 |
| AC-style | 30 | 11.6 | 0.1 | 4.11 | 4.15 | 2.46 |
| pareto-prog | 30 | 4.8 | 1.2 | 3.48 | 3.61 | 2.34 |
| pareto-AC | 30 | 4.3 | 0.4 | 3.41 | 3.52 | 1.97 |

Rank agreement over the methods (Spearman): fitness bits against J-ngram 0.98, against J-net 0.98.
