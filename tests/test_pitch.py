import pickle
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.theory import (
    M3,
    P5,
    P8,
    Accidental,
    Interval,
    Key,
    Pitch,
    PitchName,
    Spelling,
    Step,
    d4,
    n3,
)
from tests.strategies import intervals, pitch_names, pitches, whole_pitches

# ------------------------------------------------------------------ point/vector laws


@given(pitches, intervals)
def test_add_then_subtract(p: Pitch, i: Interval) -> None:
    assert (p + i) - i == p
    assert (p + i) - p == i
    assert i + p == p + i


@given(pitches, intervals)
def test_letter_moves_by_steps(p: Pitch, i: Interval) -> None:
    assert (p + i).step == p.step + i.steps
    assert (p + i).semitones == p.semitones + i.semitones


@given(pitches, pitches)
def test_difference(p: Pitch, q: Pitch) -> None:
    assert (q - p) + p == q


@given(pitches, pitches)
def test_total_order_consistent_with_equality(p: Pitch, q: Pitch) -> None:
    assert (p == q) == (not p < q and not q < p)
    if p.semitones < q.semitones:
        assert p < q


@given(pitches)
def test_name_and_pickle_roundtrip(p: Pitch) -> None:
    assert Pitch(p.name) == p
    assert pickle.loads(pickle.dumps(p)) == p


@given(pitches, st.integers(-24, 24), st.sampled_from(list(Spelling)))
def test_transpose_by_semitones(p: Pitch, n: int, spelling: Spelling) -> None:
    q = p.transpose(n, spelling=spelling)
    assert q.semitones == p.semitones + n


@given(whole_pitches, st.integers(-12, 12))
def test_key_spelling_is_exact(p: Pitch, n: int) -> None:
    q = p.transpose(n, spelling=Key("Eb major"))
    assert q.semitones == p.semitones + n


@given(pitch_names, pitch_names)
def test_pitch_name_difference_is_ascending_simple(a: PitchName, b: PitchName) -> None:
    i = a - b
    assert 0 <= i.steps <= 6
    assert b + i == a


# ------------------------------------------------------------------ type discipline


def test_pitch_plus_number_is_type_error() -> None:
    with pytest.raises(TypeError, match="ambiguous"):
        Pitch("C4") + 4  # type: ignore[operator]
    with pytest.raises(TypeError, match="ambiguous"):
        4 + Pitch("C4")  # type: ignore[operator]
    with pytest.raises(TypeError, match="ambiguous"):
        Pitch("C4") - 1  # type: ignore[operator]


def test_pitch_plus_pitch_is_type_error() -> None:
    with pytest.raises(TypeError):
        Pitch("C4") + Pitch("E4")  # type: ignore[operator]


# ------------------------------------------------------------------ spelling and identity


def test_enharmonics_are_not_equal() -> None:
    assert Pitch("C#4") != Pitch("Db4")
    assert Pitch("C#4").is_enharmonic(Pitch("Db4"))
    assert Pitch("B#3").midi == Pitch("C4").midi == 60
    assert sorted([Pitch("Db4"), Pitch("C#4"), Pitch("B#3"), Pitch("C4")]) == [
        Pitch("B#3"),
        Pitch("C4"),
        Pitch("C#4"),
        Pitch("Db4"),
    ]


@pytest.mark.parametrize(
    ("name", "midi", "octave", "acc"),
    [
        ("C4", 60, 4, Accidental.NATURAL),
        ("A4", 69, 4, Accidental.NATURAL),
        ("Cb4", 59, 4, Accidental.FLAT),
        ("B#3", 60, 3, Accidental.SHARP),
        ("Fx4", 67, 4, Accidental.DOUBLE_SHARP),
        ("Ebb4", 62, 4, Accidental.DOUBLE_FLAT),
        ("C♯4", 61, 4, Accidental.SHARP),
        ("g-1", 7, -1, Accidental.NATURAL),
    ],
)
def test_parse(name: str, midi: int, octave: int, acc: Accidental) -> None:
    p = Pitch(name)
    assert (p.midi, p.octave, p.accidental) == (midi, octave, acc)


@pytest.mark.parametrize("bad", ["H4", "C", "C#", "Cq4", "4C"])
def test_parse_errors(bad: str) -> None:
    with pytest.raises(ValueError, match=r"cannot parse|unknown"):
        Pitch(bad)


def test_spelled_arithmetic() -> None:
    assert Pitch("C4") + M3 == Pitch("E4")
    assert Pitch("C4") + d4 == Pitch("Fb4")
    assert Pitch("E4") - Pitch("C4") == M3
    assert Pitch("B3") + Interval("m2") == Pitch("C4")
    assert Pitch("C4") - P8 == Pitch("C3")
    assert Pitch("G4") - Pitch("C5") == -Interval("P4")


