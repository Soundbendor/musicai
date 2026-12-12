"""Score-level Roman-numeral analysis: one label per harmony, with cadences at fermatas.

:func:`analyze` reads a score's harmonies (the chord of each verticality, judged with its
neighbors so that non-chord tones do not start new chords), names each one in the
local key (:func:`local_keys`) with secondary functions
(:meth:`~musicai.theory.RomanNumeral.analyze`), merges verticalities that keep the same label
into one :class:`Harmony`, and classifies
the cadence that ends each phrase (a fermata) by the root motion into it.

Examples
--------
>>> from musicai.io import load_chorale
>>> labels = analyze(load_chorale("bach/bwv269"))      # doctest: +SKIP
>>> labels[0].numeral, labels[0].key                   # doctest: +SKIP
(RomanNumeral('I'), Key('G major'))
"""

from __future__ import annotations

from dataclasses import dataclass

from musicai._chordfinding import find_chords
from musicai._keyfinding import CHANGE_COST, find_keys
from musicai.fitness.context import Context
from musicai.score import Score
from musicai.theory import Cadence, Chord, Key, Offset, RomanNumeral


@dataclass(frozen=True)
class Harmony:
    """A run of verticalities that share one Roman-numeral label.

    Attributes
    ----------
    offset : Offset
        Where the harmony starts.
    numeral : RomanNumeral or None
        The label, or ``None`` if no chord reading exists for it.
    key : Key
        The key in force.
    alternatives : tuple of RomanNumeral
        Other readings of a secondary chord, best first (empty for diatonic chords).
    fermata : bool
        Whether the top voice has a fermata on this harmony.
    cadence : Cadence or None
        The cadence that ends a phrase here (a fermata, with a recognized root motion).
    """

    offset: Offset
    numeral: RomanNumeral | None
    key: Key
    alternatives: tuple[RomanNumeral, ...] = ()
    fermata: bool = False
    cadence: Cadence | None = None

    def __str__(self) -> str:
        label = "?" if self.numeral is None else str(self.numeral)
        extra = f"  [{self.cadence.value}]" if self.cadence is not None else ""
        return f"{self.offset} {self.key}: {label}{extra}"


def _cadence(prev: RomanNumeral | None, final: RomanNumeral | None) -> Cadence | None:
    """Return the cadence two labels form, judged by root motion (see :class:`PhraseCadence`)."""
    if prev is None or final is None or prev.degree.alter != 0 or final.degree.alter != 0:
        return None
    if final.degree.number == 1 and prev.degree.number == 5:
        root_position = prev.inversion == 0 and final.inversion == 0
        return Cadence.PERFECT_AUTHENTIC if root_position else Cadence.IMPERFECT_AUTHENTIC
    if final.degree.number == 1 and prev.degree.number == 4:
        return Cadence.PLAGAL
    if final.degree.number == 6 and prev.degree.number == 5:
        return Cadence.DECEPTIVE
    if final.degree.number == 5:
        return Cadence.HALF
    return None


def local_keys(score: Score, *, change_cost: float = CHANGE_COST) -> tuple[Key, ...]:
    """Choose the local key at each verticality of a score.

    The keys are the most probable sequence of major and minor keys given the sounding
    pitches, the chords, the fermatas and the written key signature. The model was fitted
    to Bach chorales. On 21 held-out chorales it names the analyst's key 88% of the time
    (the key signature alone: 50%). Instrumental music is harder.

    Parameters
    ----------
    score : Score
        The score.
    change_cost : float, optional
        How reluctant the model is to change key. The default suits chorales. Larger values,
        around 48, suit piano and ensemble music with many notes per beat.

    Returns
    -------
    tuple of Key
        One key per verticality.
    """
    return find_keys(Context(score), change_cost)


def analyze(
    score: Score,
    *,
    modulate: bool = True,
    change_cost: float = CHANGE_COST,
    context: bool = True,
) -> tuple[Harmony, ...]:
    """Label each harmony of a score in Roman numerals, with secondary functions and cadences.

    Parameters
    ----------
    score : Score
        The score.
    modulate : bool, optional
        Find local keys (see :func:`local_keys`). With ``False``, the key at each
        verticality is the one the score's key signature gives (C major if none).
    change_cost : float, optional
        Passed to :func:`local_keys`.
    context : bool, optional
        Read each chord in the context of its neighbors, with weights fitted to Bach
        chorales (on 21 held-out chorales its chord matches the analyst's 93% of the time,
        against 81% without). With ``False``, use :attr:`~musicai.fitness.Context.harmonies`.

    Returns
    -------
    tuple of Harmony
        In time order. Consecutive verticalities with the same label and key are merged. A
        verticality with no chord reading continues the previous harmony, so ``numeral`` is
        ``None`` only before the first reading or for a chord with no name in the key.
    """
    ctx = Context(score)
    keys = find_keys(ctx, change_cost) if modulate else ctx.keys
    harmonies = find_chords(ctx, keys) if context else ctx.harmonies
    runs: list[Harmony] = []
    chords = []  # the chord behind each run
    read = None
    for v, chord, key, fermata in zip(
        ctx.verticalities, harmonies, keys, _fermata_flags(ctx), strict=True
    ):
        read = read if chord is None else chord
        numeral = None if read is None else RomanNumeral.analyze(read, key, secondary=True)
        if runs and runs[-1].numeral == numeral and runs[-1].key == key:
            last = runs[-1]
            runs[-1] = Harmony(
                last.offset,
                last.numeral,
                last.key,
                last.alternatives,
                last.fermata or fermata,
                last.cadence,
            )
            continue
        found = [] if read is None else RomanNumeral.candidates(read, key)
        alternatives = tuple(found[1:]) if numeral is not None and found else ()
        runs.append(Harmony(v.offset, numeral, key, alternatives, fermata))
        chords.append(read)
    return _with_cadences(runs, chords)


def _fermata_flags(ctx: Context) -> list[bool]:
    marked = set(ctx.fermatas)
    return [i in marked for i in range(len(ctx.verticalities))]


def _with_cadences(runs: list[Harmony], chords: list[Chord | None]) -> tuple[Harmony, ...]:
    out: list[Harmony] = []
    for k, h in enumerate(runs):
        cadence = None
        if h.fermata and k > 0:
            before = runs[k - 1].numeral
            if runs[k - 1].key != h.key and chords[k - 1] is not None:
                # Judge a cadence in the key it arrives in.
                before = RomanNumeral.analyze(chords[k - 1], h.key, secondary=True)
            cadence = _cadence(before, h.numeral)
        out.append(Harmony(h.offset, h.numeral, h.key, h.alternatives, h.fermata, cadence))
    return tuple(out)
