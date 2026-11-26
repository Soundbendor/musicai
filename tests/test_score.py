"""Tests for Texture, Part, Score, measures and verticalities."""

from fractions import Fraction

import pytest
from hypothesis import given

from musicai.score import (
    ChordEvent,
    Note,
    Part,
    Rest,
    Score,
    ScoreBuilder,
    Texture,
    Tie,
    Verticality,
    Voice,
)
from musicai.theory import (
    Chord,
    Duration,
    Interval,
    Key,
    KeyMap,
    Meter,
    MeterMap,
    Offset,
    Pitch,
)
from tests.strategies import voices


# ---------------------------------------------------------------- texture
def test_texture_basics() -> None:
    t = Voice("C5h B4h") | Voice("E4w")
    assert len(t) == 2
    assert t[1] == Voice("E4w")
    assert t[0:1] == Texture(["C5h B4h"])
    assert t.duration == Duration(1)
    assert list(t) == list(t.voices)
    assert (t | Voice("C3w")).voices[-1] == Voice("C3w")
    assert (t | t).voices == t.voices * 2
    assert Texture().duration == Duration(0)


def test_texture_algebra() -> None:
    t = Voice("C4h") | Voice("A3w")
    assert (t + Interval("P5"))[0] == Voice("G4h")
    assert (t - Interval("P8"))[1] == Voice("A2w")
    assert (t * 2).duration == Duration(2)
    joined = t + (Voice("D4q") | Voice("B3q"))
    assert joined[0] == Voice("C4h rh D4q")
    assert joined[1] == Voice("A3w B3q")
    with pytest.raises(ValueError, match="voices"):
        t + Texture(["C4q"])
    with pytest.raises(TypeError):
        Texture([3])  # type: ignore[list-item]


def test_texture_editing() -> None:
    t = Voice("C4h D4h") | Voice("A3w")
    assert t.padded()[0] == Voice("C4h D4h")
    assert (Voice("C4q") | Voice("A3w")).padded()[0] == Voice("C4q rh.")
    assert t.between(Offset(1, 2), Offset(1)) == Texture(["D4h", "A3h"])
    assert t.with_voice(0, "E4w")[0] == Voice("E4w")


# ---------------------------------------------------------------- verticalities
def test_verticalities() -> None:
    t = Voice("E4h D4h") | Voice("C4q B3q B3h") | Voice("rq G3h.")
    vs = t.verticalities()
    assert [v.offset for v in vs] == [Offset(0), Offset(1, 4), Offset(1, 2)]
    assert vs[0].pitches == (Pitch("E4"), Pitch("C4"), None)
    assert vs[1].attacks == (False, True, True)
    assert vs[2].attacks == (True, True, False)
    assert vs[2].chord == Chord("G3 B3 D4")
    assert all(v.beat_strength is None and v.key is None for v in vs)
    assert sum((v.duration for v in vs), Duration(0)) == t.duration


def test_verticality_ended_voice_and_chords() -> None:
    t = Voice("C4q") | Voice("<E3 G3>h")
    vs = t.verticalities()
    assert vs[1].events[0] is None
    assert vs[1].sounding == ((), (Pitch("E3"), Pitch("G3")))
    with pytest.raises(ValueError, match="chord"):
        _ = vs[1].pitches
    assert (Voice("rq") | Voice("rq")).verticalities()[0].chord is None


def test_verticality_validation() -> None:
    with pytest.raises(ValueError, match="one entry per voice"):
        Verticality(Offset(0), Duration(1), [None], [True, False])


@given(voices, voices)
def test_verticalities_tile_the_texture(a: Voice, b: Voice) -> None:
    t = a | b
    vs = t.verticalities()
    assert sum((v.duration for v in vs), Duration(0)) == t.duration
    for v in vs:
        for voice, event, attack in zip(t, v.events, v.attacks, strict=True):
            assert voice.at(v.offset) == event
            if attack:
                assert v.offset in voice.offsets


# ---------------------------------------------------------------- part
def test_part() -> None:
    p = Part(["C5w", "E4h"], name="Piano", abbreviation="Pno.")
    assert p.voice == Voice("C5w")
    assert len(p.voices) == 2
    assert p.duration == Duration(1)
    assert (p * 2).duration == Duration(2)
    assert (p - Interval("P8")).voice == Voice("C4w")
    assert p.with_voices("D4w").name == "Piano"
    with pytest.raises(ValueError, match="at least one"):
        Part([])
    with pytest.raises(TypeError):
        Part([1])  # type: ignore[list-item]
    assert p != Part(["C5w", "E4h"], name="Piano")


