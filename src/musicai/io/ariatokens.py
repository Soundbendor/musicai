"""Match our timed notes to ariautils tokenizer notes, so harmony labels can follow the tokens.

ariautils' ``AbsTokenizer`` (default settings) writes each note as three tokens: ``('piano',
pitch, velocity)``, ``('onset', ms)`` and ``('dur', ms)``. Onsets are in milliseconds from the
start of a 5000 ms window, and a ``'<T>'`` token starts each window. The tokenizer also reorders
notes, so the i-th token is not the i-th row of a TSV. This module therefore matches notes by
content: absolute onset (ms), pitch and duration (ms), within a tolerance.

Absolute times come from ``AbsTokenizer.detokenize``, which returns each note's start and end in
milliseconds. Counting ``'<T>'`` windows does not work, because the tokenizer skips empty windows.

Settings: default ``AbsTokenizer`` and ``MidiDict.from_midi``. Not tested: multi-instrument files,
sustain pedal, augmentation, non-default tokenizer settings.

Requires ariautils (``ariautils`` on PyPI does not resolve; install from the aria-utils GitHub
repository).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TokenNote:
    """One note as the tokenizer wrote it.

    Parameters
    ----------
    index : int
        Position among the notes, in tokenizer order.
    abs_ms : int
        Onset from the start of the piece, in milliseconds (window start plus onset).
    pitch : int
        MIDI pitch.
    dur_ms : int
        Duration in milliseconds.

    Examples
    --------
    >>> note = TokenNote(index=0, abs_ms=500, pitch=60, dur_ms=250)
    >>> note.abs_ms + note.dur_ms
    750
    """

    index: int
    abs_ms: int
    pitch: int
    dur_ms: int


def _require() -> tuple[Any, Any]:
    try:
        from ariautils.midi import MidiDict  # noqa: PLC0415
        from ariautils.tokenizer import AbsTokenizer  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - depends on the environment
        msg = "ariautils is needed; install it from the aria-utils GitHub repository"
        raise ImportError(msg) from exc
    return MidiDict, AbsTokenizer


def tokenize_notes(midi: str | Path) -> list[TokenNote]:
    """Tokenize a MIDI file with the default AbsTokenizer and return its notes.

    Times come from the tokenizer's own detokenization (note start and end in milliseconds), not
    from counting windows, because the tokenizer skips empty windows.

    Parameters
    ----------
    midi : str or Path
        A MIDI file.

    Returns
    -------
    list of TokenNote
        Notes in the order the tokenizer produced them, with absolute onsets.

    Raises
    ------
    ImportError
        If ariautils is not installed.
    ValueError
        If the detokenized note count differs from the token count.

    Examples
    --------
    The call needs ariautils and a MIDI file, so it is not run here:

    >>> notes = tokenize_notes("piece.mid")  # doctest: +SKIP
    >>> notes[0]  # doctest: +SKIP
    TokenNote(index=0, abs_ms=0, pitch=60, dur_ms=500)
    """
    midi_dict_cls, tokenizer_cls = _require()
    tokenizer = tokenizer_cls()
    tokens = tokenizer.tokenize(midi_dict_cls.from_midi(str(midi)))
    n_tokens = sum(1 for t in tokens if isinstance(t, tuple) and t and t[0] == "piano")
    back = tokenizer.detokenize(tokens)
    msgs = [m for m in back.note_msgs if m.get("type") == "note"]
    if len(msgs) != n_tokens:
        msg = f"{len(msgs)} notes after detokenizing, {n_tokens} note tokens"
        raise ValueError(msg)
    notes = []
    for i, m in enumerate(msgs):
        data = m["data"]
        notes.append(
            TokenNote(
                index=i,
                abs_ms=int(data["start"]),
                pitch=int(data["pitch"]),
                dur_ms=int(data["end"]) - int(data["start"]),
            )
        )
    return notes


def match_notes(
    rows: list[dict[str, Any]],
    tokens: list[TokenNote],
    *,
    tol_ms: int = 10,
) -> tuple[list[int | None], dict[str, int]]:
    """Match each timed note to a tokenizer note by onset, pitch and duration.

    Times are compared within ``tol_ms``, after aligning rows to their first onset (the tokenizer
    trims leading silence). The tolerance is 10 ms, not exact, because the tokenizer
    quantizes times (and MIDI ticks add their own rounding), so a note can move by a few
    milliseconds. Two passes: the first requires onset and duration within tolerance; the second,
    for rows left over, requires only onset and pitch. The closest candidate is taken.

    Parameters
    ----------
    rows : list of dict
        Timed notes with ``onset_s``, ``offset_s`` and ``midi``, as from
        :func:`musicai.io.dcml_export.timed_notes`. ``midi_onset_s`` and ``midi_offset_s`` are used
        when present, because grace notes are written earlier than their DCML onset.
    tokens : list of TokenNote
        From :func:`tokenize_notes`.
    tol_ms : int, optional
        Allowed difference in onset and duration, in milliseconds.

    Returns
    -------
    matches : list of int or None
        For each row, the index of the matching token note, or None.
    counts : dict
        ``matched``, ``matched_onset_pitch`` (second pass), ``unmatched_rows``,
        ``unmatched_tokens``, and ``ambiguous`` (first-pass rows with more than one candidate).
        A row with ``tie_continuation`` takes the match of the note that holds it.

    Examples
    --------
    The tokenizer wrote the two notes in the other order, and moved one by 4 ms:

    >>> rows = [
    ...     {"onset_s": 0.0, "offset_s": 0.5, "midi": 60},
    ...     {"onset_s": 0.5, "offset_s": 1.0, "midi": 64},
    ... ]
    >>> tokens = [TokenNote(0, 504, 64, 500), TokenNote(1, 0, 60, 500)]
    >>> matches, counts = match_notes(rows, tokens)
    >>> matches
    [1, 0]
    >>> counts["matched"], counts["unmatched_tokens"]
    (2, 0)
    """
    by_pitch: dict[int, list[TokenNote]] = {}
    for t in tokens:
        by_pitch.setdefault(t.pitch, []).append(t)
    # The tokenizer trims leading silence (its first token is at 0 ms), so align the rows to their
    # own first onset. A pickup in the score then does not shift every note.
    origin = min((float(r.get("midi_onset_s", r["onset_s"])) for r in rows), default=0.0) * 1000
    token_origin = min((t.abs_ms for t in tokens), default=0)
    tok_ms = {t.index: t.abs_ms - token_origin for t in tokens}
    keys = []
    for r in rows:
        on_s = float(r.get("midi_onset_s", r["onset_s"])) * 1000 - origin
        off_s = float(r.get("midi_offset_s", r["offset_s"])) * 1000 - origin
        keys.append((on_s, off_s - on_s, int(r["midi"])))

    used: set[int] = set()
    matches: list[int | None] = [None] * len(rows)
    ambiguous = 0

    def closest(cands: list[TokenNote], onset: float) -> TokenNote:
        return min(cands, key=lambda t: abs(tok_ms[t.index] - onset))

    held = [bool(r.get("tie_continuation")) for r in rows]
    for n, (onset, dur, pitch) in enumerate(keys):
        if held[n]:
            continue
        cands = [
            t
            for t in by_pitch.get(pitch, [])
            if abs(tok_ms[t.index] - onset) <= tol_ms
            and abs(t.dur_ms - dur) <= tol_ms
            and t.index not in used
        ]
        if len(cands) > 1:
            ambiguous += 1
        if cands:
            choice = closest(cands, onset)
            used.add(choice.index)
            matches[n] = choice.index
    first_pass = sum(m is not None for m in matches)
    for n, (onset, _, pitch) in enumerate(keys):
        if matches[n] is not None or held[n]:
            continue
        cands = [
            t
            for t in by_pitch.get(pitch, [])
            if abs(tok_ms[t.index] - onset) <= tol_ms and t.index not in used
        ]
        if cands:
            choice = closest(cands, onset)
            used.add(choice.index)
            matches[n] = choice.index
    second_pass = sum(m is not None for m in matches) - first_pass
    # A tied continuation sounds as part of its head, so it takes the head's token.
    sounding = {keys[n]: m for n, m in enumerate(matches) if m is not None}
    for n, key in enumerate(keys):
        if held[n]:
            matches[n] = sounding.get(key)
    counts = {
        "matched": sum(m is not None for m in matches),
        "matched_onset_pitch": second_pass,
        "unmatched_rows": sum(m is None for m in matches),
        "unmatched_tokens": len(tokens) - len(used),
        "ambiguous": ambiguous,
    }
    return matches, counts


__all__ = ["TokenNote", "match_notes", "tokenize_notes"]
