"""Parts and scores: voices with names, meter, key and metadata."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any, overload

from musicai.score.notation import Measure, notate
from musicai.score.texture import Texture
from musicai.score.verticality import Verticality, iter_verticalities
from musicai.score.voice import Voice, VoiceBuilder, _as_voice
from musicai.theory._immutable import Immutable, Rational, is_exact, is_int
from musicai.theory.duration import Duration, Offset
from musicai.theory.interval import Interval
from musicai.theory.key import Key, KeyMap
from musicai.theory.meter import Meter, MeterMap

__all__ = ["Part", "Score", "ScoreBuilder"]


class Part(Immutable):
    """A named staff or instrument holding one or more voices.

    Parameters
    ----------
    voices : Voice, str or iterable of Voice or str
        The part's voice, or several voices sharing the staff.
    name : str, optional
        The part name (``"Soprano"``).
    abbreviation : str, optional
        A short name (``"S."``).

    Raises
    ------
    ValueError
        If the part has no voices.

    Examples
    --------
    >>> p = Part("C5q B4q A4h", name="Soprano")
    >>> p.name, p.voice.duration
    ('Soprano', Duration(1, 1))
    >>> (p + Interval("M2")).voice
    Voice('D5q C#5q B4h')
    """

    __slots__ = ("_abbreviation", "_name", "_voices")
    _voices: tuple[Voice, ...]
    _name: str | None
    _abbreviation: str | None

    def __init__(
        self,
        voices: Voice | str | Iterable[Voice | str],
        *,
        name: str | None = None,
        abbreviation: str | None = None,
    ) -> None:
        vs = (
            (_as_voice(voices),)
            if isinstance(voices, Voice | str)
            else tuple(_as_voice(v) for v in voices)
        )
        if not vs:
            msg = "a part needs at least one voice"
            raise ValueError(msg)
        self._set("_voices", vs)
        self._set("_name", name)
        self._set("_abbreviation", abbreviation)

    @property
    def voices(self) -> tuple[Voice, ...]:
        """The part's voices."""
        return self._voices

    @property
    def voice(self) -> Voice:
        """The part's first (usually only) voice."""
        return self._voices[0]

    @property
    def name(self) -> str | None:
        """The part name."""
        return self._name

    @property
    def abbreviation(self) -> str | None:
        """The short part name."""
        return self._abbreviation

    @property
    def duration(self) -> Duration:
        """Length of the longest voice."""
        return max(v.duration for v in self._voices)

    def with_voices(self, voices: Voice | str | Iterable[Voice | str]) -> Part:
        """Return the part with new voices and the same names.

        Parameters
        ----------
        voices : Voice, str or iterable of Voice or str
            The new voices.

        Returns
        -------
        Part
            The edited part.

        Examples
        --------
        >>> Part("C4w", name="Alto").with_voices("D4w")
        Part(['D4w'], name='Alto')
        """
        return Part(voices, name=self._name, abbreviation=self._abbreviation)

    def __add__(self, other: Interval) -> Part:
        if isinstance(other, Interval):
            return self.with_voices(v + other for v in self._voices)
        return NotImplemented

    def __sub__(self, other: Interval) -> Part:
        if isinstance(other, Interval):
            return self.with_voices(v - other for v in self._voices)
        return NotImplemented

    def __mul__(self, other: Rational) -> Part:
        if is_exact(other):
            return self.with_voices(v * other for v in self._voices)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Part):
            return self._tuple() == other._tuple()
        return NotImplemented

    def _tuple(self) -> tuple[object, ...]:
        return (self._voices, self._name, self._abbreviation)

    def __hash__(self) -> int:
        return hash((Part, self._tuple()))

    def __repr__(self) -> str:
        extra = f", name={self._name!r}" if self._name is not None else ""
        extra += f", abbreviation={self._abbreviation!r}" if self._abbreviation is not None else ""
        return f"Part({[str(v) for v in self._voices]!r}{extra})"

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_part, self._tuple())


def _rebuild_part(voices: tuple[Voice, ...], name: str | None, abbreviation: str | None) -> Part:
    return Part(voices, name=name, abbreviation=abbreviation)


def _as_meter_map(meter: MeterMap | Meter | str, pickup: Duration | None) -> MeterMap:
    if isinstance(meter, MeterMap):
        if pickup is not None and pickup != meter.pickup:
            msg = "give the pickup in the MeterMap, not as well as one"
            raise ValueError(msg)
        return meter
    return MeterMap(meter, pickup=pickup)


