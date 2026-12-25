"""MusicXML export from :meth:`~musicai.score.Score.measures`, with the standard library only.

MusicAI does not parse MusicXML itself (import goes through music21, see
:mod:`musicai.io.music21`). Export is small and fully determined by the measure view, so it
is built in: no extra dependency is needed to save or render a score.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence, Set
from fractions import Fraction
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING

from musicai import __version__
from musicai.score.events import ChordEvent, Note, Rest, _Sounding
from musicai.score.notation import Measure, NotatedEvent, Tie
from musicai.theory.meter import TimeSymbol
from musicai.theory.pitch import Accidental, Pitch, Step

if TYPE_CHECKING:
    from musicai.score.score import Part, Score
    from musicai.theory.duration import Duration
    from musicai.theory.key import Key
    from musicai.theory.meter import Meter

__all__ = ["to_musicxml"]

_DOCTYPE = (
    '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
    '"http://www.musicxml.org/dtds/partwise.dtd">'
)


# Characters XML 1.0 does not allow, even escaped (control characters, surrogates).
_FORBIDDEN = re.compile("[^\\t\\n\\r\\x20-\\ud7ff\\ue000-\\ufffd\\U00010000-\\U0010ffff]")


def _sub(parent: ET.Element, tag: str, text: object = None, **attrib: str) -> ET.Element:
    """Add a child element, dropping characters that XML cannot hold."""
    el = ET.SubElement(parent, tag, {k: _FORBIDDEN.sub("", v) for k, v in attrib.items()})
    if text is not None:
        el.text = _FORBIDDEN.sub("", str(text))
    return el


def _decimal(x: Fraction) -> str:
    if x.denominator == 1:
        return str(x.numerator)
    return f"{float(x):.4f}".rstrip("0")


def _divisions(measures: Sequence[Measure]) -> int:
    """Divisions per quarter note: the LCM of every quarter-length denominator."""
    d = 1
    for m in measures:
        for voice in m.voices:
            for ne in voice:
                d = math.lcm(d, ne.value.duration.quarter_length.denominator)
                d = math.lcm(d, ne.position.quarter_length.denominator)
        for pos, _ in m.key_changes:
            d = math.lcm(d, pos.quarter_length.denominator)
    return d


def _clef(part: Part) -> tuple[str, int, int]:
    """Choose a clef (sign, line, octave change) from the part's median pitch."""
    pitches = [float(p.semitones) for v in part.voices for p in v.pitches]
    if not pitches:
        return ("G", 2, 0)
    mid = median(pitches)
    if mid >= 62:  # above middle C: treble
        return ("G", 2, 0)
    if mid >= 55:  # tenor range (median G3 or higher): treble an octave down
        return ("G", 2, -1)
    return ("F", 4, 0)


def _syllabic(text: str) -> tuple[str, str]:
    if not text.strip("-"):
        return "single", text
    begins, ends = text.startswith("-"), text.endswith("-")
    core = text.strip("-") or text
    if begins and ends:
        return "middle", core
    if ends:
        return "begin", core
    if begins:
        return "end", core
    return "single", core


def _key_alters(key: Key | None) -> dict[Step, Fraction]:
    if key is None:
        return {s: Fraction(0) for s in Step}
    return {s: key.alter_of(s) for s in Step}


