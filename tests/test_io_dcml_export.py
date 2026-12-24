"""Tests for DCML exports: spans, frames, timed notes, MIDI with lyric labels, and audio rendering.

Fixtures are written here, not copied from DCML. The audio test runs only when
``MUSICAI_SOUNDFONT`` and ``MUSICAI_FLUIDSYNTH`` are set.
"""

import json
import os
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from musicai.io.dcml import attach, read_table, unroll
from musicai.io.dcml_export import (
    frames,
    render_audio,
    seconds,
    spans,
    timed_notes,
    write_manifest,
    write_midi,
    write_tsv,
)

Piece = tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]


def _tsv(*rows: list[str]) -> str:
    return "".join("\t".join(row) + "\n" for row in rows)


MEASURES = _tsv(
    ["mc", "mn", "quarterbeats", "duration_qb", "repeats", "next"],
    ["1", "1", "0", "4.0", "firstMeasure", "2"],
    ["2", "2", "4", "4.0", "end", "1, 3"],
    ["3", "3", "8", "4.0", "", "4"],
    ["4", "4", "12", "4.0", "", "-1"],
)
HARMONIES = _tsv(
    ["mc", "mn", "quarterbeats", "duration_qb", "mc_onset", "numeral", "form", "figbass"],
    ["1", "1", "0", "4.0", "0", "I", "", ""],
    ["1", "1", "2", "2.0", "1/2", "V", "", "7"],
    ["2", "2", "4", "4.0", "0", "vi", "", ""],
    ["3", "3", "8", "4.0", "0", "I", "", ""],
    ["4", "4", "12", "4.0", "0", "V", "", ""],
)
NOTES = _tsv(
    ["mc", "mn", "quarterbeats", "duration_qb", "mc_onset", "staff", "voice", "midi", "gracenote"],
    ["1", "1", "0", "1.0", "0", "1", "1", "60", ""],
    ["1", "1", "1", "3.0", "1/4", "1", "1", "64", ""],
    ["2", "2", "4", "4.0", "0", "1", "1", "67", ""],
    ["3", "3", "8", "4.0", "0", "1", "1", "72", ""],
    ["4", "4", "12", "4.0", "0", "1", "1", "71", "grace16"],
)


@pytest.fixture
def piece(tmp_path: Path) -> Piece:
    paths = {}
    for name, text in (("measures", MEASURES), ("harmonies", HARMONIES), ("notes", NOTES)):
        p = tmp_path / f"{name}.tsv"
        p.write_text(text, encoding="utf-8")
        paths[name] = p
    measures = read_table(paths["measures"])
    harmonies = read_table(paths["harmonies"])
    notes = read_table(paths["notes"])
    return measures, harmonies, notes


def test_seconds_at_constant_tempo() -> None:
    assert seconds(Fraction(4), 120) == 2.0
    assert seconds(Fraction(1, 2), 60) == 0.5


def test_spans_follow_the_playing_order(piece: Piece) -> None:
    measures, harmonies, _ = piece
    rows = spans(measures, harmonies, unroll(measures))
    # Playing order 1, 2, 1, 2, 3, 4: harmony rows of measure 1 appear twice.
    assert [r["mc"] for r in rows][:4] == [1, 1, 2, 1]
    first = rows[0]
    assert first["start_qb"] == 0
    assert first["end_qb"] == 2
    assert first["numeral"] == "I"
    second = rows[1]
    assert second["start_qb"] == 2
    assert second["end_qb"] == 4
    assert second["numeral"] == "V"


def test_frames_label_each_hop_and_mark_changes(piece: Piece) -> None:
    measures, harmonies, _ = piece
    span_rows = spans(measures, harmonies, unroll(measures))
    grid = frames(span_rows, bpm=60, hop=0.5)  # one quarter per second, half-second frames
    at = {r["time_s"]: r for r in grid}
    assert at[0.0]["numeral"] == "I"
    assert at[0.0]["on_change"] == 1
    assert at[1.0]["numeral"] == "I"
    assert at[1.0]["on_change"] == 0
    assert at[2.0]["numeral"] == "V"
    assert at[2.0]["on_change"] == 1


def test_timed_notes_add_seconds_and_labels(piece: Piece) -> None:
    measures, harmonies, notes = piece
    attached = attach(measures, harmonies, notes)
    rows = timed_notes(attached, bpm=60)
    first = rows[0]
    assert first["onset_s"] == 0.0
    assert first["offset_s"] == 1.0
    assert first["numeral"] == "I"
    assert rows[1]["crosses_change"] == 1