# ---------------------------------------------------------------- score
def _chorale_like() -> Score:
    return Score(
        [
            Part("G4q B4q A4q G4q F#4h G4h^", name="Soprano"),
            Part("D4q D4q E4q D4q D4h D4h", name="Alto"),
            Part("B3q G3q C4q B3q A3h B3h", name="Tenor"),
            Part("G3q G2q A2q B2q D3h G2h", name="Bass"),
        ],
        meter="4/4",
        pickup=Duration(1, 4),
        key="G major",
        title="Test chorale",
        composer="Nobody",
    )


def test_score_construction() -> None:
    s = _chorale_like()
    assert s.title == "Test chorale"
    assert s.composer == "Nobody"
    assert dict(s.metadata) == {"title": "Test chorale", "composer": "Nobody"}
    assert s.key == Key("G major")
    assert s.key_map == KeyMap("G major")
    assert s.meter == Meter("4/4")
    assert s.meter_map.pickup == Duration(1, 4)
    assert len(s) == 4
    assert len(s.voices) == 4
    assert s["Bass"].voice[0] == Note("G3", "q")
    assert s[0].name == "Soprano"
    assert s[1:3][0].name == "Alto"
    with pytest.raises(KeyError):
        s["Viola"]
    assert s.duration == Duration(2)
    assert s.bar_count == 3
    assert s.texture == Texture(s.voices)
    assert repr(s) == "<Score 'Test chorale': 4 parts, 3 bars, 4/4, G major>"


def test_score_inputs() -> None:
    s = Score(Voice("C4w") | Voice("E3w"))
    assert len(s.parts) == 2
    assert s.key is None
    assert Score(["C4w"], meter=MeterMap("3/4")).meter == Meter("3/4")
    assert Score(["C4w"], key=Key("F major")).key == Key("F major")
    with pytest.raises(ValueError, match="at least one"):
        Score([])
    with pytest.raises(ValueError, match="pickup"):
        Score(["C4w"], meter=MeterMap("4/4"), pickup=Duration(1, 4))


def test_score_verticalities_have_meter_and_key() -> None:
    s = _chorale_like()
    vs = s.verticalities()
    assert vs[0].beat_strength == 2  # the pickup is beat 4 of a 4/4 bar
    assert vs[1].beat_strength == 0  # downbeat of bar 1
    assert all(v.key == Key("G major") for v in vs)
    assert vs[-1].chord == Chord("G2 B3 D4 G4")


def test_score_transpose() -> None:
    s = _chorale_like() + Interval("M2")
    assert s.key == Key("A major")
    assert s["Soprano"].voice[0] == Note("A4", "q")
    assert (s - Interval("M2")) == _chorale_like()


def test_score_with_methods() -> None:
    s = _chorale_like()
    s2 = s.with_voice(1, "D4w D4h.")
    assert s2["Alto"].voice == Voice("D4w D4h.")
    assert s2["Alto"].name == "Alto"
    assert s2.key == s.key
    assert s.with_voice(-1, "G2w G2h.").voices[3] == Voice("G2w G2h.")
    with pytest.raises(IndexError):
        s.with_voice(4, "C4q")
    assert s.with_metadata(source="test").metadata["source"] == "test"
    assert s.with_parts(["C4w"]).title == "Test chorale"


def test_score_bars() -> None:
    s = Score(["C4w D4w E4w F4w"], key=KeyMap("C major", changes={Offset(2): "G major"}))
    b = s.bars(2, 3)
    assert b.voices[0] == Voice("D4w E4w")
    assert b.key_map == KeyMap("C major", changes={Offset(1): "G major"})
    assert s.bars(3).voices[0] == Voice("E4w F4w")
    pick = _chorale_like()
    assert pick.bars(0, 0).voices[0] == Voice("G4q")
    assert pick.bars(0, 0).meter_map.pickup == Duration(1, 4)
    assert pick.bars(1, 1).voices[0] == Voice("B4q A4q G4q F#4q")


