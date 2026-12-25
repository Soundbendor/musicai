"""Read DCML harmony and note tables and attach each note to the harmony that sounds under it.

DCML corpora (https://github.com/DCMLab/dcml_corpora) store each piece as TSV tables:
``measures`` (the measure list with repeat and jump information), ``harmonies`` (one row per
chord label, in the folded score) and ``notes`` (one row per note, also folded). The folded
tables give each measure once, so a repeated passage appears once. Attaching a label to a
note needs the *unrolled* timeline: every playthrough of every measure, with each note and
label copied into each playthrough it sounds in.

This module needs only the standard library. It reads the three tables as plain dictionaries,
unrolls the measures from their ``next`` column, and joins notes to harmonies by playthrough and
by position within the measure. A note is labeled with the harmony whose start is at or before its
onset; ``crosses_change`` marks notes that sound past the next label change.

Units: ``mc_onset`` is in whole notes from the start of the measure, and ``duration_qb`` is in
quarter notes. ``quarterbeats_playthrough`` is the sum of measure durations before the measure in
playing order, plus ``4 * mc_onset``. On K279-2 this reproduces DCML's ``quarterbeats_playthrough``
on all 312 unfolded harmony rows and all 1243 notes of the folded table.

Repeats and alternative endings are unrolled from the ``next`` column: a measure with several
successors takes them in order on successive visits. Ties across barlines are not merged.
"""

from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

__all__ = [
    "LABEL_COLUMNS",
    "AttachedNote",
    "attach",
    "read_score_marks",
    "read_table",
    "unroll",
    "write_attached",
]

#: Columns that hold exact positions and are converted to ``Fraction``.
_FRACTIONS = frozenset({"quarterbeats", "duration_qb", "mc_onset", "quarterbeats_playthrough"})
#: Columns that hold measure counts and are converted to ``int``.
_INTS = frozenset({"mc", "mn"})


def read_table(path: str | Path) -> list[dict[str, Any]]:
    """Read a DCML TSV table as a list of rows.

    Position columns (``quarterbeats``, ``duration_qb``, ``mc_onset``,
    ``quarterbeats_playthrough``) become ``Fraction``; measure counts (``mc``, ``mn``) become
    ``int``. Empty cells, and the missing cells of a short row, become ``None``. Other cells
    stay strings. A byte order mark at the start of the file is skipped.

    Parameters
    ----------
    path : str or Path
        A ``.tsv`` file with a header line.

    Returns
    -------
    list of dict
        One dictionary per row, keyed by the header names.

    Raises
    ------
    ValueError
        If a row has more cells than the header, or a position or measure cell is not a
        number. The message names the file, the line and the column.

    Examples
    --------
    >>> rows = read_table("harmonies.tsv")      # doctest: +SKIP
    >>> rows[0]["numeral"], rows[0]["mc_onset"] # doctest: +SKIP
    ('I', Fraction(0, 1))
    """
    rows: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for raw in reader:
            where = f"{path}, line {reader.line_num}"
            if None in raw:  # csv files the cells past the header under the key None
                msg = f"{where}: the row has more cells than the header"
                raise ValueError(msg)
            row: dict[str, Any] = {}
            for key, value in raw.items():
                if value is None or value.strip() == "":
                    row[key] = None
                elif key in _FRACTIONS or key in _INTS:
                    try:
                        row[key] = Fraction(value.strip()) if key in _FRACTIONS else int(value)
                    except (ValueError, ZeroDivisionError):
                        kind = "a number" if key in _FRACTIONS else "a whole number"
                        msg = f"{where}: {key} must be {kind}, got {value!r}"
                        raise ValueError(msg) from None
                else:
                    row[key] = value
            rows.append(row)
    return rows