def _shown_accidentals(
    measure_voices: Sequence[Sequence[NotatedEvent]],
    key: Key | None,
    key_changes: Sequence[tuple[Duration, Key]] = (),
) -> set[tuple[int, int, int]]:
    """Return (voice, piece, pitch index) of note heads that need a written accidental.

    Standard rule: an accidental is shown when a note's alteration differs from what is in
    force for that letter and octave (the key signature, or an earlier accidental in the
    bar). Tied continuations show none. A key change inside the bar starts again from the
    new signature.
    """
    sig = _key_alters(key)
    pending = list(key_changes)
    state: dict[tuple[Step, int], Fraction] = {}
    heads: list[tuple[Fraction, int, int, int, Pitch, bool]] = []
    for vi, voice in enumerate(measure_voices):
        for pi, ne in enumerate(voice):
            for k, p in enumerate(ne.event.pitches):
                heads.append((ne.position.value, vi, pi, k, p, not ne.is_first))
    heads.sort(key=lambda h: (h[0], h[1], h[2], h[3]))
    shown: set[tuple[int, int, int]] = set()
    for pos, vi, pi, k, p, continued in heads:
        while pending and pending[0][0].value <= pos:
            sig = _key_alters(pending.pop(0)[1])
            state.clear()
        slot = (p.step, p.octave)
        current = state.get(slot, sig[p.step])
        if continued:
            # A tied-over head carries its accidental without resetting the bar's state.
            continue
        if p.alter != current:
            shown.add((vi, pi, k))
        state[slot] = p.alter
    return shown


def _beam_spans(meter: Meter) -> list[Fraction]:
    """Positions in the bar where beams break: beats, or groups in eighth-beat meters."""
    beat = meter.beat_duration.value
    if beat < Fraction(1, 4) and len(meter.group_starts) > 1:
        return [g.value for g in meter.group_starts]
    n = int(meter.bar_duration.value / beat)
    return [k * beat for k in range(n)]


def _beam_count(ne: NotatedEvent) -> int:
    """Count the beams a written value takes (1 for an eighth, 2 for a sixteenth, ...)."""
    v = ne.value.note_type.value
    count = 0
    while v < Fraction(1, 4):
        v *= 2
        count += 1
    return count


def _beam_runs(
    group: Sequence[int], counts: Sequence[int], out: dict[int, list[tuple[int, str]]]
) -> None:
    """Add begin/continue/end (or hooks) for every beam level of one beamed group."""
    for level in range(1, max(counts) + 1):
        k = 0
        while k < len(group):
            if counts[k] < level:
                k += 1
                continue
            j = k
            while j + 1 < len(group) and counts[j + 1] >= level:
                j += 1
            if j > k:
                out.setdefault(group[k], []).append((level, "begin"))
                for m in range(k + 1, j):
                    out.setdefault(group[m], []).append((level, "continue"))
                out.setdefault(group[j], []).append((level, "end"))
            else:
                hook = "forward hook" if k == 0 else "backward hook"
                out.setdefault(group[k], []).append((level, hook))
            k = j + 1


def _beams(voice: Sequence[NotatedEvent], meter: Meter) -> dict[int, list[tuple[int, str]]]:
    """Beam consecutive eighths and shorter within each beat (or beat group).

    Returns, for each beamed piece index, its ``(beam number, type)`` pairs.
    """
    spans = _beam_spans(meter)
    groups: list[list[int]] = []
    current: list[int] = []
    span_of_current = -1
    for i, ne in enumerate(voice):
        span = sum(1 for s in spans if s <= ne.position.value) - 1
        beamable = not ne.event.is_rest and _beam_count(ne) > 0
        if beamable and span == span_of_current and current:
            current.append(i)
        else:
            if len(current) > 1:
                groups.append(current)
            current = [i] if beamable else []
            span_of_current = span
    if len(current) > 1:
        groups.append(current)
    out: dict[int, list[tuple[int, str]]] = {}
    for g in groups:
        _beam_runs(g, [_beam_count(voice[i]) for i in g], out)
    return out


def _tuplets(voice: Sequence[NotatedEvent]) -> dict[int, list[str]]:
    """Find tuplet brackets: runs of one ratio that fill ``actual`` units of the first value.

    Returns, for each piece index, ``"start"`` and/or ``"stop"``.
    """
    out: dict[int, list[str]] = {}
    i = 0
    while i < len(voice):
        t = voice[i].value.tuplet
        if t is None:
            i += 1
            continue
        target = t.actual * voice[i].value.note_type.value
        total = Fraction(0)
        j = i
        while j < len(voice) and voice[j].value.tuplet == t and total < target:
            total += voice[j].value.duration.value * t.actual / t.normal
            j += 1
        out.setdefault(i, []).append("start")
        out.setdefault(j - 1, []).append("stop")
        i = j
    return out


