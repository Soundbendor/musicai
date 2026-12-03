# MusicAI

A music-theoretic algebra for evolutionary computation, built by the Soundbendor Lab at Oregon State University.

MusicAI represents music the way theory and scores describe it: spelled pitches, intervals, exact
durations, keys, meters and voices. These are typed values with well-defined arithmetic
(`QUARTER + EIGHTH == QUARTER.dotted()`, `C4 + M3 == E4`). The algebra is designed so that genetic
algorithms and genetic programming can search over music directly.

**Status:** preliminary release, in development (version 0.0.1.dev0). The API may change before 1.0.
Implemented: the theory algebra (`musicai.theory`, milestone M1), the
score layer with MusicXML export, music21 import of the Bach chorales and Verovio rendering
(`musicai.score`, `musicai.io`, M2), chorale-rule fitness with a genetic algorithm that
harmonizes chorale melodies (`musicai.fitness`, `musicai.evo`, M3), with a reproduction of
Donnelly and Sheppard's (2011) GA and a revisited version of it, and (M4) n-gram style
models, a chords-first genome, multi-objective search through pymoo, MAP-Elites and typed
genetic programming. Next: the 1.0 release (M5). Not yet on PyPI; install from a clone with
`pip install -e .` (extras: `io`, `render`, `evo`, `moo`, `all`).

```python
>>> from musicai.score import Voice
>>> from musicai.theory import Interval
>>> (Voice("C4q D4q E4h") | Voice("C3w")) + Interval("P5")
Texture(['G4q A4q B4h', 'G3w'])
```

- Documentation: <https://soundbendor.github.io/musicai/>
- [PROPOSAL.md](PROPOSAL.md): the design
- [DECISIONS.md](DECISIONS.md): settled decisions

The 2021–24 prototype is archived at `Soundbendor/musicai-2023`. This is a rewrite from scratch and
shares no code with it.

License: BSD 3-Clause.
