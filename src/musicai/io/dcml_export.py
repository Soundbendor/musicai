"""Export DCML notes and harmonies as time-aligned tables, MIDI, and audio.

Everything here works on the unrolled timeline from ``musicai.io.dcml``. Times are in quarter
notes of the playing order (``quarterbeats_playthrough``). Seconds follow the printed tempo map (the
default) or one constant tempo (``tempo='constant'``). Outputs:

- ``spans.tsv``: one row per harmony per playthrough, with start and end in quarters and seconds.
- ``frames.tsv``: one row per frame (a fixed hop in seconds), with the label sounding at the frame
  onset and whether the frame sits on a label change.
- ``notes_timed.tsv``: the attached notes, with seconds added (grace notes also get the MIDI times).
- ``rendered.mid``: a Standard MIDI File with the notes, a tempo, and the Roman numeral as a lyric
  on the first note of each new label.
- ``rendered.wav``: FluidSynth audio of that MIDI (optional; needs FluidSynth and a soundfont).
- ``manifest.json``: the settings and limits of the render, for reproduction.

Limits (also written to the manifest): the rit./accel. factors used without a printed target are
assumptions; grace notes are written 1/8 quarter before their principal note and last 1/16 quarter,
so the MIDI time of a grace note differs from its DCML onset; ornaments (trills, turns, mordents)
are not played; in the Couperin corpora a coulé sounds on the beat; tied notes sound as one note;
a label with no struck note at its onset
is attached to the next note instead.
"""

from __future__ import annotations

import csv
import itertools
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any

from musicai.io.dcml import (
    LABEL_COLUMNS,
    AttachedNote,
    _durations,
    _label_timeline,
    _playthrough_starts,
    read_table,
    unroll,
)
from musicai.io.music21 import _require

#: A grace note is written just before its principal note, lasting 1/16 quarter, ending 1/16 before
#: the principal starts. This keeps a same-pitch grace note from overlapping its principal note, so
#: MIDI note-off pairing is unambiguous.
GRACE_LEAD = Fraction(1, 8)
GRACE_QUARTERS = Fraction(1, 16)
#: An appoggiatura sounds on the beat and takes this share of its principal note's value; the
#: principal then starts late. Baroque practice is usually one half or two thirds, so one half is
#: the default.
#: Pass another value to ``midi_schedule`` to change it.
APPOGGIATURA_FRACTION = Fraction(1, 2)
#: For a dotted principal (the beat divides into three), the appoggiatura takes two thirds instead.
APPOGGIATURA_DOTTED_FRACTION = Fraction(2, 3)
#: DCML corpora in which a coulé sounds on the beat (French Baroque practice, after Couperin).
COULE_ON_BEAT_CORPORA = ("couperin_clavecin", "couperin_concerts")
#: Repeat length of a single-note tremolo (``r8`` etc.) in quarter notes.
TREMOLO_STEP = {
    "8": Fraction(1, 2),
    "16": Fraction(1, 4),
    "32": Fraction(1, 8),
    "64": Fraction(1, 16),
}
#: Modes for ``write_midi(tremolo=...)``: "off" writes each note once (the default); "repeat" writes
#: single-note tremolos (``r``) as repeated notes. Two-note tremolos (``c``) are never realized.
TREMOLO_MODES = ("off", "repeat")
#: Harmony columns copied into the tables.
_LABEL_KEYS = LABEL_COLUMNS
LIMITS = (
    "tempo: printed markings (default) or constant",
    "rit./accel. (printed tempo only): linear ramp to the next printed marking, else to an "
    "assumed 0.8 (rit.) or 1.2 (accel.) of the tempo. After such a rit. the printed tempo "
    "returns at the next barline",
    "grace notes written 1/8 quarter before their principal, lasting 1/16 quarter",
    "after-graces played at the end of the preceding note in the same staff (1/16 taken from it)",
    "coulé (grace note filling a descending third) on the beat in the Couperin corpora, when "
    "the corpus name is given, including those encoded as appoggiaturas",
    "appoggiatura on the beat: half its principal, or two thirds if dotted; it starts late",
    "one rule for all periods: a starting point, since Classical rhythms are often written out",
    "ornaments (trills, turns, mordents) not realized; only written notes are rendered",
    "tremolos: single-note (r) realized as repeats only when tremolo='repeat'; two-note (c) never",
    "tied notes sound as one note, held from the first to the end of the last",
    "a label with no note at its onset is lyric-attached to the next note",
)


def read_tempo_map(
    measures: list[dict[str, Any]],
    chords_path: str | Path,
    *,
    fine: int | None = None,
    ds_from: int | None = None,
) -> list[tuple[Fraction, float]]:
    """Return printed tempo changes as (quarter-note position in playing order, qpm) pairs.

    Each ``Tempo`` row of a DCML chords table gives a metronome value at a measure and onset. The
    marking is placed in every playthrough of its measure (repeats and D.S. returns included).
    Tempo is the printed marking, not a performance. Gradual changes (rit., accel.) are not
    captured.

    Parameters
    ----------
    measures : list of dict
        Rows of the DCML ``measures`` table, as from :func:`musicai.io.read_dcml_table`.
    chords_path : str or Path
        The ``*.chords.tsv`` file of the same piece.
    fine, ds_from : int, optional
        Score marks, as for :func:`musicai.io.attach`.

    Returns
    -------
    list of (Fraction, float)
        Sorted by position, one entry per distinct position (the last marking wins).

    Examples
    --------
    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> import tempfile
    >>> tmp = tempfile.TemporaryDirectory()
    >>> chords = Path(tmp.name) / "piece.chords.tsv"
    >>> rows = [{"mc": 1, "mc_onset": 0, "event": "Tempo", "qpm": 120},
    ...         {"mc": 2, "mc_onset": "1/2", "event": "Tempo", "qpm": 60}]
    >>> _ = write_tsv(rows, chords, ["mc", "mc_onset", "event", "qpm"])
    >>> read_tempo_map(measures, chords)
    [(Fraction(0, 1), 120.0), (Fraction(6, 1), 60.0)]
    >>> tmp.cleanup()
    """
    duration = _durations(measures)
    order = unroll(measures, fine=fine, ds_from=ds_from)
    starts = _playthrough_starts(order, duration)
    marks: dict[int, list[tuple[Fraction, float]]] = {}
    for r in read_table(chords_path):
        if r.get("event") != "Tempo" or not r.get("qpm"):
            continue
        marks.setdefault(int(r["mc"]), []).append(
            (Fraction(r.get("mc_onset") or 0), float(r["qpm"]))
        )
    points: dict[Fraction, float] = {}
    for k, mc in enumerate(order):
        for onset, qpm in marks.get(mc, []):
            points[starts[k] + 4 * onset] = qpm
    return sorted(points.items())


