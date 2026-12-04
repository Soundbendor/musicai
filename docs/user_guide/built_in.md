# A tour of the built-in examples

{mod}`musicai.examples` bundles small data sets so you can try MusicAI without music21 or a
network connection: ten Bach chorales, a style model fitted on Bach, precomputed MAP-Elites
archives and a few well-known motifs. Everything on this page runs on the base package.

## Ten Bach chorales

The bundled chorales are the ten that every MusicAI experiment holds out, so no bundled model
has seen them.

>>> from musicai.examples import chorales, chorale
>>> chorales()
('bwv153.1', 'bwv17.7', 'bwv248.12-2', 'bwv267', 'bwv269', 'bwv281', 'bwv347', 'bwv38.6', 'bwv40.8', 'bwv86.6')
>>> s = chorale("bwv269")
>>> s
<Score 'bwv269': 4 parts, 22 bars, 3/4, G major>
>>> s.parts[0].voice[:6]
Voice('G4q G4h D5q B4q. A4e G4q')

They are ordinary scores, so the rest of the library applies. Roman numerals, slice by slice:

>>> from musicai.theory import RomanNumeral
>>> for v in s.verticalities()[:4]:
...     print(v.offset.value, RomanNumeral.analyze(v.chord, v.key).figure)
0 I
1/4 I
1/2 IV6
5/8 vi

## Bach and the rules

The nineteen chorale rules ({func}`~musicai.fitness.chorale_rules`) report each violation where it
happens. Bach breaks a few:

>>> from musicai.fitness import chorale_rules
>>> report = chorale_rules().evaluate(s)
>>> round(report.fitness, 3), len(report.violations)
(0.999, 2)
>>> v = report.violations[0]
>>> v.rule, v.offset, v.voices
('voice-overlap', Offset(5, 4), (2, 3))
>>> v.message
'voice 2 moves below the previous note of voice 3'

## How Bach-like is it?

{func}`~musicai.examples.bits` measures a score against {func}`~musicai.examples.bach_style`, an
n-gram model fitted on the other 321 chorales: the mean surprise per token, in bits. Lower is
more Bach-like. {func}`~musicai.examples.corrupt` damages the lower voices and keeps the melody,
and the model notices, in order of how bad the damage is:

>>> from musicai.examples import bits, corrupt, CORRUPTIONS
>>> round(bits(s), 2)
3.17
>>> for kind in CORRUPTIONS:
...     print(kind, round(bits(corrupt(s, kind)), 2))
bass-octave 3.68
alto-step 4.88
chord-tone 7.14
random 9.86

The same order holds on all ten chorales.

## Many good harmonizations

MAP-Elites searches for good harmonizations that differ in kind. The bundled archives were
computed offline (about ten minutes each), with harmonic rhythm and the motion of the lower
voices as the two axes:

>>> from musicai.examples import archive, archives
>>> archives()
('bwv269', 'bwv281')
>>> elites = archive("bwv269")
>>> len(elites)
12
>>> best = max(elites, key=lambda e: e.fitness)
>>> best.cell, best.fitness
((5, 3), 1.0)

Each elite carries its descriptors, rule violations, Roman numerals and the score itself
(`best.score`).

## Growing music from a motif

{func}`~musicai.examples.motifs` gives short motifs with their keys. Typed genetic programming
({mod}`musicai.evo.gp`) builds programs from the algebra's own moves; here is one written by hand:

>>> from musicai.examples import motifs
>>> list(motifs())
['BACH', 'Beethoven 5', 'Ode to Joy', 'Frere Jacques', 'Old Hundredth', 'Dies irae']
>>> from musicai.evo.gp import motif_primitives
>>> voice, key = motifs()["BACH"]
>>> pset = motif_primitives(key)
>>> pset.parse("concat(motif, retrograde(motif))").evaluate(motif=voice)
Voice('Bb4q A4q C5q B4q B4q C5q A4q Bb4q')

{class}`~musicai.evo.gp.GeneticProgramming` evolves such programs toward a goal you choose.

## Saving scores as data

{func}`~musicai.examples.to_dict` and {func}`~musicai.examples.from_dict` turn a score into plain
JSON-ready data and back, for caching or sharing:

>>> from musicai.examples import to_dict, from_dict
>>> from_dict(to_dict(s)) == s
True