def test_midi_round_trip_keeps_pitches_and_labels(piece: Piece, tmp_path: Path) -> None:
    converter = pytest.importorskip("music21.converter")

    measures, harmonies, notes = piece
    attached = attach(measures, harmonies, notes)
    out = write_midi(attached, tmp_path / "piece.mid", bpm=100)
    assert out.read_bytes()[:4] == b"MThd"
    back = converter.parse(str(out))
    pitches = [int(n.pitch.ps) for n in back.flatten().notes]
    assert 60 in pitches
    assert 64 in pitches
    assert 67 in pitches
    lyrics = [n.lyric for n in back.flatten().notes if n.lyric]
    assert lyrics[0] == "I"
    assert "V" in lyrics


def test_write_tsv_and_manifest(piece: Piece, tmp_path: Path) -> None:
    measures, harmonies, _ = piece
    rows = spans(measures, harmonies, unroll(measures))
    out = write_tsv(rows, tmp_path / "spans.tsv", ["playthrough", "start_qb", "numeral"])
    assert out.read_text(encoding="utf-8").splitlines()[0] == "playthrough\tstart_qb\tnumeral"
    man = write_manifest(tmp_path / "manifest.json", bpm=100, soundfont="FluidR3_GM.sf2")
    data = json.loads(man.read_text(encoding="utf-8"))
    assert data["bpm"] == 100
    assert any("ornaments" in limit for limit in data["limits"])


@pytest.mark.skipif(
    "MUSICAI_SOUNDFONT" not in os.environ or "MUSICAI_FLUIDSYNTH" not in os.environ,
    reason="needs FluidSynth and a SoundFont",
)
def test_render_audio_writes_a_wav(piece: Piece, tmp_path: Path) -> None:
    pytest.importorskip("music21")
    measures, harmonies, notes = piece
    midi = write_midi(attach(measures, harmonies, notes), tmp_path / "piece.mid")
    wav = render_audio(
        midi,
        tmp_path / "piece.wav",
        os.environ["MUSICAI_SOUNDFONT"],
        fluidsynth=os.environ["MUSICAI_FLUIDSYNTH"],
    )
    assert wav.read_bytes()[:4] == b"RIFF"


def test_midi_schedule_removes_same_pitch_overlaps(piece: Piece) -> None:
    from musicai.io.dcml import AttachedNote  # noqa: PLC0415
    from musicai.io.dcml_export import midi_schedule  # noqa: PLC0415

    def note(onset: str, dur: str, midi: int, grace: str = "") -> AttachedNote:
        return AttachedNote(
            note_id=0,
            playthrough=1,
            mc=1,
            quarterbeats_playthrough=Fraction(onset),
            note={"midi": midi, "duration_qb": dur, "gracenote": grace},
            harmony=None,
            crosses_change=False,
        )

    # A C4 from 0 to 4, then a grace C4 written 1/8 before the note at 2: the first C4 ends at 15/8.
    notes = [note("0", "4.0", 60), note("2", "1.0", 60, grace="grace16")]
    schedule = midi_schedule(notes)
    assert schedule[0] == (Fraction(0), Fraction(15, 8))
    assert schedule[1][0] == Fraction(15, 8)


def test_appoggiatura_sounds_on_beat_and_delays_principal() -> None:
    from musicai.io.dcml import AttachedNote  # noqa: PLC0415
    from musicai.io.dcml_export import midi_schedule  # noqa: PLC0415

    def note(onset: str, dur: str, midi: int, grace: str = "") -> AttachedNote:
        return AttachedNote(
            note_id=0,
            playthrough=1,
            mc=1,
            quarterbeats_playthrough=Fraction(onset),
            note={"midi": midi, "duration_qb": dur, "gracenote": grace, "staff": 1},
            harmony=None,
            crosses_change=False,
        )

    # A quarter-note principal at 1 with an appoggiatura a step above: half of the value each.
    notes = [note("1", "1", 72), note("1", "0", 74, grace="appoggiatura")]
    schedule = midi_schedule(notes)
    assert schedule[1] == (Fraction(1), Fraction(1, 2))
    assert schedule[0] == (Fraction(3, 2), Fraction(1, 2))


