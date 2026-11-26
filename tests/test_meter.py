import pickle

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.theory import Duration, Meter, MeterMap, Offset, TimeSignature, TimeSymbol
from tests.strategies import positive_durations


def strengths(meter: str, n: int, den: int) -> list[int]:
    m = Meter(meter)
    return [m.beat_strength(Duration(k, den)) for k in range(n)]


def test_beat_strengths() -> None:
    assert strengths("4/4", 8, 8) == [0, 3, 2, 3, 1, 3, 2, 3]
    assert strengths("3/4", 6, 8) == [0, 2, 1, 2, 1, 2]
    assert strengths("2/4", 4, 8) == [0, 2, 1, 2]
    assert strengths("6/8", 6, 8) == [0, 2, 2, 1, 2, 2]
    assert strengths("12/8", 12, 8) == [0, 3, 3, 2, 3, 3, 1, 3, 3, 2, 3, 3]
    assert strengths("3+2+2/8", 7, 8) == [0, 2, 2, 1, 2, 1, 2]
    assert strengths("C|", 4, 4) == [0, 2, 1, 2]


def test_tuplet_positions_are_weakest() -> None:
    m = Meter("4/4")
    assert m.beat_strength(Duration(1, 12)) > m.beat_strength(Duration(1, 1024))


def test_meter_properties() -> None:
    m = Meter("6/8")
    assert m.beat_duration == Duration(3, 8)
    assert m.beats_per_bar == 2
    assert m.is_compound
    assert Meter("9/8").beats_per_bar == 3
    assert Meter("5/4").group_starts == (Duration(0), Duration(3, 4))
    assert Meter("5/4", groups=(2, 3)).group_starts == (Duration(0), Duration(1, 2))
    with pytest.raises(ValueError, match="add up"):
        Meter("4/4", groups=(3, 3))


def test_time_signature() -> None:
    assert TimeSignature.parse("C") == TimeSignature(4, 4, TimeSymbol.COMMON)
    assert TimeSignature.parse("3+2+2/8").parts == (3, 2, 2)
    assert TimeSignature.parse(" 6 / 8 ").bar_duration == Duration(3, 4)
    assert not TimeSignature(3, 8).is_compound
    with pytest.raises(ValueError, match="power of two"):
        TimeSignature(3, 6)
    with pytest.raises(ValueError, match="cannot parse"):
        TimeSignature.parse("3/")


@pytest.mark.parametrize(
    ("meter", "dur", "off", "expected"),
    [
        ("4/4", Duration(1, 2), Duration(1, 4), ["q", "q"]),
        ("4/4", Duration(3, 4), Duration(1, 4), ["q", "h"]),
        ("4/4", Duration(3, 4), Duration(0), ["h."]),
        ("4/4", Duration(3, 8), Duration(1, 8), ["e", "q"]),
        ("4/4", Duration(1), Duration(1, 2), ["h", "h"]),
        ("3/4", Duration(1, 2), Duration(1, 4), ["h"]),
        ("3/4", Duration(1, 4), Duration(1, 8), ["e", "e"]),
        ("6/8", Duration(3, 4), Duration(0), ["h."]),
        ("6/8", Duration(1, 4), Duration(1, 4), ["e", "e"]),
        ("6/8", Duration(3, 8), Duration(3, 8), ["q."]),
        ("4/4", Duration(1, 12), Duration(0), ["e(3:2)"]),
    ],
)
def test_meter_spell(meter: str, dur: Duration, off: Duration, expected: list[str]) -> None:
    assert [str(v) for v in Meter(meter).spell(dur, off)] == expected
    assert [str(v) for v in dur.spell(meter=Meter(meter), offset=off)] == expected


@given(
    st.sampled_from(["4/4", "3/4", "2/2", "6/8", "12/8", "3+2+2/8", "5/4"]),
    positive_durations,
    st.data(),
)
def test_meter_spell_sums(meter: str, d: Duration, data: st.DataObject) -> None:
    m = Meter(meter)
    k = data.draw(st.integers(0, int(m.bar_duration / Duration(1, 16)) - 1))
    parts = m.spell(d, Duration(k, 16))
    assert sum(p.duration for p in parts) == d


def test_spell_requires_offset_with_meter() -> None:
    with pytest.raises(TypeError, match="offset"):
        Duration(1, 4).spell(meter=Meter("4/4"))


def test_metermap() -> None:
    mm = MeterMap("4/4", pickup=Duration(1, 4), changes={3: "3/4"})
    assert mm.bar_start(1) == Offset(1, 4)
    assert mm.bar_start(3) == Offset(9, 4)
    assert mm.bar_start(4) == Offset(3)
    assert mm.locate(Offset(0)) == (0, Duration(3, 4))
    assert mm.locate(Offset(9, 4)) == (3, Duration(0))
    assert mm.locate(Offset(10, 4)) == (3, Duration(1, 4))
    assert mm.meter_at(5) == Meter("3/4")
    assert mm.beat_strength(Offset(9, 4)) == 0
    assert pickle.loads(pickle.dumps(mm)) == mm
    with pytest.raises(ValueError, match="pickup"):
        MeterMap("4/4", pickup=Duration(1))
    with pytest.raises(ValueError, match="bar 2"):
        MeterMap("4/4", changes={1: "3/4"})


def test_meter_pickle() -> None:
    for text in ["4/4", "6/8", "3+2+2/8"]:
        m = Meter(text)
        assert pickle.loads(pickle.dumps(m)) == m
    m = Meter("5/4", groups=(2, 3))
    assert pickle.loads(pickle.dumps(m)) == m