def _attributes(
    parent: ET.Element,
    *,
    divisions: int | None,
    key: Key | None,
    meter: Meter | None,
    clef: tuple[str, int, int] | None,
) -> None:
    if divisions is None and key is None and meter is None and clef is None:
        return
    attrs = _sub(parent, "attributes")
    if divisions is not None:
        _sub(attrs, "divisions", divisions)
    if key is not None:
        k = _sub(attrs, "key")
        _sub(k, "fifths", key.signature)
        _sub(k, "mode", key.mode.name.lower())
    if meter is not None:
        ts = meter.time_signature
        extra = {} if ts.symbol is TimeSymbol.NORMAL else {"symbol": ts.symbol.value}
        t = _sub(attrs, "time", **extra)
        _sub(t, "beats", "+".join(str(p) for p in ts.parts))
        _sub(t, "beat-type", ts.denominator)
    if clef is not None:
        c = _sub(attrs, "clef")
        _sub(c, "sign", clef[0])
        _sub(c, "line", clef[1])
        if clef[2]:
            _sub(c, "clef-octave-change", clef[2])


def _note(
    parent: ET.Element,
    ne: NotatedEvent,
    *,
    voice: int,
    divisions: int,
    shown: set[int],
    whole_bar_rest: bool,
    fermata: bool = True,
    beams: Sequence[tuple[int, str]] = (),
    tuplet: Sequence[str] = (),
) -> None:
    ev = ne.event
    dur = ne.value.duration.quarter_length * divisions
    pitches: tuple[Pitch | None, ...] = ev.pitches if ev.pitches else (None,)
    for k, p in enumerate(pitches):
        n = _sub(parent, "note")
        if k:
            _sub(n, "chord")
        if p is None:
            _sub(n, "rest", **({"measure": "yes"} if whole_bar_rest else {}))
        else:
            pe = _sub(n, "pitch")
            _sub(pe, "step", p.step.name)
            if p.alter:
                _sub(pe, "alter", _decimal(p.alter))
            _sub(pe, "octave", p.octave)
        _sub(n, "duration", int(dur))
        if ne.tie in (Tie.STOP, Tie.CONTINUE):
            _sub(n, "tie", type="stop")
        if ne.tie in (Tie.START, Tie.CONTINUE):
            _sub(n, "tie", type="start")
        _sub(n, "voice", voice)
        _sub(n, "type", ne.value.note_type.musicxml)
        for _ in range(ne.value.dots):
            _sub(n, "dot")
        if p is not None and k in shown:
            _sub(n, "accidental", Accidental.from_alter(p.alter).musicxml)
        if ne.value.tuplet is not None:
            tm = _sub(n, "time-modification")
            _sub(tm, "actual-notes", ne.value.tuplet.actual)
            _sub(tm, "normal-notes", ne.value.tuplet.normal)
        for number, kind in beams if k == 0 else ():
            _sub(n, "beam", kind, number=str(number))
        _notations(n, ne, first_head=k == 0, tuplet=tuplet if k == 0 else (), fermata=fermata)
        if k == 0 and isinstance(ev, _Sounding) and ev.lyric and ne.is_first:
            syl, text = _syllabic(ev.lyric)
            ly = _sub(n, "lyric", number="1")
            _sub(ly, "syllabic", syl)
            _sub(ly, "text", text)


