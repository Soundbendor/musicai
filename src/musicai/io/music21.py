"""Conversion to and from music21, and access to its Bach chorale corpus.

Requires the optional dependency ``music21`` (``pip install musicai[io]``).

Import keeps the *written* music: tied notes become one longer note and consecutive rests
one longer rest (ties and rest splits are re-derived on export), grace notes are dropped,
repeats are not expanded, trailing rests are dropped (measures pad every voice to the end
of the score) and only the first verse of the lyrics is kept. A chord tied in
only some of its notes is struck again. Durations are converted from music21 quarter lengths to
whole notes.
"""

from __future__ import annotations

from collections.abc import Iterator
from fractions import Fraction
from typing import Any

from musicai.score.events import Articulation, ChordEvent, Event, Note, Rest
from musicai.score.score import Part, Score
from musicai.score.voice import Voice
from musicai.theory.duration import Duration, Offset
from musicai.theory.key import Key, KeyMap, Mode
from musicai.theory.meter import Meter, MeterMap, TimeSignature, TimeSymbol
from musicai.theory.pitch import Accidental, Pitch, PitchName, Step

__all__ = ["chorales", "from_music21", "load_chorale", "to_music21"]

_ARTICULATIONS = {
    "Accent": Articulation.ACCENT,
    "StrongAccent": Articulation.MARCATO,
    "Staccato": Articulation.STACCATO,
    "Staccatissimo": Articulation.STACCATISSIMO,
    "Tenuto": Articulation.TENUTO,
    "DetachedLegato": Articulation.DETACHED_LEGATO,
    "Spiccato": Articulation.SPICCATO,
    "Stress": Articulation.STRESS,
    "Unstress": Articulation.UNSTRESS,
}
_MODES = {m.name.lower(): m for m in Mode}


def _require() -> Any:
    try:
        import music21  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - depends on the environment
        msg = "music21 is needed for this; install it with `pip install musicai[io]`"
        raise ImportError(msg) from exc
    return music21


#: Denominators of notatable quarter lengths: powers of two up to 64 times small tuplet factors.
_GRID = tuple(2**k * t for k in range(7) for t in (1, 3, 5, 7))


def _frac(ql: float | Fraction) -> Fraction:
    """Return a music21 quarter length (float or Fraction) as an exact Fraction.

    music21 gives exact Fractions for tuplets and floats for binary values. A float whose
    exact value has a larger denominator than any notatable value (music21 produces these
    when it rescales an overfull bar, e.g. 1365/1024 for 4/3) is snapped to the nearest
    value on the notation grid, the simplest within 1/1024 of a quarter (audit finding I2);
    a float with no such neighbor is kept exactly.
    """
    f = Fraction(ql)
    # Real binary values reduce to small numerators (dotted values: 3, 7, 15, ...).
    if isinstance(ql, Fraction) or f.denominator <= 64 or f.numerator <= 63:
        return f.limit_denominator(1 << 16) if f.denominator > 1 << 16 else f
    for d in sorted(_GRID):  # the simplest value within 1/1024 of a quarter
        x = Fraction(round(f * d), d)
        if abs(x - f) <= Fraction(1, 1024):
            return x
    return f


def _pitch(p: Any) -> Pitch:
    alter = Fraction(p.accidental.alter).limit_denominator(8) if p.accidental is not None else 0
    return Pitch(Step[p.step], int(p.octave), Accidental.from_alter(alter))


def _marks(n: Any) -> dict[str, Any]:
    arts = frozenset(
        _ARTICULATIONS[type(a).__name__]
        for a in n.articulations
        if type(a).__name__ in _ARTICULATIONS
    )
    fermata = any(type(e).__name__ == "Fermata" for e in n.expressions)
    lyric = None
    if n.lyrics:
        first = min(n.lyrics, key=lambda ly: ly.number or 0)
        lyric = first.rawText or None
    return {"articulations": arts, "fermata": fermata, "lyric": lyric}


