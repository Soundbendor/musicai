"""Chorale-style voice-leading and harmony rules.

Every rule counts its *opportunities* (the places it could be broken) and returns the
located :class:`~musicai.fitness.Violation` objects it finds, so each rule's score is
``(n - v) / n`` as in Donnelly and Sheppard (2011). Voices are numbered from the top
(0 is the soprano in a four-part chorale).
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from typing import override

from musicai.fitness.context import _DOMINANT as _DOMINANT_QUALITIES
from musicai.fitness.context import Context, HarmonicFunction
from musicai.fitness.core import Rule, RuleResult, RuleSet
from musicai.score.ranges import SATB, VoiceRange
from musicai.theory.chord import Chord, ChordQuality
from musicai.theory.interval import Interval, Quality
from musicai.theory.pitch import Pitch

__all__ = [
    "AugmentedLeap",
    "CompleteChord",
    "FinalCadence",
    "Harmony",
    "HiddenPerfects",
    "LeadingToneDoubling",
    "LeadingToneResolution",
    "LeapRecovery",
    "LeapSize",
    "OpeningChord",
    "ParallelPerfects",
    "PhraseCadence",
    "PhraseEnding",
    "SeventhResolution",
    "SixFour",
    "Spacing",
    "VoiceCrossing",
    "VoiceOverlap",
    "VoiceRanges",
    "chorale_rules",
]

_AUGMENTED = frozenset(
    {
        Quality.SEMIAUGMENTED,
        Quality.AUGMENTED,
        Quality.SESQUIAUGMENTED,
        Quality.DOUBLY_AUGMENTED,
        Quality.TRIPLY_AUGMENTED,
    }
)
_DIMINISHED = frozenset(
    {
        Quality.SEMIDIMINISHED,
        Quality.DIMINISHED,
        Quality.SESQUIDIMINISHED,
        Quality.DOUBLY_DIMINISHED,
        Quality.TRIPLY_DIMINISHED,
    }
)
_MINOR_SECOND = Interval("m2")
_P5 = Interval("P5")
_P8 = Interval("P8")
_TRIADS = frozenset({ChordQuality.MAJOR, ChordQuality.MINOR})
_STEPS = ("", "a minor second", "a major second", "a minor third", "a major third",
          "a fourth", "a tritone")  # fmt: skip


def _perfect_class(upper: Pitch, lower: Pitch) -> str | None:
    """Return ``"fifth"`` or ``"octave"`` for a perfect fifth or octave (or unison), else None.

    Works on diatonic and chromatic numbers directly (no :class:`Interval` objects), since
    it runs for every voice pair at every verticality.
    """
    steps = upper.diatonic_number - lower.diatonic_number
    semis = upper.semitones - lower.semitones
    if steps < 0:
        steps, semis = -steps, -semis
    octaves, simple = divmod(steps, 7)
    semis -= 12 * octaves
    if simple == 0 and semis == 0:
        return "octave"
    if simple == 4 and semis == 7:
        return "fifth"
    return None


def _consecutive(ctx: Context) -> Iterator[int]:
    """Yield ``i`` for each pair of consecutive verticalities ``(i - 1, i)``."""
    return iter(range(1, len(ctx.verticalities)))


# ---------------------------------------------------------------- melodic rules
@dataclass(frozen=True)
class VoiceRanges(Rule):
    """Each voice stays within its range.

    Parameters
    ----------
    ranges : tuple of VoiceRange, default SATB
        One range per voice, top to bottom. A score with a different number of voices is
        not checked.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("C6q") | Voice("C4q") | Voice("C3q") | Voice("C3q"))
    >>> [v.message for v in VoiceRanges()(s)]
    ['C6 above the soprano range (C4–A5)']
    """

    ranges: tuple[VoiceRange, ...] = SATB
    name = "range"
    description = "Each voice stays within its range."

    @override
    def check(self, ctx: Context) -> RuleResult:
        if len(ctx.voices) != len(self.ranges):
            return self._result(0, ())
        n, found = 0, []
        for k, (voice, rng) in enumerate(zip(ctx.voices, self.ranges, strict=True)):
            label = rng.name or f"voice {k}"
            for off, e in voice.timed():
                for p in e.pitches:
                    n += 1
                    if p not in rng:
                        side = "above" if p.semitones > rng.high.semitones else "below"
                        msg = f"{p} {side} the {label} range ({rng.low}–{rng.high})"
                        found.append(self._violation(off, (k,), msg))
        return self._result(n, found)


@dataclass(frozen=True)
class LeapSize(Rule):
    """No melodic leap is larger than a given interval.

    Parameters
    ----------
    largest : Interval, optional
        The largest leap allowed (default an octave). Donnelly and Sheppard (2011)
        allowed up to a ninth.

    Notes
    -----
    A chord event inside a voice counts as its highest pitch. A rest breaks the melody.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in LeapSize()(Score([Voice("C4q D5q C4q")]))]
    ['leap of a M9', 'leap of a -M9']
    """

    largest: Interval = _P8
    name = "leap-size"
    description = "No melodic leap is larger than an octave."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for k, runs in enumerate(ctx.melodies):
            for run in runs:
                for (_, a), (off, b) in itertools.pairwise(run):
                    n += 1
                    iv = b - a
                    if abs(iv) > self.largest:
                        found.append(self._violation(off, (k,), f"leap of a {iv}"))
        return self._result(n, found)


@dataclass(frozen=True)
class AugmentedLeap(Rule):
    """No melodic augmented intervals (an augmented unison, a chromatic semitone, is allowed).

    Parameters
    ----------
    diminished : bool, default False
        Also forbid diminished intervals (other than the diminished octave).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in AugmentedLeap()(Score([Voice("F4q B4q Ab4q B4q")]))]
    ['augmented leap A4', 'augmented leap A2', 'augmented leap A2']
    """

    diminished: bool = False
    name = "augmented-leap"
    description = "No melodic augmented intervals."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for motions in ctx.motions:
            for m in motions:
                n += 1
                a = abs(m.interval)
                if a.number == 1:
                    continue
                quality = _quality(a)
                if quality in _AUGMENTED:
                    found.append(self._violation(m.offset, (m.voice,), f"augmented leap {a}"))
                elif self.diminished and quality in _DIMINISHED and a.number != 8:
                    found.append(self._violation(m.offset, (m.voice,), f"diminished leap {a}"))
        return self._result(n, found)


def _quality(a: Interval) -> Quality:
    """Return an ascending interval's quality, or the outermost one past the named qualities.

    Extreme spellings can give intervals more than triply augmented or diminished, which
    have no quality name (audit finding T3).
    """
    try:
        return a.quality
    except ValueError:
        simple = (a.number - 1) % 7 + 1
        ref = Interval(f"{'P' if simple in (1, 4, 5) else 'M'}{a.number}")
        return (
            Quality.TRIPLY_AUGMENTED if a.semitones > ref.semitones else Quality.TRIPLY_DIMINISHED
        )


@dataclass(frozen=True)
class LeapRecovery(Rule):
    """A leap larger than a given interval is followed by motion in the opposite direction.

    Parameters
    ----------
    threshold : Interval, optional
        Leaps larger than this must be recovered (default a fifth, so sixths and larger).
    octaves : bool, default False
        Whether octave leaps must be recovered too (bass lines often leap an octave and
        continue).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in LeapRecovery()(Score([Voice("C4q A4q B4q")]))]
    ['leap of a M6 not recovered']
    >>> len(LeapRecovery()(Score([Voice("C4q A4q G4q")])))
    0
    """

    threshold: Interval = _P5
    octaves: bool = False
    name = "leap-recovery"
    description = "Leaps larger than a fifth change direction afterwards."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for motions in ctx.motions:
            for a, b in itertools.pairwise(motions):
                size = abs(a.interval)
                if size <= self.threshold:
                    continue
                if not self.octaves and size.steps % 7 == 0:
                    continue
                if b.offset - a.offset != a.second.duration:
                    continue  # a rest in between
                n += 1
                if b.interval.direction != -a.interval.direction:
                    msg = f"leap of a {a.interval} not recovered"
                    found.append(self._violation(a.offset, (a.voice,), msg))
        return self._result(n, found)


# ---------------------------------------------------------------- voice relations
@dataclass(frozen=True)
class VoiceCrossing(Rule):
    """An upper voice never sounds below the voice beneath it.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in VoiceCrossing()(Score(Voice("C4q E4q") | Voice("D4q C4q")))]
    ['voices 0 and 1 cross']
    """

    name = "voice-crossing"
    description = "Upper voices stay above lower ones."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for v, row in zip(ctx.verticalities, ctx.pitches, strict=True):
            for k in range(len(row) - 1):
                a, b = row[k], row[k + 1]
                if a is None or b is None:
                    continue
                n += 1
                if a.semitones < b.semitones:
                    found.append(
                        self._violation(v.offset, (k, k + 1), f"voices {k} and {k + 1} cross")
                    )
        return self._result(n, found)


@dataclass(frozen=True)
class VoiceOverlap(Rule):
    """No voice moves past the previous note of an adjacent voice.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in VoiceOverlap()(Score(Voice("E4q G4q") | Voice("C4q D4q")))]
    []
    >>> [v.message for v in VoiceOverlap()(Score(Voice("E4q C4q") | Voice("D4q B3q")))]
    ['voice 0 moves below the previous note of voice 1']
    """

    name = "voice-overlap"
    description = "No voice moves past an adjacent voice's previous note."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        vs, ps = ctx.verticalities, ctx.pitches
        for i in _consecutive(ctx):
            prev, cur, att = ps[i - 1], ps[i], vs[i].attacks
            for k in range(len(cur) - 1):
                up, lo = cur[k], cur[k + 1]
                up0, lo0 = prev[k], prev[k + 1]
                if None in (up, lo, up0, lo0) or not (att[k] or att[k + 1]):
                    continue
                assert up is not None
                assert lo is not None
                assert up0 is not None
                assert lo0 is not None
                n += 1
                if att[k] and up.semitones < lo0.semitones:
                    msg = f"voice {k} moves below the previous note of voice {k + 1}"
                    found.append(self._violation(vs[i].offset, (k, k + 1), msg))
                elif att[k + 1] and lo.semitones > up0.semitones:
                    msg = f"voice {k + 1} moves above the previous note of voice {k}"
                    found.append(self._violation(vs[i].offset, (k, k + 1), msg))
        return self._result(n, found)


@dataclass(frozen=True)
class Spacing(Rule):
    """Adjacent upper voices are at most an octave apart.

    The distance counts whichever voice is on top, so crossed voices are checked too.

    Parameters
    ----------
    upper : Interval, optional
        The widest gap between adjacent voices above the bass (default an octave).
    bass : Interval or None, default None
        The widest gap between the bass and the voice above it (``None``: no limit).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in Spacing()(Score(Voice("A5q") | Voice("C5q") | Voice("C3q")))]
    []
    >>> [v.message for v in Spacing()(Score(Voice("E5q") | Voice("C4q") | Voice("C3q")))]
    ['voices 0 and 1 are a M10 apart']
    """

    upper: Interval = _P8
    bass: Interval | None = None
    name = "spacing"
    description = "Adjacent upper voices are within an octave."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for v, row in zip(ctx.verticalities, ctx.pitches, strict=True):
            last = len(row) - 2
            for k in range(len(row) - 1):
                limit = self.bass if k == last else self.upper
                a, b = row[k], row[k + 1]
                if limit is None or a is None or b is None:
                    continue
                n += 1
                gap = abs(a - b)  # crossed voices are judged by their distance too
                if gap > limit:
                    msg = f"voices {k} and {k + 1} are a {gap} apart"
                    found.append(self._violation(v.offset, (k, k + 1), msg))
        return self._result(n, found)


@dataclass(frozen=True)
class ParallelPerfects(Rule):
    """No two voices move from a perfect fifth or octave to another of the same kind.

    Unisons count as octaves, compound intervals as simple ones, and contrary motion
    (antiparallels) is included. Only pairs in which both voices move are checked.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> [v.message for v in ParallelPerfects()(Score(Voice("G4q A4q") | Voice("C4q D4q")))]
    ['parallel fifths between voices 0 and 1']
    >>> len(ParallelPerfects()(Score(Voice("G4q A4q") | Voice("C4q F4q"))))
    0
    """

    name = "parallel-perfects"
    description = "No parallel (or antiparallel) fifths and octaves."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        ps, vs = ctx.pitches, ctx.verticalities
        for i in _consecutive(ctx):
            for a, b in ctx.pairs():
                a0, b0, a1, b1 = ps[i - 1][a], ps[i - 1][b], ps[i][a], ps[i][b]
                if a0 is None or b0 is None or a1 is None or b1 is None:
                    continue
                if a0 == a1 or b0 == b1:
                    continue
                n += 1
                kind = _perfect_class(a1, b1)
                if kind is not None and kind == _perfect_class(a0, b0):
                    msg = f"parallel {kind}s between voices {a} and {b}"
                    found.append(self._violation(vs[i].offset, (a, b), msg))
        return self._result(n, found)


@dataclass(frozen=True)
class HiddenPerfects(Rule):
    """The outer voices do not reach a fifth or octave by similar motion with a soprano leap.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E4q C5q") | Voice("C4q E4q") | Voice("C3q C4q"))
    >>> [v.message for v in HiddenPerfects()(s)]
    ['hidden octave between the outer voices']
    """

    name = "hidden-perfects"
    description = "No hidden fifths or octaves in the outer voices."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        if len(ctx.voices) < 2:
            return self._result(0, ())
        top, bot = 0, len(ctx.voices) - 1
        ps, vs = ctx.pitches, ctx.verticalities
        for i in _consecutive(ctx):
            a0, b0, a1, b1 = ps[i - 1][top], ps[i - 1][bot], ps[i][top], ps[i][bot]
            if a0 is None or b0 is None or a1 is None or b1 is None:
                continue
            up, down = a1 - a0, b1 - b0
            if up.direction == 0 or up.direction != down.direction:
                continue
            n += 1
            kind = _perfect_class(a1, b1)
            if kind is None or kind == _perfect_class(a0, b0) or abs(up.steps) < 2:
                continue
            msg = f"hidden {kind} between the outer voices"
            found.append(self._violation(vs[i].offset, (top, bot), msg))
        return self._result(n, found)


# ---------------------------------------------------------------- harmony
@dataclass(frozen=True)
class Harmony(Rule):
    """Every full sonority is a triad or seventh chord, once non-chord tones are set aside.

    Passing and neighbor tones, suspensions and anticipations are recognized by how they
    are approached and left (see :attr:`Context.harmonies`), so Bach's figuration passes
    while arbitrary dissonance does not.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("C5q B4e A4e G4h") | Voice("E4q D4q B3h") | Voice("C3q G3q G2h"),
    ...           meter="2/2")
    >>> len(Harmony()(s))
    0
    >>> [v.message for v in Harmony()(Score(Voice("C5q") | Voice("D4q") | Voice("C3q")))]
    ['C3 D4 C5 is not a chord']
    """

    name = "harmony"
    description = "Sonorities are triads or sevenths, apart from non-chord tones."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for i, (v, chord) in enumerate(zip(ctx.verticalities, ctx.chords, strict=True)):
            if not ctx.full[i] or chord is None:
                continue
            n += 1
            if ctx.harmonies[i] is None:
                names = " ".join(str(p) for p in chord.pitches)
                found.append(self._violation(v.offset, (), f"{names} is not a chord"))
        return self._result(n, found)


@dataclass(frozen=True)
class LeadingToneDoubling(Rule):
    """The leading tone is not doubled in a dominant chord.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("B4q") | Voice("G4q") | Voice("B3q") | Voice("G2q"), key="C major")
    >>> [v.message for v in LeadingToneDoubling()(s)]
    ['leading tone B doubled']
    """

    name = "leading-tone-doubling"
    description = "The leading tone of a dominant chord is not doubled."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for i, row in enumerate(ctx.pitches):
            if not ctx.full[i] or ctx.functions[i] is not HarmonicFunction.DOMINANT:
                continue
            lt = ctx.leading_tone(i)
            holders = tuple(k for k, p in enumerate(row) if p is not None and p.pitch_name == lt)
            if not holders:
                continue
            n += 1
            if len(holders) > 1:
                found.append(
                    self._violation(
                        ctx.verticalities[i].offset, holders, f"leading tone {lt} doubled"
                    )
                )
        return self._result(n, found)


@dataclass(frozen=True)
class LeadingToneResolution(Rule):
    """In a dominant-to-tonic progression the leading tone rises to the tonic.

    Parameters
    ----------
    voices : {"outer", "all"}, default "outer"
        Which voices must resolve. Inner voices conventionally may fall to the fifth.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("B4q G4q") | Voice("D4q E4q") | Voice("G3q C4q") | Voice("G2q C3q"),
    ...           key="C major")
    >>> [v.message for v in LeadingToneResolution()(s)]
    ['leading tone B does not rise to C']
    """

    voices: str = "outer"
    name = "leading-tone-resolution"
    description = "In V–I the leading tone (in an outer voice) rises to the tonic."

    @override
    def check(self, ctx: Context) -> RuleResult:
        if self.voices not in ("outer", "all"):
            msg = f"voices must be 'outer' or 'all', got {self.voices!r}"
            raise ValueError(msg)
        n, found = 0, []
        count = len(ctx.voices)
        check = range(count) if self.voices == "all" else sorted({0, count - 1})
        fn, ps = ctx.functions, ctx.pitches
        for i in _consecutive(ctx):
            if fn[i - 1] is not HarmonicFunction.DOMINANT or fn[i] is not HarmonicFunction.TONIC:
                continue
            lt = ctx.leading_tone(i - 1)
            for k in check:
                p0, p1 = ps[i - 1][k], ps[i][k]
                if p0 is None or p1 is None or p0.pitch_name != lt:
                    continue
                n += 1
                if p1 - p0 != _MINOR_SECOND:
                    tonic = ctx.keys[i - 1].tonic
                    msg = f"leading tone {lt} does not rise to {tonic}"
                    found.append(self._violation(ctx.verticalities[i].offset, (k,), msg))
        return self._result(n, found)


@dataclass(frozen=True)
class SeventhResolution(Rule):
    """The seventh of a seventh chord moves down by step when the harmony changes.

    Only seventh chords that begin on a beat are checked: off the beat, sevenths are
    usually passing formations. A seventh held as a common tone into the next harmony is
    not checked.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("F4q E4q") | Voice("B3q C4q") | Voice("G2q C3q"), key="C major")
    >>> len(SeventhResolution()(s))
    0
    >>> s = Score(Voice("F4q G4q") | Voice("B3q C4q") | Voice("G2q C3q"), key="C major")
    >>> [v.message for v in SeventhResolution()(s)]
    ['seventh F4 moves to G4 instead of down by step']
    """

    name = "seventh-resolution"
    description = "Chordal sevenths resolve down by step."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        ps, hs = ctx.pitches, ctx.harmonies
        for i, chord in enumerate(hs):
            if chord is None or chord.quality is None or not chord.quality.is_seventh:
                continue
            if not ctx.on_beat[i] or (i > 0 and _same_harmony(hs[i - 1], chord)):
                continue
            assert chord.root is not None
            seventh = chord.root + chord.quality.intervals[3]
            change = next(
                (j for j in range(i + 1, len(hs)) if not _same_harmony(hs[j], chord)), None
            )
            if change is None:
                continue
            for k, p in enumerate(ps[i]):
                if p is None or p.pitch_name != seventh or k in ctx.nonchord[i]:
                    continue
                nxt = ps[change][k]
                if nxt is None or nxt == p:
                    continue  # a rest, or a common tone held into the next harmony
                n += 1
                if (nxt - p).steps != -1:
                    msg = f"seventh {p} moves to {nxt} instead of down by step"
                    found.append(self._violation(ctx.verticalities[i].offset, (k,), msg))
        return self._result(n, found)


def _same_harmony(a: Chord | None, b: Chord) -> bool:
    return a is not None and a.root == b.root and a.quality == b.quality


@dataclass(frozen=True)
class CompleteChord(Rule):
    """Every full sonority on a beat sounds at least three different pitch names.

    A triad may omit its fifth (three roots and a third), but four voices sounding only
    two pitch names of a recognized chord (a bare third) count against it. Sonorities that
    are not recognized chords, such as an open fifth with no third, are skipped here and
    flagged by :class:`Harmony` instead. Non-chord tones count as names. The final chord
    is exempt.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E5q C5q^") | Voice("C5q G4q^") | Voice("E4q E4q^") | Voice("C3q C3q^"))
    >>> [v.message for v in CompleteChord()(s)]
    ['only 2 pitch names: C E']
    """

    name = "complete-chord"
    description = "Sonorities on the beat have at least three pitch names."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        last = ctx.last_full
        for i, row in enumerate(ctx.pitches):
            if not ctx.full[i] or not ctx.on_beat[i] or i == last or ctx.harmonies[i] is None:
                continue
            n += 1
            names = {p.pitch_name for p in row if p is not None}
            if len(names) < 3:
                listed = " ".join(sorted(str(x) for x in names))
                msg = f"only {len(names)} pitch names: {listed}"
                found.append(self._violation(ctx.verticalities[i].offset, (), msg))
        return self._result(n, found)


@dataclass(frozen=True)
class SixFour(Rule):
    """Second-inversion triads are cadential, pedal or passing.

    Only six-fours on a beat are checked (off the beat they are passing formations). A
    cadential six-four keeps its bass (in any octave) into a major triad or dominant
    seventh on that bass; a pedal six-four has the same bass before and after; a passing
    six-four has a bass that steps through it in one direction. A six-four that no
    other harmony follows cannot be judged and is not counted.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> cadential = Score(Voice("E5q D5q C5h^") | Voice("C5q B4q G4h^")
    ...                   | Voice("G4q G4q E4h^") | Voice("G3q G3q C3h^"), key="C major")
    >>> len(SixFour()(cadential))
    0
    >>> leapt = Score(Voice("A4q C5q B4h^") | Voice("F4q E4q D4h^")
    ...               | Voice("C4q G3q G3h^") | Voice("F3q G2q B2h^"), key="C major")
    >>> [v.message for v in SixFour()(leapt)]
    ['unprepared six-four (C major)']
    """

    name = "six-four"
    description = "Six-four chords are cadential, pedal or passing."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        ps, hs, bass = ctx.pitches, ctx.harmonies, len(ctx.voices) - 1
        for i, chord in enumerate(hs):
            if chord is None or chord.quality not in _TRIADS or not ctx.full[i]:
                continue
            raw = ctx.chords[i]
            if raw is None or raw.quality is None or raw.inversion != 2:
                continue
            if not ctx.on_beat[i] or (i > 0 and _same_harmony(hs[i - 1], chord)):
                continue
            b = ps[i][bass]
            before = ps[i - 1][bass] if i > 0 else None
            j = next((j for j in range(i + 1, len(hs)) if not _same_harmony(hs[j], chord)), None)
            after = ps[j][bass] if j is not None else None
            if b is None or after is None or j is None:
                continue  # nothing follows, so the resolution cannot be judged
            n += 1
            nxt = hs[j]
            cadential = (
                after.pitch_name == b.pitch_name
                and nxt is not None
                and nxt.root == b.pitch_name
                and nxt.quality in _DOMINANT_QUALITIES
            )
            pedal = before is not None and before.pitch_name == b.pitch_name == after.pitch_name
            passing = (
                before is not None
                and abs((b - before).steps) == 1
                and (after - b).steps == (b - before).steps
            )
            if not (cadential or pedal or passing):
                msg = f"unprepared six-four ({_name(ctx, i)})"
                found.append(self._violation(ctx.verticalities[i].offset, (bass,), msg))
        return self._result(n, found)


# ---------------------------------------------------------------- form
@dataclass(frozen=True)
class OpeningChord(Rule):
    """The first full sonority is the tonic triad.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("D5q") | Voice("G4q") | Voice("B3q") | Voice("G2q"), key="C major")
    >>> [v.message for v in OpeningChord()(s)]
    ['opens on G major, not the tonic']
    """

    name = "opening-chord"
    description = "The piece opens on the tonic triad."

    @override
    def check(self, ctx: Context) -> RuleResult:
        first = next((i for i, f in enumerate(ctx.full) if f), None)
        if first is None:
            return self._result(0, ())
        if ctx.functions[first] is HarmonicFunction.TONIC:
            return self._result(1, ())
        msg = f"opens on {_name(ctx, first)}, not the tonic"
        return self._result(1, [self._violation(ctx.verticalities[first].offset, (), msg)])


@dataclass(frozen=True)
class FinalCadence(Rule):
    """The piece ends on a root-position tonic triad, approached from the dominant.

    Two opportunities: the final chord, and the chord before it (a dominant, or the
    subdominant on scale degree 4 for a plagal cadence; ii–I does not count).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("D5q C5q") | Voice("G4q G4q") | Voice("B3q E4q") | Voice("G2q C3q"),
    ...           key="C major")
    >>> FinalCadence()(s).score
    1.0
    >>> s = Score(Voice("D5q C5q") | Voice("G4q G4q") | Voice("B3q E4q") | Voice("G2q E3q"),
    ...           key="C major")
    >>> [v.message for v in FinalCadence()(s)]
    ['ends on C major in inversion 1, not a root-position tonic']
    """

    name = "final-cadence"
    description = "The piece ends with V–I (or IV–I) on a root-position tonic."

    @override
    def check(self, ctx: Context) -> RuleResult:
        last = ctx.last_full
        if last is None:
            return self._result(0, ())
        found = []
        chord = ctx.harmonies[last] or ctx.chords[last]
        assert chord is not None
        off = ctx.verticalities[last].offset
        if ctx.functions[last] is not HarmonicFunction.TONIC or chord.inversion != 0:
            inv = "" if chord.inversion in (0, None) else f" in inversion {chord.inversion}"
            msg = f"ends on {_name(ctx, last)}{inv}, not a root-position tonic"
            found.append(self._violation(off, (), msg))
        before = next(
            (
                i
                for i in range(last - 1, -1, -1)
                if ctx.full[i] and _differs(ctx.harmonies[i], chord)
            ),
            None,
        )
        if before is None:
            return self._result(1, found)
        if not (ctx.functions[before] is HarmonicFunction.DOMINANT or _plagal(ctx, before)):
            msg = f"the final chord is approached from {_name(ctx, before)}"
            found.append(self._violation(ctx.verticalities[before].offset, (), msg))
        return self._result(2, found)


def _plagal(ctx: Context, i: int) -> bool:
    """Whether the harmony at ``i`` is a subdominant chord on scale degree 4 (IV or iv)."""
    chord = ctx.harmonies[i]
    if chord is None or chord.root is None:
        return False
    if ctx.functions[i] is not HarmonicFunction.SUBDOMINANT:
        return False
    return ctx.keys[i].degree_of(chord.root).number == 4


def _phrase_ends(ctx: Context) -> list[int]:
    """Return the indices of the interior phrase endings: full fermatas before the end.

    The last full verticality and the melody's last note belong to
    :class:`FinalCadence`, even when the lower voices move on under a final fermata.
    """
    attacks = [j for j, v in enumerate(ctx.verticalities) if v.attacks and v.attacks[0]]
    final = attacks[-1] if attacks else None  # the melody's last note
    return [i for i in ctx.fermatas if i not in (ctx.last_full, final) and ctx.full[i]]


@dataclass(frozen=True)
class PhraseEnding(Rule):
    """Each phrase (a fermata before the last) ends on a root-position major or minor triad.

    The melody's last fermata belongs to :class:`FinalCadence`, even when the lower
    voices move on under it.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("D5h^ C5h^") | Voice("B4h G4h") | Voice("G3h E4h") | Voice("G2h C3h"))
    >>> PhraseEnding()(s).score
    1.0
    """

    name = "phrase-ending"
    description = "Phrases end on root-position triads."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for i in _phrase_ends(ctx):
            n += 1
            chord = ctx.chords[i]
            assert chord is not None
            if chord.quality not in _TRIADS or chord.inversion != 0:
                msg = f"phrase ends on {_name(ctx, i)}"
                found.append(self._violation(ctx.verticalities[i].offset, (), msg))
        return self._result(n, found)


_LEADING_TONE_CHORDS = frozenset(
    {
        ChordQuality.DIMINISHED,
        ChordQuality.DIMINISHED_SEVENTH,
        ChordQuality.HALF_DIMINISHED_SEVENTH,
    }
)


@dataclass(frozen=True)
class PhraseCadence(Rule):
    """Each phrase (a fermata before the last) ends with a cadence, in whatever key.

    The chord before the phrase's last harmony must lead to it as a cadence does, judged
    by root motion alone so that cadences in passing keys count: the root falls a fifth
    (V–I, authentic), a leading-tone chord rises a semitone (vii°–I), the root rises a
    fifth (IV–I plagal, or I–V half), or the root rises a whole step to a major chord
    (IV–V half), or a major or dominant-seventh chord moves up a step to vi or VI
    (deceptive). Half cadences approached from vi fail.

    The melody's last fermata belongs to :class:`FinalCadence`, even when the lower
    voices move on under it. Part of :func:`chorale_rules` unless
    ``interior_cadences=False``.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E5q D5h^ C5h") | Voice("G4q G4h B4h") | Voice("C4q B3h G4h")
    ...           | Voice("C3q G2h E3h"), key="C major")
    >>> PhraseCadence()(s).score
    1.0
    >>> s = Score(Voice("B4q G4h^ C5h") | Voice("G4q E4h G4h") | Voice("E4q C4h E4h")
    ...           | Voice("E3q C3h C3h"), key="C major")
    >>> [v.message for v in PhraseCadence()(s)]
    ['phrase cadence approached from E minor (root falls a major third to C major)']
    """

    name = "phrase-cadence"
    description = "Phrases end with a cadence (by root motion, in any key)."

    @override
    def check(self, ctx: Context) -> RuleResult:
        n, found = 0, []
        for i in _phrase_ends(ctx):
            end = ctx.harmonies[i] or ctx.chords[i]
            if end is None or end.root is None:
                continue  # PhraseEnding reports unrecognized phrase endings
            before = next(
                (
                    j
                    for j in range(i - 1, -1, -1)
                    if ctx.full[j]
                    and ctx.harmonies[j] is not None
                    and _differs(ctx.harmonies[j], end)
                ),
                None,
            )
            if before is None:
                continue
            n += 1
            prev = ctx.harmonies[before]
            assert prev is not None
            if not _cadential(prev, end):
                msg = _motion(ctx, before, i, prev, end)
                found.append(self._violation(ctx.verticalities[before].offset, (), msg))
        return self._result(n, found)


def _cadential(prev: Chord, end: Chord) -> bool:
    if prev.root is None or end.root is None:
        return False
    d = (end.root.pitch_class.value - prev.root.pitch_class.value) % 12
    if d in (5, 7):  # falling fifth (authentic), rising fifth (plagal or I-V)
        return True
    if d == 1 and prev.quality in _LEADING_TONE_CHORDS:
        return True
    if d == 2 and end.quality is ChordQuality.MAJOR:  # IV-V half
        return True
    # Deceptive: a major or dominant chord to the chord a step above, V-vi or V-VI.
    return prev.quality in _DOMINANT_QUALITIES and (
        (d == 2 and end.quality is ChordQuality.MINOR)
        or (d == 1 and end.quality is ChordQuality.MAJOR)
    )


def _motion(ctx: Context, before: int, at: int, prev: Chord, end: Chord) -> str:
    assert prev.root is not None
    assert end.root is not None
    d = (end.root.pitch_class.value - prev.root.pitch_class.value) % 12
    to = _name(ctx, at)
    if d == 0:
        how = f"same root as {to}"
    elif d <= 6:
        how = f"root rises {_STEPS[d]} to {to}"
    else:
        how = f"root falls {_STEPS[12 - d]} to {to}"
    return f"phrase cadence approached from {_name(ctx, before)} ({how})"


def _differs(a: Chord | None, b: Chord) -> bool:
    if a is None:
        return True
    return (a.root, a.quality) != (b.root, b.quality) or a.root is None


def _name(ctx: Context, i: int) -> str:
    chord = ctx.harmonies[i] or ctx.chords[i]
    if chord is None or chord.root is None or chord.quality is None:
        return "an unrecognized sonority"
    return f"{chord.root} {chord.quality.value.replace('-', ' ')}"


def chorale_rules(
    aggregate: str = "ratio",
    *,
    interior_cadences: bool = True,
    empty: float = 1.0,
    **weights: float,
) -> RuleSet:
    """Return the default chorale rule set, all rules weighted 1 unless given.

    Parameters
    ----------
    aggregate : {"ratio", "penalty", "sum"}, default "ratio"
        How rules combine (see :class:`RuleSet`).
    interior_cadences : bool, default True
        Include :class:`PhraseCadence` (cadential root motion at every interior phrase
        ending). False gives the eighteen rules of the M3 and M4 experiments.
    empty : float, default 1.0
        The score of a rule that had nothing to check (see :class:`RuleSet`). ``empty``
        is therefore not a rule weight.
    **weights : float
        Weights by rule name with ``-`` written as ``_`` (``parallel_perfects=3``).

    Returns
    -------
    RuleSet
        Nineteen rules: range, leap size, augmented leaps, leap recovery, crossing,
        overlap, spacing, parallel and hidden perfects, harmony, complete chords, six-four
        chords, leading-tone doubling and resolution, seventh resolution, opening chord,
        final cadence, phrase endings and phrase cadences (eighteen without the last).

    Raises
    ------
    KeyError
        If a weight names no rule.
    ValueError
        If ``empty`` is outside ``[0, 1]``.

    Examples
    --------
    >>> rules = chorale_rules(parallel_perfects=3)
    >>> len(rules), rules.weights[rules.rules.index(ParallelPerfects())]
    (19, 3.0)
    >>> len(chorale_rules(interior_cadences=False))
    18
    >>> chorale_rules(empty=0.0).empty
    0.0
    """
    rules: list[Rule] = [
        VoiceRanges(),
        LeapSize(),
        AugmentedLeap(),
        LeapRecovery(),
        VoiceCrossing(),
        VoiceOverlap(),
        Spacing(),
        ParallelPerfects(),
        HiddenPerfects(),
        Harmony(),
        CompleteChord(),
        SixFour(),
        LeadingToneDoubling(),
        LeadingToneResolution(),
        SeventhResolution(),
        OpeningChord(),
        FinalCadence(),
        PhraseEnding(),
    ]
    if interior_cadences:
        rules.append(PhraseCadence())
    names = {r.name.replace("-", "_") for r in rules}
    unknown = set(weights) - names
    if unknown:
        raise KeyError(", ".join(sorted(unknown)))
    return RuleSet(
        [(r, weights.get(r.name.replace("-", "_"), 1.0)) for r in rules],
        aggregate=aggregate,
        empty=empty,
    )
