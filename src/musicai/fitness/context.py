"""The analysis of a score that rules share, computed once per evaluation."""

from __future__ import annotations

import enum
import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

from musicai.score.events import Event, Note
from musicai.score.score import Score
from musicai.score.verticality import Verticality
from musicai.score.voice import Voice
from musicai.theory.chord import Chord, ChordQuality
from musicai.theory.duration import Offset
from musicai.theory.interval import Interval
from musicai.theory.key import Key
from musicai.theory.pitch import Pitch, PitchName

__all__ = ["Context", "HarmonicFunction", "MelodicMotion"]

_M7 = Interval("M7")
_DOMINANT = frozenset({ChordQuality.MAJOR, ChordQuality.DOMINANT_SEVENTH})
_LEADING = frozenset(
    {
        ChordQuality.DIMINISHED,
        ChordQuality.DIMINISHED_SEVENTH,
        ChordQuality.HALF_DIMINISHED_SEVENTH,
    }
)
_TONIC = frozenset({ChordQuality.MAJOR, ChordQuality.MINOR})


def top_pitch(event: Event) -> Pitch | None:
    """Return the pitch an event contributes to its voice's melody.

    A note gives its pitch, a chord event its highest pitch and a rest ``None``. Every
    rule and viewpoint that reads a melody through chord events uses this one convention.
    """
    ps = event.pitches
    return max(ps, key=lambda p: p.semitones) if ps else None


class HarmonicFunction(enum.Enum):
    """Coarse harmonic function of a sonority in a key.

    Examples
    --------
    >>> HarmonicFunction.DOMINANT.value
    'dominant'
    """

    TONIC = "tonic"
    DOMINANT = "dominant"
    SUBDOMINANT = "subdominant"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class MelodicMotion:
    """Two consecutive notes in one voice (a rest in between breaks the melody).

    Parameters
    ----------
    voice : int
        The voice index (0 is the top voice).
    index : int
        Position of the motion in the voice's list of motions.
    offset : Offset
        Onset of the second note.
    first, second : Note
        The two notes.
    interval : Interval
        ``second.pitch - first.pitch`` (descending intervals are negative).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> m = Context(Score([Voice("C4q A4q")])).motions[0][0]
    >>> m.interval, m.is_leap, m.offset
    (Interval('M6'), True, Offset(1, 4))
    """

    voice: int
    index: int
    offset: Offset
    first: Note
    second: Note
    interval: Interval

    @property
    def is_step(self) -> bool:
        """Whether the motion is a second (up or down)."""
        return abs(self.interval.steps) == 1

    @property
    def is_leap(self) -> bool:
        """Whether the motion is a third or larger."""
        return abs(self.interval.steps) >= 2


