# R2: the searches judged by models they never saw

Twenty test chorales, 10 seeds per configuration (`run.py`). *Fitness bits*: the half-A style model the searches optimized. *J-ngram*: the same kind of model fitted on half B. *J-net*: a transformer trained on half B (mean over seeds), bits per lower-voice note onset. Lower bits are more Bach-like. *Violations*: the eighteen rules of M4; *cadence*: `PhraseCadence` failures per chorale.

| Source | Runs | Violations | Cadence | Fitness bits | J-ngram | J-net |
|---|---|---|---|---|---|---|
| Bach | 20 |  |  | 3.44 | 3.40 | 1.70 |
| rules | 200 | 1.1 | 3.0 | 5.85 | 5.88 | 4.46 |
| style | 200 | 14.6 | 2.5 | 4.51 | 4.69 | 3.41 |
| prog-rules | 200 | 0.5 | 2.8 | 5.04 | 5.16 | 3.73 |
| prog-style | 200 | 6.1 | 2.6 | 4.04 | 4.44 | 3.28 |
| AC-rules | 200 | 0.9 | 0.0 | 5.09 | 5.09 | 3.28 |
| AC-style | 200 | 12.6 | 0.0 | 4.10 | 4.24 | 2.59 |
| pareto-prog | 200 | 4.7 | 2.2 | 3.41 | 3.97 | 3.03 |
| pareto-AC | 200 | 4.5 | 0.4 | 3.43 | 3.64 | 2.19 |

Rank agreement over the methods (Spearman): fitness bits against J-ngram 0.93, against J-net 0.71.
