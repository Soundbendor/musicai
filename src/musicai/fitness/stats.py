"""Statistical fitness: n-gram models over musical viewpoints (milestone M4).

A :class:`Viewpoint` turns a score into sequences of symbols, each with where it happens:
scale degrees, melodic intervals, Roman numerals, voicings. The symbols are relative to the
local key, so a model trained on chorales in every key pools them. An :class:`NGramModel`
learns how likely each symbol is after the ones before it (interpolated Witten-Bell
smoothing, pure Python). A :class:`StyleModel` fits one model per viewpoint to a corpus and
calibrates, by cross-validation, how surprising an event must be before it counts as
unusual for the style.

The style model plugs into rule fitness: :meth:`StyleModel.rules` gives one
:class:`Likelihood` rule per viewpoint, whose opportunities are the viewpoint's events and
whose violations are the events more surprising than the corpus threshold. So a statistical
term is located and explainable like any other rule, and mixes with the chorale rules in a
:class:`~musicai.fitness.RuleSet`. :meth:`StyleModel.cross_entropy` gives the continuous
measure (mean bits per event) for multi-objective search and for comparing harmonizations.

This follows the multiple-viewpoint approach of Conklin and Witten (1995) in a small form:
one model per viewpoint, no linked viewpoints and no combination of predictions.

For example:

>>> from musicai.score import Score, Voice
>>> tune = Score([Voice("C4q D4q E4q C4q")], key="C major")
>>> [[t.symbol for t in seq] for seq in ScaleDegrees().sequences(Context(tune))]
[['1', '2', '3', '1']]
>>> model = NGramModel.fit([["1", "2", "3", "1"]] * 3, order=2)
>>> round(model.probability("2", ["1"]), 3)
0.812
"""

from __future__ import annotations

import abc
import itertools
import json
import math
import random
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from musicai.fitness.context import Context
from musicai.fitness.core import Rule, RuleResult, RuleSet, Violation
from musicai.score.score import Score
from musicai.theory.chord import RomanNumeral
from musicai.theory.duration import Offset
from musicai.theory.key import Key
from musicai.theory.pitch import Pitch

__all__ = [
    "Durations",
    "Likelihood",
    "MelodicIntervals",
    "NGramModel",
    "RomanNumerals",
    "ScaleDegrees",
    "StyleModel",
    "Token",
    "Viewpoint",
    "Voicings",
    "default_viewpoints",
]

#: The padding symbol before the first event of a sequence.
START = "<s>"
#: Symbol of a sonority with no Roman-numeral analysis.
UNKNOWN_CHORD = "?"


@dataclass(frozen=True, slots=True)
class Token:
    """One symbol of a viewpoint sequence, with where it happens.

    Parameters
    ----------
    symbol : str
        The viewpoint's value, such as ``"5"`` or ``"-M2"``.
    offset : Offset
        Where it happens.
    voices : tuple of int
        Which voices it describes (0 is the top voice).

    Examples
    --------
    >>> Token("V", Offset(1, 2), (0, 1, 2, 3)).symbol
    'V'
    """

    symbol: str
    offset: Offset
    voices: tuple[int, ...]


# ---------------------------------------------------------------------------- viewpoints


