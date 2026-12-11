import pytest

from musicai.analysis import Harmony, _cadence, analyze
from musicai.io import load_chorale
from musicai.theory import Cadence, RomanNumeral


def test_analyze_chorale_gives_labeled_harmonies() -> None:
    pytest.importorskip("music21")
    labels = analyze(load_chorale("bach/bwv269"))
    assert labels
    assert all(isinstance(h, Harmony) for h in labels)
    offsets = [h.offset for h in labels]
    assert offsets == sorted(offsets)
    assert all(h.numeral is None or isinstance(h.numeral, RomanNumeral) for h in labels)


def test_cadences_only_at_fermatas() -> None:
    pytest.importorskip("music21")
    labels = analyze(load_chorale("bach/bwv153.1"))
    assert all(h.fermata for h in labels if h.cadence is not None)


def test_cadence_classification() -> None:
    def rn(s: str) -> RomanNumeral:
        return RomanNumeral(s)

    assert _cadence(rn("V"), rn("I")) is Cadence.PERFECT_AUTHENTIC
    assert _cadence(rn("V64"), rn("I")) is Cadence.IMPERFECT_AUTHENTIC
    assert _cadence(rn("IV"), rn("I")) is Cadence.PLAGAL
    assert _cadence(rn("V"), rn("vi")) is Cadence.DECEPTIVE
    assert _cadence(rn("ii"), rn("V")) is Cadence.HALF
    assert _cadence(None, rn("I")) is None
