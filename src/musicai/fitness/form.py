"""Rules about a piece's overall shape: its length, and how its parts end.

Rules about individual notes and chords cannot tell a two-chord piece from a
four-bar one, and they let parts of different lengths pass. These rules give an
open-ended composer, such as :mod:`musicai.evo.revisited`, a shape to grow into:

- :class:`TargetLength`: the piece lasts about a given time;
- :class:`EndTogether`: every part ends when the longest does;
- :class:`FinalDownbeat`: the parts reach their last note together, on a downbeat,
  and hold it for at least a given time.

Their scores are graded, so that a piece one bar short loses less than one with a
single chord.

>>> from musicai.score import Score, Voice
>>> s = Score(Voice("E5h D5h C5w") | Voice("C3h G2h C3w"), meter="4/4")
>>> [r(s).score for r in (TargetLength(2), EndTogether(), FinalDownbeat())]
[1.0, 1.0, 1.0]
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import override

from musicai.fitness.context import Context
from musicai.fitness.core import Rule, RuleResult
from musicai.score.events import Note
from musicai.theory import Offset

__all__ = ["EndTogether", "FinalDownbeat", "TargetLength"]


@dataclass(frozen=True)
class TargetLength(Rule):
    """The piece lasts ``length`` whole notes.

    One opportunity, broken in proportion to the distance from the target:
    the severity is ``|L - length| / length`` for a piece of ``L`` whole notes
    (capped at 1).

    Parameters
    ----------
    length : Fraction, default 4
        The target length in whole notes (four bars of 4/4). Must be positive.

    Raises
    ------
    ValueError
        If ``length`` is not positive.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> TargetLength(2)(Score([Voice("C4w")])).score
    0.5
    >>> TargetLength(2)(Score([Voice("C4w C4w C4w")])).score
    0.5
    """

    length: Fraction = Fraction(4)
    name = "target-length"
    description = "The piece lasts the target length."

    def __post_init__(self) -> None:
        if not self.length > 0:
            msg = f"length must be positive, got {self.length!r}"
            raise ValueError(msg)

    @override
    def check(self, ctx: Context) -> RuleResult:
        target = Fraction(self.length)
        total = max((v.duration.value for v in ctx.voices), default=Fraction(0))
        miss = abs(total - target) / target
        if miss == 0:
            return self._result(1, ())
        word = "short" if total < target else "long"
        msg = f"lasts {total} whole notes, {word} of {target}"
        severity = float(miss) if miss < 1 else 1.0
        return self._result(1, [self._violation(Offset(total), (), msg, severity)])


@dataclass(frozen=True)
class EndTogether(Rule):
    """Every part ends when the longest one does.

    One opportunity per voice; a voice that stops early is broken in proportion to the
    time it leaves silent.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> r = EndTogether()(Score(Voice("C5w") | Voice("C4h")))
    >>> r.score, [v.message for v in r]
    (0.75, ['voice 1 ends 1/2 early'])
    """

    name = "end-together"
    description = "All parts end at the same time."

    @override
    def check(self, ctx: Context) -> RuleResult:
        ends = [v.duration.value for v in ctx.voices]
        if not ends or max(ends) == 0:
            return self._result(0, ())
        last = max(ends)
        found = [
            self._violation(
                Offset(end), (k,), f"voice {k} ends {last - end} early", float(1 - end / last)
            )
            for k, end in enumerate(ends)
            if end < last
        ]
        return self._result(len(ends), found)


@dataclass(frozen=True)
class FinalDownbeat(Rule):
    """The parts start their last note together, on a downbeat, and hold it.

    One opportunity per voice: its last note must begin at the same time as the
    lowest voice's, on the first beat of a bar, and last at least ``hold`` whole
    notes. Bars follow the score's meter map, so a pickup and meter changes count.
    Voices without notes are skipped, and a violation names the voice by its index in
    the score.

    Parameters
    ----------
    hold : Fraction, default 1/2
        The shortest acceptable final note, in whole notes.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> FinalDownbeat()(Score(Voice("D5h C5w") | Voice("G2h C3w"), meter="4/4")).score
    0.0
    >>> FinalDownbeat()(Score(Voice("D5w C5w") | Voice("G2w C3w"), meter="4/4")).score
    1.0
    """

    hold: Fraction = Fraction(1, 2)
    name = "final-downbeat"
    description = "The final chord starts together, on a downbeat, and is held."

    @override
    def check(self, ctx: Context) -> RuleResult:
        lasts = []
        for k, v in enumerate(ctx.voices):
            notes = [(o, e) for o, e in v.timed() if isinstance(e, Note)]
            if notes:
                lasts.append((k, *notes[-1]))
        if not lasts:
            return self._result(0, ())
        meters = ctx.score.meter_map
        start = lasts[-1][1]
        found = []
        for k, off, note in lasts:
            if off != start:
                msg = f"voice {k} starts its last note apart from the bass"
            elif meters.locate(off)[1].value != 0:
                msg = f"voice {k} starts its last note off the downbeat"
            elif note.duration.value < self.hold:
                msg = f"voice {k} ends on a note shorter than {Fraction(self.hold)}"
            else:
                continue
            found.append(self._violation(off, (k,), msg))
        return self._result(len(lasts), found)