def _event(n: Any, d: Duration) -> Event:
    """Convert one music21 note, chord or rest of length ``d``."""
    if n.isRest:
        return Rest(d, fermata=_marks(n)["fermata"])
    if n.isChord:
        # A doubled pitch (two voices of one staff in unison) counts once, and a chord
        # left with one pitch is a note.
        pitches = list(dict.fromkeys(_pitch(p) for p in n.pitches))
        if len(pitches) > 1:
            return ChordEvent(pitches, d, **_marks(n))
        return Note(pitches[0], d, **_marks(n))
    return Note(_pitch(n.pitch), d, **_marks(n))


def _extend(first: Event, more: Event) -> Event:
    """Join a tied continuation onto the note it continues (a fermata on either is kept)."""
    merged = first.with_duration(first.duration + more.duration)
    if isinstance(merged, Note | ChordEvent) and isinstance(more, Note | ChordEvent):
        return merged._replace(fermata=merged.fermata or more.fermata)
    return merged


def _voice_from_stream(stream: Any) -> tuple[Voice, int]:
    """Read one monophonic music21 stream into a Voice. Returns (voice, grace notes dropped)."""
    events: list[Event] = []
    pos = Fraction(0)
    dropped = 0
    held: Event | None = None  # a tied note waiting for its continuation
    items = list(stream.flatten().notesAndRests)
    starts = [_frac(n.offset) / 4 for n in items]
    for k, n in enumerate(items):
        ql = _frac(n.duration.quarterLength)
        start = starts[k]
        if n.isRest and ql > 0:
            # music21 can stretch a whole rest to fill a longer bar (e.g. before a chord in
            # 5/4); a rest never runs past the next event's start (audit finding I1).
            after = [t for t in starts[k + 1 :] if t > start]
            if after:
                ql = min(ql, (min(after) - start) * 4)
        if ql == 0 or start < pos:  # grace note, or an overlap inside one voice
            dropped += ql == 0
            continue
        tie = n.tie.type if n.tie is not None else None
        event = _event(n, Duration(ql / 4))
        if held is not None and not (
            start == pos and tie in ("stop", "continue") and held.pitches == event.pitches
        ):
            events.append(held)
            held = None
        if start > pos:
            events.append(Rest(Duration(start - pos)))
        if held is not None:
            event = _extend(held, event)
            held = None
        if tie in ("start", "continue") and not n.isRest:
            held = event
        else:
            events.append(event)
        pos = start + ql / 4
    if held is not None:
        events.append(held)
    while events and isinstance(events[-1], Rest) and not events[-1].fermata:
        events.pop()  # trailing rests are implied: measures pad every voice to the end
    return Voice(events).merge_rests(), dropped


def _parts_of(m21: Any) -> list[Any]:
    """Return the parts of a music21 score, or the stream itself if it has none."""
    parts = list(getattr(m21, "parts", None) or [])
    return parts or [m21]


def _time_signature(ts: Any) -> Meter:
    sym = {"common": TimeSymbol.COMMON, "cut": TimeSymbol.CUT}.get(
        ts.symbol or "", TimeSymbol.NORMAL
    )
    ratio = str(ts.ratioString)
    terms = [t.split("/") for t in ratio.split("+")]
    if len(terms) > 1 and all(len(t) == 2 and t[1] == terms[0][1] for t in terms):
        # music21 writes an additive meter as "3/8+2/8"; MusicAI writes "3+2/8".
        ratio = "+".join(t[0] for t in terms) + "/" + terms[0][1]
    parsed = TimeSignature.parse(ratio)
    return Meter(TimeSignature(parsed.parts, parsed.denominator, sym))