def unroll(
    measures: list[dict[str, Any]],
    *,
    fine: int | None = None,
    ds_from: int | None = None,
) -> list[int]:
    """Return the measure numbers (``mc``) in playing order.

    The walk starts at the first measure and follows ``next``. When a measure lists more than one
    successor, its k-th visit takes the k-th successor. This covers a plain repeat (an ``end``
    measure listing the repeat start, then the exit) and alternative endings (a measure listing the
    first and second ending, so the first pass takes the first ending and the second pass the
    second). A back-jump (D.C., D.S., repeat) is taken once: after it, the walk continues to
    ``mc + 1``. Once a multi-successor measure has used its list, later visits take its last entry
    (the exit after the repeats).

    Parameters
    ----------
    measures : list of dict
        Rows of a DCML ``measures`` table, as from :func:`musicai.io.read_dcml_table`.
    fine : int, optional
        The measure marked "Fine" in the score (see :func:`read_score_marks`). After a D.S. jump,
        the walk stops here. Tables encode this stop in ``next`` for some pieces only.
    ds_from : int, optional
        The measure marked "D.S." or "D.C." in the score. The stop at ``fine`` applies only
        after the jump taken from this measure.

    Returns
    -------
    list of int
        ``mc`` values in playing order; playthrough ``k`` (1-based) is element ``k - 1``.

    Raises
    ------
    ValueError
        If ``measures`` is empty, a row has no ``mc``, a ``next`` cell is not a list of
        measure numbers, a referred measure is missing or the walk does not end.

    Examples
    --------
    Measures 1 and 2 are repeated, then measure 3 ends the piece.

    >>> unroll([{"mc": 1, "next": "2"}, {"mc": 2, "next": "1, 3"}, {"mc": 3, "next": ""}])
    [1, 2, 1, 2, 3]
    """
    if not measures:
        msg = "measures must list at least one measure, got none"
        raise ValueError(msg)
    by_mc = {_mc_of(m, "measures", i): m for i, m in enumerate(measures)}
    successors = {mc: _next_list(m) for mc, m in by_mc.items()}
    order: list[int] = []
    visits: dict[int, int] = {}
    mc = min(by_mc)
    limit = 10 * len(by_mc) * len(by_mc)
    ds_taken = False
    while mc != -1:
        if mc not in by_mc:
            msg = f"measure {mc} is referred to but not listed"
            raise ValueError(msg)
        order.append(mc)
        if len(order) > limit:
            msg = "the measure walk does not end; check the next column"
            raise ValueError(msg)
        k = visits.get(mc, 0)
        visits[mc] = k + 1
        nxt = successors[mc]
        if fine is not None and ds_taken and mc == fine:
            mc = -1
            continue
        if fine is not None and mc == fine and nxt == [-1] and not ds_taken:
            # A Fine that ends the piece only after the D.S.; on the first pass play on.
            mc = mc + 1 if mc + 1 in by_mc else -1
        elif not nxt:
            mc = -1
        elif len(nxt) == 1:
            back_again = k > 0 and nxt[0] <= mc
            if mc == ds_from and nxt[0] <= mc:
                ds_taken = True
            mc = (mc + 1 if mc + 1 in by_mc else -1) if back_again else nxt[0]
        elif ds_taken and fine in nxt:
            # After a D.S., the first ending that holds the Fine is the last one played.
            mc = fine
        else:
            mc = nxt[min(k, len(nxt) - 1)]
    return order


def read_score_marks(path: str | Path) -> tuple[int | None, int | None]:
    """Find the "Fine" and the "D.S." or "D.C." measures in a MuseScore 3 file.

    The text of a mark is read through its formatting tags (``<b>Fine</b>``).

    Parameters
    ----------
    path : str or Path
        A ``.mscx`` file from the DCML ``MS3`` folder.

    Returns
    -------
    tuple of (int or None, int or None)
        The 1-based measure numbers of the first "Fine" text and of the first "D.S." or "D.C."
        text in the first staff, or None when the score has no such mark.

    Examples
    --------
    >>> import tempfile
    >>> tmp = tempfile.TemporaryDirectory()
    >>> score = Path(tmp.name) / "piece.mscx"
    >>> _ = score.write_text(
    ...     "<museScore><Staff><Measure/><Measure><text>Fine</text></Measure>"
    ...     "<Measure><text>D.S. al Fine</text></Measure></Staff></museScore>"
    ... )
    >>> read_score_marks(score)
    (2, 3)
    >>> tmp.cleanup()
    """
    root = ET.parse(path).getroot()
    staff = next((st for st in root.iter("Staff") if st.find("Measure") is not None), None)
    if staff is None:
        return None, None
    fine: int | None = None
    ds: int | None = None
    for i, measure in enumerate(staff.findall("Measure"), start=1):
        for el in measure.iter("text"):
            text = " ".join("".join(el.itertext()).split())
            if fine is None and re.fullmatch(r"(?i)fine\.?", text):
                fine = i
            if ds is None and re.search(r"D\.\s?[SC]\.", text):
                ds = i
    return fine, ds


