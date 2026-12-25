"""The ``ProgressionVoicing`` genome: search the harmony, then the voices.

A :class:`ProgressionVoicing` genotype gives every melody note a Roman numeral (or ``"="``,
which holds the previous chord so a melodic passing tone need not change the harmony) and a
voicing of that chord in the lower voices. Every voicing uses only tones of its chord, so
the search moves between harmonizations rather than between arbitrary pitch sets: changing
a numeral re-voices that chord with smooth voice leading from the one before.

Its operators work on both levels: :class:`ChangeNumeral` (a new chord, re-voiced),
:class:`Revoice` (one voice to another chord tone), :class:`Invert` (another chord tone in
the bass), :class:`SmoothVoicing` (re-voice a chord from the one before),
:class:`ProgressionOnePoint` (crossover) and :class:`ProgressionRepair`.

For example:

>>> from musicai.score import Voice
>>> genome = ProgressionVoicing(Voice("E5q D5q C5h^"), key="C major")
>>> genome.numerals(1)
('ii', 'V', 'viio', 'V7', 'ii7', 'V/V', '=')
>>> g = genome.tonic(Random(0))
>>> g[0]
('I', '=', 'I')
>>> [str(v) for v in genome.decode(g).voices[1:]]
['E4q E4q E4h^', 'C4q C4q C4h^', 'G3q G3q C4h^']
"""

from __future__ import annotations

import abc
import functools
import itertools
import json
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from importlib import resources
from pathlib import Path
from random import Random
from typing import Any, ClassVar, cast, override

from musicai.evo.genome import FixedRhythmVoices, Genotype, _triad_names
from musicai.evo.operators import Repair
from musicai.score.ranges import SATB, VoiceRange
from musicai.score.score import Score
from musicai.score.voice import Voice
from musicai.theory.chord import Chord, RomanNumeral
from musicai.theory.duration import Duration
from musicai.theory.key import Key
from musicai.theory.pitch import Pitch, PitchName

__all__ = [
    "HOLD",
    "START",
    "ChangeNumeral",
    "Invert",
    "NumeralPrior",
    "ProgressionGenotype",
    "ProgressionMutation",
    "ProgressionOnePoint",
    "ProgressionRepair",
    "ProgressionVoicing",
    "Revoice",
    "SmoothVoicing",
    "bach_prior",
    "default_numerals",
    "progression_mutations",
]

#: The numeral that holds the previous chord.
HOLD = "="

#: Genotype of :class:`ProgressionVoicing`: numerals, then one pitch tuple per free voice.
ProgressionGenotype = tuple[tuple[str, ...], Genotype]

#: The context of a piece's first numeral in a :class:`NumeralPrior`.
START = "^"


