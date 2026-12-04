# R1: an independent judge of Bach-likeness

PI choice 2026-12-02 (decision 78): R1 first, then R2 (`experiments/PLAN.md`).

## Problem

Every *bits* number so far comes from the style model the searches optimize, so a low
score may mean "Bach-like" or may mean "good at pleasing one n-gram model". R1 builds
judges that the searches never see and checks whether the M4 and A+C gains survive them.

## Design

1. **Split the training chorales.** The 321 four-voice training chorales (the ten test
   chorales stay out of everything) are split at random, seeded, into halves A and B,
   stratified by mode. Both halves are written to `results/split.json`.
2. **Fitness model on A only.** `StyleModel` refitted on half A, the same viewpoints and
   settings as `experiments/style_fitness`.
3. **Judges trained on B only**, so neither shares training data with the fitness model:
   - **J-ngram**: the same `StyleModel` recipe on half B. Same family, different data; the
     weakest test, kept as a reference point.
   - **J-net**: a small neural sequence model of four-voice chorales (a transformer over
     one token per voice per sixteenth, as in DeepBach and Coconet's data format), trained
     with transposition to all keys in range. Reports bits per note under the model.
     Different family and different data.
   - **J-disc** (if J-net validates): a classifier from J-net's features trained to tell
     Bach (half B) from Bach with lower voices corrupted in controlled ways (shuffled
     voicings, random chord tones, parallels inserted). It never sees GA outputs, so it
     cannot learn their quirks.
4. **Validate the judges before using them.** On the ten test chorales, each judge must
   (a) prefer Bach's real lower voices to the same melody with corrupted lower voices,
   ranking corruptions by severity, and (b) be stable across training seeds.
   A judge that fails is reported, not used.
5. **Rerun the key configurations** with the half-A fitness model, on the ten test
   chorales, three seeds (the M4 settings): GA rules only and rules plus style for both
   genomes, the chords-first genome with A+C, and NSGA-II chords-first with and without
   A+C. About 300 jobs on `share`.
6. **Score everything with every judge**, plus Bach. The question: do the method rankings
   under J-net and J-disc match those under the fitness model?

## Outcomes

- Rankings agree: the M4 and A+C gains are real by an independent measure (and R2 can
  build on them).
- Rankings disagree: the searches exploit the n-gram model. That is itself a finding
  (Goodhart's law in style fitness), and it says the next fitness model must be held out.

## Compute and environment

- J-net needs PyTorch: a separate conda env `musicai-judge` (Python 3.13, torch,
  musicai editable), built through Slurm. The `musicai` env stays light.
- Training J-net: one GPU (cn-m-2), minutes to an hour per seed for a model this size.
- GA reruns: `-p share -A eecs` arrays, as for the M4 experiments.

## Files

`split.py` (halves), `fit_style.py` (fitness model on A, J-ngram on B), `net.py` and
`train_net.py` (J-net), `validate.py` (judge checks), `run.py` (GA reruns and scoring),
`results/summary.md`.

## Result (2026-12-03)

Tables: `results/validation.md` (judges), `results/summary.md` (the 240 reruns judged),
`results/stats.md` (paired tests).

- **Both judges validated** (every seed of J-net and J-ngram ranks Bach above all four
  corruptions on 10/10 chorales, in the severity order). J-disc was not built: two judges
  from different model families already agree, so it stays an option for R3.
- **The rankings agree.** Over the eight methods, fitness bits (half A) and J-ngram
  (half B) have Spearman 0.98, and fitness bits and J-net 0.98. The searches are not
  merely pleasing the model they optimize: the M4 and A+C gains hold up under judges
  they never saw.
- **The gains under J-net** (bits per lower-voice onset; Bach 1.74): rules only 4.38 →
  chords first 3.61 → with A+C 3.24; rules plus style 3.35 → 2.77 → 2.38; NSGA-II
  chords first 2.29 → with A+C 1.96. From the note-by-note rules-only GA to NSGA-II with
  A+C closes about 90% of the gap to Bach.
- **A small sign of fitting the fitness model:** NSGA-II with A+C scores below Bach on the
  model it optimizes (3.43 against 3.51) but not under either judge (J-ngram 3.51 against
  3.44, J-net 1.96 against 1.74).
- **A+C fixes cadences** (failures per chorale 2.4 → 0.0 for the weighted GA, 1.5 → 0.3
  for NSGA-II) and improves J-net in every pairing (by 0.33–0.43 bits). Style in a
  weighted fitness still costs 10–15 rule violations per chorale; NSGA-II keeps 4–5.
- **No paired test reaches p < 0.05 after Holm correction, and none could:** with ten
  chorales the smallest two-sided Wilcoxon p is 2/1024, so 40 Holm-corrected tests floor
  at 0.078. Many comparisons go the same way on 10/10 chorales. R2 uses twenty chorales
  (floor about 8 × 10⁻⁵) and ten seeds for this reason.
