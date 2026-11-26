import math
from fractions import Fraction
from pathlib import Path

import pytest

from musicai.theory import (
    TWELVE_TET,
    EqualTemperament,
    JustIntonation,
    Pitch,
    RegularTemperament,
    ScalaTuning,
    Tuning,
    WellTemperament,
)

CENTS = 1200


def cents(f1: float, f0: float) -> float:
    return CENTS * math.log2(f1 / f0)


def test_twelve_tet() -> None:
    assert TWELVE_TET.frequency(Pitch("A4")) == pytest.approx(440)
    assert TWELVE_TET.frequency(Pitch("C4")) == pytest.approx(261.6255653)
    assert TWELVE_TET.frequency(Pitch("C#4")) == TWELVE_TET.frequency(Pitch("Db4"))
    assert cents(TWELVE_TET.frequency(Pitch("C+4")), TWELVE_TET.frequency(Pitch("C4"))) == (
        pytest.approx(50)
    )
    assert isinstance(TWELVE_TET, Tuning)


@pytest.mark.parametrize(
    ("n", "fifth"), [(12, 7), (19, 11), (24, 14), (31, 18), (53, 31), (72, 42)]
)
def test_edo_fifths(n: int, fifth: int) -> None:
    t = EqualTemperament(n)
    assert t.fifth_steps == fifth
    assert t.steps(Pitch("G4")) - t.steps(Pitch("C4")) == fifth
    assert t.steps(Pitch("C5")) - t.steps(Pitch("C4")) == n


def test_edo_spelling_and_quarter_tones() -> None:
    t = EqualTemperament(31)
    c = t.steps(Pitch("C4"))
    assert (t.steps(Pitch("C#4")) - c, t.steps(Pitch("Db4")) - c) == (Fraction(2), Fraction(3))
    assert t.steps(Pitch("C+4")) - c == 1
    t72 = EqualTemperament(72)
    assert t72.steps(Pitch("C+4")) - t72.steps(Pitch("C4")) == 3
    with pytest.raises(ValueError, match="between the steps"):
        EqualTemperament(19, strict=True).steps(Pitch("C+4"))


def test_pythagorean() -> None:
    t = RegularTemperament.pythagorean()
    c4 = Pitch("C4")
    assert t.ratio(Pitch("G4"), c4) == Fraction(3, 2)
    assert t.ratio(Pitch("E4"), c4) == Fraction(81, 64)
    assert t.ratio(Pitch("C5"), c4) == 2
    assert t.ratio(Pitch("B#4"), c4) == Fraction(531441, 262144)  # an octave plus the comma
    assert t.frequency(Pitch("A4")) == pytest.approx(440)
    with pytest.raises(ValueError, match="fifth_ratio"):
        RegularTemperament.meantone().ratio(Pitch("C4"))


def test_meantone_thirds_and_enharmonics() -> None:
    t = RegularTemperament.meantone()
    major_third = t.cents(Pitch("E4")) - t.cents(Pitch("C4"))
    assert major_third == pytest.approx(CENTS * math.log2(5 / 4))
    assert t.frequency(Pitch("G#4")) < t.frequency(Pitch("Ab4"))
    third_comma = RegularTemperament.meantone(Fraction(1, 3))
    minor_third = third_comma.cents(Pitch("Eb4")) - third_comma.cents(Pitch("C4"))
    assert minor_third == pytest.approx(CENTS * math.log2(6 / 5))
    with pytest.raises(TypeError, match="exactly one"):
        RegularTemperament()


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        (
            WellTemperament.werckmeister_iii,
            [
                0,
                90.225,
                192.18,
                294.135,
                390.225,
                498.045,
                588.27,
                696.09,
                792.18,
                888.27,
                996.09,
                1092.18,
            ],
        ),
        (
            WellTemperament.kirnberger_iii,
            [
                0,
                90.225,
                193.157,
                294.135,
                386.314,
                498.045,
                590.224,
                696.578,
                792.18,
                889.735,
                996.09,
                1088.269,
            ],
        ),
        (
            WellTemperament.vallotti,
            [
                0,
                94.135,
                196.09,
                298.045,
                392.18,
                501.955,
                592.18,
                698.045,
                796.09,
                894.135,
                1000.0,
                1090.225,
            ],
        ),
        (
            WellTemperament.young,
            [
                0,
                90.225,
                196.09,
                294.135,
                392.18,
                498.045,
                588.27,
                698.045,
                792.18,
                894.135,
                996.09,
                1090.225,
            ],
        ),
    ],
)
def test_well_temperament_tables(factory: object, expected: list[float]) -> None:
    t = factory()  # type: ignore[operator]
    assert list(t.table) == pytest.approx(expected, abs=1e-3)
    assert t.frequency(Pitch("A4")) == pytest.approx(440)
    assert t.frequency(Pitch("C#4")) == t.frequency(Pitch("Db4"))


