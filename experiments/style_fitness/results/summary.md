# Style fitness: results

Style model: n-grams of order 3, fitted to 321 four-voice chorales (the ten test chorales held out), thresholds at the 90th percentile of 5-fold held-out surprisal.

## Choosing the order

Mean bits per token: 5-fold cross-validation on the training chorales / the ten test chorales.

| Order | scale-degree | melodic-interval | bass-motion | roman-numeral | voicing |
|---|---|---|---|---|---|
| 1 | 3.19 / 3.21 | 3.31 / 3.31 | 3.56 / 3.53 | 6.46 / 6.32 | 6.30 / 6.19 |
| 2 | 2.60 / 2.60 | 2.86 / 2.84 | 2.89 / 2.79 | 4.84 / 4.63 | 4.67 / 4.67 |
| 3 | 2.49 / 2.49 | 2.73 / 2.70 | 2.75 / 2.67 | 4.69 / 4.48 | 4.48 / 4.49 |
| 4 | 2.50 / 2.49 | 2.72 / 2.67 | 2.77 / 2.68 | 4.82 / 4.66 | 4.61 / 4.67 |
| 5 | 2.61 / 2.59 | 2.81 / 2.79 | 2.89 / 2.87 | 4.93 / 4.78 | 4.73 / 4.84 |

| Viewpoint | Vocabulary | Training tokens | Threshold (bits) |
|---|---|---|---|
| scale-degree | 21 | 73297 | 4.65 |
| melodic-interval | 46 | 71350 | 4.95 |
| bass-motion | 43 | 19168 | 5.35 |
| roman-numeral | 356 | 21920 | 9.78 |
| voicing | 300 | 26010 | 9.30 |

## Harmonizations

Mean over the ten test chorales (and three seeds for the GA). *Violations* counts chorale-rule violations; the other columns are mean bits per token under the style model (lower is more Bach-like).

| Source | Runs | Violations | scale-degree | melodic-interval | bass-motion | roman-numeral | voicing | Style rule score |
|---|---|---|---|---|---|---|---|---|
| Bach | 10 | 15.1 | 2.47 | 2.70 | 2.72 | 4.45 | 4.47 | 0.909 |
| GA: rules | 30 | 0.8 | 2.96 | 4.19 | 6.16 | 6.75 | 9.31 | 0.685 |
| GA: style | 30 | 14.8 | 2.63 | 3.29 | 3.73 | 5.53 | 7.03 | 0.924 |
| GA: prog-rules | 30 | 0.3 | 2.59 | 2.87 | 5.33 | 6.25 | 7.88 | 0.782 |
| GA: prog-style | 30 | 4.7 | 2.37 | 2.53 | 3.37 | 5.06 | 6.88 | 0.944 |

Mean seconds per run: rules 361, style 668, prog-style 376, prog-rules 229.

Rules broken by the seed-0 harmonizations (mean per chorale; the `rules` and `style` columns
were read back from `results/scores`, the `prog-` columns from each run's `by_rule`):

| Rule | GA: rules | GA: style | GA: prog-rules | GA: prog-style |
|---|---|---|---|---|
| parallel-perfects | 0.0 | 7.4 | 0.1 | 1.8 |
| voice-overlap | 0.3 | 3.1 | 0.0 | 1.9 |
| spacing | 0.3 | 1.6 | 0.0 | 0.5 |
| harmony | 0.0 | 1.1 | 0.0 | 1.0 |
| complete-chord | 0.1 | 0.1 | 0.2 | 0.2 |
| leap-size | 0.1 | 0.4 | 0.0 | 0.0 |
| voice-crossing | 0.0 | 0.1 | 0.0 | 0.3 |
| augmented-leap | 0.0 | 0.2 | 0.0 | 0.1 |

Roman numerals chosen (percent of melody notes, all seeds; Bach analyzed through
`ProgressionVoicing.encode`, `=` holds the previous chord):

| Source | = | I / i | V / V7 | IV / iv | ii / ii7 | vi / VI | other |
|---|---|---|---|---|---|---|---|
| Bach | 35 | 21 | 13 | 9 | 6 | 7 | 9 |
| GA: prog-style | 32 | 44 | 6 | 4 | 6 | 2 | 5 |
| GA: prog-rules | 35 | 47 | 4 | 2 | 2 | 2 | 7 |

## Reading

Adding the five style rules (weight 1 each, beside the 18 chorale rules, `aggregate="ratio"`)
moves the GA's harmonizations most of the way to Bach on every viewpoint (bass motion 6.16 →
3.73 bits per token, against Bach's 2.72) and to Bach's own style-rule score (0.924 against
0.909). But the chorale-rule violations rise to Bach's level (14.8 per chorale against 15.1),
and not in the way Bach breaks them: mostly parallel fifths and octaves (7.4 per chorale,
Bach 0.8). Under the ratio aggregate one parallel among a few hundred voice-pair motions
costs almost nothing (decision 50), so the GA trades it for likelier bass lines. One
weighted sum cannot say how much style is worth a parallel; the multi-objective adapter
reports the whole trade-off instead (`experiments/pareto`).

Choosing chords first (`ProgressionVoicing`, decision 66) helps on both counts. With the
rules alone it cuts the violations from 0.8 to 0.3 per chorale and is more Bach-like on every
viewpoint than the note-by-note genome (bass motion 5.33 bits against 6.16). With style
added it keeps most of the style gain (bass motion 3.37, the best of all four; style-rule
score 0.944, above Bach's own) at less than half the violations of the note-by-note genome
(4.7 against 14.8), with parallels down from 7.4 to 1.8 per chorale. The caveat is the
harmony itself: both progression runs lean on the tonic (44 to 47 percent of chords, Bach
21) and rarely use the dominant (4 to 6 percent, Bach 13). A tonic chord fits most melody
notes and creates few voice-leading problems, so nothing in either fitness pushes away
from it; the n-gram model over numerals scores a run of tonics as likely because Bach's
numerals do repeat. Harmonic-rhythm or functional-progression objectives (MAP-Elites'
descriptors are a start) would address this.
