import copy
import pickle
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.theory import (
    EIGHTH,
    HALF,
    QUARTER,
    SIXTEENTH,
    WHOLE,
    Duration,
    NotatedValue,
    NoteType,
    Offset,
    Tuplet,
)
from tests.strategies import (
    durations,
    dyadic_positive_durations,
    offsets,
    positive_durations,
    scalars,
)

# ------------------------------------------------------------------ algebraic laws


@given(durations, durations, durations)
def test_addition_is_associative(a: Duration, b: Duration, c: Duration) -> None:
    assert (a + b) + c == a + (b + c)


@given(durations, durations)
def test_addition_is_commutative(a: Duration, b: Duration) -> None:
    assert a + b == b + a


@given(durations)
def test_identity_and_inverse(a: Duration) -> None:
    assert a + Duration(0) == a
    assert a + (-a) == Duration(0)
    assert a - a == Duration(0)


@given(durations, durations, scalars)
def test_scalar_distributes(a: Duration, b: Duration, k: int | Fraction) -> None:
    assert k * (a + b) == k * a + k * b


@given(durations, positive_durations)
def test_divmod_law(a: Duration, b: Duration) -> None:
    q, r = divmod(a, b)
    assert q == a // b
    assert r == a % b
    assert q * b + r == a
    assert Duration(0) <= r < b


@given(durations, positive_durations)
def test_ratio(a: Duration, b: Duration) -> None:
    assert (a / b) * b == a


@given(offsets, durations)
def test_offset_point_vector_laws(o: Offset, d: Duration) -> None:
    assert (o + d) - d == o
    assert d + o == o + d
    assert (o + d) - o == d


@given(offsets, offsets)
def test_offset_difference(a: Offset, b: Offset) -> None:
    assert (b - a) + a == b


@given(durations, durations)
def test_ordering_consistent_with_equality(a: Duration, b: Duration) -> None:
    assert (a == b) == (not a < b and not b < a)
    assert (a == b) <= (hash(a) == hash(b))


# ------------------------------------------------------------------ type discipline


def test_offset_plus_offset_is_type_error() -> None:
    with pytest.raises(TypeError):
        Offset(1) + Offset(1)  # type: ignore[operator]


def test_duration_times_duration_is_type_error() -> None:
    with pytest.raises(TypeError):
        QUARTER * QUARTER  # type: ignore[operator]


@pytest.mark.parametrize("bad", [0.25, "1/4", None])
def test_inexact_inputs_rejected(bad: object) -> None:
    with pytest.raises(TypeError):
        Duration(bad)  # type: ignore[arg-type]


def test_duration_plus_int_is_type_error() -> None:
    with pytest.raises(TypeError):
        QUARTER + 1  # type: ignore[operator]


def test_sum_works() -> None:
    assert sum([QUARTER, QUARTER, HALF]) == WHOLE


def test_duration_not_equal_to_fraction() -> None:
    assert Duration(1, 4) != Fraction(1, 4)
    assert Offset(1, 4) != Duration(1, 4)


@given(durations)
def test_immutable_pickle_copy(d: Duration) -> None:
    assert pickle.loads(pickle.dumps(d)) == d
    assert copy.deepcopy(d) is d
    with pytest.raises(AttributeError):
        d._value = Fraction(0)


# ------------------------------------------------------------------ constructors and notation


def test_constants() -> None:
    assert Duration(1, 4) == QUARTER
    assert QUARTER + EIGHTH == QUARTER.dotted() == Duration(3, 8)
    assert QUARTER.dotted(2) == Duration(7, 16)
    assert EIGHTH.tuplet(3, 2) == Duration(1, 12)
    assert EIGHTH.tuplet(Tuplet.TRIPLET) == Duration(1, 12)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("q", Duration(1, 4)),
        ("q.", Duration(3, 8)),
        ("h..", Duration(7, 8)),
        ("e(3:2)", Duration(1, 12)),
        ("s(5:4)", Duration(1, 20)),
        ("quarter", Duration(1, 4)),
        ("16th", Duration(1, 16)),
        ("q+s", Duration(5, 16)),
        ("3/8", Duration(3, 8)),
        ("2", Duration(2)),
        ("b", Duration(2)),
    ],
)
def test_parse(text: str, expected: Duration) -> None:
    assert Duration.parse(text) == expected


@pytest.mark.parametrize("text", ["", "x", "q,", "1.5", "q(3)"])
def test_parse_errors(text: str) -> None:
    with pytest.raises(ValueError, match="cannot parse"):
        Duration.parse(text)


def test_quarter_length_roundtrip() -> None:
    assert Duration.from_quarter_length(Fraction(3, 2)).quarter_length == Fraction(3, 2)
    assert QUARTER.quarter_length == 1


@given(positive_durations, st.integers(0, 3))
def test_spell_sums_to_duration(d: Duration, max_dots: int) -> None:
    parts = d.spell(max_dots=max_dots)
    assert sum(p.duration for p in parts) == d
    assert all(p.dots <= max_dots for p in parts)


@given(dyadic_positive_durations)
def test_spell_dyadic_needs_no_tuplets(d: Duration) -> None:
    assert all(p.tuplet is None for p in d.spell())


@pytest.mark.parametrize(
    ("d", "expected"),
    [
        (Duration(3, 8), ["q."]),
        (Duration(5, 16), ["q", "s"]),
        (Duration(7, 16), ["q.."]),
        (Duration(1, 12), ["e(3:2)"]),
        (Duration(1, 6), ["q(3:2)"]),
        (Duration(1, 20), ["s(5:4)"]),
        (Duration(5), ["l", "w"]),
        (Duration(17), ["mx", "mx", "w"]),
        (Duration(16), ["mx", "mx"]),
        (Duration(14), ["mx.."]),
        (Duration(15, 16), ["h..", "s"]),
    ],
)
def test_spell_examples(d: Duration, expected: list[str]) -> None:
    assert [str(v) for v in d.spell()] == expected


def test_spell_rejects_nonpositive_and_tiny() -> None:
    with pytest.raises(ValueError, match="positive"):
        Duration(0).spell()
    with pytest.raises(ValueError, match="too short"):
        Duration(1, 4096).spell()


def test_notated_value() -> None:
    v = NotatedValue(NoteType.QUARTER, 1)
    assert v.duration == Duration(3, 8)
    assert str(v) == "q."
    assert repr(v) == "NotatedValue(NoteType.QUARTER, dots=1)"
    assert pickle.loads(pickle.dumps(v)) == v
    with pytest.raises(ValueError, match="dots"):
        NotatedValue(NoteType.QUARTER, 5)


def test_notetype_lookup() -> None:
    assert NoteType.from_musicxml("eighth") is NoteType.EIGHTH
    assert NoteType.SIXTEENTH.duration == SIXTEENTH
    with pytest.raises(ValueError, match="unknown"):
        NoteType.from_musicxml("septuple")


def test_tuplet_validation() -> None:
    with pytest.raises(ValueError, match="positive"):
        Tuplet(0, 2)
