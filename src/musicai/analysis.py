"""Score-level Roman-numeral analysis: one label per harmony, with cadences at fermatas.

:func:`analyze` reads a score's harmonies (the chord of each verticality once non-chord
tones are set aside, see :attr:`~musicai.fitness.Context.harmonies`), names each one in the
key in force with secondary functions (:meth:`~musicai.theory.RomanNumeral.analyze`), merges
verticalities that keep the same label into one :class:`Harmony`, and classifies the
cadence that ends each phrase (a fermata) by the root motion into it.

Examples
--------
>>> from musicai.io import load_chorale
>>> labels = analyze(load_chorale("bach/bwv269"))      # doctest: +SKIP
>>> labels[0].numeral, labels[0].key                   # doctest: +SKIP
(RomanNumeral('I'), Key('G major'))
"""

from __future__ import annotations

from dataclasses import dataclass

from musicai.fitness.context import Context
from musicai.score import Score
from musicai.theory import Cadence, Key, Offset, RomanNumeral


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


def analyze(score: Score) -> tuple[Harmony, ...]:
    """Label each harmony of a score in Roman numerals, with secondary functions and cadences.

    Parameters
    ----------
    score : Score
        The score. Its key signature gives the key at each verticality (C major if none).

    Returns
    -------
    tuple of Harmony
        In time order. Consecutive verticalities with the same label and key are merged.
    """
    ctx = Context(score)
    runs: list[Harmony] = []
    for v, chord, key, fermata in zip(
        ctx.verticalities, ctx.harmonies, ctx.keys, _fermata_flags(ctx), strict=True
    ):
        numeral = None if chord is None else RomanNumeral.analyze(chord, key, secondary=True)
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
        found = [] if chord is None else RomanNumeral.candidates(chord, key)
        alternatives = tuple(found[1:]) if numeral is not None and found else ()
        runs.append(Harmony(v.offset, numeral, key, alternatives, fermata))
    return _with_cadences(runs)


def _fermata_flags(ctx: Context) -> list[bool]:
    marked = set(ctx.fermatas)
    return [i in marked for i in range(len(ctx.verticalities))]


def _with_cadences(runs: list[Harmony]) -> tuple[Harmony, ...]:
    out: list[Harmony] = []
    for k, h in enumerate(runs):
        cadence = None
        if h.fermata and k > 0:
            cadence = _cadence(runs[k - 1].numeral, h.numeral)
        out.append(Harmony(h.offset, h.numeral, h.key, h.alternatives, h.fermata, cadence))
    return tuple(out)