def _segments(
    tempo_map: list[tuple[Fraction, float]] | None, bpm: float
) -> list[tuple[Fraction, float]]:
    """Return tempo segments (start, qpm), starting at 0 with ``bpm`` unless marked otherwise.

    The map may come in any order. Every tempo must be positive and finite.
    """
    marked = sorted(
        ((Fraction(t), _tempo(q, "tempo map entry")) for t, q in tempo_map or []),
        key=lambda entry: entry[0],
    )
    if not marked or marked[0][0] > 0:
        return [(Fraction(0), _tempo(bpm, "bpm")), *marked]
    return marked


def _tempo(value: float, name: str) -> float:
    """Return a tempo in quarter notes per minute as a float, or raise ``ValueError``."""
    tempo = float(value)
    if not (0 < tempo < math.inf):  # false for NaN too
        msg = f"{name} must be a positive, finite tempo, got {value!r}"
        raise ValueError(msg)
    return tempo


def seconds_map(qb: Fraction | float, segments: list[tuple[Fraction, float]]) -> float:
    """Convert a quarter-note position to seconds through piecewise-constant tempo segments.

    Parameters
    ----------
    qb : Fraction or float
        Quarter notes from the start of the playing order.
    segments : list of (Fraction, float)
        Tempo segments as (start in quarter notes, quarter notes per minute), sorted by
        start, the first one at 0.

    Returns
    -------
    float
        Seconds from the start.

    Examples
    --------
    Four quarters at 120 take two seconds, and two more at 60 take another two.

    >>> seconds_map(Fraction(6), [(Fraction(0), 120.0), (Fraction(4), 60.0)])
    4.0
    """
    total = 0.0
    x = float(qb)
    for i, (start, qpm) in enumerate(segments):
        if x <= float(start):
            break
        end = float(segments[i + 1][0]) if i + 1 < len(segments) else float("inf")
        total += (min(x, end) - float(start)) * 60.0 / qpm
    return total


def seconds(qb: Fraction | float, bpm: float) -> float:
    """Convert quarter notes to seconds at a constant tempo.

    Parameters
    ----------
    qb : Fraction or float
        Quarter notes from the start of the playing order.
    bpm : float
        Beats (quarter notes) per minute.

    Returns
    -------
    float
        Seconds from the start.

    Raises
    ------
    ValueError
        If ``bpm`` is zero, negative, infinite or NaN.

    Examples
    --------
    >>> seconds(Fraction(3), 90)
    2.0
    """
    return float(qb) * 60.0 / _tempo(bpm, "bpm")


#: Text-line columns that mark a gradual change, with the direction they imply.
GRADUAL_TEXT = {
    "TextLine_accelerando poco a poco": "accel",
    "TextLine_stringendo": "accel",
    "TextLine_poco stretto": "accel",
    "TextLine_rit.": "rit",
    "TextLine_ritard.": "rit",
    "TextLine_rall.": "rit",
    "TextLine_poco rall.": "rit",
    "TextLine_slentando": "rit",
}
#: A ramp may change tempo by at most this factor from its starting tempo (both ways).
RAMP_LIMIT = 2.0
#: A ramp must reach a printed marking within this many quarter notes after its text span ends.
RAMP_REACH_QB = Fraction(4)
#: Number of steps used to approximate a linear ramp in the piecewise-constant tempo map.
RAMP_STEPS = 8
#: Without a printed marking after the span, a ramp ends at this factor of its starting tempo at
#: the span's end, and holds there until the next printed marking.
RAMP_FALLBACK = {"accel": 1.2, "rit": 0.8}


def read_text_spans(
    measures: list[dict[str, Any]],
    chords_path: str | Path,
    *,
    fine: int | None = None,
    ds_from: int | None = None,
) -> list[tuple[Fraction, Fraction, str]]:
    """Return gradual-change text spans as (start, end, "accel" or "rit") in playing-order quarters.

    A span runs from the first row where a gradual-change text line (for example ``rit.`` or
    ``accelerando poco a poco``) is set to the first row after its last such row. Each span is
    repeated in every playthrough of its measures.

    Parameters
    ----------
    measures : list of dict
        Rows of the DCML ``measures`` table, as from :func:`musicai.io.read_dcml_table`.
    chords_path : str or Path
        The ``*.chords.tsv`` file of the same piece. The text lines it knows are the keys of
        ``GRADUAL_TEXT``.
    fine, ds_from : int, optional
        Score marks, as for :func:`musicai.io.attach`.

    Returns
    -------
    list of (Fraction, Fraction, str)
        The spans, sorted by start.

    Examples
    --------
    A ``rit.`` line over the second half of the first measure, which ends at the next row.

    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> import tempfile
    >>> tmp = tempfile.TemporaryDirectory()
    >>> chords = Path(tmp.name) / "piece.chords.tsv"
    >>> rows = [{"mc": 1, "mc_onset": 0},
    ...         {"mc": 1, "mc_onset": "1/2", "TextLine_rit.": 1},
    ...         {"mc": 2, "mc_onset": 0}]
    >>> _ = write_tsv(rows, chords, ["mc", "mc_onset", "TextLine_rit."])
    >>> read_text_spans(measures, chords)
    [(Fraction(2, 1), Fraction(4, 1), 'rit')]
    >>> tmp.cleanup()
    """
    duration = _durations(measures)
    order = unroll(measures, fine=fine, ds_from=ds_from)
    starts = _playthrough_starts(order, duration)
    occurrences: dict[int, list[int]] = {}
    for k, mc in enumerate(order):
        occurrences.setdefault(mc, []).append(k)
    rows = [r for r in read_table(chords_path) if r.get("mc") and r.get("mc_onset") is not None]
    rows.sort(key=lambda r: (int(r["mc"]), Fraction(r.get("mc_onset") or 0)))
    out: list[tuple[Fraction, Fraction, str]] = []
    for col, kind in GRADUAL_TEXT.items():
        # (start, end) positions as (mc, onset) of each line
        active: list[tuple[tuple[int, Fraction], tuple[int, Fraction]]] = []
        run: list[tuple[int, Fraction]] = []
        for r in [*rows, {"mc": 0, "mc_onset": 0}]:
            on = bool(r.get(col))
            pos = (int(r["mc"]), Fraction(r.get("mc_onset") or 0))
            if on:
                run.append(pos)
            elif run:
                active.append((run[0], pos))
                run = []
        for (mc0, on0), (mc1, on1) in active:
            for k in occurrences.get(mc0, []):
                start = starts[k] + 4 * on0
                ends = [
                    starts[j] + 4 * on1
                    for j in occurrences.get(mc1, [])
                    if starts[j] + 4 * on1 >= start
                ]
                if ends:
                    out.append((start, min(ends), kind))
    return sorted(out)