def test_well_temperament_validation() -> None:
    with pytest.raises(ValueError, match="Pythagorean comma"):
        WellTemperament.from_fifths([0] * 12)
    with pytest.raises(ValueError, match="12"):
        WellTemperament([0.0] * 11)
    with pytest.raises(ValueError, match="microtonal"):
        WellTemperament.vallotti().frequency(Pitch("C+4"))


def test_just_intonation() -> None:
    ji = JustIntonation(Pitch("C4"))
    expected = {
        "C4": 1, "Db4": Fraction(16, 15), "D4": Fraction(9, 8), "Eb4": Fraction(6, 5),
        "E4": Fraction(5, 4), "F4": Fraction(4, 3), "F#4": Fraction(45, 32), "G4": Fraction(3, 2),
        "Ab4": Fraction(8, 5), "A4": Fraction(5, 3), "Bb4": Fraction(9, 5), "B4": Fraction(15, 8),
        "C5": 2, "C#4": Fraction(25, 24), "C3": Fraction(1, 2), "E5": Fraction(5, 2),
    }  # fmt: skip
    for name, ratio in expected.items():
        assert ji.ratio(Pitch(name)) == ratio, name
    assert ji.frequency(Pitch("C4")) == pytest.approx(TWELVE_TET.frequency(Pitch("C4")))
    custom = JustIntonation(Pitch("C4"), ratios={Pitch("Bb4") - Pitch("C4"): Fraction(16, 9)})
    assert custom.ratio(Pitch("Bb4")) == Fraction(16, 9)
    assert custom.ratio(Pitch("Bb3")) == Fraction(8, 9)
    with pytest.raises(ValueError, match="microtonal"):
        ji.ratio(Pitch("C+4"))


_PYTH_SCL = """! pyth.scl
!
Pythagorean
 12
!
 2187/2048
 9/8
 32/27
 81/64
 4/3
 729/512
 3/2
 6561/4096
 27/16
 16/9
 243/128
 2/1
"""


def test_scala(tmp_path: Path) -> None:
    t = ScalaTuning(_PYTH_SCL)
    assert t.description == "Pythagorean"
    assert t.size == 12
    assert t.frequency(Pitch("A4")) == pytest.approx(440)
    assert cents(t.frequency(Pitch("E4")), t.frequency(Pitch("C4"))) == pytest.approx(
        CENTS * math.log2(81 / 64)
    )
    path = tmp_path / "pyth.scl"
    path.write_text(_PYTH_SCL)
    assert ScalaTuning(path).frequency(Pitch("C5")) == pytest.approx(t.frequency(Pitch("C5")))
    with pytest.raises(ValueError, match="microtonal"):
        t.frequency(Pitch("C+4"))
    with pytest.raises(ValueError, match="malformed"):
        ScalaTuning("just a line")


def test_scala_with_keyboard_mapping() -> None:
    kbm = """! whole tones on every other key: C4 is degree 0, Bb4 is 432 Hz
2
0
127
60
70
432.0
1
0
x
"""
    six = "whole tone\n6\n" + "\n".join(f"{200 * k}.0" for k in range(1, 7))
    t = ScalaTuning(six, kbm)
    assert t.frequency(Pitch("C4")) == pytest.approx(432 * 2 ** (-1000 / 1200))
    assert t.frequency(Pitch("D4")) == pytest.approx(432 * 2 ** (-800 / 1200))
    with pytest.raises(ValueError, match="unmapped"):
        t.frequency(Pitch("C#4"))