def _notations(
    n: ET.Element,
    ne: NotatedEvent,
    *,
    first_head: bool,
    tuplet: Sequence[str] = (),
    fermata: bool = True,
) -> None:
    ev = ne.event
    items: list[tuple[str, dict[str, str]]] = [
        ("tuplet", {"type": kind, "bracket": "yes"}) for kind in tuplet if kind == "stop"
    ]
    items += [("tuplet", {"type": kind, "bracket": "yes"}) for kind in tuplet if kind == "start"]
    if ne.tie in (Tie.STOP, Tie.CONTINUE):
        items.append(("tied", {"type": "stop"}))
    if ne.tie in (Tie.START, Tie.CONTINUE):
        items.append(("tied", {"type": "start"}))
    fermata = (
        fermata
        and isinstance(ev, Rest | Note | ChordEvent)
        and ev.fermata
        and ne.is_last
        and first_head
    )
    marks = (
        sorted(a.value for a in ev.articulations)
        if isinstance(ev, _Sounding) and ne.is_first and first_head
        else []
    )
    if not items and not fermata and not marks:
        return
    notations = _sub(n, "notations")
    for tag, attrib in items:
        _sub(notations, tag, **attrib)
    if marks:
        arts = _sub(notations, "articulations")
        for m in marks:
            _sub(arts, m)
    if fermata:
        _sub(notations, "fermata", type="upright")


def _header(root: ET.Element, score: Score) -> None:
    """Write the work title, creator, encoding and metadata."""
    if score.title:
        work = _sub(root, "work")
        _sub(work, "work-title", score.title)
    ident = _sub(root, "identification")
    if score.composer:
        _sub(ident, "creator", score.composer, type="composer")
    enc = _sub(ident, "encoding")
    _sub(enc, "software", f"MusicAI {__version__}")
    extra = {k: v for k, v in score.metadata.items() if k not in ("title", "composer")}
    if extra:
        misc = _sub(ident, "miscellaneous")
        for k, v in sorted(extra.items()):
            _sub(misc, "miscellaneous-field", v, name=k)


def _part_list(root: ET.Element, score: Score) -> list[tuple[Part, int, int]]:
    """Write the part list; return each part with its slice of the score's voices."""
    plist = _sub(root, "part-list")
    voice_index = 0
    spans: list[tuple[Part, int, int]] = []
    for i, part in enumerate(score.parts, start=1):
        sp = _sub(plist, "score-part", id=f"P{i}")
        _sub(sp, "part-name", part.name or "")
        if part.abbreviation:
            _sub(sp, "part-abbreviation", part.abbreviation)
        spans.append((part, voice_index, voice_index + len(part.voices)))
        voice_index += len(part.voices)
    return spans


def _unfinished_rests(measures: Sequence[Measure]) -> set[int]:
    """Ids of the rest pieces that are not the last written piece of their rest.

    Rest pieces carry no tie, so the last piece of a rest cut at a bar line is found by
    adding up the pieces. Only that piece takes the rest's fermata.
    """
    out: set[int] = set()
    for vi in range(len(measures[0].voices) if measures else 0):
        done = Fraction(0)
        for m in measures:
            for ne in m.voices[vi]:
                if not ne.event.is_rest:
                    done = Fraction(0)
                    continue
                done += ne.value.duration.value
                if done < ne.event.duration.value:
                    out.add(id(ne))
                else:
                    done = Fraction(0)
    return out


def _empty_measure(pe: ET.Element, score: Score, part: Part) -> None:
    """Write bar 1 as a whole-bar rest, for a score with no music."""
    bar = score.meter.bar_duration.quarter_length
    me = _sub(pe, "measure", number="1")
    _attributes(me, divisions=bar.denominator, key=score.key, meter=score.meter, clef=_clef(part))
    n = _sub(me, "note")
    _sub(n, "rest", measure="yes")
    _sub(n, "duration", int(bar * bar.denominator))
    _sub(n, "voice", 1)
    bl = _sub(me, "barline", location="right")
    _sub(bl, "bar-style", "light-heavy")


