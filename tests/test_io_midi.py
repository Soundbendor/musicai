"""Tests for reading scores from files and writing Standard MIDI Files (skipped without music21)."""

from pathlib import Path

import pytest

from musicai.score import Note, Part, Score, Voice

pytest.importorskip("music21")

from musicai.io import read_score, to_midi


def _pitches(score: Score) -> list[int]:
    return [int(n.pitch.semitones) for n in score.parts[0].voices[0].notes]


def _tune() -> Score:
    return Score([Part([Voice([Note("C4", "q"), Note("E4", "q"), Note("G4", "h")])])])


def test_to_midi_writes_standard_midi_file(tmp_path: Path) -> None:
    out = to_midi(_tune(), tmp_path / "tune.mid")
    assert out == tmp_path / "tune.mid"
    assert out.read_bytes()[:4] == b"MThd"


def test_midi_round_trip_keeps_pitches_and_length(tmp_path: Path) -> None:
    original = _tune()
    path = to_midi(original, tmp_path / "tune.mid")
    back = read_score(path)
    assert _pitches(back) == _pitches(original)
    assert back.parts[0].voices[0].duration == original.parts[0].voices[0].duration


def test_read_score_reads_musicxml(tmp_path: Path) -> None:
    from musicai.io import to_musicxml  # noqa: PLC0415

    path = tmp_path / "tune.musicxml"
    path.write_text(to_musicxml(_tune()))
    assert _pitches(read_score(path)) == [60, 64, 67]