def _join_rits(
    spans_: list[tuple[Fraction, Fraction, str]], barlines: list[Fraction] | None
) -> list[tuple[Fraction, Fraction, str]]:
    """Join rit. spans that start before the barline at which the previous one would end."""
    out: list[tuple[Fraction, Fraction, str]] = []
    for start, end, kind in spans_:
        if barlines and out and kind == "rit" == out[-1][2]:
            back = next((b for b in barlines if b >= out[-1][1]), None)
            if back is not None and start <= back:
                out[-1] = (out[-1][0], max(out[-1][1], end), kind)
                continue
        out.append((start, end, kind))
    return out


def ramp_tempo_map(
    tempo_map: list[tuple[Fraction, float]],
    text_spans: list[tuple[Fraction, Fraction, str]],
    *,
    fallback: bool = True,
    barlines: list[Fraction] | None = None,
) -> tuple[list[tuple[Fraction, float]], dict[str, int]]:
    """Add linear tempo ramps for gradual-change text spans, bounded by printed markings.

    For each span, the ramp starts at the span's start (the tempo in force there) and reaches the
    next printed marking, which must come within ``RAMP_REACH_QB`` quarters after the span ends.
    If there is no such marking and ``fallback`` is true, the ramp ends at the span's end at the
    factor in ``RAMP_FALLBACK`` and holds until the next printed marking. The factor applies to the
    printed tempo in force, so repeated spans do not compound. With ``barlines`` (measure starts in
    playing-order quarters), the printed tempo returns after a fallback rit. at the first barline at
    or after its end, and rit. spans that start before that barline are joined into one.
    The ramp is linear in quarter notes, approximated by ``RAMP_STEPS`` steps. It is skipped if the
    marking would change tempo by more than ``RAMP_LIMIT`` in either direction, if its direction
    disagrees with the text (accel. must speed up, rit. must slow down), if there is no marking,
    or if it overlaps an earlier ramp. A ramp never goes past its target marking.

    Parameters
    ----------
    tempo_map : list of (Fraction, float)
        Printed tempo changes, as from :func:`read_tempo_map`.
    text_spans : list of (Fraction, Fraction, str)
        Gradual-change spans, as from :func:`read_text_spans`.
    fallback : bool, optional
        Ramp to the assumed factor when no printed marking follows the span.
    barlines : list of Fraction, optional
        Measure starts in playing-order quarters.

    Returns
    -------
    tempo_map : list of (Fraction, float)
        The new tempo map.
    counts : dict
        Counts of spans: ``applied`` (ramps added), ``fallback`` (the applied ramps that end
        at the assumed factor, not at a printed marking), ``no_mark`` (no printed tempo
        before the span, or none to ramp to), ``already_marked`` (overlaps an earlier ramp
        or printed tempo changes), ``not_allowed`` (wrong direction or past ``RAMP_LIMIT``)
        and ``skipped`` (the sum of the last three).

    Raises
    ------
    ValueError
        If a span's kind is not a key of ``RAMP_FALLBACK`` ("accel" or "rit").

    Examples
    --------
    A rit. over quarters 4 to 8 ramps from the printed 120 down to the printed 60.

    >>> printed = [(Fraction(0), 120.0), (Fraction(8), 60.0)]
    >>> ramped, counts = ramp_tempo_map(printed, [(Fraction(4), Fraction(8), "rit")])
    >>> [(str(t), qpm) for t, qpm in ramped[:3]], ramped[-1]
    ([('0', 120.0), ('9/2', 112.5), ('5', 105.0)], (Fraction(8, 1), 60.0))
    >>> counts["applied"], counts["fallback"]
    (1, 0)
    """
    unknown = next((kind for _, _, kind in text_spans if kind not in RAMP_FALLBACK), None)
    if unknown is not None:
        msg = f"span kind must be one of {sorted(RAMP_FALLBACK)}, got {unknown!r}"
        raise ValueError(msg)
    cur: dict[Fraction, float] = {Fraction(t): float(q) for t, q in tempo_map}
    stats = {"applied": 0, "skipped": 0, "no_mark": 0, "already_marked": 0, "not_allowed": 0}
    stats["fallback"] = 0
    last_end: Fraction | None = None
    for start, end, kind in _join_rits(sorted(text_spans), barlines):
        pts = sorted(cur.items())
        before = [q for t, q in pts if t <= start]
        after = [(t, q) for t, q in pts if t >= end]
        if last_end is not None and start < last_end:
            stats["already_marked"] += 1
            continue
        if not before:
            stats["no_mark"] += 1
            continue
        assumed = False
        if after and after[0][0] - end <= RAMP_REACH_QB:
            q0, (target_t, q1) = before[-1], after[0]
        elif fallback and end > start:
            q0 = before[-1]
            printed = [q for t, q in tempo_map if t <= start][-1]
            target_t, q1 = end, printed * RAMP_FALLBACK[kind]
            assumed = True
        else:
            stats["no_mark"] += 1
            continue
        if any(start < t < target_t for t, _ in pts):
            # The printed map already changes tempo here; keep the printed steps.
            stats["already_marked"] += 1
            continue
        ratio = q1 / q0
        direction_ok = ratio > 1 if kind == "accel" else ratio < 1
        if not direction_ok or not (1 / RAMP_LIMIT <= ratio <= RAMP_LIMIT) or target_t <= start:
            stats["not_allowed"] += 1
            continue
        for i in range(1, RAMP_STEPS):
            cur[start + (target_t - start) * i / RAMP_STEPS] = q0 + (q1 - q0) * i / RAMP_STEPS
        cur[target_t] = q1
        if kind == "rit" and barlines and not (after and after[0][0] - end <= RAMP_REACH_QB):
            back = next((b for b in barlines if b >= target_t), None)
            if back is not None and not any(target_t <= t <= back for t, _ in tempo_map):
                cur[back] = [q for t, q in tempo_map if t <= start][-1]
        last_end = target_t
        stats["applied"] += 1
        stats["fallback"] += assumed
    stats["skipped"] = stats["no_mark"] + stats["already_marked"] + stats["not_allowed"]
    return sorted(cur.items()), stats