class NumeralPrior:
    """How often each Roman numeral (or a hold) follows the chord sounding before it.

    A prior biases :class:`ProgressionVoicing` toward a corpus's progressions where the
    genome picks a chord (its random and harmonic initializers and
    :class:`ChangeNumeral`): among the numerals allowed at a position, each is drawn with
    probability proportional to ``count(previous, numeral) + smoothing``. The search can
    still reach any allowed chord; the prior changes only which ones it tries first.
    Numerals are key-relative strings, so one prior serves every key; major and minor
    keep their own numerals (``"I"``, ``"i"``).

    Parameters
    ----------
    counts : mapping of str to mapping of str to float
        ``counts[previous][numeral]``: how often ``numeral`` (or :data:`HOLD`) followed the
        sounding chord ``previous`` (``"^"`` for a piece's first chord).
    smoothing : float, default 1.0
        Added to every count, so unseen moves keep some probability.

    Raises
    ------
    ValueError
        If ``smoothing`` is not positive and finite, or a count is negative, infinite
        or NaN.

    See Also
    --------
    NumeralPrior.fit : Learn a prior from scores.

    Examples
    --------
    >>> prior = NumeralPrior({"V": {"I": 8, "vi": 2}})
    >>> prior.probability("V", "I", ("I", "vi"))
    0.75
    >>> prior.probability("ii", "I", ("I", "vi"))
    0.5
    """

    __slots__ = ("_counts", "_smoothing")

    def __init__(self, counts: Mapping[str, Mapping[str, float]], smoothing: float = 1.0) -> None:
        if not 0 < smoothing < math.inf:
            msg = f"smoothing must be positive and finite, got {smoothing}"
            raise ValueError(msg)
        table: dict[str, dict[str, float]] = {}
        for prev, row in counts.items():
            for n, c in row.items():
                if not 0 <= c < math.inf:
                    msg = f"counts must be non-negative and finite, got {c} for {prev} -> {n}"
                    raise ValueError(msg)
                table.setdefault(str(prev), {})[str(n)] = float(c)
        self._counts = table
        self._smoothing = float(smoothing)

    @property
    def smoothing(self) -> float:
        """The count added to every move."""
        return self._smoothing

    @property
    def counts(self) -> dict[str, dict[str, float]]:
        """A copy of the counts, by previous chord then numeral."""
        return {p: dict(row) for p, row in self._counts.items()}

    def weight(self, previous: str, numeral: str) -> float:
        """Return the unnormalized weight of ``numeral`` after ``previous``.

        Parameters
        ----------
        previous : str
            The sounding chord before (``"^"`` at the beginning).
        numeral : str
            A numeral or :data:`HOLD`.

        Returns
        -------
        float
            The count plus the smoothing.

        Examples
        --------
        >>> NumeralPrior({"V": {"I": 8}}).weight("V", "I")
        9.0
        """
        return self._counts.get(previous, {}).get(numeral, 0.0) + self._smoothing

    def probability(self, previous: str, numeral: str, options: Sequence[str]) -> float:
        """Return the probability of ``numeral`` among ``options`` after ``previous``.

        Parameters
        ----------
        previous : str
            The sounding chord before (``"^"`` at the beginning).
        numeral : str
            One of ``options``.
        options : sequence of str
            The numerals allowed (not empty; a repeated numeral counts once).

        Returns
        -------
        float
            The probability.

        Raises
        ------
        ValueError
            If ``options`` is empty or does not contain ``numeral``.

        Examples
        --------
        >>> NumeralPrior({"I": {"=": 3}}).probability("I", "=", ("=", "V"))
        0.8
        """
        distinct = dict.fromkeys(options)
        if numeral not in distinct:
            msg = f"numeral {numeral!r} is not one of the options {tuple(distinct)}"
            raise ValueError(msg)
        total = sum(self.weight(previous, o) for o in distinct)
        return self.weight(previous, numeral) / total

    def choose(self, previous: str, options: Sequence[str], rng: Random) -> str:
        """Draw one of ``options`` with the prior's probabilities.

        Parameters
        ----------
        previous : str
            The sounding chord before (``"^"`` at the beginning).
        options : sequence of str
            The numerals allowed (not empty).
        rng : random.Random
            The random source.

        Returns
        -------
        str
            The numeral drawn.

        Raises
        ------
        ValueError
            If ``options`` is empty.

        Examples
        --------
        >>> NumeralPrior({"V": {"I": 1000}}).choose("V", ("I", "vi"), Random(0))
        'I'
        """
        if not options:
            msg = "options must not be empty"
            raise ValueError(msg)
        weights = [self.weight(previous, o) for o in options]
        return rng.choices(list(options), weights=weights)[0]

    @classmethod
    def fit(
        cls,
        scores: Iterable[Score],
        *,
        numerals: Callable[[Key], Sequence[str]] | None = None,
        smoothing: float = 1.0,
        errors: str = "raise",
    ) -> NumeralPrior:
        """Count a corpus's progressions as :class:`ProgressionVoicing` would encode them.

        Each score's top voice is the melody and the next voices are the free voices (as
        in :meth:`ProgressionVoicing.encode`), so a chord outside ``numerals`` or one that
        does not contain the melody note counts as a hold, exactly as the genome would
        see it.

        Parameters
        ----------
        scores : iterable of Score
            Scores with keys and at least two voices (for example Bach chorales).
        numerals : callable, optional
            As for :class:`ProgressionVoicing`.
        smoothing : float, default 1.0
            Added to every count.
        errors : {"raise", "skip"}, default "raise"
            What to do with a score the genome cannot encode (for example a lower voice
            resting under a melody note): raise its ``ValueError`` or leave it out.

        Returns
        -------
        NumeralPrior
            The prior.

        Raises
        ------
        ValueError
            If ``errors`` is unknown, or a score cannot be encoded and ``errors="raise"``.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> s = Score(Voice("E5h D5h C5w") | Voice("G4h G4h G4w") | Voice("C4h B3h E4w")
        ...           | Voice("C3h G2h C3w"), key="C major")
        >>> NumeralPrior.fit([s]).counts
        {'^': {'I': 1.0}, 'I': {'V': 1.0}, 'V': {'I': 1.0}}
        """
        if errors not in ("raise", "skip"):
            msg = f"errors must be 'raise' or 'skip', got {errors!r}"
            raise ValueError(msg)
        table: dict[str, dict[str, float]] = {}
        for score in scores:
            try:
                genome = ProgressionVoicing(score, numerals=numerals)
                encoded = genome.encode(score)[0]
            except ValueError:
                if errors == "raise":
                    raise
                continue
            sounding = START
            for n in encoded:
                row = table.setdefault(sounding, {})
                row[n] = row.get(n, 0.0) + 1
                if n != HOLD:
                    sounding = n
        return cls(table, smoothing)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready form of the prior.

        Returns
        -------
        dict
            The counts and smoothing.

        Examples
        --------
        >>> NumeralPrior({"V": {"I": 2}}).to_dict()["counts"]
        {'V': {'I': 2.0}}
        """
        return {
            "format": "musicai-numeral-prior",
            "version": 1,
            "smoothing": self._smoothing,
            "counts": self.counts,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> NumeralPrior:
        """Rebuild a prior from :meth:`to_dict` output.

        Parameters
        ----------
        d : mapping
            The output of :meth:`to_dict`.

        Returns
        -------
        NumeralPrior
            The prior.

        Raises
        ------
        ValueError
            If ``d`` is not a numeral prior, is of an unknown version, or lacks or
            misstates its counts or smoothing.

        Examples
        --------
        >>> p = NumeralPrior({"V": {"I": 2}}, smoothing=0.5)
        >>> NumeralPrior.from_dict(p.to_dict()) == p
        True
        """
        if d.get("format") != "musicai-numeral-prior":
            msg = "not a MusicAI numeral prior"
            raise ValueError(msg)
        if d.get("version", 1) != 1:
            msg = f"unknown numeral prior version {d.get('version')!r} (this reads version 1)"
            raise ValueError(msg)
        counts, smoothing = d.get("counts"), d.get("smoothing")
        if not isinstance(counts, Mapping) or not all(
            isinstance(row, Mapping) for row in counts.values()
        ):
            msg = "a numeral prior needs 'counts': a mapping of mappings of numbers"
            raise ValueError(msg)
        try:
            return cls(counts, float(smoothing))  # type: ignore[arg-type]
        except TypeError as exc:
            msg = "a numeral prior needs numbers for its counts and smoothing"
            raise ValueError(msg) from exc

    def save(self, path: str | Path) -> None:
        """Write the prior to a JSON file.

        Parameters
        ----------
        path : str or Path
            Where to write it.

        Examples
        --------
        >>> import tempfile, pathlib
        >>> path = pathlib.Path(tempfile.mkdtemp()) / "prior.json"
        >>> NumeralPrior({"V": {"I": 2}}).save(path)
        >>> NumeralPrior.load(path).counts
        {'V': {'I': 2.0}}
        """
        Path(path).write_text(json.dumps(self.to_dict()), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> NumeralPrior:
        """Read a prior written by :meth:`save`.

        Parameters
        ----------
        path : str or Path
            The file.

        Returns
        -------
        NumeralPrior
            The prior.

        Examples
        --------
        >>> import tempfile, pathlib
        >>> path = pathlib.Path(tempfile.mkdtemp()) / "prior.json"
        >>> NumeralPrior({"V": {"I": 2}}).save(path)
        >>> NumeralPrior.load(path).smoothing
        1.0
        """
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, NumeralPrior):
            return (self._counts, self._smoothing) == (other._counts, other._smoothing)
        return NotImplemented

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        n = sum(sum(row.values()) for row in self._counts.values())
        return f"NumeralPrior({len(self._counts)} contexts, {n:g} moves)"


@functools.cache
def _bach_prior_dict() -> dict[str, Any]:
    text = resources.files("musicai.evo").joinpath("data", "bach_prior.json").read_text("utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


def bach_prior() -> NumeralPrior:
    """Return the numeral prior fitted to Bach's four-voice chorales.

    The counts come from :meth:`NumeralPrior.fit` on the 319 chorales of the music21
    corpus that :class:`ProgressionVoicing` can encode, leaving out the ten test chorales
    of the experiments (``experiments/progression_fixes``), with smoothing 1. Pass it as
    ``ProgressionVoicing(melody, prior=bach_prior())``, best with the ``"harmonic"``
    initializer, to bias chord choices toward Bach's progressions.

    Returns
    -------
    NumeralPrior
        A new prior (changing it does not affect later calls).

    Examples
    --------
    >>> prior, options = bach_prior(), ["I", "IV", "vi"]
    >>> prior.probability("V", "I", options) > prior.probability("V", "IV", options)
    True
    """
    return NumeralPrior.from_dict(_bach_prior_dict())


def default_numerals(key: Key) -> tuple[str, ...]:
    """Return the chords a harmonization may use in a key.

    Parameters
    ----------
    key : Key
        The key.

    Returns
    -------
    tuple of str
        The seven diatonic triads (in minor, with the raised leading tone except in III),
        the diatonic
        seventh chords on 5 (when it is a dominant seventh) and on 2, and V/V, as Roman
        numerals in the key.

    Examples
    --------
    >>> default_numerals(Key("C major"))
    ('I', 'ii', 'iii', 'IV', 'V', 'vi', 'viio', 'V7', 'ii7', 'V/V')
    >>> default_numerals(Key("A minor"))
    ('i', 'iio', 'III', 'iv', 'V', 'VI', 'viio', 'V7', 'iiø7', 'V/V')
    """
    natural = list(key.scale.pitch_names)
    names = list(natural)
    if key.mode.name == "MINOR":
        names[6] = _triad_names(key, 7)[0]
    out: list[str] = []
    for d in range(1, 8):
        scale = natural if d == 3 else names
        rn = _analyze([scale[(d - 1 + k) % 7] for k in (0, 2, 4)], key)
        if rn is not None:
            out.append(rn)
    for d, want in ((5, "V7"), (2, None)):
        rn = _analyze([names[(d - 1 + k) % 7] for k in (0, 2, 4, 6)], key)
        if rn is not None and (want is None or rn == want):
            out.append(rn)
    out.append("V/V")
    return tuple(dict.fromkeys(out))


def _analyze(names: Sequence[PitchName], key: Key) -> str | None:
    pitches = [names[0].with_octave(3)]
    for n in names[1:]:
        p = n.with_octave(3)
        while p.semitones <= pitches[-1].semitones:
            p = n.with_octave(p.octave + 1)
        pitches.append(p)
    chord = Chord(pitches)
    rn = RomanNumeral.analyze(chord, key)
    return None if rn is None else str(rn)


def _in_range(names: Sequence[PitchName], vrange: VoiceRange) -> tuple[Pitch, ...]:
    out = [p for n in names for octave in range(0, 9) if (p := n.with_octave(octave)) in vrange]
    return tuple(sorted(out, key=lambda p: p.semitones))


class ProgressionVoicing:
    """Lower voices as a chord progression plus a voicing of each chord.

    Like :class:`~musicai.evo.FixedRhythmVoices` (which it builds on, see :attr:`base`),
    the melody is fixed and each free voice has one pitch per melody note. Here each
    position also carries a Roman numeral, and the free voices hold only tones of that
    chord. A position may instead hold the previous chord (:data:`HOLD`), repeating its
    voicing under a melodic non-chord tone.

    At each position the allowed numerals are those of ``numerals`` whose chord contains
    the melody note (all of them when none does), plus :data:`HOLD` after the first note.

    Every voicing the genome or its operators make sounds the root of its numeral (in
    the melody or a free voice), so the label and the sounding chord agree: ``vi`` is
    never voiced as C, E, C, C. The one exception is a set of ranges none of which holds
    the root (ranges narrower than an octave): the voicing is then left without it.
    Genotypes built by hand are not checked.

    Parameters
    ----------
    template : Score or Voice
        The melody (see :class:`~musicai.evo.FixedRhythmVoices`).
    numerals : callable, optional
        ``numerals(key) -> sequence of str``: the chords a key allows (default
        :func:`default_numerals`).
    root : float, default 0.75
        How often a newly voiced chord puts its root in the bass.
    ranges : sequence of VoiceRange, default (ALTO, TENOR, BASS)
        One range per free voice, top to bottom.
    names : sequence of str, optional
        Part names for the free voices.
    meter : str, default "4/4"
        Meter, used only when ``template`` is a voice.
    key : Key or str, optional
        Key, used only when ``template`` is a voice.
    pickup : Duration, optional
        Pickup length, used only when ``template`` is a voice.
    prior : NumeralPrior, optional
        Bach-weighted (or any corpus-weighted) chord choice for the initializers and
        :class:`ChangeNumeral`; without one, allowed numerals are drawn uniformly.

    Raises
    ------
    ValueError
        As for :class:`~musicai.evo.FixedRhythmVoices`, or if a numeral cannot be read,
        ``root`` is not a probability, or ``numerals`` returns nothing for a key.

    See Also
    --------
    progression_mutations : Operators for this genome.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = ProgressionVoicing(Voice("C5h B4h C5w^"), key="C major")
    >>> g = genome.harmonic(Random(3))
    >>> g[0]
    ('IV', 'V', 'vi')
    >>> genome.encode(genome.decode(g)) == g
    True
    """

    def __init__(
        self,
        template: Score | Voice,
        *,
        numerals: Callable[[Key], Sequence[str]] | None = None,
        root: float = 0.75,
        ranges: Sequence[VoiceRange] = SATB[1:],
        names: Sequence[str] | None = None,
        meter: str = "4/4",
        key: Key | str | None = None,
        pickup: Duration | None = None,
        prior: NumeralPrior | None = None,
    ) -> None:
        self._prior = prior
        self._base = FixedRhythmVoices(
            template, ranges=ranges, names=names, meter=meter, key=key, pickup=pickup
        )
        vocab = default_numerals if numerals is None else numerals
        if not callable(cast("object", vocab)):  # guards untyped callers
            msg = "numerals must be a function from a key to Roman numerals"
            raise TypeError(msg)
        if not 0 <= root <= 1:
            msg = f"root must be a probability in [0, 1], got {root}"
            raise ValueError(msg)
        self._root = float(root)
        self._tones: dict[tuple[str, Key], tuple[PitchName, ...]] = {}
        self._cands: dict[tuple[int, str, Key], tuple[Pitch, ...]] = {}
        allowed = []
        for i in range(self.length):
            k = self.key(i)
            top = self._base.melody_pitches[i].pitch_name
            options = tuple(dict.fromkeys(str(n) for n in vocab(k)))
            if not options:
                msg = f"numerals returned no Roman numerals for {k}"
                raise ValueError(msg)
            fit = tuple(n for n in options if top in self.chord_tones(n, i))
            allowed.append((fit or options) + ((HOLD,) if i else ()))
        self._allowed = tuple(allowed)

    # ---------------------------------------------------------------- description
    @property
    def base(self) -> FixedRhythmVoices:
        """The pitch-only genome this one decodes through."""
        return self._base

    @property
    def length(self) -> int:
        """The number of melody notes."""
        return self._base.length

    @property
    def prior(self) -> NumeralPrior | None:
        """The chord-choice prior, if any."""
        return self._prior

    def choose(self, i: int, previous: str | None, options: Sequence[str], rng: Random) -> str:
        """Pick a numeral for position ``i`` from ``options`` (with the prior, if any).

        Parameters
        ----------
        i : int
            The position.
        previous : str, optional
            The chord sounding before position ``i`` (``None`` at the start).
        options : sequence of str
            The candidates (not empty).
        rng : random.Random
            The random source.

        Returns
        -------
        str
            The numeral.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> prior = NumeralPrior({"I": {"V": 1000}})
        >>> genome = ProgressionVoicing(Voice("C5q D5q"), key="C major", prior=prior)
        >>> genome.choose(1, "I", genome.numerals(1), Random(0))
        'V'
        """
        if self._prior is None:
            return rng.choice(list(options))
        return self._prior.choose(START if previous is None else previous, options, rng)

    @property
    def voices(self) -> int:
        """The number of free voices."""
        return self._base.voices

    @property
    def ranges(self) -> tuple[VoiceRange, ...]:
        """The free voices' ranges, top to bottom."""
        return self._base.ranges

    @property
    def melody_pitches(self) -> tuple[Pitch, ...]:
        """The melody's pitch at each position."""
        return self._base.melody_pitches

    def key(self, i: int) -> Key:
        """Return the key in force at position ``i``.

        Parameters
        ----------
        i : int
            A position.

        Returns
        -------
        Key
            The key.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> ProgressionVoicing(Voice("A4w"), key="a minor").key(0)
        Key('A minor')
        """
        return self._base.key(i)

    def numerals(self, i: int) -> tuple[str, ...]:
        """Return the numerals allowed at position ``i`` (:data:`HOLD` last, after the first).

        Parameters
        ----------
        i : int
            A position.

        Returns
        -------
        tuple of str
            The numerals.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> ProgressionVoicing(Voice("C5w"), key="C major").numerals(0)
        ('I', 'IV', 'vi', 'ii7')
        """
        return self._allowed[i]

    def chord_tones(self, numeral: str, i: int) -> tuple[PitchName, ...]:
        """Return the tones of a numeral's chord in the key at position ``i``, root first.

        Parameters
        ----------
        numeral : str
            A Roman numeral (not :data:`HOLD`).
        i : int
            A position.

        Returns
        -------
        tuple of PitchName
            The chord tones.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> genome = ProgressionVoicing(Voice("C5w"), key="C major")
        >>> [str(n) for n in genome.chord_tones("V/V", 0)]
        ['D', 'F#', 'A']
        """
        k = self.key(i)
        tones = self._tones.get((numeral, k))
        if tones is None:
            chord = k.chord(numeral)
            names = tuple(dict.fromkeys(chord.pitch_names))
            r = chord.root
            tones = names if r is None else (r, *(n for n in names if n != r))
            self._tones[numeral, k] = tones
        return tones

    def candidates(self, voice: int, i: int, numeral: str) -> tuple[Pitch, ...]:
        """Return the tones of a chord that a free voice may sing at position ``i``.

        Parameters
        ----------
        voice : int
            A free voice (0 is the voice below the melody).
        i : int
            A position.
        numeral : str
            A Roman numeral (not :data:`HOLD`).

        Returns
        -------
        tuple of Pitch
            The chord tones in the voice's range, lowest first.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> genome = ProgressionVoicing(Voice("C5w"), key="C major")
        >>> [str(p) for p in genome.candidates(2, 0, "I")]
        ['E2', 'G2', 'C3', 'E3', 'G3', 'C4']
        """
        k = self.key(i)
        found = self._cands.get((voice, numeral, k))
        if found is None:
            found = _in_range(self.chord_tones(numeral, i), self.ranges[voice])
            self._cands[voice, numeral, k] = found
        return found

    def cut_points(self, at: str = "any") -> tuple[int, ...]:
        """Return the positions where a crossover may cut (see ``FixedRhythmVoices``).

        Parameters
        ----------
        at : {"any", "beat", "bar", "phrase"}
            Which melody notes may start the second part.

        Returns
        -------
        tuple of int
            The positions.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> ProgressionVoicing(Voice("C5h B4h C5w"), key="C major").cut_points()
        (1, 2)
        """
        return self._base.cut_points(at)

    def harmony(self, g: ProgressionGenotype, i: int) -> str:
        """Return the numeral sounding at position ``i`` (following holds back).

        Parameters
        ----------
        g : ProgressionGenotype
            A genotype.
        i : int
            A position.

        Returns
        -------
        str
            A Roman numeral.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> genome = ProgressionVoicing(Voice("E5q D5q C5h"), key="C major")
        >>> genome.harmony(genome.tonic(Random(0)), 1)
        'I'
        """
        numerals = g[0]
        if not 0 <= i < len(numerals):
            msg = f"position {i} is outside the genotype's {len(numerals)} positions"
            raise IndexError(msg)
        while numerals[i] == HOLD and i > 0:
            i -= 1
        return numerals[i]

    # ---------------------------------------------------------------- voicing
    def voice(
        self, i: int, numeral: str, previous: Sequence[Pitch] | None, rng: Random
    ) -> tuple[Pitch, ...]:
        """Return a voicing of a chord, led smoothly from the previous one.

        The bass takes the root (with probability ``root``) or another chord tone, and
        every other free voice the chord tone nearest its previous pitch (the middle of
        its range for a first chord), between the bass and the voice above when its range
        allows (otherwise the nearest chord tone in its range). The root and
        third (and the seventh of a seventh chord) are then made present by moving a
        doubled voice (an upper voice if possible, else the bass), keeping the voices in
        order. If the root is still missing, a voice takes it even when that crosses
        voices or gives up another chord tone (see :class:`ProgressionVoicing`).

        Parameters
        ----------
        i : int
            The position.
        numeral : str
            The chord (not :data:`HOLD`).
        previous : sequence of Pitch, optional
            The free voices' pitches at the previous position.
        rng : random.Random
            The random source.

        Returns
        -------
        tuple of Pitch
            One pitch per free voice, top to bottom.

        Raises
        ------
        ValueError
            If a voice's range holds no tone of the chord.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> from musicai.theory import Pitch
        >>> genome = ProgressionVoicing(Voice("C5h B4h"), key="C major")
        >>> prev = (Pitch("G4"), Pitch("E4"), Pitch("C3"))
        >>> genome.voice(1, "V", prev, Random(1))
        (Pitch('G4'), Pitch('D4'), Pitch('G2'))
        """
        tones = self.chord_tones(numeral, i)
        n = self.voices
        out: list[Pitch] = [self.melody_pitches[i]] * n
        bass = n - 1
        want = tones[0] if rng.random() < self._root or len(tones) == 1 else rng.choice(tones[1:])
        cands = self._in_reach(bass, i, numeral)
        pool = [p for p in cands if p.pitch_name == want]
        out[bass] = _closest(pool or list(cands), self._target(bass, previous), rng)
        above, low = self.melody_pitches[i], out[bass]
        for v in range(bass):
            cands = self._in_reach(v, i, numeral)
            pool = [p for p in cands if low.semitones <= p.semitones <= above.semitones]
            out[v] = _closest(pool or list(cands), self._target(v, previous), rng)
            above = out[v]
        needed = list(tones[:2]) + ([tones[3]] if len(tones) > 3 else [])
        for name in needed:
            sounding = [self.melody_pitches[i].pitch_name, *(p.pitch_name for p in out)]
            if name in sounding:
                continue
            best: tuple[Fraction, int, Pitch] | None = None
            for v in range(n):
                if sounding.count(out[v].pitch_name) < 2:
                    continue
                hi = (self.melody_pitches[i] if v == 0 else out[v - 1]).semitones
                lo = out[v + 1].semitones if v < bass else None
                pool = [
                    p
                    for p in self.candidates(v, i, numeral)
                    if p.pitch_name == name
                    and p.semitones <= hi
                    and (lo is None or p.semitones >= lo)
                ]
                if not pool:
                    continue
                p = _closest(pool, out[v], rng)
                # moving the bass changes the inversion, so try the upper voices first
                cost = abs(p.semitones - out[v].semitones) + (24 if v == bass else 0)
                if best is None or cost < best[0]:
                    best = (cost, v, p)
            if best is not None:
                out[best[1]] = best[2]
        return self._keep_root(i, numeral, out, rng) or tuple(out)

    def _has_root(self, i: int, numeral: str, col: Sequence[Pitch]) -> bool:
        root = self.chord_tones(numeral, i)[0]
        return root == self.melody_pitches[i].pitch_name or any(p.pitch_name == root for p in col)

    def _keep_root(
        self, i: int, numeral: str, col: Sequence[Pitch], rng: Random, *, fixed: int | None = None
    ) -> tuple[Pitch, ...] | None:
        """Return ``col`` with the chord's root sounding, or ``None`` if no voice can take it.

        The cheapest move wins: a voice whose tone is doubled before one that holds the
        only copy of its tone, a move that keeps the voices in order before one that
        crosses them, an upper voice before the bass, then the smallest leap. ``fixed``
        names a voice that must not move.
        """
        if self._has_root(i, numeral, col):
            return tuple(col)
        root = self.chord_tones(numeral, i)[0]
        top = self.melody_pitches[i]
        sounding = [top.pitch_name, *(p.pitch_name for p in col)]
        bass = self.voices - 1
        best: tuple[Fraction, int, Pitch] | None = None
        for v in range(self.voices):
            if v == fixed:
                continue
            pool = [p for p in self.candidates(v, i, numeral) if p.pitch_name == root]
            if not pool:
                continue
            hi = (top if v == 0 else col[v - 1]).semitones
            lo = col[v + 1].semitones if v < bass else None
            ordered = [p for p in pool if p.semitones <= hi and (lo is None or p.semitones >= lo)]
            p = _closest(ordered or pool, col[v], rng)
            cost = (
                abs(p.semitones - col[v].semitones)
                + (0 if sounding.count(col[v].pitch_name) > 1 else 200)
                + (0 if ordered else 100)
                + (24 if v == bass else 0)
            )
            if best is None or cost < best[0]:
                best = (cost, v, p)
        if best is None:
            return None
        if best[0] >= 100:
            # one move would cross voices or drop a chord tone: look for a whole column first
            whole = self._ordered_with_root(i, numeral, col, fixed)
            if whole is not None:
                return whole
        out = list(col)
        out[best[1]] = best[2]
        return tuple(out)

    def _ordered_with_root(
        self, i: int, numeral: str, col: Sequence[Pitch], fixed: int | None
    ) -> tuple[Pitch, ...] | None:
        """Return the ordered column nearest ``col`` that sounds the root, or ``None``.

        Columns are compared by the chord tones they leave out (root, third and seventh
        before the fifth), then by how far the voices move from ``col``.
        """
        tones = self.chord_tones(numeral, i)
        needed = set(tones[:2]) | ({tones[3]} if len(tones) > 3 else set())
        top = self.melody_pitches[i]
        pools = [
            [col[v]] if v == fixed else list(self.candidates(v, i, numeral))
            for v in range(self.voices)
        ]
        best: tuple[tuple[int, int, Fraction], tuple[Pitch, ...]] | None = None
        for cand in itertools.product(*pools):
            column = (top, *cand)
            if any(a.semitones < b.semitones for a, b in itertools.pairwise(column)):
                continue
            names = {p.pitch_name for p in column}
            if tones[0] not in names:
                continue
            leaps = (abs(p.semitones - q.semitones) for p, q in zip(cand, col, strict=True))
            moved = sum(leaps, Fraction(0))
            cost = (len(needed - names), len(set(tones) - names), moved)
            if best is None or cost < best[0]:
                best = (cost, cand)
        return None if best is None else best[1]

    def _in_reach(self, voice: int, i: int, numeral: str) -> tuple[Pitch, ...]:
        """Return :meth:`candidates`, or raise if the voice's range holds no chord tone."""
        cands = self.candidates(voice, i, numeral)
        if not cands:
            r = self.ranges[voice]
            msg = (
                f"the range of free voice {voice} ({r.low} to {r.high}) holds no tone of "
                f"{numeral} in {self.key(i)}"
            )
            raise ValueError(msg)
        return cands

    def _target(self, voice: int, previous: Sequence[Pitch] | None) -> Fraction:
        if previous is not None:
            return previous[voice].semitones
        r = self.ranges[voice]
        return (r.low.semitones + r.high.semitones) / 2

    def normalize(self, g: ProgressionGenotype) -> ProgressionGenotype:
        """Return ``g`` with every held position repeating the voicing before it.

        Parameters
        ----------
        g : ProgressionGenotype
            A genotype.

        Returns
        -------
        ProgressionGenotype
            The same genotype with holds made consistent.

        Raises
        ------
        ValueError
            If the genotype starts with a hold.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> from musicai.theory import Pitch
        >>> genome = ProgressionVoicing(Voice("C5q D5q"), key="C major")
        >>> g = (("I", "="), ((Pitch("G4"), Pitch("A4")), (Pitch("E4"), Pitch("F4")),
        ...                   (Pitch("C3"), Pitch("D3"))))
        >>> genome.normalize(g)[1][2]
        (Pitch('C3'), Pitch('C3'))
        """
        numerals, rows = g
        _no_leading_hold(numerals)
        cols = [list(col) for col in zip(*rows, strict=True)]
        for i in range(1, len(numerals)):
            if numerals[i] == HOLD:
                cols[i] = cols[i - 1]
        new = tuple(tuple(col[v] for col in cols) for v in range(self.voices))
        return g if new == rows else (numerals, new)

    def _build(
        self, numerals: Sequence[str], rng: Random, *, lead: bool = True
    ) -> ProgressionGenotype:
        cols: list[tuple[Pitch, ...]] = []
        for i, n in enumerate(numerals):
            if n == HOLD:
                cols.append(cols[-1])
            elif lead:
                cols.append(self.voice(i, n, cols[-1] if cols else None, rng))
            else:
                col = tuple(rng.choice(self._in_reach(v, i, n)) for v in range(self.voices))
                cols.append(self._keep_root(i, n, col, rng) or col)
        rows = tuple(tuple(col[v] for col in cols) for v in range(self.voices))
        return tuple(numerals), rows

    # ---------------------------------------------------------------- genotypes
    def random(self, rng: Random) -> ProgressionGenotype:
        """Return random numerals with random chord tones in every voice.

        Parameters
        ----------
        rng : random.Random
            The random source.

        Returns
        -------
        ProgressionGenotype
            A random genotype.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> genome = ProgressionVoicing(Voice("C5h D5h"), key="C major")
        >>> g = genome.random(Random(0))
        >>> all(n in genome.numerals(i) for i, n in enumerate(g[0]))
        True
        """
        numerals: list[str] = []
        sounding: str | None = None
        for i in range(self.length):
            n = self.choose(i, sounding, self.numerals(i), rng)
            numerals.append(n)
            if n != HOLD:
                sounding = n
        return self._build(numerals, rng, lead=False)

    def harmonic(self, rng: Random) -> ProgressionGenotype:
        """Return a random progression (no holds), each chord voice-led from the last.

        Parameters
        ----------
        rng : random.Random
            The random source.

        Returns
        -------
        ProgressionGenotype
            A genotype.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> genome = ProgressionVoicing(Voice("C5h D5h"), key="C major")
        >>> HOLD in genome.harmonic(Random(0))[0]
        False
        """
        numerals: list[str] = []
        for i in range(self.length):
            options = [n for n in self.numerals(i) if n != HOLD]
            numerals.append(self.choose(i, numerals[-1] if numerals else None, options, rng))
        return self._build(numerals, rng)

    def tonic(self, rng: Random) -> ProgressionGenotype:
        """Return the tonic chord wherever the melody allows it, held elsewhere.

        Like the C-major start of Donnelly and Sheppard (2011): a position whose melody
        note is not in the tonic triad holds the chord before (or, at the start, takes a
        random chord).

        Parameters
        ----------
        rng : random.Random
            The random source (used for voicings).

        Returns
        -------
        ProgressionGenotype
            A genotype.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> genome = ProgressionVoicing(Voice("D5h E5h"), key="C major")
        >>> genome.tonic(Random(0))[0][1]
        'I'
        """
        numerals = []
        for i in range(self.length):
            options = self.numerals(i)
            tonic = next((n for n in options if n in ("I", "i")), None)
            if tonic is not None:
                numerals.append(tonic)
            elif i:
                numerals.append(HOLD)
            else:
                numerals.append(rng.choice(options))
        return self._build(numerals, rng)

    def decode(self, genotype: ProgressionGenotype) -> Score:
        """Return the four-part score of a genotype.

        Parameters
        ----------
        genotype : ProgressionGenotype
            Numerals and voicings.

        Returns
        -------
        Score
            The score (see :meth:`FixedRhythmVoices.decode`).

        Examples
        --------
        >>> from musicai.score import Voice
        >>> genome = ProgressionVoicing(Voice("C5w"), key="C major")
        >>> len(genome.decode(genome.tonic(Random(0))).voices)
        4
        """
        _no_leading_hold(genotype[0])
        return self._base.decode(genotype[1])

    def encode(self, score: Score) -> ProgressionGenotype:
        """Return a score's voicings and an analysis of its chords.

        Each sonority (melody plus sampled lower voices) is analyzed in the local key and
        read without its inversion: an inverted seventh chord (``V65``) as the seventh
        chord (``V7``) if that is allowed, else as its triad (``V``). A chord outside the
        allowed numerals becomes :data:`HOLD` (or, at the start, the first allowed
        numeral), so encoding Bach is a projection.

        The analysis is :meth:`RomanNumeral.analyze <musicai.theory.RomanNumeral.analyze>`
        without ``secondary=True``, so it never names an applied chord: D-F#-A in C major
        reads as ``II``, not ``V/V``, and becomes a hold unless ``II`` is allowed.

        Parameters
        ----------
        score : Score
            A score (see :meth:`FixedRhythmVoices.encode`).

        Returns
        -------
        ProgressionGenotype
            The genotype (holds keep the score's own pitches).

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> genome = ProgressionVoicing(Voice("E5h D5h"), key="C major")
        >>> s = Score(Voice("E5h D5h") | Voice("G4h G4h") | Voice("C4h B3h") | Voice("C3h G2h"))
        >>> genome.encode(s)[0]
        ('I', 'V')

        An applied dominant is held:

        >>> genome = ProgressionVoicing(Voice("E5h D5h D5h"), key="C major")
        >>> s = Score(Voice("E5h D5h D5h") | Voice("G4h A4h G4h") | Voice("C4h F#4h B3h")
        ...           | Voice("C3h D3h G2h"))
        >>> genome.encode(s)[0]
        ('I', '=', 'V')
        """
        rows = self._base.encode(score)
        numerals = []
        for i in range(self.length):
            chord = Chord([self.melody_pitches[i], *(row[i] for row in rows)])
            rn = RomanNumeral.analyze(chord, self.key(i))
            allowed = self.numerals(i)
            name = (
                None if rn is None else next((n for n in _readings(str(rn)) if n in allowed), None)
            )
            if name is not None:
                numerals.append(name)
            elif i:
                numerals.append(HOLD)
            else:
                numerals.append(self.numerals(0)[0])
        return tuple(numerals), rows