def _next_list(row: dict[str, Any]) -> list[int]:
    cell = str(row.get("next") or "")
    try:
        return [int(x) for x in cell.replace(";", ",").split(",") if x.strip()]
    except ValueError:
        msg = f"measure {row.get('mc')}: next must list measure numbers, got {cell!r}"
        raise ValueError(msg) from None


def _mc_of(row: dict[str, Any], table: str, index: int) -> int:
    """Return a row's measure count, or raise an error that names the row."""
    try:
        return int(row["mc"])
    except (KeyError, TypeError, ValueError):
        msg = f"{table} row {index}: mc must be a measure number, got {row.get('mc')!r}"
        raise ValueError(msg) from None


def _fraction_of(row: dict[str, Any], column: str, table: str, index: int) -> Fraction:
    """Return a row's position cell as a ``Fraction``, or raise an error that names the row."""
    try:
        return Fraction(row[column])
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        msg = f"{table} row {index}: {column} must be a number, got {row.get(column)!r}"
        raise ValueError(msg) from None


@dataclass(frozen=True)
class AttachedNote:
    """One note in one playthrough, with the harmony in force at its onset.

    Parameters
    ----------
    note_id : int
        The index of the row in the notes table.
    playthrough : int
        1-based position in the unrolled score.
    mc : int
        The measure in the folded score.
    quarterbeats_playthrough : Fraction
        Onset in the unrolled timeline, in quarter notes from the start.
    note : dict
        The note row.
    harmony : dict or None
        The row of the last harmony label at or before the onset, in playing order, or
        ``None`` for a note before the first label. A label stays in force over barlines
        until the next label.
    crosses_change : bool
        True if the note sounds past the start of the next label, in its own measure or a
        later one.

    Examples
    --------
    >>> m = [{"mc": 1, "duration_qb": Fraction(4), "next": ""}]
    >>> h = [{"mc": 1, "mc_onset": Fraction(0), "numeral": "I"},
    ...      {"mc": 1, "mc_onset": Fraction(1, 2), "numeral": "V"}]
    >>> n = [{"mc": 1, "mc_onset": Fraction(1, 4), "duration_qb": Fraction(2), "midi": 60}]
    >>> note = attach(m, h, n)[0]
    >>> note.playthrough, note.quarterbeats_playthrough, note.harmony["numeral"]
    (1, Fraction(1, 1), 'I')
    >>> note.crosses_change
    True
    """

    note_id: int
    playthrough: int
    mc: int
    quarterbeats_playthrough: Fraction
    note: dict[str, Any]
    harmony: dict[str, Any] | None
    crosses_change: bool


def attach(
    measures: list[dict[str, Any]],
    harmonies: list[dict[str, Any]],
    notes: list[dict[str, Any]],
    *,
    fine: int | None = None,
    ds_from: int | None = None,
) -> list[AttachedNote]:
    """Unroll the score and attach each note to the harmony in force at its onset.

    Parameters
    ----------
    measures, harmonies, notes : list of dict
        Rows of the DCML ``measures``, ``harmonies`` and ``notes`` tables, as from
        :func:`musicai.io.read_dcml_table`.
    fine : int, optional
        The measure marked *Fine*, where the last pass ends.
    ds_from : int, optional
        The measure marked *D.S.* or *D.C.*, from which the score jumps back.

    Returns
    -------
    list of AttachedNote
        One per note per playthrough, in playing order. A note in a measure
        that is never played gives no row.

    Raises
    ------
    ValueError
        If the measures cannot be unrolled (the walk through the repeats does not end), or a
        row lacks its ``mc``, ``mc_onset`` or (for a measure) ``duration_qb``.

    Examples
    --------
    >>> m = [{"mc": 1, "duration_qb": Fraction(4), "repeats": None, "next": "2"},
    ...      {"mc": 2, "duration_qb": Fraction(4), "repeats": None, "next": ""}]
    >>> h = [{"mc": 1, "mc_onset": Fraction(0), "duration_qb": Fraction(4), "numeral": "I"}]
    >>> n = [{"mc": 2, "mc_onset": Fraction(0), "duration_qb": Fraction(1), "midi": 60}]
    >>> [(a.playthrough, a.harmony["numeral"]) for a in attach(m, h, n)]
    [(2, 'I')]
    """
    order = unroll(measures, fine=fine, ds_from=ds_from)
    starts = _playthrough_starts(order, _durations(measures))
    timeline = _label_timeline(order, starts, harmonies)
    changes = [start for start, _, _ in timeline]
    notes_by_mc: dict[int, list[tuple[int, dict[str, Any], Fraction]]] = {}
    for i, n in enumerate(notes):
        onset = _fraction_of(n, "mc_onset", "notes", i)  # whole notes from the measure start
        notes_by_mc.setdefault(_mc_of(n, "notes", i), []).append((i, n, onset))

    out: list[AttachedNote] = []
    for k, mc in enumerate(order, start=1):
        for note_id, note, onset in notes_by_mc.get(mc, []):
            start = starts[k - 1] + 4 * onset
            end = start + Fraction(note.get("duration_qb") or 0)
            at = bisect_right(changes, start)  # the labels that start at or before the onset
            out.append(
                AttachedNote(
                    note_id=note_id,
                    playthrough=k,
                    mc=mc,
                    quarterbeats_playthrough=start,
                    note=note,
                    harmony=timeline[at - 1][2] if at else None,
                    crosses_change=at < len(changes) and changes[at] < end,
                )
            )
    return out


