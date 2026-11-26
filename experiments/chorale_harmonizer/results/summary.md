| Chorale | Notes | Bach ratio | Bach viol. | Bach proj. viol. | ratio-run ratio | ratio-run viol. | penalty-run ratio | penalty-run viol. |
|---|---|---|---|---|---|---|---|---|
| bwv269 | 46 | 0.999 | 2 | 12 | 1.000 | 0.3 | 0.990 | 1.0 |
| bwv347 | 53 | 0.942 | 19 | 19 | 0.999 | 2.0 | 0.944 | 2.7 |
| bwv153.1 | 47 | 0.941 | 10 | 9 | 1.000 | 0.3 | 0.991 | 1.0 |
| bwv86.6 | 43 | 0.988 | 15 | 15 | 1.000 | 0.0 | 0.990 | 0.7 |
| bwv267 | 78 | 0.981 | 33 | 29 | 1.000 | 1.0 | 0.978 | 1.7 |
| bwv281 | 26 | 0.987 | 3 | 6 | 1.000 | 0.0 | 1.000 | 0.0 |
| bwv17.7 | 82 | 0.909 | 19 | 28 | 1.000 | 0.3 | 0.986 | 2.3 |
| bwv40.8 | 76 | 0.917 | 33 | 22 | 0.999 | 4.0 | 0.981 | 2.0 |
| bwv248.12-2 | 49 | 0.985 | 9 | 14 | 1.000 | 0.3 | 0.996 | 0.3 |
| bwv38.6 | 43 | 0.930 | 9 | 13 | 1.000 | 0.0 | 0.991 | 0.3 |
| **mean** | | 0.958 | 15.2 | 16.7 | 1.000 | 0.8 | 0.985 | 1.2 |

Mean violations per chorale, by rule:

| Rule | Bach | ratio | penalty |
|---|---|---|---|
| range | 0.1 | 0.0 | 0.0 |
| leap-size | 0.1 | 0.1 | 0.0 |
| augmented-leap | 0.2 | 0.0 | 0.0 |
| leap-recovery | 0.5 | 0.0 | 0.0 |
| voice-crossing | 2.1 | 0.0 | 0.0 |
| voice-overlap | 4.4 | 0.4 | 0.1 |
| spacing | 1.8 | 0.2 | 0.1 |
| parallel-perfects | 0.8 | 0.0 | 0.0 |
| hidden-perfects | 0.4 | 0.0 | 0.0 |
| harmony | 2.0 | 0.1 | 0.2 |
| complete-chord | 1.2 | 0.0 | 0.2 |
| six-four | 0.1 | 0.0 | 0.0 |
| leading-tone-doubling | 0.6 | 0.0 | 0.0 |
| leading-tone-resolution | 0.0 | 0.0 | 0.0 |
| seventh-resolution | 0.7 | 0.0 | 0.0 |
| opening-chord | 0.1 | 0.0 | 0.1 |
| final-cadence | 0.0 | 0.0 | 0.2 |
| phrase-ending | 0.1 | 0.0 | 0.3 |

| Config | Runs | Runs with no violations | Mean generations | Mean seconds | Final operator rates |
|---|---|---|---|---|---|
| ratio | 30 | 19 | 198 | 860 | random-pitch 0.09, step 0.07, leap 0.13, repeat 0.38, chord-tone 0.07, reharmonize 0.26 |
| penalty | 30 | 10 | 241 | 950 | random-pitch 0.08, step 0.13, leap 0.10, repeat 0.40, chord-tone 0.08, reharmonize 0.20 |
