"""Fitness for evolved music: located, explainable rule checks and style models.

A :class:`Rule` counts the places it could be broken and returns located
:class:`Violation` objects; its score is ``(n - v) / n`` (Donnelly and Sheppard 2011). A
:class:`RuleSet` weights rules into one fitness in ``[0, 1]`` and is itself callable on a
score, so it plugs straight into a genetic algorithm. :func:`chorale_rules` gives the
default four-part chorale rules. A :class:`StyleModel` (milestone M4) fits n-gram models of
musical viewpoints to a corpus and turns them into :class:`Likelihood` rules. The rules
of Donnelly and Sheppard (2011) and their revision come from
:func:`~musicai.fitness.donnelly2011.donnelly2011_rules` and
:func:`~musicai.fitness.revisited.revisited_rules`. Their single rules live in
:mod:`musicai.fitness.donnelly2011` (some share a name with a chorale rule) and the form
rules are exported here.

For example:

>>> from musicai.score import Score, Voice
>>> from musicai.fitness import chorale_rules
>>> s = Score(Voice("G4h A4h") | Voice("C4h D4h") | Voice("E3h F3h") | Voice("C3h D3h"),
...           key="C major")
>>> report = chorale_rules().evaluate(s)
>>> [v.message for v in report["parallel-perfects"]]
['parallel fifths between voices 0 and 1', 'parallel fifths between voices 0 and 3', \
'parallel octaves between voices 1 and 3']
"""

import warnings

from musicai.fitness.context import Context, HarmonicFunction, MelodicMotion
from musicai.fitness.core import Report, Rule, RuleResult, RuleSet, Violation
from musicai.fitness.donnelly2011 import donnelly2011_rules
from musicai.fitness.form import EndTogether, FinalDownbeat, TargetLength
from musicai.fitness.revisited import revisited_rules
from musicai.fitness.rules import (
    AugmentedLeap,
    CompleteChord,
    FinalCadence,
    Harmony,
    HiddenPerfects,
    LeadingToneDoubling,
    LeadingToneResolution,
    LeapRecovery,
    LeapSize,
    OpeningChord,
    ParallelPerfects,
    PhraseCadence,
    PhraseEnding,
    SeventhResolution,
    SixFour,
    Spacing,
    VoiceCrossing,
    VoiceOverlap,
    VoiceRanges,
    chorale_rules,
)
from musicai.fitness.stats import (
    Durations,
    Likelihood,
    MelodicIntervals,
    NGramModel,
    RomanNumerals,
    ScaleDegrees,
    StyleModel,
    Token,
    Viewpoint,
    Voicings,
    default_viewpoints,
)

__all__ = [
    "AugmentedLeap",
    "CompleteChord",
    "Context",
    "Durations",
    "EndTogether",
    "FinalCadence",
    "FinalDownbeat",
    "HarmonicFunction",
    "Harmony",
    "HiddenPerfects",
    "LeadingToneDoubling",
    "LeadingToneResolution",
    "LeapRecovery",
    "LeapSize",
    "Likelihood",
    "MelodicIntervals",
    "MelodicMotion",
    "NGramModel",
    "OpeningChord",
    "ParallelPerfects",
    "PhraseCadence",
    "PhraseEnding",
    "Report",
    "RomanNumerals",
    "Rule",
    "RuleResult",
    "RuleSet",
    "ScaleDegrees",
    "SeventhResolution",
    "SixFour",
    "Spacing",
    "StyleModel",
    "TargetLength",
    "Token",
    "Viewpoint",
    "Violation",
    "VoiceCrossing",
    "VoiceOverlap",
    "VoiceRanges",
    "Voicings",
    "chorale_rules",
    "default_viewpoints",
    "donnelly2011_rules",
    "revisited_rules",
]


def __getattr__(name: str) -> object:
    """Serve ``Function``, the old name of :class:`HarmonicFunction`, with a warning."""
    if name == "Function":
        warnings.warn(
            "musicai.fitness.Function is now HarmonicFunction; the old name will be removed",
            DeprecationWarning,
            stacklevel=2,
        )
        return HarmonicFunction
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)
