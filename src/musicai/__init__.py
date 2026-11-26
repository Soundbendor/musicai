"""MusicAI: a music-theoretic algebra for evolutionary computation.

MusicAI represents music the way theory and scores describe it (spelled pitches, intervals,
exact durations, keys, meters and voices) as typed, immutable values with well-defined
arithmetic. The algebra is designed so that genetic algorithms and genetic programming can
search over music directly.

Layers implemented so far:

- :mod:`musicai.theory`: durations, offsets, pitches, intervals, keys, scales, chords and tunings.
- :mod:`musicai.score`: notes, voices, textures, parts and scores, with derived measures and
  verticalities.
- :mod:`musicai.io`: MusicXML export, music21 import (including the Bach chorales) and Verovio
  rendering.
- :mod:`musicai.fitness`: located, explainable chorale rules combined into a fitness.
- :mod:`musicai.evo`: genomes, music-aware variation operators, repair, a genetic algorithm and
  a DEAP adapter.

Examples
--------
>>> import musicai
>>> musicai.__version__
'0.0.1.dev0'
"""

__version__ = "0.0.1.dev0"

__all__ = ["__version__"]