def _durations(measures: list[dict[str, Any]]) -> dict[int, Fraction]:
    """Return each measure's length in quarter notes, keyed by ``mc``."""
    return {
        _mc_of(m, "measures", i): _fraction_of(m, "duration_qb", "measures", i)
        for i, m in enumerate(measures)
    }


def _playthrough_starts(order: list[int], duration: dict[int, Fraction]) -> list[Fraction]:
    starts: list[Fraction] = []
    t = Fraction(0)
    for mc in order:
        starts.append(t)
        t += duration[mc]
    return starts


def _label_timeline(
    order: list[int], starts: list[Fraction], harmonies: list[dict[str, Any]]
) -> list[tuple[Fraction, int, dict[str, Any]]]:
    """Return every label of every playthrough as (start, playthrough, row), in playing order.

    ``start`` is in quarter notes on the unrolled timeline. A label is in force from its
    start to the start of the next entry, whatever measure that is in.
    """
    by_mc: dict[int, list[tuple[Fraction, dict[str, Any]]]] = {}
    for i, h in enumerate(harmonies):
        onset = _fraction_of(h, "mc_onset", "harmonies", i)
        by_mc.setdefault(_mc_of(h, "harmonies", i), []).append((onset, h))
    for labels in by_mc.values():
        labels.sort(key=lambda pair: pair[0])
    return [
        (starts[k - 1] + 4 * onset, k, h)
        for k, mc in enumerate(order, start=1)
        for onset, h in by_mc.get(mc, [])
    ]


#: Harmony columns written by :func:`write_attached` by default.
LABEL_COLUMNS = ("numeral", "form", "figbass", "localkey", "globalkey", "chord", "cadence")


def write_attached(
    attached: list[AttachedNote],
    path: str | Path,
    *,
    label_columns: tuple[str, ...] = LABEL_COLUMNS,
) -> Path:
    """Write attached notes as a TSV, one row per note per playthrough.

    Columns are ``note_id``, ``playthrough``, ``mc``, ``quarterbeats_playthrough``,
    ``crosses_change``, then every other note column, then ``label_<name>`` for each name in
    ``label_columns``. A note column with the name of one of the first five (``mc``, say) is
    not written a second time. A note with no label gets empty label cells.

    Parameters
    ----------
    attached : list of AttachedNote
        The result of :func:`musicai.io.attach`.
    path : str or Path
        The output file.
    label_columns : tuple of str, optional
        Harmony columns to include.

    Returns
    -------
    Path
        The path written.

    Examples
    --------
    >>> write_attached(attach(measures, harmonies, notes), "labeled.tsv")  # doctest: +SKIP
    PosixPath('labeled.tsv')
    """
    out = Path(path)
    fixed = ["note_id", "playthrough", "mc", "quarterbeats_playthrough", "crosses_change"]
    note_cols: list[str] = []
    for a in attached:
        for key in a.note:
            if key not in note_cols and key not in fixed:
                note_cols.append(key)
    head = [*fixed, *note_cols, *(f"label_{c}" for c in label_columns)]
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(head)
        for a in attached:
            label = a.harmony or {}
            row: list[Any] = [
                a.note_id,
                a.playthrough,
                a.mc,
                a.quarterbeats_playthrough,
                "1" if a.crosses_change else "0",
                *(a.note.get(c, "") if a.note.get(c) is not None else "" for c in note_cols),
                *(label.get(c, "") if label.get(c) is not None else "" for c in label_columns),
            ]
            writer.writerow(row)
    return out
