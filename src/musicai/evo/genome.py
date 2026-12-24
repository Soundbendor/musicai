"""Genomes: how a score is encoded for evolution."""

from __future__ import annotations

from collections.abc import Sequence
from random import Random
from typing import Protocol, TypeVar, runtime_checkable

from musicai.score.events import Event, Note, Rest
from musicai.score.ranges import SATB, VoiceRange
from musicai.score.score import Part, Score
from musicai.score.voice import Voice
from musicai.theory.duration import Duration, Offset
from musicai.theory.interval import Interval
from musicai.theory.key import Key
from musicai.theory.pitch import Pitch, PitchName

__all__ = ["FixedRhythmVoices", "Genome", "Genotype"]

G = TypeVar("G")

#: Genotype of :class:`FixedRhythmVoices`: one tuple of pitches per free voice.
Genotype = tuple[tuple[Pitch, ...], ...]


@runtime_checkable
class Genome(Protocol[G]):
    """What a genetic algorithm needs to know about a representation.

    A genome turns genotypes (plain immutable values, cheap to copy, hash and compare)
    into scores and back, and draws random genotypes for the first generation.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> isinstance(FixedRhythmVoices(Voice("C5w")), Genome)
    True
    """

    def random(self, rng: Random) -> G:
        """Return a random genotype.

        Parameters
        ----------
        rng : random.Random
            The random source.

        Returns
        -------
        object
            A genotype.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> g = FixedRhythmVoices(Voice("C5h D5h"), key="C major")
        >>> len(g.random(Random(0))[0])
        2
        """
        ...

    def decode(self, genotype: G) -> Score:
        """Return the score a genotype stands for.

        Parameters
        ----------
        genotype : object
            A genotype.

        Returns
        -------
        Score
            The score.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> g = FixedRhythmVoices(Voice("C5w"), key="C major")
        >>> g.decode(g.tonic(Random(0))).bar_count
        1
        """
        ...

    def encode(self, score: Score) -> G:
        """Return the genotype closest to a score.

        Parameters
        ----------
        score : Score
            A score.

        Returns
        -------
        object
            The genotype.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> g = FixedRhythmVoices(Voice("C5w"), key="C major")
        >>> x = g.tonic(Random(0))
        >>> g.encode(g.decode(x)) == x
        True
        """
        ...


