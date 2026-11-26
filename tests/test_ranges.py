"""Tests for voice ranges."""

import pytest

from musicai.score import ALTO, BASS, SATB, SOPRANO, TENOR, VoiceRange
from musicai.theory import Key, Pitch


def test_satb_constants() -> None:
    assert SATB == (SOPRANO, ALTO, TENOR, BASS)
    assert [r.name for r in SATB] == ["soprano", "alto", "tenor", "bass"]
    assert BASS.low == Pitch("D2")
    assert SOPRANO.high == Pitch("A5")


def test_membership_is_by_sound() -> None:
    r = VoiceRange("C4", "C5")
    assert Pitch("B#3") in r  # enharmonic with C4
    assert Pitch("Cb4") not in r
    assert "C4" not in r  # only pitches are members


def test_construction_and_equality() -> None:
    with pytest.raises(ValueError, match="above"):
        VoiceRange("C5", "C4")
    assert VoiceRange("C4", "C5") == VoiceRange(Pitch("C4"), Pitch("C5"))
    assert VoiceRange("C4", "C5") != VoiceRange("C4", "C5", name="x")
    assert VoiceRange("C4", "C5") != "C4-C5"
    assert repr(VoiceRange("C4", "C5")) == "VoiceRange('C4', 'C5')"


def test_clamp() -> None:
    assert TENOR.clamp(Pitch("E5")) == Pitch("E4")
    assert TENOR.clamp(Pitch("F#1")) == Pitch("F#3")
    assert TENOR.clamp(Pitch("D4")) == Pitch("D4")
    assert TENOR.clamp(Pitch("Bb1")).name == "Bb3"  # spelling kept


def test_pitches() -> None:
    names = [str(p) for p in VoiceRange("A3", "D4").pitches(Key("d minor"))]
    assert names == ["A3", "Bb3", "C#4", "D4"]
    natural = [str(p) for p in VoiceRange("A3", "D4").pitches(Key("d minor"), leading_tone=False)]
    assert natural == ["A3", "Bb3", "C4", "D4"]
    assert len(SOPRANO.pitches(Key("C major"))) == 13
