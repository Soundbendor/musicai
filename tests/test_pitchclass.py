import pickle

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.theory import PCInterval, PCSet, Pitch, PitchClass, PitchName

pcsets = st.frozensets(st.integers(0, 11), min_size=1).map(PCSet)
methods = st.sampled_from(["rahn", "forte"])


@given(st.integers(), st.integers())
def test_pitch_class_point_vector_laws(a: int, b: int) -> None:
    p, i = PitchClass(a), PCInterval(b)
    assert (p + i) - i == p
    assert (p + i) - p == i
    assert PitchClass(b) - p + p == PitchClass(b)


@given(pcsets, st.integers(), methods)
def test_prime_form_invariant_under_t_and_i(s: PCSet, n: int, method: str) -> None:
    pf = s.prime_form(method)  # type: ignore[arg-type]
    assert s.transpose(n).prime_form(method) == pf  # type: ignore[arg-type]
    assert s.invert(n).prime_form(method) == pf  # type: ignore[arg-type]
    assert pf[0] == 0
    assert len(pf) == len(s)


@given(pcsets, st.integers())
def test_interval_vector_invariant(s: PCSet, n: int) -> None:
    assert s.transpose(n).interval_vector == s.interval_vector
    assert s.invert(n).interval_vector == s.interval_vector
    assert sum(s.interval_vector) == len(s) * (len(s) - 1) // 2


@given(pcsets)
def test_normal_form_is_a_rotation_of_members(s: PCSet) -> None:
    nf = s.normal_form()
    assert {pc.value for pc in nf} == set(s.values)
    assert pickle.loads(pickle.dumps(s)) == s


@pytest.mark.parametrize(
    ("members", "prime"),
    [
        ([0, 4, 7], (0, 3, 7)),
        ([0, 3, 7], (0, 3, 7)),
        ([0, 3, 6], (0, 3, 6)),
        ([0, 4, 8], (0, 4, 8)),
        ([7, 11, 2, 5], (0, 2, 5, 8)),
        ([0, 3, 6, 9], (0, 3, 6, 9)),
        ([0, 1, 4, 6], (0, 1, 4, 6)),
        ([0, 1, 3, 7], (0, 1, 3, 7)),
        ([0, 2, 4, 5, 7, 9, 11], (0, 1, 3, 5, 6, 8, 10)),
        (list(range(12)), tuple(range(12))),
        ([0, 2, 4, 6, 8, 10], (0, 2, 4, 6, 8, 10)),
    ],
)
def test_prime_forms(members: list[int], prime: tuple[int, ...]) -> None:
    assert PCSet(members).prime_form() == prime
    assert PCSet(members).prime_form("forte") == prime


def test_rahn_and_forte_differ_for_5_20_and_6_31() -> None:
    # Rahn (Straus) breaks ties from the right, Forte from the left.
    assert PCSet([0, 1, 5, 6, 8]).prime_form("rahn") == (0, 1, 5, 6, 8)
    assert PCSet([0, 1, 5, 6, 8]).prime_form("forte") == (0, 1, 3, 7, 8)
    assert PCSet([0, 1, 3, 5, 8, 9]).prime_form("rahn") == (0, 1, 4, 5, 7, 9)
    assert PCSet([0, 1, 3, 5, 8, 9]).prime_form("forte") == (0, 1, 3, 5, 8, 9)


def test_interval_vectors() -> None:
    assert PCSet([0, 4, 7]).interval_vector == (0, 0, 1, 1, 1, 0)
    assert PCSet([0, 2, 4, 5, 7, 9, 11]).interval_vector == (2, 5, 4, 3, 6, 1)
    assert PCSet([0, 1, 4, 6]).interval_vector == (1, 1, 1, 1, 1, 1)


def test_set_operations() -> None:
    a, b = PCSet([0, 4, 7]), PCSet([4, 7, 11])
    assert a | b == PCSet([0, 4, 7, 11])
    assert a & b == PCSet([4, 7])
    assert a - b == PCSet([0])
    assert a ^ b == PCSet([0, 11])
    assert PCSet([4, 7]) <= a
    assert 4 in a
    assert PitchClass(7) in a
    assert Pitch("C5") in a
    assert PitchName("E") in a
    assert a + PCInterval(2) == PCSet([2, 6, 9])
    assert a.complement() == PCSet([1, 2, 3, 5, 6, 8, 9, 10, 11])
    assert str(PCSet([10, 11, 0])) == "[0TE]"
    assert len(PCSet()) == 0
    assert PCSet().prime_form() == ()


def test_pitch_classes_from_pitches() -> None:
    assert Pitch("C#4").pitch_class == Pitch("Db5").pitch_class == PitchClass(1)
    assert PCSet([Pitch("B#3"), Pitch("C4")]) == PCSet([0])
    assert PitchClass(11).multiply(7) == PitchClass(5)
    assert PCInterval(7).interval_class == 5
    assert ~PCInterval(4) == PCInterval(8)