def tempo_for_piece(
    measures: list[dict[str, Any]],
    chords_path: str | Path,
    *,
    tempo: str = "printed",
    gradual: bool = True,
    fine: int | None = None,
    ds_from: int | None = None,
) -> list[tuple[Fraction, float]] | None:
    """Return the tempo map for a piece: the printed map (default), or None for constant tempo.

    Parameters
    ----------
    measures : list of dict
        Rows of the DCML ``measures`` table.
    chords_path : str or Path
        The piece's ``*.chords.tsv``.
    tempo : {"printed", "constant"}, optional
        "printed" (default) follows the score's tempo markings; "constant" returns None, so every
        table and the MIDI use the ``bpm`` given to the writer.
    gradual : bool, optional
        With "printed", add ramps for rit./accel. text spans (see :func:`ramp_tempo_map`).
    fine, ds_from : int, optional
        Score marks, as for :func:`musicai.io.attach`.

    Returns
    -------
    list of (Fraction, float) or None
        The map for ``tempo_map=``, or None for constant tempo.

    Raises
    ------
    ValueError
        If ``tempo`` is not a known mode.

    Examples
    --------
    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> import tempfile
    >>> tmp = tempfile.TemporaryDirectory()
    >>> chords = Path(tmp.name) / "piece.chords.tsv"
    >>> rows = [{"mc": 1, "mc_onset": 0, "event": "Tempo", "qpm": 120},
    ...         {"mc": 2, "mc_onset": "1/2", "event": "Tempo", "qpm": 60}]
    >>> _ = write_tsv(rows, chords, ["mc", "mc_onset", "event", "qpm"])
    >>> tempo_for_piece(measures, chords)
    [(Fraction(0, 1), 120.0), (Fraction(6, 1), 60.0)]
    >>> tempo_for_piece(measures, chords, tempo="constant") is None
    True
    >>> tmp.cleanup()
    """
    if tempo == "constant":
        return None
    if tempo != "printed":
        msg = f"tempo must be 'printed' or 'constant', got {tempo!r}"
        raise ValueError(msg)
    tm = read_tempo_map(measures, chords_path, fine=fine, ds_from=ds_from)
    if gradual and tm:
        spans_ = read_text_spans(measures, chords_path, fine=fine, ds_from=ds_from)
        duration = _durations(measures)
        order = unroll(measures, fine=fine, ds_from=ds_from)
        tm, _ = ramp_tempo_map(tm, spans_, barlines=_playthrough_starts(order, duration))
    return tm or None


def spans(
    measures: list[dict[str, Any]],
    harmonies: list[dict[str, Any]],
    order: list[int],
    *,
    bpm: float = 100.0,
    tempo_map: list[tuple[Fraction, float]] | None = None,
) -> list[dict[str, Any]]:
    """One row per harmony per playthrough, with start and end in quarters.

    A harmony lasts until the next label in playing order, over barlines and through measures
    that have no label of their own. The last one ends with the last measure played.

    Parameters
    ----------
    measures : list of dict
        The DCML ``measures`` rows.
    harmonies : list of dict
        The DCML ``harmonies`` rows.
    order : list of int
        The playing order, from :func:`musicai.io.dcml.unroll`.
    bpm : float, optional
        Tempo in quarter notes per minute when ``tempo_map`` is not given, and before its
        first marking.
    tempo_map : list of (Fraction, float), optional
        Printed tempo changes from :func:`read_tempo_map`. Seconds then follow those changes.

    Returns
    -------
    list of dict
        Rows with ``playthrough`` and ``mc`` (where the harmony starts), ``start_qb``,
        ``end_qb``, ``start_s``, ``end_s`` (seconds under the tempo map, or constant ``bpm``)
        and the label columns.

    Examples
    --------
    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> harmonies = [{"mc": 1, "mc_onset": Fraction(0), "numeral": "I"},
    ...              {"mc": 2, "mc_onset": Fraction(0), "numeral": "V"}]
    >>> rows = spans(measures, harmonies, [1, 2], bpm=120)
    >>> [(r["numeral"], str(r["start_qb"]), str(r["end_qb"]), r["end_s"]) for r in rows]
    [('I', '0', '4', 2.0), ('V', '4', '8', 4.0)]
    """
    segs = _segments(tempo_map, bpm)
    dur = _durations(measures)
    starts = _playthrough_starts(order, dur)
    timeline = _label_timeline(order, starts, harmonies)
    total = starts[-1] + dur[order[-1]] if order else Fraction(0)
    rows: list[dict[str, Any]] = []
    for i, (start, k, h) in enumerate(timeline):
        end = timeline[i + 1][0] if i + 1 < len(timeline) else total
        rows.append(
            {
                "playthrough": k,
                "mc": order[k - 1],
                "start_qb": start,
                "end_qb": end,
                "start_s": round(seconds_map(start, segs), 6),
                "end_s": round(seconds_map(end, segs), 6),
                **{c: h.get(c) for c in _LABEL_KEYS},
            }
        )
    return rows


def frames(
    span_rows: list[dict[str, Any]],
    *,
    bpm: float,
    hop: float = 0.1,
    tempo_map: list[tuple[Fraction, float]] | None = None,
) -> list[dict[str, Any]]:
    """One row per frame of ``hop`` seconds, labeled from the spans.

    A frame gets the label of the span that covers its onset. ``on_change`` is 1 where a new span
    starts at the frame onset, and 0 otherwise; no frame sits in the gap after the last span.

    Parameters
    ----------
    span_rows : list of dict
        Rows from :func:`spans`.
    bpm : float
        Tempo for the seconds conversion.
    hop : float, optional
        Frame spacing in seconds.
    tempo_map : list of (Fraction, float), optional
        Printed tempo changes from :func:`read_tempo_map`. Seconds then follow those changes.

    Returns
    -------
    list of dict
        Rows with ``frame``, ``time_s``, ``playthrough``, the label columns and
        ``on_change``.

    Raises
    ------
    ValueError
        If ``hop`` is not a positive, finite number.

    Examples
    --------
    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> harmonies = [{"mc": 1, "mc_onset": Fraction(0), "numeral": "I"},
    ...              {"mc": 2, "mc_onset": Fraction(0), "numeral": "V"}]
    >>> rows = frames(spans(measures, harmonies, [1, 2], bpm=120), bpm=120, hop=1.0)
    >>> [(r["time_s"], r["numeral"], r["on_change"]) for r in rows]
    [(0.0, 'I', 1), (1.0, 'I', 0), (2.0, 'V', 1), (3.0, 'V', 0)]
    """
    if not (0 < hop < math.inf):  # false for NaN too
        msg = f"hop must be a positive, finite number of seconds, got {hop!r}"
        raise ValueError(msg)
    if not span_rows:
        return []
    segs = _segments(tempo_map, bpm)
    timed = [
        (seconds_map(r["start_qb"], segs), seconds_map(r["end_qb"], segs), r) for r in span_rows
    ]
    total = max(end for _, end, _ in timed)
    starts_set = {round(s, 6) for s, _, _ in timed}
    out: list[dict[str, Any]] = []
    n = 0
    while n * hop < total:
        t = round(n * hop, 6)
        covering = [r for s, e, r in timed if s <= t < e]
        r = covering[-1] if covering else None
        out.append(
            {
                "frame": n,
                "time_s": t,
                "playthrough": r["playthrough"] if r else "",
                **{c: (r[c] if r and r.get(c) is not None else "") for c in _LABEL_KEYS},
                "on_change": 1 if t in starts_set else 0,
            }
        )
        n += 1
    return out