_SEVENTH_FIGURES = frozenset({"7", "65", "43", "42", "2"})


def _readings(numeral: str) -> tuple[str, ...]:
    """Return a numeral as analyzed, then without its inversion, then as its triad.

    The figures of an applied chord sit before the slash: ``V65/V`` reads as ``V7/V``,
    then ``V/V``.
    """
    head, slash, target = numeral.partition("/")
    base = head.rstrip("0123456789")
    seventh = (base + "7",) if head[len(base) :] in _SEVENTH_FIGURES else ()
    return tuple(dict.fromkeys(n + slash + target for n in (head, *seventh, base)))


def _no_leading_hold(numerals: Sequence[str]) -> None:
    if numerals and numerals[0] == HOLD:
        msg = "a progression cannot start with a hold: there is no chord to hold"
        raise ValueError(msg)


def _closest(pool: Sequence[Pitch], target: Pitch | Fraction, rng: Random) -> Pitch:
    t = target.semitones if isinstance(target, Pitch) else target
    best = min(abs(p.semitones - t) for p in pool)
    return rng.choice([p for p in pool if abs(p.semitones - t) == best])


def _column(g: ProgressionGenotype, i: int) -> tuple[Pitch, ...]:
    return tuple(row[i] for row in g[1])


def _replace(
    genome: ProgressionVoicing, g: ProgressionGenotype, i: int, numeral: str, col: Sequence[Pitch]
) -> ProgressionGenotype:
    numerals = (*g[0][:i], numeral, *g[0][i + 1 :])
    rows = tuple((*row[:i], col[v], *row[i + 1 :]) for v, row in enumerate(g[1]))
    return genome.normalize((numerals, rows))


