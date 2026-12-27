# Fixing the chords-first harmony: Bach prior (A) and phrase-cadence rule (C)

Prior fitted to the 319 of 321 training chorales the genome can encode; ten held-out test chorales, three seeds each; GA as in M4 (population 100, 300 generations). Columns: chorale-rule violations per chorale (the 18 rules); *Cadence fail* = percent of interior phrase endings without cadential root motion (`PhraseCadence`); *Tonic* and *Dominant* = percent of chosen chords (holds left out) that are I/i and V/V7/vii°; *Holds* = percent of melody notes holding the chord; *T / D* = tonic and dominant shares of harmony changes as the fitness context analyzes them; *Bass* = median bass pitch (MIDI; 50 = D3); *Bits* = mean bits per token under the style model.

| Source | Runs | Violations | Cadence fail | Tonic | Dominant | Holds | T / D | Bass | Bits |
|---|---|---|---|---|---|---|---|---|---|
| Bach | 10 | 15.1 | 2 | 32 | 22 | 35 | 19 / 20 | 50.0 | 3.36 |
| base | 30 | 0.3 | 56 | 72 | 9 | 35 | 39 / 14 | 51.7 | 4.98 |
| harm | 30 | 0.7 | 52 | 21 | 20 | 7 | 18 / 20 | 51.0 | 5.47 |
| A | 30 | 0.4 | 35 | 37 | 18 | 15 | 31 / 20 | 50.9 | 5.02 |
| C | 30 | 0.5 | 0 | 65 | 11 | 32 | 38 / 16 | 52.0 | 4.96 |
| A+C | 30 | 0.6 | 0 | 36 | 19 | 15 | 30 / 20 | 50.4 | 5.03 |
| style-base | 30 | 4.7 | 48 | 65 | 10 | 32 | 40 / 15 | 51.7 | 4.04 |
| style-A+C | 30 | 11.1 | 0 | 37 | 18 | 14 | 32 / 20 | 52.7 | 4.03 |

Mean seconds per run: base 212, harm 302, A 270, C 232, A+C 276, style-base 377, style-A+C 479

<!-- Written by hand below; summarize keeps it. -->
`base` and `style-base` are M4's `prog-rules` and `prog-style` rerun (same numbers).
*Tonic* here counts chosen chords with holds left out, so it is higher than the M4 figure
(percent of melody notes); Bach's column is his harmonization encoded by the genome.
Eight runs failed on a music21 corpus-cache race and were rerun unchanged.

## Calibration (`calibrate.py`, all 351 four-voice chorales)

- A dominant moves to a subdominant in 6.8 percent of Bach's dominant moves and 2.0 to 9.1
  percent of the M4 chords-first runs, so a retrogression rule would not separate them; it
  was not written.
- By root motion, 5 percent of Bach's interior phrase endings are not cadences, against 34
  to 66 percent in M4; 65 percent of his are approached by a falling fifth, M4's 13 to 28
  (`calibration.txt`; rerun after the audit's final-fermata fix). These classes count
  vi–V as a half cadence; `PhraseCadence` does not. The runs here used the first version of
  the rule, which also failed deceptive cadences (V–vi); since decision 78 it accepts them,
  and Bach fails it at 5 percent over all 351 chorales (`experiments/bach_calibration`).
  This is `PhraseCadence`.
- Bass register: on the ten test chorales the M4 chords-first bass median is F3 to F♯3 against
  Bach's D3, and notes above A3 are 10 percent (prog-rules) and 2 percent (prog-style)
  against Bach's 6. The
  octave gap seen in BWV 269 is not typical, so no register rule was added (E: measured
  only, PI decision).

## Reading

With the chorale rules as fitness, A and C fix what they target and cost almost nothing.

- **C alone** removes the cadence failures (56 → 0 percent) without changing the chords
  otherwise: still 65 percent tonic.
- **A alone** halves the tonic share (72 → 37) and nearly doubles the dominants (9 → 18),
  but the cadences stay weak (35 percent fail). Most of the change does not come from
  the harmonic start alone: `harm` (harmonic start, no prior) also cuts the tonic (21 percent),
  but holds drop to 7 percent (Bach 35) and the style bits get worse (5.47); the prior
  keeps holds and chord changes closer to Bach.
- **A+C** gets both: 0 percent cadence failures, 36 percent tonic and 19 percent dominant
  (Bach 32 and 22), tonic and dominant shares of harmony changes 30 / 20 (Bach 19 / 20),
  bass median near Bach's (50.4 against 50.0), with 0.6 violations per chorale and nearly the same style bits as the baseline (5.03 against 4.98).

With the style rules in a weighted sum, A+C also fixes cadences (0 percent) and the tonic
share (37), but parallel fifths and octaves rise from 1.4 to 5.6 per chorale (violations
4.7 → 11.1): fewer holds mean more chord changes and more moving voice pairs, and under
the ratio aggregate a parallel is cheap next to the style rules (the M4 finding). The
Pareto search is the better place to combine A+C with style.

Holds remain the gap: A+C holds a chord under 15 percent of melody notes, Bach 35.
