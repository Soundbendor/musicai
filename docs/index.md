# MusicAI

**A music-theoretic algebra for evolutionary computation.**

MusicAI represents music the way theory and scores describe it: spelled pitches, intervals, exact
durations, keys, meters and voices. These are typed, immutable values with well-defined arithmetic.
The algebra is designed so that genetic algorithms and genetic programming can search over music
directly. Variation operators and GP primitives are the algebra's own operations, and fitness
functions read theory-level structure.

:::{note}
MusicAI is at the design stage (milestone M0). The pages below describe the planned library, and
the API reference fills in as each milestone lands.
:::

```{toctree}
:maxdepth: 2

getting_started
user_guide/index
reference/index
development/index
changelog
```
