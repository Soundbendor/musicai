# Evolution (`musicai.evo`)

```{eval-rst}
.. automodule:: musicai.evo
   :no-members:

.. currentmodule:: musicai.evo

Genomes
-------

.. autosummary::
   :toctree: generated

   Genome
   FixedRhythmVoices

.. data:: Genotype

   The genotype of :class:`FixedRhythmVoices`: ``tuple[tuple[Pitch, ...], ...]``, one
   tuple of pitches per free voice, one pitch per melody note. Genotypes are immutable
   and hashable, so they can be cached and deduplicated.

Mutation
--------

.. autosummary::
   :toctree: generated

   default_mutations
   Mutation
   RandomPitch
   Step
   Leap
   Repeat
   ChordTone
   Swap
   Reharmonize

Crossover and repair
--------------------

.. autosummary::
   :toctree: generated

   Crossover
   OnePoint
   VoiceExchange
   Repair

Progression and voicing
-----------------------

.. autosummary::
   :toctree: generated

   ProgressionVoicing
   default_numerals
   NumeralPrior
   bach_prior
   progression_mutations
   ProgressionMutation
   ChangeNumeral
   Revoice
   Invert
   SmoothVoicing
   ProgressionOnePoint
   ProgressionRepair

.. data:: ProgressionGenotype

   The genotype of :class:`ProgressionVoicing`: ``(numerals, voicings)``, a tuple of Roman
   numerals (one per melody note, :data:`HOLD` to keep the previous chord) and a
   :data:`Genotype` of voicings.

.. data:: HOLD

   ``"="``: the numeral that holds the previous chord.

Genetic algorithm
-----------------

.. autosummary::
   :toctree: generated

   GeneticAlgorithm
   GAConfig
   Result
   GenerationStats
   Individual

DEAP adapter
------------

.. automodule:: musicai.evo.deap
   :no-members:

.. currentmodule:: musicai.evo.deap

.. autosummary::
   :toctree: generated

   toolbox
   run

Multi-objective adapter
-----------------------

.. automodule:: musicai.evo.pymoo
   :no-members:

.. currentmodule:: musicai.evo.pymoo

.. autosummary::
   :toctree: generated

   run
   violations
   surprisal
   Front
   Solution

Quality diversity
-----------------

.. automodule:: musicai.evo.qd
   :no-members:

.. currentmodule:: musicai.evo.qd

.. autosummary::
   :toctree: generated

   MapElites
   Archive
   Elite
   Descriptor
   harmonic_rhythm
   motion
   sevenths

Genetic programming
-------------------

.. automodule:: musicai.evo.gp
   :no-members:

.. currentmodule:: musicai.evo.gp

.. autosummary::
   :toctree: generated

   motif_primitives
   PrimitiveSet
   Primitive
   Terminal
   Tree
   GeneticProgramming
   GPConfig
   GPResult
   to_deap
```
