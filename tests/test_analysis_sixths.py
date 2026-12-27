"""Augmented sixths in ``analyze``: read from the spelling and the resolution."""

import pytest

from musicai.analysis import analyze
from musicai.score import Score, Texture


def labels(*voices: str, key: str = "C major", **options: bool) -> list[str]:
    return [
        str(h.numeral) for h in analyze(Score(Texture(voices), key=key), modulate=False, **options)
    ]


@pytest.mark.parametrize(
    ("alto", "tenor", "figure"),
    [("C5q", "C4q", "It6"), ("D5q", "C4q", "Fr43"), ("C5q", "Eb4q", "Ger65")],
)
def test_augmented_sixth_before_the_dominant(alto: str, tenor: str, figure: str) -> None:
    voices = ["E5q F#5q G5q E5q", f"G4q {alto} B4q C5q", f"E4q {tenor} D4q E4q", "C3q Ab2q G2q C3q"]
    assert labels(*voices) == ["I", figure, "V", "I"]


def test_german_sixth_before_a_cadential_six_four() -> None:
    voices = ["E5q F#5q G5q G5q E5q", "G4q C5q C5q B4q C5q", "E4q Eb4q E4q D4q E4q"]
    got = labels(*voices, "C3q Ab2q G2q G2q C3q")
    assert got[1] == "Ger65"
    assert "V7/bII" not in got


def test_a_dominant_seventh_spelling_is_not_an_augmented_sixth() -> None:
    # Ab C Eb Gb: the same sound, written as the dominant seventh of Db.
    got = labels("E5q Gb5q G5q E5q", "G4q C5q B4q C5q", "E4q Eb4q D4q E4q", "C3q Ab2q G2q C3q")
    assert not {"It6", "Fr43", "Ger65"} & set(got)


def test_an_augmented_sixth_spelling_that_does_not_resolve_keeps_its_seventh_reading() -> None:
    # Ab C Eb F# moving to Db major, as a dominant seventh would.
    got = labels("E5q F#5q F5q F5q", "G4q C5q Db5q Db5q", "E4q Eb4q F4q F4q", "C3q Ab2q Db3q Db3q")
    assert not {"It6", "Fr43", "Ger65"} & set(got)


def test_the_bass_must_be_the_lowered_sixth() -> None:
    # The same four pitch names with the raised fourth in the bass.
    got = labels("E5q Ab5q G5q E5q", "G4q C5q B4q C5q", "E4q Eb4q D4q E4q", "C3q F#2q G2q C3q")
    assert not {"It6", "Fr43", "Ger65"} & set(got)


def test_an_augmented_sixth_of_the_dominant_is_secondary() -> None:
    # Eb G Bb C# resolving to D major, in C major: the German sixth of V.
    voices = ["E5q C#5q D5q D5q", "G4q G4q F#4q G4q", "C4q Bb3q A3q B3q", "C3q Eb3q D3q G2q"]
    assert labels(*voices)[1] == "Ger65/V"


def test_one_harmony_while_the_sixth_changes_kind_and_thins_out() -> None:
    # German then Italian (the fifth leaves): the Italian tones are all in the German sixth.
    voices = ["E5q F#5e F#5e G5q E5q", "G4q C5e C5e B4q C5q", "E4q Eb4e C4e D4q E4q"]
    got = labels(*voices, "C3q Ab2e Ab2e G2q C3q")
    assert got == ["I", "Ger65", "V", "I"]


def test_minor_key_and_a_broken_texture() -> None:
    # c minor, the upper tones of the Italian sixth arrive one at a time over a held bass.
    got = labels("Eb5q C5e F#5e G5q", "G4q re C5e B4q", "C3q Ab2q G2q", key="c minor")
    assert got == ["i", "It6", "V"]


def test_rule_based_reading_has_no_augmented_sixths() -> None:
    # ``context=False`` reads ``Context.harmonies``, which this change leaves alone.
    voices = ["E5q F#5q G5q E5q", "G4q C5q B4q C5q", "E4q Eb4q D4q E4q", "C3q Ab2q G2q C3q"]
    assert "Ger65" in labels(*voices)
    assert "Ger65" not in labels(*voices, context=False)
