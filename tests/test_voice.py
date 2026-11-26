"""Tests for Voice, VoiceBuilder and the voice algebra laws."""

import pickle
from fractions import Fraction

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from musicai.score import ChordEvent, Event, Note, Rest, Texture, Voice, VoiceBuilder
from musicai.theory import (
    QUARTER,
    WHOLE,
    Duration,
    Interval,
    Key,
    Offset,
    Pitch,
    Spelling,
)
from tests.strategies import (
    events,
    monophonic_voices,
    named_intervals,
    positive_fractions,
    voices,
    whole_pitches,
)


def _moved(v: Voice, i: Interval) -> Voice:
    try:
        return v + i
    except ValueError:
        assume(False)
        raise


# ---------------------------------------------------------------- construction
def test_construct_from_tokens_events_and_mixed() -> None:
    assert Voice("C4q D4q") == Voice([Note("C4", "q"), "D4q"])
    assert Voice() == Voice([]) == Voice("")
    assert not Voice()
    assert len(Voice("C4q rq <C4 E4>h")) == 3


def test_construct_rejects_non_events() -> None:
    with pytest.raises(TypeError, match="holds events"):
        Voice([Pitch("C4")])  # type: ignore[list-item]


def test_parse_keeps_chords_together() -> None:
    v = Voice.parse("<C4 E4 G4>h <D4  F4>q rq")
    assert isinstance(v[0], ChordEvent)
    assert len(v[0].pitches) == 3
    assert isinstance(v[1], ChordEvent)
    assert len(v[1].pitches) == 2


def test_offsets_and_duration() -> None:
    v = Voice("C4q D4e E4e F4h")
    assert v.offsets == (Offset(0), Offset(1, 4), Offset(3, 8), Offset(1, 2))
    assert v.duration == WHOLE
    assert Voice().duration == Duration(0)
    assert Voice().offsets == ()


def test_properties() -> None:
    v = Voice("C4q rq <E4 G4>q D4q")
    assert v.notes == (Note("C4", "q"), Note("D4", "q"))
    assert v.pitches == (Pitch("C4"), Pitch("E4"), Pitch("G4"), Pitch("D4"))
    assert not v.is_monophonic
    assert Voice("C4q rq").is_monophonic


# ---------------------------------------------------------------- lookup
def test_at_and_index_at() -> None:
    v = Voice("C4q D4h E4q")
    assert v.at(Offset(0)) == Note("C4", "q")
    assert v.at(Offset(1, 4)) == Note("D4", "h")
    assert v.at(Offset(5, 8)) == Note("D4", "h")
    assert v.at(Offset(3, 4)) == Note("E4", "q")
    assert v.at(Offset(1)) is None
    assert v.at(Offset(-1, 4)) is None
    assert v.index_at(Offset(5, 8)) == 1


def test_between_clips() -> None:
    v = Voice("C4h D4h^ E4h")
    assert v.between(Offset(1, 4), Offset(5, 4)) == Voice("C4q D4h^ E4q")
    assert v.between(Offset(0), Offset(0)) == Voice()
    assert v.between(Offset(2), Offset(3)) == Voice()
    with pytest.raises(ValueError, match="before"):
        v.between(Offset(1), Offset(0))


def test_indexing_and_slicing() -> None:
    v = Voice("C4q D4q E4q F4q")
    assert v[0] == Note("C4", "q")
    assert v[-1] == Note("F4", "q")
    assert v[1:3] == Voice("D4q E4q")
    assert v[::2] == Voice("C4q E4q")
    assert list(reversed(v)) == list(v.retrograde())
    assert Note("E4", "q") in v


# ---------------------------------------------------------------- editing
def test_editing() -> None:
    v = Voice("C4q D4q E4q")
    assert v.with_event(0, Rest("q")) == Voice("rq D4q E4q")
    assert v.insert(0, "B3q") == Voice("B3q C4q D4q E4q")
    assert v.delete(1) == Voice("C4q E4q")
    assert v.map(lambda e: e * 2).duration == Duration(3, 2)
    assert v.padded(WHOLE) == Voice("C4q D4q E4q rq")
    assert v.padded(QUARTER) is v
    assert Voice("rq re re^ C4q").merge_rests() == Voice("rh^ C4q")


def test_transpose_variants() -> None:
    v = Voice("C4q E4q rq")
    assert v.transpose(Interval("M2")) == Voice("D4q F#4q rq")
    assert v.transpose(1, spelling=Spelling.FLATS) == Voice("Db4q F4q rq")
    assert v.transpose_diatonic(1, Key("C major")) == Voice("D4q F4q rq")
    assert v.transpose_diatonic(-1, Key("C major")) == Voice("B3q D4q rq")


