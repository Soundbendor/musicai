# MusicAI

A music-theoretic algebra for evolutionary computation, built by the Soundbendor Lab at Oregon State University.

MusicAI represents music the way theory and scores describe it: spelled pitches, intervals, exact
durations, keys, meters and voices. These are typed values with well-defined arithmetic
(`QUARTER + EIGHTH == QUARTER.dotted()`, `C4 + M3 == E4`). The algebra is designed so that genetic
algorithms and genetic programming can search over music directly.

**Status:** preliminary release, in development (version 0.8.0). The API may change before 1.0.

```python
>>> from musicai.score import Voice
>>> from musicai.theory import Interval
>>> (Voice("C4q D4q E4h") | Voice("C3w")) + Interval("P5")
Texture(['G4q A4q B4h', 'G3w'])
```

## What it does

- **Music theory as algebra** (`musicai.theory`): pitches, intervals, durations, meters,
  keys, scales, chords, Roman numerals and tunings, with exact arithmetic and correct spelling.
- **Scores** (`musicai.score`, `musicai.io`): voices, parts and scores; MusicXML export,
  music21 import (including the Bach chorales) and rendering with Verovio.
- **Chorale-rule fitness** (`musicai.fitness`): nineteen voice-leading and harmony rules,
  calibrated on Bach, that report each violation where it happens.
- **Style models** (`musicai.fitness`): n-gram models that measure how Bach-like a passage is,
  in bits per note.
- **Search** (`musicai.evo`): a genetic algorithm that harmonizes chorale melodies, note by note
  or chords first; multi-objective search through pymoo; MAP-Elites; typed genetic programming.
- **Built-in examples** (`musicai.examples`): ten Bach chorales, a trained style model,
  precomputed MAP-Elites archives and well-known motifs, all usable without music21.

## Installing

Not yet on PyPI. Install a tagged version from GitHub:

```bash
pip install "musicai @ git+https://github.com/Soundbendor/musicai@v0.8.0"
```

Extras: `io` (music21), `render` (Verovio), `evo` (DEAP), `moo` (pymoo), `all`.

## Links

- Documentation: <https://soundbendor.github.io/musicai/>
- [DEMOS.md](DEMOS.md): explorations a demo can show, with the functions to use
- [CONTRIBUTING.md](CONTRIBUTING.md)

License: BSD 3-Clause.
