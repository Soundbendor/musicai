"""Tests for matching timed notes to tokenizer notes.

Matching is pure Python. Tokenizing needs ariautils and is skipped without it.
"""

import pytest

from musicai.io.ariatokens import TokenNote, match_notes


def _row(onset_ms: int, dur_ms: int, pitch: int) -> dict[str, float]:
    return {"onset_s": onset_ms / 1000, "offset_s": (onset_ms + dur_ms) / 1000, "midi": pitch}


def test_exact_match_by_onset_pitch_and_duration() -> None:
    tokens = [TokenNote(0, 0, 60, 500), TokenNote(1, 500, 64, 500)]
    matches, counts = match_notes([_row(500, 500, 64), _row(0, 500, 60)], tokens)
    assert matches == [1, 0]
    assert counts["matched"] == 2
    assert counts["unmatched_rows"] == 0


def test_onset_and_pitch_fallback_when_duration_changed() -> None:
    # The tokenizer clamps a note that overlaps a same-pitch grace note to 80 ms.
    tokens = [TokenNote(0, 1350, 72, 80)]
    matches, counts = match_notes([_row(1350, 600, 72)], tokens)
    assert matches == [0]
    assert counts["matched_onset_pitch"] == 1


def test_unmatched_rows_and_tokens_are_counted() -> None:
    tokens = [TokenNote(0, 0, 60, 500)]
    matches, counts = match_notes([_row(0, 500, 60), _row(1000, 500, 62)], tokens)
    assert matches == [0, None]
    assert counts["unmatched_rows"] == 1
    assert counts["unmatched_tokens"] == 0


def test_tokenize_needs_ariautils() -> None:
    pytest.importorskip("ariautils")
    from musicai.io.ariatokens import tokenize_notes  # noqa: PLC0415

    assert callable(tokenize_notes)


def test_leading_rest_in_score_does_not_shift_matches() -> None:
    # A pickup: the first score note is at 600 ms; the tokenizer trims leading silence to 0 ms.
    tokens = [TokenNote(0, 0, 60, 500), TokenNote(1, 500, 62, 500)]
    matches, counts = match_notes([_row(600, 500, 60), _row(1100, 500, 62)], tokens)
    assert matches == [0, 1]
    assert counts["unmatched_rows"] == 0