class Context:
    """Everything the rules read about one score, computed lazily and cached.

    Rules take a context rather than a score so that a rule set analyzes each score
    once: the verticalities, their chords and functions, and each voice's melodic motions.

    Parameters
    ----------
    score : Score
        The score to analyze. Voices are taken top to bottom across parts (see
        :attr:`~musicai.score.Score.voices`).

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E5h D5h C5w") | Voice("C5h B4h G4w") | Voice("G4h G4h E4w")
    ...           | Voice("C3h G2h C3w"), key="C major")
    >>> ctx = Context(s)
    >>> len(ctx.verticalities), [f.value for f in ctx.functions]
    (3, ['tonic', 'dominant', 'tonic'])
    >>> ctx.motions[0][0].interval
    Interval('-M2')
    """

    def __init__(self, score: Score) -> None:
        self.score = score
        self.voices: tuple[Voice, ...] = score.voices
        self.default_key: Key = score.key if score.key is not None else Key("C major")

    @cached_property
    def verticalities(self) -> tuple[Verticality, ...]:
        """The score's verticalities (see :meth:`~musicai.score.Score.verticalities`)."""
        return self.score.verticalities()

    @cached_property
    def keys(self) -> tuple[Key, ...]:
        """The key in force at each verticality (C major when the score has none)."""
        return tuple(v.key or self.default_key for v in self.verticalities)

    @cached_property
    def pitches(self) -> tuple[tuple[Pitch | None, ...], ...]:
        """One sounding pitch per voice at each verticality (the top of a chord event)."""
        out = []
        for v in self.verticalities:
            row: list[Pitch | None] = []
            for e in v.events:
                ps = () if e is None else e.pitches
                row.append(max(ps, key=lambda p: p.semitones) if ps else None)
            out.append(tuple(row))
        return tuple(out)

    @cached_property
    def full(self) -> tuple[bool, ...]:
        """Whether every voice sounds at each verticality."""
        return tuple(all(p is not None for p in row) for row in self.pitches)

    @cached_property
    def on_beat(self) -> tuple[bool, ...]:
        """Whether each verticality starts on a beat of its bar."""
        mm = self.score.meter_map
        out = []
        for v in self.verticalities:
            bar, pos = mm.locate(v.offset)
            out.append(mm.meter_at(bar).is_beat(pos))
        return tuple(out)

    @cached_property
    def chords(self) -> tuple[Chord | None, ...]:
        """The chord of each verticality (``None`` when nothing sounds)."""
        out: list[Chord | None] = []
        for row in self.pitches:
            ps = [p for p in row if p is not None]
            out.append(Chord(ps) if ps else None)
        return tuple(out)

    def next_attack(self, i: int, voice: int) -> Pitch | None:
        """Return the pitch of the next note ``voice`` attacks after verticality ``i``.

        Parameters
        ----------
        i : int
            A verticality index.
        voice : int
            A voice index.

        Returns
        -------
        Pitch or None
            ``None`` if the voice attacks nothing later (or attacks a rest).

        Examples
        --------
        >>> from musicai.score import Voice
        >>> ctx = Context(Score(Voice("C5q D5q E5h") | Voice("A4h G4h")))
        >>> ctx.next_attack(0, 1)
        Pitch('G4')
        """
        for j in range(i + 1, len(self.verticalities)):
            if self.verticalities[j].attacks[voice]:
                return self.pitches[j][voice]
        return None

    def _nonchord_candidates(self, i: int) -> list[int]:
        """Voices at verticality ``i`` that could be non-chord tones, by their approach and exit."""
        if i == 0:
            return []
        out = []
        att = self.verticalities[i].attacks
        beat = self.on_beat[i]
        for k, p in enumerate(self.pitches[i]):
            p0 = self.pitches[i - 1][k]
            p1 = self.next_attack(i, k)
            if p is None or p0 is None or p1 is None:
                continue
            into, out_of = (p - p0).steps, (p1 - p).steps
            passing = att[k] and abs(into) == 1 and abs(out_of) == 1
            suspension = beat and p0 == p and out_of == -1
            anticipation = att[k] and not beat and abs(into) == 1 and p1 == p
            if passing or suspension or anticipation:
                out.append(k)
        return out

    @cached_property
    def _reductions(self) -> tuple[tuple[Chord | None, tuple[int, ...]], ...]:
        out: list[tuple[Chord | None, tuple[int, ...]]] = []
        for i, chord in enumerate(self.chords):
            if chord is None or chord.quality is not None:
                out.append((chord, ()))
                continue
            out.append(self._reduce(i))
        return tuple(out)

    def _reduce(self, i: int) -> tuple[Chord | None, tuple[int, ...]]:
        row = self.pitches[i]
        sounding = [k for k, p in enumerate(row) if p is not None]
        cands = self._nonchord_candidates(i)
        around = [
            c
            for j in (i - 1, i + 1)
            if 0 <= j < len(self.chords)
            and (c := self.chords[j]) is not None
            and c.quality is not None
        ]
        for size in range(len(cands) + 1):
            for drop in itertools.combinations(cands, size):
                keep = [p for k in sounding if k not in drop and (p := row[k]) is not None]
                if len(keep) < 2:
                    continue
                c = Chord(keep)
                if c.quality is not None:
                    return c, drop
                names = set(c.pitch_names)
                for other in around:
                    if names <= set(other.pitch_names):
                        return other, drop
        return None, ()

    @cached_property
    def harmonies(self) -> tuple[Chord | None, ...]:
        """The chord of each verticality once non-chord tones are set aside.

        A sonority that is already a triad or seventh is its own harmony. Otherwise the
        smallest set of voices that are passing or neighbor tones (approached and left by
        step), suspensions (on a beat, held or repeated, then falling by step) or
        anticipations (off the beat, approached by step, then repeated) is removed, if what
        is left is a recognized chord or part of the chord just before or after (an
        embellished or incomplete
        chord). ``None`` means no such reading exists: a dissonant sonority whose extra
        voices do not move like non-chord tones (in the ten bundled chorales, 21 of their
        verticalities, in 7 chorales). Check for ``None`` before using an entry;
        :meth:`~musicai.theory.RomanNumeral.analyze` returns ``None`` for it.
        """
        return tuple(c for c, _ in self._reductions)

    @cached_property
    def nonchord(self) -> tuple[tuple[int, ...], ...]:
        """The voices set aside as non-chord tones at each verticality (see :attr:`harmonies`)."""
        return tuple(d for _, d in self._reductions)

    @cached_property
    def functions(self) -> tuple[HarmonicFunction, ...]:
        """A coarse harmonic function per verticality, from :attr:`harmonies`.

        Tonic is a major or minor triad on degree 1, dominant a major triad or dominant
        seventh on degree 5 or a diminished chord on the leading tone, subdominant a triad
        or seventh on degree 2 or 4. Everything else, including unidentified sonorities, is
        :attr:`HarmonicFunction.OTHER`.
        """
        out = []
        for chord, key in zip(self.harmonies, self.keys, strict=True):
            out.append(_function(chord, key))
        return tuple(out)

    @cached_property
    def melodies(self) -> tuple[tuple[tuple[tuple[Offset, Pitch], ...], ...], ...]:
        """Each voice's melody as runs of ``(offset, pitch)``, split at rests.

        A chord event counts as its highest pitch. A voice of rests has no runs.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> ctx = Context(Score([Voice("C4q <C4 E4>q rq G4q")]))
        >>> [[str(p) for _, p in run] for run in ctx.melodies[0]]
        [['C4', 'E4'], ['G4']]
        """
        out = []
        for voice in self.voices:
            runs: list[list[tuple[Offset, Pitch]]] = [[]]
            for off, e in voice.timed():
                p = top_pitch(e)
                if p is not None:
                    runs[-1].append((off, p))
                elif runs[-1]:
                    runs.append([])
            out.append(tuple(tuple(r) for r in runs if r))
        return tuple(out)

    @cached_property
    def motions(self) -> tuple[tuple[MelodicMotion, ...], ...]:
        """Each voice's melodic motions between single notes, in time order.

        A rest or a chord event breaks the melody here. Rules that read a line through
        chord events use :attr:`melodies`.
        """
        out = []
        for k, voice in enumerate(self.voices):
            ms: list[MelodicMotion] = []
            prev: Note | None = None
            for off, e in voice.timed():
                if isinstance(e, Note):
                    if prev is not None:
                        ms.append(MelodicMotion(k, len(ms), off, prev, e, e.pitch - prev.pitch))
                    prev = e
                else:
                    prev = None
            out.append(tuple(ms))
        return tuple(out)

    @cached_property
    def fermatas(self) -> tuple[int, ...]:
        """Indices of the verticalities where the top voice attacks a note with a fermata."""
        out = []
        for i, v in enumerate(self.verticalities):
            e = v.events[0] if v.events else None
            if e is not None and v.attacks[0] and getattr(e, "fermata", False):
                out.append(i)
        return tuple(out)

    @cached_property
    def last_full(self) -> int | None:
        """Index of the last verticality where every voice sounds."""
        for i in range(len(self.verticalities) - 1, -1, -1):
            if self.full[i]:
                return i
        return None

    def leading_tone(self, i: int) -> PitchName:
        """Return the leading tone of the key in force at verticality ``i``.

        Parameters
        ----------
        i : int
            A verticality index.

        Returns
        -------
        PitchName
            A major seventh above the tonic (raised in minor keys).

        Examples
        --------
        >>> from musicai.score import Voice
        >>> Context(Score([Voice("A4w")], key="a minor")).leading_tone(0)
        PitchName('G#')
        """
        return self.keys[i].tonic + _M7

    def pairs(self, voices: Sequence[int] | None = None) -> list[tuple[int, int]]:
        """Return the pairs of voice indices ``(upper, lower)`` among ``voices``.

        Parameters
        ----------
        voices : sequence of int, optional
            The voices to pair (default all).

        Returns
        -------
        list of tuple of int
            Every pair, upper voice first.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> Context(Score(Voice("C5w") | Voice("E4w") | Voice("C3w"))).pairs()
        [(0, 1), (0, 2), (1, 2)]
        """
        vs = list(range(len(self.voices))) if voices is None else list(voices)
        return [(a, b) for i, a in enumerate(vs) for b in vs[i + 1 :]]


def _function(chord: Chord | None, key: Key) -> HarmonicFunction:  # noqa: PLR0911
    if chord is None or chord.root is None or chord.quality is None:
        return HarmonicFunction.OTHER
    root, quality = chord.root, chord.quality
    if root == key.tonic + _M7 and quality in _LEADING:
        return HarmonicFunction.DOMINANT
    degree = key.degree_of(root)
    if degree.alter != 0:
        return HarmonicFunction.OTHER
    if degree.number == 1 and quality in _TONIC:
        return HarmonicFunction.TONIC
    if degree.number == 5 and quality in _DOMINANT:
        return HarmonicFunction.DOMINANT
    if degree.number in (2, 4) and quality is not ChordQuality.AUGMENTED:
        return HarmonicFunction.SUBDOMINANT
    return HarmonicFunction.OTHER