def _as_key_map(key: KeyMap | Key | str | None) -> KeyMap | None:
    if key is None or isinstance(key, KeyMap):
        return key
    return KeyMap(key)


class Score(Immutable):
    """A piece: parts of voices on one timeline, with meter, key and metadata.

    Measures are not stored. :meth:`measures` derives them from the
    :class:`~musicai.theory.MeterMap`, cutting notes at bar lines and tying them, so no edit can
    leave bars inconsistent.

    Parameters
    ----------
    parts : iterable of Part, Voice or str, or Texture
        The parts, top to bottom. A voice (or voice string) becomes a part of its own.
    meter : MeterMap, Meter or str, default "4/4"
        The meter, or a full meter map with pickup and changes.
    pickup : Duration, optional
        Length of a pickup bar (when ``meter`` is not already a :class:`~musicai.theory.MeterMap`).
    key : KeyMap, Key or str, optional
        The key, or a key map with key changes. ``None`` means no key is known.
    title : str, optional
        The title (stored in :attr:`metadata`).
    composer : str, optional
        The composer (stored in :attr:`metadata`).
    metadata : mapping of str to str, optional
        Further metadata (source, catalogue number, ...).

    Raises
    ------
    ValueError
        If there are no parts.

    See Also
    --------
    Texture : Voices without parts, meter or key.

    Examples
    --------
    >>> s = Score(
    ...     [Part("E5h D5h", name="Soprano"), Part("C4h B3h", name="Bass")],
    ...     meter="2/2", key="C major", title="Example",
    ... )
    >>> s
    <Score 'Example': 2 parts, 1 bar, 2/2, C major>
    >>> s["Bass"].voice
    Voice('C4h B3h')
    >>> [v.chord for v in s.verticalities()]
    [Chord('C4 E5'), Chord('B3 D5')]
    >>> (s + Interval("P4")).key_map.key
    Key('F major')
    """

    __slots__ = ("_key_map", "_metadata", "_meter_map", "_parts")
    _parts: tuple[Part, ...]
    _meter_map: MeterMap
    _key_map: KeyMap | None
    _metadata: tuple[tuple[str, str], ...]

    def __init__(
        self,
        parts: Iterable[Part | Voice | str] | Texture,
        *,
        meter: MeterMap | Meter | str = "4/4",
        pickup: Duration | None = None,
        key: KeyMap | Key | str | None = None,
        title: str | None = None,
        composer: str | None = None,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        ps = tuple(p if isinstance(p, Part) else Part(p) for p in parts)
        if not ps:
            msg = "a score needs at least one part"
            raise ValueError(msg)
        meta = dict(metadata or {})
        if title is not None:
            meta["title"] = title
        if composer is not None:
            meta["composer"] = composer
        self._set("_parts", ps)
        self._set("_meter_map", _as_meter_map(meter, pickup))
        self._set("_key_map", _as_key_map(key))
        self._set("_metadata", tuple(sorted((str(k), str(v)) for k, v in meta.items())))

    @staticmethod
    def builder(**kwargs: Any) -> ScoreBuilder:
        """Return a :class:`ScoreBuilder` (keyword arguments are as for :class:`Score`).

        Parameters
        ----------
        **kwargs
            ``meter``, ``pickup``, ``key``, ``title``, ``composer`` and ``metadata``.

        Returns
        -------
        ScoreBuilder
            An empty builder.

        Examples
        --------
        >>> b = Score.builder(meter="3/4")
        >>> b.part("Soprano").note("G4", "h.")
        VoiceBuilder(1 events, 3/4)
        >>> b.build()
        <Score: 1 part, 1 bar, 3/4>
        """
        return ScoreBuilder(**kwargs)

    # ---- properties
    @property
    def parts(self) -> tuple[Part, ...]:
        """The parts, top to bottom."""
        return self._parts

    @property
    def voices(self) -> tuple[Voice, ...]:
        """Every voice of every part, in score order."""
        return tuple(v for p in self._parts for v in p.voices)

    @property
    def texture(self) -> Texture:
        """All voices as a :class:`Texture` (dropping parts, meter and key)."""
        return Texture(self.voices)

    @property
    def meter_map(self) -> MeterMap:
        """The meter map (bars, pickup and meter changes)."""
        return self._meter_map

    @property
    def key_map(self) -> KeyMap | None:
        """The key map, or ``None`` if no key is known."""
        return self._key_map

    @property
    def key(self) -> Key | None:
        """The opening key, or ``None``."""
        return None if self._key_map is None else self._key_map.key

    @property
    def meter(self) -> Meter:
        """The opening meter."""
        return self._meter_map.meter_at(1)

    @property
    def metadata(self) -> Mapping[str, str]:
        """Read-only metadata (``title``, ``composer`` and anything else given)."""
        return MappingProxyType(dict(self._metadata))

    @property
    def title(self) -> str | None:
        """The title, if any."""
        return dict(self._metadata).get("title")

    @property
    def composer(self) -> str | None:
        """The composer, if any."""
        return dict(self._metadata).get("composer")

    @property
    def duration(self) -> Duration:
        """Length of the longest voice."""
        return max(p.duration for p in self._parts)

    @property
    def bar_count(self) -> int:
        """Number of bars, counting a pickup bar."""
        return self._meter_map.bar_count(self.duration)

    # ---- views
    def verticalities(self) -> tuple[Verticality, ...]:
        """Return the vertical slices between consecutive onsets in any voice.

        Returns
        -------
        tuple of Verticality
            In time order, each with its beat strength and key.

        Examples
        --------
        >>> s = Score(["C5q D5q E5h", "A3h G3h"], meter="4/4", key="C major")
        >>> [(v.beat_strength, v.attacks) for v in s.verticalities()]
        [(0, (True, True)), (2, (True, False)), (1, (True, True))]
        """
        return tuple(
            iter_verticalities(self.voices, meter_map=self._meter_map, key_map=self._key_map)
        )

    def measures(self, first: int | None = None, last: int | None = None) -> tuple[Measure, ...]:
        """Return the score written out bar by bar.

        Notes are cut at bar lines and tied, each piece is written with
        :meth:`~musicai.theory.Meter.spell`, and voices shorter than the score are padded with
        rests.

        Parameters
        ----------
        first, last : int, optional
            Bar numbers of the first and last bar to return (inclusive). Default all.

        Returns
        -------
        tuple of Measure
            The measures.

        Examples
        --------
        >>> s = Score(["C4h. D4h. E4h"], meter="4/4")
        >>> for m in s.measures():
        ...     print(m.number, [(str(e.value), e.tie and e.tie.value) for e in m.voices[0]])
        1 [('h.', None), ('q', 'start')]
        2 [('h', 'stop'), ('h', None)]
        """
        ms = notate(self.voices, self._meter_map, self._key_map, self.duration)
        return tuple(
            m
            for m in ms
            if (first is None or m.number >= first) and (last is None or m.number <= last)
        )

    def bars(self, first: int, last: int | None = None) -> Score:
        """Return the bars ``first`` to ``last`` (inclusive) as a new score.

        Parameters
        ----------
        first : int
            The first bar (0 keeps the pickup).
        last : int, optional
            The last bar. Default the end of the score.

        Returns
        -------
        Score
            A score starting at the given bar, with the meter and key in force there.
            Bars past the end of the score are empty, as in slicing.

        Raises
        ------
        ValueError
            If a bar number is negative or not an integer.

        Examples
        --------
        >>> s = Score(["C4w D4w E4w F4w"], key="C major")
        >>> s.bars(2, 3).parts[0].voice
        Voice('D4w E4w')
        >>> s.bars(9).duration
        Duration(0, 1)
        """
        for name, bar in (("first", first), ("last", last)):
            if bar is not None and (not is_int(bar) or bar < 0):
                msg = f"{name} must be a bar number (0 or more), not {bar!r}"
                raise ValueError(msg)
        mm = self._meter_map
        finish = Offset(0) + self.duration
        start = min(mm.bar_start(first), finish) if first > 0 else Offset(0)
        end = finish if last is None else max(start, min(mm.bar_start(last + 1), finish))
        parts = [p.with_voices(v.between(start, end) for v in p.voices) for p in self._parts]
        return Score(
            parts,
            meter=mm.starting_at(first),
            key=None if self._key_map is None else self._key_map.shifted(start),
            metadata=dict(self._metadata),
        )

    # ---- editing
    def with_parts(self, parts: Iterable[Part | Voice | str]) -> Score:
        """Return the score with new parts and the same meter, key and metadata.

        Parameters
        ----------
        parts : iterable of Part, Voice or str
            The new parts.

        Returns
        -------
        Score
            The edited score.

        Examples
        --------
        >>> Score(["C4w"], title="T").with_parts(["D4w", "B3w"])
        <Score 'T': 2 parts, 1 bar, 4/4>
        """
        return Score(parts, meter=self._meter_map, key=self._key_map, metadata=dict(self._metadata))

    def with_voice(self, index: int, voice: Voice | str) -> Score:
        """Return the score with one voice replaced, counting voices in score order.

        Parameters
        ----------
        index : int
            Index into :attr:`voices`.
        voice : Voice or str
            The replacement.

        Returns
        -------
        Score
            The edited score.

        Examples
        --------
        >>> s = Score(["C5w", "E4w"]).with_voice(1, "G4w")
        >>> s.voices[1]
        Voice('G4w')
        """
        n = len(self.voices)
        if not -n <= index < n:
            msg = f"voice index {index} out of range for {n} voices"
            raise IndexError(msg)
        index %= n
        new = _as_voice(voice)
        parts: list[Part] = []
        k = 0
        for p in self._parts:
            vs = list(p.voices)
            for j in range(len(vs)):
                if k == index:
                    vs[j] = new
                k += 1
            parts.append(p.with_voices(vs))
        return self.with_parts(parts)

    def with_metadata(self, **metadata: str) -> Score:
        """Return the score with metadata entries added or replaced.

        Parameters
        ----------
        **metadata : str
            Entries such as ``title="..."``.

        Returns
        -------
        Score
            The edited score.

        Examples
        --------
        >>> Score(["C4w"]).with_metadata(title="Hymn").title
        'Hymn'
        """
        meta = dict(self._metadata)
        meta.update(metadata)
        return Score(self._parts, meter=self._meter_map, key=self._key_map, metadata=meta)

    # ---- export (optional dependencies)
    def to_musicxml(self, path: str | Path | None = None) -> str:
        """Write the score as MusicXML (no extra dependencies).

        Parameters
        ----------
        path : str or Path, optional
            A file to write as well.

        Returns
        -------
        str
            The MusicXML document.

        Examples
        --------
        >>> xml = Score(["C4w"], title="One note").to_musicxml()
        >>> "<score-partwise" in xml
        True
        """
        from musicai.io.musicxml import to_musicxml  # noqa: PLC0415

        return to_musicxml(self, path)

    def to_music21(self) -> Any:
        """Convert the score to a ``music21`` stream (requires ``music21``).

        Returns
        -------
        music21.stream.Score
            The converted score.

        Examples
        --------
        >>> m21 = Score(["C4w"]).to_music21()     # doctest: +SKIP
        """
        from musicai.io.music21 import to_music21  # noqa: PLC0415

        return to_music21(self)

    def to_svg(self, **options: Any) -> list[str]:
        """Engrave the score with Verovio (requires ``verovio``).

        Parameters
        ----------
        **options
            Verovio toolkit options (``pageWidth``, ``scale``, ...).

        Returns
        -------
        list of str
            One SVG document per page.

        Examples
        --------
        >>> svg = Score(["C4w"]).to_svg()[0]   # doctest: +SKIP
        """
        from musicai.io.render import to_svg  # noqa: PLC0415

        return to_svg(self, **options)

    def _repr_svg_(self) -> str | None:  # pragma: no cover - notebook hook
        try:
            return self.to_svg()[0]
        except ImportError:
            return None

    # ---- operators
    @overload
    def __getitem__(self, index: int | str) -> Part: ...
    @overload
    def __getitem__(self, index: slice) -> tuple[Part, ...]: ...
    def __getitem__(self, index: int | str | slice) -> Part | tuple[Part, ...]:
        if isinstance(index, str):
            for p in self._parts:
                if p.name == index:
                    return p
            raise KeyError(index)
        return self._parts[index]

    def __len__(self) -> int:
        return len(self._parts)

    def __iter__(self) -> Iterator[Part]:
        return iter(self._parts)

    def __add__(self, other: object) -> Score:
        if isinstance(other, Interval):
            return Score(
                [p + other for p in self._parts],
                meter=self._meter_map,
                key=None if self._key_map is None else self._key_map + other,
                metadata=dict(self._metadata),
            )
        if isinstance(other, Score):
            return _join(self, other)
        return NotImplemented

    def __sub__(self, other: Interval) -> Score:
        if isinstance(other, Interval):
            return self + (-other)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Score):
            return self._tuple() == other._tuple()
        return NotImplemented

    def _tuple(self) -> tuple[object, ...]:
        return (self._parts, self._meter_map, self._key_map, self._metadata)

    def __hash__(self) -> int:
        return hash((Score, self._tuple()))

    def __repr__(self) -> str:
        title = f" {self.title!r}" if self.title else ""
        n, b = len(self._parts), self.bar_count
        key = f", {self.key}" if self.key is not None else ""
        return (
            f"<Score{title}: {n} part{'s' * (n != 1)}, {b} bar{'s' * (b != 1)}, {self.meter}{key}>"
        )

    def __reduce__(self) -> tuple[object, ...]:
        return (_rebuild_score, self._tuple())


