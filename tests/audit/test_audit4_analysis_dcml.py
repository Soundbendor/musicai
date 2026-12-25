"""Audit: harmonic analysis, key and chord finding, DCML import and export (bug hunt, 2026-12).

Every table here is a tiny synthetic fixture. No corpus content is used.
"""

import importlib
import itertools
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from musicai._analysis import keyfinding as _keyfinding
from musicai._analysis.chordweights import WEIGHTS
from musicai.analysis import _cadence, analyze, local_keys
from musicai.fitness import Context
from musicai.io import dcml_export as export
from musicai.io.dcml import (
    AttachedNote,
    attach,
    read_score_marks,
    read_table,
    unroll,
    write_attached,
)
from musicai.score import Score, Voice
from musicai.theory import Cadence, Chord, Duration, Key, RomanNumeral

F = Fraction
HEADER = ["mc", "mn", "quarterbeats", "duration_qb", "mc_onset"]


def _tsv(*rows: list[str]) -> str:
    return "".join("\t".join(row) + "\n" for row in rows)


def _table(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "table.tsv"
    path.write_text(text, encoding="utf-8")
    return path


def _measures(*rows: tuple[int, int, int, str]) -> list[dict[str, Any]]:
    """Measure rows from (mc, quarterbeats, duration_qb, next)."""
    return [
        {"mc": mc, "mn": mc, "quarterbeats": F(qb), "duration_qb": F(dur), "next": nxt}
        for mc, qb, dur, nxt in rows
    ]


def _label(mc: int, onset: Fraction, numeral: str, dur: int = 4) -> dict[str, Any]:
    return {"mc": mc, "mc_onset": onset, "duration_qb": F(dur), "numeral": numeral}


def _note(mc: int, onset: Fraction, dur: Fraction, midi: str = "60") -> dict[str, Any]:
    return {"mc": mc, "mc_onset": onset, "duration_qb": dur, "midi": midi}


def _attached(
    i: int, qb: Fraction | int, dur: Fraction | int, midi: int = 60, **extra: Any
) -> AttachedNote:
    note = {"mc": 1, "mc_onset": F(0), "duration_qb": F(dur), "midi": midi, "staff": 1, "voice": 1}
    return AttachedNote(i, 1, 1, F(qb), {**note, **extra}, None, False)


def _numerals(score: Score, **options: Any) -> list[str]:
    return [str(h.numeral) for h in analyze(score, **options)]


TWO_BARS = _measures((1, 0, 4, "2"), (2, 4, 4, "-1"))

# ---------------------------------------------------------------------------------------------
# analysis.analyze and analysis.local_keys
# ---------------------------------------------------------------------------------------------

NAMES = ["C", "D", "E", "F", "G", "A", "B", "F#", "Bb", "C#", "Eb", "G#", "Ab"]
tokens = st.builds(
    lambda name, octave, dur: f"{name}{octave}{dur}",
    st.sampled_from(NAMES),
    st.sampled_from([3, 4, 5]),
    st.sampled_from(["q", "h", "e", "w"]),
) | st.sampled_from(["rq", "rh"])
voice_texts = st.lists(tokens, min_size=1, max_size=8).map(" ".join)
small_scores = st.builds(
    lambda texts, key: Score([Voice(t) for t in texts], key=key),
    st.lists(voice_texts, min_size=1, max_size=3),
    st.sampled_from(["C major", "A minor", "Eb major", "F# minor"]),
)


class TestAnalyzeEdges:
    def test_empty_voice(self) -> None:
        assert analyze(Score([Voice("")])) == ()

    def test_no_parts_is_rejected_by_score(self) -> None:
        with pytest.raises(ValueError, match="at least one part"):
            Score([])

    def test_rests_only(self) -> None:
        score = Score([Voice("rq rq rq rq")], key="C major")
        (harmony,) = analyze(score)
        assert harmony.numeral is None
        assert harmony.key == Key("C major")
        assert harmony.alternatives == ()
        assert set(local_keys(score)) == {Key("C major")}

    def test_single_note(self) -> None:
        assert _numerals(Score([Voice("C4w")], key="C major")) == ["I"]

    def test_pickup(self) -> None:
        score = Score([Voice("G4q C5q E5q G5q C5h")], key="C major", pickup=Duration(F(1, 4)))
        assert _numerals(score)[0] == "V"
        assert len(analyze(score)) == 5

    def test_arpeggio_in_minor(self) -> None:
        score = Score([Voice("D4q F4q A4q D5q")], key="D minor")
        assert _numerals(score, modulate=False) == ["i", "i6", "i64", "i"]

    def test_plain_arpeggio_stays_in_key(self) -> None:
        score = Score([Voice("C4q E4q G4q C5q")], key="C major")
        assert set(local_keys(score)) == {Key("C major")}

    def test_dorian_signature_reads_as_minor_key(self) -> None:
        score = Score([Voice("<D4 F4 A4>w")], key="D dorian")
        assert set(local_keys(score)) == {Key("D minor")}

    def test_without_context_double_accidentals_do_not_crash(self) -> None:
        score = Score([Voice("<Fbb4 A4>q")], key="C major")
        assert len(analyze(score, modulate=False, context=False)) == 1

    def test_with_context_double_accidentals_do_not_crash(self) -> None:
        score = Score([Voice("<Fbb4 A4>q")], key="C major")
        assert len(analyze(score, modulate=False)) == 1

    def test_picardy_alternatives_keep_best_secondary(self) -> None:
        score = Score(
            Voice("B4q B4q B4h")
            | Voice("G4q F#4q G#4h")
            | Voice("E4q D#4q E4h")
            | Voice("E3q B2q E3h"),
            key="E minor",
        )
        last = analyze(score, modulate=False, context=False)[-1]
        assert str(last.numeral) == "I"
        assert "V/iv" in [str(a) for a in last.alternatives]

    def test_dorian_tonic_triad_is_minor(self) -> None:
        score = Score([Voice("D4q F4q A4q D5q")], key="D dorian")
        assert _numerals(score, modulate=False) == ["i", "i6", "i64", "i"]

    @given(small_scores, st.booleans(), st.booleans())
    @settings(max_examples=40, deadline=None)
    def test_invariants(self, score: Score, modulate: bool, context: bool) -> None:
        harmonies = analyze(score, modulate=modulate, context=context)
        assert harmonies == analyze(score, modulate=modulate, context=context)
        offsets = [h.offset for h in harmonies]
        assert offsets == sorted(set(offsets))
        for before, after in itertools.pairwise(harmonies):
            assert (before.numeral, before.key) != (after.numeral, after.key) or before.fermata
        for h in harmonies:
            assert h.numeral not in h.alternatives
            assert h.cadence is None or h.fermata
            if not modulate:
                assert h.key == score.key
        assert len(local_keys(score)) == len(Context(score).verticalities)


class TestCadence:
    @pytest.mark.parametrize(
        ("prev", "final", "expected"),
        [
            ("V", "I", Cadence.PERFECT_AUTHENTIC),
            ("V", "i", Cadence.PERFECT_AUTHENTIC),
            ("V7", "I6", Cadence.IMPERFECT_AUTHENTIC),
            ("V64", "I", Cadence.IMPERFECT_AUTHENTIC),
            ("IV", "I", Cadence.PLAGAL),
            ("V", "vi", Cadence.DECEPTIVE),
            ("V", "VI", Cadence.DECEPTIVE),
            ("ii", "V", Cadence.HALF),
            ("iv6", "V", Cadence.HALF),
            ("viio6", "I", None),
        ],
    )
    def test_plain(self, prev: str, final: str, expected: Cadence | None) -> None:
        assert _cadence(RomanNumeral(prev), RomanNumeral(final)) is expected

    def test_missing_label(self) -> None:
        assert _cadence(None, RomanNumeral("I")) is None
        assert _cadence(RomanNumeral("V"), None) is None

    @pytest.mark.parametrize(
        ("prev", "final", "wrong"),
        [
            ("V/vi", "vi", Cadence.DECEPTIVE),
            ("V/V", "I", Cadence.PERFECT_AUTHENTIC),
            ("V7/IV", "I", Cadence.PERFECT_AUTHENTIC),
            ("IV/V", "I", Cadence.PLAGAL),
            ("V", "V/vi", Cadence.HALF),
        ],
    )
    def test_secondary(self, prev: str, final: str, wrong: Cadence) -> None:
        assert _cadence(RomanNumeral(prev), RomanNumeral(final)) is not wrong


class TestNumeralCandidates:
    @pytest.mark.parametrize(
        ("pitches", "key", "first"),
        [
            ("D4 F#4 A4 C5", "C major", "V7/V"),
            ("C4 E4 G4 Bb4", "C major", "V7/IV"),
        ],
    )
    def test_secondary_dominants_rank_first(self, pitches: str, key: str, first: str) -> None:
        found = RomanNumeral.candidates(Chord(pitches), Key(key))
        assert str(found[0]) == first

    def test_neapolitan(self) -> None:
        numeral = RomanNumeral.analyze(Chord("Db4 F4 Ab4"), Key("C major"), secondary=True)
        assert str(numeral) == "bII"

    def test_picardy_is_diatonic_tonic(self) -> None:
        numeral = RomanNumeral.analyze(Chord("E4 G#4 B4"), Key("E minor"), secondary=True)
        assert str(numeral) == "I"

    @given(
        st.sampled_from(["C", "G", "F", "Bb", "E", "F#", "Ab"]),
        st.sampled_from(["major", "minor"]),
        st.integers(48, 59),
        st.sampled_from([(0, 4, 7), (0, 3, 7), (0, 4, 7, 10), (0, 3, 6), (0, 3, 6, 9), (0, 4, 8)]),
    )
    def test_never_raises(self, tonic: str, mode: str, root: int, shape: tuple[int, ...]) -> None:
        from musicai.theory import Pitch  # noqa: PLC0415

        chord = Chord([Pitch.from_midi(root + i) for i in shape])
        key = Key(f"{tonic} {mode}")
        found = RomanNumeral.candidates(chord, key)
        assert len(found) == len(set(found))
        RomanNumeral.analyze(chord, key, secondary=True)


class TestTables:
    def test_key_tables_are_complete(self) -> None:
        assert [len(row) for row in _keyfinding._PC] == [12, 12]
        for tables in (_keyfinding._CHORD, _keyfinding._FERMATA, _keyfinding._FINAL):
            assert len(tables) == 2
            for table in tables:
                assert all(0 <= d < 12 and 0 <= q <= _keyfinding._OTHER for d, q in table)

    def test_chord_weights_are_finite(self) -> None:
        import math  # noqa: PLC0415

        assert WEIGHTS
        assert all(isinstance(k, str) and math.isfinite(v) for k, v in WEIGHTS.items())  # type: ignore[redundant-expr]

    def _steps(self, text: str) -> list[list[float]]:
        ctx = Context(Score([Voice(text)], key="C major"))
        onsets = [F(v.offset.quarter_length) for v in ctx.verticalities]
        sounding = [
            (i, onset)
            for i, (v, onset) in enumerate(zip(ctx.verticalities, onsets, strict=True))
            if any(e is not None and e.pitches for e in v.events)
        ]
        return _keyfinding._steps(ctx, onsets, sounding)[0]

    @pytest.mark.xfail(reason="A4-A3: key finding counts a note as sounding through later rests")
    def test_rests_do_not_sound(self) -> None:
        time = self._steps("C4q rw rw G4q")
        assert [row[0] for row in time[1:]] == [0.0] * (len(time) - 1)

    @pytest.mark.xfail(reason="A4-A3: the last sonority counts for one quarter whatever its length")
    def test_last_sonority_counts_its_length(self) -> None:
        time = self._steps("C4q G4w")
        assert sum(row[7] for row in time) == 4.0


# ---------------------------------------------------------------------------------------------
# io.dcml
# ---------------------------------------------------------------------------------------------


class TestReadTable:
    def test_types(self, tmp_path: Path) -> None:
        (row,) = read_table(_table(tmp_path, _tsv(HEADER, ["1", "1", "1.5", "4.0", " 1/2 "])))
        assert row["mc"] == 1
        assert row["quarterbeats"] == F(3, 2)
        assert row["duration_qb"] == 4
        assert row["mc_onset"] == F(1, 2)

    def test_empty_cells_and_short_rows(self, tmp_path: Path) -> None:
        text = _tsv(HEADER, ["1", "", "", "", ""], ["2", "2"])
        first, second = read_table(_table(tmp_path, text))
        assert first["quarterbeats"] is None
        assert first["mn"] is None
        assert second["mc_onset"] is None

    def test_empty_file_and_header_only(self, tmp_path: Path) -> None:
        assert read_table(_table(tmp_path, "")) == []
        assert read_table(_table(tmp_path, _tsv(HEADER))) == []

    def test_crlf(self, tmp_path: Path) -> None:
        text = _tsv(HEADER, ["1", "1", "0", "4.0", "0"]).replace("\n", "\r\n")
        (row,) = read_table(_table(tmp_path, text))
        assert row["mc_onset"] == 0

    def test_negative_quarterbeats(self, tmp_path: Path) -> None:
        (row,) = read_table(_table(tmp_path, _tsv(HEADER, ["1", "0", "-1", "1.0", "0"])))
        assert row["quarterbeats"] == -1

    def test_extra_cells(self, tmp_path: Path) -> None:
        path = _table(tmp_path, _tsv(HEADER, ["1", "1", "0", "4.0", "0", "x", "y"]))
        try:
            rows = read_table(path)
        except ValueError:
            return
        assert rows[0]["mc"] == 1

    def test_byte_order_mark(self, tmp_path: Path) -> None:
        path = _table(tmp_path, "\ufeff" + _tsv(HEADER, ["1", "1", "0", "4.0", "0"]))
        assert read_table(path)[0]["mc"] == 1


class TestUnroll:
    def test_gap_in_numbering(self) -> None:
        assert unroll(_measures((1, 0, 4, "3"), (3, 4, 4, "-1"))) == [1, 3]

    def test_start_not_at_one(self) -> None:
        assert unroll(_measures((5, 0, 4, "6"), (6, 4, 4, "-1"))) == [5, 6]

    def test_repeat_and_volta(self) -> None:
        assert unroll(_measures((1, 0, 4, "1, 1, 2"), (2, 4, 4, "-1"))) == [1, 1, 1, 2]
        volta = _measures((1, 0, 4, "2, 3"), (2, 4, 4, "1"), (3, 8, 4, "-1"))
        assert unroll(volta) == [1, 2, 1, 3]

    def test_missing_target(self) -> None:
        with pytest.raises(ValueError, match="measure 7"):
            unroll(_measures((1, 0, 4, "2"), (2, 4, 4, "7")))

    def test_empty(self) -> None:
        with pytest.raises(ValueError, match="at least one measure"):
            unroll([])


class TestAttach:
    def test_label_in_force(self) -> None:
        labels = [_label(1, F(0), "I"), _label(1, F(1, 2), "V")]
        notes = [_note(1, F(0), F(1)), _note(1, F(1, 2), F(1)), _note(1, F(3, 4), F(1))]
        got = attach(TWO_BARS, labels, notes)
        assert [a.harmony["numeral"] for a in got] == ["I", "V", "V"]  # type: ignore[index]
        assert [a.quarterbeats_playthrough for a in got] == [0, 2, 3]

    def test_no_labels_and_no_notes(self) -> None:
        assert attach(TWO_BARS, [_label(1, F(0), "I")], []) == []
        assert [a.harmony for a in attach(TWO_BARS, [], [_note(1, F(0), F(1))])] == [None]

    def test_note_before_first_label(self) -> None:
        (a,) = attach(TWO_BARS, [_label(1, F(1, 2), "V")], [_note(1, F(0), F(1))])
        assert a.harmony is None

    def test_crossing_inside_a_measure(self) -> None:
        labels = [_label(1, F(0), "I"), _label(1, F(1, 2), "V")]
        (a,) = attach(TWO_BARS, labels, [_note(1, F(1, 4), F(2))])
        assert a.crosses_change is True

    def test_repeat_gives_two_playthroughs(self) -> None:
        measures = _measures((1, 0, 4, "1, 2"), (2, 4, 4, "-1"))
        got = attach(measures, [_label(1, F(0), "I")], [_note(1, F(0), F(1))])
        assert [(a.playthrough, a.quarterbeats_playthrough) for a in got] == [(1, 0), (2, 4)]  # type: ignore[comparison-overlap]
        assert len({a.note_id for a in got}) == 1

    def test_label_carries_over_barline(self) -> None:
        labels = [_label(1, F(0), "I", dur=8)]
        notes = [_note(1, F(0), F(1)), _note(2, F(0), F(1), "62")]
        got = attach(TWO_BARS, labels, notes)
        assert [a.harmony and a.harmony["numeral"] for a in got] == ["I", "I"]

    def test_crossing_over_barline(self) -> None:
        labels = [_label(1, F(0), "I"), _label(2, F(0), "V")]
        (a,) = attach(TWO_BARS, labels, [_note(1, F(3, 4), F(3))])
        assert a.crosses_change is True


class TestWriteAttached:
    def test_round_trip_and_quoting(self, tmp_path: Path) -> None:
        labels = [{"mc": 1, "mc_onset": F(0), "numeral": "I\tx", "chord": "a\nb"}]
        got = attach(TWO_BARS, labels, [_note(1, F(0), F(1))])
        (row,) = read_table(write_attached(got, tmp_path / "out.tsv"))
        assert row["label_numeral"] == "I\tx"
        assert row["label_chord"] == "a\nb"
        assert row["mc"] == 1

    def test_header_has_no_duplicates(self, tmp_path: Path) -> None:
        got = attach(TWO_BARS, [], [_note(1, F(0), F(1))])
        header = write_attached(got, tmp_path / "out.tsv").read_text().splitlines()[0].split("\t")
        assert len(header) == len(set(header))


def _mscx(tmp_path: Path, *texts: str) -> Path:
    body = "".join(
        f"<Measure><voice><StaffText><text>{t}</text></StaffText></voice></Measure>" for t in texts
    )
    path = tmp_path / "score.mscx"
    path.write_text(f"<museScore><Score><Staff id='1'>{body}</Staff></Score></museScore>")
    return path


class TestScoreMarks:
    def test_fine_and_dal_segno(self, tmp_path: Path) -> None:
        assert read_score_marks(_mscx(tmp_path, "x", "Fine", "D.S. al Fine")) == (2, 3)

    def test_no_marks(self, tmp_path: Path) -> None:
        assert read_score_marks(_mscx(tmp_path, "x", "dolce")) == (None, None)

    def test_formatted_text(self, tmp_path: Path) -> None:
        assert read_score_marks(_mscx(tmp_path, "<b>Fine</b>", "<i>D.S.</i>")) == (1, 2)


# ---------------------------------------------------------------------------------------------
# io.dcml_export (the parts that need no music21)
# ---------------------------------------------------------------------------------------------

THREE_BARS = _measures((1, 0, 4, "2"), (2, 4, 4, "3"), (3, 8, 4, "-1"))


class TestSpansAndFrames:
    def test_spans_inside_measures(self) -> None:
        labels = [_label(1, F(0), "I"), _label(1, F(1, 2), "V"), _label(2, F(0), "I")]
        rows = export.spans(TWO_BARS, labels, [1, 2], bpm=60)
        assert [(r["start_qb"], r["end_qb"], r["numeral"]) for r in rows] == [
            (0, 2, "I"),
            (2, 4, "V"),
            (4, 8, "I"),
        ]
        assert [(r["start_s"], r["end_s"]) for r in rows] == [(0.0, 2.0), (2.0, 4.0), (4.0, 8.0)]

    def test_frames(self) -> None:
        labels = [_label(1, F(0), "I"), _label(2, F(0), "V")]
        rows = export.frames(export.spans(TWO_BARS, labels, [1, 2], bpm=60), bpm=60, hop=2.0)
        assert [(r["time_s"], r["numeral"]) for r in rows] == [
            (0.0, "I"),
            (2.0, "I"),
            (4.0, "V"),
            (6.0, "V"),
        ]
        assert [r["frame"] for r in rows] == sorted(r["frame"] for r in rows)

    def test_frames_of_nothing(self) -> None:
        assert export.frames([], bpm=60) == []

    def test_spans_have_no_gap_under_a_long_label(self) -> None:
        labels = [_label(1, F(0), "I", dur=8), _label(3, F(1, 2), "V", dur=2)]
        rows = export.spans(THREE_BARS, labels, [1, 2, 3], bpm=60)
        assert [(r["start_qb"], r["end_qb"], r["numeral"]) for r in rows] == [
            (0, 10, "I"),
            (10, 12, "V"),
        ]

    @pytest.mark.parametrize("hop", [0, -1])
    def test_bad_hop_is_rejected(self, hop: int) -> None:
        code = (
            "from fractions import Fraction as F\n"
            "from musicai.io import dcml_export as e\n"
            "bar = {'mc': 1, 'mn': 1, 'quarterbeats': F(0), 'duration_qb': F(4), 'next': '-1'}\n"
            "label = {'mc': 1, 'mc_onset': F(0), 'duration_qb': F(4), 'numeral': 'I'}\n"
            "rows = e.spans([bar], [label], [1], bpm=60)\n"
            "assert len(e.frames(rows, bpm=60, hop=1.0)) == 4\n"
            "try:\n"
            f"    e.frames(rows, bpm=60, hop={hop})\n"
            "except ValueError:\n"
            "    print('rejected')\n"
        )
        done = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        assert done.stdout.strip() == "rejected"


class TestSeconds:
    def test_constant_tempo(self) -> None:
        assert export.seconds(4, 60) == 4.0
        assert export.seconds(F(1, 2), 120) == 0.25

    def test_tempo_map(self) -> None:
        segments = export._segments([(F(4), 120.0)], 60)
        assert export.seconds_map(F(4), segments) == 4.0
        assert export.seconds_map(F(8), segments) == 6.0

    def test_zero_tempo(self) -> None:
        with pytest.raises(ValueError, match=r"tempo|bpm"):
            export.seconds(4, 0)


class TestRampTempoMap:
    MAP = [(F(0), 120.0)]  # noqa: RUF012

    def test_fallback_rit(self) -> None:
        ramped, stats = export.ramp_tempo_map(self.MAP, [(F(4), F(8), "rit")])
        assert stats["applied"] == 1
        assert ramped[0] == (F(0), 120.0)
        assert ramped[-1][1] == pytest.approx(96.0)
        tempi = [qpm for _, qpm in ramped]
        assert tempi == sorted(tempi, reverse=True)

    @pytest.mark.parametrize(("kind", "end"), [("rit", 96.0), ("accel", 144.0)])
    def test_repeated_marks_do_not_compound(self, kind: str, end: float) -> None:
        spans = [(F(4), F(8), kind), (F(8), F(12), kind), (F(12), F(16), kind)]
        ramped, stats = export.ramp_tempo_map(self.MAP, spans)
        assert stats["applied"] == 1
        assert stats["not_allowed"] == 2
        assert ramped[-1][1] == pytest.approx(end)

    def test_rit_reaches_printed_marking(self) -> None:
        ramped, stats = export.ramp_tempo_map(
            [(F(0), 120.0), (F(8), 60.0)], [(F(4), F(8), "rit")], fallback=False
        )
        assert stats["applied"] == 1
        assert (F(8), 60.0) in ramped
        assert min(qpm for _, qpm in ramped) == 60.0

    @pytest.mark.parametrize(
        ("tempo_map", "span"),
        [
            ([(F(8), 120.0)], (F(0), F(4), "rit")),
            ([], (F(0), F(4), "rit")),
            ([(F(0), 120.0)], (F(4), F(4), "rit")),
            ([(F(0), 120.0)], (F(8), F(4), "rit")),
        ],
    )
    def test_unusable_span_changes_nothing(
        self, tempo_map: list[Any], span: tuple[Any, ...]
    ) -> None:
        ramped, stats = export.ramp_tempo_map(tempo_map, [span])
        assert ramped == tempo_map
        assert stats["applied"] == 0

    def test_printed_tempo_returns_at_barline(self) -> None:
        ramped, _ = export.ramp_tempo_map(
            self.MAP, [(F(4), F(6), "rit")], barlines=[F(0), F(4), F(8), F(12)]
        )
        assert ramped[-1] == (F(8), 120.0)

    def test_fallback_count_matches_applied(self) -> None:
        _, stats = export.ramp_tempo_map(self.MAP, [(F(4), F(8), "rit"), (F(8), F(12), "rit")])
        assert stats["fallback"] == stats["applied"] == 1

    def test_unknown_kind(self) -> None:
        with pytest.raises(ValueError, match="morendo"):
            export.ramp_tempo_map(self.MAP, [(F(4), F(8), "morendo")])


class TestMidiSchedule:
    def test_empty(self) -> None:
        assert export.midi_schedule([]) == []
        assert export.tie_heads([]) == []
        assert export.timed_notes([], bpm=60) == []

    def test_plain_notes_keep_their_times(self) -> None:
        notes = [_attached(i, F(i, 7), F(1, 7), 60 + i) for i in range(7)]
        assert export.midi_schedule(notes) == [(F(i, 7), F(1, 7)) for i in range(7)]

    def test_tie_chain_is_one_sound(self) -> None:
        chain = [
            _attached(0, 0, 1, tied=1),
            _attached(1, 1, 1, tied=0),
            _attached(2, 2, 1, tied=-1),
            _attached(3, 3, 1),
        ]
        assert export.tie_heads(chain) == [0, 0, 0, 3]
        assert export.midi_schedule(chain) == [(0, 3), (0, 3), (0, 3), (3, 1)]  # type: ignore[comparison-overlap]
        rows = export.timed_notes(chain, bpm=60)
        assert [r["tie_continuation"] for r in rows] == [0, 1, 1, 0]
        assert (rows[1]["onset_s"], rows[1]["midi_onset_s"], rows[1]["midi_offset_s"]) == (1, 0, 3)

    def test_tie_without_predecessor_is_struck(self) -> None:
        assert export.tie_heads([_attached(0, 0, 1, tied=-1)]) == [0]

    def test_same_pitch_overlap_is_cut(self) -> None:
        notes = [_attached(0, 0, 4), _attached(1, 1, 1)]
        assert export.midi_schedule(notes) == [(0, 1), (1, 1)]  # type: ignore[comparison-overlap]

    def test_appoggiatura_takes_from_principal(self) -> None:
        notes = [_attached(0, 0, 0, 62, gracenote="appoggiatura"), _attached(1, 0, 2)]
        assert export.midi_schedule(notes) == [(0, 1), (1, 1)]  # type: ignore[comparison-overlap]
        quarter = export.midi_schedule(notes, appoggiatura_fraction=F(1, 4))
        assert quarter == [(0, F(1, 2)), (F(1, 2), F(3, 2))]

    def test_short_tie(self) -> None:
        pair = [_attached(0, 0, F(1, 64), tied=1), _attached(1, F(1, 64), F(1, 64), tied=-1)]
        assert export.tie_heads(pair) == [0, 0]


class TestManifest:
    def test_settings_and_limits(self, tmp_path: Path) -> None:
        path = export.write_manifest(tmp_path / "m.json", bpm=F(1, 3), out=Path("/x"))
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["bpm"] == "1/3"
        assert payload["out"] == "/x"
        assert payload["limits"] == list(export.LIMITS)

    def test_a_setting_may_be_named_path(self, tmp_path: Path) -> None:
        # A4-A19 (E5): the file path is positional-only, so ``path`` is free as a setting.
        out = export.write_manifest(tmp_path / "m.json", path="scores/piece", bpm=96)
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert out == tmp_path / "m.json"
        assert payload["path"] == "scores/piece"

    def test_path_cannot_be_given_by_keyword_alone(self) -> None:
        with pytest.raises(TypeError):
            export.write_manifest(path="m.json")  # type: ignore[call-arg]


class TestPrivatePackage:
    def test_models_live_in_the_private_package(self) -> None:
        # A4-A22 (E3): the fitted models moved to ``musicai._analysis``.
        for name in ("keyfinding", "chordfinding", "chordweights"):
            importlib.import_module(f"musicai._analysis.{name}")
        for old in ("_keyfinding", "_chordfinding", "_chordweights"):
            with pytest.raises(ModuleNotFoundError):
                importlib.import_module(f"musicai.{old}")


# ---------------------------------------------------------------------------------------------
# Regression tests added with the audit 4 fixes
# ---------------------------------------------------------------------------------------------


class TestFixRegressions:
    @pytest.mark.parametrize("cost", [-1.0, float("nan"), float("inf")])
    def test_bad_change_cost_is_rejected(self, cost: float) -> None:
        score = Score([Voice("C4q E4q G4q C5q")], key="C major")
        with pytest.raises(ValueError, match="change_cost"):
            local_keys(score, change_cost=cost)
        with pytest.raises(ValueError, match="change_cost"):
            analyze(score, change_cost=cost)

    def test_change_cost_must_be_a_number(self) -> None:
        score = Score([Voice("C4q E4q G4q C5q")], key="C major")
        with pytest.raises(TypeError, match="change_cost"):
            local_keys(score, change_cost="2")  # type: ignore[arg-type]

    def test_applied_dominant_to_the_dominant_is_a_half_cadence(self) -> None:
        assert _cadence(RomanNumeral("V/V"), RomanNumeral("V")) is Cadence.HALF
        assert _cadence(RomanNumeral("V"), RomanNumeral("V/V")) is None

    def test_public_names(self) -> None:
        import musicai.analysis  # noqa: PLC0415
        import musicai.io.dcml  # noqa: PLC0415

        assert musicai.analysis.__all__ == ["Harmony", "analyze", "local_keys"]
        assert set(musicai.io.dcml.__all__) == {
            "LABEL_COLUMNS",
            "AttachedNote",
            "attach",
            "read_score_marks",
            "read_table",
            "unroll",
            "write_attached",
        }
        for name in ("midi_schedule", "midi_times", "ramp_tempo_map", "read_text_spans", "seconds"):
            assert name in export.__all__
        assert all(hasattr(export, name) for name in export.__all__)

    def test_read_table_names_the_line_of_a_bad_cell(self, tmp_path: Path) -> None:
        path = _table(tmp_path, _tsv(["mc", "mc_onset"], ["1", "0"], ["1.0", "1/2"]))
        with pytest.raises(ValueError, match=r"line 3.*mc"):
            read_table(path)

    def test_unroll_names_a_bad_next_cell(self) -> None:
        with pytest.raises(ValueError, match="measure 1: next must list measure numbers"):
            unroll(_measures((1, 0, 4, "two")))

    def test_attach_names_a_bad_row(self) -> None:
        with pytest.raises(ValueError, match=r"notes row 0: mc must be a measure number"):
            attach(TWO_BARS, [], [{"mc": "x", "mc_onset": F(0)}])
        with pytest.raises(ValueError, match=r"notes row 0: mc_onset must be a number"):
            attach(TWO_BARS, [], [{"mc": 1, "mc_onset": "soon"}])

    def test_label_is_carried_through_a_repeat(self) -> None:
        notes = [_note(1, F(0), F(4)), _note(2, F(0), F(4))]
        repeated = _measures((1, 0, 4, "2"), (2, 4, 4, "1, -1"))
        out = attach(repeated, [_label(1, F(0), "I")], notes)
        assert [(a.playthrough, a.mc, a.harmony and a.harmony["numeral"]) for a in out] == [
            (1, 1, "I"),
            (2, 2, "I"),
            (3, 1, "I"),
            (4, 2, "I"),
        ]

    def test_no_label_before_the_first_one(self) -> None:
        notes = [_note(1, F(0), F(4)), _note(2, F(0), F(4))]
        out = attach(TWO_BARS, [_label(2, F(0), "V")], notes)
        assert [a.harmony and a.harmony["numeral"] for a in out] == [None, "V"]
        assert out[0].crosses_change is False

    def test_da_capo_is_read(self, tmp_path: Path) -> None:
        assert read_score_marks(_mscx(tmp_path, "x", "Fine", "D.C. al Fine")) == (2, 3)
        assert read_score_marks(_mscx(tmp_path, "D. S. al Fine")) == (None, 1)

    def test_unsorted_tempo_map(self) -> None:
        segments = export._segments([(F(4), 120.0), (F(0), 60.0)], 60)
        assert export.seconds_map(F(8), segments) == pytest.approx(6.0)

    @pytest.mark.parametrize("bpm", [0, -60, float("nan"), float("inf")])
    def test_bad_tempo_is_rejected(self, bpm: float) -> None:
        with pytest.raises(ValueError, match="tempo"):
            export.seconds(F(1), bpm)
        with pytest.raises(ValueError, match="tempo"):
            export._segments([(F(0), bpm)], 60)

    @pytest.mark.parametrize("fraction", [F(0), F(1), F(-1, 2), F(3, 2)])
    def test_appoggiatura_fraction_out_of_range(self, fraction: Fraction) -> None:
        notes = [_attached(0, 0, 0, 62, gracenote="appoggiatura"), _attached(1, 0, 2)]
        with pytest.raises(ValueError, match="appoggiatura_fraction"):
            export.midi_schedule(notes, appoggiatura_fraction=fraction)

    def test_same_pitch_same_start_sounds_as_the_longest(self) -> None:
        notes = [_attached(0, 0, 4), _attached(1, 0, 1), _attached(2, 2, 1)]
        assert export.midi_schedule(notes) == [(0, 2), (0, 2), (2, 1)]  # type: ignore[comparison-overlap]
        assert export.midi_schedule(notes[:2]) == [(0, 4), (0, 4)]  # type: ignore[comparison-overlap]

    def test_short_and_tuplet_durations(self) -> None:
        short = [_attached(0, 0, F(1, 64)), _attached(1, 1, F(3, 128), 62)]
        assert export.midi_schedule(short) == [(0, F(1, 64)), (1, F(3, 128))]  # type: ignore[comparison-overlap]
        decimal = [_attached(0, 0, F("0.333333"))]
        assert export.midi_schedule(decimal) == [(0, F(1, 3))]  # type: ignore[comparison-overlap]

    def test_manifest_refuses_a_limits_setting(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="limits"):
            export.write_manifest(tmp_path / "m.json", limits=["mine"])
        assert not (tmp_path / "m.json").exists()

    def test_write_attached_keeps_note_columns_once(self, tmp_path: Path) -> None:
        notes = [{**_note(1, F(0), F(4)), "playthrough": 9, "extra": "x"}]
        out = attach(TWO_BARS, [_label(1, F(0), "I")], notes)
        path = write_attached(out, tmp_path / "a.tsv")
        header = path.read_text(encoding="utf-8").splitlines()[0].split("\t")
        assert len(header) == len(set(header))
        assert "extra" in header

    def test_carried_label_is_one_lyric_per_playthrough(self, tmp_path: Path) -> None:
        converter = pytest.importorskip("music21.converter")
        repeated = _measures((1, 0, 4, "2"), (2, 4, 4, "1, -1"))
        notes = [
            {**_note(mc, onset, F(2), midi), "staff": 1, "voice": 1}
            for mc, onset, midi in [
                (1, F(0), "60"),
                (1, F(1, 2), "62"),
                (2, F(0), "64"),
                (2, F(1, 2), "65"),
            ]
        ]
        out = attach(repeated, [_label(1, F(0), "I", dur=8)], notes)
        back = converter.parse(str(export.write_midi(out, tmp_path / "p.mid", bpm=60)))
        assert [n.lyric for n in back.flatten().notes if n.lyric] == ["I", "I"]