def _rooted(
    genome: ProgressionVoicing,
    g: ProgressionGenotype,
    i: int,
    col: Sequence[Pitch],
    moved: int,
    rng: Random,
) -> ProgressionGenotype:
    """Return ``g`` with ``col`` at position ``i``, keeping the chord's root sounding.

    ``moved`` is the voice the mutation changed: another voice takes the root if the
    move dropped the only one. When none can, ``g`` is returned unchanged (or, if ``g``
    had no root there to begin with, the move is made as it is).
    """
    n = g[0][i]
    kept = genome._keep_root(i, n, col, rng, fixed=moved)
    if kept is None:
        if genome._has_root(i, n, _column(g, i)):
            return g
        kept = tuple(col)
    return _replace(genome, g, i, n, kept)


def _chord_site(g: ProgressionGenotype, rng: Random) -> int | None:
    sites = [i for i, n in enumerate(g[0]) if n != HOLD]
    return rng.choice(sites) if sites else None


# ---------------------------------------------------------------- operators


class ProgressionMutation(abc.ABC):
    """Base class of :class:`ProgressionVoicing` mutations.

    Subclasses set :attr:`name` and implement ``__call__(genome, genotype, rng)``, which
    returns a new genotype with holds kept consistent.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = ProgressionVoicing(Voice("C5q D5q E5q"), key="C major")
    >>> g = genome.tonic(Random(0))
    >>> all(m(genome, g, Random(1)) is not None for m in progression_mutations())
    True
    """

    #: Short identifier, used in operator-rate reports.
    name: ClassVar[str] = "mutation"

    @abc.abstractmethod
    def __call__(
        self, genome: ProgressionVoicing, g: ProgressionGenotype, rng: Random
    ) -> ProgressionGenotype:
        """Return a mutated copy of ``g``."""


