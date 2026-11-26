# Getting started

## Installation

MusicAI needs Python 3.13 or newer. It is not on PyPI yet. Install it from a clone:

```bash
git clone https://github.com/Soundbendor/musicai.git
cd musicai
pip install -e ".[dev]"
```

The core library depends only on the Python standard library. Optional extras for file I/O,
score rendering, evolutionary search and fitness models are added as those layers are built.

## A first look

```python
import musicai

print(musicai.__version__)
```

The music-theory objects (`Duration`, `Pitch`, `Interval`, `Key`, …) arrive in milestone M1. See
the {doc}`user_guide/theory_primer` for the design they follow.
