"""MusicAI: a music-theoretic algebra for evolutionary computation.

MusicAI represents music the way theory and scores describe it (spelled pitches, intervals,
exact durations, keys, meters and voices) as typed, immutable values with well-defined
arithmetic. The algebra is designed so that genetic algorithms and genetic programming can
search over music directly.

The package is at the design stage. See the documentation for the planned layers:

- :mod:`musicai.theory`: durations, offsets, pitches, intervals, keys, scales, chords and tunings.

Examples
--------
>>> import musicai
>>> musicai.__version__
'0.0.1.dev0'
"""

__version__ = "0.0.1.dev0"

__all__ = ["__version__"]