def test_quarter_tones() -> None:
    p = Pitch("C+4")
    assert p.semitones == Fraction(121, 2)
    assert p.accidental is Accidental.HALF_SHARP
    assert (p.midi, p.cents_deviation) == (61, Fraction(-50))
    assert Pitch("C4") + n3 == Pitch("Ed4")
    assert Pitch("Ed4").cents_deviation == -50
    assert Pitch("C#+4").semitones == Fraction(123, 2)
    assert Pitch("Edb4").semitones == Fraction(125, 2)
    with pytest.raises(ValueError, match=r"no 12-tone pitch class|microtonal"):
        Pitch("C+4").pitch_class  # noqa: B018


def test_transpose() -> None:
    assert Pitch("C4").transpose(M3) == Pitch("E4")
    assert Pitch("C4").transpose(1) == Pitch("C#4")
    assert Pitch("Eb4").transpose(3) == Pitch("Gb4")
    assert Pitch("C4").transpose(3, spelling=Spelling.FLATS) == Pitch("Eb4")
    assert Pitch("C4").transpose(Fraction(1, 2)) == Pitch("C+4")
    assert Pitch("C4").transpose(Fraction(3, 2), spelling=Spelling.FLATS) == Pitch("Dd4")
    assert Pitch("C4").transpose(Fraction(5, 2), spelling=Spelling.FLATS) == Pitch("Edb4")
    with pytest.raises(TypeError, match="spelling"):
        Pitch("C4").transpose(M3, spelling=Spelling.FLATS)
    with pytest.raises(TypeError):
        Pitch("C4").transpose(0.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="whole or half"):
        Pitch("C4").transpose(Fraction(1, 3))


def test_transpose_diatonic() -> None:
    k = Key("C major")
    assert Pitch("E4").transpose_diatonic(2, k) == Pitch("G4")
    assert Pitch("B4").transpose_diatonic(1, k) == Pitch("C5")
    assert Pitch("C4").transpose_diatonic(-1, k) == Pitch("B3")
    assert Pitch("F#4").transpose_diatonic(1, k) == Pitch("G#4")
    assert Pitch("F#4").transpose_diatonic(1, k, keep_alterations=False) == Pitch("G4")
    assert Pitch("D4").transpose_diatonic(2, Key("Bb major")) == Pitch("F4")
    assert Pitch("E4").transpose_diatonic(3, Key("Bb major")) == Pitch("A#4")  # E is raised
    assert Pitch("Eb4").transpose_diatonic(3, Key("Bb major")) == Pitch("A4")


def test_respell_and_from_midi() -> None:
    assert Pitch("C#4").respell(Step.D) == Pitch("Db4")
    assert Pitch("C4").respell(Step.B) == Pitch("B#3")
    assert Pitch("C4").respell(Step.D) == Pitch("Dbb4")
    with pytest.raises(ValueError, match="no accidental"):
        Pitch("C4").respell(Step.F)
    assert Pitch.from_midi(61) == Pitch("C#4")
    assert Pitch.from_midi(61, Spelling.FLATS) == Pitch("Db4")
    assert Pitch.from_midi(Fraction(121, 2)) == Pitch("C+4")


def test_accidental_lookup() -> None:
    assert Accidental.from_alter(Fraction(3, 2)) is Accidental.SESQUISHARP
    assert Accidental.parse("##") is Accidental.DOUBLE_SHARP
    assert Accidental.parse("𝄪") is Accidental.DOUBLE_SHARP
    with pytest.raises(ValueError, match="no accidental"):
        Accidental.from_alter(Fraction(1, 3))
    with pytest.raises(ValueError, match="unknown"):
        Accidental.parse("?")


def test_step_arithmetic() -> None:
    assert Step.G + 3 is Step.C
    assert Step.C - 1 is Step.B
    assert Step.C - Step.B == 1


def test_pitch_name() -> None:
    assert PitchName("D") + M3 == PitchName("F#")
    assert PitchName("C") - PitchName("A") == Interval("m3")
    assert PitchName("C") - PitchName("B") == Interval("m2")
    assert PitchName("Cb") - PitchName("B") == Interval("d2")
    assert PitchName("F#").fifths == 6
    assert PitchName.from_fifths(-6) == PitchName("Gb")
    assert PitchName.from_fifths(11) == PitchName("E#")
    assert PitchName.from_fifths(12) == PitchName("B#")
    assert PitchName("F#").is_enharmonic(PitchName("Gb"))
    assert PitchName("F#") != PitchName("Gb")
    assert PitchName("F#").with_octave(4) == Pitch("F#4")
    assert PitchName("Cb").with_octave(4).midi == 59
    assert PitchName("G") + P5 == PitchName("D")
    assert PitchName("Ed").chroma == Fraction(7, 2)
    with pytest.raises(ValueError, match="line of fifths"):
        PitchName("Ed").fifths  # noqa: B018


def test_frequency_default() -> None:
    assert Pitch("A4").frequency() == pytest.approx(440.0)
    assert Pitch("A3").frequency() == pytest.approx(220.0)
    assert Pitch("C4").frequency() == pytest.approx(261.6255653)


def test_immutable() -> None:
    p = Pitch("C4")
    with pytest.raises(AttributeError, match="immutable"):
        p._dia = 3