class FixedRhythmVoices:
    """Lower voices on a given melody's rhythm: the chorale-harmonization genome.

    The melody (the template's top voice) is fixed. Every other voice has one pitch per
    melody note, with the melody's durations, fermatas and rests, so a genotype is a tuple
    of pitch tuples, one per free voice. Pitches are drawn from the key in force at each
    note (harmonic minor in minor keys) within each voice's range.

    Parameters
    ----------
    template : Score or Voice
        The melody. A score gives its top voice, meter, keys and metadata; a voice is used
        with ``meter`` and ``key``.
    ranges : sequence of VoiceRange, default (ALTO, TENOR, BASS)
        One range per free voice, top to bottom.
    names : sequence of str, optional
        Part names for the free voices (default from the ranges, capitalized).
    meter : str, default "4/4"
        Meter of the melody, used only when ``template`` is a voice.
    key : Key or str, optional
        Key of the melody, used only when ``template`` is a voice.
    pickup : Duration, optional
        Pickup length, used only when ``template`` is a voice.

    Raises
    ------
    ValueError
        If the melody has chords or has no notes, if no range is given, if the names do
        not match the ranges, or if a range holds no tone of a key of the melody.

    See Also
    --------
    default_mutations : Operators for this genome.

    Notes
    -----
    Donnelly and Sheppard (2011) evolved all four voices, rhythm included, from C-major
    chords. Fixing the melody's rhythm for the lower voices makes the search a pure
    harmonization problem with a fixed-length genotype, so every crossover point lines up.

    Examples
    --------
    >>> from musicai.score import Voice
    >>> g = FixedRhythmVoices(Voice("E4q D4q C4h^"), key="C major")
    >>> g.length, len(g.ranges)
    (3, 3)
    >>> geno = g.tonic(Random(0))
    >>> s = g.decode(geno)
    >>> [p.name for p in s.parts], str(s.voices[0])
    (['Soprano', 'Alto', 'Tenor', 'Bass'], 'E4q D4q C4h^')
    >>> g.encode(s) == geno
    True
    """

    def __init__(
        self,
        template: Score | Voice,
        *,
        ranges: Sequence[VoiceRange] = SATB[1:],
        names: Sequence[str] | None = None,
        meter: str = "4/4",
        key: Key | str | None = None,
        pickup: Duration | None = None,
    ) -> None:
        if isinstance(template, Voice):
            template = Score([Part(template, name="Soprano")], meter=meter, key=key, pickup=pickup)
        melody = template.voices[0]
        if any(not isinstance(e, Note | Rest) for e in melody):
            msg = "the melody must hold only notes and rests"
            raise ValueError(msg)
        self._template = template
        self._melody = melody
        self._ranges = tuple(ranges)
        self._names = (
            tuple(names)
            if names is not None
            else tuple(
                (r.name or f"Voice {k + 2}").capitalize() for k, r in enumerate(self._ranges)
            )
        )
        if not self._ranges:
            msg = "give at least one range (one per free voice)"
            raise ValueError(msg)
        if len(self._names) != len(self._ranges):
            msg = "give one name per range"
            raise ValueError(msg)
        timed = [(o, e) for o, e in melody.timed() if isinstance(e, Note)]
        if not timed:
            msg = "the melody has no notes"
            raise ValueError(msg)
        self._offsets = tuple(o for o, _ in timed)
        self._notes: tuple[Note, ...] = tuple(e for _, e in timed)
        km = template.key_map
        self._keys = tuple(
            km.key_at(o) if km is not None else Key("C major") for o in self._offsets
        )
        cache: dict[tuple[int, Key], tuple[Pitch, ...]] = {}
        table = []
        for v, rng in enumerate(self._ranges):
            row = []
            for k in self._keys:
                if (v, k) not in cache:
                    cache[v, k] = rng.pitches(k)
                    if not cache[v, k]:
                        msg = f"range {rng!r} of free voice {v} holds no pitch of {k}"
                        raise ValueError(msg)
                row.append(cache[v, k])
            table.append(tuple(row))
        self._candidates = tuple(table)
        mm = template.meter_map
        self._bar_starts = frozenset(
            i for i, o in enumerate(self._offsets) if mm.locate(o)[1].value == 0
        )
        self._beats = frozenset(
            i
            for i, o in enumerate(self._offsets)
            if mm.meter_at(mm.locate(o)[0]).is_beat(mm.locate(o)[1])
        )
        self._phrase_starts = frozenset(i + 1 for i, n in enumerate(self._notes[:-1]) if n.fermata)

    # ---------------------------------------------------------------- description
    @property
    def template(self) -> Score:
        """The score the melody came from."""
        return self._template

    @property
    def melody(self) -> Voice:
        """The fixed top voice."""
        return self._melody

    @property
    def ranges(self) -> tuple[VoiceRange, ...]:
        """The free voices' ranges, top to bottom."""
        return self._ranges

    @property
    def length(self) -> int:
        """The number of melody notes (genes per free voice)."""
        return len(self._notes)

    @property
    def voices(self) -> int:
        """The number of free voices."""
        return len(self._ranges)

    @property
    def offsets(self) -> tuple[Offset, ...]:
        """The onset of each melody note."""
        return self._offsets

    @property
    def melody_pitches(self) -> tuple[Pitch, ...]:
        """The melody's pitch at each gene position."""
        return tuple(n.pitch for n in self._notes)

    def key(self, i: int) -> Key:
        """Return the key in force at gene position ``i``.

        Parameters
        ----------
        i : int
            A gene position.

        Returns
        -------
        Key
            The key (C major when the template has none).

        Examples
        --------
        >>> from musicai.score import Voice
        >>> FixedRhythmVoices(Voice("A4w"), key="a minor").key(0)
        Key('A minor')
        """
        return self._keys[i]

    def candidates(self, voice: int, i: int) -> tuple[Pitch, ...]:
        """Return the pitches free voice ``voice`` may take at position ``i``, lowest first.

        Parameters
        ----------
        voice : int
            A free voice (0 is the voice below the melody).
        i : int
            A gene position.

        Returns
        -------
        tuple of Pitch
            The scale tones of the local key in the voice's range.

        Examples
        --------
        >>> from musicai.score import Voice, VoiceRange
        >>> g = FixedRhythmVoices(Voice("A4w"), key="a minor",
        ...                       ranges=[VoiceRange("E4", "A4")], names=["Alto"])
        >>> [str(p) for p in g.candidates(0, 0)]
        ['E4', 'F4', 'G#4', 'A4']
        """
        return self._candidates[voice][i]

    def cut_points(self, at: str = "any") -> tuple[int, ...]:
        """Return the gene positions where a crossover may cut (the second part starts there).

        Parameters
        ----------
        at : {"any", "beat", "bar", "phrase"}
            Any note, notes on a beat, notes on a downbeat, or the note after a fermata.

        Returns
        -------
        tuple of int
            Positions in ``1 .. length - 1``; empty if the melody offers none.

        Raises
        ------
        ValueError
            For an unknown ``at``.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> g = FixedRhythmVoices(Voice("C4h D4q E4q F4h^ G4h"), key="C major")
        >>> g.cut_points("any"), g.cut_points("bar"), g.cut_points("phrase")
        ((1, 2, 3, 4), (3,), (4,))
        """
        pool = {
            "any": set(range(1, self.length)),
            "beat": self._beats,
            "bar": self._bar_starts,
            "phrase": self._phrase_starts,
        }
        if at not in pool:
            msg = f"at must be one of {sorted(pool)}, got {at!r}"
            raise ValueError(msg)
        return tuple(sorted(i for i in pool[at] if 0 < i < self.length))

    # ---------------------------------------------------------------- genotypes
    def random(self, rng: Random) -> Genotype:
        """Return a genotype with every pitch drawn uniformly from its candidates.

        Parameters
        ----------
        rng : random.Random
            The random source.

        Returns
        -------
        Genotype
            A random genotype.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> g = FixedRhythmVoices(Voice("C5h D5h"), key="C major")
        >>> all(p in g.candidates(v, i) for v, row in enumerate(g.random(Random(0)))
        ...     for i, p in enumerate(row))
        True
        """
        return tuple(tuple(rng.choice(c) for c in self._candidates[v]) for v in range(self.voices))

    def tonic(self, rng: Random) -> Genotype:
        """Return a genotype of tonic-triad tones, as the 2011 GA started from C-major chords.

        Parameters
        ----------
        rng : random.Random
            The random source (which chord tone each voice takes).

        Returns
        -------
        Genotype
            Every free voice holds a random tone of the local tonic triad, in range.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> g = FixedRhythmVoices(Voice("E5w"), key="C major")
        >>> sorted({p.name[0] for row in g.tonic(Random(0)) for p in row}) <= ['C', 'E', 'G']
        True
        """
        rows = []
        for v in range(self.voices):
            row = []
            for i, key in enumerate(self._keys):
                tones = _triad_names(key, 1)
                pool = [p for p in self._candidates[v][i] if p.pitch_name in tones]
                row.append(rng.choice(pool or self._candidates[v][i]))
            rows.append(tuple(row))
        return tuple(rows)

    def harmonic(self, rng: Random) -> Genotype:
        """Return a genotype where each position voices a diatonic triad containing the melody note.

        Parameters
        ----------
        rng : random.Random
            The random source.

        Returns
        -------
        Genotype
            At each position a triad of the key that holds the melody note is chosen at
            random, and each free voice takes a random tone of it in range (the bass
            prefers the root). A smarter start than :meth:`random`.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> from musicai.theory import Chord
        >>> g = FixedRhythmVoices(Voice("E5w"), key="C major")
        >>> x = g.harmonic(Random(4))
        >>> Chord([Pitch("E5"), *(row[0] for row in x)]).quality is not None
        True
        """
        rows: list[list[Pitch]] = [[] for _ in range(self.voices)]
        for i, (key, note) in enumerate(zip(self._keys, self._notes, strict=True)):
            degrees = [d for d in range(1, 8) if note.pitch.pitch_name in _triad_names(key, d)]
            tones = _triad_names(key, rng.choice(degrees)) if degrees else _triad_names(key, 1)
            for v in range(self.voices):
                cands = self._candidates[v][i]
                if v == self.voices - 1:
                    root = [p for p in cands if p.pitch_name == next(iter(tones))]
                    pool = root or [p for p in cands if p.pitch_name in tones]
                else:
                    pool = [p for p in cands if p.pitch_name in tones]
                rows[v].append(rng.choice(pool or list(cands)))
        return tuple(tuple(r) for r in rows)

    def decode(self, genotype: Genotype) -> Score:
        """Return the four-part score of a genotype.

        Parameters
        ----------
        genotype : Genotype
            One pitch tuple per free voice, each of length :attr:`length`.

        Returns
        -------
        Score
            The melody's part followed by one part per free voice, with the template's
            meter, keys and metadata.

        Raises
        ------
        ValueError
            If the genotype has the wrong shape.

        Examples
        --------
        >>> from musicai.score import Voice
        >>> g = FixedRhythmVoices(Voice("E5h D5h^"), key="C major")
        >>> s = g.decode(((Pitch("G4"), Pitch("G4")), (Pitch("C4"), Pitch("B3")),
        ...               (Pitch("C3"), Pitch("G2"))))
        >>> str(s.voices[3])
        'C3h G2h^'
        """
        if len(genotype) != self.voices or any(len(r) != self.length for r in genotype):
            msg = f"expected {self.voices} voices of {self.length} pitches"
            raise ValueError(msg)
        parts = [self._template.parts[0].with_voices([self._melody])]
        for row, name in zip(genotype, self._names, strict=True):
            events: list[Event] = []
            it = iter(row)
            for e in self._melody:
                if isinstance(e, Note):
                    events.append(Note(next(it), e.duration, fermata=e.fermata))
                else:
                    events.append(e)
            parts.append(Part(Voice(events), name=name))
        t = self._template
        return Score(parts, meter=t.meter_map, key=t.key_map, metadata=dict(t.metadata))

    def encode(self, score: Score) -> Genotype:
        """Return the lower voices of a score sampled at each melody onset.

        Parameters
        ----------
        score : Score
            A score whose voices after the first are the free voices (as many as
            :attr:`voices`).

        Returns
        -------
        Genotype
            The sounding pitch of each free voice at each melody onset (the top of a
            chord; at a rest, the previous pitch). Figuration between melody notes is
            lost, so encoding Bach's own lower voices is a projection.

        Raises
        ------
        ValueError
            If the score has too few voices, or a voice is silent at the first onset.

        Examples
        --------
        >>> from musicai.score import Score, Voice
        >>> g = FixedRhythmVoices(Voice("E5h D5h"), key="C major")
        >>> bach = Score(Voice("E5h D5h") | Voice("G4h G4h") | Voice("C4q D4q B3h")
        ...              | Voice("C3h G2h"))
        >>> g.encode(bach)[1]          # the tenor's passing D4 is not sampled
        (Pitch('C4'), Pitch('B3'))
        """
        voices = score.voices[1:]
        if len(voices) < self.voices:
            msg = f"the score has {len(voices)} lower voices, expected {self.voices}"
            raise ValueError(msg)
        rows = []
        for v in voices[: self.voices]:
            row: list[Pitch] = []
            for off in self._offsets:
                e = v.at(off)
                ps = () if e is None else e.pitches
                if ps:
                    row.append(max(ps, key=lambda p: p.semitones))
                elif row:
                    row.append(row[-1])
                else:
                    msg = "a lower voice is silent at the first melody note"
                    raise ValueError(msg)
            rows.append(tuple(row))
        return tuple(rows)

    def __repr__(self) -> str:
        return f"FixedRhythmVoices({self.length} notes, {self.voices} free voices)"


def _triad_names(key: Key, degree: int) -> tuple[PitchName, ...]:
    """Return the triad on a scale degree (harmonic minor's raised seventh in minor), root first."""
    names = list(key.scale.pitch_names)
    if key.mode.name == "MINOR":
        names[6] = key.tonic + Interval("M7")
    i = degree - 1
    return (names[i], names[(i + 2) % 7], names[(i + 4) % 7])
