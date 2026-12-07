import pickle

import pytest

from musicai.theory import (
    Cadence,
    Chord,
    ChordQuality,
    Interval,
    Key,
    Pitch,
    PitchName,
    RomanNumeral,
)


@pytest.mark.parametrize(
    ("pitches", "root", "quality", "figure"),
    [
        ("C4 E4 G4", "C", ChordQuality.MAJOR, ""),
        ("E4 G4 C5", "C", ChordQuality.MAJOR, "6"),
        ("G3 C4 E4", "C", ChordQuality.MAJOR, "64"),
        ("A3 C4 E4", "A", ChordQuality.MINOR, ""),
        ("B3 D4 F4", "B", ChordQuality.DIMINISHED, ""),
        ("C4 E4 G#4", "C", ChordQuality.AUGMENTED, ""),
        ("G2 B3 D4 F4", "G", ChordQuality.DOMINANT_SEVENTH, "7"),
        ("B2 D3 F3 G3", "G", ChordQuality.DOMINANT_SEVENTH, "65"),
        ("D3 F3 G3 B3", "G", ChordQuality.DOMINANT_SEVENTH, "43"),
        ("F3 G3 B3 D4", "G", ChordQuality.DOMINANT_SEVENTH, "42"),
        ("B3 D4 F4 A4", "B", ChordQuality.HALF_DIMINISHED_SEVENTH, "7"),
        ("B3 D4 F4 Ab4", "B", ChordQuality.DIMINISHED_SEVENTH, "7"),
        ("C4 E4 G4 B4", "C", ChordQuality.MAJOR_SEVENTH, "7"),
        ("C3 C4 E4 C5", "C", ChordQuality.MAJOR, ""),
        ("C4 E4 Bb4", "C", ChordQuality.DOMINANT_SEVENTH, "7"),
    ],
)
def test_identification(pitches: str, root: str, quality: ChordQuality, figure: str) -> None:
    c = Chord(pitches)
    assert (c.root, c.quality, c.figure) == (PitchName(root), quality, figure)
    assert pickle.loads(pickle.dumps(c)) == c


def test_spelling_matters_for_identification() -> None:
    assert Chord("C4 E4 G#4").quality is ChordQuality.AUGMENTED
    assert Chord("C4 E4 Ab4").quality is ChordQuality.AUGMENTED
    assert Chord("C4 E4 Ab4").root == PitchName("Ab")
    assert Chord("C4 Eb4 Gb4 Bbb4").quality is ChordQuality.DIMINISHED_SEVENTH
    assert Chord("C4 D4 E4").quality is None
    assert Chord("C4 D4 E4").figure is None


def test_from_root_and_transposition() -> None:
    assert Chord.from_root(Pitch("C4"), ChordQuality.MAJOR) == Chord("C4 E4 G4")
    assert Chord.from_root(Pitch("C4"), ChordQuality.MAJOR, 2) == Chord("G4 C5 E5")
    assert Chord("C4 E4 G4") + Interval("m3") == Chord("Eb4 G4 Bb4")
    with pytest.raises(ValueError, match="inversion"):
        Chord.from_root(Pitch("C4"), ChordQuality.MAJOR, 3)


@pytest.mark.parametrize(
    ("numeral", "key", "expected"),
    [
        ("I", "C major", "C3 E3 G3"),
        ("V7", "C major", "G3 B3 D4 F4"),
        ("V65", "C major", "B3 D4 F4 G4"),
        ("ii6", "C major", "F3 A3 D4"),
        ("viio7", "c minor", "B3 D4 F4 Ab4"),
        ("viiø7", "C major", "B3 D4 F4 A4"),
        ("VII", "c minor", "Bb3 D4 F4"),
        ("iv", "c minor", "F3 Ab3 C4"),
        ("V", "c minor", "G3 B3 D4"),
        ("bVI", "C major", "Ab3 C4 Eb4"),
        ("V7/V", "C major", "D3 F#3 A3 C4"),
        ("viio7/V", "C major", "F#3 A3 C4 Eb4"),
        ("V7/IV", "C major", "C3 E3 G3 Bb3"),
        ("IM7", "F major", "F3 A3 C4 E4"),
        ("V2", "C major", "F3 G3 B3 D4"),
        ("I64", "G major", "D3 G3 B3"),
    ],
)
def test_roman_numerals(numeral: str, key: str, expected: str) -> None:
    assert Key(key).chord(numeral) == Chord(expected)


@pytest.mark.parametrize(
    ("pitches", "key", "numeral"),
    [
        ("C4 E4 G4", "C major", "I"),
        ("F3 A3 D4", "C major", "ii6"),
        ("B2 D3 F3 G3", "C major", "V65"),
        ("B3 D4 F4 Ab4", "c minor", "viio7"),
        ("Bb3 D4 F4", "c minor", "VII"),
        ("Ab3 C4 Eb4", "C major", "bVI"),
        ("F#3 A3 C4", "C major", "#ivo"),
        ("D4 F4 A4 C5", "C major", "ii7"),
        ("F3 A3 C4 E4", "F major", "IM7"),
    ],
)
def test_analysis(pitches: str, key: str, numeral: str) -> None:
    rn = RomanNumeral.analyze(Chord(pitches), Key(key))
    assert rn == RomanNumeral(numeral)


def test_analysis_roundtrip() -> None:
    k = Key("D major")
    for n in ["I", "ii", "iii", "IV", "V", "vi", "viio", "V7", "ii65", "IV6", "I64", "V43"]:
        rn = RomanNumeral(n)
        assert RomanNumeral.analyze(rn.chord(k), k) == rn


@pytest.mark.parametrize("bad", ["VIII", "Vi", "V5", "viio6x", "", "x", "V+7"])
def test_bad_numerals(bad: str) -> None:
    with pytest.raises(ValueError, match=r"Roman numeral|mixed-case|does not fit|unsupported"):
        RomanNumeral(bad)


def test_cadence_enum() -> None:
    assert Cadence.PERFECT_AUTHENTIC.value == "PAC"
    assert "V" in Cadence.HALF.description


def test_analysis_of_no_chord() -> None:
    assert RomanNumeral.analyze(None, Key("C major")) is None


@pytest.mark.parametrize(
    ("pitches", "key", "numeral"),
    [
        ("D4 F#4 A4 C5", "C major", "V7/V"),
        ("A3 C#4 E4 G4", "C major", "V7/ii"),
        ("F#3 A3 C4", "C major", "viio/V"),
        ("E4 G#4 B4 D5", "C major", "V7/vi"),
        ("D3 F#3 A3 C4", "a minor", "V7/VII"),
    ],
)
def test_secondary(pitches: str, key: str, numeral: str) -> None:
    rn = RomanNumeral.analyze(Chord(pitches), Key(key), secondary=True)
    assert rn == RomanNumeral(numeral)


def test_secondary_leaves_diatonic_chords_alone() -> None:
    assert RomanNumeral.candidates(Chord("C4 E4 G4"), Key("C major")) == []
    assert RomanNumeral.analyze(Chord("A3 C4 E4"), Key("C major"), secondary=True) == RomanNumeral(
        "vi"
    )
