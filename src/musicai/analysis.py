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

from musicai._analysis.chordfinding import find_chords
from musicai._analysis.keyfinding import CHANGE_COST, find_keys
from musicai.fitness.context import Context
from musicai.score import Score
from musicai.theory import Cadence, Chord, Key, Offset, RomanNumeral

__all__ = ["Harmony", "analyze", "local_keys"]


@dataclass(frozen=True)
class Harmony:
    """A run of verticalities that share one Roman-numeral label.

    Parameters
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

    Examples
    --------
    >>> from musicai.examples import chorale
    >>> first = analyze(chorale("bwv269"))[0]
    >>> first.numeral, first.key, first.fermata
    (RomanNumeral('I'), Key('G major'), False)
    >>> str(first)
    '@0 G major: I'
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
    """Return the cadence two labels form, judged by root motion.

    The degrees are those of the key itself, so a label with a secondary target (``V/vi``)
    never counts as the key's own V, IV, I or vi. A half cadence needs only its final V, so
    ``V/V`` to ``V`` is one.
    """
    if prev is None or final is None or prev.degree.alter != 0 or final.degree.alter != 0:
        return None
    if final.secondary is not None:
        return None
    motion = (prev.degree.number, final.degree.number) if prev.secondary is None else None
    if motion == (5, 1):
        root_position = prev.inversion == 0 and final.inversion == 0
        return Cadence.PERFECT_AUTHENTIC if root_position else Cadence.IMPERFECT_AUTHENTIC
    if motion == (4, 1):
        return Cadence.PLAGAL
    if motion == (5, 6):
        return Cadence.DECEPTIVE
    return Cadence.HALF if final.degree.number == 5 else None


def _checked_cost(change_cost: float) -> float:
    """Return ``change_cost`` if it is a finite number that is not negative."""
    if isinstance(change_cost, bool) or not isinstance(change_cost, (int, float)):
        raise TypeError(f"change_cost must be a number, got {change_cost!r}")
    if not 0 <= change_cost < float("inf"):  # false for NaN too
        raise ValueError(f"change_cost must be finite and not negative, got {change_cost!r}")
    return change_cost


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

    Raises
    ------
    ValueError
        If ``change_cost`` is negative, infinite or NaN.

    Examples
    --------
    >>> from musicai.examples import chorale
    >>> keys = local_keys(chorale("bwv269"))
    >>> len(keys), keys[0]
    (80, Key('G major'))
    """
    return find_keys(Context(score), _checked_cost(change_cost))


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
        Only this reading finds augmented sixths (see Notes).

    Returns
    -------
    tuple of Harmony
        In time order. Consecutive verticalities with the same label and key are merged. A
        verticality with no chord reading continues the previous harmony, so ``numeral`` is
        ``None`` only before the first reading or for a chord with no name in the key.

    Raises
    ------
    ValueError
        If ``modulate`` is true and ``change_cost`` is negative, infinite or NaN.

    Notes
    -----
    An augmented sixth is labeled ``It6``, ``Fr43`` or ``Ger65`` when it is written as one
    (the raised fourth degree above the lowered sixth in the bass) and the next harmony
    stands on the dominant: the dominant itself or a cadential six-four. Its numeral has no
    quality and its chord no root. The same sound spelled with a minor seventh, or one that
    does not resolve this way, keeps its reading as a seventh chord.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> upper, lower = Voice("F#5q G5q"), Voice("C5q B4q")
    >>> sixth = Score(upper | lower | Voice("Ab3q G3q"), key="C major")
    >>> [str(label.numeral) for label in analyze(sixth, modulate=False)]
    ['It6', 'V']

    >>> from musicai.examples import chorale
    >>> labels = analyze(chorale("bwv269"))
    >>> [str(label.numeral) for label in labels[:6]]
    ['I', 'IV6', 'vi', 'V6', 'I', 'V']
    >>> [label.cadence.value for label in labels if label.cadence][:2]
    ['HC', 'PAC']
    """
    ctx = Context(score)
    keys = find_keys(ctx, _checked_cost(change_cost)) if modulate else ctx.keys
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
        # ``numeral`` is not always the first candidate (a Picardy third reads as I, with
        # V/iv first among the candidates), so drop it by value, not by position.
        alternatives = () if numeral is None else tuple(c for c in found if c != numeral)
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
