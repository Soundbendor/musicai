# Fixing the chords-first harmony: Bach prior (A) and phrase-cadence rule (C)

Prior fitted to the 319 of 321 training chorales the genome can encode; ten held-out test chorales, three seeds each; GA as in M4 (population 100, 300 generations). Columns: chorale-rule violations per chorale (the 18 rules); *Cadence fail* = percent of interior phrase endings without cadential root motion (`PhraseCadence`); *Tonic* and *Dominant* = percent of chosen chords (holds left out) that are I/i and V/V7/vii°; *Holds* = percent of melody notes holding the chord; *T / D* = tonic and dominant shares of harmony changes as the fitness context analyzes them; *Bass* = median bass pitch (MIDI; 50 = D3); *Bits* = mean bits per token under the style model.

| Source | Runs | Violations | Cadence fail | Tonic | Dominant | Holds | T / D | Bass | Bits |
|---|---|---|---|---|---|---|---|---|---|
| Bach | 10 | 15.2 | 2 | 32 | 22 | 35 | 19 / 20 | 50.0 | 3.36 |
| base | 30 | 0.4 | 52 | 68 | 10 | 35 | 37 / 14 | 51.2 | 4.97 |
| harm | 30 | 1.0 | 58 | 20 | 19 | 9 | 19 / 19 | 50.2 | 5.41 |
| A | 30 | 0.7 | 46 | 36 | 18 | 21 | 30 / 19 | 50.6 | 5.06 |
| C | 30 | 0.6 | 0 | 65 | 11 | 32 | 37 / 16 | 51.8 | 4.98 |
| A+C | 30 | 0.5 | 1 | 39 | 18 | 18 | 32 / 19 | 49.8 | 4.98 |
| style-base | 30 | 6.3 | 60 | 66 | 10 | 32 | 41 / 15 | 52.2 | 4.05 |
| style-A+C | 30 | 12.5 | 0 | 38 | 16 | 14 | 32 / 17 | 51.8 | 4.03 |

Mean seconds per run: base 357, harm 518, A 469, C 367, A+C 382, style-base 590, style-A+C 609

<!-- Written by hand below; summarize keeps it. -->
`base` and `style-base` are M4's `prog-rules` and `prog-style` rerun (same numbers).
*Tonic* here counts chosen chords with holds left out, so it is higher than the M4 figure
(percent of melody notes); Bach's column is his harmonization encoded by the genome.
Eight runs failed on a music21 corpus-cache race and were rerun unchanged.

## Calibration (`calibrate.py`, all 351 four-voice chorales)

- A dominant moves to a subdominant in 6.8 percent of Bach's dominant moves and 8.5 to 8.8
  percent of the M4 chords-first runs, so a retrogression rule would not separate them; it
  was not written.
- By root motion, 5 percent of Bach's interior phrase endings are not cadences, against 39
  to 56 percent in M4; 65 percent of his are approached by a falling fifth, M4's 19 to 39
  (`calibration.txt`; rerun after the final-fermata fix in `AUDIT.md`). These classes count
  vi–V as a half cadence; `PhraseCadence` does not. The runs here used the first version of
  the rule, which also failed deceptive cadences (V–vi); since decision 78 it accepts them,
  and Bach fails it at 5 percent over all 351 chorales (`experiments/bach_calibration`).
  This is `PhraseCadence`.
- Bass register: on the ten test chorales the M4 chords-first bass median is F3 against
  Bach's D3, with the same low end and fewer notes above A3 (2-3 against 6 percent). The
  octave gap seen in BWV 269 is not typical, so no register rule was added (E: measured
  only, PI decision).

## Reading

With the chorale rules as fitness, A and C fix what they target and cost almost nothing.

- **C alone** removes the cadence failures (52 → 0 percent) without changing the chords
  otherwise: still 65 percent tonic.
- **A alone** halves the tonic share (68 → 36) and nearly doubles the dominants (10 → 18),
  but the cadences stay weak (46 percent fail). Most of the change does not come from
  the harmonic start alone: `harm` (harmonic start, no prior) also cuts the tonic (20 percent),
  but holds drop to 9 percent (Bach 35) and the style bits get worse (5.41); the prior
  keeps holds and chord changes closer to Bach.
- **A+C** gets both: 1 percent cadence failures, 39 percent tonic and 18 percent dominant
  (Bach 32 and 22), tonic and dominant shares of harmony changes 32 / 19 (Bach 19 / 20),
  bass median at Bach's (49.8 against 50.0), with 0.5 violations per chorale and the same
  style bits as the baseline (4.98).

With the style rules in a weighted sum, A+C also fixes cadences (0 percent) and the tonic
share (38), but parallel fifths and octaves rise from 1.7 to 7.0 per chorale (violations
6.3 → 12.5): fewer holds mean more chord changes and more moving voice pairs, and under
the ratio aggregate a parallel is cheap next to the style rules (the M4 finding). The
Pareto search is the better place to combine A+C with style.

Holds remain the gap: A+C holds a chord under 18 percent of melody notes, Bach 35.
