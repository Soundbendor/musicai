"""The value-type contract shared by every MusicAI theory object.

Every public value type is immutable, hashable, picklable, copyable (copies are the object
itself), equal only to objects of its own type, and has a ``repr``.
"""

import copy
import pickle
from fractions import Fraction

import pytest

from musicai.score import (
    Articulation,
    ChordEvent,
    Note,
    Part,
    Rest,
    Score,
    Voice,
    VoiceRange,
)
from musicai.theory import (
    Chord,
    Duration,
    EqualTemperament,
    Interval,
    JustIntonation,
    Key,
    KeyMap,
    Meter,
    MeterMap,
    NotatedValue,
    NoteType,
    Offset,
    PCInterval,
    PCSet,
    Pitch,
    PitchClass,
    PitchName,
    RegularTemperament,
    RomanNumeral,
    Scale,
    ScaleDegree,
    TimeSignature,
    Tuplet,
    WellTemperament,
)

SAMPLES = [
    Duration(3, 8),
    Offset(1, 4),
    Tuplet(3, 2),
    NotatedValue(NoteType.QUARTER, 1, Tuplet(3, 2)),
    TimeSignature((3, 2, 2), 8),
    Meter("6/8"),
    MeterMap("3/4", pickup=Duration(1, 4), changes={4: "2/4"}),
    Interval("n3"),
    Pitch("C#+4"),
    PitchName("Eb"),
    PitchClass(7),
    PCInterval(5),
    PCSet([0, 4, 7]),
    ScaleDegree(6, -1),
    Scale.harmonic_minor("D"),
    Key("f# minor"),
    Chord("G3 B3 D4 F4"),
    RomanNumeral("V65/V"),
    KeyMap("G major", changes={Offset(2): "D major"}),
    Note("F#4", "q.", articulations=[Articulation.ACCENT], fermata=True, lyric="Herz-"),
    Rest("h", fermata=True),
    ChordEvent("C4 E4 G4", "w"),
    Voice("C4q D4e E4e <C4 G4>h rq"),
    Voice("C4q") | Voice("A3q"),
    Part(["C5w", "E4w"], name="Piano", abbreviation="Pno."),
    Score(
        ["G4h. A4q B4w", "D3w G2w"],
        meter="3/4",
        pickup=Duration(1, 4),
        key="G major",
        title="T",
        metadata={"source": "x"},
    ),
    Score(["C4w"]).measures()[0],
    Score(["C4w"]).measures()[0].voices[0][0],
    Score(["C4w", "E4w"]).verticalities()[0],
    VoiceRange("G3", "D5", name="alto"),
]
PICKLE_ONLY_EQ = [
    EqualTemperament(31),
    RegularTemperament.meantone(),
    WellTemperament.vallotti(),
    JustIntonation(Pitch("C4")),
]


@pytest.mark.parametrize("obj", SAMPLES + PICKLE_ONLY_EQ, ids=lambda o: type(o).__name__)
def test_contract(obj: object) -> None:
    assert obj == obj
    assert hash(obj) == hash(copy.copy(obj))
    assert copy.copy(obj) is obj
    assert copy.deepcopy(obj) is obj
    assert obj != object()
    assert obj != Fraction(0)
    assert repr(obj)
    with pytest.raises(AttributeError, match="immutable"):
        obj.anything = 1  # type: ignore[attr-defined]
    with pytest.raises(AttributeError, match="immutable"):
        del obj.anything  # type: ignore[attr-defined]


@pytest.mark.parametrize("obj", SAMPLES, ids=lambda o: type(o).__name__)
def test_pickle_roundtrip(obj: object) -> None:
    clone = pickle.loads(pickle.dumps(obj))
    assert clone == obj
    assert hash(clone) == hash(obj)
    assert str(clone) == str(obj)


@pytest.mark.parametrize("obj", SAMPLES, ids=lambda o: type(o).__name__)
def test_foreign_operands_are_rejected(obj: object) -> None:
    for op in ("__add__", "__sub__", "__lt__", "__mul__"):
        method = getattr(obj, op, None)
        if method is not None:
            assert method("not music") is NotImplemented