class Viewpoint(abc.ABC):
    """Base class of viewpoints: functions from a score to sequences of symbols.

    A viewpoint returns one or more sequences of :class:`Token`. A sequence is what an
    n-gram model reads in order (one voice's melody, or the progression of harmonies);
    breaks such as rests start a new sequence.

    Subclasses set :attr:`kind` and implement :meth:`sequences`. :attr:`label` names the
    viewpoint in reports and rule names.

    Examples
    --------
    A viewpoint of the top voice's register, in octaves:

    >>> from dataclasses import dataclass
    >>> from musicai.score import Score, Voice
    >>> @dataclass(frozen=True)
    ... class Octaves(Viewpoint):
    ...     kind = "octave"
    ...     def sequences(self, ctx):
    ...         notes = [(o, e) for o, e in ctx.voices[0].timed() if e.pitches]
    ...         return [tuple(Token(str(e.pitches[0].octave), o, (0,)) for o, e in notes)]
    >>> Octaves().symbols(Score([Voice("C4q C5q G4q")]))
    [('4', '5', '4')]
    """

    #: Identifier of the viewpoint type (used in saved models).
    kind: ClassVar[str] = "viewpoint"

    @property
    def label(self) -> str:
        """The name used in reports and rule names (defaults to :attr:`kind`)."""
        return self.kind

    @abc.abstractmethod
    def sequences(self, ctx: Context) -> list[tuple[Token, ...]]:
        """Return the score's symbol sequences.

        Parameters
        ----------
        ctx : Context
            The analyzed score.

        Returns
        -------
        list of tuple of Token
            The sequences, each in time order.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> s = Score([Voice("C4q D4q re E4q")], key="C major")
        >>> [len(seq) for seq in ScaleDegrees().sequences(Context(s))]
        [2, 1]
        """

    def symbols(self, score: Score | Context) -> list[tuple[str, ...]]:
        """Return the symbol sequences without their locations.

        Parameters
        ----------
        score : Score or Context
            The score.

        Returns
        -------
        list of tuple of str
            One tuple of symbols per sequence.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> MelodicIntervals().symbols(Score([Voice("C4q E4q D4q")]))
        [('M3', '-M2')]
        """
        ctx = score if isinstance(score, Context) else Context(score)
        return [tuple(t.symbol for t in seq) for seq in self.sequences(ctx)]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready description of the viewpoint.

        Returns
        -------
        dict
            The viewpoint's kind and settings, as read back by saved style models.

        Examples
        --------
        >>> RomanNumerals().to_dict()
        {'kind': 'roman-numeral'}
        >>> MelodicIntervals(voices=(-1,), name="bass-motion").to_dict()
        {'kind': 'melodic-interval', 'voices': [-1], 'name': 'bass-motion'}
        """
        return {"kind": self.kind}


def _key_at(ctx: Context, offset: Offset) -> Key:
    km = ctx.score.key_map
    return ctx.default_key if km is None else km.key_at(offset)


def _voice_indices(ctx: Context, voices: tuple[int, ...] | None) -> list[int]:
    """Return the voice indices a viewpoint reads; an index the score lacks raises."""
    n = len(ctx.voices)
    if voices is None:
        return list(range(n))
    missing = [v for v in voices if not -n <= v < n]
    if missing:
        msg = (
            f"voice index {missing[0]} is out of range for a score with {n} "
            f"voice{'s' if n != 1 else ''}"
        )
        raise ValueError(msg)
    return sorted({v % n for v in voices})


def _melodies(ctx: Context, k: int) -> tuple[tuple[tuple[Offset, Pitch], ...], ...]:
    """Return voice ``k``'s runs of pitched events (top pitch of a chord), split at rests."""
    return ctx.melodies[k]


