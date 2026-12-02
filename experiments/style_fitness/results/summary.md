# Style fitness: results

Style model: n-grams of order 3, fitted to 321 four-voice chorales (the ten test chorales held out), thresholds at the 90th percentile of 5-fold held-out surprisal.

## Choosing the order

Mean bits per token: 5-fold cross-validation on the training chorales / the ten test chorales.

| Order | scale-degree | melodic-interval | bass-motion | roman-numeral | voicing |
|---|---|---|---|---|---|
| 1 | 3.19 / 3.21 | 3.31 / 3.31 | 3.56 / 3.53 | 6.43 / 6.30 | 6.30 / 6.19 |
| 2 | 2.60 / 2.60 | 2.86 / 2.84 | 2.89 / 2.79 | 4.82 / 4.61 | 4.67 / 4.67 |
| 3 | 2.49 / 2.49 | 2.73 / 2.70 | 2.75 / 2.67 | 4.67 / 4.46 | 4.48 / 4.49 |
| 4 | 2.50 / 2.49 | 2.72 / 2.67 | 2.77 / 2.68 | 4.80 / 4.64 | 4.61 / 4.67 |
| 5 | 2.61 / 2.59 | 2.81 / 2.79 | 2.89 / 2.87 | 4.90 / 4.77 | 4.73 / 4.84 |

| Viewpoint | Vocabulary | Training tokens | Threshold (bits) |
|---|---|---|---|
| scale-degree | 21 | 73297 | 4.65 |
| melodic-interval | 46 | 71350 | 4.95 |
| bass-motion | 43 | 19168 | 5.35 |
| roman-numeral | 332 | 21920 | 9.71 |
| voicing | 300 | 26010 | 9.30 |

## Harmonizations

Mean over the ten test chorales (and three seeds for the GA). *Violations* counts chorale-rule violations; the other columns are mean bits per token under the style model (lower is more Bach-like).

| Source | Runs | Violations | scale-degree | melodic-interval | bass-motion | roman-numeral | voicing | Style rule score |
|---|---|---|---|---|---|---|---|---|
| Bach | 10 | 15.2 | 2.47 | 2.70 | 2.72 | 4.44 | 4.47 | 0.908 |
| GA: rules | 30 | 0.8 | 3.01 | 4.31 | 6.20 | 6.84 | 9.09 | 0.691 |
| GA: style | 30 | 14.0 | 2.64 | 3.30 | 3.80 | 5.59 | 7.19 | 0.919 |

Mean seconds per run: rules 503, style 950.

Rules broken by the seed-0 harmonizations (mean per chorale, from `results/scores`):

| Rule | GA: rules | GA: style |
|---|---|---|
| parallel-perfects | 0.1 | 6.6 |
| voice-overlap | 0.3 | 2.7 |
| spacing | 0.5 | 1.8 |
| harmony | 0.1 | 1.4 |
| leap-size | 0.1 | 0.5 |
| augmented-leap | 0 | 0.1 |
| complete-chord | 0 | 0.1 |

## Reading

Adding the five style rules (weight 1 each, beside the 18 chorale rules, `aggregate="ratio"`)
moves the GA's harmonizations most of the way to Bach on every viewpoint (bass motion 6.20 →
3.80 bits per token, against Bach's 2.72) and to Bach's own style-rule score (0.919 against
0.908). But the chorale-rule violations rise to Bach's level (14.0 per chorale against 15.2),
and not in the way Bach breaks them: mostly parallel fifths and octaves (6.6 per chorale,
Bach 0.8). Under the ratio aggregate one parallel among a few hundred voice-pair motions
costs almost nothing (decision 50), so the GA trades it for likelier bass lines. One
weighted sum cannot say how much style is worth a parallel; the multi-objective adapter
(next in M4) reports the whole trade-off instead.
