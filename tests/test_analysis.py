import pytest

from musicai.analysis import Harmony, _cadence, analyze, local_keys
from musicai.io import load_chorale
from musicai.score import Score, Voice
from musicai.theory import Cadence, RomanNumeral


def test_analyze_chorale_gives_labeled_harmonies() -> None:
    pytest.importorskip("music21")
    labels = analyze(load_chorale("bach/bwv269"))
    assert labels
    assert all(isinstance(h, Harmony) for h in labels)
    offsets = [h.offset for h in labels]
    assert offsets == sorted(offsets)
    assert all(h.numeral is None or isinstance(h.numeral, RomanNumeral) for h in labels)


def test_cadences_only_at_fermatas() -> None:
    pytest.importorskip("music21")
    labels = analyze(load_chorale("bach/bwv153.1"))
    assert all(h.fermata for h in labels if h.cadence is not None)


def test_unread_sonority_continues_the_previous_harmony() -> None:
    def labels(*voices: str) -> list[str]:
        score = Score(
            Voice(voices[0]) | Voice(voices[1]) | Voice(voices[2]) | Voice(voices[3]),
            key="C major",
        )
        return [str(h.numeral) for h in analyze(score, context=False)]

    # The middle sonority (C D F# A#) is no chord and is reached by leap.
    assert labels("E5q A#5q G5q", "G4q F#4q D4q", "E4q D4q B3q", "C3q C3q G2q") == ["I", "V"]


def test_cadence_classification() -> None:
    def rn(s: str) -> RomanNumeral:
        return RomanNumeral(s)

    assert _cadence(rn("V"), rn("I")) is Cadence.PERFECT_AUTHENTIC
    assert _cadence(rn("V64"), rn("I")) is Cadence.IMPERFECT_AUTHENTIC
    assert _cadence(rn("IV"), rn("I")) is Cadence.PLAGAL
    assert _cadence(rn("V"), rn("vi")) is Cadence.DECEPTIVE
    assert _cadence(rn("ii"), rn("V")) is Cadence.HALF
    assert _cadence(None, rn("I")) is None


def test_local_keys_follow_a_modulation() -> None:
    # I IV V I in C, then the same progression in E, under a C major signature.
    score = Score(
        Voice("E5q F5q D5q E5q E5q F5q D5q E5q G#5q A5q F#5q G#5q G#5q A5q F#5q G#5q")
        | Voice("G4q A4q G4q G4q G4q A4q G4q G4q B4q C#5q B4q B4q B4q C#5q B4q B4q")
        | Voice("C4q C4q B3q C4q C4q C4q B3q C4q E4q E4q D#4q E4q E4q E4q D#4q E4q")
        | Voice("C3q F3q G3q C3q C3q F3q G3q C3q E3q A3q B3q E3q E3q A3q B3q E3q"),
        key="C major",
    )
    keys = local_keys(score)
    assert str(keys[0]) == "C major"
    assert str(keys[-1]) == "E major"
    assert {h.key for h in analyze(score, modulate=False)} == {keys[0]}


def test_context_reads_a_broken_chord_as_one_harmony() -> None:
    # Each beat spells out one chord, note by note, with nothing else sounding.
    score = Score([Voice("C4s E4s G4s C5s G3s B3s D4s G4s C4s E4s G4s C5s C4q")], key="C major")
    assert [str(h.numeral) for h in analyze(score)] == ["I", "V", "I"]


def test_context_reads_an_offbeat_passing_note_as_part_of_its_chord() -> None:
    # The soprano's eighth-note D passes between E and C over a held C major chord.
    score = Score(
        Voice("E5e D5e C5q B4q C5q")
        | Voice("G4q G4q G4q G4q")
        | Voice("E4q E4q D4q E4q")
        | Voice("C3q C3q G2q C3q"),
        key="C major",
    )
    assert [str(h.numeral) for h in analyze(score)] == ["I", "V", "I"]
