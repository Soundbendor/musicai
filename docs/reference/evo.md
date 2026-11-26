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
```