def midi_times(note: dict[str, Any], start_qb: Fraction) -> tuple[Fraction, Fraction]:
    """Return the (start, length) in quarters at which a note is written to MIDI, before overlaps.

    Principal notes keep their onset and duration. A grace note starts ``GRACE_LEAD`` before its
    onset (or at its onset if that would be before the piece starts) and lasts ``GRACE_QUARTERS``.
    An appoggiatura is first placed like a grace note here; :func:`midi_schedule` moves it onto
    the beat when its principal note can be found.

    Parameters
    ----------
    note : dict
        A row of the DCML ``notes`` table.
    start_qb : Fraction
        The note's onset in playing-order quarters.

    Returns
    -------
    tuple of (Fraction, Fraction)
        The start and the length, in quarter notes.

    Examples
    --------
    >>> midi_times({"duration_qb": Fraction(1)}, Fraction(4))
    (Fraction(4, 1), Fraction(1, 1))
    >>> midi_times({"gracenote": "acciaccatura"}, Fraction(4))
    (Fraction(31, 8), Fraction(1, 16))
    """
    if note.get("gracenote"):
        start = start_qb - GRACE_LEAD if start_qb >= GRACE_LEAD else start_qb
        return start, GRACE_QUARTERS
    return start_qb, _quarters(note.get("duration_qb"))


def _appoggiatura_share(principal_len: Fraction) -> Fraction:
    """Return the share of the principal taken by an appoggiatura: 2/3 if dotted, else 1/2."""
    x = principal_len * Fraction(2, 3)
    dotted = x > 0 and _is_power_of_two(x.numerator) and _is_power_of_two(x.denominator)
    return APPOGGIATURA_DOTTED_FRACTION if dotted else APPOGGIATURA_FRACTION


def _is_power_of_two(n: int) -> bool:
    return n > 0 and n & (n - 1) == 0


def _principal_for(attached: list[AttachedNote], k: int, claimed: set[int]) -> int | None:
    """Find the principal note an appoggiatura leans on: same staff and onset, nearest pitch."""
    a = attached[k]
    target = a.note.get("midi")
    best: tuple[int, int] | None = None
    for j, b in enumerate(attached):
        if j == k or j in claimed or b.note.get("gracenote"):
            continue
        if b.quarterbeats_playthrough != a.quarterbeats_playthrough:
            continue
        if b.note.get("staff") != a.note.get("staff") or b.note.get("midi") is None:
            continue
        if _quarters(b.note.get("duration_qb")) <= 0:
            continue
        gap = abs(int(b.note["midi"]) - int(target or 0))
        if best is None or gap < best[0]:
            best = (gap, j)
    return None if best is None else best[1]


def _after_grace_adjust(
    attached: list[AttachedNote], times: list[tuple[Fraction, Fraction]]
) -> None:
    """Move after-grace notes to the end of the preceding note in the same staff.

    DCML lists an after-grace (``grace16after`` and similar) at the onset of the following note,
    with zero duration. It is played after the preceding note: that note is shortened by
    ``GRACE_QUARTERS`` and the grace note takes that last sixteenth. Several after-graces on one
    preceding note share the same end point. With no preceding note, the grace stays where
    :func:`midi_times` put it.
    """
    anchors: dict[tuple[Any, Fraction], Fraction] = {}
    for k, a in enumerate(attached):
        if not str(a.note.get("gracenote") or "").endswith("after"):
            continue
        staff = a.note.get("staff")
        t = a.quarterbeats_playthrough
        prev = [
            j
            for j, b in enumerate(attached)
            if not b.note.get("gracenote")
            and b.note.get("staff") == staff
            and b.note.get("midi") is not None
            and b.quarterbeats_playthrough < t
            and _quarters(b.note.get("duration_qb")) > 0
        ]
        if not prev:
            continue
        latest = max(attached[j].quarterbeats_playthrough for j in prev)
        key = (staff, latest)
        if key not in anchors:
            group = [j for j in prev if attached[j].quarterbeats_playthrough == latest]
            end = min(times[j][0] + times[j][1] for j in group)
            cut = end - GRACE_QUARTERS
            for j in group:
                s0, l0 = times[j]
                if s0 + l0 > cut > s0:
                    times[j] = (s0, cut - s0)
            anchors[key] = cut
        times[k] = (anchors[key], GRACE_QUARTERS)


def tie_heads(attached: list[AttachedNote]) -> list[int]:
    """Return, for every attached note, the index of the note that strikes its sound.

    A DCML note with ``tied`` of 0 or -1 continues an earlier note of the same pitch and staff that
    ends exactly where it starts in the playing order, preferably in the same voice. It then maps to
    the first note of that tie chain. Every other note maps to itself, including a continuation with
    no such predecessor (for example after a repeat jump), which is struck again.

    Parameters
    ----------
    attached : list of AttachedNote
        Output of :func:`musicai.io.attach`.

    Returns
    -------
    list of int
        One index into ``attached`` per note.

    Examples
    --------
    The second note is tied over the barline to the third.

    >>> from musicai.io.dcml import attach
    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> notes = [{"mc": 1, "mc_onset": 0, "duration_qb": 2, "midi": 60, "staff": 1},
    ...          {"mc": 1, "mc_onset": Fraction(1, 2), "duration_qb": 2, "midi": 64,
    ...           "staff": 1, "tied": 1},
    ...          {"mc": 2, "mc_onset": 0, "duration_qb": 4, "midi": 64, "staff": 1, "tied": -1}]
    >>> tie_heads(attach(measures, [], notes))
    [0, 1, 1]
    """
    heads = list(range(len(attached)))
    open_ties: dict[tuple[Any, Any, Fraction], list[int]] = {}
    order = sorted(heads, key=lambda k: (attached[k].quarterbeats_playthrough, k))
    for k in order:
        note = attached[k].note
        if note.get("gracenote") or note.get("midi") is None or note.get("tied") in (None, ""):
            continue
        tied = int(note["tied"])
        start = attached[k].quarterbeats_playthrough
        if tied in (0, -1):
            waiting = open_ties.get((note.get("staff"), note["midi"], start), [])
            if waiting:
                voice = note.get("voice")
                j = next((j for j in waiting if attached[j].note.get("voice") == voice), waiting[0])
                waiting.remove(j)
                heads[k] = heads[j]
        if tied in (0, 1):
            end = start + _quarters(note.get("duration_qb"))
            open_ties.setdefault((note.get("staff"), note["midi"], end), []).append(k)
    return heads


def _end_quarters(attached: AttachedNote) -> Fraction:
    """Return where a note ends in the playthrough, free of float rounding."""
    return attached.quarterbeats_playthrough + _quarters(attached.note.get("duration_qb"))