@dataclass(frozen=True)
class ChangeNumeral(ProgressionMutation):
    """Give one position another allowed chord (or a hold), voice-led from the one before.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = ProgressionVoicing(Voice("C5q D5q E5q"), key="C major")
    >>> g = genome.tonic(Random(0))
    >>> ChangeNumeral()(genome, g, Random(0))[0]
    ('I', 'V7', 'I')
    """

    name = "change-numeral"

    @override
    def __call__(
        self, genome: ProgressionVoicing, g: ProgressionGenotype, rng: Random
    ) -> ProgressionGenotype:
        i = rng.randrange(genome.length)
        options = [n for n in genome.numerals(i) if n != g[0][i]]
        if not options:
            return g
        n = genome.choose(i, genome.harmony(g, i - 1) if i else None, options, rng)
        if n == HOLD:
            return _replace(genome, g, i, n, _column(g, i - 1))
        prev = _column(g, i - 1) if i else None
        return _replace(genome, g, i, n, genome.voice(i, n, prev, rng))


@dataclass(frozen=True)
class Revoice(ProgressionMutation):
    """Move one free voice to another tone of its chord.

    If the voice held the chord's only root, another voice takes the root.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = ProgressionVoicing(Voice("C5w"), key="C major")
    >>> g = genome.tonic(Random(0))
    >>> Revoice()(genome, g, Random(1)) != g
    True
    """

    name = "revoice"

    @override
    def __call__(
        self, genome: ProgressionVoicing, g: ProgressionGenotype, rng: Random
    ) -> ProgressionGenotype:
        i = _chord_site(g, rng)
        if i is None:
            return g
        v = rng.randrange(genome.voices)
        col = list(_column(g, i))
        pool = [p for p in genome.candidates(v, i, g[0][i]) if p != col[v]]
        if not pool:
            return g
        col[v] = rng.choice(pool)
        return _rooted(genome, g, i, col, v, rng)


