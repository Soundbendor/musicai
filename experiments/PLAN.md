# Candidate research experiments (for the PI to choose from, 2026-12-02)

What exists: M3–M4 and `progression_fixes` give a rules-only GA, rules plus style, two
genomes, NSGA-II fronts, MAP-Elites archives and the 2011 reproduction, all on the same ten
held-out chorales. The main gap: *bits* (Bach-likeness) is measured by the same style
model the searches optimize, so the strongest results are not yet independently judged.

Cost is cluster time plus my work: **S** = days, **M** = one to two weeks,
**L** = a month or more, or needs people.

## R1. An independent judge of Bach-likeness (prerequisite for R2–R4)

- **Question.** Do the gains in bits hold up under a judge the search never saw?
- **Design.** Split the 321 training chorales in two. One half fits the fitness style
  model; the other half trains a judge from a different model family (a small neural
  sequence model over the same tokens, plus a Bach-versus-generated classifier). Rerun
  the key configurations with the half-corpus fitness model, then score them with the judge.
- **Shows.** Whether "4.97 → 3.38 bits" means more Bach-like or just better at fooling
  one n-gram model (Goodhart).
- **Cost.** M (GPU for the judge; the GA reruns are about 300 jobs on `share`).
- **Venue.** Methodology section of R2; on its own, a short paper.
- **Status.** Done 2026-12-03 (`experiments/judge/PLAN.md`, Result): both judges validated, and
  they rank the methods as the fitness model does (Spearman 0.98); the gains hold up.

## R2. Representation over rules: how to encode harmony for search

- **Question.** How much does the genome (note by note, chords first, chords first with a
  corpus prior) matter compared with the fitness function?
- **Design.** Mostly done: M4 plus `progression_fixes` cover genome × fitness × search
  (GA, NSGA-II, MAP-Elites). Add R1's judge, more seeds (10) and statistical tests, plus a
  second set of ten held-out chorales so the result is not tuned to ten pieces.
- **Shows.** Choosing chords first wins everywhere; corpus knowledge belongs in the
  representation (prior) as much as in the fitness function.
- **Cost.** S–M after R1.
- **Venue.** EvoMUSART (full paper). This is the most mature result.
- **Status.** Chosen by the PI to follow R1 (decision 79), on a fresh split with twenty
  test chorales: `experiments/representation/PLAN.md`.

## R3. Comparison with published harmonizers (PROPOSAL §8.4)

- **Question.** How does evolutionary search compare with learned harmonizers (for
  example DeepBach, Coconet) and a rule-based baseline on the same held-out melodies?
- **Design.** Run the released models on the ten (or more) test sopranos. Score everything
  with the chorale rules, R1's judge and a small listening test (needs IRB; about 20
  listeners).
- **Shows.** Where search with explicit rules stands; rules give explanations (each
  violation is located) that neural models do not.
- **Cost.** L (old research code to revive, listening study).
- **Venue.** EvoMUSART or ISMIR; strongest with the listening test.

## R4. Diversity as a creative tool (MAP-Elites)

- **Question.** Does quality-diversity search give a composer genuinely different,
  good harmonizations of one melody?
- **Design.** Archives over harmonic rhythm, motion and sevenths (exists for three
  chorales), now with the prior and cadence rule; measure musical distinctness with
  R1's judge and a small expert study (pick and rank elites).
- **Cost.** M.
- **Venue.** EvoMUSART or the GECCO QD workshop.

## R5. The 2011 GA revisited: does operator credit matter?

- **Question.** The revisited GA's adaptive operator rates shift toward duplication over
  generations (`experiments/revisited`); is that a real effect or noise?
- **Design.** Ablate credit assignment with 30 seeds per setting on the 2011 task (four
  parts grown from one chord), with confidence intervals.
- **Cost.** S.
- **Venue.** A short workshop paper or part of the JOSS paper's examples.

## R6. Motif development with typed genetic programming

- **Question.** Can GP evolve *developments* of a motif (transpositions, inversions,
  augmentations) that are recognizably the same idea?
- **Design.** `musicai.evo.gp` exists with motif primitives; it needs a fitness
  (similarity to the motif plus melodic rules) and a study of the variety produced.
- **Cost.** M–L (new fitness design).
- **Venue.** EvoMUSART; the most novel creatively, the least developed.

## Software paper (JOSS)

Independent of the above; needs the release (API review in `API_REVIEW.md`) and a short
paper. About S after release.

## Recommendation

Start with **R1, then R2**: R2 is mostly done and only needs R1's independent judge to be
convincing. R5 is cheap and can run alongside. R3 is the most ambitious; it would follow
R2 and is the natural home for a listening test.
