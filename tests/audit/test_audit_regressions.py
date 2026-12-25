"""Regression tests for the audit findings (2026-12)."""

from fractions import Fraction

import pytest

from musicai.fitness import Context, chorale_rules, default_viewpoints
from musicai.score import ChordEvent, Note, Score, Voice
from musicai.theory import Duration, Interval, Key, Mode, Pitch, PitchName, Scale
from musicai.theory.key import ScaleDegree
from musicai.theory.tuning import JustIntonation


def test_t1_just_intonation_tonic() -> None:
    assert JustIntonation("C4").ratio(Pitch("G4")) == Fraction(3, 2)
    with pytest.raises(TypeError, match="octave"):
        JustIntonation(PitchName("C"))  # type: ignore[arg-type]


def test_t2_unspellable_scale_fails_on_construction() -> None:
    with pytest.raises(ValueError, match="cannot be spelled"):
        Scale.from_mode(PitchName("D#+"), Mode.MAJOR)
    assert len(Scale.from_mode(PitchName("D#"), Mode.MAJOR)) == 7


@pytest.mark.parametrize("text", ["Cbbb3q B#3q", "Cbbb4q C###5q", "Fbbb3q B###3q"])
def test_t3_unnamed_intervals_do_not_crash_rules(text: str) -> None:
    report = chorale_rules().evaluate(Score([Voice(text)], key="C major"))
    leaps = [v for v in report.violations if v.rule == "augmented-leap"]
    assert len(leaps) == 1
    assert "steps" in leaps[0].message


def test_t3_str_of_unnamed_interval() -> None:
    i = Pitch("B#3") - Pitch("Cbbb3")
    assert str(i) == "(6 steps, 15 semitones)"
    assert eval(repr(i), {"Interval": Interval, "Fraction": Fraction}) == i


@pytest.mark.parametrize(
    ("alter", "text"), [(4, "####2"), (-4, "bbbb2"), (Fraction(-7, 2), "2-7/2"), (1, "#2")]
)
def test_t4_scale_degree_str(alter: Fraction, text: str) -> None:
    assert str(ScaleDegree(2, alter)) == text


def test_t4_viewpoints_on_extreme_spellings() -> None:
    s = Score([Voice("Cbbb4q B###3q")] * 3, key="F# minor")
    for vp in default_viewpoints():
        for seq in vp.sequences(Context(s)):
            assert all(tok.symbol for tok in seq)


def test_s1_one_pitch_chord_rejected() -> None:
    with pytest.raises(ValueError, match="at least two"):
        ChordEvent(["C4"], "q")
    with pytest.raises(ValueError, match="at least two"):
        Voice("<C4>q")
    with pytest.raises(ValueError, match="at least two"):
        ChordEvent("C4 C4", "q")  # a doubled pitch counts once (audit 4, S14)


def test_s2_repr_of_unwritable_duration() -> None:
    n = Note("C4", Duration(1365, 4096))
    assert repr(n) == "Note('C4', '1365/4096')"
    assert eval(repr(n), {"Note": Note}) == n
    assert str(n)


def test_i1_whole_rest_before_chord_in_long_bar() -> None:
    pytest.importorskip("music21")
    from musicai.io import from_music21, to_music21  # noqa: PLC0415

    for meter in ("5/4", "3/2", "6/4"):
        s = Score([Voice("C4w rw <C4 E4>w")], meter=meter)
        assert from_music21(to_music21(s)).voices == s.voices


@pytest.mark.parametrize(
    ("ql", "expected"),
    [
        (1365 / 1024, Fraction(4, 3)),
        (341 / 1024, Fraction(1, 3)),
        (171 / 512, Fraction(1, 3)),
        (4095 / 1024, Fraction(4)),
        (0.25, Fraction(1, 4)),
        (3 / 128, Fraction(3, 128)),
        (7 / 256, Fraction(7, 256)),
        (Fraction(1, 3), Fraction(1, 3)),
        (Fraction(1365, 1024), Fraction(1365, 1024)),
    ],
)
def test_i2_quarter_lengths_snap(ql: float | Fraction, expected: Fraction) -> None:
    pytest.importorskip("music21")
    from musicai.io.music21 import _frac  # noqa: PLC0415

    assert _frac(ql) == expected


def test_t5_bar_zero_without_pickup() -> None:
    from musicai.theory import MeterMap, Offset  # noqa: PLC0415

    mm = MeterMap("4/4")
    assert mm.bar_start(0) == mm.bar_start(1) == Offset(0)


def test_key_with_unspellable_scale() -> None:
    with pytest.raises(ValueError, match="cannot be spelled"):
        Key("D#+ major")