@dataclass(frozen=True)
class Invert(ProgressionMutation):
    """Put another tone of the chord in the bass (the nearest one).

    If the bass held the chord's only root, an upper voice takes the root.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = ProgressionVoicing(Voice("E5w"), key="C major")
    >>> g = genome.tonic(Random(0))
    >>> Invert()(genome, g, Random(0))[1][2][0].pitch_name != g[1][2][0].pitch_name
    True
    """

    name = "invert"

    @override
    def __call__(
        self, genome: ProgressionVoicing, g: ProgressionGenotype, rng: Random
    ) -> ProgressionGenotype:
        i = _chord_site(g, rng)
        if i is None:
            return g
        bass = genome.voices - 1
        col = list(_column(g, i))
        pool = [
            p for p in genome.candidates(bass, i, g[0][i]) if p.pitch_name != col[bass].pitch_name
        ]
        if not pool:
            return g
        col[bass] = _closest(pool, col[bass], rng)
        return _rooted(genome, g, i, col, bass, rng)


@dataclass(frozen=True)
class SmoothVoicing(ProgressionMutation):
    """Re-voice one chord from the voicing before it (see :meth:`ProgressionVoicing.voice`).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = ProgressionVoicing(Voice("C5h B4h"), key="C major")
    >>> g = genome.random(Random(5))
    >>> SmoothVoicing()(genome, g, Random(0))[0] == g[0]
    True
    """

    name = "smooth-voicing"

    @override
    def __call__(
        self, genome: ProgressionVoicing, g: ProgressionGenotype, rng: Random
    ) -> ProgressionGenotype:
        i = _chord_site(g, rng)
        if i is None:
            return g
        prev = _column(g, i - 1) if i else None
        return _replace(genome, g, i, g[0][i], genome.voice(i, g[0][i], prev, rng))


