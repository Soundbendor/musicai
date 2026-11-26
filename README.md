# MusicAI

A music-theoretic algebra for evolutionary computation, built by the Soundbendor Lab at Oregon State University.

MusicAI represents music the way theory and scores describe it: spelled pitches, intervals, exact
durations, keys, meters and voices. These are typed values with well-defined arithmetic
(`QUARTER + EIGHTH == QUARTER.dotted()`, `C4 + M3 == E4`). The algebra is designed so that genetic
algorithms and genetic programming can search over music directly.

**Status:** design stage. Nothing is implemented yet.

- [PROPOSAL.md](PROPOSAL.md): the design
- [DECISIONS.md](DECISIONS.md): settled decisions

The 2021–24 prototype is archived at `Soundbendor/musicai-2023`. This is a rewrite from scratch and
shares no code with it.

License: BSD 3-Clause.