def _is_coule(attached: list[AttachedNote], k: int, j: int) -> bool:
    """Whether grace note ``k`` fills a descending third down to its principal note ``j``.

    The upper note of the third must be a principal note of the same staff and voice that ends
    where note ``j`` starts, three or four semitones above it, with the grace pitch in between.
    """
    grace, low = attached[k].note, attached[j].note
    onset = attached[j].quarterbeats_playthrough
    return any(
        not b.note.get("gracenote")
        and b.note.get("midi") is not None
        and b.note.get("staff") == low.get("staff")
        and b.note.get("voice") == low.get("voice")
        and int(b.note["midi"]) - int(low["midi"]) in (3, 4)
        and int(low["midi"]) < int(grace["midi"]) < int(b.note["midi"])
        and _end_quarters(b) == onset
        for b in attached
    )


def _place_coules(
    attached: list[AttachedNote],
    times: list[tuple[Fraction, Fraction]],
    claimed: set[int],
) -> None:
    """Put every coulé on the beat in ``times``, and add the notes it moves to ``claimed``."""
    for k, a in enumerate(attached):
        kind = str(a.note.get("gracenote") or "")
        if not kind or kind.endswith("after"):
            continue
        j = _principal_for(attached, k, claimed)
        if j is None or a.note.get("midi") is None or not _is_coule(attached, k, j):
            continue
        p_start, p_len = times[j]
        if p_len <= GRACE_QUARTERS:
            continue
        times[k] = (p_start, GRACE_QUARTERS)
        times[j] = (p_start + GRACE_QUARTERS, p_len - GRACE_QUARTERS)
        claimed.update({j, k})


def midi_schedule(
    attached: list[AttachedNote],
    *,
    appoggiatura_fraction: Fraction | None = None,
    coule_on_beat: bool = False,
) -> list[tuple[Fraction, Fraction]]:
    """Return the MIDI (start, length) of every attached note, in the same order as ``attached``.

    An appoggiatura takes ``appoggiatura_fraction`` of its principal note, which is delayed by the
    same amount. If no principal is found, the appoggiatura stays a short grace note before the
    beat. With ``coule_on_beat``, a grace note that fills a descending third (a coulé), however
    it is encoded, starts when its principal note is due and lasts ``GRACE_QUARTERS``, and the
    principal starts that much late.
    A tie chain (see :func:`tie_heads`) is one sound: every note of it gets the start and
    length of the whole chain. Same-pitch overlaps are then removed by shortening the earlier note
    to end where the later one starts. MIDI cannot say which note-off closes which note-on when
    two notes of one pitch overlap, so every writer would pair them differently.
    Only notes that overlap are changed. Notes of one pitch that start together all get the
    length of the longest one.

    Parameters
    ----------
    attached : list of AttachedNote
        Output of :func:`musicai.io.attach`.
    appoggiatura_fraction : Fraction, optional
        The share of its principal note an appoggiatura takes. By default
        ``APPOGGIATURA_FRACTION``, or ``APPOGGIATURA_DOTTED_FRACTION`` for a dotted
        principal.
    coule_on_beat : bool, optional
        Play a coulé on the beat.

    Returns
    -------
    list of (Fraction, Fraction)
        The start and length of each note, in playing-order quarters.

    Raises
    ------
    ValueError
        If ``appoggiatura_fraction`` is given and is not between 0 and 1 (exclusive).

    Examples
    --------
    An appoggiatura on the third quarter takes half of its two-quarter principal note.

    >>> from musicai.io.dcml import attach
    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> notes = [{"mc": 1, "mc_onset": Fraction(1, 2), "midi": 62, "staff": 1,
    ...           "gracenote": "appoggiatura"},
    ...          {"mc": 1, "mc_onset": Fraction(1, 2), "duration_qb": 2, "midi": 60, "staff": 1}]
    >>> [(str(start), str(length)) for start, length in midi_schedule(attach(measures, [], notes))]
    [('2', '1'), ('3', '1')]
    """
    if appoggiatura_fraction is not None and not 0 < appoggiatura_fraction < 1:
        msg = f"appoggiatura_fraction must be between 0 and 1, got {appoggiatura_fraction!r}"
        raise ValueError(msg)
    times = [midi_times(a.note, a.quarterbeats_playthrough) for a in attached]
    claimed: set[int] = set()
    if coule_on_beat:
        _place_coules(attached, times, claimed)
    for k, a in enumerate(attached):
        if a.note.get("gracenote") != "appoggiatura" or k in claimed:
            continue
        j = _principal_for(attached, k, claimed)
        if j is None:
            continue
        p_start, p_len = times[j]
        share = (
            _appoggiatura_share(p_len) if appoggiatura_fraction is None else appoggiatura_fraction
        )
        times[k] = (p_start, p_len * share)
        times[j] = (p_start + p_len * share, p_len * (1 - share))
        claimed.update({j, k})
    _after_grace_adjust(attached, times)
    heads = tie_heads(attached)
    for k, head in enumerate(heads):
        if head != k:
            end = max(sum(times[head]), sum(times[k]))
            times[head] = (times[head][0], end - times[head][0])
    order = sorted(
        (k for k in range(len(attached)) if heads[k] == k),
        key=lambda k: (int(attached[k].note.get("midi") or 0), times[k][0], k),
    )
    _cut_overlaps(attached, times, order)
    return [times[head] for head in heads]


def _cut_overlaps(
    attached: list[AttachedNote], times: list[tuple[Fraction, Fraction]], order: list[int]
) -> None:
    """End each note where the next note of its pitch starts (``order``: by pitch, then start)."""
    groups = [
        list(group)
        for _, group in itertools.groupby(
            order, key=lambda k: (attached[k].note.get("midi"), times[k][0])
        )
    ]
    for group in groups:  # notes of one pitch that start together sound as the longest one
        longest = max(times[k][1] for k in group)
        for k in group:
            times[k] = (times[k][0], longest)
    for prev, cur in itertools.pairwise(groups):
        if attached[prev[0]].note.get("midi") != attached[cur[0]].note.get("midi"):
            continue
        p_start, p_len = times[prev[0]]
        c_start, _ = times[cur[0]]
        if p_start + p_len > c_start:
            for k in prev:
                times[k] = (p_start, c_start - p_start)