def test_score_join() -> None:
    a = Score(["C4w", "A3w"], meter="4/4", key="C major")
    b = Score(["D4h. E4q", "B3w"], meter="3/4", key="G major")
    j = a + b
    assert j.voices[0] == Voice("C4w D4h. E4q")
    assert j.meter_map == MeterMap("4/4", changes={2: "3/4"})
    assert j.key_map == KeyMap("C major", changes={Offset(1): "G major"})
    assert (a + a).meter_map == MeterMap("4/4")
    with pytest.raises(ValueError, match="bar line"):
        Score(["C4h", "A3h"]) + a
    with pytest.raises(ValueError, match="same parts"):
        a + Score(["C4w"])
    with pytest.raises(ValueError, match="pickup"):
        a + Score(["C4q", "C4q"], pickup=Duration(1, 4))


def test_score_join_of_bars_is_identity() -> None:
    s = Score(["C4w D4w E4h. F4q G4w", "A3w B3w C4w D4w"], meter="4/4", key="C major")
    assert s.bars(1, 2) + s.bars(3, 4) == s


def test_builder() -> None:
    b = ScoreBuilder(meter="2/4", key="D major", title="B")
    b.part("Soprano").note("F#4", "q").note("E4", "q")
    b.part("Bass").note("D3", "h")
    s = b.build()
    assert [p.name for p in s.parts] == ["Soprano", "Bass"]
    assert s.meter == Meter("2/4")
    assert s.title == "B"
    assert Score.builder().part("X") is not None


# ---------------------------------------------------------------- measures
def test_measures_split_and_tie() -> None:
    s = Score(["C4h. D4h. E4h"], meter="4/4")
    m1, m2 = s.measures()
    assert [m.number for m in (m1, m2)] == [1, 2]
    pieces = [(str(e.value), e.tie) for e in m1.voices[0]]
    assert pieces == [("h.", None), ("q", Tie.START)]
    pieces = [(str(e.value), e.tie) for e in m2.voices[0]]
    assert pieces == [("h", Tie.STOP), ("h", None)]
    assert m2.voices[0][0].event == Note("D4", "h.")
    assert m1.is_complete
    assert not m1.is_pickup


def test_measures_with_pickup_and_short_last_bar() -> None:
    s = _chorale_like()
    ms = s.measures()
    assert [m.number for m in ms] == [0, 1, 2]
    assert ms[0].is_pickup
    assert ms[0].duration == Duration(1, 4)
    assert ms[0].voices[0][0].position == Duration(3, 4)
    assert not ms[2].is_complete
    assert ms[2].duration == Duration(3, 4)
    assert all(m.key == Key("G major") for m in ms)
    assert s.measures(1, 1) == ms[1:2]
    assert s.measures(first=2) == ms[2:]


def test_measures_pad_short_voices_and_split_rests() -> None:
    s = Score(["C4w C4w", "rw. E4h"])
    ms = s.measures()
    assert [e.event for e in ms[0].voices[1]] == [Rest("w.")]
    assert ms[0].voices[1][0].tie is None  # rests are never tied
    padded = Score(["C4w C4w", "E4w"]).measures()[1].voices[1]
    assert [e.event for e in padded] == [Rest("w")]


def test_measures_chords_and_tuplets() -> None:
    s = Score([Voice("C4e(3:2) D4e(3:2) E4e(3:2) <C4 E4>h.")], meter="4/4")
    (m,) = s.measures()
    vals = [str(e.value) for e in m.voices[0]]
    assert vals[:3] == ["e(3:2)"] * 3
    assert isinstance(m.voices[0][-1].event, ChordEvent)


def test_measures_meter_change() -> None:
    s = Score(["C4w D4h. E4h."], meter=MeterMap("4/4", changes={2: "3/4"}))
    ms = s.measures()
    assert [str(m.meter) for m in ms] == ["4/4", "3/4", "3/4"]


@given(voices)
def test_measures_cover_voice(v: Voice) -> None:
    s = Score([v.padded(Duration(1, 4))], meter="3/4")
    total = Fraction(0)
    for m in s.measures():
        pos = m.offset.value
        for e in m.voices[0]:
            assert e.position.value == pos - m.offset.value
            pos += e.value.duration.value
        assert pos - m.offset.value == m.duration.value
        total += m.duration.value
    assert total == s.duration.value