def test_after_grace_follows_preceding_note() -> None:
    from musicai.io.dcml import AttachedNote  # noqa: PLC0415
    from musicai.io.dcml_export import midi_schedule  # noqa: PLC0415

    def note(onset: str, dur: str, midi: int, grace: str = "") -> AttachedNote:
        return AttachedNote(
            note_id=0,
            playthrough=1,
            mc=1,
            quarterbeats_playthrough=Fraction(onset),
            note={"midi": midi, "duration_qb": dur, "gracenote": grace, "staff": 1},
            harmony=None,
            crosses_change=False,
        )

    # A quarter at 0, an after-grace listed at the next onset (1), then the principal at 1.
    notes = [note("0", "1", 60), note("1", "0", 62, grace="grace16after"), note("1", "1", 64)]
    schedule = midi_schedule(notes)
    assert schedule[0] == (Fraction(0), Fraction(15, 16))
    assert schedule[1] == (Fraction(15, 16), Fraction(1, 16))
    assert schedule[2] == (Fraction(1), Fraction(1))


def test_repeat_pieces_split_single_note_tremolo() -> None:
    from musicai.io.dcml_export import _repeat_pieces  # noqa: PLC0415

    # r8 over two quarters: four eighth-note repeats; a two-note (c) tremolo stays one note.
    assert _repeat_pieces(Fraction(0), Fraction(2), "r8") == [
        (Fraction(0), Fraction(1, 2)),
        (Fraction(1, 2), Fraction(1, 2)),
        (Fraction(1), Fraction(1, 2)),
        (Fraction(3, 2), Fraction(1, 2)),
    ]
    assert _repeat_pieces(Fraction(1), Fraction(2), "c8") == [(Fraction(1), Fraction(2))]
    assert _repeat_pieces(Fraction(1), Fraction(2), None) == [(Fraction(1), Fraction(2))]


def test_appoggiatura_takes_two_thirds_of_a_dotted_principal() -> None:
    from musicai.io.dcml import AttachedNote  # noqa: PLC0415
    from musicai.io.dcml_export import midi_schedule  # noqa: PLC0415

    def note(onset: str, dur: str, midi: int, grace: str = "") -> AttachedNote:
        return AttachedNote(
            note_id=0,
            playthrough=1,
            mc=1,
            quarterbeats_playthrough=Fraction(onset),
            note={"midi": midi, "duration_qb": dur, "gracenote": grace, "staff": 1},
            harmony=None,
            crosses_change=False,
        )

    # A dotted quarter (1.5) with an appoggiatura: two thirds of 1.5 is 1 quarter.
    notes = [note("0", "3/2", 72), note("0", "0", 74, grace="appoggiatura")]
    schedule = midi_schedule(notes)
    assert schedule[1] == (Fraction(0), Fraction(1))
    assert schedule[0] == (Fraction(1), Fraction(1, 2))


def test_seconds_map_follows_tempo_changes() -> None:
    from musicai.io.dcml_export import _segments, seconds_map  # noqa: PLC0415

    # 60 qpm for the first 4 quarters (4 s), then 120 qpm: 2 more quarters take 1 s.
    segs = _segments([(Fraction(4), 120.0)], bpm=60.0)
    assert seconds_map(Fraction(4), segs) == pytest.approx(4.0)
    assert seconds_map(Fraction(6), segs) == pytest.approx(5.0)
    # No marks: the default tempo applies everywhere.
    assert seconds_map(Fraction(6), _segments(None, bpm=120.0)) == pytest.approx(3.0)


def test_ramp_reaches_printed_marking_and_respects_direction_and_limits() -> None:
    from musicai.io.dcml_export import ramp_tempo_map  # noqa: PLC0415

    # 60 qpm at 0, rit. over [4, 8], printed 40 qpm at 8: the ramp ends on the printed mark.
    tm = [(Fraction(0), 60.0), (Fraction(8), 40.0)]
    new, stats = ramp_tempo_map(tm, [(Fraction(4), Fraction(8), "rit")])
    assert stats["applied"] == 1
    assert dict(new)[Fraction(8)] == 40.0
    assert dict(new)[Fraction(6)] == pytest.approx(50.0)
    # A target that would speed up on a rit. is refused.
    _, stats = ramp_tempo_map(
        [(Fraction(0), 60.0), (Fraction(8), 90.0)], [(Fraction(4), Fraction(8), "rit")]
    )
    assert stats["applied"] == 0
    # A change beyond the limit (3x) is refused.
    _, stats = ramp_tempo_map(
        [(Fraction(0), 30.0), (Fraction(8), 90.0)], [(Fraction(4), Fraction(8), "accel")]
    )
    assert stats["applied"] == 0


def test_ramp_fallback_holds_after_the_span() -> None:
    from musicai.io.dcml_export import ramp_tempo_map  # noqa: PLC0415

    # No printed mark after the accel.: the tempo rises by 1.2 at the span's end and holds.
    new, stats = ramp_tempo_map([(Fraction(0), 100.0)], [(Fraction(4), Fraction(8), "accel")])
    assert stats["fallback"] == 1
    assert dict(new)[Fraction(8)] == pytest.approx(120.0)
    assert max(q for _, q in new) == pytest.approx(120.0)


