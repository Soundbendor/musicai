# R2: the searches judged by models they never saw

Twenty test chorales, 10 seeds per configuration (`run.py`). *Fitness bits*: the half-A style model the searches optimized. *J-ngram*: the same kind of model fitted on half B. *J-net*: a transformer trained on half B (mean over seeds), bits per lower-voice note onset. Lower bits are more Bach-like. *Violations*: the eighteen rules of M4; *cadence*: `PhraseCadence` failures per chorale.

| Source | Runs | Violations | Cadence | Fitness bits | J-ngram | J-net |
|---|---|---|---|---|---|---|
| Bach | 20 |  |  | 3.45 | 3.41 | 1.70 |
| rules | 200 | 1.1 | 3.0 | 5.85 | 5.87 | 4.48 |
| style | 200 | 14.2 | 2.3 | 4.52 | 4.71 | 3.42 |
| prog-rules | 200 | 0.4 | 2.8 | 5.03 | 5.13 | 3.68 |
| prog-style | 200 | 5.3 | 2.7 | 4.02 | 4.43 | 3.29 |
| AC-rules | 200 | 0.9 | 0.0 | 5.08 | 5.08 | 3.31 |
| AC-style | 200 | 11.9 | 0.0 | 4.08 | 4.22 | 2.59 |
| pareto-prog | 200 | 4.7 | 2.2 | 3.40 | 3.96 | 2.99 |
| pareto-AC | 200 | 4.4 | 0.5 | 3.41 | 3.62 | 2.21 |

Rank agreement over the methods (Spearman): fitness bits against J-ngram 0.93, against J-net 0.81.