def _measure_notes(
    me: ET.Element,
    m: Measure,
    voices: Sequence[Sequence[NotatedEvent]],
    divisions: int,
    unfinished: Set[int] = frozenset(),
) -> None:
    """Write one part's voices in one measure, with backups between voices.

    Key changes inside the bar go in the first voice: before the piece that starts at the
    change, or between a backup and a forward when a piece is sounding across it.
    """
    shown = _shown_accidentals(voices, m.key, m.key_changes)
    bar_len = int(m.duration.quarter_length * divisions)
    pending = [(int(pos.quarter_length * divisions), key) for pos, key in m.key_changes]

    def key_changes_before(cursor: int) -> None:
        while pending and pending[0][0] <= cursor:
            at, key = pending.pop(0)
            if at < cursor:
                _sub(_sub(me, "backup"), "duration", cursor - at)
            _attributes(me, divisions=None, key=key, meter=None, clef=None)
            if at < cursor:
                _sub(_sub(me, "forward"), "duration", cursor - at)

    for vi, voice in enumerate(voices):
        if vi == 1:
            key_changes_before(bar_len)
        if vi:
            bk = _sub(me, "backup")
            _sub(bk, "duration", bar_len)
        whole = len(voice) == 1 and voice[0].event.is_rest and m.is_complete
        beams = _beams(voice, m.meter)
        tuplets = _tuplets(voice)
        for pi, ne in enumerate(voice):
            if vi == 0:
                key_changes_before(int(ne.position.quarter_length * divisions))
            _note(
                me,
                ne,
                voice=vi + 1,
                divisions=divisions,
                shown={k for (a, b, k) in shown if a == vi and b == pi},
                whole_bar_rest=whole,
                fermata=id(ne) not in unfinished,
                beams=beams.get(pi, ()),
                tuplet=tuplets.get(pi, ()),
            )
    key_changes_before(bar_len)


def to_musicxml(score: Score, path: str | Path | None = None) -> str:
    """Write a score as a MusicXML 4.0 (partwise) document.

    Bars, ties and written values come from :meth:`~musicai.score.Score.measures`. Accidentals are
    written by the usual rule (shown when they differ from the key signature or an earlier
    accidental in the bar), and each part gets a clef chosen from its range. A key change
    inside a bar is written where it falls, as a second ``<attributes>`` element in the bar.

    Parameters
    ----------
    score : Score
        The score.
    path : str or Path, optional
        A file to write the document to as well.

    Returns
    -------
    str
        The MusicXML document.

    Examples
    --------
    >>> from musicai.score import Score, Part
    >>> s = Score([Part("F#4h G4h^", name="Soprano")], key="G major", title="Cadence")
    >>> xml = to_musicxml(s)
    >>> "<part-name>Soprano</part-name>" in xml, "<fermata" in xml, "<accidental>" in xml
    (True, True, False)
    """
    measures = score.measures()
    divisions = _divisions(measures)
    unfinished = _unfinished_rests(measures)
    root = ET.Element("score-partwise", version="4.0")
    _header(root, score)
    for i, (part, lo, hi) in enumerate(_part_list(root, score), start=1):
        pe = _sub(root, "part", id=f"P{i}")
        prev_key: Key | None = None
        prev_meter: Meter | None = None
        if not measures:
            _empty_measure(pe, score, part)
        for mi, m in enumerate(measures):
            me = _sub(
                pe, "measure", number=str(m.number), **({"implicit": "yes"} if m.is_pickup else {})
            )
            _attributes(
                me,
                divisions=divisions if mi == 0 else None,
                key=m.key if m.key is not None and m.key != prev_key else None,
                meter=m.meter if m.meter != prev_meter else None,
                clef=_clef(part) if mi == 0 else None,
            )
            prev_key = m.key_changes[-1][1] if m.key_changes else m.key
            prev_meter = m.meter
            _measure_notes(me, m, m.voices[lo:hi], divisions, unfinished)
            if mi == len(measures) - 1:
                bl = _sub(me, "barline", location="right")
                _sub(bl, "bar-style", "light-heavy")

    ET.indent(root, space="  ")
    text = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        + _DOCTYPE
        + "\n"
        + ET.tostring(root, encoding="unicode")
        + "\n"
    )
    if path is not None:
        Path(path).write_text(text, encoding="utf-8")
    return text