def _rebuild_score(
    parts: tuple[Part, ...],
    meter_map: MeterMap,
    key_map: KeyMap | None,
    metadata: tuple[tuple[str, str], ...],
) -> Score:
    return Score(parts, meter=meter_map, key=key_map, metadata=dict(metadata))


def _join(a: Score, b: Score) -> Score:
    """Concatenate two scores at a bar line (internal; ``a + b``)."""
    if len(a.parts) != len(b.parts) or any(
        len(p.voices) != len(q.voices) for p, q in zip(a.parts, b.parts, strict=True)
    ):
        msg = "scores must have the same parts and voices to be joined"
        raise ValueError(msg)
    if b.meter_map.pickup:
        msg = "cannot append a score that starts with a pickup"
        raise ValueError(msg)
    length = a.duration
    end = Offset(0) + length
    bar, pos = a.meter_map.locate(end)
    if pos:
        msg = f"the first score must end on a bar line (it ends inside bar {bar})"
        raise ValueError(msg)
    am = a.meter_map
    changes: dict[int, Meter] = dict(am.changes)
    for bb, m in ((1, b.meter_map.meter_at(1)), *b.meter_map.changes):
        changes[bar + bb - 1] = m
    first = am.meter_at(1)
    changes = {k: m for k, m in changes.items() if k >= 2}
    meter = MeterMap(first, pickup=am.pickup, changes=changes)
    key: KeyMap | None = a.key_map
    if b.key_map is not None:
        # A first score without a key takes the key the second one starts in.
        kc: dict[Offset, Key] = {} if a.key_map is None else dict(a.key_map.changes)
        if a.key_map is not None:
            kc[end] = b.key_map.key
        for o, k in b.key_map.changes:
            kc[end + (o - Offset(0))] = k
        key = KeyMap(b.key_map.key if a.key_map is None else a.key_map.key, changes=kc)
    parts = [
        p.with_voices(v.padded(length) + w for v, w in zip(p.voices, q.voices, strict=True))
        for p, q in zip(a.parts, b.parts, strict=True)
    ]
    return Score(parts, meter=meter, key=key, metadata=dict(a._metadata))


