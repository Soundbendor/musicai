# Fitness (`musicai.fitness`)

```{eval-rst}
.. automodule:: musicai.fitness
   :no-members:

.. currentmodule:: musicai.fitness

Rule sets and reports
---------------------

.. autosummary::
   :toctree: generated

   chorale_rules
   RuleSet
   Report
   Rule
   RuleResult
   Violation

Analysis
--------

.. autosummary::
   :toctree: generated

   Context
   MelodicMotion
   HarmonicFunction

:attr:`Context.melodies` gives each voice as runs of ``(offset, pitch)`` split at rests, with a
chord event read as its highest pitch. The melodic rules and viewpoints read voices through it.

Melodic rules
-------------

.. autosummary::
   :toctree: generated

   VoiceRanges
   LeapSize
   AugmentedLeap
   LeapRecovery

Voice relations
---------------

.. autosummary::
   :toctree: generated

   VoiceCrossing
   VoiceOverlap
   Spacing
   ParallelPerfects
   HiddenPerfects

Harmony
-------

.. autosummary::
   :toctree: generated

   Harmony
   CompleteChord
   SixFour
   LeadingToneDoubling
   LeadingToneResolution
   SeventhResolution

Form
----

.. autosummary::
   :toctree: generated

   OpeningChord
   FinalCadence
   PhraseEnding
   PhraseCadence

Style models
------------

.. autosummary::
   :toctree: generated

   StyleModel
   NGramModel
   Likelihood
   default_viewpoints

Viewpoints
----------

.. autosummary::
   :toctree: generated

   Viewpoint
   Token
   ScaleDegrees
   MelodicIntervals
   Durations
   RomanNumerals
   Voicings

Also importable from here
-------------------------

Five more names import from ``musicai.fitness`` and are documented with their own modules:
the form rules :class:`~musicai.fitness.form.TargetLength`,
:class:`~musicai.fitness.form.EndTogether` and :class:`~musicai.fitness.form.FinalDownbeat`,
and the rule sets :func:`~musicai.fitness.revisited.revisited_rules` and
:func:`~musicai.fitness.donnelly2011.donnelly2011_rules`.
```
