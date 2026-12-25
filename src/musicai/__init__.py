"""MusicAI: a music-theoretic algebra for evolutionary computation.

MusicAI represents music the way theory and scores describe it (spelled pitches, intervals,
exact durations, keys, meters and voices) as typed, immutable values with well-defined
arithmetic. The algebra is designed so that genetic algorithms and genetic programming can
search over music directly.

The subpackages:

- :mod:`musicai.theory`: durations, offsets, pitches, intervals, keys, scales, chords and tunings.
- :mod:`musicai.score`: notes, voices, textures, parts and scores, with derived measures and
  verticalities.
- :mod:`musicai.io`: MusicXML, MIDI and music21 (including the Bach chorales), Verovio
  rendering, and tools for the DCML corpora.
- :mod:`musicai.fitness`: located, explainable rules combined into a fitness, form rules and
  n-gram style models.
- :mod:`musicai.evo`: genomes, music-aware variation operators and repair, a genetic algorithm,
  genetic programming, chords-first progressions, and adapters for DEAP, pymoo and
  quality-diversity search.
- :mod:`musicai.analysis`: local keys and Roman-numeral analysis of a score.
- :mod:`musicai.examples`: bundled chorales, a style model and precomputed archives.

Examples
--------
>>> import musicai
>>> musicai.__version__
'0.8.2'
"""

__version__ = "0.8.2"

__all__ = ["__version__"]