class ScoreBuilder:
    """A mutable helper that builds a :class:`Score` part by part.

    Parameters
    ----------
    **kwargs
        Passed on to :class:`Score` (``meter``, ``pickup``, ``key``, ``title``, ...).

    Examples
    --------
    >>> b = ScoreBuilder(meter="4/4", key="G major")
    >>> _ = b.part("Soprano").note("B4", "h").note("A4", "h")
    >>> _ = b.part("Bass").note("G2", "h").note("D3", "h")
    >>> b.build()["Bass"].voice
    Voice('G2h D3h')
    """

    def __init__(self, **kwargs: Any) -> None:
        self._kwargs = kwargs
        self._parts: dict[str, VoiceBuilder] = {}

    def part(self, name: str) -> VoiceBuilder:
        """Return the voice builder of a named part, creating the part if needed.

        Parameters
        ----------
        name : str
            The part name.

        Returns
        -------
        VoiceBuilder
            The part's builder; append events to it.

        Examples
        --------
        >>> b = ScoreBuilder()
        >>> b.part("Alto") is b.part("Alto")
        True
        """
        if name not in self._parts:
            self._parts[name] = VoiceBuilder()
        return self._parts[name]

    def build(self) -> Score:
        """Return the frozen score.

        Returns
        -------
        Score
            One part per name, in the order the parts were first used.

        Examples
        --------
        >>> b = ScoreBuilder(title="Hymn")
        >>> _ = b.part("Tenor").rest("w")
        >>> b.build()
        <Score 'Hymn': 1 part, 1 bar, 4/4>
        """
        return Score([Part(vb.build(), name=n) for n, vb in self._parts.items()], **self._kwargs)