def test_tied_notes_sound_once() -> None:
    from musicai.io.dcml import AttachedNote  # noqa: PLC0415
    from musicai.io.dcml_export import midi_schedule, tie_heads, timed_notes  # noqa: PLC0415

    def note(onset: str, midi: int, tied: str, voice: int = 1) -> AttachedNote:
        return AttachedNote(
            note_id=0,
            playthrough=1,
            mc=1,
            quarterbeats_playthrough=Fraction(onset),
            note={"midi": midi, "duration_qb": "1", "tied": tied, "staff": 1, "voice": voice},
            harmony=None,
            crosses_change=False,
        )

    # A three-note chain, a repeated C4 that is not tied, and a continuation with no start.
    notes = [note("0", 60, "1"), note("1", 60, "0"), note("2", 60, "-1"), note("3", 60, "")]
    notes.append(note("6", 62, "-1"))
    assert tie_heads(notes) == [0, 0, 0, 3, 4]
    schedule = midi_schedule(notes)
    assert schedule[:3] == [(Fraction(0), Fraction(3))] * 3
    assert schedule[3] == (Fraction(3), Fraction(1))
    assert [r["tie_continuation"] for r in timed_notes(notes, bpm=60)] == [0, 1, 1, 0, 0]


def test_repeated_rit_does_not_compound() -> None:
    from musicai.io.dcml_export import ramp_tempo_map  # noqa: PLC0415

    spans_ = [(Fraction(i), Fraction(i + 1), "rit") for i in (4, 8, 12)]
    tempo_map, stats = ramp_tempo_map([(Fraction(0), 100.0)], spans_)
    assert min(q for _, q in tempo_map) == pytest.approx(80.0)
    assert stats["applied"] == 1


def test_tempo_returns_at_the_barline_after_a_rit() -> None:
    from musicai.io.dcml_export import ramp_tempo_map  # noqa: PLC0415

    bars = [Fraction(i) for i in (0, 4, 8, 12, 16)]
    spans_ = [(Fraction(i), Fraction(i + 1), "rit") for i in (1, 3, 9)]
    tempo_map, stats = ramp_tempo_map([(Fraction(0), 100.0)], spans_, barlines=bars)
    at = dict(tempo_map)
    assert at[Fraction(4)] == pytest.approx(100.0)
    assert at[Fraction(12)] == pytest.approx(100.0)
    assert min(at.values()) >= 80.0
    assert stats["applied"] == 2


def test_coule_sounds_on_the_beat_only_when_asked() -> None:
    pytest.importorskip("music21")
    from musicai.io.dcml import AttachedNote  # noqa: PLC0415
    from musicai.io.dcml_export import midi_schedule, write_midi  # noqa: PLC0415

    def note(onset: str, midi: int, grace: str = "") -> AttachedNote:
        return AttachedNote(
            note_id=0,
            playthrough=1,
            mc=1,
            quarterbeats_playthrough=Fraction(onset),
            note={"midi": midi, "duration_qb": "0" if grace else "1", "gracenote": grace,
                  "staff": 1, "voice": 1},
            harmony=None,
            crosses_change=False,
        )  # fmt: skip

    # E5, grace D5, C5: a coulé. The grace is on the beat and C5 starts just after it.
    notes = [note("0", 76), note("1", 74, "grace16"), note("1", 72)]
    before = midi_schedule(notes)
    after = midi_schedule(notes, coule_on_beat=True)
    assert before[1][0] < 1
    assert before[2][0] == 1
    assert after[1] == (Fraction(1), Fraction(1, 16))
    assert after[2] == (Fraction(17, 16), Fraction(15, 16))
    # The same figure encoded as an appoggiatura is short too, not half of the C5.
    as_appoggiatura = [note("0", 76), note("1", 74, "appoggiatura"), note("1", 72)]
    assert midi_schedule(as_appoggiatura)[1] == (Fraction(1), Fraction(1, 2))
    assert midi_schedule(as_appoggiatura, coule_on_beat=True) == after
    # The MIDI writer follows the same switch.
    import tempfile  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        plain = write_midi(notes, Path(tmp) / "a.mid").read_bytes()
        french = write_midi(notes, Path(tmp) / "b.mid", corpus="couperin_concerts").read_bytes()
    assert plain != french
    # A grace note that does not fill a descending third stays before the beat.
    other = [note("0", 72), note("1", 74, "grace16"), note("1", 72)]
    assert midi_schedule(other, coule_on_beat=True) == midi_schedule(other)