def progression_mutations() -> tuple[ProgressionMutation, ...]:
    """Return the default mutations for :class:`ProgressionVoicing`.

    Returns
    -------
    tuple of ProgressionMutation
        ChangeNumeral, Revoice, Invert and SmoothVoicing.

    Examples
    --------
    >>> [m.name for m in progression_mutations()]
    ['change-numeral', 'revoice', 'invert', 'smooth-voicing']
    """
    return (ChangeNumeral(), Revoice(), Invert(), SmoothVoicing())


@dataclass(frozen=True)
class ProgressionOnePoint:
    """Cut both parents at one position and swap tails (numerals and voicings together).

    Parameters
    ----------
    at : {"any", "beat", "bar", "phrase"}, default "any"
        Where cuts may fall (any note when the melody offers no such place).

    Examples
    --------
    >>> from musicai.score import Voice
    >>> genome = ProgressionVoicing(Voice("C5q D5q E5q F5q"), key="C major")
    >>> a, b = genome.harmonic(Random(0)), genome.harmonic(Random(1))
    >>> c, d = ProgressionOnePoint()(genome, a, b, Random(2))
    >>> c[0][0] == a[0][0] and c[0][-1] == b[0][-1]
    True
    """

    at: str = "any"
    name: ClassVar[str] = "one-point"

    def __call__(
        self,
        genome: ProgressionVoicing,
        a: ProgressionGenotype,
        b: ProgressionGenotype,
        rng: Random,
    ) -> tuple[ProgressionGenotype, ProgressionGenotype]:
        """Return the two children."""
        points = genome.cut_points(self.at) or genome.cut_points("any")
        if not points:
            return a, b
        c = rng.choice(points)

        def cross(x: ProgressionGenotype, y: ProgressionGenotype) -> ProgressionGenotype:
            numerals = x[0][:c] + y[0][c:]
            rows = tuple(rx[:c] + ry[c:] for rx, ry in zip(x[1], y[1], strict=True))
            return genome.normalize((numerals, rows))

        return cross(a, b), cross(b, a)


@dataclass(frozen=True)
class ProgressionRepair:
    """Apply :class:`~musicai.evo.Repair` to the voicings, keeping the numerals.

    Repair moves pitches by octaves and reorders voices, so every voice keeps a tone of
    its chord.

    Parameters
    ----------
    ranges, order : bool, default True
        As for :class:`~musicai.evo.Repair`.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> from musicai.theory import Pitch
    >>> genome = ProgressionVoicing(Voice("C5w"), key="C major")
    >>> crossed = (("I",), ((Pitch("E3"),), (Pitch("G4"),), (Pitch("C3"),)))
    >>> ProgressionRepair()(genome, crossed, Random(0))
    (('I',), ((Pitch('G4'),), (Pitch('E3'),), (Pitch('C3'),)))
    """

    ranges: bool = True
    order: bool = True

    def __call__(
        self, genome: ProgressionVoicing, g: ProgressionGenotype, rng: Random
    ) -> ProgressionGenotype:
        """Return the repaired genotype."""
        rows = Repair(self.ranges, self.order)(genome.base, g[1], rng)
        return genome.normalize((g[0], rows))
