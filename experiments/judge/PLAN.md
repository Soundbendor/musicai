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