def _meter_map(part: Any) -> MeterMap:
    measures = list(part.getElementsByClass("Measure"))
    first_ts = None
    changes: dict[int, Meter] = {}
    pickup = Duration(0)
    has_pickup = False
    for i, m in enumerate(measures):
        ts = m.timeSignature
        if i == 0:
            first_ts = ts or m.getContextByClass("TimeSignature")
            meter = _time_signature(first_ts) if first_ts is not None else Meter("4/4")
            length = Duration(_frac(m.duration.quarterLength) / 4)
            # A short bar is a pickup only if another bar follows (or it is numbered 0):
            # music21 also sets paddingLeft on a lone incomplete bar.
            follows = len(measures) > 1 or m.number == 0
            if follows and (m.paddingLeft or Duration(0) < length < meter.bar_duration):
                has_pickup = True
                pickup = length
            continue
        if ts is not None:
            bar = i if has_pickup else i + 1
            changes[bar] = _time_signature(ts)
    if not measures:
        # A part without measures: take the first time signature in the stream.
        first_ts = next(iter(part.recurse().getElementsByClass("TimeSignature")), None)
    if first_ts is None:
        return MeterMap("4/4", pickup=pickup)
    return MeterMap(_time_signature(first_ts), pickup=pickup, changes=changes)


def _key_from_signature(fifths: int, final_bass: Pitch | None) -> Key:
    """Choose the mode whose tonic is the final bass note, defaulting to major."""
    if final_bass is not None:
        for mode in (
            Mode.MAJOR,
            Mode.MINOR,
            Mode.DORIAN,
            Mode.MIXOLYDIAN,
            Mode.PHRYGIAN,
            Mode.LYDIAN,
        ):
            k = Key.from_signature(fifths, mode)
            if k.tonic == final_bass.pitch_name:
                return k
    return Key.from_signature(fifths)


def _key_map(m21score: Any, final_bass: Pitch | None, *, modal: bool = False) -> KeyMap | None:
    music21 = _require()
    m21parts = _parts_of(m21score)
    first_part = m21parts[0]
    sigs = list(first_part.recurse().getElementsByClass(music21.key.KeySignature))
    if not sigs:
        return None
    keys: list[tuple[Fraction, Key]] = []
    for ks in sigs:
        off = _frac(ks.getOffsetInHierarchy(first_part)) / 4
        if isinstance(ks, music21.key.Key) and ks.mode in _MODES:
            tonic = ks.tonic
            alter = Fraction(tonic.accidental.alter) if tonic.accidental is not None else 0
            k = Key(PitchName(Step[tonic.step], Accidental.from_alter(alter)), _MODES[ks.mode])
        else:
            k = _key_from_signature(int(ks.sharps), final_bass)
        if keys and keys[-1][0] == off:
            keys[-1] = (off, k)
        else:
            keys.append((off, k))
    if modal and final_bass is not None and keys[-1][1].tonic != final_bass.pitch_name:
        # Modal chorales are often labeled with their signature's major or minor key.
        final_key = _key_from_signature(keys[-1][1].signature, final_bass)
        if final_key.tonic == final_bass.pitch_name:
            keys[-1] = (keys[-1][0], final_key)
    return KeyMap(keys[0][1], changes={Offset(o): k for o, k in keys[1:] if o > 0})


def from_music21(m21score: Any, *, title: str | None = None, modal: bool = False) -> Score:
    """Convert a music21 score (or a single part) to a :class:`~musicai.score.Score`.

    Parameters
    ----------
    m21score : music21.stream.Score or music21.stream.Part
        The music21 object.
    title : str, optional
        A title to use when the score's metadata has none.
    modal : bool, default False
        If the piece's final bass note is not the tonic of the closing key, replace that key
        by the mode with the same signature whose tonic is the final (Dorian, Phrygian and
        so on), when there is one. Modal chorales are often labeled with their signature's
        major or minor key.

    Returns
    -------
    Score
        The score, with one :class:`~musicai.score.Part` per music21 part (a part whose
        measures contain several voices becomes a multi-voice part).

    Raises
    ------
    ImportError
        If music21 is not installed.

    Examples
    --------
    >>> import music21                                         # doctest: +SKIP
    >>> s = from_music21(music21.corpus.parse("bach/bwv269"))  # doctest: +SKIP
    >>> [p.name for p in s.parts]                              # doctest: +SKIP
    ['Soprano', 'Alto', 'Tenor', 'Bass']
    """
    _require()
    m21parts = _parts_of(m21score)
    parts: list[Part] = []
    for p in m21parts:
        measures = list(p.getElementsByClass("Measure"))
        has_voices = any(m.voices for m in measures)
        streams = list(p.voicesToParts()) if has_voices else [p]
        voices = [_voice_from_stream(s)[0] for s in streams]
        voices = [v for v in voices if len(v)] or voices[:1]
        # A plain Stream (not a Part) has neither attribute.
        raw_name = getattr(p, "partName", None)
        raw_abbr = getattr(p, "partAbbreviation", None)
        name = raw_name if isinstance(raw_name, str) and raw_name else None
        abbr = raw_abbr if isinstance(raw_abbr, str) and raw_abbr else None
        parts.append(Part(voices, name=name, abbreviation=abbr))
    bass_notes = [e for e in parts[-1].voices[0].events if not e.is_rest]
    final_bass = bass_notes[-1].pitches[0] if bass_notes else None
    md = m21score.metadata if getattr(m21score, "metadata", None) is not None else None
    meta: dict[str, str] = {}
    if md is not None:
        for field in ("title", "composer", "movementName", "number"):
            value = getattr(md, field, None)
            if value:
                meta[field] = str(value)
    if "title" not in meta:
        if title is not None:
            meta["title"] = title
        elif "movementName" in meta:
            meta["title"] = meta["movementName"]
    meter = _meter_map(m21parts[0])
    return Score(parts, meter=meter, key=_key_map(m21score, final_bass, modal=modal), metadata=meta)


