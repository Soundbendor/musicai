| | Trials | Generations | Final mean fitness | Best fitness | Start mean | Start best | Final crossover rate |
|---|---|---|---|---|---|---|---|
| paper | 100 | 11.06 | 2.668 | | 1.33 (Fig. 4a) | 1.8 (Fig. 4a) | ~0.97 |
| empty=1 | 100 | 11.770 ± 2.662 | 2.662 ± 0.048 | 2.880 ± 0.040 | 2.484 ± 0.002 | 2.525 ± 0.000 | 0.199 ± 0.015 |
| empty=0 | 100 | 11.040 ± 2.954 | 2.630 ± 0.055 | 2.856 ± 0.044 | 1.517 ± 0.002 | 1.558 ± 0.000 | 0.196 ± 0.017 |
| empty=0 step=0.5 | 100 | 11.490 ± 3.280 | 2.638 ± 0.061 | 2.857 ± 0.045 | 1.517 ± 0.002 | 1.558 ± 0.000 | 0.209 ± 0.031 |

Final operator and mutation-rule probabilities (means):

| | mutation | crossover | inversion | duplication |
|---|---|---|---|---|
| empty=1 | 0.41 | 0.20 | 0.20 | 0.20 |
| empty=0 | 0.41 | 0.20 | 0.20 | 0.20 |
| empty=0 step=0.5 | 0.40 | 0.21 | 0.20 | 0.20 |

| | repeat | split | arpeggiate | leap | upper-neighbor | lower-neighbor | anticipation | delay | passing-tones | delete-note | merge-notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| empty=1 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 |
| empty=0 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 |
| empty=0 step=0.5 | 0.09 | 0.09 | 0.09 | 0.08 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.11 |

Mean rule scores of the best composition:

| Rule | empty=1 | empty=0 | empty=0 step=0.5 |
|---|---|---|---|
| opening-chord | 1.000 | 1.000 | 1.000 |
| closing-chord | 0.990 | 1.000 | 1.000 |
| final-cadence | 0.593 | 0.507 | 0.522 |
| part-range | 1.000 | 1.000 | 0.998 |
| leap-height | 0.996 | 0.989 | 0.995 |
| leap-resolution | 0.988 | 0.965 | 0.972 |
| voice-crossing | 0.978 | 0.961 | 0.973 |
| voice-range | 0.986 | 0.992 | 0.990 |
| repeating-pitch | 0.997 | 0.991 | 0.992 |
| stepwise-motion | 0.819 | 0.675 | 0.675 |
| parallel-octaves | 0.980 | 0.984 | 0.971 |
| parallel-fifths | 1.000 | 0.997 | 0.999 |
| vertical-consonance | 0.871 | 0.880 | 0.887 |
| rhythmic-variation | 0.990 | 0.995 | 0.990 |
| note-repetition | 0.999 | 0.994 | 0.997 |

Notes per part in the best composition (mean):

- empty=1: 4.1, 4.3, 4.5, 4.1
- empty=0: 5.3, 5.2, 5.2, 4.6
- empty=0 step=0.5: 5.0, 4.9, 4.9, 4.4