def timed_notes(
    attached: list[AttachedNote],
    *,
    bpm: float,
    tempo_map: list[tuple[Fraction, float]] | None = None,
    corpus: str | None = None,
) -> list[dict[str, Any]]:
    """Return the attached notes with ``onset_s`` and ``offset_s`` added.

    Parameters
    ----------
    attached : list of AttachedNote
        Output of :func:`musicai.io.attach`.
    bpm : float
        Tempo for the seconds conversion when ``tempo_map`` is not given.
    tempo_map : list of (Fraction, float), optional
        Printed tempo changes from :func:`read_tempo_map`. Seconds then follow those changes.
    corpus : str, optional
        Name of the DCML corpus folder. For the corpora in ``COULE_ON_BEAT_CORPORA`` a coulé
        sounds on the beat (see :func:`midi_schedule`).

    Returns
    -------
    list of dict
        One row per note per playthrough. A tied continuation has ``tie_continuation`` 1 and the
        MIDI times of the one note that sounds for the whole tie.

    Examples
    --------
    >>> from musicai.io.dcml import attach
    >>> measures = [{"mc": 1, "duration_qb": Fraction(4), "next": "2"},
    ...             {"mc": 2, "duration_qb": Fraction(4), "next": ""}]
    >>> harmonies = [{"mc": 1, "mc_onset": Fraction(0), "numeral": "I"},
    ...              {"mc": 2, "mc_onset": Fraction(0), "numeral": "V"}]
    >>> notes = [{"mc": 1, "mc_onset": Fraction(0), "duration_qb": Fraction(4), "midi": 60},
    ...          {"mc": 2, "mc_onset": Fraction(0), "duration_qb": Fraction(4), "midi": 67}]
    >>> rows = timed_notes(attach(measures, harmonies, notes), bpm=120)
    >>> [(r["midi"], r["onset_s"], r["offset_s"], r["numeral"]) for r in rows]
    [(60, 0.0, 2.0, 'I'), (67, 2.0, 4.0, 'V')]
    """
    rows: list[dict[str, Any]] = []
    segs = _segments(tempo_map, bpm)
    schedule = midi_schedule(attached, coule_on_beat=corpus in COULE_ON_BEAT_CORPORA)
    heads = tie_heads(attached)
    for k, (a, (midi_start, midi_len)) in enumerate(zip(attached, schedule, strict=True)):
        dur = Fraction(a.note.get("duration_qb") or 0)
        start = a.quarterbeats_playthrough
        rows.append(
            {
                "note_id": a.note_id,
                "playthrough": a.playthrough,
                "mc": a.mc,
                "onset_qb": start,
                "onset_s": round(seconds_map(start, segs), 6),
                "offset_s": round(seconds_map(start + dur, segs), 6),
                "midi_onset_s": round(seconds_map(midi_start, segs), 6),
                "midi_offset_s": round(seconds_map(midi_start + midi_len, segs), 6),
                "midi": a.note.get("midi"),
                "staff": a.note.get("staff"),
                "voice": a.note.get("voice"),
                "gracenote": a.note.get("gracenote") or "",
                "crosses_change": int(a.crosses_change),
                "tie_continuation": int(heads[k] != k),
                **{c: (a.harmony or {}).get(c) or "" for c in _LABEL_KEYS},
            }
        )
    return rows


def write_tsv(rows: list[dict[str, Any]], path: str | Path, columns: list[str]) -> Path:
    """Write rows as a TSV with the given columns, in order.

    Parameters
    ----------
    rows : list of dict
        The rows. A missing or ``None`` value gives an empty cell.
    path : str or Path
        The file to write.
    columns : list of str
        The columns to write, which are also the header line.

    Returns
    -------
    Path
        The path written.

    Examples
    --------
    >>> import tempfile
    >>> tmp = tempfile.TemporaryDirectory()
    >>> out = write_tsv([{"frame": 0, "numeral": "I"}], Path(tmp.name) / "frames.tsv",
    ...                 ["frame", "numeral"])
    >>> [line.split() for line in out.read_text().splitlines()]
    [['frame', 'numeral'], ['0', 'I']]
    >>> tmp.cleanup()
    """
    out = Path(path)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for r in rows:
            writer.writerow(["" if r.get(c) is None else r.get(c) for c in columns])
    return out


def read_tremolos(chords_path: str | Path) -> dict[str, str]:
    """Map each chord id to its tremolo code (for example ``r8``, ``c16``) from a DCML chords table.

    Parameters
    ----------
    chords_path : str or Path
        A ``*.chords.tsv`` file from a DCML corpus.

    Returns
    -------
    dict
        ``chord_id`` to tremolo code, for chords that carry one.

    Examples
    --------
    >>> import tempfile
    >>> tmp = tempfile.TemporaryDirectory()
    >>> chords = Path(tmp.name) / "piece.chords.tsv"
    >>> rows = [{"chord_id": 0}, {"chord_id": 1, "tremolo": "r8"}]
    >>> _ = write_tsv(rows, chords, ["chord_id", "tremolo"])
    >>> read_tremolos(chords)
    {'1': 'r8'}
    >>> tmp.cleanup()
    """
    return {
        str(r["chord_id"]): str(r["tremolo"])
        for r in read_table(chords_path)
        if r.get("chord_id") and r.get("tremolo")
    }


def _repeat_pieces(
    start: Fraction, length: Fraction, code: str | None
) -> list[tuple[Fraction, Fraction]]:
    """Split one note into the repeats of a single-note tremolo, or return it unchanged."""
    if not code or not code.startswith("r"):
        return [(start, length)]
    step = TREMOLO_STEP.get(code[1:])
    if step is None or length <= 0:
        return [(start, length)]
    count = max(1, round(length / step))
    sub = length / count
    return [(start + i * sub, sub) for i in range(count)]


