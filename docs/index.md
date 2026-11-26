# MusicAI

**A music-theoretic algebra for evolutionary computation.**

MusicAI represents music the way theory and scores describe it: spelled pitches, intervals, exact
durations, keys, meters and voices. These are typed, immutable values with well-defined arithmetic.
The algebra is designed so that genetic algorithms and genetic programming can search over music
directly. Variation operators and GP primitives are the algebra's own operations, and fitness
functions read theory-level structure.

:::{note}
MusicAI is under development. The music-theory algebra (milestone M1), the score layer with
MusicXML, music21 and Verovio support (M2), and chorale-rule fitness with a genetic algorithm
(M3, with a reproduction of Donnelly and Sheppard 2011 and a revisited version) are in place. Statistical fitness and multi-objective search come next.
:::

```{toctree}
:maxdepth: 2

getting_started
user_guide/index
reference/index
development/index
changelog
```
