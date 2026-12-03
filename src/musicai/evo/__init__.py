"""Evolutionary search over scores: genomes, music-aware operators and a GA.

A genome turns immutable genotypes into scores: :class:`FixedRhythmVoices` (a pitch per
lower voice per melody note) or :class:`ProgressionVoicing` (a Roman numeral and a voicing
of it per melody note). Mutations
(scale steps, consonant leaps, chord tones, re-harmonization, ...), crossovers (cuts at
bar lines, beats or phrase ends; whole-voice exchange) and :class:`Repair` act on
genotypes. :class:`GeneticAlgorithm` runs the loop with no dependencies;
:mod:`musicai.evo.deap` runs the same pieces on DEAP.

For example, harmonizing a three-note melody with the chorale rules:

>>> import random
>>> from musicai.score import Voice
>>> from musicai.fitness import chorale_rules
>>> from musicai.evo import FixedRhythmVoices, GeneticAlgorithm, GAConfig
>>> genome = FixedRhythmVoices(Voice("E5q D5q C5h^"), key="C major")
>>> ga = GeneticAlgorithm(genome, chorale_rules(), GAConfig(population=40, generations=40),
...                       seed=3)
>>> result = ga.run()
>>> result.fitness > 0.9
True
"""

from musicai.evo.engine import GAConfig, GenerationStats, GeneticAlgorithm, Individual, Result
from musicai.evo.genome import FixedRhythmVoices, Genome, Genotype
from musicai.evo.operators import (
    ChordTone,
    Crossover,
    Leap,
    Mutation,
    OnePoint,
    RandomPitch,
    Reharmonize,
    Repair,
    Repeat,
    Step,
    Swap,
    VoiceExchange,
    default_mutations,
)
from musicai.evo.progression import (
    HOLD,
    ChangeNumeral,
    Invert,
    NumeralPrior,
    ProgressionGenotype,
    ProgressionMutation,
    ProgressionOnePoint,
    ProgressionRepair,
    ProgressionVoicing,
    Revoice,
    SmoothVoicing,
    bach_prior,
    default_numerals,
    progression_mutations,
)

__all__ = [
    "HOLD",
    "ChangeNumeral",
    "ChordTone",
    "Crossover",
    "FixedRhythmVoices",
    "GAConfig",
    "GenerationStats",
    "GeneticAlgorithm",
    "Genome",
    "Genotype",
    "Individual",
    "Invert",
    "Leap",
    "Mutation",
    "NumeralPrior",
    "OnePoint",
    "ProgressionGenotype",
    "ProgressionMutation",
    "ProgressionOnePoint",
    "ProgressionRepair",
    "ProgressionVoicing",
    "RandomPitch",
    "Reharmonize",
    "Repair",
    "Repeat",
    "Result",
    "Revoice",
    "SmoothVoicing",
    "Step",
    "Swap",
    "VoiceExchange",
    "bach_prior",
    "default_mutations",
    "default_numerals",
    "progression_mutations",
]