def to_music21(score: Score) -> Any:
    """Convert a :class:`~musicai.score.Score` to a music21 score, through MusicXML.

    Parameters
    ----------
    score : Score
        The score.

    Returns
    -------
    music21.stream.Score
        The parsed MusicXML export of ``score``.

    Raises
    ------
    ImportError
        If music21 is not installed.

    Examples
    --------
    >>> from musicai.score import Score
    >>> m21 = to_music21(Score(["C4w"]))           # doctest: +SKIP
    >>> m21.parts[0].flatten().notes[0].nameWithOctave   # doctest: +SKIP
    'C4'
    """
    music21 = _require()
    return music21.converter.parse(score.to_musicxml(), format="musicxml")


def chorales() -> list[str]:
    """Return the corpus names of the 371 Bach chorales in music21 (Riemenschneider order).

    Returns
    -------
    list of str
        Names such as ``"bach/bwv269"``, accepted by :func:`load_chorale`.

    Raises
    ------
    ImportError
        If music21 is not installed.

    Examples
    --------
    >>> names = chorales()     # doctest: +SKIP
    >>> len(names), names[0]   # doctest: +SKIP
    (371, 'bach/bwv269')
    """
    music21 = _require()
    return [str(n) for n in music21.corpus.chorales.Iterator(returnType="filename")]


def load_chorale(name: str | int) -> Score:
    """Load a Bach chorale from the music21 corpus.

    Parameters
    ----------
    name : str or int
        A corpus name (``"bach/bwv269"`` or ``"bwv269"``), or a Riemenschneider number
        (1 to 371).

    Returns
    -------
    Score
        The chorale. Its ``metadata["source"]`` records the corpus name. Modes are read
        from the final bass note (``modal=True`` in :func:`from_music21`), so a Phrygian
        chorale filed as A minor gets ``Key('E phrygian')``.

    Raises
    ------
    ImportError
        If music21 is not installed.

    Examples
    --------
    >>> s = load_chorale(1)                 # doctest: +SKIP
    >>> s.metadata["source"], s.key         # doctest: +SKIP
    ('bach/bwv269', Key('G major'))
    """
    music21 = _require()
    if isinstance(name, int):
        names = chorales()
        if not 1 <= name <= len(names):
            msg = f"Riemenschneider numbers run from 1 to {len(names)}, got {name}"
            raise ValueError(msg)
        corpus_name = names[name - 1]
    else:
        corpus_name = name if "/" in name else f"bach/{name}"
    m21 = music21.corpus.parse(corpus_name)
    score = from_music21(m21, title=corpus_name.split("/")[-1], modal=True)
    return score.with_metadata(source=corpus_name)


def _iter_chorales() -> Iterator[tuple[str, Score]]:  # pragma: no cover - used by tests
    for n in chorales():
        yield n, load_chorale(n)
