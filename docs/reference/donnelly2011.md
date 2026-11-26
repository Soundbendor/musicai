# Donnelly and Sheppard (2011)

A reproduction of the genetic algorithm of "Evolving Four-Part Harmony Using Genetic
Algorithms" (EvoApplications 2011), which grows four parts, melody, harmony and rhythm
together, from a single tonic chord. See {doc}`/user_guide/reproducing_2011` for the
experiment.

## Fitness (`musicai.fitness.donnelly2011`)

```{eval-rst}
.. automodule:: musicai.fitness.donnelly2011
   :no-members:

.. currentmodule:: musicai.fitness.donnelly2011

.. autosummary::
   :toctree: generated

   donnelly2011_rules

.. data:: PAPER_RANGES

   The part ranges of the paper's Fig. 3: soprano E4–C6, alto G3–E5, tenor C3–G4 and
   bass E2–E4.

Melodic rules (2011)
--------------------

.. autosummary::
   :toctree: generated

   OpeningChord
   ClosingChord
   FinalCadence
   PartRange
   LeapHeight
   LeapResolution
   VoiceCrossing
   VoiceRange2011
   RepeatingPitch
   StepwiseMotion

Harmonic rules (2011)
---------------------

.. autosummary::
   :toctree: generated

   ParallelOctaves
   ParallelFifths
   VerticalConsonance

Rhythm rules (2011)
-------------------

.. autosummary::
   :toctree: generated

   RhythmicVariation
   NoteRepetition
```

## Genetic algorithm (`musicai.evo.donnelly2011`)

```{eval-rst}
.. automodule:: musicai.evo.donnelly2011
   :no-members:

.. currentmodule:: musicai.evo.donnelly2011

.. autosummary::
   :toctree: generated

   run
   Config
   Result
   Generation
   Individual
   FreeParts

.. data:: PartGenes

   One part: ``tuple[tuple[Pitch, int], ...]``, each pitch with its duration in units
   (eighth notes).

.. data:: Chromosome

   One :data:`PartGenes` per part, top part first.

.. data:: OPERATORS

   ``("mutation", "crossover", "inversion", "duplication")``, the order of
   :attr:`Config.operator_rates`.

Mutation rules (2011)
---------------------

.. autosummary::
   :toctree: generated

   mutation_rules
   MutationRule
   RepeatNote
   Split
   Arpeggiate
   RandomLeap
   UpperNeighbor
   LowerNeighbor
   Anticipation
   Delay
   PassingTones
   DeleteNote
   MergeNotes

Other operators (2011)
----------------------

.. autosummary::
   :toctree: generated

   crossover
   duplication
   inversion
```
