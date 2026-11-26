import pickle
from fractions import Fraction

import pytest
from hypothesis import assume, given

from musicai.theory import (
    A4,
    M2,
    M3,
    M6,
    M10,
    P1,
    P4,
    P5,
    P8,
    P12,
    P15,
    Interval,
    Quality,
    d5,
    m3,
    m6,
    n3,
)
from tests.strategies import intervals, named_intervals


@given(intervals, intervals, intervals)
def test_addition_is_associative(a: Interval, b: Interval, c: Interval) -> None:
    assert (a + b) + c == a + (b + c)


@given(intervals, intervals)
def test_addition_is_commutative(a: Interval, b: Interval) -> None:
    assert a + b == b + a


@given(intervals)
def test_identity_and_inverse(i: Interval) -> None:
    assert i + P1 == i
    assert i + (-i) == P1
    neg = -i
    assert -neg == i


@given(named_intervals())
def test_name_roundtrip(i: Interval) -> None:
    assert Interval(i.name) == i
    assert pickle.loads(pickle.dumps(i)) == i


@given(named_intervals(max_number=8))
def test_inversion_is_an_involution_on_simple_intervals(i: Interval) -> None:
    assume(not i.is_descending)
    assert ~~i == i.simple
    assert i + ~i == P8 or (i == P8 and ~i == P1)


@given(named_intervals())
def test_simple_keeps_quality(i: Interval) -> None:
    assume(i.number > 1)
    assert i.simple.quality == i.quality
    assert abs(i.simple.steps) <= 7


@given(intervals, intervals)
def test_ordering_consistent_with_equality(a: Interval, b: Interval) -> None:
    assert (a == b) == (not a < b and not b < a)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (M3, m3, P5),
        (M3, M3, Interval("A5")),
        (P5, P4, P8),
        (M2, M2, M3),
        (P8, M3, M10),
        (P8, P5, P12),
        (P8, P8, P15),
        (n3, n3, P5),
        (m3, m3, Interval("d5")),
    ],
)
def test_sums(a: Interval, b: Interval, expected: Interval) -> None:
    assert a + b == expected


def test_scalar_multiplication() -> None:
    assert M2 * 3 == A4
    assert Interval("M9") == 2 * P5
    with pytest.raises(TypeError):
        M2 * Fraction(1, 2)  # type: ignore[operator]


@pytest.mark.parametrize(
    ("name", "steps", "semitones"),
    [
        ("P1", 0, 0),
        ("A1", 0, 1),
        ("m2", 1, 1),
        ("M7", 6, 11),
        ("d7", 6, 9),
        ("P8", 7, 12),
        ("M9", 8, 14),
        ("-M3", -2, -4),
        ("n3", 2, Fraction(7, 2)),
        ("n6", 5, Fraction(17, 2)),
        ("sA4", 3, Fraction(11, 2)),
        ("sd5", 4, Fraction(13, 2)),
        ("SA4", 3, Fraction(13, 2)),
        ("Sd5", 4, Fraction(11, 2)),
        ("sA2", 1, Fraction(5, 2)),
        ("sd3", 2, Fraction(5, 2)),
        ("AA4", 3, 7),
        ("dd5", 4, 5),
    ],
)
def test_parse(name: str, steps: int, semitones: int | Fraction) -> None:
    i = Interval(name)
    assert (i.steps, i.semitones) == (steps, semitones)
    assert i.name == name


@pytest.mark.parametrize("bad", ["M5", "P3", "m4", "x3", "M0", "n5", "3M"])
def test_invalid_names(bad: str) -> None:
    with pytest.raises(ValueError, match=r"does not apply|cannot parse|start at 1"):
        Interval(bad)


def test_quality_constructor() -> None:
    assert Interval(Quality.MAJOR, 3) == M3
    assert Interval(Quality.PERFECT, -5) == -P5
    with pytest.raises(TypeError):
        Interval(Quality.MAJOR)


def test_inversions() -> None:
    assert m6 == ~M3
    assert d5 == ~A4
    assert ~P1 == P8
    assert ~P8 == P1
    assert m6 == ~M10
    assert -m6 == ~(-M3)
    assert ~n3 == Interval("n6")


def test_enharmonic_and_spelling() -> None:
    assert d5 != A4
    assert A4.is_enharmonic(d5)
    assert hash(A4) != hash(d5) or d5 != A4


def test_unnameable_interval() -> None:
    i = Interval.from_steps(0, 4)
    with pytest.raises(ValueError, match="no quality name"):
        i.name  # noqa: B018
    assert repr(i) == "Interval.from_steps(0, Fraction(4, 1))"


def test_direction_and_descending_unison() -> None:
    assert P1.direction == 0
    assert (-M3).is_descending
    assert Interval("d1") == -Interval("A1")
    assert ~Interval("A8") == Interval("d1")
    assert ~Interval("d1") == Interval("A8")
    assert ~~Interval("sA8") == Interval("sA8")


def test_consonance() -> None:
    assert [i.is_consonant() for i in (P1, m3, M3, P4, P5, m6, M6, P8, M10)] == [
        True,
        True,
        True,
        False,
        True,
        True,
        True,
        True,
        True,
    ]
    assert P4.is_consonant(perfect_fourth=True)
    assert not A4.is_consonant()
    assert not n3.is_consonant()
    assert P12.is_perfect_consonance()
    assert (-P5).is_perfect_consonance()
    assert not M3.is_perfect_consonance()


def test_cents() -> None:
    assert M3.cents == 400
    assert n3.cents == 350
