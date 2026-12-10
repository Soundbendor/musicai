# Corpus statistics over the step-2 labels

Descriptive counts over the label files in `results/labels/` (20 R2 test chorales).
The labels are not yet verified (step 3 needs the Czarnecki analyses), so read these as
properties of the analyzer's output, not of Bach.

- Chorales: 20; first key by mode: major 13, minor 3, dorian 3, phrygian 1.
- Harmonies: 1410; no reading: 46 (3.3%)
- Secondary functions: 304 of 1364 labeled (22.3%)
- Seventh chords among primary labels: 266 of 1060 (25.1%)
- Key changes within chorales: 0

## Primary chord roots

| Root | Count | Share |
|---|---|---|
| I | 235 | 22.2% |
| V | 215 | 20.3% |
| ii | 89 | 8.4% |
| IV | 88 | 8.3% |
| vi | 86 | 8.1% |
| i | 76 | 7.2% |
| iii | 48 | 4.5% |
| vii | 48 | 4.5% |
| III | 47 | 4.4% |
| VII | 42 | 4.0% |
| iv | 35 | 3.3% |
| v | 30 | 2.8% |
| VI | 15 | 1.4% |
| II | 2 | 0.2% |
| #vi | 1 | 0.1% |
| #iv | 1 | 0.1% |
| #v | 1 | 0.1% |
| #vii | 1 | 0.1% |

## Secondary-function targets

| Target | Count |
|---|---|
| V | 84 |
| III | 74 |
| ii | 47 |
| iv | 37 |
| vi | 19 |
| IV | 16 |
| iii | 11 |
| VII | 11 |
| iio | 3 |
| VI | 2 |

## Root motion between adjacent diatonic labels (same key)

| Motion | Count | Share |
|---|---|---|
| up 5th/down 4th | 329 | 38.8% |
| repeat | 199 | 23.4% |
| step | 179 | 21.1% |
| third | 142 | 16.7% |

## Labels carrying a cadence tag (the chord at a fermata)

| Label | Count |
|---|---|
| V | 32 |
| I | 31 |
| i | 6 |
| vi | 5 |
| V/ii | 2 |
| V/V | 1 |
| v | 1 |
| V/vi | 1 |
| V65/iv | 1 |
| I/V | 1 |

## Harmonic rhythm: not reported

Label changes are a median 0.12 quarter notes apart, which is far too fast for chorales. Check the offsets in the loader, or whether
the analyzer splits runs at every verticality, before reporting rhythm.

## Key mode of labeled harmonies

- major: 921
- dorian: 251
- minor: 186
- phrygian: 52