@dataclass(frozen=True)
class _VoiceViewpoint(Viewpoint):
    """A viewpoint read voice by voice.

    Parameters
    ----------
    voices : tuple of int, optional
        Which voices to read (negative indices count from the bottom; ``(-1,)`` is the
        bass). All voices when not given, pooled into one model.
    name : str, optional
        A label to use instead of the default (``kind``, plus the voices when given).

    Notes
    -----
    An index the score does not have raises ``ValueError``, both when a model is
    fitted and when it scores. Indices are positions in the score at hand, not voice
    names: ``0`` is always the top voice and ``-1`` always the bottom one, so a
    viewpoint that uses only those (or all voices) reads a score with any number of
    voices, while ``voices=(3,)`` needs at least four.
    """

    voices: tuple[int, ...] | None = None
    name: str | None = None

    @property
    def label(self) -> str:
        """The name used in reports and rule names."""
        if self.name is not None:
            return self.name
        if self.voices is None:
            return self.kind
        return f"{self.kind}[{','.join(str(v) for v in self.voices)}]"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready description."""
        d: dict[str, Any] = {"kind": self.kind}
        if self.voices is not None:
            d["voices"] = list(self.voices)
        if self.name is not None:
            d["name"] = self.name
        return d


@dataclass(frozen=True)
class ScaleDegrees(_VoiceViewpoint):
    """Each note's scale degree in the local key, voice by voice.

    Degrees are written as in :class:`~musicai.theory.ScaleDegree`: ``"5"``, ``"#4"``,
    ``"#7"`` (the raised leading tone in minor). Rests split a voice into sequences.

    Parameters
    ----------
    voices : tuple of int, optional
        Which voices to read (negative indices count from the bottom). All voices when
        not given, pooled into one sequence set.
    name : str, optional
        A label to use instead of the default.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score([Voice("A4q G#4q A4h")], key="A minor")
    >>> ScaleDegrees().symbols(s)
    [('1', '#7', '1')]
    """

    kind: ClassVar[str] = "scale-degree"

    def sequences(self, ctx: Context) -> list[tuple[Token, ...]]:
        """Return each voice's scale degrees.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> s = Score(Voice("E5h D5h C5w") | Voice("C5h B4h G4w") | Voice("G4h G4h E4w")
        ...           | Voice("C3h G2h C3w"), key="C major")
        >>> ScaleDegrees(voices=(0,)).sequences(Context(s))[0][0]
        Token(symbol='3', offset=Offset(0, 1), voices=(0,))
        """
        out: list[tuple[Token, ...]] = []
        for k in _voice_indices(ctx, self.voices):
            out.extend(
                tuple(Token(str(_key_at(ctx, o).degree_of(p)), o, (k,)) for o, p in run)
                for run in _melodies(ctx, k)
            )
        return out


@dataclass(frozen=True)
class MelodicIntervals(_VoiceViewpoint):
    """The spelled interval between consecutive notes, voice by voice.

    Each token sits at the second note. ``MelodicIntervals(voices=(-1,),
    name="bass-motion")`` models the bass line on its own.

    Parameters
    ----------
    voices : tuple of int, optional
        Which voices to read (negative indices count from the bottom). All voices when
        not given, pooled into one sequence set.
    name : str, optional
        A label to use instead of the default.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("C5q B4q C5h") | Voice("C3q G2q C3h"))
    >>> MelodicIntervals().symbols(s)
    [('-m2', 'm2'), ('-P4', 'P4')]
    >>> MelodicIntervals(voices=(-1,), name="bass-motion").label
    'bass-motion'
    """

    kind: ClassVar[str] = "melodic-interval"

    def sequences(self, ctx: Context) -> list[tuple[Token, ...]]:
        """Return each voice's melodic intervals.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> s = Score(Voice("E5h D5h C5w") | Voice("C5h B4h G4w") | Voice("G4h G4h E4w")
        ...           | Voice("C3h G2h C3w"), key="C major")
        >>> MelodicIntervals(voices=(-1,)).sequences(Context(s))[0][0]
        Token(symbol='-P4', offset=Offset(1, 2), voices=(3,))
        """
        out: list[tuple[Token, ...]] = []
        for k in _voice_indices(ctx, self.voices):
            for run in _melodies(ctx, k):
                seq = tuple(
                    Token(str(p2 - p1), o2, (k,)) for (_, p1), (o2, p2) in itertools.pairwise(run)
                )
                if seq:
                    out.append(seq)
        return out


@dataclass(frozen=True)
class Durations(_VoiceViewpoint):
    """Each event's duration in whole notes, voice by voice (rests prefixed ``r``).

    Not in :func:`default_viewpoints`: a fixed-rhythm genome cannot change it.

    Parameters
    ----------
    voices : tuple of int, optional
        Which voices to read (negative indices count from the bottom). All voices when
        not given, pooled into one sequence set.
    name : str, optional
        A label to use instead of the default.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> Durations().symbols(Score([Voice("C4q. D4e re E4h")]))
    [('3/8', '1/8', 'r1/8', '1/2')]
    """

    kind: ClassVar[str] = "duration"

    def sequences(self, ctx: Context) -> list[tuple[Token, ...]]:
        """Return each voice's durations.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> s = Score(Voice("E5h D5h C5w") | Voice("C5h B4h G4w") | Voice("G4h G4h E4w")
        ...           | Voice("C3h G2h C3w"), key="C major")
        >>> Durations(voices=(0,)).sequences(Context(s))[0][-1]
        Token(symbol='1', offset=Offset(1, 1), voices=(0,))
        """
        out: list[tuple[Token, ...]] = []
        for k in _voice_indices(ctx, self.voices):
            seq = tuple(
                Token(("" if e.pitches else "r") + str(e.duration), o, (k,))
                for o, e in ctx.voices[k].timed()
            )
            if seq:
                out.append(seq)
        return out


@dataclass(frozen=True)
class RomanNumerals(Viewpoint):
    """The progression of harmonies as Roman numerals in the local key.

    Harmonies are the chords left after non-chord tones are set aside
    (:attr:`~musicai.fitness.Context.harmonies`). A harmony that continues over several
    verticalities is one token, at its first. A sonority with no analysis is ``"?"``.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E5h D5h C5w") | Voice("C5h B4h G4w") | Voice("G4h G4h E4w")
    ...           | Voice("C3h G2h C3w"), key="C major")
    >>> RomanNumerals().symbols(s)
    [('I', 'V', 'I')]
    """

    kind: ClassVar[str] = "roman-numeral"

    def sequences(self, ctx: Context) -> list[tuple[Token, ...]]:
        """Return the score's progression (one sequence).

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> s = Score(Voice("E5h D5h C5w") | Voice("C5h B4h G4w") | Voice("G4h G4h E4w")
        ...           | Voice("C3h G2h C3w"), key="C major")
        >>> RomanNumerals().sequences(Context(s))[0][0]
        Token(symbol='I', offset=Offset(0, 1), voices=(0, 1, 2, 3))
        """
        everyone = tuple(range(len(ctx.voices)))
        seq: list[Token] = []
        last: object = None
        for v, h, key in zip(ctx.verticalities, ctx.harmonies, ctx.keys, strict=True):
            rn = None if h is None else RomanNumeral.analyze(h, key)
            symbol = UNKNOWN_CHORD if rn is None else str(rn)
            # Merge a held harmony, but keep two chords that share a numeral in two keys.
            chord = (symbol, None if h is None else (h.root, h.quality))
            if chord != last:
                seq.append(Token(symbol, v.offset, everyone))
                last = chord
        return [tuple(seq)] if seq else []


@dataclass(frozen=True)
class Voicings(Viewpoint):
    """How each full sonority is voiced: every upper voice's interval above the bass.

    The symbol lists, top voice first, the generic size of each voice's simple interval
    above the bass (``1`` unison or octave doubling of the bass is written ``8``), so
    ``"3-8-5"`` is a root-position triad with the third on top. Only verticalities where
    every voice sounds count.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> s = Score(Voice("E5w") | Voice("C5w") | Voice("G4w") | Voice("C3w"))
    >>> Voicings().symbols(s)
    [('3-8-5',)]
    """

    kind: ClassVar[str] = "voicing"

    def sequences(self, ctx: Context) -> list[tuple[Token, ...]]:
        """Return the score's voicings (one sequence).

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> s = Score(Voice("E5h D5h C5w") | Voice("C5h B4h G4w") | Voice("G4h G4h E4w")
        ...           | Voice("C3h G2h C3w"), key="C major")
        >>> Voicings().sequences(Context(s))[0][-1]
        Token(symbol='8-5-3', offset=Offset(1, 1), voices=(0, 1, 2, 3))
        """
        everyone = tuple(range(len(ctx.voices)))
        seq: list[Token] = []
        for v, row, full in zip(ctx.verticalities, ctx.pitches, ctx.full, strict=True):
            if not full or len(row) < 2:
                continue
            bass = row[-1]
            if bass is None or any(p is None for p in row):
                continue
            sizes = []
            for p in row[:-1]:
                assert p is not None  # checked above
                n = abs((p - bass).simple.number)
                sizes.append(str(8 if n == 1 else n))
            seq.append(Token("-".join(sizes), v.offset, everyone))
        return [tuple(seq)] if seq else []


_VIEWPOINTS: dict[str, type[Viewpoint]] = {
    cls.kind: cls for cls in (ScaleDegrees, MelodicIntervals, Durations, RomanNumerals, Voicings)
}


def _viewpoint_from_dict(d: Mapping[str, Any]) -> Viewpoint:
    cls = _VIEWPOINTS.get(d["kind"])
    if cls is None:
        msg = f"unknown viewpoint kind {d['kind']!r}"
        raise ValueError(msg)
    if issubclass(cls, _VoiceViewpoint):
        voices = d.get("voices")
        return cls(voices=None if voices is None else tuple(voices), name=d.get("name"))
    return cls()


def default_viewpoints() -> tuple[Viewpoint, ...]:
    """Return the viewpoints of a default chorale style model.

    Returns
    -------
    tuple of Viewpoint
        Scale degrees and melodic intervals (all voices pooled), bass motion, Roman
        numerals and voicings.

    Examples
    --------
    >>> [v.label for v in default_viewpoints()]
    ['scale-degree', 'melodic-interval', 'bass-motion', 'roman-numeral', 'voicing']
    """
    return (
        ScaleDegrees(),
        MelodicIntervals(),
        MelodicIntervals(voices=(-1,), name="bass-motion"),
        RomanNumerals(),
        Voicings(),
    )


# ------------------------------------------------------------------------------ n-grams


@dataclass(frozen=True)
class NGramModel:
    r"""A smoothed n-gram model of symbol sequences.

    Probabilities use interpolated Witten-Bell smoothing: with ``c(h, w)`` the count of
    ``w`` after context ``h``, ``c(h)`` the count of ``h`` and ``T(h)`` the number of
    distinct symbols seen after it,

    .. math:: P(w \mid h) = \frac{c(h, w) + T(h)\,P(w \mid h')}{c(h) + T(h)},

    where ``h'`` drops the oldest symbol of ``h``. The recursion ends in a uniform
    distribution over the vocabulary plus one unknown symbol, so every symbol, seen or
    not, has a positive probability, and the probabilities of the vocabulary and the
    unknown symbol sum to 1 in every context. Sequences are padded at the start, so the
    first symbols are predicted from their position.

    Use :meth:`fit` to build one.

    Parameters
    ----------
    order : int
        The ``n`` of the n-grams (1 ignores context).
    counts : mapping of tuple of str to mapping of str to int
        For every context of length ``0`` to ``order - 1``, how often each symbol
        followed it.
    vocabulary : frozenset of str
        The symbols seen in training.

    Examples
    --------
    >>> m = NGramModel.fit([["a", "b", "a", "b"]], order=2)
    >>> round(m.probability("b", ["a"]), 3), round(m.probability("a", ["a"]), 3)
    (0.815, 0.148)
    >>> round(m.cross_entropy([["a", "b", "a", "b"]]), 3)
    0.382
    """

    order: int
    counts: Mapping[tuple[str, ...], Mapping[str, int]] = field(hash=False)
    vocabulary: frozenset[str]
    _totals: dict[tuple[str, ...], tuple[int, int]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.order < 1:
            msg = f"order must be at least 1, got {self.order}"
            raise ValueError(msg)
        totals = {h: (sum(c.values()), len(c)) for h, c in self.counts.items()}
        object.__setattr__(self, "_totals", totals)

    @classmethod
    def fit(cls, sequences: Iterable[Sequence[str]], order: int = 3) -> NGramModel:
        """Count the n-grams of some sequences.

        Parameters
        ----------
        sequences : iterable of sequence of str
            The training sequences.
        order : int, default 3
            The ``n`` of the n-grams.

        Returns
        -------
        NGramModel
            The model.

        Raises
        ------
        ValueError
            If ``order`` is less than 1.

        Examples
        --------
        >>> m = NGramModel.fit([["x", "y"]], order=2)
        >>> sorted(m.vocabulary), dict(m.counts[("x",)])
        (['x', 'y'], {'y': 1})
        """
        if order < 1:
            msg = f"order must be at least 1, got {order}"
            raise ValueError(msg)
        table: dict[tuple[str, ...], Counter[str]] = {}
        vocab: set[str] = set()
        for seq in sequences:
            padded = [START] * (order - 1) + list(seq)
            for i in range(order - 1, len(padded)):
                w = padded[i]
                vocab.add(w)
                for k in range(order):
                    table.setdefault(tuple(padded[i - k : i]), Counter())[w] += 1
        counts = {h: dict(c) for h, c in table.items()}
        return cls(order, counts, frozenset(vocab))

    def probability(self, symbol: str, context: Sequence[str] = ()) -> float:
        """Return ``P(symbol | context)``.

        Parameters
        ----------
        symbol : str
            The predicted symbol (unseen symbols share the unknown symbol's probability).
        context : sequence of str, default ()
            The symbols before it, oldest first; only the last ``order - 1`` count.
            Shorter contexts are padded as at the start of a sequence.

        Returns
        -------
        float
            The probability, in ``(0, 1]``.

        Examples
        --------
        >>> m = NGramModel.fit([["a", "b"]], order=1)
        >>> round(m.probability("a"), 3), round(m.probability("zzz"), 3)
        (0.417, 0.167)
        """
        n = self.order - 1
        h = tuple(context)[-n:] if n else ()
        h = (START,) * (n - len(h)) + h
        p = 1 / (len(self.vocabulary) + 1)
        for k in range(n + 1):
            sub = h[n - k :]
            seen = self.counts.get(sub)
            if not seen:  # no data for this context (or an empty table): back off
                break
            total, types = self._totals[sub]
            p = (seen.get(symbol, 0) + types * p) / (total + types)
        return p

    def surprisals(self, sequence: Sequence[str]) -> list[float]:
        """Return the information content of each symbol, in bits.

        Parameters
        ----------
        sequence : sequence of str
            The symbols, in order.

        Returns
        -------
        list of float
            ``-log2 P(symbol | previous symbols)`` for each symbol.

        Examples
        --------
        >>> m = NGramModel.fit([["a", "a", "a"]], order=2)
        >>> [round(b, 2) for b in m.surprisals(["a", "b"])]
        [0.09, 4.58]
        """
        out: list[float] = []
        for i, w in enumerate(sequence):
            out.append(-math.log2(self.probability(w, sequence[max(0, i - self.order + 1) : i])))
        return out

    def cross_entropy(self, sequences: Iterable[Sequence[str]]) -> float:
        """Return the mean surprisal over all symbols of some sequences, in bits.

        Parameters
        ----------
        sequences : iterable of sequence of str
            The sequences.

        Returns
        -------
        float
            Mean bits per symbol (``nan`` when there are no symbols).

        Examples
        --------
        >>> m = NGramModel.fit([["a", "b"]], order=1)
        >>> round(m.cross_entropy([["a", "b"]]), 3)
        1.263
        """
        bits = [b for seq in sequences for b in self.surprisals(seq)]
        return sum(bits) / len(bits) if bits else math.nan

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready form of the model.

        Returns
        -------
        dict
            Order, vocabulary and counts.

        Examples
        --------
        >>> m = NGramModel.fit([["a", "b"]], order=2)
        >>> NGramModel.from_dict(m.to_dict()) == m
        True
        """
        return {
            "order": self.order,
            "vocabulary": sorted(self.vocabulary),
            "counts": [[list(h), dict(c)] for h, c in sorted(self.counts.items())],
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> NGramModel:
        """Rebuild a model from :meth:`to_dict` output.

        Parameters
        ----------
        d : mapping
            The output of :meth:`to_dict`.

        Returns
        -------
        NGramModel
            The model.

        Examples
        --------
        >>> m = NGramModel.from_dict({"order": 1, "vocabulary": ["a"], "counts": [[[], {"a": 2}]]})
        >>> round(m.probability("a"), 3)
        0.833
        """
        counts = {tuple(h): {str(k): int(v) for k, v in c.items()} for h, c in d["counts"]}
        return cls(int(d["order"]), counts, frozenset(d["vocabulary"]))


# ------------------------------------------------------------------------------- rules


class Likelihood(Rule):
    """A rule that flags events a style model finds unusual.

    Each token of the viewpoint is one opportunity; a token whose surprisal under the model
    exceeds ``threshold`` bits is a violation. With the threshold set to the 90th
    percentile of the corpus's own held-out surprisals (as :meth:`StyleModel.fit` does),
    the style itself scores about 0.9.

    Parameters
    ----------
    viewpoint : Viewpoint
        What to read from the score.
    model : NGramModel
        The model of that viewpoint.
    threshold : float
        Surprisal, in bits, above which a token counts as unusual.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> model = NGramModel.fit([["1", "2", "3", "2", "1"]] * 5, order=2)
    >>> rule = Likelihood(ScaleDegrees(), model, threshold=3.0)
    >>> result = rule(Score([Voice("C4q D4q F#4q D4q C4q")], key="C major"))
    >>> rule.name, result.opportunities, [v.message for v in result]
    ('style-scale-degree', 5, ['unusual scale-degree #4 (7.8 bits)'])
    """

    def __init__(self, viewpoint: Viewpoint, model: NGramModel, threshold: float) -> None:
        self.viewpoint = viewpoint
        self.model = model
        self.threshold = float(threshold)
        self.name = f"style-{viewpoint.label}"
        self.description = f"The {viewpoint.label} sequence is typical of the style."

    def check(self, ctx: Context) -> RuleResult:
        """Return the tokens more surprising than the threshold.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> rule = Likelihood(ScaleDegrees(), NGramModel.fit([["1", "2", "1"]]), 2.0)
        >>> ctx = Context(Score([Voice("C4q D4q B3q")], key="C major"))
        >>> [v.message for v in rule.check(ctx)]
        ['unusual scale-degree 7 (4.9 bits)']
        """
        n = 0
        found: list[Violation] = []
        label = self.viewpoint.label
        for seq in self.viewpoint.sequences(ctx):
            bits = self.model.surprisals([t.symbol for t in seq])
            n += len(seq)
            for t, b in zip(seq, bits, strict=True):
                if b > self.threshold:
                    msg = f"unusual {label} {t.symbol} ({b:.1f} bits)"
                    found.append(self._violation(t.offset, t.voices, msg))
        return self._result(n, found)

    def __repr__(self) -> str:
        return f"Likelihood({self.viewpoint.label!r}, threshold={self.threshold:.2f})"


# ------------------------------------------------------------------------------- style


def _finite_or_none(x: float) -> float | None:
    """Return ``x``, or ``None`` when it is infinite or NaN (strict JSON has neither)."""
    return x if math.isfinite(x) else None


def _quantile(values: Sequence[float], q: float) -> float:
    xs = sorted(values)
    if not xs:
        return math.inf
    pos = q * (len(xs) - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


@dataclass(frozen=True)
class _Entry:
    viewpoint: Viewpoint
    model: NGramModel
    threshold: float
    heldout: float


class StyleModel:
    """N-gram models of several viewpoints, fitted to a corpus and calibrated on it.

    Use :meth:`fit` to build one, and :meth:`save` and :meth:`load` to keep it, so a
    model trained on the chorales (which needs music21) can be used without it.

    Parameters
    ----------
    entries : sequence of tuple
        ``(viewpoint, model, threshold, heldout)`` for each viewpoint: the fitted model,
        the surprisal threshold for :class:`Likelihood`, and the corpus's held-out mean
        surprisal in bits.

    Examples
    --------
    >>> from musicai.score import Score, Voice
    >>> tunes = [Score([Voice(t)], key="C major")
    ...          for t in ["C4q D4q E4q C4q", "E4q D4q C4h", "C4q E4q D4q C4q", "D4q E4q C4h"]]
    >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
    >>> [r.name for r in style.rules()]
    ['style-scale-degree']
    >>> odd = Score([Voice("C4q F#4q B4q C4q")], key="C major")
    >>> style.cross_entropy(tunes[0])["scale-degree"] < style.cross_entropy(odd)["scale-degree"]
    True
    """

    def __init__(self, entries: Sequence[tuple[Viewpoint, NGramModel, float, float]]) -> None:
        self._entries = tuple(_Entry(*e) for e in entries)
        labels = [e.viewpoint.label for e in self._entries]
        if len(set(labels)) != len(labels):
            msg = f"viewpoint labels must be unique, got {labels}"
            raise ValueError(msg)

    @classmethod
    def fit(
        cls,
        scores: Sequence[Score],
        viewpoints: Sequence[Viewpoint] | None = None,
        *,
        order: int = 3,
        quantile: float = 0.9,
        folds: int = 5,
        seed: int = 0,
    ) -> StyleModel:
        """Fit one n-gram model per viewpoint and calibrate its threshold.

        The threshold of each viewpoint is the ``quantile`` of the surprisals of the
        corpus's own tokens, each scored by a model trained without its score
        (``folds``-fold cross-validation). The final models are trained on every score.

        Parameters
        ----------
        scores : sequence of Score
            The corpus.
        viewpoints : sequence of Viewpoint, optional
            Defaults to :func:`default_viewpoints`.
        order : int, default 3
            The n-gram order.
        quantile : float, default 0.9
            Which held-out surprisal quantile is the threshold.
        folds : int, default 5
            Cross-validation folds (at least 2, at most the number of scores).
        seed : int, default 0
            Seeds the assignment of scores to folds.

        Returns
        -------
        StyleModel
            The fitted model.

        Raises
        ------
        ValueError
            If ``folds`` or ``quantile`` is out of range, or a viewpoint names a voice
            index that a score of the corpus lacks.

        Notes
        -----
        A fitted model reads any score by the same viewpoints. One fitted on four
        voices scores a three-voice score when its viewpoints name voices from the
        ends (``0``, ``-1``) or pool all voices, and raises ``ValueError`` when a
        viewpoint names a voice the score lacks.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> style.thresholds
        {'scale-degree': 3.0}
        """
        if not 2 <= folds <= len(scores):
            msg = f"folds must be between 2 and the number of scores, got {folds}"
            raise ValueError(msg)
        if not 0 < quantile <= 1:
            msg = f"quantile must be in (0, 1], got {quantile}"
            raise ValueError(msg)
        vps = tuple(default_viewpoints() if viewpoints is None else viewpoints)
        contexts = [Context(s) for s in scores]
        idx = list(range(len(scores)))
        random.Random(seed).shuffle(idx)
        fold_of = {j: i % folds for i, j in enumerate(idx)}
        entries = []
        for vp in vps:
            data = [vp.symbols(c) for c in contexts]
            bits: list[float] = []
            for f in range(folds):
                train = [s for j, seqs in enumerate(data) if fold_of[j] != f for s in seqs]
                model = NGramModel.fit(train, order)
                for j, seqs in enumerate(data):
                    if fold_of[j] == f:
                        for s in seqs:
                            bits.extend(model.surprisals(s))
            full = NGramModel.fit([s for seqs in data for s in seqs], order)
            heldout = sum(bits) / len(bits) if bits else math.nan
            entries.append((vp, full, _quantile(bits, quantile), heldout))
        return cls(entries)

    @property
    def viewpoints(self) -> tuple[Viewpoint, ...]:
        """The viewpoints, in order."""
        return tuple(e.viewpoint for e in self._entries)

    @property
    def thresholds(self) -> dict[str, float]:
        """Each viewpoint's surprisal threshold, in bits."""
        return {e.viewpoint.label: e.threshold for e in self._entries}

    @property
    def heldout(self) -> dict[str, float]:
        """Each viewpoint's held-out mean surprisal on the training corpus, in bits."""
        return {e.viewpoint.label: e.heldout for e in self._entries}

    def model(self, label: str) -> NGramModel:
        """Return the n-gram model of the viewpoint with this label.

        Parameters
        ----------
        label : str
            The viewpoint's :attr:`~Viewpoint.label`.

        Returns
        -------
        NGramModel
            Its model.

        Raises
        ------
        KeyError
            If no viewpoint has that label.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> sorted(style.model("scale-degree").vocabulary)
        ['1', '2', '3']
        """
        for e in self._entries:
            if e.viewpoint.label == label:
                return e.model
        raise KeyError(label)

    def rules(self) -> list[Likelihood]:
        """Return one :class:`Likelihood` rule per viewpoint.

        Returns
        -------
        list of Likelihood
            The rules, in viewpoint order.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> style.rules()
        [Likelihood('scale-degree', threshold=3.00)]
        """
        return [Likelihood(e.viewpoint, e.model, e.threshold) for e in self._entries]

    def rule_set(self, *, aggregate: str = "ratio", empty: float = 1.0) -> RuleSet:
        """Return the :meth:`rules` as a rule set, all weight 1.

        Parameters
        ----------
        aggregate : {"ratio", "penalty", "sum"}, default "ratio"
            How the rules combine (see :class:`~musicai.fitness.RuleSet`).
        empty : float, default 1.0
            The score of a rule with nothing to check.

        Returns
        -------
        RuleSet
            The rule set.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> style.rule_set()
        RuleSet({style-scale-degree: 1})
        """
        return RuleSet(self.rules(), aggregate=aggregate, empty=empty)

    def cross_entropy(self, score: Score | Context) -> dict[str, float]:
        """Return each viewpoint's mean surprisal over a score, in bits (lower is likelier).

        Parameters
        ----------
        score : Score or Context
            The score.

        Returns
        -------
        dict of str to float
            Bits per token, by viewpoint label (``nan`` for a viewpoint with no tokens).

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> round(style.cross_entropy(tunes[0])["scale-degree"], 3)
        1.101
        """
        ctx = score if isinstance(score, Context) else Context(score)
        return {
            e.viewpoint.label: e.model.cross_entropy(e.viewpoint.symbols(ctx))
            for e in self._entries
        }

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready form of the model.

        Returns
        -------
        dict
            Viewpoints, thresholds, held-out surprisals and n-gram counts. A viewpoint
            that found no tokens has an infinite threshold and no held-out surprisal,
            both written as ``None`` so the result is strict JSON.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> d = style.to_dict()
        >>> d["format"], d["entries"][0]["viewpoint"]
        ('musicai-style-model', {'kind': 'scale-degree'})
        """
        return {
            "format": "musicai-style-model",
            "version": 1,
            "entries": [
                {
                    "viewpoint": e.viewpoint.to_dict(),
                    "threshold": _finite_or_none(e.threshold),
                    "heldout": _finite_or_none(e.heldout),
                    "model": e.model.to_dict(),
                }
                for e in self._entries
            ],
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> StyleModel:
        """Rebuild a style model from :meth:`to_dict` output.

        Parameters
        ----------
        d : mapping
            The output of :meth:`to_dict`.

        Returns
        -------
        StyleModel
            The model.

        Raises
        ------
        ValueError
            If ``d`` is not a style model or names an unknown viewpoint.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> StyleModel.from_dict(style.to_dict()).thresholds == style.thresholds
        True
        """
        if d.get("format") != "musicai-style-model":
            msg = "not a MusicAI style model"
            raise ValueError(msg)
        return cls(
            [
                (
                    _viewpoint_from_dict(e["viewpoint"]),
                    NGramModel.from_dict(e["model"]),
                    math.inf if e["threshold"] is None else float(e["threshold"]),
                    math.nan if e["heldout"] is None else float(e["heldout"]),
                )
                for e in d["entries"]
            ]
        )

    def save(self, path: str | Path) -> None:
        """Write the model to a JSON file.

        Parameters
        ----------
        path : str or Path
            Where to write it.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> import tempfile, pathlib
        >>> path = pathlib.Path(tempfile.mkdtemp()) / "style.json"
        >>> style.save(path)
        >>> StyleModel.load(path).heldout == style.heldout
        True
        """
        text = json.dumps(self.to_dict(), allow_nan=False)
        Path(path).write_text(text, encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> StyleModel:
        """Read a model written by :meth:`save`.

        Parameters
        ----------
        path : str or Path
            The file.

        Returns
        -------
        StyleModel
            The model.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        >>> style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        >>> import tempfile, pathlib
        >>> path = pathlib.Path(tempfile.mkdtemp()) / "style.json"
        >>> style.save(path)
        >>> StyleModel.load(path)
        StyleModel(['scale-degree'])
        """
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def __repr__(self) -> str:
        return f"StyleModel({[e.viewpoint.label for e in self._entries]})"
