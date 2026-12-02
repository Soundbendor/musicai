"""Tests for notes, rests and chord events."""

from fractions import Fraction

import pytest
from hypothesis import assume, given

from musicai.score import Articulation, ChordEvent, Event, Note, Rest, Voice
from musicai.score.events import _parse_event
from musicai.theory import EIGHTH, QUARTER, Chord, Duration, Interval, Pitch, Spelling
from tests.strategies import events, intervals, named_intervals


def test_note_construction_and_marks() -> None:
    n = Note("F#4", "q.", articulations=[Articulation.STACCATO], fermata=True, lyric="Herz-")
    assert n.pitch == Pitch("F#4")
    assert n.duration == QUARTER.dotted()
    assert n.articulations == {Articulation.STACCATO}
    assert n.fermata
    assert n.lyric == "Herz-"
    assert n.pitches == (Pitch("F#4"),)
    assert not n.is_rest
    assert n == Note(
        Pitch("F#4"),
        Duration(3, 8),
        articulations={Articulation.STACCATO},
        fermata=True,
        lyric="Herz-",
    )
    assert n != Note("F#4", "q.")


def test_durations_accept_numbers_and_reject_floats() -> None:
    assert Note("C4", Fraction(1, 4)).duration == QUARTER
    assert Rest(1).duration == Duration(1)
    with pytest.raises(TypeError):
        Note("C4", 0.25)  # type: ignore[arg-type]
    for bad in (0, -1):
        with pytest.raises(ValueError, match="positive"):
            Rest(bad)


def test_articulations_must_be_members() -> None:
    with pytest.raises(TypeError):
        Note("C4", "q", articulations=["staccato"])  # type: ignore[list-item]


def test_empty_lyric_is_none() -> None:
    assert Note("C4", "q", lyric="").lyric is None


def test_event_arithmetic() -> None:
    n = Note("C4", "q")
    assert n + Interval("M3") == Note("E4", "q")
    assert n - Interval("m2") == Note("B3", "q")
    assert n * 2 == Note("C4", "h") == 2 * n
    assert n * Fraction(1, 2) == Note("C4", "e")
    assert Rest("q") + Interval("P5") == Rest("q")
    assert n + Rest("e") == Voice("C4q re")
    assert n.transpose(1, spelling=Spelling.FLATS) == Note("Db4", "q")
    assert n.__add__(3) is NotImplemented  # type: ignore[operator]
    assert n.__mul__(0.5) is NotImplemented  # type: ignore[operator]


def test_chord_event() -> None:
    c = ChordEvent(Chord("G3 B3 D4"), "h", fermata=True)
    assert c.chord == Chord("G3 B3 D4")
    assert c.pitches == Chord("G3 B3 D4").pitches
    assert (c + Interval("P4")).chord == Chord("C4 E4 G4")
    assert c.with_duration("q").duration == QUARTER
    assert c.with_duration("q").fermata


def test_equality_is_by_type() -> None:
    assert Note("C4", "q") != ChordEvent("C4 C4", "q")
    assert Rest("q") != Rest("q", fermata=True)
    assert Note("C4", "q") != "C4q"


def test_with_methods_keep_marks() -> None:
    n = Note("E4", "q", fermata=True, lyric="la", articulations=[Articulation.TENUTO])
    for m in (n.with_pitch("Eb4"), n.with_duration(EIGHTH), n + Interval("P8")):
        assert m.fermata
        assert m.lyric == "la"
        assert m.articulations == {Articulation.TENUTO}


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("C4q", Note("C4", "q")),
        ("Bb3e.", Note("Bb3", "e.")),
        ("F#5h+e", Note("F#5", Duration(5, 8))),
        ("Ed4q", Note("Ed4", "q")),
        ("G4e(3:2)", Note("G4", Duration(1, 12))),
        ("rq", Rest("q")),
        ("rh^", Rest("h", fermata=True)),
        ("<C4 E4 G4>w^", ChordEvent("C4 E4 G4", "w", fermata=True)),
    ],
)
def test_parse_tokens(token: str, expected: object) -> None:
    assert _parse_event(token) == expected


@pytest.mark.parametrize("bad", ["", "C4", "X4q", "C4q^^", "<>q", "r"])
def test_parse_rejects(bad: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        _parse_event(bad)


@given(events)
def test_token_round_trip(e: Event) -> None:
    assert _parse_event(e.token) == e


def _moved(e: Event, i: Interval) -> Event:
    try:
        return e + i
    except ValueError:  # beyond triple sharps or flats
        assume(False)
        raise


@given(events, named_intervals())
def test_transpose_inverse(e: Event, i: Interval) -> None:
    assert _moved(e, i) - i == e


@given(events, intervals)
def test_transpose_inverse_any_interval(e: Event, i: Interval) -> None:
    assert _moved(e, i) - i == e
