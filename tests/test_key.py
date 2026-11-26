import pickle
from fractions import Fraction

import pytest

from musicai.theory import (
    Interval,
    Key,
    Mode,
    Pitch,
    PitchName,
    Scale,
    ScaleDegree,
    Step,
)


@pytest.mark.parametrize(
    ("name", "signature"),
    [
        ("C major", 0),
        ("G major", 1),
        ("F# major", 6),
        ("C# major", 7),
        ("F major", -1),
        ("Cb major", -7),
        ("a minor", 0),
        ("e minor", 1),
        ("c minor", -3),
        ("d dorian", 0),
        ("e phrygian", 0),
        ("f lydian", 0),
        ("g mixolydian", 0),
        ("b locrian", 0),
    ],
)
def test_signatures(name: str, signature: int) -> None:
    k = Key(name)
    assert k.signature == signature
    assert Key.from_signature(signature, k.mode) == k
    assert pickle.loads(pickle.dumps(k)) == k


def test_parsing() -> None:
    assert Key("Eb") == Key("Eb major")
    assert Key("e").mode is Mode.MINOR
    assert Key("D", Mode.DORIAN) == Key("D dorian")
    assert Key(PitchName("F#"), Mode.MINOR) == Key("f# minor")
    assert Key("bb minor").tonic == PitchName("Bb")
    with pytest.raises(ValueError, match="unknown mode"):
        Key("C wobbly")


def test_scales() -> None:
    assert [str(n) for n in Key("D major").scale] == ["D", "E", "F#", "G", "A", "B", "C#"]
    assert [str(n) for n in Key("c minor").scale] == ["C", "D", "Eb", "F", "G", "Ab", "Bb"]
    assert [str(n) for n in Scale.harmonic_minor("C")][-1] == "B"
    assert [str(n) for n in Scale.melodic_minor("C")][-2:] == ["A", "B"]
    assert [str(n) for n in Key("f lydian").scale][3] == "B"
    assert Scale.major("C") + Interval("M2") == Scale.major("D")
    assert Pitch("F#4") in Scale.major("G")
    assert Pitch("F4") not in Scale.major("G")
    with pytest.raises(ValueError, match="start with P1"):
        Scale("C", [Interval("M2")])
    with pytest.raises(ValueError, match="ascend"):
        Scale("C", [Interval("P1"), Interval("M3"), Interval("M2")])


def test_alterations_and_degrees() -> None:
    k = Key("A major")
    assert [k.alter_of(s) for s in Step] == [1, 0, 0, 1, 1, 0, 0]  # C#, F#, G#
    assert Key("Eb major").alter_of(Step.A) == -1
    assert k.degree_of(Pitch("G#5")) == ScaleDegree(7)
    assert k.degree_of(PitchName("G")) == ScaleDegree(7, -1)
    assert k.pitch_name_of(ScaleDegree(4, 1)) == PitchName("D#")
    assert Key("C major").degree(5) == PitchName("G")
    assert ScaleDegree(1) - ScaleDegree(5) == 3
    assert str(ScaleDegree(4, 1)) == "#4"


def test_relative_parallel() -> None:
    assert Key("C major").relative == Key("a minor")
    assert Key("g minor").relative == Key("Bb major")
    assert Key("g minor").parallel == Key("G major")
    assert Key("d dorian").relative == Key("a minor")  # same signature


@pytest.mark.parametrize(
    ("key", "midi", "expected"),
    [
        ("C major", 61, "C#4"),
        ("C major", 63, "Eb4"),
        ("C major", 66, "F#4"),
        ("C major", 68, "G#4"),
        ("C major", 70, "Bb4"),
        ("F major", 70, "Bb4"),
        ("F major", 64, "E4"),
        ("Db major", 66, "Gb4"),
        ("Db major", 60, "C4"),
        ("E major", 63, "D#4"),
        ("c minor", 71, "B4"),
        ("g minor", 66, "F#4"),
        ("a minor", 68, "G#4"),
        ("a minor", 70, "Bb4"),
        ("e minor", 63, "D#4"),
        ("F# major", 65, "E#4"),
        ("Gb major", 71, "Cb5"),
    ],
)
def test_key_spelling(key: str, midi: int, expected: str) -> None:
    assert Key(key).spell(Fraction(midi)) == Pitch(expected)


def test_key_spelling_of_quarter_tones() -> None:
    assert Key("G major").spell(Fraction(121, 2)) == Pitch("C+4")
    assert Key("F major").spell(Fraction(121, 2)) == Pitch("Ddb4")  # D sesquiflat
    assert Key("F major").spell(Fraction(123, 2)) == Pitch("Dd4")


def test_mode_intervals() -> None:
    assert [str(i) for i in Mode.MAJOR.intervals] == ["P1", "M2", "M3", "P4", "P5", "M6", "M7"]
    assert [str(i) for i in Mode.PHRYGIAN.intervals][:2] == ["P1", "m2"]
    assert [str(i) for i in Mode.LOCRIAN.intervals][4] == "d5"
    assert Mode["IONIAN"] is Mode.MAJOR