def test_inversion() -> None:
    v = Voice("C4q D4q E4q")
    assert v.invert("E4") == Voice("G#4q F#4q E4q")
    assert v.invert_diatonic("E4", Key("C major")) == Voice("G4q F4q E4q")
    # A raised note inverts to a lowered one.
    assert Voice("F#4q").invert_diatonic("C4", Key("C major")) == Voice("Gb3q")
    chord = Voice("<C4 E4 G4>q").invert("C4")
    assert chord[0].pitches == (Pitch("F3"), Pitch("Ab3"), Pitch("C4"))


def test_repeat() -> None:
    v = Voice("C4q D4q")
    assert v.repeat(0) == Voice()
    assert v.repeat(2) == v + v
    with pytest.raises(ValueError):  # noqa: PT011
        v.repeat(-1)
    with pytest.raises(ValueError):  # noqa: PT011
        v.repeat(1.5)  # type: ignore[arg-type]


# ---------------------------------------------------------------- operators
def test_operators() -> None:
    v = Voice("C4q D4q")
    assert v + Note("E4", "h") == Voice("C4q D4q E4h")
    assert Note("B3", "q") + v == Voice("B3q C4q D4q")
    assert v * 2 == Voice("C4h D4h") == 2 * v
    assert v * Fraction(2, 3) == Voice("C4q(3:2) D4q(3:2)")
    assert isinstance(v | v, Texture)
    assert (v | v | v).voices == (v, v, v)
    with pytest.raises(ValueError, match="positive"):
        v * 0
    assert v.__mul__(1.5) is NotImplemented  # type: ignore[operator]
    assert v.__add__(3) is NotImplemented
    assert v.__or__(3) is NotImplemented


def test_repr_round_trips() -> None:
    plain = Voice("C4q D4e. <E4 G4>s rq^")
    assert eval(repr(plain)) == plain
    marked = Voice([Note("C4", "q", lyric="Ah")])
    assert "lyric='Ah'" in repr(marked)


# ---------------------------------------------------------------- builder
def test_builder() -> None:
    b = VoiceBuilder()
    b.note("C4", "q").rest("q").chord("C4 E4", "h").append("D4q").extend(["E4q"])
    assert len(b) == 5
    assert b.duration == Duration(3, 2)
    assert b.build() == Voice("C4q rq <C4 E4>h D4q E4q")
    assert b.build() == b.build()  # building does not consume


# ---------------------------------------------------------------- laws
@given(voices, named_intervals())
def test_law_transpose_inverse(v: Voice, i: Interval) -> None:
    assert _moved(v, i) - i == v


@given(voices, voices)
def test_law_concat_duration(a: Voice, b: Voice) -> None:
    assert (a + b).duration == a.duration + b.duration
    assert len(a + b) == len(a) + len(b)


@given(voices, voices, voices)
def test_law_concat_associative(a: Voice, b: Voice, c: Voice) -> None:
    assert (a + b) + c == a + (b + c)


@given(voices, positive_fractions)
def test_law_scale_duration(v: Voice, k: Fraction) -> None:
    assert (v * k).duration == v.duration * k
    assert (v * k) * (1 / k) == v


@given(voices)
def test_law_retrograde_involution(v: Voice) -> None:
    assert v.retrograde().retrograde() == v
    assert v.retrograde().duration == v.duration


@given(voices, whole_pitches)
def test_law_invert_involution(v: Voice, axis: Pitch) -> None:
    try:
        once = v.invert(axis)
    except ValueError:
        assume(False)
        raise
    assert once.invert(axis) == v


@given(monophonic_voices, st.integers(0, 4))
def test_law_repeat(v: Voice, n: int) -> None:
    assert v.repeat(n).duration == v.duration * n


@given(voices, st.data())
def test_law_between_partitions(v: Voice, data: st.DataObject) -> None:
    assume(v.duration.value > 0)
    cut = Offset(data.draw(st.fractions(0, v.duration.value)))
    left = v.between(Offset(0), cut)
    right = v.between(cut, Offset(0) + v.duration)
    assert left.duration + right.duration == v.duration


@given(voices)
def test_law_offsets_are_cumulative(v: Voice) -> None:
    ends = [*v.offsets[1:], Offset(0) + v.duration] if len(v) else []
    for (o, e), nxt in zip(v.timed(), ends, strict=True):
        assert o + e.duration == nxt
        assert v.at(o) == e


@given(voices)
def test_pickle_and_hash(v: Voice) -> None:
    assert pickle.loads(pickle.dumps(v)) == v
    assert hash(Voice(list(v))) == hash(v)


@given(events)
def test_str_parses_back(e: Event) -> None:
    v = Voice([e, e])
    assert Voice.parse(str(v)) == v
