# Getting started

## Installation

MusicAI needs Python 3.12 or newer. It is not on PyPI yet. Install it from a clone:

```bash
git clone https://github.com/Soundbendor/musicai.git
cd musicai
pip install -e ".[dev]"
```

The core library depends only on the Python standard library. Optional extras add the
backends that MusicAI borrows rather than rebuilds:

| Extra | Adds | For |
|---|---|---|
| `io` | music21 | importing scores and the Bach chorale corpus |
| `render` | Verovio | engraving scores as SVG |
| `evo` | DEAP | running MusicAI genomes and operators on DEAP |
| `all` | all three | |

MusicXML export, the chorale rules and the built-in genetic algorithm need no extra.

## A first look

```python
>>> from musicai.theory import Interval, QUARTER, EIGHTH
>>> from musicai.score import Voice, Score
>>> QUARTER + EIGHTH
Duration(3, 8)
>>> melody = Voice("C4q D4q E4h")
>>> melody + Interval("P5")
Voice('G4q A4q B4h')
>>> Score([melody, Voice("C3w")], key="C major")
<Score: 2 parts, 1 bar, 4/4, C major>

```

Read the {doc}`user_guide/theory_primer` for the design of the algebra, then
{doc}`user_guide/scores` for voices and scores and {doc}`user_guide/chorales` for the corpus.
