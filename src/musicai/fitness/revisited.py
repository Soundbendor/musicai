"""The fitness of :mod:`musicai.evo.revisited`: the 2011 rules, extended.

:func:`revisited_rules` keeps the fifteen rules of Donnelly and Sheppard (2011) in
their three groups and adds two more groups:

- **voice leading** (eleven of MusicAI's chorale rules): harmony, spacing, hidden
  perfects, complete chords, leading-tone resolution, leap size, leap recovery,
  augmented leaps, voice overlap, crossing between adjacent parts and a V-I (or IV-I)
  cadence;
- **form** (three rules from :mod:`musicai.fitness.form`): target length, parts ending
  together, and a held final chord on a downbeat.

Each group is normalized to ``[0, 1]`` and the groups are added, so fitness lies in
``[0, 5]``. Rules with nothing to check score 0, which rewards growth from the single
chord the GA starts from.

>>> from musicai.score import Score, Voice
>>> rules = revisited_rules()
>>> len(rules), round(sum(rules.weights), 6)
(29, 5.0)
"""

from __future__ import annotations

from fractions import Fraction

from musicai.fitness.core import Rule, RuleSet
from musicai.fitness.donnelly2011 import donnelly2011_rules
from musicai.fitness.form import EndTogether, FinalDownbeat, TargetLength
from musicai.fitness.rules import (
    AugmentedLeap,
    CompleteChord,
    FinalCadence,
    Harmony,
    HiddenPerfects,
    LeadingToneResolution,
    LeapRecovery,
    LeapSize,
    Spacing,
    VoiceCrossing,
    VoiceOverlap,
)

__all__ = ["AdjacentCrossing", "HarmonicCadence", "revisited_rules"]


class HarmonicCadence(FinalCadence):
    """:class:`~musicai.fitness.FinalCadence` under another name.

    The 2011 rules have their own (melodic) ``final-cadence``; this one checks the
    chords: a root-position tonic approached from the dominant or subdominant.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("D5q C5q") | Voice("G4q G4q") | Voice("B3q E4q") | Voice("G2q C3q"))
    >>> HarmonicCadence()(s).rule, HarmonicCadence()(s).score
    ('harmonic-cadence', 1.0)
    """

    name = "harmonic-cadence"
    description = "The piece ends V-I (or IV-I) on a root-position tonic."


class AdjacentCrossing(VoiceCrossing):
    """:class:`~musicai.fitness.VoiceCrossing` under another name.

    The 2011 ``voice-crossing`` counts every pair of parts, so a soprano that sits below
    the alto for a whole piece breaks only one pair in six. This one counts adjacent
    pairs only.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("C5w") | Voice("E5w") | Voice("G3w") | Voice("C3w"))
    >>> AdjacentCrossing()(s).score
    0.6666666666666666
    """

    name = "adjacent-crossing"
    description = "Each part stays above the part below it."


def revisited_rules(length: Fraction | int = 4, *, empty: float = 0.0) -> RuleSet:
    """Return the 2011 rules plus voice-leading and form groups (fitness 0 to 5).

    Parameters
    ----------
    length : Fraction or int, default 4
        Target length in whole notes (four bars of 4/4).
    empty : float, default 0.0
        The score of a rule with nothing to check.

    Returns
    -------
    RuleSet
        Twenty-nine rules in five groups, each group weighted to sum to 1, combined by
        ``aggregate="sum"``.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> chord = Score(Voice("E4w") | Voice("C4w") | Voice("G3w") | Voice("C3w"))
    >>> round(revisited_rules()(chord), 3)
    2.616
    """
    paper = donnelly2011_rules(empty=empty)
    voice_leading: list[Rule] = [
        Harmony(),
        Spacing(),
        HiddenPerfects(),
        CompleteChord(),
        LeadingToneResolution(),
        LeapSize(),
        LeapRecovery(),
        AugmentedLeap(),
        VoiceOverlap(),
        AdjacentCrossing(),
        HarmonicCadence(),
    ]
    form: list[Rule] = [TargetLength(Fraction(length)), EndTogether(), FinalDownbeat()]
    items = list(zip(paper.rules, paper.weights, strict=True))
    items += [(r, 1 / len(g)) for g in (voice_leading, form) for r in g]
    return RuleSet(items, aggregate="sum", empty=empty)