def write_midi(
    attached: list[AttachedNote],
    path: str | Path,
    *,
    bpm: float = 100.0,
    tremolo: str = "off",
    tremolos: dict[str, str] | None = None,
    tempo_map: list[tuple[Fraction, float]] | None = None,
    corpus: str | None = None,
) -> Path:
    """Write the attached notes as a Standard MIDI File with the labels as lyrics.

    One track per staff. The Roman numeral is set as a lyric on the first note of each new label
    (by playthrough and label position), so it shows in a DAW and survives a MIDI round trip.

    Parameters
    ----------
    attached : list of AttachedNote
        Output of :func:`musicai.io.attach`.
    path : str or Path
        The MIDI file to write.
    bpm : float, optional
        Tempo in beats per minute when ``tempo_map`` is not given, and before its first
        marking.
    tremolo : {"off", "repeat"}, optional
        "off" (default) writes each note once. "repeat" writes single-note tremolos as repeated
        notes at their speed. Repeats are MIDI-only: they have no rows in ``timed_notes``.
    tremolos : dict, optional
        Chord id to tremolo code, from :func:`read_tremolos`. Required for ``tremolo="repeat"``.
    tempo_map : list of (Fraction, float), optional
        Printed tempo changes from :func:`read_tempo_map`, written as tempo marks.
    corpus : str, optional
        Name of the DCML corpus folder. Give the same value as to :func:`timed_notes`.

    Returns
    -------
    Path
        The path written.

    Raises
    ------
    ImportError
        If music21 is not installed.
    ValueError
        If ``tremolo`` is not a known mode, or ``"repeat"`` is asked without ``tremolos``.

    Examples
    --------
    >>> write_midi(attached, "rendered.mid", bpm=96)  # doctest: +SKIP
    PosixPath('rendered.mid')
    """
    if tremolo not in TREMOLO_MODES:
        msg = f"tremolo must be one of {TREMOLO_MODES}, got {tremolo!r}"
        raise ValueError(msg)
    if tremolo == "repeat" and tremolos is None:
        msg = "tremolo='repeat' needs tremolos from read_tremolos"
        raise ValueError(msg)
    m21 = _require()
    score = m21.stream.Score()
    schedule = midi_schedule(attached, coule_on_beat=corpus in COULE_ON_BEAT_CORPORA)
    heads = tie_heads(attached)
    parts: dict[int, Any] = {}
    last_label: dict[int, tuple[dict[str, Any], int]] = {}  # staff: (label row, playthrough)
    for k, a, (start, length) in sorted(
        zip(range(len(attached)), attached, schedule, strict=True),
        key=lambda row: (row[1].quarterbeats_playthrough, row[1].note_id),
    ):
        staff = int(a.note.get("staff") or 1)
        if staff not in parts:
            part = m21.stream.Part()
            for pos, qpm in _segments(tempo_map, bpm):
                part.insert(float(pos), m21.tempo.MetronomeMark(number=qpm))
            parts[staff] = part
        part = parts[staff]
        midi = a.note.get("midi")
        if midi is None or heads[k] != k:
            continue
        code = (tremolos or {}).get(str(a.note.get("chord_id"))) if tremolo == "repeat" else None
        for i, (piece_start, piece_len) in enumerate(_repeat_pieces(start, length, code)):
            note = m21.note.Note()
            note.pitch.ps = float(int(midi))
            note.quarterLength = float(piece_len)
            part.insert(float(piece_start), note)
            label = a.harmony.get("numeral") if a.harmony else None
            if i == 0 and a.harmony and label and _is_new_label(a, last_label.get(staff)):
                note.lyric = str(label)
                last_label[staff] = (a.harmony, a.playthrough)
    for staff in sorted(parts):
        score.insert(0, parts[staff])
    out = Path(path)
    score.write("midi", fp=str(out))
    return out


def _is_new_label(a: AttachedNote, last: tuple[dict[str, Any], int] | None) -> bool:
    """Whether a note's label differs from the last one given a lyric on its staff.

    A label carried into later measures is the same label. The same row met again in its own
    measure in another playthrough (a repeat) is a new one.
    """
    if last is None or last[0] is not a.harmony or a.harmony is None:
        return True
    carried = a.harmony.get("mc") != a.mc
    return not carried and last[1] != a.playthrough


#: Durations that are not exact binary values are rounded to this denominator, which recovers
#: triplets written as decimals (0.333333).
_TUPLET_DENOMINATOR = 48


def _quarters(value: Any) -> Fraction:
    """Return a duration cell in quarter notes (``GRACE_QUARTERS`` for none or zero).

    Binary values (1/64, 3/128) and values in 48ths are kept exactly. Any other value is
    taken as a rounded decimal and moved to the nearest 48th.
    """
    qb = Fraction(value or 0)
    if qb.denominator > _TUPLET_DENOMINATOR and not _is_power_of_two(qb.denominator):
        qb = qb.limit_denominator(_TUPLET_DENOMINATOR)
    return qb if qb > 0 else GRACE_QUARTERS


def render_audio(
    midi: str | Path,
    wav: str | Path,
    soundfont: str | Path,
    *,
    fluidsynth: str = "fluidsynth",
    sample_rate: int = 44100,
) -> Path:
    """Render a MIDI file to WAV with FluidSynth, non-interactively.

    Parameters
    ----------
    midi : str or Path
        The input MIDI file.
    wav : str or Path
        The output WAV file.
    soundfont : str or Path
        A SoundFont (``.sf2``).
    fluidsynth : str, optional
        The FluidSynth executable (a path, or a name on ``PATH``).
    sample_rate : int, optional
        Output sample rate in Hz.

    Returns
    -------
    Path
        The WAV file written.

    Raises
    ------
    subprocess.CalledProcessError
        If FluidSynth fails.

    Examples
    --------
    >>> render_audio("rendered.mid", "rendered.wav", "piano.sf2")  # doctest: +SKIP
    PosixPath('rendered.wav')
    """
    out = Path(wav)
    subprocess.run(
        [
            fluidsynth,
            "-ni",
            "-F",
            str(out),
            "-r",
            str(sample_rate),
            str(soundfont),
            str(midi),
        ],
        check=True,
        capture_output=True,
    )
    return out


def write_manifest(path: str | Path, /, **settings: Any) -> Path:
    """Write the render settings and limits as JSON, for reproduction.

    The file holds every setting given by keyword, then ``limits`` (the text of ``LIMITS``).

    Parameters
    ----------
    path : str or Path
        The JSON file to write. Positional only, so a setting may itself be named ``path``.
    **settings : Any
        The settings to record. A value JSON cannot hold (a ``Fraction``, a ``Path``) is
        written as its string.

    Returns
    -------
    Path
        The path written.

    Raises
    ------
    ValueError
        If a setting is named ``limits``, which the file keeps for ``LIMITS``.

    Examples
    --------
    >>> import tempfile
    >>> tmp = tempfile.TemporaryDirectory()
    >>> out = write_manifest(Path(tmp.name) / "manifest.json", bpm=96, path="scores/piece")
    >>> sorted(json.loads(out.read_text()))
    ['bpm', 'limits', 'path']
    >>> tmp.cleanup()
    """
    if "limits" in settings:
        msg = f"a setting cannot be named 'limits', got limits={settings['limits']!r}"
        raise ValueError(msg)
    out = Path(path)
    payload = {**settings, "limits": list(LIMITS)}
    out.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return out


__all__ = [
    "APPOGGIATURA_DOTTED_FRACTION",
    "APPOGGIATURA_FRACTION",
    "COULE_ON_BEAT_CORPORA",
    "GRACE_LEAD",
    "GRACE_QUARTERS",
    "GRADUAL_TEXT",
    "LIMITS",
    "RAMP_FALLBACK",
    "RAMP_LIMIT",
    "RAMP_REACH_QB",
    "RAMP_STEPS",
    "TREMOLO_MODES",
    "TREMOLO_STEP",
    "frames",
    "midi_schedule",
    "midi_times",
    "ramp_tempo_map",
    "read_tempo_map",
    "read_text_spans",
    "read_tremolos",
    "render_audio",
    "seconds",
    "seconds_map",
    "spans",
    "tempo_for_piece",
    "tie_heads",
    "timed_notes",
    "write_manifest",
    "write_midi",
    "write_tsv",
]
